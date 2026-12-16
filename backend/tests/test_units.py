"""Unit tests: filler detection, audio metrics, scoring rules, SRS, provider retries/validation."""
from datetime import date

import httpx
import pytest
from pydantic import BaseModel

from app.ai.provider import AIError, AINotConfigured, AIProvider
from app.audio.analysis import analyse_audio, detect_fillers, speech_metrics, word_count, word_match_ratio
from app.services import scoring
from app.services.srs import levenshtein, sm2

from .conftest import PROBE_WAV


# ------------------------------------------------------------------ fillers
def test_hesitations_always_count():
    r = detect_fillers("Um, I think, uh, we should ship it. Hmm.")
    assert r.fillers.get("um/uh") == 2
    assert r.fillers.get("hmm") == 1


def test_like_as_verb_is_not_a_filler():
    r = detect_fillers("I like Python. It looks like rain. Would you like tea?")
    assert "like" not in r.fillers


def test_like_as_discourse_marker_counts():
    r = detect_fillers("It was, like, really slow, and like, nobody noticed.")
    assert r.fillers.get("like") == 2


def test_single_actually_is_natural_but_repeated_counts():
    assert "actually" not in detect_fillers("Actually, the bug was in the cache.").fillers
    r = detect_fillers("Actually, the bug was in the cache. Actually, we fixed it. Actually, it's fine.")
    assert r.fillers.get("actually") == 3


def test_you_know_i_mean_and_repeated_and():
    r = detect_fillers("We deployed it, you know, and and then, I mean, it broke.")
    assert r.fillers.get("you know") == 1
    assert r.fillers.get("i mean") == 1
    assert r.fillers.get("repeated and") == 1


def test_word_count_excludes_hesitations():
    assert word_count("Um, I, uh, fixed it.") == 3


def test_word_match_ratio():
    assert word_match_ratio("the quick brown fox", "the quick brown fox") == 1.0
    assert word_match_ratio("the quick brown fox", "the quick fox") == 0.75


# ------------------------------------------------------------------ audio
def test_audio_metrics_on_real_speech():
    m = analyse_audio(PROBE_WAV.read_bytes())
    assert 2 < m.duration_seconds < 6
    assert not m.is_silent
    assert m.speech_seconds > 1.5


def test_silence_detected():
    import io
    import wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 16000 * 2)
    m = analyse_audio(buf.getvalue())
    assert m.is_silent and m.duration_seconds == 2.0


def test_speech_metrics_rates():
    m = analyse_audio(PROBE_WAV.read_bytes())
    met = speech_metrics("Um the quick brown fox jumps over the lazy dog", m)
    assert met["word_count"] == 9 and met["filler_count"] == 1
    assert met["speaking_rate_wpm"] > 0 and met["fillers_per_minute"] > 0


# ------------------------------------------------------------------ scoring
def test_scoring_objective_skills_and_unavailable_pronunciation():
    s = scoring.score_assessment({
        "spelling": {"correct": 24, "total": 30}, "listening": {"correct": 9, "total": 12},
        "grammar": {"correct": 15, "total": 20, "construction_correct": 6, "construction_total": 8},
        "vocab": {"mcq_correct": 15, "mcq_total": 17, "recall_correct": 6, "recall_total": 8, "usage_points": 8, "usage_total": 5},
        "pronunciation": [{"basis": "transcript", "scores": {}}], "reading_match_ratio": 0.9,
    })
    assert s["spelling"]["score"] == 80.0 and s["spelling"]["basis"] == "objective"
    assert s["listening"]["score"] == 75.0
    assert s["grammar"]["score"] == 75.0 and s["grammar"]["basis"] == "objective"
    assert s["pronunciation"]["score"] is None and s["pronunciation"]["basis"] == "unavailable"
    assert s["accent_intelligibility"]["score"] == 90.0
    assert s["vocabulary"]["basis"] == "mixed"
    assert s["professional_communication"]["score"] is None


def test_fluency_combines_objective_and_ai():
    met = [{"duration_seconds": 60, "word_count": 130, "filler_count": 1, "long_pause_count": 0}]
    s = scoring.score_assessment({"speech_metrics": met, "ratings": [{"fluency": 80}]})
    assert s["speaking_fluency"]["basis"] == "mixed"
    assert s["speaking_fluency"]["score"] == pytest.approx(90.0)
    heavy = [{"duration_seconds": 60, "word_count": 60, "filler_count": 12, "long_pause_count": 6}]
    assert scoring.score_assessment({"speech_metrics": heavy})["speaking_fluency"]["score"] < 30


