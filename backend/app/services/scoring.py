"""Deterministic skill scoring rules used for every assessment (baseline → final).

Each skill score records its `basis`:
- objective: computed from exact correctness or measured audio/transcript data
- ai_estimate: rubric rating by an AI model (audio or transcript)
- mixed: weighted combination of objective and AI rubric components
- unavailable: not enough evidence (score is null — never invented)
"""
from __future__ import annotations

from statistics import mean

SKILLS = ["speaking_fluency", "vocabulary", "spelling", "pronunciation", "accent_intelligibility", "grammar",
          "listening", "sentence_formation", "professional_communication", "confidence"]
SKILL_LABELS = {
    "speaking_fluency": "Speaking fluency", "vocabulary": "Vocabulary", "spelling": "Spelling",
    "pronunciation": "Pronunciation", "accent_intelligibility": "Accent intelligibility", "grammar": "Grammar",
    "listening": "Listening", "sentence_formation": "Sentence formation",
    "professional_communication": "Professional communication", "confidence": "Confidence",
}
PRON_SCORE_FEATURES = ["word_pronunciation", "syllable_clarity", "word_stress", "rhythm", "intonation",
                       "consonant_clarity", "vowel_clarity"]


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return mean(xs) if xs else None


def _lin(x, x0, y0, x1, y1):
    if x1 == x0:
        return y0
    t = (x - x0) / (x1 - x0)
    t = max(0.0, min(1.0, t))
    return y0 + t * (y1 - y0)


def rate_score(wpm: float | None) -> float | None:
    """Speaking-rate component: 110-160 wpm is comfortable conversational pace."""
    if wpm is None:
        return None
    if wpm < 110:
        return _lin(wpm, 40, 0, 110, 100)
    if wpm <= 160:
        return 100.0
    return _lin(wpm, 160, 100, 210, 60)


def filler_score(fpm: float | None) -> float | None:
    return None if fpm is None else _lin(fpm, 1, 100, 12, 0)


def pause_score(long_pauses_per_min: float | None) -> float | None:
    return None if long_pauses_per_min is None else _lin(long_pauses_per_min, 0, 100, 6, 0)


def objective_fluency(speech_items: list[dict]) -> tuple[float | None, dict]:
    """speech_items: list of metrics dicts (duration_seconds, word_count, filler_count, long_pause_count)."""
    items = [m for m in speech_items if m.get("duration_seconds")]
    if not items:
        return None, {}
    total_min = sum(m["duration_seconds"] for m in items) / 60
    words = sum(m.get("word_count") or 0 for m in items)
    fillers = sum(m.get("filler_count") or 0 for m in items)
    long_pauses = sum(m.get("long_pause_count") or 0 for m in items)
    wpm = words / total_min if total_min else None
    fpm = fillers / total_min if total_min else None
    lppm = long_pauses / total_min if total_min else None
    parts = {"rate": rate_score(wpm), "fillers": filler_score(fpm), "pauses": pause_score(lppm)}
    score = 0.4 * parts["rate"] + 0.4 * parts["fillers"] + 0.2 * parts["pauses"]
    return score, {"speaking_minutes": round(total_min, 2), "words": words, "wpm": round(wpm, 1) if wpm else None,
                   "fillers": fillers, "fillers_per_minute": round(fpm, 2) if fpm is not None else None,
                   "long_pauses_per_minute": round(lppm, 2) if lppm is not None else None,
                   "components": {k: round(v, 1) for k, v in parts.items()}}


def combine(objective: float | None, ai: float | None, w_obj: float = 0.5) -> tuple[float | None, str]:
    if objective is not None and ai is not None:
        return w_obj * objective + (1 - w_obj) * ai, "mixed"
    if objective is not None:
        return objective, "objective"
    if ai is not None:
        return ai, "ai_estimate"
    return None, "unavailable"


