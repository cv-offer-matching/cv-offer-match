"""FastAPI application factory."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import update

from cv_match.api.routes import evaluation, health, matching, offers, resumes, skills
from cv_match.config import Settings, get_settings
from cv_match.container import build_container
from cv_match.errors import install_error_handlers
from cv_match.models import EvaluationRun
from cv_match.services.seeding import seed_database

logger = logging.getLogger("cv_match")
STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    container = build_container(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        container.db.create_all()
        with container.db.session() as db:
            # A background evaluation cannot survive a process restart: mark
            # interrupted runs clearly instead of leaving them "running" forever.
            db.execute(
                update(EvaluationRun)
                .where(EvaluationRun.status.in_(["queued", "running"]))
                .values(
                    status="failed",
                    error="Evaluation was interrupted before completion (server restarted).",
                    finished_at=datetime.now(timezone.utc),
                )
            )
            if settings.auto_seed:
                resume_count, offer_count = seed_database(
                    db, container.preprocessor, container.skills
                )
                if offer_count or resume_count:
                    logger.info("Seeded %s resumes and %s offers.", resume_count, offer_count)
        yield
        container.db.dispose()

    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description=(
            "Explainable CV–offer matching: lexical and semantic scoring, skill "
            "gap analysis, ranking, and evaluation."
        ),
        lifespan=lifespan,
    )
    app.state.container = container

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.cors_origins != ["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)

    for router in (
        health.router,
        resumes.router,
        offers.router,
        matching.router,
        skills.router,
        evaluation.router,
    ):
        app.include_router(router, prefix="/api/v1")

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
