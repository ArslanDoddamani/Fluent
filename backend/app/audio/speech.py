"""Speech pipeline: store recording → transcribe → objective metrics → AI evaluation.

Transcription, speaking evaluation and pronunciation analysis are separate services. Every result
records its `analysis_basis` ("audio" if the model actually listened, "transcript" if only text
was analysed) so the UI never presents transcript-based feedback as audio analysis.
"""
from __future__ import annotations

import hashlib
import io
import logging
import threading
import uuid
import wave
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai.agents import Agents
from ..ai.capabilities import get_capabilities, local_whisper_available
from ..ai.config_store import get_role, modes
from ..ai.provider import AIError, AIProvider
from ..config import get_settings
from ..models import (
    AIFeedback,
    GrammarMistake,
    LearningPreferences,
    PronunciationRecord,
    Recording,
    SpeakingSession,
    Transcription,
)
from .analysis import AudioMetrics, analyse_audio, speech_metrics, word_match_ratio

log = logging.getLogger("fluent90.speech")
FILLER_PRESERVING_PROMPT = "Umm, let me think like, hmm... Okay, so, uh, here's what I'm, like, thinking. I mean, you know."
MAX_UPLOAD_BYTES = 40 * 1024 * 1024


class SpeechError(Exception):
    pass


# ------------------------------------------------------------------ storage
def save_recording(db: Session, wav: bytes, kind: str) -> tuple[Recording, AudioMetrics]:
    if len(wav) > MAX_UPLOAD_BYTES:
        raise SpeechError("Recording is too large (max 40 MB)")
    try:
        with wave.open(io.BytesIO(wav), "rb") as w:
            sr = w.getframerate()
    except wave.Error as e:
        raise SpeechError(f"Invalid WAV audio: {e}") from e
    metrics = analyse_audio(wav)
    day_dir = get_settings().audio_dir / datetime.now().strftime("%Y-%m")
    day_dir.mkdir(parents=True, exist_ok=True)
    path = day_dir / f"{datetime.now():%Y%m%d-%H%M%S}-{kind}-{uuid.uuid4().hex[:8]}.wav"
    path.write_bytes(wav)
    rec = Recording(kind=kind, path=str(path.relative_to(get_settings().data_dir)), mime="audio/wav",
                    duration_seconds=metrics.duration_seconds, sample_rate=sr, size_bytes=len(wav))
    db.add(rec)
    db.commit()
    return rec, metrics


def recording_bytes(rec: Recording) -> bytes:
    p = get_settings().data_dir / rec.path
    if rec.deleted or not p.exists():
        raise SpeechError("Recording file is no longer available (deleted by retention policy)")
    return p.read_bytes()


# ------------------------------------------------------------------ transcription
_whisper_model = None
_whisper_lock = threading.Lock()


def _local_whisper(wav: bytes, model_name: str) -> str:
    global _whisper_model
    from faster_whisper import WhisperModel  # optional dependency

    with _whisper_lock:
        if _whisper_model is None or getattr(_whisper_model, "_f90_name", None) != model_name:
            _whisper_model = WhisperModel(model_name, device="cpu", compute_type="int8")
            _whisper_model._f90_name = model_name
        segments, _ = _whisper_model.transcribe(io.BytesIO(wav), language="en",
                                                initial_prompt=FILLER_PRESERVING_PROMPT,
                                                vad_filter=False, word_timestamps=False)
        return " ".join(s.text.strip() for s in segments).strip()


def transcription_plan(db: Session) -> list[str]:
    """Ordered list of transcription sources to try, based on mode + verified capabilities."""
    mode = modes(db)["transcription_mode"]
    caps = get_capabilities(db)
    ok = lambda k: bool(caps.get(k, {}).get("ok"))
    if mode == "endpoint":
        return ["endpoint"]
    if mode == "audio_model":
        return ["audio_model"]
    if mode == "local_whisper":
        return ["local_whisper"]
    order = []
    if ok("audio_input"):
        order.append("audio_model")  # best at keeping fillers verbatim
    if ok("transcription_endpoint"):
        order.append("endpoint")
    if local_whisper_available():
        order.append("local_whisper")
    return order


