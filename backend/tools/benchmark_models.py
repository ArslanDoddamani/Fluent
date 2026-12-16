"""Benchmark candidate models on Fluent90's real jobs (uses your API key; costs a few cents).

Usage:  cd backend && .venv/bin/python -m tools.benchmark_models [audio|reasoning|text|conversation]
Writes JSON results to ../data/benchmarks/. Test clips are synthesised with macOS `say`.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.ai import schemas as S
from app.ai.agents import load_prompt
from app.ai.provider import AIError, AIProvider
from app.audio.analysis import detect_fillers, word_match_ratio
from app.config import get_settings

OUT = get_settings().data_dir / "benchmarks"
OUT.mkdir(parents=True, exist_ok=True)
CLIPS = Path("/tmp/f90bench")
CLIPS.mkdir(exist_ok=True)

SENTENCE = "Our team is going to deploy the water project after lunch. Can you check the data, or better, start the tests?"
FILLER_TEXT = ("Um, so, I was, like, working on the, uh, API yesterday and, you know, it basically failed. "
               "Hmm, so we, uh, rolled it back.")
FILLER_REF = detect_fillers(FILLER_TEXT)

AUDIO_MODELS = ["gemini-4-neon", "gemini-4-argon", "gemini-4-carbon", "gemini-4-hydrogen", "gemini-3-1-pro-preview",
                "gemini-3-8-flash", "gemini-3-5-flash", "gemini-3-1-flash-lite", "gpt-audio-1-5"]
REASONING_MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "gpt-5-5", "gpt-6-sol", "gpt-5-6-terra", "gpt-6-1-terra",
                    "gpt-5-4-mini", "claude-haiku-5-5", "gpt-6-luna", "gemini-3-8-flash"]
TEXT_MODELS = ["claude-sonnet-5-5", "gpt-6-1-terra", "gpt-5-4-mini", "claude-haiku-5-5", "gpt-6-luna", "gpt-5-4-nano",
               "gemini-3-8-flash", "deepseek-v4-flash"]
CONV_MODELS = ["claude-sonnet-5-5", "claude-haiku-5-5", "gpt-6-luna", "gpt-5-4-mini", "gpt-5-4-nano", "gpt-6-1-terra",
               "gemini-3-8-flash"]


def clip(name: str, voice: str, text: str) -> bytes:
    path = CLIPS / f"{name}.wav"
    if not path.exists():
        subprocess.run(["say", "-v", voice, "--data-format=LEI16@16000", "-o", str(path), text], check=True)
    return path.read_bytes()


def timed(fn):
    t = time.time()
    try:
        return fn(), round(time.time() - t, 1), None
    except AIError as e:
        return None, round(time.time() - t, 1), str(e)[:200]


# ------------------------------------------------------------------ audio
def bench_audio(p: AIProvider, model: str) -> dict:
    us, ind = clip("us", "Samantha", SENTENCE), clip("in", "Aman", SENTENCE)
    fus, fin = clip("fill_us", "Samantha", FILLER_TEXT), clip("fill_in", "Aman", FILLER_TEXT)
    res: dict = {"model": model}

    def pron(wav):
        text = ("ACCENT GOAL: the learner wants to sound General American English. Use target-accent mode and score "
                f"target_accent_match.\nReference accent for comparison: General American English.\n"
                f"Practice focus: accent check.\nReference text the learner was asked to read:\n\"{SENTENCE}\"")
        r, _ = p.chat_json(model, load_prompt("pronunciation_coach"), [{"type": "text", "text": text}, p.audio_part(wav)],
                           S.PronunciationAnalysis, temperature=0.2, max_tokens=8000)
        return r

    def transcribe(wav):
        r, _ = p.chat_json(model, load_prompt("transcriber"),
                           [{"type": "text", "text": "Transcribe this recording verbatim."}, p.audio_part(wav)],
                           S.VerbatimTranscript, temperature=0, max_tokens=8000)
        return r.transcript

    for label, wav in (("us", us), ("in", ind)):
        r, sec, err = timed(lambda: pron(wav))
        res[f"pron_{label}"] = {"sec": sec, "error": err, **({
            "match": r.scores.target_accent_match, "intelligibility": r.scores.intelligibility,
            "word_pron": r.scores.word_pronunciation, "notes": r.target_accent_notes[:3],
            "issues": [f"{w.word}: {w.issue}" for w in r.word_issues[:4]]} if r else {})}
    for label, wav in (("us", fus), ("in", fin)):
        t, sec, err = timed(lambda: transcribe(wav))
        if t is not None:
            fr = detect_fillers(t)
            res[f"verbatim_{label}"] = {"sec": sec, "text": t, "fillers_found": fr.filler_count,
                                        "fillers_expected": FILLER_REF.filler_count,
                                        "word_match": word_match_ratio(FILLER_TEXT, t)}
        else:
            res[f"verbatim_{label}"] = {"sec": sec, "error": err}
    return res


# ------------------------------------------------------------------ reasoning: planted-error speaking evaluation
TRANSCRIPT = ("Um, yesterday I go to office and, uh, I am facing one issue in API. Basically the server was giving error "
              "because the config is wrong. I discussed about it with my manager and we decided to revert back the change. "
              "Now everything is working fine and I am having more confidence on the system.")
PLANTED = {  # mistake -> regex that must appear in a reported "original" fragment
    "go → went": r"\bgo to\b|\bI go\b",
    "to office → to the office": r"to office",
    "one issue in API → an issue with the API": r"one issue|in API",
    "giving error → giving an error": r"giving error",
    "discussed about": r"discussed about",
    "revert back": r"revert back",
    "confidence on → confidence in": r"confidence on|having more confidence",
}


def bench_reasoning(p: AIProvider, model: str) -> dict:
    metrics = {"duration_seconds": 30, "word_count": 52, "speaking_rate_wpm": 104, "filler_count": 3,
               "fillers_per_minute": 6.0, "fillers": {"um/uh": 2, "basically": 1}, "repetitions": 0,
               "pause_count": 4, "long_pause_count": 1, "longest_pause_seconds": 1.8}
    user = (f"Speaking prompt: Describe a problem you recently solved at work.\n\nVerbatim transcript:\n\"\"\"{TRANSCRIPT}\"\"\"\n\n"
            f"Objective metrics (ground truth):\n{json.dumps(metrics)}\n\nLearner's recurring focus areas: articles")
    r, sec, err = timed(lambda: p.chat_json(model, load_prompt("speaking_evaluator"), user, S.SpeakingEvaluation,
                                            temperature=0.3, max_tokens=8000)[0])
    if not r:
        return {"model": model, "sec": sec, "error": err}
    blob = " || ".join([g.original for g in r.grammar_errors] + [s.original for s in r.improved_sentences] +
                       [v.used for v in r.vocabulary_feedback])
    caught = {k: bool(re.search(rx, blob, re.I)) for k, rx in PLANTED.items()}
    return {"model": model, "sec": sec, "caught": sum(caught.values()), "of": len(PLANTED), "detail": caught,
            "scores": r.scores.model_dump(), "improved": [f"{s.original} → {s.improved}" for s in r.improved_sentences][:4],
            "strengths": r.strengths[:2]}


# ------------------------------------------------------------------ text generation
def bench_text(p: AIProvider, model: str) -> dict:
    user = ("Create 8 grammar exercises. Use a mix of types; at least 2 free-text types.\nToday's focus: articles (a / an / the)\n"
            "Phase: 1 of 3\nLearner level: intermediate\nLearner's recurring mistakes: [{\"category\": \"prepositions\", "
            "\"example\": {\"original\": \"discussed about the bug\", \"corrected\": \"discussed the bug\"}}]")
    r, sec, err = timed(lambda: p.chat_json(model, load_prompt("grammar_teacher"), user, S.GrammarItems,
                                            temperature=0.7, max_tokens=8000)[0])
    if not r:
        return {"model": model, "sec": sec, "error": err}
    mcq = [i for i in r.items if i.type == "mcq"]
    bad_mcq = [i.prompt for i in mcq if i.answer not in i.options]
    return {"model": model, "sec": sec, "items": len(r.items), "types": sorted({i.type for i in r.items}),
            "mcq_answer_not_in_options": bad_mcq,
            "sample": [{"type": i.type, "prompt": i.prompt, "options": i.options, "answer": i.answer} for i in r.items]}


# ------------------------------------------------------------------ conversation
def bench_conversation(p: AIProvider, model: str) -> dict:
    sys_p = (load_prompt("conversation_partner") + "\n\nScenario: Code review discussion\nYour role: a senior engineer who "
             "reviewed the learner's PR\nLearner's role: the PR author\nGoal: Discuss their comments and agree on changes.")
    hist = [{"role": "system", "content": sys_p},
            {"role": "assistant", "content": "Hey! I left a few comments on your PR. Got a minute to go through them?"},
            {"role": "user", "content": "Yes sure. I saw your comment about the retry logic but I am not understanding why it is problem."}]
    r, sec, err = timed(lambda: p.chat(model, hist, temperature=0.8, max_tokens=2000))
    return {"model": model, "sec": sec, "error": err, "reply": r.content if r else None}


BENCH = {"audio": (bench_audio, AUDIO_MODELS), "reasoning": (bench_reasoning, REASONING_MODELS),
         "text": (bench_text, TEXT_MODELS), "conversation": (bench_conversation, CONV_MODELS)}

# ------------------------------------------------------------------ harder checks: subtle errors, false positives, consistency
HARD_TRANSCRIPT = ("I have been working in this company since three years. Could you please share me the document? "
                   "I will revert to you by tomorrow. The team is doing a great job and everyone are motivated. "
                   "The deployment went smoothly and we didn't face any issues. I'm looking forward to meet you.")
HARD_PLANTED = {"since three years → for": r"since three years", "share me → share with me": r"share me",
                "revert to you → get back to you": r"revert", "everyone are → is": r"everyone are",
                "looking forward to meet → meeting": r"forward to meet"}
CORRECT_SENTENCES = [r"team is doing a great job", r"deployment went smoothly"]


def bench_hard(p: AIProvider, model: str) -> dict:
    user = (f"Speaking prompt: Talk about your work.\n\nVerbatim transcript:\n\"\"\"{HARD_TRANSCRIPT}\"\"\"\n\n"
            "Objective metrics (ground truth):\n{\"duration_seconds\": 25, \"word_count\": 55, \"filler_count\": 0}\n\n"
            "Learner's recurring focus areas: none yet")
    runs = []
    for _ in range(3):
        r, sec, err = timed(lambda: p.chat_json(model, load_prompt("speaking_evaluator"), user, S.SpeakingEvaluation,
                                                temperature=0.3, max_tokens=8000)[0])
        if not r:
            runs.append({"error": err})
            continue
        flagged = [g.original for g in r.grammar_errors] + [s.original for s in r.improved_sentences if s.original != s.improved]
        blob = " || ".join(flagged)
        runs.append({"sec": sec, "caught": sum(bool(re.search(rx, blob, re.I)) for rx in HARD_PLANTED.values()),
                     "false_positive": [rx for rx in CORRECT_SENTENCES if any(re.search(rx, f, re.I) and len(f) < 60 for f in flagged)],
                     "grammar": r.scores.grammar, "fluency": r.scores.fluency, "vocabulary": r.scores.vocabulary})
    return {"model": model, "runs": runs}


def bench_audio_consistency(p: AIProvider, model: str) -> dict:
    us, ind = clip("us", "Samantha", SENTENCE), clip("in", "Aman", SENTENCE)
    fin = clip("fill_in", "Aman", FILLER_TEXT)
    out = {"model": model, "us": [], "in": [], "in_int": [], "fillers_in": []}

    def pron(wav):
        text = ("ACCENT GOAL: the learner wants to sound General American English. Use target-accent mode and score "
                f"target_accent_match.\nReference accent for comparison: General American English.\n"
                f"Practice focus: accent check.\nReference text the learner was asked to read:\n\"{SENTENCE}\"")
        return p.chat_json(model, load_prompt("pronunciation_coach"), [{"type": "text", "text": text}, p.audio_part(wav)],
                           S.PronunciationAnalysis, temperature=0.2, max_tokens=8000)[0]
    for _ in range(3):
        for label, wav in (("us", us), ("in", ind)):
            r, _, err = timed(lambda: pron(wav))
            out[label].append(r.scores.target_accent_match if r else f"ERR {err[:60]}")
            if label == "in" and r:
                out["in_int"].append(r.scores.intelligibility)
        t, _, err = timed(lambda: p.chat_json(model, load_prompt("transcriber"),
                                              [{"type": "text", "text": "Transcribe this recording verbatim."}, p.audio_part(fin)],
                                              S.VerbatimTranscript, temperature=0, max_tokens=8000)[0].transcript)
        out["fillers_in"].append(detect_fillers(t).filler_count if t is not None else f"ERR {err[:60]}")
    return out


BENCH["hard"] = (bench_hard, REASONING_MODELS)
BENCH["audio_consistency"] = (bench_audio_consistency,
                              ["gemini-4-neon", "gemini-4-argon", "gemini-4-carbon", "gemini-4-hydrogen", "gemini-3-8-flash"])


if __name__ == "__main__":
    p = AIProvider(max_retries=1)
    for kind in (sys.argv[1:] or list(BENCH)):
        fn, models = BENCH[kind]
        with ThreadPoolExecutor(6) as ex:
            results = list(ex.map(lambda m: fn(p, m), models))
        path = OUT / f"{kind}.json"
        path.write_text(json.dumps(results, indent=1))
        print(f"== {kind}: wrote {path}")
