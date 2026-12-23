"""Seed the database with a deterministic Michaelozon dataset subset."""

from __future__ import annotations

import re

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from cv_match.models import (
    EvaluationRun,
    MatchResult,
    MatchRun,
    Offer,
    Resume,
    SeedMetadata,
)
from cv_match.services.datasets import DatasetService
from cv_match.services.preprocessing import Preprocessor
from cv_match.services.skills import SkillExtractor

SEED_SAMPLE_SIZE = 24
SEED_RANDOM_STATE = 42
SEED_VERSION = "michaelozon-subset-24cv-300offers-seed42-v1"
SEED_METADATA_KEY = "seeded_corpus_version"
_SEEDED_RESUME_RE = re.compile(r"^(R_\d+|r_sample_.*)$")
_SEEDED_OFFER_RE = re.compile(r"^(J_\d+|o_sample_.*)$")


def _clear_stale_seeded_rows(session: Session) -> None:
    resume_ids = [
        row_id
        for (row_id,) in session.execute(select(Resume.id)).all()
        if _SEEDED_RESUME_RE.match(row_id)
    ]
    offer_ids = [
        row_id
        for (row_id,) in session.execute(select(Offer.id)).all()
        if _SEEDED_OFFER_RE.match(row_id)
    ]
    run_ids = (
        list(
            session.scalars(
                select(MatchRun.id).where(MatchRun.resume_id.in_(resume_ids))
            ).all()
        )
        if resume_ids
        else []
    )
    if run_ids or offer_ids:
        conditions = []
        if run_ids:
            conditions.append(MatchResult.run_id.in_(run_ids))
        if offer_ids:
            conditions.append(MatchResult.offer_id.in_(offer_ids))
        # Build an OR condition without importing SQLAlchemy operator noise.
        for condition in conditions:
            session.execute(delete(MatchResult).where(condition))
    if run_ids:
        session.execute(delete(MatchRun).where(MatchRun.id.in_(run_ids)))
    if resume_ids:
        session.execute(delete(Resume).where(Resume.id.in_(resume_ids)))
    if offer_ids:
        session.execute(delete(Offer).where(Offer.id.in_(offer_ids)))
    # Evaluation history refers to the old corpus: clear it when the seed changes.
    session.execute(delete(EvaluationRun))


def seed_database(
    session: Session,
    preprocessor: Preprocessor,
    skills: SkillExtractor,
    *,
    force: bool = False,
) -> tuple[int, int]:
    marker = session.get(SeedMetadata, SEED_METADATA_KEY)
    existing_offers = session.scalar(select(func.count()).select_from(Offer)) or 0
    if (
        marker is not None
        and marker.value == SEED_VERSION
        and not force
        and existing_offers > 0
    ):
        return 0, 0

    data = DatasetService(preprocessor).load(
        "michaelozon/candidate-matching-synthetic",
        sample_size=SEED_SAMPLE_SIZE,
        seed=SEED_RANDOM_STATE,
    )

    # Initial legacy seed, changed seed version, or explicit --force: remove only
    # previous seeded R_/J_ rows, preserve user-created r_/custom offers, and
    # replace the seeded corpus with the current deterministic Michaelozon subset.
    if existing_offers or marker is not None or force:
        _clear_stale_seeded_rows(session)

    offer_count = 0
    for document in data.offers:
        if session.get(Offer, document.id) is not None:
            continue
        session.add(
            Offer(
                id=document.id,
                title=document.title,
                description=document.text,
                company=None,
                location=document.location,
                must_have_skills=skills.canonicalize_list(document.must_have_skills),
                nice_to_have_skills=skills.canonicalize_list(document.nice_to_have_skills),
                cleaned_text=document.cleaned_text,
                seniority=document.seniority,
                min_years_experience=document.min_years_experience,
                industry=document.industry,
            )
        )
        offer_count += 1

    resume_count = 0
    for document in data.resumes:
        if session.get(Resume, document.id) is not None:
            continue
        session.add(
            Resume(
                id=document.id,
                candidate_name=document.title,
                filename=None,
                raw_text=document.text,
                cleaned_text=document.cleaned_text,
                skills=skills.canonicalize_list(document.skills),
                warnings=[],
                years_experience=document.years_experience,
                seniority=document.seniority,
                industry=document.industry,
            )
        )
        resume_count += 1

    if marker is None:
        session.add(SeedMetadata(key=SEED_METADATA_KEY, value=SEED_VERSION))
    else:
        marker.value = SEED_VERSION
    session.flush()
    return resume_count, offer_count