def transcribe(db: Session, rec: Recording, provider: AIProvider | None = None) -> Transcription:
    existing = db.scalar(select(Transcription).where(Transcription.recording_id == rec.id))
    if existing:
        return existing
    wav = recording_bytes(rec)
    p = provider or AIProvider()
    plan = transcription_plan(db)
    if not plan:
        raise SpeechError("No transcription method is available. Run Settings → Test capabilities, "
                          "or install local Whisper (scripts/setup.sh --with-whisper).")
    errors = []
    for src in plan:
        try:
            if src == "audio_model":
                text, model = Agents(db, p).transcribe_with_audio_model(wav)
            elif src == "endpoint":
                model = get_role(db, "transcription").model
                text = p.transcribe(model, wav, prompt=FILLER_PRESERVING_PROMPT)
            else:
                model = f"faster-whisper:{modes(db)['local_whisper_model']}"
                text = _local_whisper(wav, modes(db)["local_whisper_model"])
            t = Transcription(recording_id=rec.id, text=text.strip(), source=src, model=model)
            db.add(t)
            db.commit()
            return t
        except Exception as e:  # try next source
            log.warning("transcription via %s failed: %s", src, e)
            errors.append(f"{src}: {e}")
    raise SpeechError("Transcription failed — " + " | ".join(errors))


# ------------------------------------------------------------------ speaking analysis
def analyse_speaking(db: Session, rec: Recording, audio: AudioMetrics, *, prompt: str, context: str,
                     task_id: int | None = None, assessment_id: int | None = None,
                     learning_day: int | None = None, evaluate: bool = True,
                     focus: list[str] | None = None, provider: AIProvider | None = None) -> dict:
    """Returns {session, transcript, metrics, evaluation|None, evaluation_error|None}."""
    if audio.is_silent:
        raise SpeechError("No speech was detected in the recording. Check your microphone and try again.")
    p = provider or AIProvider()
    tr = transcribe(db, rec, p)
    metrics = speech_metrics(tr.text, audio)
    ss = SpeakingSession(
        recording_id=rec.id, transcription_id=tr.id, context=context, task_id=task_id,
        assessment_id=assessment_id, learning_day=learning_day, prompt=prompt,
        duration_seconds=audio.duration_seconds, speech_seconds=metrics["speech_seconds"],
        word_count=metrics["word_count"], speaking_rate_wpm=metrics["speaking_rate_wpm"],
        filler_count=metrics["filler_count"], fillers_per_minute=metrics["fillers_per_minute"],
        filler_percentage=metrics["filler_percentage"],
        metrics={**metrics, "transcription_source": tr.source, "transcription_model": tr.model},
    )
    db.add(ss)
    db.commit()
    out = {"session": ss, "transcript": tr.text, "transcription_source": tr.source, "metrics": ss.metrics,
           "evaluation": None, "evaluation_error": None, "feedback_id": None}
    if not evaluate:
        return out
    try:
        ev, model = Agents(db, p).evaluate_speaking(prompt, tr.text, metrics, focus or [])
    except AIError as e:
        out["evaluation_error"] = str(e)
        return out
    fb = AIFeedback(kind=f"speaking:{context}", task_id=task_id, speaking_session_id=ss.id,
                    assessment_id=assessment_id, model=model, analysis_basis="transcript",
                    payload=ev.model_dump())
    db.add(fb)
    if context != "assessment":
        record_grammar_mistakes(db, [g.model_dump() for g in ev.grammar_errors], source=context,
                                learning_day=learning_day)
    db.commit()
    out["evaluation"] = ev.model_dump()
    out["feedback_id"] = fb.id
    return out


