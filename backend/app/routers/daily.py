from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai.agents import Agents
from ..db import get_db
from ..models import Assessment, DailyLesson, DailyTask, LearningPhase, PlanDay
from ..services import breaks as B
from ..services import curriculum, daily
from ..services import tasks as T
from ..services.progress import streaks

router = APIRouter(prefix="/api")


def _task(db: Session, tid: int) -> DailyTask:
    t = db.get(DailyTask, tid)
    if not t:
        raise HTTPException(404, "Task not found")
    if t.content.get("generation") != "ready":
        raise HTTPException(409, "This task is still being prepared")
    return t


def _guard_open(t: DailyTask) -> None:
    if t.lesson.status == "completed" and t.status == "completed":
        pass  # allow viewing; writes below are still allowed for re-practice where it makes sense


def task_summary(db: Session, t: DailyTask) -> dict:
    gen = t.content.get("generation", "pending")
    out = {"id": t.id, "type": t.task_type, "title": t.title, "order": t.order, "status": t.status,
           "required": t.required, "generation": gen, "generation_error": t.content.get("generation_error"),
           "score": T.task_score(t) if t.status == "completed" else None}
    if gen == "ready":
        c = t.content
        out["subtitle"] = {
            "vocabulary": f"{len(c.get('new_ids', []))} new words · {len(c.get('review_ids', []))} reviews",
            "spelling": f"{len(c.get('items', []))} words",
            "speaking": (c.get("topic") or {}).get("title"),
            "pronunciation": c.get("focus"),
            "listening": c.get("title"),
            "grammar": c.get("focus"),
            "conversation": (c.get("scenario") or {}).get("title"),
            "assessment": f"{(c.get('kind') or '').title()} checkpoint ({c.get('form')} form)",
        }.get(t.task_type)
    return out


def lesson_view(db: Session, lesson: DailyLesson) -> dict:
    pd = db.get(PlanDay, lesson.plan_day_id)
    phase = db.scalar(select(LearningPhase).where(LearningPhase.plan_id == pd.plan_id, LearningPhase.number == pd.phase_number))
    tasks = [task_summary(db, t) for t in lesson.tasks]
    nxt = next((t for t in tasks if t["status"] != "completed"), None)
    return {"id": lesson.id, "day": lesson.day_number, "status": lesson.status, "started_on": lesson.started_on.isoformat(),
            "completed_at": lesson.completed_at.isoformat() if lesson.completed_at else None,
            "theme": pd.theme, "phase": {"number": phase.number, "name": phase.name} if phase else None,
            "assessment_kind": pd.assessment_kind, "adaptation_note": pd.adaptation_note,
            "tasks": tasks, "next_task_id": nxt["id"] if nxt else None,
            "completed": sum(1 for t in tasks if t["status"] == "completed"), "total": len(tasks),
            "generating": any(t["generation"] == "pending" for t in tasks)}


@router.get("/today")
def get_today(db: Session = Depends(get_db)):
    st = daily.ensure_today(db)
    out = {"state": st["state"], "calendar_date": daily.today().isoformat(), "streak": streaks(db),
           "schedule": B.schedule(db)}
    if st.get("lesson"):
        out["lesson"] = lesson_view(db, st["lesson"])
    if st["state"] == "day_complete":
        out["next_day"] = st["next_day"]
        out["allow_early"] = T.prefs(db).allow_early_next_day
    return out


@router.post("/programme/start")
def programme_start(db: Session = Depends(get_db)):
    try:
        daily.start_programme(db)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return get_today(db)


@router.post("/today/start-next")
def start_next(db: Session = Depends(get_db)):
    if not T.prefs(db).allow_early_next_day:
        raise HTTPException(400, "Starting the next day early is disabled in Settings")
    daily.ensure_today(db, start_next=True)
    return get_today(db)


class BreakIn(BaseModel):
    reason: str = ""


@router.post("/break/start")
def break_start(body: BreakIn, db: Session = Depends(get_db)):
    plan = curriculum.active_plan(db)
    if not plan or plan.started_on is None:
        raise HTTPException(400, "Start your 90-day plan before taking a break")
    B.start_break(db, body.reason)
    return get_today(db)


