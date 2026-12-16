"""Assessment engine: item selection, response capture, background speech processing, scoring, reports."""
from __future__ import annotations

import base64
import difflib
import logging
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..ai.agents import Agents
from ..ai.provider import AIError
from ..audio.analysis import speech_metrics
from ..audio.speech import SpeechError, analyse_pronunciation, recording_bytes, save_recording, transcribe
from ..content import assessment_bank as B
from ..content.curriculum_bank import ASSESSMENT_DAYS, FULL_FORM_KINDS
from ..db import SessionLocal
from ..models import (
    AIFeedback,
    Assessment,
    AssessmentResponse,
    GrammarMistake,
    Recording,
    SkillScore,
    SpeakingSession,
    SpellingMistake,
    SpellingWord,
    UserProfile,
    VocabularyItem,
)
from . import scoring
from .srs import levenshtein, normalise_answer

log = logging.getLogger("fluent90.assessment")
_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="assess")

SECTION_TITLES = {
    "intro": "About you", "speaking": "Spontaneous speaking", "vocabulary": "Everyday vocabulary",
    "spelling": "Spelling", "grammar": "Grammar", "listening": "Listening comprehension",
    "pronunciation": "Pronunciation", "professional": "Professional communication",
}
SPEECH_SECTIONS = {"speaking", "pronunciation", "professional"}


class AssessmentError(Exception):
    pass


# ------------------------------------------------------------------ item selection
def _usage(db: Session) -> Counter:
    """How often each item key was used in previous assessments (to rotate items)."""
    c: Counter = Counter()
    for (items,) in db.execute(select(Assessment.items)):
        for sec, lst in (items or {}).items():
            if isinstance(lst, list):
                for it in lst:
                    if isinstance(it, dict) and "key" in it:
                        c[it["key"]] += 1
    return c


def _stratified(pool: list, n: int, key_fn, level_fn, usage: Counter, rng: random.Random) -> list:
    """Pick n items keeping the pool's level distribution; least-used items first."""
    if n >= len(pool):
        sel = list(pool)
        rng.shuffle(sel)
        return sel
    by_level: dict[int, list] = {}
    for it in pool:
        by_level.setdefault(level_fn(it), []).append(it)
    quotas = {lv: round(n * len(items) / len(pool)) for lv, items in by_level.items()}
    while sum(quotas.values()) > n:
        quotas[max(quotas, key=quotas.get)] -= 1
    while sum(quotas.values()) < n:
        quotas[max(by_level, key=lambda lv: len(by_level[lv]) - quotas[lv])] += 1
    out = []
    for lv, items in by_level.items():
        ranked = sorted(items, key=lambda it: (usage[key_fn(it)], rng.random()))
        out.extend(ranked[: quotas[lv]])
    rng.shuffle(out)
    return out


def _missing_display(word: str, misspelling: str, rng: random.Random) -> str:
    hide = set()
    sm = difflib.SequenceMatcher(a=word.lower(), b=misspelling.lower())
    for op, i1, i2, _, _ in sm.get_opcodes():
        if op != "equal":
            hide.update(range(max(0, i1 - (1 if i1 == i2 else 0)), max(i2, i1 + 1)))
    vowels = [i for i, ch in enumerate(word) if ch.lower() in "aeiou" and 0 < i < len(word) - 1]
    rng.shuffle(vowels)
    target = max(2, round(len(word) * 0.35))
    for i in vowels:
        if len(hide) >= target:
            break
        hide.add(i)
    hide = {i for i in hide if 0 < i < len(word)}  # keep first letter as anchor
    return "".join("_" if i in hide else ch for i, ch in enumerate(word))


