"""Progress analytics. Skill scores come ONLY from assessments; practice metrics are shown separately."""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    Assessment,
    DailyLesson,
    DailyProgress,
    DailyTask,
    GrammarMistake,
    LearningPreferences,
    PronunciationRecord,
    SkillScore,
    SpeakingSession,
    SpellingAttempt,
    SpellingMistake,
    SpellingWord,
    TaskCompletion,
    VocabularyItem,
    VocabularyReview,
    WeeklyProgress,
)
from . import scoring
from .daily import today


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def streaks(db: Session) -> dict:
    from .breaks import break_dates

    active_dates = sorted({d for (d,) in db.execute(select(TaskCompletion.completed_on))})
    if not active_dates:
        return {"current": 0, "longest": 0, "active_days": 0}
    paused = break_dates(db)  # break days neither extend nor break a streak

    def gap_is_break(a, b):
        return all((a + timedelta(days=k)) in paused for k in range(1, (b - a).days))

    longest = run = 1
    for a, b in zip(active_dates, active_dates[1:]):
        run = run + 1 if gap_is_break(a, b) else 1
        longest = max(longest, run)
    current = 0
    d = today()
    s = set(active_dates)
    if d not in s:
        d -= timedelta(days=1)  # streak is still alive until the end of today
    while d in paused and d not in s:
        d -= timedelta(days=1)
    while d in s:
        current += 1
        d -= timedelta(days=1)
        while d in paused and d not in s:
            d -= timedelta(days=1)
    return {"current": current, "longest": longest, "active_days": len(active_dates)}


def practice_signals(db: Session, days: int = 7) -> dict:
    since = today() - timedelta(days=days)
    sp = db.execute(select(SpellingAttempt.correct).where(SpellingAttempt.context == "daily",
                                                          func.date(SpellingAttempt.created_at) >= since)).scalars().all()
    vr = db.execute(select(VocabularyReview.correct).where(VocabularyReview.review_type == "recall",
                                                           func.date(VocabularyReview.created_at) >= since)).scalars().all()
    ss = db.scalars(select(SpeakingSession).where(SpeakingSession.context.in_(["daily", "assessment"]),
                                                  func.date(SpeakingSession.created_at) >= since)).all()
    gram_tasks = db.scalars(select(DailyTask).where(DailyTask.task_type == "grammar", DailyTask.status == "completed",
                                                    func.date(DailyTask.completed_at) >= since)).all()
    g_scores = [(t.result.get("graded") or {}).get("score") for t in gram_tasks]
    pron = db.scalars(select(PronunciationRecord).where(PronunciationRecord.analysis_basis == "audio",
                                                        func.date(PronunciationRecord.created_at) >= since)).all()
    pron_avgs = []
    for p in pron:
        v = [x for k, x in (p.scores or {}).items() if x is not None and k in scoring.PRON_SCORE_FEATURES]
        if v:
            pron_avgs.append(sum(v) / len(v))
    mins = sum(s.duration_seconds for s in ss) / 60
    return {
        "spelling_accuracy": round(sum(sp) / len(sp), 3) if len(sp) >= 5 else None,
        "vocab_recall": round(sum(vr) / len(vr), 3) if len(vr) >= 5 else None,
        "grammar_accuracy": round(_avg(g_scores) / 100, 3) if _avg(g_scores) is not None else None,
        "fillers_per_minute": round(sum(s.filler_count for s in ss) / mins, 2) if mins > 0.5 else None,
        "wpm": _avg([s.speaking_rate_wpm for s in ss]),
        "speaking_sessions": len(ss),
        "pronunciation_avg": _avg(pron_avgs),
    }