@router.post("/break/end")
def break_end(db: Session = Depends(get_db)):
    try:
        B.end_break(db)
    except B.BreakError as e:
        raise HTTPException(400, str(e))
    return get_today(db)


class ConfidenceIn(BaseModel):
    value: int


@router.post("/today/confidence")
def confidence(body: ConfidenceIn, db: Session = Depends(get_db)):
    lesson = daily.current_lesson(db) or daily.last_completed(db)
    if not lesson:
        raise HTTPException(400, "No active day")
    daily.set_self_confidence(db, lesson, body.value)
    return {"saved": True}


@router.get("/plan")
def plan(db: Session = Depends(get_db)):
    p = curriculum.active_plan(db)
    if not p:
        raise HTTPException(404, "No plan yet — complete the baseline assessment first")
    lessons = {l.day_number: l for l in db.scalars(select(DailyLesson))}
    assessments = {a.scheduled_day: a for a in db.scalars(select(Assessment))}
    days = []
    for d in p.days:
        l = lessons.get(d.day_number)
        a = assessments.get(d.day_number) if d.assessment_kind or d.day_number == 1 else None
        days.append({"day": d.day_number, "phase": d.phase_number, "theme": d.theme, "vocab_theme": d.vocab_theme,
                     "speaking_topic": d.speaking_topic.get("title"), "conversation": d.conversation_scenario.get("title"),
                     "pronunciation_focus": d.pronunciation_focus, "grammar_focus": d.grammar_focus,
                     "assessment_kind": d.assessment_kind or ("baseline" if d.day_number == 1 else None),
                     "assessment_id": a.id if a else None, "speaking_seconds": d.speaking_seconds,
                     "emphasis": d.emphasis, "adaptation_note": d.adaptation_note,
                     "status": l.status if l else "upcoming",
                     "completed_at": l.completed_at.isoformat() if l and l.completed_at else None})
    return {"id": p.id, "summary": p.summary, "priorities": p.priorities, "focus_weights": p.focus_weights,
            "created_at": p.created_at.isoformat(),
            "phases": [{"number": ph.number, "name": ph.name, "start_day": ph.start_day, "end_day": ph.end_day,
                        "objectives": ph.objectives, "personal_focus": ph.personal_focus} for ph in p.phases],
            "days": days}


# ------------------------------------------------------------------ tasks
@router.get("/tasks/{tid}")
def get_task(tid: int, db: Session = Depends(get_db)):
    t = db.get(DailyTask, tid)
    if not t:
        raise HTTPException(404, "Task not found")
    out = {**task_summary(db, t), "day": t.lesson.day_number, "state": t.state or {}, "result": t.result or {}}
    if t.content.get("generation") == "ready":
        out["content"] = T.public_content(t.content)
        if t.task_type == "vocabulary":
            out["view"] = T.vocabulary_view(db, t)
        if t.task_type == "conversation":
            out["messages"] = T.conversation_history(db, t)
    return out


@router.post("/tasks/{tid}/start")
def start_task(tid: int, db: Session = Depends(get_db)):
    t = _task(db, tid)
    daily.mark_started(db, t)
    return get_task(tid, db)


class StateIn(BaseModel):
    state: dict


@router.post("/tasks/{tid}/state")
def save_state(tid: int, body: StateIn, db: Session = Depends(get_db)):
    """Pause/resume: persist UI progress (never used as evidence of completion)."""
    t = _task(db, tid)
    t.state = {**(t.state or {}), "ui": body.state}
    daily.mark_started(db, t)
    db.commit()
    return {"saved": True}


@router.post("/tasks/{tid}/retry-generation")
def retry_generation(tid: int, db: Session = Depends(get_db)):
    t = db.get(DailyTask, tid)
    if not t:
        raise HTTPException(404, "Task not found")
    daily.retry_generation(db, t)
    return task_summary(db, t)


def _done(db: Session, t: DailyTask, payload: dict) -> dict:
    completed = daily.try_complete(db, t)
    return {**payload, "task_completed": completed, "task_status": t.status, "lesson_status": t.lesson.status}


class AnswersIn(BaseModel):
    answers: list