def build_items(db: Session, kind: str, seed: int) -> dict:
    rng = random.Random(seed)
    usage = _usage(db)
    full = kind in FULL_FORM_KINDS
    occurrence = db.scalar(select(func.count()).select_from(Assessment)) or 0
    items: dict = {"sections": (["intro"] if kind == "baseline" else []) +
                   ["speaking", "vocabulary", "spelling", "grammar", "listening", "pronunciation", "professional"]}

    slots = B.SPEAKING_FULL if full else B.SPEAKING_SHORT
    items["speaking"] = [{"key": f"speaking:{s}", "prompt": B.SPEAKING_SLOTS[s][occurrence % len(B.SPEAKING_SLOTS[s])],
                          "prep_seconds": 20, "target_seconds": 60} for s in slots]
    pslots = B.PROFESSIONAL_FULL if full else B.PROFESSIONAL_SHORT
    items["professional"] = [{"key": f"professional:{s}",
                              "prompt": B.PROFESSIONAL_SLOTS[s][occurrence % len(B.PROFESSIONAL_SLOTS[s])],
                              "prep_seconds": 30, "target_seconds": 75} for s in pslots]

    n_meaning, n_recall, n_usage, n_context = (12, 8, 5, 5) if full else (4, 3, 2, 1)
    vocab = []
    for w, meaning, distract, _lvl in _stratified(B.VOCAB_MEANING, n_meaning, lambda x: f"vm:{x[0]}", lambda x: x[3], usage, rng):
        opts = [meaning, *distract]
        rng.shuffle(opts)
        vocab.append({"key": f"vm:{w}", "type": "meaning", "prompt": f"What does “{w}” mean?", "word": w,
                      "options": opts, "answer": meaning})
    for sent, ans, distract, _lvl in _stratified(B.VOCAB_CONTEXT, n_context, lambda x: f"vc:{x[1]}", lambda x: x[3], usage, rng):
        opts = [ans, *distract]
        rng.shuffle(opts)
        vocab.append({"key": f"vc:{ans}", "type": "context", "prompt": sent, "options": opts, "answer": ans})
    for meaning, ans, alts, _lvl in _stratified(B.VOCAB_RECALL, n_recall, lambda x: f"vr:{x[1]}", lambda x: x[3], usage, rng):
        vocab.append({"key": f"vr:{ans}", "type": "recall", "prompt": meaning, "hint": f"Starts with “{ans[0]}”, {len(ans)} letters",
                      "answer": ans, "alts": alts})
    for w, _lvl in _stratified(B.VOCAB_USAGE, n_usage, lambda x: f"vu:{x[0]}", lambda x: x[1], usage, rng):
        vocab.append({"key": f"vu:{w}", "type": "usage", "prompt": f"Write a natural sentence using “{w}”.", "word": w})
    items["vocabulary"] = vocab

    types = list(B.SPELLING_TYPES_FULL if full else B.SPELLING_TYPES_SHORT)
    spell = []
    for (word, meaning, miss, sentence, _lvl), t in zip(
            _stratified(B.SPELLING, len(types), lambda x: f"sp:{x[0]}", lambda x: x[4], usage, rng), types):
        it = {"key": f"sp:{word}", "type": t, "answer": word, "meaning": meaning,
              "speak": base64.b64encode(word.encode()).decode()}
        if t == "listen":
            it["prompt"] = "Listen and type the word."
            it["context"] = sentence.replace(word, "____")
        elif t == "meaning":
            it["prompt"] = f"Write the word that means: {meaning}"
            it["hint"] = f"{len(word)} letters, starts with “{word[0]}”"
        elif t == "missing":
            it["prompt"] = "Fill in the missing letters and type the full word."
            it["display"] = _missing_display(word, miss, rng)
        elif t == "correct":
            it["prompt"] = "This word is misspelled. Type the correct spelling."
            it["display"] = miss
        else:
            it["prompt"] = "Listen to the word, then write a sentence that contains it."
        spell.append(it)
    items["spelling"] = spell

    gram = _stratified(list(enumerate(B.GRAMMAR)), 20 if full else 10, lambda x: f"g:{x[0]}", lambda x: x[1][5], usage, rng)
    items["grammar"] = [{"key": f"g:{i}", "category": c, "prompt": p, "options": o, "answer_index": a, "explanation": e}
                        for i, (c, p, o, a, e, _l) in gram]

    clips = _stratified(B.LISTENING, B.LISTENING_FULL if full else B.LISTENING_SHORT,
                        lambda x: f"l:{x['key']}", lambda x: x["level"], usage, rng)
    clips.sort(key=lambda c: c["level"])
    items["listening"] = [{"key": f"l:{c['key']}", "title": c["title"], "rate": c["rate"],
                           "lines": [{"speaker": s, "text": t} for s, t in c["lines"]],
                           "questions": [{"key": f"l:{c['key']}:{qi}", "question": q, "options": o, "answer_index": a, "type": ty}
                                         for qi, (q, o, a, ty) in enumerate(c["questions"])]} for c in clips]

    passage_idx = occurrence % len(B.READING_PASSAGES)
    items["pronunciation"] = [
        {"key": "pron:reading", "type": "reading", "prompt": "Read this passage aloud at a natural pace.",
         "text": B.READING_PASSAGES[passage_idx], "target_seconds": 45},
        {"key": "pron:spontaneous", "type": "spontaneous", "prep_seconds": 15, "target_seconds": 40,
         "prompt": B.SPONTANEOUS_PRONUNCIATION[occurrence % len(B.SPONTANEOUS_PRONUNCIATION)]},
    ]
    return items


