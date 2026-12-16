"""Daily task engine: content generation and grading for each task type.

Content keys starting with "_" are private (answers) and never sent to the browser.
A task is only completed when its required activity has actually been done.
"""
from __future__ import annotations

import base64
import logging
import random
import threading
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..ai.agents import Agents
from ..ai.provider import AIError
from ..audio.speech import (
    SpeechError,
    analyse_pronunciation,
    analyse_speaking,
    record_grammar_mistakes,
    save_recording,
    transcribe,
)
from ..content import curriculum_bank as C
from ..models import (
    AIFeedback,
    ConversationMessage,
    DailyTask,
    GrammarMistake,
    LearningPreferences,
    PlanDay,
    SkillScore,
    SpeakingSession,
    SpellingAttempt,
    SpellingMistake,
    SpellingWord,
    VocabularyItem,
    VocabularyReview,
)
from .srs import levenshtein, normalise_answer, sm2

log = logging.getLogger("fluent90.tasks")

TASK_TITLES = {
    "assessment": "Checkpoint assessment", "vocabulary": "Vocabulary", "spelling": "Spelling practice",
    "speaking": "Speaking practice", "pronunciation": "Pronunciation & accent", "listening": "Listening",
    "grammar": "Grammar & sentence formation", "conversation": "AI conversation",
}
DAILY_ORDER = ["vocabulary", "spelling", "speaking", "pronunciation", "listening", "grammar", "conversation"]
ASSESSMENT_DAY_ORDER = ["assessment", "vocabulary", "spelling"]


class TaskError(Exception):
    pass


def public_content(content: dict) -> dict:
    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items() if not k.startswith("_")}
        if isinstance(x, list):
            return [clean(v) for v in x]
        return x
    return clean(content)


def level_hint(db: Session) -> str:
    latest = db.scalar(select(func.avg(SkillScore.score)).where(
        SkillScore.assessment_id == select(func.max(SkillScore.assessment_id)).scalar_subquery()))
    if latest is None:
        return "intermediate"
    return ("elementary" if latest < 40 else "pre-intermediate" if latest < 60 else
            "intermediate" if latest < 75 else "upper-intermediate")


def recurring_grammar(db: Session, limit: int = 8) -> list[dict]:
    rows = db.execute(select(GrammarMistake.category, func.count()).where(GrammarMistake.resolved.is_(False))
                      .group_by(GrammarMistake.category).order_by(func.count().desc()).limit(limit)).all()
    out = []
    for cat, n in rows:
        ex = db.scalar(select(GrammarMistake).where(GrammarMistake.category == cat).order_by(GrammarMistake.id.desc()))
        out.append({"category": cat, "count": n, "example": {"original": ex.original, "corrected": ex.corrected}})
    return out


def _b64(s: str) -> str:
    return base64.b64encode(s.encode()).decode()


# ================================================================== generation
# ================================================================== ahead-of-time preparation
# The slow AI-generated parts of a day are prepared one day ahead (in the background, while you do the
# current day). Personal parts — due reviews, your own mistakes, tricky words, adapted amounts — are
# added at the moment the day starts, so the latest results still shape it.
PREP_MAX = {"vocab": 10, "spelling": 15, "grammar": 10}
CATEGORY_MIX = {1: "60% everyday, 30% conversational, 10% professional", 2: "40% everyday, 40% conversational, 20% professional",
                3: "20% everyday, 30% conversational, 50% professional"}


def _prep_key(day: int) -> str:
    return f"prepared_day:{day}"


def prepared_for(db: Session, day: int) -> dict:
    from ..ai.config_store import get_setting
    return get_setting(db, _prep_key(day)) or {}


def _consume_prepared(db: Session, day: int, part: str) -> None:
    from ..ai.config_store import set_setting
    prep = prepared_for(db, day)
    if part in prep:
        prep.pop(part)
        set_setting(db, _prep_key(day), prep)


def prepare_day(db: Session, pd: PlanDay, agents: Agents) -> dict:
    """Generate the AI-heavy content for a future day. Each part is independent; failures are skipped
    (that part is then generated live when the day starts)."""
    from ..ai.config_store import set_setting

    lvl = level_hint(db)
    em = pd.emphasis or {}
    out: dict = dict(prepared_for(db, pd.day_number))
    parts = ["vocabulary", "spelling"] if pd.assessment_kind else ["vocabulary", "spelling", "listening", "grammar"]
    for part in parts:
        if part in out:
            continue
        try:
            if part == "vocabulary":
                _backfill_word_details(db, list(db.scalars(select(VocabularyItem).where(VocabularyItem.example == ""))),
                                       pd, agents, lvl)
                known = list(db.scalars(select(VocabularyItem.word)))
                cards = agents.generate_words(PREP_MAX["vocab"], pd.vocab_theme, pd.phase_number, lvl, known,
                                              CATEGORY_MIX[pd.phase_number])
                out[part] = {"cards": [c.model_dump() for c in cards]}
            elif part == "spelling":
                exclude = list(db.scalars(select(SpellingWord.word)))
                out[part] = {"words": [w.model_dump() for w in agents.generate_spelling(PREP_MAX["spelling"], lvl, exclude)]}
            elif part == "listening":
                out[part] = _listening_content(pd, em, agents)
            elif part == "grammar":
                gen = agents.generate_grammar(PREP_MAX["grammar"], pd.grammar_focus, recurring_grammar(db), pd.phase_number, lvl)
                out[part] = {"items": [g.model_dump() for g in gen]}
        except (AIError, TaskError) as e:
            log.warning("preparing day %s %s failed (will generate live): %s", pd.day_number, part, e)
        set_setting(db, _prep_key(pd.day_number), out)
    return out


