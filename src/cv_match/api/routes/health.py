"""Health and method discovery endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from cv_match.container import AppContainer
from cv_match.dependencies import get_container
from cv_match.schemas import HealthResponse, MethodInfo, MethodsResponse

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health(container: AppContainer = Depends(get_container)) -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=container.settings.version,
        environment=container.settings.environment,
        database="ok",
        models={
            "tfidf": "ready",
            "embedding": container.semantic.status,
        },
    )


@router.get("/methods", response_model=MethodsResponse)
def methods(container: AppContainer = Depends(get_container)) -> MethodsResponse:
    return MethodsResponse(
        methods=[
            MethodInfo(
                name="tfidf",
                status="ready",
                description="Lexical TF-IDF cosine similarity baseline.",
            ),
            MethodInfo(
                name="embedding",
                status=container.semantic.status,
                description=(
                    "Sentence-transformer embeddings when available; otherwise a "
                    "deterministic hashing fallback is used."
                ),
            ),
            MethodInfo(
                name="hybrid",
                status="ready",
                description="Weighted text, skill, seniority and experience score.",
            ),
        ]
    )
