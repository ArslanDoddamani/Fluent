"""DEV/TEST ONLY: run the real backend against the offline FakeAI provider (no network, no API key).

Used for browser end-to-end tests of the UI. Never used by scripts/start.sh. All AI output from this
server is canned test data. Usage:  .venv/bin/python -m tests.fake_server  (port 8799, temp data dir)
"""
import os
import sys
import tempfile

os.environ.setdefault("FLUENT90_DATA_DIR", tempfile.mkdtemp(prefix="f90-e2e-"))
os.environ.setdefault("IQ_API_KEY", "fake-e2e-key")
os.environ.setdefault("IQ_API_BASE_URL", "https://llm.example.com")

import uvicorn  # noqa: E402

from app.ai import provider  # noqa: E402

from .fake_ai import FakeAI  # noqa: E402

provider.DEFAULT_TRANSPORT = FakeAI().transport
print(f"[fake_server] TEST MODE — canned AI responses. Data dir: {os.environ['FLUENT90_DATA_DIR']}", file=sys.stderr)
uvicorn.run("app.main:app", host="127.0.0.1", port=int(os.environ.get("PORT", "8799")))