def _backfill_word_details(db: Session, gaps: list, pd: PlanDay, agents: Agents, lvl: str) -> None:
    """Words added from assessment gaps only have a meaning; fill in example, pronunciation, usage."""
    if not gaps:
        return
    try:
        fill = agents.generate_words(len(gaps), "fill details for these exact words: " + ", ".join(g.word for g in gaps),
                                     pd.phase_number, lvl, [], "any")
    except AIError:
        return
    by = {c.word.lower(): c for c in fill}
    for g in gaps:
        c = by.get(g.word.lower())
        if c:
            g.meaning = g.meaning or c.meaning
            g.part_of_speech, g.pronunciation, g.example, g.usage, g.synonyms = (
                c.part_of_speech, c.pronunciation, c.example, c.usage, c.synonyms)
    db.commit()


def _listening_content(pd: PlanDay, em: dict, agents: Agents) -> dict:
    diff, fmts, words, rate = C.LISTENING_PROGRESSION[pd.phase_number]
    prog = ((pd.day_number - 1) % 30) / 29
    rate = round(rate + 0.08 * prog, 2)
    ex = agents.generate_listening(pd.listening_focus, diff, fmts[pd.day_number % len(fmts)],
                                   int(words * (1 + 0.3 * prog)), em.get("listening_questions", 4))
    return {"title": ex.title, "context": ex.context, "rate": rate,
            "lines": [l.model_dump() for l in ex.lines],
            "questions": [{"question": q.question, "options": q.options, "type": q.type} for q in ex.questions],
            "_answers": [{"answer_index": q.answer_index, "explanation": q.explanation} for q in ex.questions]}