def assessed_skills(db: Session) -> dict:
    """Latest assessed skill scores (evidence-backed) plus the baseline for comparison."""
    done = db.scalars(select(Assessment).where(Assessment.status == "completed").order_by(Assessment.completed_at)).all()
    if not done:
        return {"latest": None, "baseline": None, "history": []}
    def sc(a):
        return {s.skill: {"score": s.score, "basis": s.basis} for s in
                db.scalars(select(SkillScore).where(SkillScore.assessment_id == a.id))}
    history = []
    for a in done:
        s = sc(a)
        history.append({"assessment_id": a.id, "kind": a.kind, "day": a.scheduled_day, "form": a.form,
                        "date": a.completed_at.date().isoformat(), "overall": scoring.overall(s),
                        **{k: v["score"] for k, v in s.items()}})
    return {"latest": {"assessment_id": done[-1].id, "day": done[-1].scheduled_day, "skills": sc(done[-1]),
                       "overall": scoring.overall(sc(done[-1]))},
            "baseline": {"assessment_id": done[0].id, "skills": sc(done[0]), "overall": scoring.overall(sc(done[0]))},
            "history": history}


def dashboard(db: Session) -> dict:
    lesson = db.scalar(select(DailyLesson).order_by(DailyLesson.day_number.desc()))
    current_day = lesson.day_number if lesson else 0
    st = streaks(db)
    speaking = db.scalars(select(SpeakingSession)).all()
    sp_all = db.execute(select(SpellingAttempt.correct).where(SpellingAttempt.context != "retry")).scalars().all()
    vocab_total = db.scalar(select(func.count()).select_from(VocabularyItem)) or 0
    vocab_known = db.scalar(select(func.count()).select_from(VocabularyItem).where(VocabularyItem.status == "known")) or 0
    vocab_learning = db.scalar(select(func.count()).select_from(VocabularyItem).where(VocabularyItem.status == "learning")) or 0
    vocab_due = db.scalar(select(func.count()).select_from(VocabularyItem).where(
        VocabularyItem.due_date <= today(), VocabularyItem.status != "known")) or 0
    recall = db.execute(select(VocabularyReview.correct).where(VocabularyReview.review_type == "recall")).scalars().all()
    timed = [s for s in speaking if s.context in ("daily", "assessment", "conversation")]
    mins = sum(s.duration_seconds for s in timed) / 60
    g_tasks = db.scalars(select(DailyTask).where(DailyTask.task_type == "grammar", DailyTask.status == "completed")).all()
    l_tasks = db.scalars(select(DailyTask).where(DailyTask.task_type == "listening", DailyTask.status == "completed")).all()
    gsum = [(t.result.get("graded") or {}) for t in g_tasks]
    lsum = [(t.result.get("graded") or {}) for t in l_tasks]
    pron = db.scalars(select(PronunciationRecord).where(PronunciationRecord.analysis_basis == "audio")).all()
    today_row = None
    if lesson:
        done = sum(1 for t in lesson.tasks if t.status == "completed")
        today_row = {"day": lesson.day_number, "completed": done, "total": len(lesson.tasks),
                     "percentage": round(100 * done / len(lesson.tasks)) if lesson.tasks else 0}
    return {
        "current_day": current_day,
        "streak": st,
        "today": today_row,
        "assessed": assessed_skills(db),
        "practice": {
            "speaking_minutes": round(mins, 1),
            "speaking_sessions": len(timed),
            "average_wpm": _avg([s.speaking_rate_wpm for s in timed if s.context != "conversation"]),
            "fillers_per_minute": round(sum(s.filler_count for s in timed) / mins, 2) if mins > 0.2 else None,
            "spelling_accuracy": round(100 * sum(sp_all) / len(sp_all), 1) if sp_all else None,
            "spelling_attempts": len(sp_all),
            "vocabulary": {"total": vocab_total, "known": vocab_known, "learning": vocab_learning, "due": vocab_due,
                           "recall_rate": round(100 * sum(recall) / len(recall), 1) if recall else None},
            "grammar_accuracy": round(100 * sum(g.get("correct", 0) for g in gsum) / max(1, sum(g.get("total", 0) for g in gsum)), 1) if gsum else None,
            "listening_accuracy": round(100 * sum(g.get("correct", 0) for g in lsum) / max(1, sum(g.get("total", 0) for g in lsum)), 1) if lsum else None,
            "accent_goal": (db.scalar(select(LearningPreferences.accent_goal)) or "clarity"),
            "target_accent_match_avg": _avg([(p.scores or {}).get("target_accent_match") for p in pron]),
            "pronunciation_audio_avg": _avg([_avg([v for k, v in (p.scores or {}).items() if k in scoring.PRON_SCORE_FEATURES]) for p in pron]),
        },
        "note": "Skill scores (0–100) change only when an assessment provides new evidence. Practice metrics "
                "below are measured from your daily work and update every session.",
    }


