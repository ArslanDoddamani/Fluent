"""Fluent90 backend entry point."""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .ai.provider import AIError, AINotConfigured
from .audio.speech import SpeechError
from .config import get_settings
from .db import SessionLocal, run_migrations
from .routers import assessments, daily, progress, system
from .services.assessment import AssessmentError
from .services.tasks import TaskError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# never log request bodies / headers (API key, audio)
logging.getLogger("httpx").setLevel(logging.WARNING)


def create_app(migrate: bool = True) -> FastAPI:
    app = FastAPI(title="Fluent90", version="1.0.0")
    s = get_settings()
    app.add_middleware(CORSMiddleware, allow_origins=[s.fluent90_frontend_origin, "http://127.0.0.1:5173"],
                       allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(AINotConfigured)
    async def _nc(_: Request, e: AINotConfigured):
        return JSONResponse(status_code=503, content={"detail": str(e), "kind": "ai_not_configured"})

    @app.exception_handler(AIError)
    async def _ai(_: Request, e: AIError):
        return JSONResponse(status_code=502, content={"detail": str(e), "kind": "ai_error"})

    @app.exception_handler(SpeechError)
    async def _sp(_: Request, e: SpeechError):
        return JSONResponse(status_code=422, content={"detail": str(e), "kind": "speech_error"})

    @app.exception_handler(TaskError)
    async def _te(_: Request, e: TaskError):
        return JSONResponse(status_code=400, content={"detail": str(e), "kind": "task_error"})

    @app.exception_handler(AssessmentError)
    async def _ae(_: Request, e: AssessmentError):
        return JSONResponse(status_code=400, content={"detail": str(e), "kind": "assessment_error"})

    for r in (system.router, assessments.router, daily.router, progress.router):
        app.include_router(r)

    if migrate:
        @app.on_event("startup")
        def _startup():
            run_migrations()
            from .ai.config_store import get_setting
            from .services.backup import apply_retention
            db = SessionLocal()
            try:
                days = get_setting(db, "audio_retention_days", s.audio_retention_days) or 0
                n = apply_retention(db, int(days))
                if n:
                    logging.getLogger("fluent90").info("Retention: removed %d old recordings", n)
            finally:
                db.close()
    return app


app = create_app()
