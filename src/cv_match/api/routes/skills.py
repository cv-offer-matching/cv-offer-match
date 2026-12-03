"""Preprocessing inspection and skill extraction endpoints."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends

from cv_match.container import AppContainer
from cv_match.dependencies import get_container
from cv_match.schemas import (
    PreprocessRequest,
    PreprocessResponse,
    SkillExtractRequest,
    SkillExtractResponse,
    SkillMatch,
    TaxonomyResponse,
)

router = APIRouter(tags=["nlp"])


@router.post("/preprocess", response_model=PreprocessResponse)
def preprocess(
    payload: PreprocessRequest,
    container: AppContainer = Depends(get_container),
) -> PreprocessResponse:
    options = payload.options
    result = container.preprocessor.process(
        payload.text,
        language=payload.language,
        lowercase=options.lowercase,
        remove_stopwords=options.remove_stopwords,
        stem=options.stem,
        remove_html=options.remove_html,
        replace_urls=options.replace_urls,
    )
    return PreprocessResponse(
        original=result.original,
        cleaned=result.cleaned,
        tokens=result.tokens,
        filtered=result.filtered,
        stems=result.stems,
        urls=result.urls,
        warnings=result.warnings,
    )


@router.post("/skills/extract", response_model=SkillExtractResponse)
def extract_skills(
    payload: SkillExtractRequest,
    container: AppContainer = Depends(get_container),
) -> SkillExtractResponse:
    hits = container.skills.extract(payload.text, fuzzy=payload.fuzzy)
    matched = {hit.canonical.lower() for hit in hits}
    known_aliases = set(container.skills.aliases)
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9.+#-]{3,}", payload.text)
    unknown = []
    for word in words:
        lowered = word.lower()
        if lowered in known_aliases or lowered in matched:
            continue
        if lowered not in unknown:
            unknown.append(lowered)
    return SkillExtractResponse(
        skills=[
            SkillMatch(
                raw=hit.raw,
                canonical=hit.canonical,
                match=hit.match,
                confidence=hit.confidence,
            )
            for hit in hits
        ],
        unknown_terms=unknown[:20],
    )


@router.get("/skills/taxonomy", response_model=TaxonomyResponse)
def taxonomy(container: AppContainer = Depends(get_container)) -> TaxonomyResponse:
    return TaxonomyResponse(
        version=container.skills.version,
        count=len(container.skills.canonical_skills),
        skills=container.skills.canonical_skills,
        aliases=container.skills.aliases,
    )
