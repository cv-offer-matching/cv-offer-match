"""Pydantic request and response contracts for the public API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Method = Literal["tfidf", "embedding", "hybrid"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict = Field(default_factory=dict)
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    database: str
    models: dict[str, str]


class MethodInfo(BaseModel):
    name: str
    status: str
    description: str


class MethodsResponse(BaseModel):
    methods: list[MethodInfo]


class SkillMatch(BaseModel):
    raw: str
    canonical: str
    match: Literal["exact", "alias", "fuzzy"]
    confidence: float


class ResumeCreate(BaseModel):
    candidate_name: str | None = None
    text: str = Field(min_length=1, max_length=200_000)


class ResumeOut(ORMModel):
    id: str
    candidate_name: str | None
    filename: str | None
    text: str
    cleaned_text: str
    skills: list[str]
    warnings: list[str]
    years_experience: int | None
    seniority: str | None
    industry: str | None
    created_at: datetime


class ResumeSummary(ORMModel):
    id: str
    candidate_name: str | None
    filename: str | None
    skills: list[str]
    years_experience: int | None
    seniority: str | None
    created_at: datetime


class ResumeList(BaseModel):
    items: list[ResumeSummary]
    total: int
    limit: int
    offset: int


class OfferCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1, max_length=200_000)
    company: str | None = None
    location: str | None = None
    must_have_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    seniority: str | None = None
    min_years_experience: int | None = Field(default=None, ge=0, le=60)
    industry: str | None = None


class OfferUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=1, max_length=200_000)
    company: str | None = None
    location: str | None = None
    must_have_skills: list[str] | None = None
    nice_to_have_skills: list[str] | None = None
    seniority: str | None = None
    min_years_experience: int | None = Field(default=None, ge=0, le=60)
    industry: str | None = None


class OfferOut(ORMModel):
    id: str
    title: str
    description: str
    company: str | None
    location: str | None
    must_have_skills: list[str]
    nice_to_have_skills: list[str]
    seniority: str | None
    min_years_experience: int | None
    industry: str | None
    created_at: datetime
    updated_at: datetime


class OfferList(BaseModel):
    items: list[OfferOut]
    total: int
    limit: int
    offset: int


class OfferImportResult(BaseModel):
    imported: int
    skipped: int
    errors: list[str]


class PreprocessOptions(BaseModel):
    lowercase: bool = True
    remove_stopwords: bool = True
    stem: bool = True
    remove_html: bool = True
    replace_urls: bool = True


class PreprocessRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    language: Literal["en", "fr"] = "en"
    options: PreprocessOptions = Field(default_factory=PreprocessOptions)


class PreprocessResponse(BaseModel):
    original: str
    cleaned: str
    tokens: list[str]
    filtered: list[str]
    stems: list[str]
    urls: list[str]
    warnings: list[str]


class SkillExtractRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    fuzzy: bool = True


class SkillExtractResponse(BaseModel):
    skills: list[SkillMatch]
    unknown_terms: list[str]


class TaxonomyResponse(BaseModel):
    version: str
    count: int
    skills: list[str]
    aliases: dict[str, str]


class ScoreComponents(BaseModel):
    tfidf: float | None = None
    embedding: float | None = None
    skill_overlap: float | None = None
    seniority: float | None = None
    experience: float | None = None
    industry: float | None = None


class Evidence(BaseModel):
    source: Literal["resume", "offer"]
    text: str


class Explanation(BaseModel):
    summary: str
    evidence: list[Evidence]
    top_terms: list[str] = Field(default_factory=list)


class MatchResultOut(BaseModel):
    rank: int
    offer_id: str
    offer_title: str
    score: float
    components: ScoreComponents
    shared_skills: list[str]
    missing_skills: list[str]
    explanation: Explanation | None = None


class MatchRequest(BaseModel):
    resume_id: str
    offer_ids: list[str] | None = None
    method: Method = "hybrid"
    top_k: int = Field(default=10, ge=1, le=100)
    include_explanation: bool = True


class RankFilters(BaseModel):
    location: str | None = None
    seniority: str | None = None
    industry: str | None = None


class RankRequest(BaseModel):
    resume_id: str
    method: Method = "hybrid"
    top_k: int = Field(default=10, ge=1, le=100)
    include_explanation: bool = True
    filters: RankFilters | None = None


class MatchResponse(BaseModel):
    run_id: str
    resume_id: str
    method: str
    results: list[MatchResultOut]
    total_candidates: int | None = None
    created_at: datetime


class CompareRequest(BaseModel):
    resume_id: str
    offer_id: str
    methods: list[Method] = Field(default_factory=lambda: ["tfidf", "embedding", "hybrid"])


class CompareItem(BaseModel):
    method: str
    score: float


class CompareResponse(BaseModel):
    resume_id: str
    offer_id: str
    results: list[CompareItem]


class EvaluationRequest(BaseModel):
    dataset: str = "michaelozon/candidate-matching-synthetic"
    methods: list[Method] = Field(default_factory=lambda: ["tfidf", "embedding", "hybrid"])
    k: int = Field(default=10, ge=1, le=100)
    sample_size: int = Field(default=200, ge=1, le=10_000)
    seed: int = 42
    pool_strategy: Literal["role_family", "global"] = "role_family"
    max_offers_per_resume: int = Field(default=100, ge=10, le=1000)


class EvaluationRunOut(ORMModel):
    id: str
    dataset: str
    methods: list[str]
    k: int
    sample_size: int
    seed: int
    status: str
    metrics: dict | None
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class EvaluationRunList(BaseModel):
    items: list[EvaluationRunOut]
    total: int
    limit: int
    offset: int


class DatasetInfo(BaseModel):
    name: str
    display_name: str | None = None
    source_file: str | None = None
    resumes: int | None = None
    offers: int | None = None
    pairs: int | None = None
    match_records: int | None = None
    loaded: bool
    note: str | None = None
    supports_ranking_evaluation: bool = True
    supports_current_run_evaluation: bool = False
    relevance_labels: bool = True
    label_scheme: str | None = None
    evaluation_types: list[str] = Field(default_factory=list)
    supported_metrics: list[str] = Field(default_factory=list)
    unsupported_metrics: list[str] = Field(default_factory=list)


class DatasetsResponse(BaseModel):
    datasets: list[DatasetInfo]
