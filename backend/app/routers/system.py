from __future__ import annotations

import shutil

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..ai import config_store as CS
from ..ai.capabilities import get_capabilities, probe
from ..ai.provider import AIProvider
from ..audio.speech import recording_bytes, tts_cached
from ..config import get_settings, read_secret, write_secret
from ..db import get_db
from ..models import Recording, UserProfile
from ..services import backup as BK
from ..services.tasks import prefs

router = APIRouter(prefix="/api")


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("select 1"))
    return {"ok": True}


@router.get("/status")
def status(db: Session = Depends(get_db)):
    s = get_settings()
    caps = get_capabilities(db)
    profile = db.scalar(select(UserProfile))
    db_ok = True
    try:
        db.execute(text("select count(*) from alembic_version"))
    except Exception:
        db_ok = False
    return {
        "config": {"api_key_set": bool(read_secret("IQ_API_KEY")), "base_url": AIProvider().base_url},
        "database": {"ok": db_ok, "path": str(s.db_path)},
        "capabilities": caps,
        "capabilities_checked": bool(caps.get("checked_at")),
        "onboarding_completed": bool(profile and profile.onboarding_completed),
    }


def _mask(key: str) -> str | None:
    return None if not key else ("•" * 8 + key[-4:])


@router.get("/settings")
def get_all(db: Session = Depends(get_db)):
    p = prefs(db)
    s = get_settings()
    return {
        "connection": {"base_url": AIProvider().base_url, "api_key_masked": _mask(read_secret("IQ_API_KEY"))},
        "models": [{"role": r.role, "description": CS.ROLES[r.role][0], "model": r.model, "temperature": r.temperature,
                    "max_tokens": r.max_tokens} for r in CS.all_roles(db)],
        "modes": CS.modes(db),
        "preferences": {"reference_accent": p.reference_accent, "accent_goal": p.accent_goal or "clarity",
                        "daily_minutes": p.daily_minutes, "theme": p.theme,
                        "allow_early_next_day": p.allow_early_next_day,
                        "audio_retention_days": CS.get_setting(db, "audio_retention_days", s.audio_retention_days),
                        "tts_voice": CS.get_setting(db, "tts_voice", "alloy")},
        "capabilities": get_capabilities(db),
        "storage": {"data_dir": str(s.data_dir), "database": str(s.db_path), "audio_dir": str(s.audio_dir),
                    "backup_dir": str(s.backup_dir)},
    }


class RoleIn(BaseModel):
    model: str
    temperature: float | None = None
    max_tokens: int | None = None


@router.put("/settings/models")
def put_models(roles: dict[str, RoleIn], db: Session = Depends(get_db)):
    for role, cfg in roles.items():
        if role not in CS.ROLES:
            raise HTTPException(400, f"Unknown role {role}")
        if not cfg.model.strip():
            raise HTTPException(400, f"Model for {role} cannot be empty")
        r = CS.get_role(db, role)
        r.model, r.temperature, r.max_tokens = cfg.model.strip(), cfg.temperature, cfg.max_tokens
    db.commit()
    # model changes invalidate verified capabilities
    caps = CS.get_setting(db, "capabilities") or {}
    if caps:
        caps["stale"] = True
        CS.set_setting(db, "capabilities", caps)
    return get_all(db)


class ConnectionIn(BaseModel):
    base_url: str | None = None
    api_key: str | None = None


@router.put("/settings/connection")
def put_connection(body: ConnectionIn, db: Session = Depends(get_db)):
    if body.base_url is not None:
        if not body.base_url.startswith(("http://", "https://")):
            raise HTTPException(400, "Base URL must start with http:// or https://")
        write_secret("IQ_API_BASE_URL", body.base_url.strip())
    if body.api_key is not None:
        write_secret("IQ_API_KEY", body.api_key.strip())
    return get_all(db)


class PrefsIn(BaseModel):
    reference_accent: str | None = None
    accent_goal: str | None = None
    daily_minutes: int | None = None
    theme: str | None = None
    allow_early_next_day: bool | None = None
    transcription_mode: str | None = None
    tts_mode: str | None = None
    local_whisper_model: str | None = None
    audio_retention_days: int | None = None
    tts_voice: str | None = None


@router.put("/settings/preferences")
def put_prefs(body: PrefsIn, db: Session = Depends(get_db)):
    p = prefs(db)
    if body.reference_accent:
        if body.reference_accent not in ("en-IN", "en-GB", "en-US"):
            raise HTTPException(400, "Accent must be en-IN, en-GB or en-US")
        p.reference_accent = body.reference_accent
    if body.accent_goal:
        if body.accent_goal not in ("clarity", "en-US", "en-GB"):
            raise HTTPException(400, "Accent goal must be clarity, en-US or en-GB")
        if body.accent_goal != p.accent_goal:
            p.accent_goal = body.accent_goal
            db.commit()
            from ..services.curriculum import apply_accent_goal
            apply_accent_goal(db, body.accent_goal)
    if body.daily_minutes:
        p.daily_minutes = body.daily_minutes
    if body.theme:
        p.theme = body.theme
    if body.allow_early_next_day is not None:
        p.allow_early_next_day = body.allow_early_next_day
    db.commit()
    for k in ("transcription_mode", "tts_mode", "local_whisper_model", "audio_retention_days", "tts_voice"):
        v = getattr(body, k)
        if v is not None:
            CS.set_setting(db, k, v)
    return get_all(db)


@router.post("/settings/test")
def test_capabilities(db: Session = Depends(get_db)):
    return probe(db)


@router.get("/settings/available-models")
def available_models():
    return {"models": AIProvider().list_models()}


class TTSIn(BaseModel):
    text: str
    voice: str | None = None
    speed: float = 1.0


@router.post("/tts")
def tts(body: TTSIn, db: Session = Depends(get_db)):
    if len(body.text) > 4000:
        raise HTTPException(400, "Text too long")
    path = tts_cached(db, body.text, voice=body.voice or CS.get_setting(db, "tts_voice", "alloy"), speed=body.speed)
    return FileResponse(path, media_type="audio/mpeg")


@router.get("/recordings/{rec_id}")
def recording(rec_id: int, db: Session = Depends(get_db)):
    rec = db.get(Recording, rec_id)
    if not rec:
        raise HTTPException(404, "Recording not found")
    return Response(recording_bytes(rec), media_type="audio/wav")


# ------------------------------------------------------------------ backups
class BackupIn(BaseModel):
    include_audio: bool = False


@router.get("/backups")
def backups():
    return {"backups": BK.list_backups(), "directory": str(get_settings().backup_dir)}


@router.post("/backups")
def make_backup(body: BackupIn):
    p = BK.create_backup(body.include_audio)
    return {"name": p.name, "backups": BK.list_backups()}


@router.get("/backups/{name}")
def download_backup(name: str):
    try:
        p = BK.backup_path(name)
    except FileNotFoundError:
        raise HTTPException(404, "Backup not found")
    return FileResponse(p, media_type="application/zip", filename=name)


@router.post("/backups/restore")
async def restore(file: UploadFile = File(...)):
    data = await file.read()
    try:
        return BK.restore_backup(data)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/system/disk")
def disk():
    s = get_settings()
    total = sum(f.stat().st_size for f in s.audio_dir.rglob("*") if f.is_file())
    return {"audio_bytes": total, "free_bytes": shutil.disk_usage(s.data_dir).free}
