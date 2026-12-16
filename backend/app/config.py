"""Application configuration.

Secrets (the API key) come from environment variables or the local secrets file
`<data_dir>/secrets.env` (chmod 600). They are never returned to the frontend.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"),),
        env_prefix="",
        extra="ignore",
    )

    fluent90_data_dir: str = str(PROJECT_ROOT / "data")
    fluent90_backend_port: int = 8765
    fluent90_frontend_origin: str = "http://localhost:5173"

    iq_api_base_url: str = ""  # set IQ_API_BASE_URL in .env (or in Settings)
    iq_api_key: str = ""

    # Model defaults (overridable in Settings UI; DB values win once saved)
    model_audio: str = "gemini-4-carbon"
    model_reasoning: str = "claude-sonnet-5-5"
    model_text: str = "claude-sonnet-5-5"
    model_conversation: str = "claude-sonnet-5-5"
    model_transcription: str = "gpt-4o-transcribe-diarize"
    model_tts: str = "gpt-4o-mini-tts"
    transcription_mode: str = "auto"  # auto | endpoint | audio_model | local_whisper
    tts_mode: str = "auto"  # auto | endpoint | browser

    ai_timeout_seconds: float = 90.0
    ai_max_retries: int = 3
    audio_retention_days: int = 0  # 0 = keep forever

    @property
    def data_dir(self) -> Path:
        p = Path(self.fluent90_data_dir).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def db_path(self) -> Path:
        return self.data_dir / "fluent90.db"

    @property
    def audio_dir(self) -> Path:
        p = self.data_dir / "audio"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def tts_cache_dir(self) -> Path:
        p = self.data_dir / "tts_cache"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def backup_dir(self) -> Path:
        p = self.data_dir / "backups"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def secrets_file(self) -> Path:
        return self.data_dir / "secrets.env"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def read_secret(name: str) -> str:
    """Secrets file wins over env so the Settings UI can update the key at runtime."""
    s = get_settings()
    if s.secrets_file.exists():
        for line in s.secrets_file.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                if k.strip() == name and v.strip():
                    return v.strip()
    return os.environ.get(name, "") or getattr(s, name.lower(), "")


def write_secret(name: str, value: str) -> None:
    s = get_settings()
    lines: list[str] = []
    if s.secrets_file.exists():
        lines = [ln for ln in s.secrets_file.read_text().splitlines() if not ln.startswith(f"{name}=")]
    if value:
        lines.append(f"{name}={value}")
    s.secrets_file.write_text("\n".join(lines) + "\n")
    os.chmod(s.secrets_file, 0o600)