@router.post("/tasks/{tid}/vocabulary/submit")
def vocab_submit(tid: int, body: AnswersIn, db: Session = Depends(get_db)):
    t = _task(db, tid)
    daily.mark_started(db, t)
    res = T.vocabulary_submit(db, t, body.answers, Agents(db), t.lesson.day_number)
    t.result = {**(t.result or {}), "quiz": res}
    db.commit()
    return _done(db, t, res)


class SpellIn(BaseModel):
    key: str
    value: str
    retry: bool = False


@router.post("/tasks/{tid}/spelling/answer")
def spelling_answer(tid: int, body: SpellIn, db: Session = Depends(get_db)):
    t = _task(db, tid)
    daily.mark_started(db, t)
    res = T.spelling_answer(db, t, body.key, body.value, body.retry, Agents(db), t.lesson.day_number)
    return _done(db, t, res)


@router.post("/tasks/{tid}/speaking/record")
async def speaking_record(tid: int, audio: UploadFile = File(...), self_confidence: int | None = Form(None),
                          db: Session = Depends(get_db)):
    t = _task(db, tid)
    daily.mark_started(db, t)
    at = T.speaking_submit(db, t, await audio.read(), t.lesson.day_number, self_confidence)
    daily.record_activity(db, t.lesson, at["metrics"].get("duration_seconds") or 0)
    return _done(db, t, {"attempt": at})


@router.post("/tasks/{tid}/speaking/retry/{idx}")
def speaking_retry(tid: int, idx: int, db: Session = Depends(get_db)):
    t = _task(db, tid)
    at = T.speaking_retry_evaluation(db, t, idx)
    return _done(db, t, {"attempt": at})


@router.post("/tasks/{tid}/pronunciation/{index}")
async def pronunciation(tid: int, index: int, audio: UploadFile = File(...), db: Session = Depends(get_db)):
    t = _task(db, tid)
    daily.mark_started(db, t)
    res = T.pronunciation_submit(db, t, index, await audio.read())
    return _done(db, t, {"result": res})


@router.post("/tasks/{tid}/listening/submit")
def listening_submit(tid: int, body: AnswersIn, db: Session = Depends(get_db)):
    t = _task(db, tid)
    if (t.result or {}).get("graded"):
        return _done(db, t, t.result["graded"])
    res = T.listening_submit(db, t, body.answers)
    t.result = {**(t.result or {}), "graded": res}
    db.commit()
    return _done(db, t, res)


@router.post("/tasks/{tid}/grammar/submit")
def grammar_submit(tid: int, body: AnswersIn, db: Session = Depends(get_db)):
    t = _task(db, tid)
    if (t.result or {}).get("graded"):
        return _done(db, t, t.result["graded"])
    daily.mark_started(db, t)
    res = T.grammar_submit(db, t, [str(a or "") for a in body.answers], Agents(db), t.lesson.day_number)
    t.result = {**(t.result or {}), "graded": res}
    db.commit()
    return _done(db, t, res)


@router.post("/tasks/{tid}/conversation/start")
def conv_start(tid: int, db: Session = Depends(get_db)):
    t = _task(db, tid)
    daily.mark_started(db, t)
    return {"messages": T.conversation_start(db, t, Agents(db))}


class MsgIn(BaseModel):
    text: str


@router.post("/tasks/{tid}/conversation/message")
def conv_message(tid: int, body: MsgIn, db: Session = Depends(get_db)):
    t = _task(db, tid)
    return {"messages": T.conversation_message(db, t, body.text, Agents(db))}


@router.post("/tasks/{tid}/conversation/voice")
async def conv_voice(tid: int, audio: UploadFile = File(...), db: Session = Depends(get_db)):
    t = _task(db, tid)
    msgs = T.conversation_voice(db, t, await audio.read(), Agents(db), t.lesson.day_number)
    return {"messages": msgs}


@router.post("/tasks/{tid}/conversation/finish")
def conv_finish(tid: int, db: Session = Depends(get_db)):
    t = _task(db, tid)
    res = T.conversation_finish(db, t, Agents(db), t.lesson.day_number)
    return _done(db, t, res)


@router.post("/tasks/{tid}/check")
def check(tid: int, db: Session = Depends(get_db)):
    """Re-evaluate completion (e.g. after a checkpoint assessment finishes)."""
    t = _task(db, tid)
    return _done(db, t, {})
