"""Live capability probe: verifies what the configured provider/models can actually do.

Nothing about audio support is assumed. Results are stored in app_settings['capabilities'] and
the speech pipeline only uses capabilities that were verified.
"""
from __future__ import annotations

import importlib.util
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from ..audio.analysis import word_match_ratio
from .agents import Agents
from .config_store import get_role, get_setting, set_setting
from .provider import AIError, AIProvider

PROBE_WAV = Path(__file__).resolve().parents[1] / "content" / "probe_speech.wav"
PROBE_TEXT = "The quick brown fox jumps over the lazy dog near the riverbank."


def local_whisper_available() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None


def get_capabilities(db: Session) -> dict:
    caps = get_setting(db, "capabilities") or {}
    caps["local_whisper"] = {"ok": local_whisper_available(),
                             "detail": "faster-whisper installed" if local_whisper_available()
                             else "not installed (run scripts/setup.sh --with-whisper)"}
    return caps


def probe(db: Session, provider: AIProvider | None = None) -> dict:
    p = provider or AIProvider()
    agents = Agents(db, p)
    wav = PROBE_WAV.read_bytes()
    out: dict = {"checked_at": datetime.now().isoformat(timespec="seconds"), "configured": p.configured}

    def run(name, fn):
        try:
            out[name] = {"ok": True, **(fn() or {})}
        except AIError as e:
            out[name] = {"ok": False, "detail": str(e)}
        except Exception as e:  # pragma: no cover - defensive
            out[name] = {"ok": False, "detail": f"{type(e).__name__}: {e}"}

    if not p.configured:
        for k in ("chat", "models_list", "audio_input", "transcription_endpoint", "tts_endpoint"):
            out[k] = {"ok": False, "detail": "API key not configured"}
    else:
        def chat():
            for role in ("text", "reasoning", "conversation"):
                m = get_role(db, role).model
                r = p.chat(m, [{"role": "user", "content": "Reply with the single word: ready"}], max_tokens=10)
                if not r.content.strip():
                    raise AIError(f"{m} returned an empty reply")
            return {"detail": "text, reasoning and conversation models responded"}

        def models_list():
            ms = p.list_models()
            return {"detail": f"{len(ms)} models available", "models": ms}

        def audio_input():
            text, model = agents.transcribe_with_audio_model(wav)
            ratio = word_match_ratio(PROBE_TEXT, text)
            if ratio < 0.6:
                raise AIError(f"Audio model replied but did not hear the probe sentence correctly "
                              f"(heard: '{text[:80]}', match {ratio:.0%}). Treating audio input as unsupported.")
            return {"detail": f"{model} transcribed the probe clip (match {ratio:.0%})"}

        def transcription_endpoint():
            m = get_role(db, "transcription").model
            text = p.transcribe(m, wav)
            ratio = word_match_ratio(PROBE_TEXT, text)
            if ratio < 0.6:
                raise AIError(f"Transcription returned unexpected text (match {ratio:.0%})")
            return {"detail": f"{m} transcribed the probe clip (match {ratio:.0%})"}

        def tts_endpoint():
            m = get_role(db, "tts").model
            audio = p.speech(m, "Hello.")
            return {"detail": f"{m} returned {len(audio)} bytes of audio"}

        run("chat", chat)
        run("models_list", models_list)
        run("audio_input", audio_input)
        run("transcription_endpoint", transcription_endpoint)
        run("tts_endpoint", tts_endpoint)

    set_setting(db, "capabilities", out)
    return get_capabilities(db)
