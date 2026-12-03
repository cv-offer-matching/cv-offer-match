"""Seed the database with the bundled demo corpus."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cv_match.models import Offer, Resume
from cv_match.services.preprocessing import Preprocessor
from cv_match.services.skills import SkillExtractor

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def seed_database(
    session: Session,
    preprocessor: Preprocessor,
    skills: SkillExtractor,
    *,
    force: bool = False,
) -> tuple[int, int]:
    existing = session.scalar(select(func.count()).select_from(Offer)) or 0
    if existing and not force:
        return 0, 0

    offers_raw = json.loads((DATA_DIR / "sample_offers.json").read_text(encoding="utf-8"))
    resumes_raw = json.loads((DATA_DIR / "sample_resumes.json").read_text(encoding="utf-8"))

    offer_count = 0
    for item in offers_raw:
        if session.get(Offer, item["id"]) is not None:
            continue
        text = item["description"]
        session.add(
            Offer(
                id=item["id"],
                title=item["title"],
                description=text,
                company=item.get("company"),
                location=item.get("location"),
                must_have_skills=skills.canonicalize_list(item.get("must_have_skills", [])),
                nice_to_have_skills=skills.canonicalize_list(item.get("nice_to_have_skills", [])),
                cleaned_text=preprocessor.clean_for_matching(text),
                seniority=item.get("seniority"),
                min_years_experience=item.get("min_years_experience"),
                industry=item.get("industry"),
            )
        )
        offer_count += 1

    resume_count = 0
    for item in resumes_raw:
        if session.get(Resume, item["id"]) is not None:
            continue
        text = item["text"]
        extracted = [hit.canonical for hit in skills.extract(text, fuzzy=False)]
        explicit = skills.canonicalize_list(item.get("skills", []))
        merged = skills.canonicalize_list([*explicit, *extracted])
        session.add(
            Resume(
                id=item["id"],
                candidate_name=item.get("candidate_name"),
                filename=None,
                raw_text=text,
                cleaned_text=preprocessor.clean_for_matching(text),
                skills=merged,
                warnings=[],
                years_experience=item.get("years_experience"),
                seniority=item.get("seniority"),
                industry=item.get("industry"),
            )
        )
        resume_count += 1

    return resume_count, offer_count