def generate(db: Session, task: DailyTask, pd: PlanDay, agents: Agents) -> dict:
    from ..ai import schemas as AS
    from .daily import today as day_today

    em = pd.emphasis or {}
    today = day_today()
    lvl = level_hint(db)
    t = task.task_type
    prep = prepared_for(db, pd.day_number)

    if t == "vocabulary":
        due = db.scalars(select(VocabularyItem).where(VocabularyItem.due_date <= today, VocabularyItem.status != "known")
                         .order_by(VocabularyItem.due_date).limit(em.get("vocab_review_max", 12))).all()
        known = list(db.scalars(select(VocabularyItem.word)))
        known_l = {k.lower() for k in known}
        n_new = em.get("vocab_new", 6) if pd.assessment_kind is None else 3
        cards = [AS.WordCard(**c) for c in prep.get("vocabulary", {}).get("cards", [])
                 if c["word"].strip().lower() not in known_l][:n_new]
        if len(cards) < max(3, n_new // 2):  # nothing (usable) prepared: generate live
            cards = agents.generate_words(n_new, pd.vocab_theme, pd.phase_number, lvl, known, CATEGORY_MIX[pd.phase_number])
        new_ids = []
        for c in cards:
            vi = VocabularyItem(word=c.word.strip(), meaning=c.meaning, part_of_speech=c.part_of_speech,
                                pronunciation=c.pronunciation, example=c.example, usage=c.usage, synonyms=c.synonyms,
                                category=c.category, first_seen_day=pd.day_number, status="new", due_date=today)
            db.add(vi)
            db.flush()
            new_ids.append(vi.id)
        # backfill missing details for assessment-gap words (normally already done the day before)
        _backfill_word_details(db, [d for d in due if not d.example], pd, agents, lvl)
        db.commit()
        _consume_prepared(db, pd.day_number, "vocabulary")
        return {"theme": pd.vocab_theme, "new_ids": new_ids, "review_ids": [d.id for d in due]}

    if t == "spelling":
        n = em.get("spelling_items", 10) if pd.assessment_kind is None else 6
        due = db.scalars(select(SpellingWord).where(SpellingWord.due_date <= today, SpellingWord.mastered.is_(False))
                         .order_by(SpellingWord.due_date).limit(max(3, n // 2))).all()
        words = list(due)
        need = n - len(words)
        if need > 0:
            exclude = list(db.scalars(select(SpellingWord.word)))
            ex_l = {e.lower() for e in exclude}
            ready = [AS.SpellingItem(**w) for w in prep.get("spelling", {}).get("words", [])
                     if w["word"].strip().lower() not in ex_l][:need]
            if len(ready) < need:
                ready += agents.generate_spelling(need - len(ready), lvl, exclude + [r.word for r in ready])
            for it in ready:
                sw = SpellingWord(word=it.word.strip(), meaning=it.meaning_clue, memory_tip=it.memory_tip, due_date=today)
                db.add(sw)
                db.flush()
                sw._miss = it.common_misspelling  # transient
                sw._sentence = it.example_sentence
                words.append(sw)
        db.commit()
        types = ["listen", "meaning", "missing", "correct", "dictation", "sentence"]
        rng = random.Random(task.id)
        items, answers = [], {}
        from ..content.assessment_bank import SPELLING as BANK
        bank_sentences = {w[0].lower(): w[3] for w in BANK}
        for i, sw in enumerate(words):
            ty = types[i % len(types)]
            sentence = getattr(sw, "_sentence", "") or bank_sentences.get(sw.word.lower(), "")
            if ty == "dictation" and sw.word.lower() not in sentence.lower():
                ty = "listen"
            miss = getattr(sw, "_miss", None) or _fake_misspelling(sw.word, rng)
            key = f"w{sw.id}"
            it = {"key": key, "type": ty, "meaning": sw.meaning, "speak": _b64(sw.word), "review": sw in due}
            if ty == "missing":
                from .assessment import _missing_display
                it["display"] = _missing_display(sw.word, miss, rng)
            elif ty == "correct":
                it["display"] = miss if miss.lower() != sw.word.lower() else _fake_misspelling(sw.word, rng)
            elif ty == "meaning":
                it["hint"] = f"{len(sw.word)} letters, starts with “{sw.word[0]}”"
            elif ty == "dictation":
                it["speak_sentence"] = _b64(sentence)
            items.append(it)
            answers[key] = {"word": sw.word, "word_id": sw.id}
        rng.shuffle(items)
        _consume_prepared(db, pd.day_number, "spelling")
        return {"items": items, "_answers": answers}

    if t == "speaking":
        topic = dict(pd.speaking_topic)
        return {"topic": topic, "target_seconds": em.get("speaking_seconds", pd.speaking_seconds),
                "no_preparation": topic.get("kind") in ("unprepared", "challenge"),
                "filler_drill": bool(em.get("filler_drill")),
                "tips": _speaking_tips(pd.phase_number, topic.get("kind"), bool(em.get("filler_drill")))}

    if t == "pronunciation":
        name, guidance, targets = next((p for p in C.PRONUNCIATION + C.AMERICAN_PRONUNCIATION if p[0] == pd.pronunciation_focus),
                                       C.PRONUNCIATION[0])
        n = em.get("pronunciation_targets", 4)
        # mix in words that were unclear in previous recordings (personal weak words)
        from ..models import PronunciationRecord
        weak = []
        for pr in db.scalars(select(PronunciationRecord).order_by(PronunciationRecord.id.desc()).limit(10)):
            for wi in (pr.feedback or {}).get("word_issues", [])[:2]:
                if wi.get("word") and wi["word"] not in weak and len(wi["word"]) > 2:
                    weak.append(wi["word"])
        chosen = list(targets[:n])
        if weak and n >= 4:
            chosen[-1] = "Your tricky words: " + ", ".join(weak[:4])
        goal = prefs(db).accent_goal or "clarity"
        return {"focus": name, "guidance": guidance, "targets": chosen, "accent_goal": goal,
                "american_drill": any(p[0] == name for p in C.AMERICAN_PRONUNCIATION)}

    if t == "listening":
        content = prep.get("listening") or _listening_content(pd, em, agents)
        _consume_prepared(db, pd.day_number, "listening")
        return content

    if t == "grammar":
        n = em.get("grammar_items", 6)
        reviews = db.scalars(select(GrammarMistake).where(GrammarMistake.resolved.is_(False), GrammarMistake.due_date <= today)
                             .order_by(GrammarMistake.due_date, GrammarMistake.id.desc()).limit(em.get("grammar_review_max", 3))).all()
        want = max(3, n - len(reviews))
        gen = [AS.GrammarItem(**g) for g in prep.get("grammar", {}).get("items", [])][:want]
        if len(gen) < want:
            gen = agents.generate_grammar(want, pd.grammar_focus, recurring_grammar(db), pd.phase_number, lvl)
        items, answers = [], []
        for g in gen:
            items.append({"type": g.type, "category": g.category, "prompt": g.prompt, "options": g.options})
            answers.append({"answer": g.answer, "acceptable": g.acceptable_answers, "explanation": g.explanation})
        for r in reviews:
            items.append({"type": "correct_sentence", "category": r.category, "review": True,
                          "prompt": f"You said: “{r.original}”. Say it correctly."})
            answers.append({"answer": r.corrected, "acceptable": [r.corrected], "explanation": r.explanation,
                            "mistake_id": r.id})
        _consume_prepared(db, pd.day_number, "grammar")
        return {"focus": pd.grammar_focus, "items": items, "_answers": answers}

    if t == "conversation":
        return {"scenario": pd.conversation_scenario, "min_turns": em.get("conversation_min_turns", 6)}

    if t == "assessment":
        from . import assessment as A
        a = A.create(db, pd.assessment_kind, pd.day_number)
        return {"assessment_id": a.id, "kind": pd.assessment_kind, "form": a.form}
    raise TaskError(f"Unknown task type {t}")


def _fake_misspelling(word: str, rng: random.Random) -> str:
    w = list(word)
    for i in range(1, len(w) - 1):
        if w[i] == w[i + 1]:
            return word[:i] + word[i + 1:]
    swaps = [("ie", "ei"), ("ei", "ie"), ("ent", "ant"), ("ance", "ence"), ("ence", "ance"), ("able", "ible")]
    for a, b in swaps:
        if a in word:
            return word.replace(a, b, 1)
    i = rng.randrange(1, max(2, len(word) - 1))
    return word[:i] + word[i] + word[i:] if len(word) > 3 else word + "e"


def _speaking_tips(phase: int, kind: str | None, filler_drill: bool) -> list[str]:
    tips = []
    if filler_drill:
        tips.append("Filler drill: whenever you feel an 'umm' coming, close your mouth and pause silently for one "
                    "second instead. A pause sounds confident; a filler sounds unsure.")
    if kind in ("unprepared", "challenge"):
        tips.append("Don't stop to search for the perfect word — use a simpler word and keep going.")
    if kind == "story":
        tips.append("Use time markers: first, then, after that, eventually, in the end.")
    if kind == "opinion":
        tips.append("Structure: your opinion → two reasons with examples → short conclusion.")
    if kind == "explain" or phase == 3:
        tips.append("Signpost: 'There are three parts to this…', 'The main issue is…', 'To sum up…'.")
    if phase == 1:
        tips.append("Think in English: describe things in simple sentences rather than translating long sentences.")
    return tips


# ================================================================== vocabulary
def vocabulary_view(db: Session, task: DailyTask) -> dict:
    ids = task.content.get("new_ids", []) + task.content.get("review_ids", [])
    items = {v.id: v for v in db.scalars(select(VocabularyItem).where(VocabularyItem.id.in_(ids)))}

    def card(i, review):
        v = items.get(i)
        if not v:
            return None
        return {"id": v.id, "word": v.word, "meaning": v.meaning, "part_of_speech": v.part_of_speech,
                "pronunciation": v.pronunciation, "example": v.example, "usage": v.usage, "synonyms": v.synonyms,
                "category": v.category, "review": review, "status": v.status}
    new = [c for c in (card(i, False) for i in task.content.get("new_ids", [])) if c]
    rev = [c for c in (card(i, True) for i in task.content.get("review_ids", [])) if c]
    quiz = []
    for c in new + rev:
        quiz.append({"item_id": c["id"], "type": "recall", "prompt": c["meaning"],
                     "hint": f"{len(c['word'])} letters, starts with “{c['word'][0]}”"})
    for c in new[:3]:
        quiz.append({"item_id": c["id"], "type": "usage", "prompt": f"Write a sentence using “{c['word']}”.", "word": c["word"]})
    return {"new_words": new, "review_words": rev, "quiz": quiz}


def vocabulary_submit(db: Session, task: DailyTask, answers: list[dict], agents: Agents, day: int) -> dict:
    view = vocabulary_view(db, task)
    by_id = {v.id: v for v in db.scalars(select(VocabularyItem).where(
        VocabularyItem.id.in_([q["item_id"] for q in view["quiz"]])))}
    results = []
    recall_ok: dict[int, bool] = {}
    usage_pairs = []
    for a in answers:
        v = by_id.get(a.get("item_id"))
        if not v:
            continue
        if a.get("type") == "recall":
            val = normalise_answer(a.get("value", ""))
            exact = val == v.word.lower()
            close = not exact and len(v.word) >= 6 and levenshtein(val, v.word) <= 1
            ok = exact or close
            recall_ok[v.id] = ok
            fb = "Correct!" if exact else (f"Right word, but check the spelling: “{v.word}”." if close
                                           else f"The word was “{v.word}”.")
            results.append({"item_id": v.id, "type": "recall", "correct": ok, "answer": v.word, "feedback": fb})
            db.add(VocabularyReview(item_id=v.id, review_type="recall", response=a.get("value", "")[:200], correct=ok,
                                    quality=4 if exact else 3 if close else 1, feedback=fb, learning_day=day))
        elif a.get("type") == "usage":
            usage_pairs.append({"word": v.word, "sentence": a.get("value", ""), "item_id": v.id})
    usage_ok: dict[int, bool] = {}
    if usage_pairs:
        judg = agents.judge_usage([{"word": p["word"], "sentence": p["sentence"]} for p in usage_pairs])
        for p, j in zip(usage_pairs, judg):
            usage_ok[p["item_id"]] = j.correct
            results.append({"item_id": p["item_id"], "type": "usage", "correct": j.correct, "feedback": j.feedback,
                            "improved": j.improved, "sentence": p["sentence"]})
            db.add(VocabularyReview(item_id=p["item_id"], review_type="usage", response=p["sentence"][:500],
                                    correct=j.correct, quality=5 if j.correct else 2, feedback=j.feedback, learning_day=day))
    for vid, ok in recall_ok.items():
        v = by_id[vid]
        q = (5 if usage_ok.get(vid) else 4) if ok else 1
        v.ease, v.interval_days, v.repetitions, v.due_date = sm2(v.ease, v.interval_days, v.repetitions, q)
        v.correct_count += ok
        v.wrong_count += (not ok)
        v.used_correctly_count += bool(usage_ok.get(vid))
        v.last_reviewed = datetime.now()
        v.status = "known" if v.repetitions >= 4 and v.interval_days >= 14 else "learning"
    db.commit()
    total = len(results)
    correct = sum(r["correct"] for r in results)
    return {"results": results, "correct": correct, "total": total, "score": round(100 * correct / total) if total else None}


# ================================================================== spelling
def spelling_answer(db: Session, task: DailyTask, key: str, value: str, retry: bool, agents: Agents, day: int) -> dict:
    ans = task.content.get("_answers", {}).get(key)
    if not ans:
        raise TaskError("Unknown spelling item")
    item = next(i for i in task.content["items"] if i["key"] == key)
    word = ans["word"]
    sw = db.get(SpellingWord, ans["word_id"])
    val = value.strip()
    if item["type"] in ("sentence", "dictation") and not retry:
        toks = [t.strip(".,!?;:\"'()").lower() for t in val.split()]
        ok = word.lower() in toks
        attempt = next((t for t in val.split() if levenshtein(t.strip('.,!?;:"\'()'), word) <= max(2, len(word) // 3)), val)
    else:
        ok = val.lower() == word.lower()
        attempt = val
    st = dict(task.state or {})
    items_state = dict(st.get("items", {}))
    cur = dict(items_state.get(key, {}))
    out: dict = {"correct": ok}
    if retry and not val:
        raise TaskError("Type the word to check your spelling")
    if retry:
        # Look-Cover-Write-Check retry: does not count as recall evidence for spaced repetition
        db.add(SpellingAttempt(word_id=sw.id, exercise_type=item["type"], attempt=attempt[:200], correct=ok,
                               context="retry", learning_day=day))
        cur["retried_ok"] = ok
        if not ok:
            out["correct_spelling"] = word
    else:
        if "first_correct" in cur:
            raise TaskError("Already answered — use retry for corrections")
        cur["first_correct"] = ok
        cur["attempt"] = attempt
        db.add(SpellingAttempt(word_id=sw.id, exercise_type=item["type"], attempt=attempt[:200], correct=ok,
                               context="daily", learning_day=day))
        q = 5 if ok else 1
        sw.ease, sw.interval_days, sw.repetitions, sw.due_date = sm2(sw.ease, sw.interval_days, sw.repetitions, q)
        sw.correct_count += ok
        sw.wrong_count += (not ok)
        sw.mastered = sw.repetitions >= 4 and sw.interval_days >= 14
        if not ok:
            cur["needs_retry"] = True
            cur["correct_spelling"] = word  # already revealed; lets the UI resume Look-Cover-Write-Check
            out["correct_spelling"] = word
            out["your_spelling"] = attempt
            diag = None
            try:
                d = agents.diagnose_spelling([{"word": word, "attempt": attempt}])
                diag = d[0] if d else None
            except AIError as e:
                out["diagnosis_error"] = str(e)
            m = SpellingMistake(word_id=sw.id, attempt=attempt[:200],
                                error_pattern=diag.error_pattern if diag else "",
                                explanation=diag.explanation if diag else "")
            db.add(m)
            if diag:
                if diag.memory_tip:
                    sw.memory_tip = diag.memory_tip
                out["diagnosis"] = {"pattern": diag.error_pattern, "explanation": diag.explanation, "memory_tip": diag.memory_tip}
            elif sw.memory_tip:
                out["diagnosis"] = {"pattern": "", "explanation": "", "memory_tip": sw.memory_tip}
        else:
            # resolve old mistakes for this word once recalled correctly
            for m in db.scalars(select(SpellingMistake).where(SpellingMistake.word_id == sw.id, SpellingMistake.resolved.is_(False))):
                if sw.repetitions >= 2:
                    m.resolved = True
    items_state[key] = cur
    st["items"] = items_state
    task.state = st
    db.commit()
    out["item_state"] = cur
    out["done"] = spelling_done(task)
    return out


def spelling_done(task: DailyTask) -> bool:
    st = (task.state or {}).get("items", {})
    for it in task.content.get("items", []):
        s = st.get(it["key"])
        if not s or "first_correct" not in s:
            return False
        if s.get("needs_retry") and not s.get("retried_ok"):
            return False
    return True


def spelling_score(task: DailyTask) -> float | None:
    st = (task.state or {}).get("items", {})
    vals = [s.get("first_correct") for s in st.values() if "first_correct" in s]
    return round(100 * sum(vals) / len(vals), 1) if vals else None


# ================================================================== speaking / pronunciation
def speaking_submit(db: Session, task: DailyTask, wav: bytes, day: int, self_confidence: int | None,
                    provider=None) -> dict:
    rec, audio = save_recording(db, wav, kind="speaking")
    focus = [r["category"] for r in recurring_grammar(db, 5)]
    res = analyse_speaking(db, rec, audio, prompt=task.content["topic"]["prompt"], context="daily", task_id=task.id,
                           learning_day=day, focus=focus, provider=provider)
    prev = previous_speaking_stats(db, exclude_session=res["session"].id)
    attempt = {"session_id": res["session"].id, "recording_id": rec.id, "transcript": res["transcript"],
               "transcription_source": res["transcription_source"], "metrics": res["metrics"],
               "evaluation": res["evaluation"], "evaluation_error": res["evaluation_error"],
               "analysis_basis": "transcript", "self_confidence": self_confidence, "previous": prev,
               "created_at": datetime.now().isoformat(timespec="seconds")}
    attempts = list((task.result or {}).get("attempts", [])) + [attempt]
    task.result = {**(task.result or {}), "attempts": attempts}
    db.commit()
    return attempt


def speaking_retry_evaluation(db: Session, task: DailyTask, idx: int, provider=None) -> dict:
    attempts = list((task.result or {}).get("attempts", []))
    if not (0 <= idx < len(attempts)):
        raise TaskError("No such attempt")
    at = dict(attempts[idx])
    ev, model = Agents(db, provider).evaluate_speaking(task.content["topic"]["prompt"], at["transcript"], at["metrics"],
                                                       [r["category"] for r in recurring_grammar(db, 5)])
    db.add(AIFeedback(kind="speaking:daily", task_id=task.id, speaking_session_id=at["session_id"], model=model,
                      analysis_basis="transcript", payload=ev.model_dump()))
    record_grammar_mistakes(db, [g.model_dump() for g in ev.grammar_errors], "daily", None)
    at["evaluation"], at["evaluation_error"] = ev.model_dump(), None
    attempts[idx] = at
    task.result = {**task.result, "attempts": attempts}
    db.commit()
    return at


def speaking_done(task: DailyTask) -> bool:
    target = task.content.get("target_seconds", 60)
    for at in (task.result or {}).get("attempts", []):
        if at.get("evaluation") and (at["metrics"].get("duration_seconds") or 0) >= min(30, 0.5 * target):
            return True
    return False


def previous_speaking_stats(db: Session, exclude_session: int | None = None, n: int = 5) -> dict:
    q = select(SpeakingSession).where(SpeakingSession.context.in_(["daily", "assessment"]))
    if exclude_session:
        q = q.where(SpeakingSession.id != exclude_session)
    rows = db.scalars(q.order_by(SpeakingSession.id.desc()).limit(n)).all()
    if not rows:
        return {}
    avg = lambda xs: round(sum(xs) / len(xs), 2) if xs else None
    return {"sessions": len(rows),
            "fillers_per_minute": avg([r.fillers_per_minute for r in rows if r.fillers_per_minute is not None]),
            "speaking_rate_wpm": avg([r.speaking_rate_wpm for r in rows if r.speaking_rate_wpm is not None]),
            "duration_seconds": avg([r.duration_seconds for r in rows])}


def pronunciation_submit(db: Session, task: DailyTask, index: int, wav: bytes, provider=None) -> dict:
    targets = task.content.get("targets", [])
    if not (0 <= index < len(targets)):
        raise TaskError("Unknown pronunciation target")
    rec, audio = save_recording(db, wav, kind="pronunciation")
    ref = targets[index].replace("Your tricky words: ", "").replace("↗", "").replace("↘", "").replace("|", "")
    ref = ref.split("(")[0] if "(" in ref else ref
    pr = analyse_pronunciation(db, rec, audio, reference_text=ref, focus=task.content.get("focus", ""),
                               task_id=task.id, provider=provider)
    result = {"index": index, "recording_id": rec.id, "basis": pr.analysis_basis, "scores": pr.scores,
              "word_match_ratio": pr.word_match_ratio, "feedback": pr.feedback}
    res = dict(task.result or {})
    by_idx = dict(res.get("targets", {}))
    by_idx[str(index)] = result
    res["targets"] = by_idx
    task.result = res
    db.commit()
    return result


def pronunciation_done(task: DailyTask) -> bool:
    return len((task.result or {}).get("targets", {})) >= len(task.content.get("targets", []))


# ================================================================== listening
def listening_submit(db: Session, task: DailyTask, answers: list[int | None]) -> dict:
    keys = task.content["_answers"]
    qs = task.content["questions"]
    per = []
    for i, (q, k) in enumerate(zip(qs, keys)):
        a = answers[i] if i < len(answers) else None
        per.append({"question": q["question"], "your_answer": a, "answer_index": k["answer_index"],
                    "correct": a == k["answer_index"], "explanation": k["explanation"], "type": q["type"]})
    correct = sum(p["correct"] for p in per)
    return {"results": per, "correct": correct, "total": len(per), "score": round(100 * correct / len(per)) if per else None,
            "transcript": task.content["lines"]}


# ================================================================== grammar
def grammar_submit(db: Session, task: DailyTask, answers: list[str], agents: Agents, day: int) -> dict:
    items = task.content["items"]
    keys = task.content["_answers"]
    results: list[dict | None] = [None] * len(items)
    to_judge = []
    for i, (it, k) in enumerate(zip(items, keys)):
        a = (answers[i] if i < len(answers) else "") or ""
        acceptable = [k["answer"], *k.get("acceptable", [])]
        if it["type"] == "mcq":
            ok = normalise_answer(a) == normalise_answer(k["answer"])
            results[i] = {"correct": ok, "feedback": k["explanation"], "model_answer": k["answer"]}
        elif any(normalise_answer(a) == normalise_answer(x) for x in acceptable):
            results[i] = {"correct": True, "feedback": k["explanation"], "model_answer": k["answer"]}
        elif not a.strip():
            results[i] = {"correct": False, "feedback": "No answer given. " + k["explanation"], "model_answer": k["answer"]}
        else:
            to_judge.append({"index": i, "type": it["type"], "task": it["prompt"], "learner_answer": a,
                             "model_answer": k["answer"], "rule": k["explanation"]})
    if to_judge:
        judg = {j.index: j for j in agents.judge_free_answers(to_judge)}
        for tj in to_judge:
            j = judg.get(tj["index"])
            if j is None:
                raise TaskError("AI did not return a judgement for every answer; please submit again")
            results[tj["index"]] = {"correct": j.correct, "feedback": j.feedback or keys[tj["index"]]["explanation"],
                                    "model_answer": j.model_answer or tj["model_answer"]}
    for i, (it, k, r) in enumerate(zip(items, keys, results)):
        r["your_answer"] = answers[i] if i < len(answers) else ""
        r["explanation"] = k["explanation"]
        if k.get("mistake_id"):
            m = db.get(GrammarMistake, k["mistake_id"])
            if m:
                m.times_practiced += 1
                m.times_correct += r["correct"]
                _, interval, _, due = sm2(2.5, max(1, m.times_correct * 3), m.times_correct, 4 if r["correct"] else 1)
                m.due_date = due
                m.resolved = m.times_correct >= 2
        elif not r["correct"] and it["type"] != "mcq" and r["your_answer"].strip():
            db.add(GrammarMistake(category=it["category"].lower()[:60], original=r["your_answer"][:500],
                                  corrected=r["model_answer"], explanation=k["explanation"], source="grammar",
                                  learning_day=day, due_date=date.today()))
        elif not r["correct"] and it["type"] == "mcq":
            db.add(GrammarMistake(category=it["category"].lower()[:60], original=f"{it['prompt']} → {r['your_answer']}",
                                  corrected=k["answer"], explanation=k["explanation"], source="grammar",
                                  learning_day=day, due_date=date.today()))
    db.commit()
    correct = sum(r["correct"] for r in results)
    return {"results": results, "correct": correct, "total": len(results), "score": round(100 * correct / len(results))}


# ================================================================== conversation
def conversation_history(db: Session, task: DailyTask) -> list[dict]:
    rows = db.scalars(select(ConversationMessage).where(ConversationMessage.task_id == task.id).order_by(ConversationMessage.id))
    return [{"role": m.role, "content": m.content, "recording_id": m.recording_id} for m in rows]


_conv_locks: dict[int, threading.Lock] = {}
_conv_locks_guard = threading.Lock()


def conversation_start(db: Session, task: DailyTask, agents: Agents) -> list[dict]:
    """Idempotent: concurrent/double calls (e.g. React StrictMode) produce exactly one opening message."""
    with _conv_locks_guard:
        lock = _conv_locks.setdefault(task.id, threading.Lock())
    with lock:
        db.expire_all()
        if not conversation_history(db, task):
            reply = agents.conversation_reply(task.content["scenario"], [])
            db.add(ConversationMessage(task_id=task.id, role="assistant", content=reply))
            db.commit()
    return conversation_history(db, task)


def conversation_message(db: Session, task: DailyTask, text: str, agents: Agents, recording_id: int | None = None) -> list[dict]:
    if (task.result or {}).get("report"):
        raise TaskError("This conversation has finished")
    text = text.strip()
    if not text:
        raise TaskError("Message is empty")
    db.add(ConversationMessage(task_id=task.id, role="user", content=text[:4000], recording_id=recording_id))
    db.commit()
    hist = [{"role": m["role"], "content": m["content"]} for m in conversation_history(db, task)]
    reply = agents.conversation_reply(task.content["scenario"], hist)
    db.add(ConversationMessage(task_id=task.id, role="assistant", content=reply))
    db.commit()
    return conversation_history(db, task)


def conversation_voice(db: Session, task: DailyTask, wav: bytes, agents: Agents, day: int, provider=None) -> list[dict]:
    from ..audio.analysis import speech_metrics

    rec, audio = save_recording(db, wav, kind="conversation")
    if audio.is_silent:
        raise SpeechError("No speech detected — please try again.")
    tr = transcribe(db, rec, provider)
    m = speech_metrics(tr.text, audio)
    db.add(SpeakingSession(recording_id=rec.id, transcription_id=tr.id, context="conversation", task_id=task.id,
                           learning_day=day, prompt=task.content["scenario"]["title"], duration_seconds=audio.duration_seconds,
                           speech_seconds=m["speech_seconds"], word_count=m["word_count"], speaking_rate_wpm=m["speaking_rate_wpm"],
                           filler_count=m["filler_count"], fillers_per_minute=m["fillers_per_minute"],
                           filler_percentage=m["filler_percentage"], metrics=m))
    db.commit()
    return conversation_message(db, task, tr.text, agents, recording_id=rec.id)


def conversation_finish(db: Session, task: DailyTask, agents: Agents, day: int) -> dict:
    hist = conversation_history(db, task)
    turns = sum(1 for m in hist if m["role"] == "user")
    need = task.content.get("min_turns", 6)
    if turns < need:
        raise TaskError(f"Keep talking a little longer — {turns}/{need} of your turns so far.")
    rep, model = agents.conversation_report(task.content["scenario"], [{"role": m["role"], "content": m["content"]} for m in hist])
    db.add(AIFeedback(kind="conversation", task_id=task.id, model=model, analysis_basis="text", payload=rep.model_dump()))
    record_grammar_mistakes(db, [{"original": c.original, "corrected": c.improved, "category": c.category, "explanation": c.why}
                                 for c in rep.corrections], "conversation", day)
    voice = db.scalars(select(SpeakingSession).where(SpeakingSession.task_id == task.id,
                                                      SpeakingSession.context == "conversation")).all()
    filler = None
    if voice:
        mins = sum(v.duration_seconds for v in voice) / 60
        filler = {"voice_turns": len(voice), "fillers": sum(v.filler_count for v in voice),
                  "fillers_per_minute": round(sum(v.filler_count for v in voice) / mins, 2) if mins else None}
    task.result = {**(task.result or {}), "report": rep.model_dump(), "turns": turns, "voice": filler}
    db.commit()
    return task.result


# ================================================================== completion dispatch
def is_complete(db: Session, task: DailyTask) -> bool:
    t = task.task_type
    r = task.result or {}
    if t == "vocabulary":
        return bool(r.get("quiz"))
    if t == "spelling":
        return spelling_done(task)
    if t == "speaking":
        return speaking_done(task)
    if t == "pronunciation":
        return pronunciation_done(task)
    if t in ("listening", "grammar"):
        return bool(r.get("graded"))
    if t == "conversation":
        return bool(r.get("report"))
    if t == "assessment":
        from ..models import Assessment
        a = db.get(Assessment, task.content.get("assessment_id"))
        return bool(a and a.status == "completed")
    return False


def task_score(task: DailyTask) -> float | None:
    r = task.result or {}
    t = task.task_type
    if t == "vocabulary":
        return (r.get("quiz") or {}).get("score")
    if t == "spelling":
        return spelling_score(task)
    if t in ("listening", "grammar"):
        return (r.get("graded") or {}).get("score")
    if t == "speaking":
        evs = [a["evaluation"] for a in r.get("attempts", []) if a.get("evaluation")]
        if evs:
            sc = [v for v in evs[-1]["scores"].values() if v is not None]
            return round(sum(sc) / len(sc), 1) if sc else None
    if t == "conversation" and r.get("report"):
        sc = [v for v in r["report"]["scores"].values() if v is not None]
        return round(sum(sc) / len(sc), 1) if sc else None
    if t == "pronunciation":
        vals = []
        for tr in r.get("targets", {}).values():
            if tr["basis"] == "audio":
                s = [v for v in (tr.get("scores") or {}).values() if v is not None]
                if s:
                    vals.append(sum(s) / len(s))
        return round(sum(vals) / len(vals), 1) if vals else None
    return None


def prefs(db: Session) -> LearningPreferences:
    p = db.scalar(select(LearningPreferences))
    if not p:
        p = LearningPreferences()
        db.add(p)
        db.commit()
    return p
