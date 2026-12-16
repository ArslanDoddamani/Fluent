"""Backup / restore of the SQLite database (and optionally audio), plus audio retention."""
from __future__ import annotations

import io
import shutil
import sqlite3
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import reset_engine, run_migrations
from ..models import Recording


def create_backup(include_audio: bool = False) -> Path:
    s = get_settings()
    name = f"fluent90-backup-{datetime.now():%Y%m%d-%H%M%S}{'-with-audio' if include_audio else ''}.zip"
    out = s.backup_dir / name
    tmp_db = s.backup_dir / ".snapshot.db"
    src = sqlite3.connect(s.db_path)
    dst = sqlite3.connect(tmp_db)
    with dst:
        src.backup(dst)  # consistent online snapshot
    src.close()
    dst.close()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(tmp_db, "fluent90.db")
        z.writestr("BACKUP_INFO.txt", f"Fluent90 backup created {datetime.now().isoformat()}\n")
        if include_audio:
            for f in s.audio_dir.rglob("*.wav"):
                z.write(f, f"audio/{f.relative_to(s.audio_dir)}")
    tmp_db.unlink(missing_ok=True)
    return out


def list_backups() -> list[dict]:
    s = get_settings()
    return [{"name": p.name, "size_bytes": p.stat().st_size,
             "created": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")}
            for p in sorted(s.backup_dir.glob("fluent90-backup-*.zip"), reverse=True)]


def restore_backup(data: bytes) -> dict:
    s = get_settings()
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise ValueError("Not a valid Fluent90 backup (zip) file") from e
    if "fluent90.db" not in z.namelist():
        raise ValueError("Backup does not contain fluent90.db")
    # validate the database before replacing anything
    tmp = s.backup_dir / ".restore.db"
    tmp.write_bytes(z.read("fluent90.db"))
    con = sqlite3.connect(tmp)
    try:
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    finally:
        con.close()
    if "user_profile" not in tables:
        tmp.unlink(missing_ok=True)
        raise ValueError("Backup database is not a Fluent90 database")
    safety = create_backup(include_audio=False)  # always keep a copy of the current state
    reset_engine()
    for suffix in ("", "-wal", "-shm"):
        Path(str(s.db_path) + suffix).unlink(missing_ok=True)
    shutil.move(tmp, s.db_path)
    restored_audio = 0
    for n in z.namelist():
        if n.startswith("audio/") and n.endswith(".wav") and ".." not in n:
            dest = s.audio_dir / n[len("audio/"):]
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(n))
            restored_audio += 1
    run_migrations()
    return {"restored": True, "audio_files": restored_audio, "safety_backup": safety.name}


def backup_path(name: str) -> Path:
    s = get_settings()
    p = (s.backup_dir / name).resolve()
    if p.parent != s.backup_dir.resolve() or not p.exists():
        raise FileNotFoundError(name)
    return p


def apply_retention(db: Session, days: int) -> int:
    """Delete audio files older than `days` (0 = keep forever). Metadata and transcripts are kept."""
    if days <= 0:
        return 0
    cutoff = datetime.now() - timedelta(days=days)
    n = 0
    for rec in db.scalars(select(Recording).where(Recording.created_at < cutoff, Recording.deleted.is_(False))):
        (get_settings().data_dir / rec.path).unlink(missing_ok=True)
        rec.deleted = True
        n += 1
    db.commit()
    return n