def timeseries(db: Session) -> dict:
    sessions = db.scalars(select(SpeakingSession).where(SpeakingSession.context.in_(["daily", "assessment"]))
                          .order_by(SpeakingSession.created_at)).all()
    speaking = [{"date": s.created_at.date().isoformat(), "day": s.learning_day, "context": s.context,
                 "duration_seconds": s.duration_seconds, "wpm": s.speaking_rate_wpm, "fillers_per_minute": s.fillers_per_minute,
                 "filler_percentage": s.filler_percentage, "filler_count": s.filler_count} for s in sessions]
    daily = [{"date": r.calendar_date.isoformat(), "day": r.learning_day, "completed": r.tasks_completed, "total": r.tasks_total,
              "percentage": round(100 * r.tasks_completed / r.tasks_total) if r.tasks_total else 0,
              "speaking_seconds": r.speaking_seconds, "self_confidence": r.self_confidence}
             for r in db.scalars(select(DailyProgress).order_by(DailyProgress.calendar_date, DailyProgress.learning_day))]
    # spelling accuracy per learning day (first attempts only)
    sp = db.execute(select(SpellingAttempt.learning_day, func.avg(SpellingAttempt.correct), func.count())
                    .where(SpellingAttempt.context == "daily", SpellingAttempt.learning_day.is_not(None))
                    .group_by(SpellingAttempt.learning_day).order_by(SpellingAttempt.learning_day)).all()
    vr = db.execute(select(VocabularyReview.learning_day, func.avg(VocabularyReview.correct), func.count())
                    .where(VocabularyReview.review_type == "recall", VocabularyReview.learning_day.is_not(None))
                    .group_by(VocabularyReview.learning_day).order_by(VocabularyReview.learning_day)).all()
    # cumulative words learned by day
    first = db.execute(select(VocabularyItem.first_seen_day, func.count()).where(VocabularyItem.first_seen_day.is_not(None))
                       .group_by(VocabularyItem.first_seen_day).order_by(VocabularyItem.first_seen_day)).all()
    cum, total = [], 0
    for d, n in first:
        total += n
        cum.append({"day": d, "words": total})
    fillers = Counter()
    for s in sessions:
        fillers.update((s.metrics or {}).get("fillers") or {})
    am: dict[str, list[float]] = {}
    for p in db.scalars(select(PronunciationRecord).where(PronunciationRecord.analysis_basis == "audio")
                        .order_by(PronunciationRecord.created_at)):
        v = (p.scores or {}).get("target_accent_match")
        if v is not None:
            am.setdefault(p.created_at.date().isoformat(), []).append(v)
    accent_match = [{"date": d, "match": round(sum(v) / len(v), 1), "recordings": len(v)} for d, v in am.items()]
    weekly = [{"week": w.week_number, **w.summary} for w in db.scalars(select(WeeklyProgress).order_by(WeeklyProgress.week_number))]
    return {"speaking": speaking, "daily": daily,
            "spelling_by_day": [{"day": d, "accuracy": round(100 * a, 1), "attempts": n} for d, a, n in sp],
            "vocab_recall_by_day": [{"day": d, "recall": round(100 * a, 1), "reviews": n} for d, a, n in vr],
            "vocab_cumulative": cum, "accent_match_by_date": accent_match, "filler_breakdown": fillers.most_common(10), "weekly": weekly,
            "assessments": assessed_skills(db)["history"]}


