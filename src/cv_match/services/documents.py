"""Internal document types used by the matching engine."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class ResumeDocument:
    id: str
    text: str
    cleaned_text: str
    skills: list[str] = field(default_factory=list)
    years_experience: int | None = None
    seniority: str | None = None
    industry: str | None = None
    title: str | None = None


@dataclass(slots=True)
class OfferDocument:
    id: str
    title: str
    text: str
    cleaned_text: str
    must_have_skills: list[str] = field(default_factory=list)
    nice_to_have_skills: list[str] = field(default_factory=list)
    seniority: str | None = None
    min_years_experience: int | None = None
    industry: str | None = None
    location: str | None = None


def resume_from_orm(row) -> ResumeDocument:
    return ResumeDocument(
        id=row.id,
        text=row.raw_text,
        cleaned_text=row.cleaned_text,
        skills=list(row.skills or []),
        years_experience=row.years_experience,
        seniority=row.seniority,
        industry=row.industry,
        title=row.candidate_name,
    )


def offer_from_orm(row) -> OfferDocument:
    return OfferDocument(
        id=row.id,
        title=row.title,
        text=row.description,
        cleaned_text=row.cleaned_text,
        must_have_skills=list(row.must_have_skills or []),
        nice_to_have_skills=list(row.nice_to_have_skills or []),
        seniority=row.seniority,
        min_years_experience=row.min_years_experience,
        industry=row.industry,
        location=row.location,
    )
