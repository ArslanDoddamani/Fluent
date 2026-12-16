"""Learning-day lifecycle.

Rules:
- Learning-day numbers and calendar dates are tracked separately.
- Opening the app never skips or advances an unfinished day.
- When a day is finished, the next learning day starts automatically on a later calendar date
  (or immediately if the learner explicitly chooses "start next day now").
- Missed calendar days create no backlog: the learner simply resumes with the next learning day.
"""
from __future__ import annotations

import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..ai.agents import Agents
from ..ai.provider import AIError
from ..db import SessionLocal
from ..models import DailyLesson, DailyProgress, DailyTask, PlanDay, TaskCompletion, UserProfile, WeeklyProgress
from . import curriculum
from . import tasks as T

log = logging.getLogger("fluent90.daily")
_gen_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="gen")
SYNC_GENERATION = os.environ.get("FLUENT90_SYNC_GENERATION") == "1"  # used by tests (set before import)


def today() -> date:
    fake = os.environ.get("FLUENT90_FAKE_TODAY")
    return date.fromisoformat(fake) if fake else date.today()


def current_lesson(db: Session) -> DailyLesson | None:
    return db.scalar(select(DailyLesson).where(DailyLesson.status != "completed").order_by(DailyLesson.day_number))


def last_completed(db: Session) -> DailyLesson | None:
    return db.scalar(select(DailyLesson).where(DailyLesson.status == "completed").order_by(DailyLesson.day_number.desc()))


def ensure_today(db: Session, start_next: bool = False, provider=None) -> dict:
    """Returns {'state': ..., 'lesson': DailyLesson|None, ...} without ever skipping a day."""
    profile = db.scalar(select(UserProfile))
    plan = curriculum.active_plan(db)
    if not profile or not profile.onboarding_completed or not plan:
        return {"state": "onboarding"}
    if plan.started_on is None:
        day1 = db.scalar(select(DailyLesson).where(DailyLesson.day_number == 1))
        if day1:
            resume_interrupted_generation(db, day1, provider)
        else:
            schedule_preparation(1, provider)  # so Day 1 is instant when you press Start
        return {"state": "ready_to_start"}  # the programme begins only when the learner presses Start
    from .breaks import active_break
    if active_break(db):
        cur = current_lesson(db)
        if cur:
            resume_interrupted_generation(db, cur, provider)
        return {"state": "on_break", "lesson": cur or last_completed(db)}
    lesson = current_lesson(db)
    if lesson:
        resume_interrupted_generation(db, lesson, provider)
        schedule_preparation(lesson.day_number + 1, provider)  # catch-up if earlier preparation was interrupted
        return {"state": "active", "lesson": lesson}
    last = last_completed(db)
    next_day = (last.day_number + 1) if last else 1
    if next_day > 90:
        return {"state": "program_complete", "last": last}
    if last and last.completed_at and last.completed_at.date() >= today() and not start_next:
        schedule_preparation(next_day, provider)
        return {"state": "day_complete", "lesson": last, "next_day": next_day}
    lesson = start_day(db, next_day, provider)
    return {"state": "active", "lesson": lesson}


def start_programme(db: Session, provider=None) -> DailyLesson:
    """Begin the 90 days today. Reuses Day 1 if it was already prepared (re-dated to today)."""
    plan = curriculum.active_plan(db)
    if plan is None:
        raise ValueError("Finish the baseline assessment first")
    if plan.started_on is None:
        plan.started_on = today()
        db.commit()
    day1 = db.scalar(select(DailyLesson).where(DailyLesson.day_number == 1))
    if day1:
        if not any(t.status == "completed" for t in day1.tasks):
            day1.started_on = plan.started_on
            db.commit()
        return day1
    return start_day(db, 1, provider)


