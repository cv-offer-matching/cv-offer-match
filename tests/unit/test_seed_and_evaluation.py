from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from cv_match.config import Settings
from cv_match.db import Database
from cv_match.main import create_app
from cv_match.models import (
    EvaluationRun,
    Offer,
    Resume,
    SeedMetadata,
)
from cv_match.services.preprocessing import Preprocessor
from cv_match.services.seeding import SEED_VERSION, seed_database
from cv_match.services.skills import SkillExtractor


def test_seed_replaces_legacy_seeded_rows_and_is_idempotent(tmp_path: Path):
    preprocessor = Preprocessor(default_language="en")
    skills = SkillExtractor()
    db = Database(f"sqlite:///{tmp_path / 'seed.db'}")
    db.create_all()

    with db.session() as session:
        # Legacy seeded rows and an evaluation from an older code version.
        session.add(
            Offer(
                id="J_000001",
                title="Legacy",
                description="legacy",
                must_have_skills=[],
                nice_to_have_skills=[],
                cleaned_text="legacy",
            )
        )
        session.add(
            Resume(
                id="R_000001",
                candidate_name="Legacy",
                raw_text="legacy",
                cleaned_text="legacy",
                skills=[],
                warnings=[],
            )
        )
        session.add(
            EvaluationRun(
                id="er_legacy",
                dataset="bundled",
                methods=["hybrid"],
                k=10,
                sample_size=8,
                seed=42,
                status="running",
            )
        )
        # User-created rows must survive a seed refresh.
        session.add(
            Offer(
                id="custom_offer",
                title="Custom",
                description="custom",
                must_have_skills=[],
                nice_to_have_skills=[],
                cleaned_text="custom",
            )
        )
        session.flush()

    with db.session() as session:
        resumes, offers = seed_database(session, preprocessor, skills)
        assert (resumes, offers) == (24, 300)
        assert session.get(Offer, "J_000001") is None
        assert session.get(Resume, "R_000001") is None
        assert session.get(Offer, "custom_offer") is not None
        assert session.get(EvaluationRun, "er_legacy") is None
        marker = session.get(SeedMetadata, "seeded_corpus_version")
        assert marker is not None and marker.value == SEED_VERSION
        assert session.query(Offer).count() == 301
        assert session.query(Resume).count() == 24

    with db.session() as session:
        assert seed_database(session, preprocessor, skills) == (0, 0)

    with db.session() as session:
        resumes, offers = seed_database(session, preprocessor, skills, force=True)
        assert (resumes, offers) == (24, 300)
        assert session.get(Offer, "custom_offer") is not None


def test_interrupted_evaluation_runs_are_failed_on_startup(tmp_path: Path):
    db_path = tmp_path / "stale.db"
    settings = Settings(
        database_url=f"sqlite:///{db_path}",
        upload_dir=tmp_path / "uploads",
        auto_seed=True,
        embedding_enabled=False,
    )
    # First startup creates schema + seed.
    with TestClient(create_app(settings)):
        pass

    db = Database(settings.database_url)
    with db.session() as session:
        session.add(
            EvaluationRun(
                id="er_stuck",
                dataset="michaelozon/candidate-matching-synthetic",
                methods=["hybrid"],
                k=10,
                sample_size=2,
                seed=42,
                status="running",
                started_at=datetime.now(timezone.utc),
            )
        )
    db.dispose()

    with TestClient(create_app(settings)) as client:
        run = client.get("/api/v1/evaluation/runs/er_stuck").json()
        assert run["status"] == "failed"
        assert "interrupted" in run["error"]
        assert run["finished_at"] is not None
