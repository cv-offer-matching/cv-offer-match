"""Shared helpers for API routers."""

from __future__ import annotations

import uuid

from cv_match.models import Resume
from cv_match.schemas import ResumeOut, ResumeSummary


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def resume_to_out(row: Resume) -> ResumeOut:
    return ResumeOut(
        id=row.id,
        candidate_name=row.candidate_name,
        filename=row.filename,
        text=row.raw_text,
        cleaned_text=row.cleaned_text,
        skills=list(row.skills or []),
        warnings=list(row.warnings or []),
        years_experience=row.years_experience,
        seniority=row.seniority,
        industry=row.industry,
        created_at=row.created_at,
    )


def resume_to_summary(row: Resume) -> ResumeSummary:
    return ResumeSummary(
        id=row.id,
        candidate_name=row.candidate_name,
        filename=row.filename,
        skills=list(row.skills or []),
        years_experience=row.years_experience,
        seniority=row.seniority,
        created_at=row.created_at,
    )