def start_day(db: Session, day_number: int, provider=None) -> DailyLesson:
    plan = curriculum.active_plan(db)
    pd = db.scalar(select(PlanDay).where(PlanDay.plan_id == plan.id, PlanDay.day_number == day_number))
    existing = db.scalar(select(DailyLesson).where(DailyLesson.day_number == day_number))
    if existing:
        return existing
    lesson = DailyLesson(plan_day_id=pd.id, day_number=day_number, status="active", started_on=today(),
                         adaptation={"note": pd.adaptation_note, "emphasis": pd.emphasis})
    db.add(lesson)
    try:
        db.flush()
    except IntegrityError:  # concurrent request created it first
        db.rollback()
        return db.scalar(select(DailyLesson).where(DailyLesson.day_number == day_number))
    order = T.ASSESSMENT_DAY_ORDER if pd.assessment_kind else T.DAILY_ORDER
    for i, tt in enumerate(order):
        db.add(DailyTask(lesson_id=lesson.id, task_type=tt, order=i, title=T.TASK_TITLES[tt],
                         content={"generation": "pending"}))
    db.commit()
    for task in lesson.tasks:
        schedule_generation(task.id, provider)
    db.expire_all()  # generation writes through its own session
    schedule_preparation(day_number + 1, provider)  # get tomorrow ready in the background
    return lesson


_preparing: set[int] = set()
_prep_lock = threading.Lock()
_prep_last_try: dict[int, float] = {}
PREP_RETRY_SECONDS = 600


def schedule_preparation(day_number: int, provider=None) -> None:
    """Prepare the AI-heavy parts of `day_number` in the background (once)."""
    import time

    if day_number > 90:
        return
    with _prep_lock:
        if day_number in _preparing:
            return
        last = _prep_last_try.get(day_number)
        if last and time.time() - last < PREP_RETRY_SECONDS and not SYNC_GENERATION:
            return  # don't hammer the provider; a full day is still generated live if needed
        _prep_last_try[day_number] = time.time()
        _preparing.add(day_number)
    if SYNC_GENERATION:
        _prepare_bg(day_number, provider)
    else:
        _gen_pool.submit(_prepare_bg, day_number, provider)


def _prepare_bg(day_number: int, provider=None) -> None:
    import time

    db = SessionLocal()
    try:
        # don't race the current day's generation (avoids picking the same new words)
        for _ in range(120):
            if not db.scalar(select(DailyTask).where(DailyTask.content["generation"].as_string() == "pending")):
                break
            time.sleep(2)
            db.expire_all()
        if db.scalar(select(DailyLesson).where(DailyLesson.day_number == day_number)):
            return  # already started
        plan = curriculum.active_plan(db)
        pd = db.scalar(select(PlanDay).where(PlanDay.plan_id == plan.id, PlanDay.day_number == day_number)) if plan else None
        if not pd:
            return
        T.prepare_day(db, pd, Agents(db, provider))
    except Exception:  # pragma: no cover - best effort; the day is generated live if this fails
        log.exception("preparing day %s failed", day_number)
    finally:
        with _prep_lock:
            _preparing.discard(day_number)
        db.close()


_generating: set[int] = set()  # task ids being generated in this process
_gen_lock = threading.Lock()


def schedule_generation(task_id: int, provider=None) -> None:
    with _gen_lock:
        if task_id in _generating:
            return
        _generating.add(task_id)
    if SYNC_GENERATION:
        _generate_task(task_id, provider)
    else:
        _gen_pool.submit(_generate_task, task_id, provider)


def resume_interrupted_generation(db: Session, lesson: DailyLesson, provider=None) -> int:
    """Tasks left 'pending' by a previous run (e.g. the app was closed mid-generation) are restarted."""
    n = 0
    for t in lesson.tasks:
        if (t.content or {}).get("generation") == "pending" and t.id not in _generating:
            schedule_generation(t.id, provider)
            n += 1
    if n:
        db.expire_all()
    return n