def test_completing_tasks_alone_does_not_create_scores():
    s = scoring.score_assessment({})
    assert all(v["score"] is None for v in s.values())
    assert scoring.overall(s) is None


# ------------------------------------------------------------------ srs
def test_sm2_schedules():
    e, i, r, due = sm2(2.5, 0, 0, 5, today=date(2026, 1, 1))
    assert (i, r, due) == (1, 1, date(2026, 1, 2))
    e, i, r, due = sm2(e, i, r, 5, today=date(2026, 1, 2))
    assert i == 3
    e, i, r, due = sm2(e, i, r, 1, today=date(2026, 1, 5))
    assert (i, r) == (1, 0)


def test_levenshtein():
    assert levenshtein("necessary", "neccessary") == 1


# ------------------------------------------------------------------ provider
class _Out(BaseModel):
    answer: str


def _provider(handler, **kw):
    return AIProvider(base_url="https://x.test", api_key="k-secret", transport=httpx.MockTransport(handler), max_retries=2, **kw)


def test_provider_retries_then_succeeds(monkeypatch):
    import app.ai.provider as P
    monkeypatch.setattr(P.time, "sleep", lambda s: None)
    calls = {"n": 0}

    def h(req):
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(503, json={"error": {"message": "busy"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"answer": "yes"}'}}]})
    out, _ = _provider(h).chat_json("m", "sys", "q", _Out)
    assert out.answer == "yes" and calls["n"] == 3


def test_provider_does_not_retry_auth_errors_and_hides_key():
    calls = {"n": 0}

    def h(req):
        calls["n"] += 1
        return httpx.Response(401, json={"error": {"message": "bad key"}})
    with pytest.raises(AIError) as e:
        _provider(h).chat("m", [{"role": "user", "content": "hi"}])
    assert calls["n"] == 1 and "k-secret" not in str(e.value)


def test_provider_repairs_invalid_json_once_then_fails():
    replies = iter(['not json', '```json\n{"answer": "fixed"}\n```'])

    def h(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": next(replies)}}]})
    out, _ = _provider(h).chat_json("m", "sys", "q", _Out)
    assert out.answer == "fixed"

    def bad(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"wrong": 1}'}}]})
    with pytest.raises(AIError):
        _provider(bad).chat_json("m", "sys", "q", _Out)


def test_provider_requires_key():
    with pytest.raises(AINotConfigured):
        AIProvider(base_url="https://x.test", api_key="").chat("m", [])


def test_base_url_strips_chat_completions_suffix():
    assert AIProvider(base_url="https://llm.example.com/chat/completions", api_key="k").base_url == "https://llm.example.com"


def test_diarize_transcription_omits_prompt_and_sets_chunking():
    seen = {}

    def h(req):
        seen["body"] = req.content.decode(errors="ignore")
        return httpx.Response(200, json={"text": "hello"})
    _provider(h).transcribe("gpt-4o-transcribe-diarize", b"RIFF....", prompt="Umm, like")
    assert "chunking_strategy" in seen["body"] and "Umm, like" not in seen["body"]
    _provider(h).transcribe("whisper-1", b"RIFF....", prompt="Umm, like")
    assert "Umm, like" in seen["body"] and "chunking_strategy" not in seen["body"]


def test_truncated_output_is_retried_with_more_tokens():
    budgets = []

    def h(req):
        import json as _j
        body = _j.loads(req.content)
        budgets.append(body.get("max_tokens"))
        if len(budgets) == 1:
            return httpx.Response(200, json={"choices": [{"message": {"content": '{"answer": "cut of'}, "finish_reason": "length"}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"answer": "complete"}'}, "finish_reason": "stop"}]})
    out, _ = _provider(h).chat_json("m", "sys", "q", _Out, max_tokens=2500)
    assert out.answer == "complete" and budgets == [2500, 5000]


def test_missing_base_url_is_a_clear_configuration_error():
    p = AIProvider(api_key="k")
    p.base_url = ""  # nothing configured anywhere
    assert not p.configured
    with pytest.raises(AINotConfigured, match="base URL"):
        p.chat("m", [])