SECRET_FIELDS = {"answer", "answer_index", "alts", "explanation"}


def sanitize_items(items: dict) -> dict:
    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items() if k not in SECRET_FIELDS}
        if isinstance(x, list):
            return [clean(v) for v in x]
        return x
    return clean(items)


# ------------------------------------------------------------------ lifecycle
def create(db: Session, kind: str, scheduled_day: int) -> Assessment:
    existing = db.scalar(select(Assessment).where(Assessment.scheduled_day == scheduled_day,
                                                  Assessment.kind == kind))
    if existing:
        return existing
    seed = random.randint(1, 10**9)
    a = Assessment(kind=kind, scheduled_day=scheduled_day, form="full" if kind in FULL_FORM_KINDS else "short",
                   form_seed=seed, items=build_items(db, kind, seed), progress={})
    db.add(a)
    db.commit()
    return a


def baseline(db: Session) -> Assessment | None:
    return db.scalar(select(Assessment).where(Assessment.kind == "baseline").order_by(Assessment.id))


def find_item(a: Assessment, section: str, key: str) -> dict:
    for it in a.items.get(section, []):
        if it["key"] == key:
            return it
        for q in it.get("questions", []):
            if q["key"] == key:
                return q
    raise AssessmentError(f"Unknown item {section}/{key}")


def _upsert_response(db: Session, a: Assessment, section: str, key: str) -> AssessmentResponse:
    r = db.scalar(select(AssessmentResponse).where(AssessmentResponse.assessment_id == a.id,
                                                   AssessmentResponse.section == section,
                                                   AssessmentResponse.item_key == key))
    if r is None:
        r = AssessmentResponse(assessment_id=a.id, section=section, item_key=key)
        db.add(r)
    return r


def answer(db: Session, a: Assessment, section: str, key: str, response: dict) -> None:
    """Store an objective/text answer. Correctness is computed now but not revealed until the report."""
    if a.status != "in_progress":
        raise AssessmentError("This assessment is already finished")
    it = find_item(a, section, key)
    r = _upsert_response(db, a, section, key)
    r.response = response
    val = str(response.get("value", ""))
    if section == "vocabulary":
        if it["type"] in ("meaning", "context"):
            r.is_correct = val == it["answer"]
        elif it["type"] == "recall":
            ans = normalise_answer(val)
            accepted = [it["answer"], *it.get("alts", [])]
            r.is_correct = any(ans == normalise_answer(x) or (len(x) >= 6 and levenshtein(ans, x) <= 1) for x in accepted)
        else:
            r.is_correct = None  # usage judged by AI at finalisation
    elif section == "spelling":
        word = it["answer"]
        if it["type"] == "sentence":
            toks = [t.strip(".,!?;:\"'()").lower() for t in val.split()]
            r.is_correct = word.lower() in toks
        else:
            r.is_correct = val.strip().lower() == word.lower()
    elif section == "grammar":
        r.is_correct = response.get("index") == it["answer_index"]
    elif section == "listening":
        r.is_correct = response.get("index") == it["answer_index"]
    r.score = None if r.is_correct is None else float(r.is_correct)
    db.commit()