def _generate_task(task_id: int, provider=None) -> None:
    try:
        _generate_task_inner(task_id, provider)
    finally:
        with _gen_lock:
            _generating.discard(task_id)


def _generate_task_inner(task_id: int, provider=None) -> None:
    db = SessionLocal()
    try:
        task = db.get(DailyTask, task_id)
        pd = db.get(PlanDay, task.lesson.plan_day_id)
        try:
            content = T.generate(db, task, pd, Agents(db, provider))
            task.content = {**content, "generation": "ready"}
        except (AIError, T.TaskError) as e:
            task.content = {"generation": "error", "generation_error": str(e)}
        except Exception as e:  # pragma: no cover
            log.exception("task generation crashed")
            task.content = {"generation": "error", "generation_error": f"{type(e).__name__}: {e}"}
        db.commit()
    finally:
        db.close()


def retry_generation(db: Session, task: DailyTask, provider=None) -> None:
    if task.content.get("generation") != "error":
        return
    task.content = {"generation": "pending"}
    db.commit()
    schedule_generation(task.id, provider)
    db.expire_all()


def mark_started(db: Session, task: DailyTask) -> None:
    if task.status == "pending":
        task.status = "in_progress"
        task.started_at = datetime.now()
        db.commit()


def _progress_row(db: Session, lesson: DailyLesson) -> DailyProgress:
    row = db.scalar(select(DailyProgress).where(DailyProgress.calendar_date == today(),
                                                DailyProgress.learning_day == lesson.day_number))
    if not row:
        row = DailyProgress(calendar_date=today(), learning_day=lesson.day_number, tasks_total=len(lesson.tasks))
        db.add(row)
        db.flush()
    return row


def record_activity(db: Session, lesson: DailyLesson, speaking_seconds: float = 0) -> None:
    row = _progress_row(db, lesson)
    row.speaking_seconds = (row.speaking_seconds or 0) + speaking_seconds
    db.commit()


def try_complete(db: Session, task: DailyTask) -> bool:
    """Mark the task completed iff its required activity is done. Idempotent."""
    if task.status == "completed":
        return True
    if not T.is_complete(db, task):
        if task.status == "pending":
            mark_started(db, task)
        return False
    task.status = "completed"
    task.completed_at = datetime.now()
    active = None
    if task.started_at:
        active = int((task.completed_at - task.started_at).total_seconds())
    db.add(TaskCompletion(task_id=task.id, completed_on=today(), score=T.task_score(task), active_seconds=active))
    lesson = task.lesson
    row = _progress_row(db, lesson)
    row.tasks_total = len(lesson.tasks)
    row.tasks_completed = sum(1 for t in lesson.tasks if t.status == "completed")
    db.commit()
    if all(t.status == "completed" for t in lesson.tasks if t.required):
        complete_lesson(db, lesson)
    return True


def complete_lesson(db: Session, lesson: DailyLesson) -> None:
    from . import progress

    if lesson.status == "completed":
        return
    lesson.status = "completed"
    lesson.completed_at = datetime.combine(today(), datetime.now().time())  # same clock as day logic
    row = _progress_row(db, lesson)
    row.day_completed = True
    db.commit()
    week = (lesson.day_number - 1) // 7 + 1
    wp = db.scalar(select(WeeklyProgress).where(WeeklyProgress.week_number == week))
    summary = progress.week_summary(db, week)
    if wp:
        wp.summary = summary
    else:
        db.add(WeeklyProgress(week_number=week, summary=summary))
    db.commit()
    signals = progress.practice_signals(db)
    result = curriculum.adapt_upcoming(db, lesson.day_number, signals)
    lesson.adaptation = {**(lesson.adaptation or {}), "after_completion": result, "signals": signals}
    db.commit()


def set_self_confidence(db: Session, lesson: DailyLesson, value: int) -> None:
    row = _progress_row(db, lesson)
    row.self_confidence = max(1, min(5, value))
    db.commit()
