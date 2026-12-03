"""Matching, ranking, comparison, and stored-run endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from cv_match.api.helpers import new_id
from cv_match.container import AppContainer
from cv_match.dependencies import get_container, get_db
from cv_match.errors import AppError
from cv_match.models import MatchResult, MatchRun, Offer, Resume
from cv_match.schemas import (
    CompareRequest,
    CompareResponse,
    MatchRequest,
    MatchResponse,
    MatchResultOut,
    RankRequest,
)
from cv_match.services.documents import offer_from_orm, resume_from_orm

router = APIRouter(prefix="/match", tags=["matching"])


def _get_resume(db: Session, resume_id: str) -> Resume:
    row = db.get(Resume, resume_id)
    if row is None:
        raise AppError(404, "RESUME_NOT_FOUND", f"Resume '{resume_id}' does not exist.")
    return row


def _get_offers(db: Session, offer_ids: list[str] | None = None) -> list[Offer]:
    statement = select(Offer)
    if offer_ids is not None:
        if not offer_ids:
            return []
        statement = statement.where(Offer.id.in_(offer_ids))
    rows = list(db.scalars(statement).all())
    if offer_ids is not None:
        found = {row.id for row in rows}
        missing = [offer_id for offer_id in offer_ids if offer_id not in found]
        if missing:
            raise AppError(
                404,
                "OFFER_NOT_FOUND",
                f"Unknown offer id(s): {', '.join(missing[:5])}.",
            )
    return rows


def _persist_run(
    db: Session,
    container: AppContainer,
    resume_id: str,
    method: str,
    top_k: int,
    results: list[dict],
) -> MatchRun:
    run = MatchRun(
        id=new_id("mr"),
        resume_id=resume_id,
        method=method,
        top_k=top_k,
        weights=container.engine.weights,
        model_versions=container.model_versions(),
    )
    db.add(run)
    db.flush()
    for item in results:
        db.add(
            MatchResult(
                id=new_id("mres"),
                run_id=run.id,
                offer_id=item["offer_id"],
                rank=item["rank"],
                score=item["score"],
                components=item["components"],
                shared_skills=item["shared_skills"],
                missing_skills=item["missing_skills"],
                explanation=item["explanation"],
            )
        )
    db.commit()
    db.refresh(run)
    return run


@router.post("", response_model=MatchResponse)
def match(
    payload: MatchRequest,
    db: Session = Depends(get_db),
    container: AppContainer = Depends(get_container),
) -> MatchResponse:
    resume = _get_resume(db, payload.resume_id)
    offers = _get_offers(db, payload.offer_ids)
    if not offers:
        raise AppError(404, "NO_OFFERS", "No offers are available to match against.")

    results = container.engine.rank(
        resume_from_orm(resume),
        [offer_from_orm(offer) for offer in offers],
        method=payload.method,
        top_k=payload.top_k,
        include_explanation=payload.include_explanation,
    )
    payloads = [item.to_dict() for item in results]
    run = _persist_run(db, container, resume.id, payload.method, payload.top_k, payloads)
    return MatchResponse(
        run_id=run.id,
        resume_id=resume.id,
        method=payload.method,
        results=[MatchResultOut(**item) for item in payloads],
        created_at=run.created_at,
    )


@router.post("/rank", response_model=MatchResponse)
def rank(
    payload: RankRequest,
    db: Session = Depends(get_db),
    container: AppContainer = Depends(get_container),
) -> MatchResponse:
    resume = _get_resume(db, payload.resume_id)
    statement = select(Offer)
    if payload.filters:
        if payload.filters.location:
            statement = statement.where(Offer.location.ilike(f"%{payload.filters.location}%"))
        if payload.filters.seniority:
            statement = statement.where(Offer.seniority == payload.filters.seniority)
        if payload.filters.industry:
            statement = statement.where(Offer.industry == payload.filters.industry)
    offers = list(db.scalars(statement).all())
    if not offers:
        raise AppError(404, "NO_OFFERS", "No offers match the requested filters.")

    results = container.engine.rank(
        resume_from_orm(resume),
        [offer_from_orm(offer) for offer in offers],
        method=payload.method,
        top_k=payload.top_k,
        include_explanation=payload.include_explanation,
    )
    payloads = [item.to_dict() for item in results]
    run = _persist_run(db, container, resume.id, payload.method, payload.top_k, payloads)
    return MatchResponse(
        run_id=run.id,
        resume_id=resume.id,
        method=payload.method,
        results=[MatchResultOut(**item) for item in payloads],
        total_candidates=len(offers),
        created_at=run.created_at,
    )


@router.post("/compare", response_model=CompareResponse)
def compare(
    payload: CompareRequest,
    db: Session = Depends(get_db),
    container: AppContainer = Depends(get_container),
) -> CompareResponse:
    resume = _get_resume(db, payload.resume_id)
    offer = db.get(Offer, payload.offer_id)
    if offer is None:
        raise AppError(404, "OFFER_NOT_FOUND", f"Offer '{payload.offer_id}' does not exist.")
    results = container.engine.compare(
        resume_from_orm(resume),
        offer_from_orm(offer),
        [method for method in payload.methods],
    )
    return CompareResponse(
        resume_id=resume.id,
        offer_id=offer.id,
        results=results,
    )


@router.get("/runs/{run_id}", response_model=MatchResponse)
def get_run(
    run_id: str,
    db: Session = Depends(get_db),
) -> MatchResponse:
    run = db.get(MatchRun, run_id)
    if run is None:
        raise AppError(404, "MATCH_RUN_NOT_FOUND", f"Match run '{run_id}' does not exist.")
    rows = list(
        db.scalars(
            select(MatchResult).where(MatchResult.run_id == run_id).order_by(MatchResult.rank)
        ).all()
    )
    offer_ids = [row.offer_id for row in rows]
    offers = (
        {
            offer.id: offer
            for offer in db.scalars(select(Offer).where(Offer.id.in_(offer_ids))).all()
        }
        if offer_ids
        else {}
    )

    results = [
        MatchResultOut(
            rank=row.rank,
            offer_id=row.offer_id,
            offer_title=offers[row.offer_id].title if row.offer_id in offers else "(deleted offer)",
            score=row.score,
            components=row.components,
            shared_skills=row.shared_skills,
            missing_skills=row.missing_skills,
            explanation=row.explanation,
        )
        for row in rows
    ]
    return MatchResponse(
        run_id=run.id,
        resume_id=run.resume_id,
        method=run.method,
        results=results,
        created_at=run.created_at,
    )