def save_intro(db: Session, a: Assessment, data: dict) -> None:
    p = db.scalar(select(UserProfile)) or UserProfile()
    for f in ("name", "self_level", "uncomfortable_situations", "speaking_frequency", "thinking_language", "primary_goal"):
        if f in data:
            setattr(p, f, data[f])
    db.add(p)
    from ..models import LearningPreferences
    prefs = db.scalar(select(LearningPreferences)) or LearningPreferences()
    if data.get("daily_minutes"):
        prefs.daily_minutes = int(data["daily_minutes"])
    if data.get("reference_accent"):
        prefs.reference_accent = data["reference_accent"]
    if data.get("accent_goal") in ("clarity", "en-US", "en-GB"):
        prefs.accent_goal = data["accent_goal"]
    db.add(prefs)
    a.progress = {**a.progress, "intro": True}
    db.commit()


def complete_section(db: Session, a: Assessment, section: str) -> None:
    a.progress = {**(a.progress or {}), section: True}
    db.commit()


def submit_recording(db: Session, a: Assessment, section: str, key: str, wav: bytes,
                     self_confidence: int | None) -> AssessmentResponse:
    if a.status != "in_progress":
        raise AssessmentError("This assessment is already finished")
    if section not in SPEECH_SECTIONS:
        raise AssessmentError("Recordings are only accepted for speaking sections")
    find_item(a, section, key)
    rec, metrics = save_recording(db, wav, kind="assessment")
    if metrics.is_silent:
        raise SpeechError("No speech was detected in the recording. Please check your microphone and record again.")
    r = _upsert_response(db, a, section, key)
    r.recording_id = rec.id
    r.response = {"self_confidence": self_confidence}
    r.analysis = {"state": "processing", "audio": metrics.to_dict()}
    db.commit()
    _run_bg(_process_speech_bg, a.id, r.id)
    return r


def retry_processing(db: Session, a: Assessment) -> int:
    n = 0
    for r in db.scalars(select(AssessmentResponse).where(AssessmentResponse.assessment_id == a.id,
                                                         AssessmentResponse.recording_id.is_not(None))):
        if (r.analysis or {}).get("state") == "error":
            r.analysis = {**r.analysis, "state": "processing", "error": None}
            db.commit()
            _run_bg(_process_speech_bg, a.id, r.id)
            n += 1
    return n


def _run_bg(fn, *args) -> None:
    import os
    if os.environ.get("FLUENT90_SYNC_GENERATION") == "1":
        fn(*args)
    else:
        _executor.submit(fn, *args)


def _process_speech_bg(assessment_id: int, response_id: int) -> None:
    db = SessionLocal()
    try:
        process_speech(db, assessment_id, response_id)
    except Exception as e:  # pragma: no cover - logged and surfaced to UI
        log.exception("speech processing failed")
        r = db.get(AssessmentResponse, response_id)
        if r:
            r.analysis = {**(r.analysis or {}), "state": "error", "error": str(e)}
            db.commit()
    finally:
        db.close()


