"""Programme breaks. A break pauses the 90-day programme without losing anything:
no new learning day starts, break days don't count against the streak, and the projected
finish date moves automatically."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import DailyLesson, LearningBreak


class BreakError(Exception):
    pass


def today() -> date:
    from .daily import today as _today
    return _today()


def active_break(db: Session) -> LearningBreak | None:
    return db.scalar(select(LearningBreak).where(LearningBreak.end_date.is_(None)).order_by(LearningBreak.id.desc()))


def start_break(db: Session, reason: str = "") -> LearningBreak:
    b = active_break(db)
    if b:
        return b
    b = LearningBreak(start_date=today(), reason=reason.strip()[:300])
    db.add(b)
    db.commit()
    return b


def end_break(db: Session) -> LearningBreak:
    b = active_break(db)
    if not b:
        raise BreakError("You're not on a break")
    b.end_date = today()
    db.commit()
    return b


def break_dates(db: Session) -> set[date]:
    """Calendar dates covered by breaks (the resume day itself is a normal day)."""
    out: set[date] = set()
    for b in db.scalars(select(LearningBreak)):
        end = b.end_date or (today() + timedelta(days=1))
        d = b.start_date
        while d < end:
            out.add(d)
            d += timedelta(days=1)
    return out


def schedule(db: Session) -> dict:
    """Original vs projected Day-90 date. Recomputed from actual progress, so breaks and missed
    days automatically move the finish date."""
    from .curriculum import active_plan

    plan = active_plan(db)
    lessons = db.scalars(select(DailyLesson).order_by(DailyLesson.day_number)).all()
    if plan is None:
        return {}
    if plan.started_on is None:  # not started yet: what you'd get by starting today
        return {"not_started": True, "projected_finish": (today() + timedelta(days=89)).isoformat()}
    if not lessons:
        return {}
    first = plan.started_on
    original = first + timedelta(days=89)
    completed = [l for l in lessons if l.status == "completed"]
    current = next((l for l in lessons if l.status != "completed"), None)
    t = today()
    b = active_break(db)
    remaining = 90 - len(completed)
    if remaining <= 0:
        finish = completed[-1].completed_at.date()
    elif current is None and completed and completed[-1].completed_at.date() >= t:
        finish = t + timedelta(days=remaining)  # today is done; next day starts tomorrow
    else:
        finish = t + timedelta(days=remaining - 1)
    from ..models import TaskCompletion
    practised = {d for (d,) in db.execute(select(TaskCompletion.completed_on))}
    bd = break_dates(db) - practised  # a day you practised isn't a break day
    return {
        "start_date": first.isoformat(), "original_finish": original.isoformat(), "projected_finish": finish.isoformat(),
        "days_shifted": max(0, (finish - original).days), "days_completed": len(completed),
        "break_days": len([d for d in bd if d <= t]),
        "on_break": ({"since": b.start_date.isoformat(), "days": (t - b.start_date).days + 1, "reason": b.reason} if b else None),
        "breaks": [{"start": x.start_date.isoformat(), "end": x.end_date.isoformat() if x.end_date else None, "reason": x.reason}
                   for x in db.scalars(select(LearningBreak).order_by(LearningBreak.id.desc())).all()][:10],
    }
