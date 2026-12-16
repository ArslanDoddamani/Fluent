"""Model-role configuration persisted in the DB, with defaults from the environment."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AIModelConfig, AppSetting

# role -> (description, default temperature, default max_tokens)
ROLES: dict[str, tuple[str, float | None, int | None]] = {
    "audio": ("Audio understanding: pronunciation analysis & verbatim transcription from audio", 0.2, 8000),
    "reasoning": ("Reasoning & evaluation: speaking feedback, assessment rating, curriculum, progress", 0.3, 8000),
    "text": ("Text generation: daily vocabulary, spelling, grammar & listening content", 0.7, 8000),
    "conversation": ("Conversation partner: low-latency role-play replies", 0.8, 2000),
    "transcription": ("Transcription endpoint model (/audio/transcriptions)", None, None),
    "tts": ("Text-to-speech endpoint model (/audio/speech)", None, None),
}


def _env_default(role: str) -> str:
    s = get_settings()
    return {
        "audio": s.model_audio, "reasoning": s.model_reasoning, "text": s.model_text,
        "conversation": s.model_conversation, "transcription": s.model_transcription, "tts": s.model_tts,
    }[role]


def get_role(db: Session, role: str) -> AIModelConfig:
    row = db.get(AIModelConfig, role)
    if row is None:
        _, temp, toks = ROLES[role]
        row = AIModelConfig(role=role, model=_env_default(role), temperature=temp, max_tokens=toks)
        db.add(row)
        db.commit()
    return row


def all_roles(db: Session) -> list[AIModelConfig]:
    return [get_role(db, r) for r in ROLES]


def get_setting(db: Session, key: str, default=None):
    row = db.get(AppSetting, key)
    return row.value if row is not None else default


def set_setting(db: Session, key: str, value) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value, updated_at=datetime.now()))
    else:
        row.value = value
        row.updated_at = datetime.now()
    db.commit()


def modes(db: Session) -> dict[str, str]:
    s = get_settings()
    return {
        "transcription_mode": get_setting(db, "transcription_mode", s.transcription_mode),
        "tts_mode": get_setting(db, "tts_mode", s.tts_mode),
        "local_whisper_model": get_setting(db, "local_whisper_model", "base.en"),
    }
