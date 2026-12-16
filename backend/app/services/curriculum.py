"""90-day plan generation and adaptation.

The plan skeleton (phases, topics, focus rotation) is assembled from the curriculum bank; per-skill
emphasis is computed from assessment evidence; the AI Curriculum Planner adds the strategy summary,
priorities and personal topics. Future days are re-weighted as new evidence arrives.
"""
from __future__ import annotations

import logging
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai.agents import Agents
from ..ai.provider import AIError
from ..content import curriculum_bank as C
from ..models import (
    Assessment, DailyLesson, LearningPhase, LearningPlan, LearningPreferences, PlanDay, SkillScore, UserProfile,
)

log = logging.getLogger("fluent90.curriculum")

WEIGHTED_SKILLS = ["speaking_fluency", "vocabulary", "spelling", "pronunciation", "grammar", "listening",
                   "sentence_formation", "professional_communication", "confidence"]


def pronunciation_focus_for(day: int, accent_goal: str) -> str:
    """Clarity drills every day; with an American goal, alternate days use American-accent drills."""
    if accent_goal == "en-US" and day % 2 == 0:
        return C.AMERICAN_PRONUNCIATION[(day // 2 - 1) % len(C.AMERICAN_PRONUNCIATION)][0]
    return C.PRONUNCIATION[(day - 1) % len(C.PRONUNCIATION)][0]


def apply_accent_goal(db: Session, accent_goal: str) -> int:
    """Re-assign pronunciation focus for plan days that haven't started (after the goal changes)."""
    plan = active_plan(db)
    if not plan:
        return 0
    n = 0
    for pd in db.scalars(select(PlanDay).where(PlanDay.plan_id == plan.id)):
        if not db.scalar(select(DailyLesson).where(DailyLesson.plan_day_id == pd.id)):
            pd.pronunciation_focus = pronunciation_focus_for(pd.day_number, accent_goal)
            n += 1
    db.commit()
    return n


def phase_of(day: int) -> int:
    return 1 if day <= 30 else 2 if day <= 60 else 3


def weights_from_scores(scores: dict[str, float | None]) -> dict[str, float]:
    """Weaker skills get more practice; nothing drops below 0.5 so no skill is neglected."""
    w = {}
    for sk in WEIGHTED_SKILLS:
        s = scores.get(sk)
        if sk == "pronunciation" and s is None:
            s = scores.get("accent_intelligibility")
        w[sk] = 1.0 if s is None else round(max(0.5, min(2.0, 1 + (70 - s) / 40)), 2)
    return w


def emphasis_for(day: int, w: dict[str, float]) -> dict:
    """Concrete per-task quantities for one day, scaled by focus weights and phase."""
    ph = phase_of(day)
    t = lambda base, span, sk: int(round(base + span * (min(2.0, w.get(sk, 1.0)) - 0.5) / 1.5))
    progress_in_phase = ((day - 1) % 30) / 29
    speak_base = {1: 60 + 60 * progress_in_phase, 2: 120 + 180 * progress_in_phase, 3: 120 + 120 * progress_in_phase}[ph]
    speak_seconds = int(round(speak_base * (0.85 + 0.15 * w.get("speaking_fluency", 1)) / 15) * 15)
    return {
        "vocab_new": t(5, 5, "vocabulary"),
        "vocab_review_max": 12,
        "spelling_items": t(8, 7, "spelling"),
        "grammar_items": t(5, 5, "grammar"),
        "grammar_review_max": 3 if w.get("grammar", 1) >= 1 else 2,
        "pronunciation_targets": t(3, 2, "pronunciation"),
        "listening_questions": t(3, 2, "listening"),
        "conversation_min_turns": {1: 5, 2: 7, 3: 8}[ph],
        "speaking_seconds": speak_seconds,
        "filler_drill": w.get("speaking_fluency", 1) >= 1.25,
    }


def _scores(db: Session, assessment_id: int) -> dict[str, float | None]:
    return {s.skill: s.score for s in db.scalars(select(SkillScore).where(SkillScore.assessment_id == assessment_id))}


def active_plan(db: Session) -> LearningPlan | None:
    return db.scalar(select(LearningPlan).where(LearningPlan.active.is_(True)).order_by(LearningPlan.id.desc()))


def build_plan(db: Session, base: Assessment, provider=None) -> LearningPlan:
    existing = active_plan(db)
    if existing:
        return existing
    scores = _scores(db, base.id)
    weights = weights_from_scores(scores)
    profile = db.scalar(select(UserProfile))
    prefs = db.scalar(select(LearningPreferences))
    accent_goal = (prefs.accent_goal if prefs else None) or "clarity"
    personal = None
    ai_error = None
    try:
        rep = base.report or {}
        personal = Agents(db, provider).personalise_plan(
            baseline={"overall": rep.get("overall"),
                      "skills": {k: {"score": v["score"], "basis": v["basis"]} for k, v in rep.get("skills", {}).items()},
                      "frequent_grammar_issues": rep.get("frequent_grammar_issues"), "fillers": rep.get("fillers"),
                      "spelling_mistakes": [m["word"] for m in rep.get("spelling_mistakes", [])][:15],
                      "vocabulary_gaps": rep.get("vocabulary_gaps", [])[:15]},
            profile={"self_level": profile.self_level, "uncomfortable_situations": profile.uncomfortable_situations,
                     "speaking_frequency": profile.speaking_frequency, "thinking_language": profile.thinking_language,
                     "primary_goal": profile.primary_goal, "profession": profile.profession,
                     "accent_goal": {"en-US": "General American accent", "en-GB": "British accent"}.get(
                         accent_goal, "clear international English (keep own accent)")} if profile else {})
    except AIError as e:
        ai_error = str(e)
        log.warning("AI plan personalisation failed: %s", e)

    if personal:
        # AI may nudge weights, but evidence-based weights stay dominant and bounded.
        for k, v in personal.focus_weights.items():
            if k in weights:
                weights[k] = round(max(0.5, min(2.0, 0.7 * weights[k] + 0.3 * float(v))), 2)
    weakest = sorted((k for k in scores if scores[k] is not None), key=lambda k: scores[k])[:3]
    summary = personal.summary if personal else (
        "Your plan is weighted by your baseline scores: more practice time goes to "
        + ", ".join(k.replace("_", " ") for k in weakest)
        + ". (AI personalisation was unavailable when the plan was created: " + (ai_error or "") + ")")
    plan = LearningPlan(baseline_assessment_id=base.id, summary=summary, focus_weights=weights,
                        priorities=[p.model_dump() for p in personal.priorities] if personal else
                        [{"skill": k, "weakness": f"Baseline score {scores[k]:.0f}/100", "success_measure": "Improve by 15+ points by day 90"} for k in weakest])
    db.add(plan)
    db.flush()
    for ph in C.PHASES:
        focus = personal.phase_focus[ph["number"] - 1] if personal and len(personal.phase_focus) >= ph["number"] else ""
        db.add(LearningPhase(plan_id=plan.id, number=ph["number"], name=ph["name"], start_day=ph["start"],
                             end_day=ph["end"], objectives=ph["objectives"], personal_focus=focus))

    custom = {1: [], 2: [], 3: []}
    if personal:
        for ct in personal.custom_topics:
            if ct.phase in custom:
                custom[ct.phase].append((ct.title, ct.prompt, [], "custom"))
    for day in range(1, 91):
        ph = phase_of(day)
        i = (day - 1) % 30
        topics = C.SPEAKING_TOPICS[ph]
        topic = topics[i % len(topics)]
        if custom[ph] and i % 3 == 2:
            topic = custom[ph][(i // 3) % len(custom[ph])]
        convs = C.CONVERSATIONS[ph]
        conv = convs[i % len(convs)]
        pron_focus = pronunciation_focus_for(day, accent_goal)
        gf = C.GRAMMAR_FOCUS[ph][i % len(C.GRAMMAR_FOCUS[ph])]
        vt = C.VOCAB_THEMES[ph][i % len(C.VOCAB_THEMES[ph])]
        akind = C.ASSESSMENT_DAYS.get(day) if day != 1 else None
        em = emphasis_for(day, weights)
        db.add(PlanDay(
            plan_id=plan.id, phase_number=ph, day_number=day,
            theme=f"Assessment day — {akind} check" if akind else topic[0],
            vocab_theme=vt,
            speaking_topic={"title": topic[0], "prompt": topic[1], "questions": topic[2], "kind": topic[3]},
            conversation_scenario={"title": conv[0], "partner_role": conv[1], "learner_role": conv[2], "goal": conv[3]},
            pronunciation_focus=pron_focus, grammar_focus=gf,
            listening_focus=f"{vt} — {C.LISTENING_PROGRESSION[ph][0]}",
            speaking_seconds=em["speaking_seconds"], assessment_kind=akind, emphasis=em,
        ))
    db.commit()
    return plan


def adapt_upcoming(db: Session, from_day: int, signals: dict | None = None) -> dict:
    """Re-weight days > from_day using the latest assessment + recent practice signals."""
    plan = active_plan(db)
    if not plan:
        return {}
    latest = db.scalar(select(Assessment).where(Assessment.status == "completed").order_by(Assessment.completed_at.desc()))
    scores = _scores(db, latest.id) if latest else {}
    w = weights_from_scores(scores)
    notes = []
    s = signals or {}
    # practice evidence nudges (bounded): repeated failures raise emphasis
    if s.get("spelling_accuracy") is not None and s["spelling_accuracy"] < 0.75:
        w["spelling"] = min(2.0, w["spelling"] + 0.3)
        notes.append(f"Spelling accuracy in practice is {s['spelling_accuracy']:.0%}, so spelling revision was increased.")
    if s.get("vocab_recall") is not None and s["vocab_recall"] < 0.7:
        w["vocabulary"] = min(2.0, w["vocabulary"] + 0.25)
        notes.append(f"Vocabulary recall is {s['vocab_recall']:.0%}; more review words scheduled.")
    if s.get("grammar_accuracy") is not None and s["grammar_accuracy"] < 0.7:
        w["grammar"] = min(2.0, w["grammar"] + 0.25)
        notes.append(f"Grammar exercise accuracy is {s['grammar_accuracy']:.0%}; more grammar items added.")
    if s.get("fillers_per_minute") is not None and s["fillers_per_minute"] > 4:
        w["speaking_fluency"] = min(2.0, w["speaking_fluency"] + 0.25)
        notes.append(f"Fillers are at {s['fillers_per_minute']:.1f}/min; filler-reduction drills enabled.")
    if s.get("pronunciation_avg") is not None and s["pronunciation_avg"] < 65:
        w["pronunciation"] = min(2.0, w["pronunciation"] + 0.25)
        notes.append("Pronunciation practice scores are low; an extra target per day was added.")
    fluent_fast = (s.get("fillers_per_minute") is not None and s["fillers_per_minute"] < 2.5
                   and (s.get("wpm") or 0) >= 105 and (s.get("speaking_sessions") or 0) >= 3)
    if fluent_fast:
        notes.append("Your fluency is improving quickly, so speaking tasks are longer and harder.")
    changed = 0
    for pd in db.scalars(select(PlanDay).where(PlanDay.plan_id == plan.id, PlanDay.day_number > from_day)):
        if db.scalar(select(DailyLesson).where(DailyLesson.plan_day_id == pd.id)):
            continue  # never change a day that has started
        em = emphasis_for(pd.day_number, w)
        if fluent_fast:
            em["speaking_seconds"] = int(min(360, em["speaking_seconds"] * 1.25))
        pd.emphasis = em
        pd.speaking_seconds = em["speaking_seconds"]
        pd.adaptation_note = " ".join(notes)
        changed += 1
    plan.focus_weights = w
    db.commit()
    return {"weights": w, "notes": notes, "days_updated": changed, "at": date.today().isoformat()}