def process_speech(db: Session, assessment_id: int, response_id: int, provider=None) -> None:
    from ..audio.analysis import AudioMetrics

    a = db.get(Assessment, assessment_id)
    r = db.get(AssessmentResponse, response_id)
    it = find_item(a, r.section, r.item_key)
    rec = db.get(Recording, r.recording_id)
    audio = AudioMetrics(**r.analysis["audio"])
    analysis = {"audio": r.analysis["audio"]}
    try:
        if r.section == "pronunciation":
            pr = analyse_pronunciation(db, rec, audio, reference_text=it.get("text"), focus="assessment",
                                       assessment_id=a.id, provider=provider)
            analysis["pronunciation"] = {"basis": pr.analysis_basis, "scores": pr.scores,
                                         "word_match_ratio": pr.word_match_ratio, "feedback": pr.feedback}
            if it["type"] == "spontaneous":
                tr = transcribe(db, rec, provider)
                analysis["transcript"] = tr.text
                analysis["metrics"] = speech_metrics(tr.text, audio)
        else:
            tr = transcribe(db, rec, provider)
            metrics = speech_metrics(tr.text, audio)
            analysis.update(transcript=tr.text, transcription_source=tr.source, metrics=metrics)
            db.add(SpeakingSession(recording_id=rec.id, transcription_id=tr.id, context="assessment",
                                   assessment_id=a.id, learning_day=a.scheduled_day, prompt=it["prompt"],
                                   duration_seconds=audio.duration_seconds, speech_seconds=metrics["speech_seconds"],
                                   word_count=metrics["word_count"], speaking_rate_wpm=metrics["speaking_rate_wpm"],
                                   filler_count=metrics["filler_count"], fillers_per_minute=metrics["fillers_per_minute"],
                                   filler_percentage=metrics["filler_percentage"], metrics=metrics))
            criteria = ("professional workplace communication: clarity, logical structure, appropriate vocabulary"
                        if r.section == "professional" else "everyday spontaneous speaking")
            rating, model = Agents(db, provider).rate_assessment_response(it["prompt"], tr.text, metrics, criteria)
            analysis["rating"] = rating.model_dump()
            db.add(AIFeedback(kind=f"assessment:{r.section}", assessment_id=a.id, model=model,
                              analysis_basis="transcript", payload=rating.model_dump()))
        analysis["state"] = "done"
    except (AIError, SpeechError) as e:
        analysis.update(state="error", error=str(e))
    r.analysis = analysis
    db.commit()


# ------------------------------------------------------------------ state for the UI
def state(db: Session, a: Assessment) -> dict:
    responses = db.scalars(select(AssessmentResponse).where(AssessmentResponse.assessment_id == a.id)).all()
    resp = {f"{r.section}|{r.item_key}": {
        "response": r.response, "recording_id": r.recording_id,
        "processing": (r.analysis or {}).get("state"), "error": (r.analysis or {}).get("error"),
    } for r in responses}
    return {
        "id": a.id, "kind": a.kind, "form": a.form, "scheduled_day": a.scheduled_day, "status": a.status,
        "sections": [{"key": s, "title": SECTION_TITLES[s], "completed": bool((a.progress or {}).get(s))}
                     for s in a.items["sections"]],
        "items": sanitize_items({k: v for k, v in a.items.items() if k != "sections"}),
        "responses": resp, "started_at": a.started_at.isoformat(),
        "completed_at": a.completed_at.isoformat() if a.completed_at else None,
        "report": a.report if a.status == "completed" else None,
        # a failed background scoring run returns the assessment to in_progress with the reason
        "error": (a.report or {}).get("error") if a.status != "completed" else None,
    }