def week_summary(db: Session, week: int) -> dict:
    lo, hi = (week - 1) * 7 + 1, week * 7
    ss = db.scalars(select(SpeakingSession).where(SpeakingSession.learning_day.between(lo, hi),
                                                  SpeakingSession.context.in_(["daily", "assessment"]))).all()
    mins = sum(s.duration_seconds for s in ss) / 60
    sp = db.execute(select(SpellingAttempt.correct).where(SpellingAttempt.learning_day.between(lo, hi),
                                                          SpellingAttempt.context == "daily")).scalars().all()
    lessons = db.scalars(select(DailyLesson).where(DailyLesson.day_number.between(lo, hi))).all()
    tasks = [t for l in lessons for t in l.tasks]
    return {"days": f"{lo}-{hi}", "days_completed": sum(1 for l in lessons if l.status == "completed"),
            "task_completion": round(100 * sum(t.status == "completed" for t in tasks) / len(tasks)) if tasks else 0,
            "speaking_minutes": round(mins, 1),
            "fillers_per_minute": round(sum(s.filler_count for s in ss) / mins, 2) if mins > 0.2 else None,
            "average_wpm": _avg([s.speaking_rate_wpm for s in ss]),
            "spelling_accuracy": round(100 * sum(sp) / len(sp), 1) if sp else None}


def mistake_notebook(db: Session) -> dict:
    spell = []
    for sw in db.scalars(select(SpellingWord).where(SpellingWord.wrong_count > 0).order_by(SpellingWord.wrong_count.desc())):
        ms = db.scalars(select(SpellingMistake).where(SpellingMistake.word_id == sw.id).order_by(SpellingMistake.id.desc())).all()
        spell.append({"word": sw.word, "wrong": sw.wrong_count, "correct": sw.correct_count, "mastered": sw.mastered,
                      "due": sw.due_date.isoformat() if sw.due_date else None, "memory_tip": sw.memory_tip,
                      "attempts": list(dict.fromkeys(m.attempt for m in ms))[:5],
                      "pattern": next((m.error_pattern for m in ms if m.error_pattern and m.error_pattern != "assessment"), ""),
                      "explanation": next((m.explanation for m in ms if m.explanation), "")})
    gram = [{"id": g.id, "category": g.category, "original": g.original, "corrected": g.corrected,
             "explanation": g.explanation, "source": g.source, "day": g.learning_day, "resolved": g.resolved,
             "practiced": g.times_practiced, "correct": g.times_correct}
            for g in db.scalars(select(GrammarMistake).order_by(GrammarMistake.id.desc()).limit(300))]
    cats = Counter(g["category"] for g in gram if not g["resolved"])
    vocab = [{"word": v.word, "meaning": v.meaning, "wrong": v.wrong_count, "correct": v.correct_count,
              "status": v.status, "due": v.due_date.isoformat() if v.due_date else None}
             for v in db.scalars(select(VocabularyItem).where(VocabularyItem.wrong_count > 0).order_by(VocabularyItem.wrong_count.desc()))]
    pron_words = Counter()
    for p in db.scalars(select(PronunciationRecord)):
        for w in (p.feedback or {}).get("word_issues", []):
            if w.get("word"):
                pron_words[(w["word"].lower(), w.get("issue", ""))] += 1
    fillers = Counter()
    for s in db.scalars(select(SpeakingSession)):
        fillers.update((s.metrics or {}).get("fillers") or {})
    return {"spelling": spell, "grammar": gram, "grammar_categories": cats.most_common(),
            "vocabulary": vocab,
            "pronunciation": [{"word": w, "issue": i, "count": n} for (w, i), n in pron_words.most_common(40)],
            "fillers": fillers.most_common()}


def vocabulary_list(db: Session) -> list[dict]:
    return [{"id": v.id, "word": v.word, "meaning": v.meaning, "part_of_speech": v.part_of_speech,
             "pronunciation": v.pronunciation, "example": v.example, "status": v.status, "category": v.category,
             "due": v.due_date.isoformat() if v.due_date else None, "correct": v.correct_count, "wrong": v.wrong_count,
             "used_correctly": v.used_correctly_count, "first_seen_day": v.first_seen_day}
            for v in db.scalars(select(VocabularyItem).order_by(VocabularyItem.id.desc()))]
