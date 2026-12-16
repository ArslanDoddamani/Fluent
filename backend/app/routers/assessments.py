from __future__ import annotations

import logging
import threading

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import SessionLocal, get_db
from ..models import Assessment, DailyTask, UserProfile
from ..services import assessment as A
from ..services import curriculum, daily

router = APIRouter(prefix="/api")
log = logging.getLogger("fluent90.api.assessment")


def _get(db: Session, aid: int) -> Assessment:
    a = db.get(Assessment, aid)
    if not a:
        raise HTTPException(404, "Assessment not found")
    return a


@router.post("/onboarding/start")
def onboarding_start(db: Session = Depends(get_db)):
    a = A.baseline(db) or A.create(db, "baseline", 1)
    return A.state(db, a)


@router.get("/onboarding/state")
def onboarding_state(db: Session = Depends(get_db)):
    a = A.baseline(db)
    p = db.scalar(select(UserProfile))
    return {"baseline": A.state(db, a) if a else None,
            "onboarding_completed": bool(p and p.onboarding_completed),
            "plan_ready": curriculum.active_plan(db) is not None}


@router.get("/assessments")
def list_assessments(db: Session = Depends(get_db)):
    rows = db.scalars(select(Assessment).order_by(Assessment.scheduled_day, Assessment.id)).all()
    return [{"id": a.id, "kind": a.kind, "form": a.form, "day": a.scheduled_day, "status": a.status,
             "started_at": a.started_at.isoformat(), "completed_at": a.completed_at.isoformat() if a.completed_at else None,
             "overall": (a.report or {}).get("overall")} for a in rows]


@router.get("/assessments/compare")
def compare(before: int, after: int, explain: bool = False, db: Session = Depends(get_db)):
    b, c = _get(db, before), _get(db, after)
    if b.status != "completed" or c.status != "completed":
        raise HTTPException(400, "Both assessments must be completed")
    return A.compare(db, b, c, explain=explain)


@router.get("/assessments/{aid}")
def get_assessment(aid: int, db: Session = Depends(get_db)):
    return A.state(db, _get(db, aid))


class IntroIn(BaseModel):
    name: str = ""
    self_level: str = ""
    uncomfortable_situations: list[str] = []
    speaking_frequency: str = ""
    thinking_language: str = ""
    primary_goal: str = ""
    daily_minutes: int | None = None
    reference_accent: str | None = None
    accent_goal: str | None = None


@router.post("/assessments/{aid}/intro")
def intro(aid: int, body: IntroIn, db: Session = Depends(get_db)):
    a = _get(db, aid)
    A.save_intro(db, a, body.model_dump())
    return A.state(db, a)


class AnswerIn(BaseModel):
    section: str
    item_key: str
    response: dict


@router.post("/assessments/{aid}/answer")
def answer(aid: int, body: AnswerIn, db: Session = Depends(get_db)):
    a = _get(db, aid)
    A.answer(db, a, body.section, body.item_key, body.response)
    return {"saved": True}


@router.post("/assessments/{aid}/record")
async def record(aid: int, section: str = Form(...), item_key: str = Form(...),
                 self_confidence: int | None = Form(None), audio: UploadFile = File(...), db: Session = Depends(get_db)):
    a = _get(db, aid)
    r = A.submit_recording(db, a, section, item_key, await audio.read(), self_confidence)
    return {"saved": True, "recording_id": r.recording_id, "processing": "processing"}


@router.post("/assessments/{aid}/sections/{section}/complete")
def complete_section(aid: int, section: str, db: Session = Depends(get_db)):
    a = _get(db, aid)
    if section not in a.items["sections"]:
        raise HTTPException(400, "Unknown section")
    A.complete_section(db, a, section)
    return A.state(db, a)


@router.post("/assessments/{aid}/retry-processing")
def retry_processing(aid: int, db: Session = Depends(get_db)):
    return {"retried": A.retry_processing(db, _get(db, aid))}


@router.post("/assessments/{aid}/finalize")
def finalize(aid: int, db: Session = Depends(get_db)):
    a = _get(db, aid)
    if a.status == "completed":
        return A.state(db, a)
    if a.status == "scoring":
        return A.state(db, a)
    # validate synchronously so the user gets immediate errors
    missing = [s for s in a.items["sections"] if not (a.progress or {}).get(s)]
    if missing:
        raise HTTPException(400, f"Please complete all sections first: {', '.join(A.SECTION_TITLES[m] for m in missing)}")
    a.status = "scoring"
    a.report = {}
    db.commit()
    if daily.SYNC_GENERATION:
        _finalize_bg(a.id)
        db.expire_all()
    else:
        threading.Thread(target=_finalize_bg, args=(a.id,), daemon=True).start()
    return A.state(db, _get(db, aid))


def _finalize_bg(aid: int) -> None:
    db = SessionLocal()
    try:
        a = db.get(Assessment, aid)
        import time
        for _ in range(180):  # wait for background speech analysis (max ~6 min)
            try:
                A.finalize(db, a)
                break
            except A.AssessmentError as e:
                if "still being analysed" not in str(e):
                    raise
                db.expire_all()
                time.sleep(2)
        else:
            raise A.AssessmentError("Speech analysis did not finish in time")
        after_assessment(db, a)
    except Exception as e:
        log.exception("finalize failed")
        db.rollback()
        a = db.get(Assessment, aid)
        a.status = "in_progress"
        a.report = {"error": str(e)}
        db.commit()
    finally:
        db.close()


def after_assessment(db: Session, a: Assessment) -> None:
    if a.kind == "baseline":
        plan = curriculum.build_plan(db, a)
        p = db.scalar(select(UserProfile)) or UserProfile()
        p.onboarding_completed = True
        db.add(p)
        db.commit()
        a.report = {**a.report, "plan_id": plan.id}
        db.commit()
        daily.schedule_preparation(1)  # Day 1 is ready the moment you press Start
    else:
        task = db.scalar(select(DailyTask).where(DailyTask.task_type == "assessment").where(
            DailyTask.content["assessment_id"].as_integer() == a.id))
        if task:
            daily.try_complete(db, task)
        curriculum.adapt_upcoming(db, a.scheduled_day)