# ------------------------------------------------------------------ finalisation & scoring
def finalize(db: Session, a: Assessment, provider=None) -> Assessment:
    if a.status == "completed":
        return a
    missing = [s for s in a.items["sections"] if not (a.progress or {}).get(s)]
    if missing:
        raise AssessmentError(f"Please complete all sections first: {', '.join(SECTION_TITLES[m] for m in missing)}")
    responses = db.scalars(select(AssessmentResponse).where(AssessmentResponse.assessment_id == a.id)).all()
    if any((r.analysis or {}).get("state") == "processing" for r in responses):
        raise AssessmentError("Some recordings are still being analysed. Please wait a moment.")
    a.status = "scoring"
    db.commit()
    agents = Agents(db, provider)
    by_sec: dict[str, list[AssessmentResponse]] = {}
    for r in responses:
        by_sec.setdefault(r.section, []).append(r)

    warnings: list[str] = []
    # vocabulary usage (AI judged, batch)
    usage = [r for r in by_sec.get("vocabulary", []) if r.item_key.startswith("vu:")]
    usage_points: int | None = 0 if usage else None
    if usage:
        try:
            judg = agents.judge_vocab_assessment([{"index": i, "word": r.item_key[3:], "sentence": r.response.get("value", "")}
                                                  for i, r in enumerate(usage)])
            jmap = {j.index: j for j in judg}
            for i, r in enumerate(usage):
                j = jmap.get(i)
                pts = max(0, min(2, j.score)) if j else 0
                r.score, r.is_correct = pts, pts == 2
                r.analysis = {"feedback": j.feedback if j else ""}
                usage_points += pts
        except AIError as e:
            usage_points = None
            warnings.append(f"Vocabulary usage sentences could not be AI-judged: {e}")

    def cnt(sec, pred=lambda r: True):
        rs = [r for r in by_sec.get(sec, []) if pred(r)]
        return sum(1 for r in rs if r.is_correct), rs

    vm_c, vm = cnt("vocabulary", lambda r: r.item_key[:3] in ("vm:", "vc:"))
    vr_c, vr = cnt("vocabulary", lambda r: r.item_key.startswith("vr:"))
    n_vm = len([i for i in a.items["vocabulary"] if i["type"] in ("meaning", "context")])
    n_vr = len([i for i in a.items["vocabulary"] if i["type"] == "recall"])
    sp_c, _ = cnt("spelling")
    g_c, _ = cnt("grammar")
    construction_keys = {i["key"] for i in a.items["grammar"] if i["category"] in ("sentence_construction", "questions")}
    gc_c, _ = cnt("grammar", lambda r: r.item_key in construction_keys)
    li_c, _ = cnt("listening")
    n_listen = sum(len(c["questions"]) for c in a.items["listening"])

    speech_metrics_list, targets, ratings, prof_ratings, selfconf, pron = [], [], [], [], [], []
    reading_ratio = None
    for sec in ("speaking", "professional"):
        for r in by_sec.get(sec, []):
            an = r.analysis or {}
            if an.get("state") == "error":
                warnings.append(f"{SECTION_TITLES[sec]} recording could not be analysed: {an.get('error')}")
            if an.get("metrics"):
                speech_metrics_list.append(an["metrics"])
                targets.append(find_item(a, sec, r.item_key).get("target_seconds", 60))
            if an.get("rating"):
                (prof_ratings if sec == "professional" else ratings).append(an["rating"])
            if (r.response or {}).get("self_confidence"):
                selfconf.append(int(r.response["self_confidence"]))
    for r in by_sec.get("pronunciation", []):
        an = r.analysis or {}
        if an.get("pronunciation"):
            pron.append(an["pronunciation"])
            if r.item_key == "pron:reading":
                reading_ratio = an["pronunciation"].get("word_match_ratio")
        if an.get("state") == "error":
            warnings.append(f"Pronunciation recording could not be analysed: {an.get('error')}")

    evidence = {
        "speech_metrics": speech_metrics_list, "target_seconds": targets, "ratings": ratings,
        "professional_ratings": prof_ratings, "self_confidence": selfconf,
        "vocab": {"mcq_correct": vm_c, "mcq_total": n_vm, "recall_correct": vr_c, "recall_total": n_vr,
                  "usage_points": usage_points, "usage_total": len(usage) if usage_points is not None else 0},
        "spelling": {"correct": sp_c, "total": len(a.items["spelling"])},
        "grammar": {"correct": g_c, "total": len(a.items["grammar"]), "construction_correct": gc_c,
                    "construction_total": len(construction_keys)},
        "listening": {"correct": li_c, "total": n_listen},
        "pronunciation": pron, "reading_match_ratio": reading_ratio,
    }
    skills = scoring.score_assessment(evidence)
    db.query(SkillScore).filter(SkillScore.assessment_id == a.id).delete()
    for sk, v in skills.items():
        db.add(SkillScore(assessment_id=a.id, skill=sk, score=v["score"], basis=v["basis"], evidence=v["evidence"]))

    report = _build_report(a, skills, by_sec, ratings + prof_ratings, speech_metrics_list, pron, warnings)
    report["self_confidence_avg"] = round(sum(selfconf) / len(selfconf), 2) if selfconf else None

    # Compare with baseline (and previous assessment) — scores are fixed; AI only explains.
    base = baseline(db)
    if base and base.id != a.id and base.status == "completed":
        report["comparison"] = compare(db, base, a, skills_after=skills, explain=True, provider=provider)
    a.report = report
    a.status = "completed"
    a.completed_at = datetime.now()
    db.commit()
    _seed_weaknesses(db, a, by_sec)
    return a


