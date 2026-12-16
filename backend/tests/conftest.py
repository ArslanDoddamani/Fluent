import os
import sys
from pathlib import Path

os.environ["FLUENT90_SYNC_GENERATION"] = "1"
os.environ["IQ_API_KEY"] = "test-key-123456"
os.environ["IQ_API_BASE_URL"] = "https://llm.example.com"
os.environ.pop("FLUENT90_FAKE_TODAY", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.ai import provider as provider_mod  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import reset_engine, run_migrations  # noqa: E402

from .fake_ai import FakeAI  # noqa: E402

PROBE_WAV = Path(__file__).resolve().parents[1] / "app" / "content" / "probe_speech.wav"


@pytest.fixture()
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FLUENT90_DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    reset_engine()
    run_migrations()
    yield tmp_path / "data"
    reset_engine()
    get_settings.cache_clear()


@pytest.fixture()
def fake_ai(monkeypatch):
    f = FakeAI()
    monkeypatch.setattr(provider_mod, "DEFAULT_TRANSPORT", f.transport)
    monkeypatch.setattr(provider_mod.time, "sleep", lambda s: None)  # no real backoff waits
    return f


@pytest.fixture()
def client(data_dir, fake_ai):
    from app.main import create_app
    return TestClient(create_app(migrate=False))


@pytest.fixture()
def wav() -> bytes:
    return PROBE_WAV.read_bytes()


def long_wav(seconds: float = 40.0) -> bytes:
    """Repeat the probe speech clip to make a longer recording."""
    import io
    import wave

    with wave.open(str(PROBE_WAV), "rb") as w:
        params = w.getparams()
        frames = w.readframes(w.getnframes())
    reps = max(1, int(seconds / (len(frames) / 2 / params.framerate)) + 1)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setparams(params)
        out.writeframes(frames * reps)
    return buf.getvalue()