def record_grammar_mistakes(db: Session, errors: list[dict], source: str, learning_day: int | None) -> None:
    from datetime import date

    for g in errors[:8]:
        if not g.get("original") or not g.get("corrected") or g["original"].strip() == g["corrected"].strip():
            continue
        db.add(GrammarMistake(category=(g.get("category") or "other").lower()[:60], original=g["original"],
                              corrected=g["corrected"], explanation=g.get("explanation", "") or g.get("why", ""),
                              source=source, learning_day=learning_day, due_date=date.today()))


# ------------------------------------------------------------------ pronunciation
PRON_FEATURES = ["word_pronunciation", "syllable_clarity", "word_stress", "rhythm", "intonation",
                 "consonant_clarity", "vowel_clarity", "intelligibility", "consistency"]


def analyse_pronunciation(db: Session, rec: Recording, audio: AudioMetrics, *, reference_text: str | None,
                          focus: str = "", task_id: int | None = None, assessment_id: int | None = None,
                          provider: AIProvider | None = None) -> PronunciationRecord:
    if audio.is_silent:
        raise SpeechError("No speech was detected in the recording.")
    p = provider or AIProvider()
    prefs = db.scalar(select(LearningPreferences)) or LearningPreferences()
    caps = get_capabilities(db)
    payload: dict
    basis: str
    ratio = None
    if caps.get("audio_input", {}).get("ok"):
        try:
            res, model = Agents(db, p).analyse_pronunciation(recording_bytes(rec), reference_text, focus,
                                                             prefs.reference_accent, prefs.accent_goal or "clarity")
            basis = "audio"
            payload = {**res.model_dump(), "model": model}
            if reference_text and res.heard_text:
                ratio = word_match_ratio(reference_text, res.heard_text)
        except AIError as e:
            log.warning("audio pronunciation analysis failed, falling back to transcript: %s", e)
            basis, payload = "transcript", {"audio_error": str(e)}
    else:
        basis, payload = "transcript", {}
    if basis == "transcript":
        tr = transcribe(db, rec, p)
        ratio = word_match_ratio(reference_text, tr.text) if reference_text else None
        payload.update({
            "heard_text": tr.text,
            "scores": {f: None for f in PRON_FEATURES},
            "unavailable": ["Audio-level pronunciation analysis is unavailable: the configured audio model "
                            "has not been verified to accept audio. Only a transcript-based intelligibility "
                            "check (how many words a speech recogniser understood) was performed."],
            "word_issues": _missing_words(reference_text, tr.text) if reference_text else [],
            "strengths": [], "improvements": [], "drills": [],
        })
    pr = PronunciationRecord(recording_id=rec.id, task_id=task_id, assessment_id=assessment_id,
                             target_text=reference_text or "", focus=focus, analysis_basis=basis,
                             word_match_ratio=ratio, scores=payload.get("scores", {}), feedback=payload)
    db.add(pr)
    db.commit()
    return pr


def _missing_words(reference: str, heard: str) -> list[dict]:
    from .analysis import tokenize

    heard_set = {w.lower() for w in tokenize(heard)}
    missing = [w for w in tokenize(reference) if w.isalpha() and w.lower() not in heard_set]
    return [{"word": w, "heard_as": "", "issue": "Not recognised by the speech recogniser",
             "tip": "Say this word slowly and clearly, stressing the correct syllable."} for w in missing[:6]]


# ------------------------------------------------------------------ TTS (provider endpoint)
def tts_cached(db: Session, text: str, voice: str = "alloy", speed: float = 1.0,
               provider: AIProvider | None = None) -> Path:
    model = get_role(db, "tts").model
    key = hashlib.sha256(f"{model}|{voice}|{speed}|{text}".encode()).hexdigest()[:32]
    path = get_settings().tts_cache_dir / f"{key}.mp3"
    if not path.exists():
        audio = (provider or AIProvider()).speech(model, text, voice=voice, speed=speed)
        path.write_bytes(audio)
    return path