def _build_report(a, skills, by_sec, all_ratings, mets, pron, warnings) -> dict:
    scored = {k: v for k, v in skills.items() if v["score"] is not None}
    ranked = sorted(scored, key=lambda k: scored[k]["score"])
    fillers = Counter()
    for m in mets:
        fillers.update(m.get("fillers") or {})
    total_min = sum(m.get("duration_seconds") or 0 for m in mets) / 60
    gram_errors = [g for r in all_ratings for g in r.get("grammar_errors", [])]
    cat_counts = Counter((g.get("category") or "other").lower() for g in gram_errors)
    for r in by_sec.get("grammar", []):
        if r.is_correct is False:
            cat_counts[find_item(a, "grammar", r.item_key)["category"]] += 1
    spelling_mistakes = [{"word": find_item(a, "spelling", r.item_key)["answer"], "attempt": (r.response or {}).get("value", ""),
                          "type": find_item(a, "spelling", r.item_key)["type"]}
                         for r in by_sec.get("spelling", []) if r.is_correct is False]
    vocab_gaps = []
    for r in by_sec.get("vocabulary", []):
        if r.is_correct is False:
            it = find_item(a, "vocabulary", r.item_key)
            vocab_gaps.append(it.get("word") or it.get("answer"))
    vocab_gaps += [g for r in all_ratings for g in r.get("vocabulary_gaps", [])][:8]
    pron_weak = [w for p in pron for w in (p.get("feedback") or {}).get("word_issues", [])][:10]
    grammar_wrong = []
    for r in by_sec.get("grammar", []):
        if r.is_correct is False:
            it = find_item(a, "grammar", r.item_key)
            grammar_wrong.append({"prompt": it["prompt"], "your_answer": it["options"][r.response.get("index")] if isinstance(r.response.get("index"), int) else None,
                                  "correct": it["options"][it["answer_index"]], "explanation": it["explanation"], "category": it["category"]})
    listening_wrong = []
    for r in by_sec.get("listening", []):
        if r.is_correct is False:
            q = find_item(a, "listening", r.item_key)
            listening_wrong.append({"question": q["question"], "correct": q["options"][q["answer_index"]], "type": q["type"]})
    return {
        "overall": scoring.overall(skills),
        "skills": skills,
        "strongest": ranked[::-1][:3],
        "weakest": ranked[:3],
        "frequent_grammar_issues": [{"category": c, "count": n} for c, n in cat_counts.most_common(6)],
        "grammar_examples": gram_errors[:8],
        "grammar_test_mistakes": grammar_wrong,
        "fillers": {"total": sum(fillers.values()), "per_minute": round(sum(fillers.values()) / total_min, 2) if total_min else None,
                    "top": fillers.most_common(6), "speaking_minutes": round(total_min, 2)},
        "spelling_mistakes": spelling_mistakes,
        "vocabulary_gaps": list(dict.fromkeys(vocab_gaps)),
        "pronunciation_weaknesses": pron_weak,
        "pronunciation_basis": "audio" if any(p.get("basis") == "audio" for p in pron) else "transcript",
        "listening_mistakes": listening_wrong,
        "speaking_feedback": [{"strengths": r.get("strengths", []), "improvements": r.get("improvements", [])} for r in all_ratings],
        "focus_areas": [scoring.SKILL_LABELS[k] for k in ranked[:3]],
        "warnings": warnings,
    }