def score_assessment(data: dict) -> dict[str, dict]:
    """Compute all skill scores from aggregated assessment evidence.

    `data` keys (all optional):
      speech_metrics: [metrics...] for spontaneous speaking + professional items
      ratings: [RatedResponse dicts] for speaking items; professional_ratings: same for professional items
      self_confidence: [1-5]
      target_seconds: [expected seconds per speaking item]
      vocab: {mcq_correct, mcq_total, recall_correct, recall_total, usage_points, usage_total}
      spelling: {correct, total}
      grammar: {correct, total, construction_correct, construction_total}
      listening: {correct, total}
      pronunciation: [{scores:{...}, basis}], reading_match_ratio: float|None
    """
    out: dict[str, dict] = {}
    ratings = data.get("ratings", []) + data.get("professional_ratings", [])

    def put(skill, score, basis, **evidence):
        out[skill] = {"score": None if score is None else round(max(0.0, min(100.0, score)), 1),
                      "basis": basis if score is not None else "unavailable", "evidence": evidence}

    # speaking fluency
    obj, obj_ev = objective_fluency(data.get("speech_metrics", []))
    ai_flu = _avg([r.get("fluency") for r in ratings])
    s, b = combine(obj, ai_flu)
    put("speaking_fluency", s, b, objective=obj_ev, objective_score=_r(obj), ai_rubric=_r(ai_flu))

    # vocabulary
    v = data.get("vocab") or {}
    tot = (v.get("mcq_total", 0) + v.get("recall_total", 0))
    obj_v = 100 * (v.get("mcq_correct", 0) + v.get("recall_correct", 0)) / tot if tot else None
    ai_v = 100 * v["usage_points"] / (2 * v["usage_total"]) if v.get("usage_total") and v.get("usage_points") is not None else None
    s, b = combine(obj_v, ai_v, w_obj=0.75)
    put("vocabulary", s, b, recognition_and_recall=f"{v.get('mcq_correct', 0) + v.get('recall_correct', 0)}/{tot}",
        usage_points=f"{v.get('usage_points')}/{2 * v.get('usage_total', 0)}" if v.get("usage_total") else None)

    sp = data.get("spelling") or {}
    put("spelling", 100 * sp["correct"] / sp["total"] if sp.get("total") else None, "objective",
        correct=f"{sp.get('correct', 0)}/{sp.get('total', 0)}")

    g = data.get("grammar") or {}
    obj_g = 100 * g["correct"] / g["total"] if g.get("total") else None
    ai_g = _avg([r.get("grammar") for r in ratings])
    s, b = combine(obj_g, ai_g, w_obj=0.7)
    put("grammar", s, b, test=f"{g.get('correct', 0)}/{g.get('total', 0)}", spoken_grammar_rubric=_r(ai_g))

    li = data.get("listening") or {}
    put("listening", 100 * li["correct"] / li["total"] if li.get("total") else None, "objective",
        correct=f"{li.get('correct', 0)}/{li.get('total', 0)}")

    obj_sf = 100 * g["construction_correct"] / g["construction_total"] if g.get("construction_total") else None
    ai_sf = _avg([r.get("sentence_formation") for r in ratings])
    s, b = combine(obj_sf, ai_sf)
    put("sentence_formation", s, b, construction_items=f"{g.get('construction_correct', 0)}/{g.get('construction_total', 0)}",
        spoken_rubric=_r(ai_sf))

    pron = [p for p in data.get("pronunciation", []) if p.get("basis") == "audio"]
    pron_feat = _avg([_avg([(p.get("scores") or {}).get(f) for f in PRON_SCORE_FEATURES]) for p in pron])
    accent_match = _avg([(p.get("scores") or {}).get("target_accent_match") for p in pron])
    put("pronunciation", pron_feat, "ai_estimate", recordings_analysed_with_audio=len(pron),
        target_accent_match=_r(accent_match),
        note=None if pron else "Requires an audio-capable model; transcript-only analysis cannot score pronunciation.")

    ratio = data.get("reading_match_ratio")
    obj_i = 100 * ratio if ratio is not None else None
    ai_i = _avg([(p.get("scores") or {}).get("intelligibility") for p in pron])
    s, b = combine(obj_i, ai_i)
    put("accent_intelligibility", s, b, reading_words_recognised=f"{round(100 * ratio)}%" if ratio is not None else None,
        audio_intelligibility=_r(ai_i))

    prof = data.get("professional_ratings", [])
    ai_p = _avg([_avg([r.get("clarity"), r.get("structure"), r.get("vocabulary")]) for r in prof])
    put("professional_communication", ai_p, "ai_estimate", scenarios_rated=len(prof))

    beh = _avg([r.get("confidence_behaviours") for r in ratings])
    tgt = data.get("target_seconds", [])
    mets = data.get("speech_metrics", [])
    completion = _avg([min(1.0, (m.get("duration_seconds") or 0) / t) * 100 for m, t in zip(mets, tgt) if t]) if tgt else None
    selfr = _avg([(x - 1) * 25 for x in data.get("self_confidence", []) if x])
    parts = [(beh, 0.4), (completion, 0.3), (selfr, 0.3)]
    avail = [(x, w) for x, w in parts if x is not None]
    conf = sum(x * w for x, w in avail) / sum(w for _, w in avail) if avail else None
    put("confidence", conf, "mixed" if len(avail) > 1 else ("self_report" if selfr is not None and len(avail) == 1 else "ai_estimate"),
        observable_behaviours=_r(beh), speaking_time_completion=_r(completion), self_report=_r(selfr),
        note="Confidence = observable speaking behaviours + self-report. It is not detected from voice emotion.")
    return out


def overall(skills: dict[str, dict]) -> float | None:
    v = _avg([s["score"] for s in skills.values()])
    return round(v, 1) if v is not None else None


def _r(x):
    return None if x is None else round(x, 1)