def _seed_weaknesses(db: Session, a: Assessment, by_sec) -> None:
    """Feed assessment mistakes into the spaced-repetition queues (adaptive training)."""
    today = date.today()
    lookup = {w[0]: w for w in B.SPELLING}
    for r in by_sec.get("spelling", []):
        if r.is_correct is False:
            word = find_item(a, "spelling", r.item_key)["answer"]
            sw = db.scalar(select(SpellingWord).where(SpellingWord.word == word))
            if not sw:
                sw = SpellingWord(word=word, meaning=lookup.get(word, (word, ""))[1], due_date=today)
                db.add(sw)
                db.flush()
            sw.wrong_count += 1
            sw.due_date = today
            db.add(SpellingMistake(word_id=sw.id, attempt=(r.response or {}).get("value", "")[:200],
                                   error_pattern="assessment"))
    meanings = {w[0]: w[1] for w in B.VOCAB_MEANING} | {w[1]: w[0] for w in B.VOCAB_RECALL}
    seen: set[str] = set()
    for r in by_sec.get("vocabulary", []):
        if r.is_correct is False:
            it = find_item(a, "vocabulary", r.item_key)
            word = it.get("word") or it.get("answer")
            if word and word.lower() not in seen and not db.scalar(select(VocabularyItem).where(VocabularyItem.word == word)):
                seen.add(word.lower())
                db.add(VocabularyItem(word=word, meaning=meanings.get(word, ""), source="assessment_gap",
                                      status="learning", due_date=today, first_seen_day=a.scheduled_day))
    for sec in ("speaking", "professional"):
        for r in by_sec.get(sec, []):
            for g in ((r.analysis or {}).get("rating") or {}).get("grammar_errors", [])[:3]:
                if g.get("original") and g.get("corrected"):
                    db.add(GrammarMistake(category=(g.get("category") or "other").lower()[:60], original=g["original"],
                                          corrected=g["corrected"], explanation=g.get("explanation", ""),
                                          source="assessment", learning_day=a.scheduled_day, due_date=today))
    db.commit()


def compare(db: Session, before: Assessment, after: Assessment, skills_after: dict | None = None,
            explain: bool = False, provider=None) -> dict:
    def scores(a, override=None):
        if override:
            return {k: v for k, v in override.items()}
        return {s.skill: {"score": s.score, "basis": s.basis, "evidence": s.evidence}
                for s in db.scalars(select(SkillScore).where(SkillScore.assessment_id == a.id))}
    sb, sa = scores(before), scores(after, skills_after)
    rows = []
    for sk in scoring.SKILLS:
        b, c = (sb.get(sk) or {}).get("score"), (sa.get(sk) or {}).get("score")
        rows.append({"skill": sk, "label": scoring.SKILL_LABELS[sk], "before": b, "after": c,
                     "change": round(c - b, 1) if b is not None and c is not None else None,
                     "basis_before": (sb.get(sk) or {}).get("basis"), "basis_after": (sa.get(sk) or {}).get("basis")})
    ob = scoring.overall(sb) if sb else None
    oa = scoring.overall(sa) if sa else None
    out = {"before_id": before.id, "after_id": after.id, "before_day": before.scheduled_day,
           "after_day": after.scheduled_day, "overall_before": ob, "overall_after": oa,
           "overall_change": round(oa - ob, 1) if ob is not None and oa is not None else None,
           "skills": rows, "comparable": before.form == after.form,
           "note": None if before.form == after.form else
           "Short-form checkpoint compared with a full assessment: fewer items, so small changes may be noise."}
    if explain:
        try:
            ev = lambda s: {k: {"score": v.get("score"), "basis": v.get("basis"), "evidence": v.get("evidence")} for k, v in s.items()}
            res = Agents(db, provider).compare_progress({"day": before.scheduled_day, "skills": ev(sb)},
                                                        {"day": after.scheduled_day, "skills": ev(sa)})
            out["explanation"] = res.model_dump()
        except AIError as e:
            out["explanation_error"] = str(e)
    return out


def latest_completed(db: Session) -> Assessment | None:
    return db.scalar(select(Assessment).where(Assessment.status == "completed").order_by(Assessment.completed_at.desc()))


def kind_for_day(day: int) -> str | None:
    return ASSESSMENT_DAYS.get(day)


def recording_for(db: Session, rec_id: int) -> bytes:
    return recording_bytes(db.get(Recording, rec_id))
