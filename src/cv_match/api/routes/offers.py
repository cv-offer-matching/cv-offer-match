"""Job offer CRUD and bulk import endpoints."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cv_match.api.helpers import new_id
from cv_match.container import AppContainer
from cv_match.dependencies import get_container, get_db
from cv_match.errors import AppError
from cv_match.models import Offer
from cv_match.schemas import (
    OfferCreate,
    OfferImportResult,
    OfferList,
    OfferOut,
    OfferUpdate,
)

router = APIRouter(prefix="/offers", tags=["offers"])


def _split_skills(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value)
    for separator in (";", "|"):
        if separator in text:
            return [item.strip() for item in text.split(separator) if item.strip()]
    return [item.strip() for item in text.split(",") if item.strip()]


def _create_offer(container: AppContainer, db: Session, payload: OfferCreate) -> Offer:
    extracted = [hit.canonical for hit in container.skills.extract(payload.description, fuzzy=True)]
    must = container.skills.canonicalize_list(payload.must_have_skills or extracted)
    nice = container.skills.canonicalize_list(payload.nice_to_have_skills)
    text = f"{payload.title} {payload.description} {' '.join(must)}"
    row = Offer(
        id=new_id("o"),
        title=payload.title,
        description=payload.description,
        company=payload.company,
        location=payload.location,
        must_have_skills=must,
        nice_to_have_skills=nice,
        cleaned_text=container.preprocessor.clean_for_matching(text),
        seniority=payload.seniority,
        min_years_experience=payload.min_years_experience,
        industry=payload.industry,
    )
    db.add(row)
    db.flush()
    return row


@router.post("", response_model=OfferOut, status_code=status.HTTP_201_CREATED)
def create_offer(
    payload: OfferCreate,
    db: Session = Depends(get_db),
    container: AppContainer = Depends(get_container),
) -> OfferOut:
    row = _create_offer(container, db, payload)
    db.commit()
    db.refresh(row)
    return OfferOut.model_validate(row)


@router.post("/import", response_model=OfferImportResult)
async def import_offers(
    request: Request,
    file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    container: AppContainer = Depends(get_container),
) -> OfferImportResult:
    items: list[dict] = []
    if file is not None:
        content = await file.read()
        suffix = Path(file.filename or "").suffix.lower()
        if suffix == ".json":
            try:
                payload = json.loads(content.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise AppError(422, "INVALID_IMPORT", "The JSON file is invalid.") from exc
            items = payload.get("offers", []) if isinstance(payload, dict) else payload
        elif suffix == ".csv":
            try:
                text = content.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise AppError(422, "INVALID_IMPORT", "The CSV file must be UTF-8.") from exc
            reader = csv.DictReader(io.StringIO(text))
            for row in reader:
                items.append(
                    {
                        "title": row.get("title"),
                        "description": row.get("description"),
                        "company": row.get("company") or None,
                        "location": row.get("location") or None,
                        "must_have_skills": _split_skills(row.get("must_have_skills")),
                        "nice_to_have_skills": _split_skills(row.get("nice_to_have_skills")),
                        "seniority": row.get("seniority") or None,
                        "min_years_experience": row.get("min_years_experience") or None,
                        "industry": row.get("industry") or None,
                    }
                )
        else:
            raise AppError(415, "UNSUPPORTED_FILE_TYPE", "Import accepts .json or .csv.")
    else:
        try:
            payload = await request.json()
        except json.JSONDecodeError as exc:
            raise AppError(422, "INVALID_IMPORT", "The JSON body is invalid.") from exc
        items = payload.get("offers", []) if isinstance(payload, dict) else payload

    imported = 0
    errors: list[str] = []
    for index, item in enumerate(items):
        try:
            offer = OfferCreate.model_validate(item)
            _create_offer(container, db, offer)
            imported += 1
        except Exception as exc:
            errors.append(f"Item {index}: {exc}")
    db.commit()
    return OfferImportResult(imported=imported, skipped=len(errors), errors=errors[:20])


@router.get("", response_model=OfferList)
def list_offers(
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> OfferList:
    statement = select(Offer)
    count_statement = select(func.count()).select_from(Offer)
    if q:
        pattern = f"%{q}%"
        statement = statement.where(Offer.title.ilike(pattern) | Offer.description.ilike(pattern))
        count_statement = count_statement.where(
            Offer.title.ilike(pattern) | Offer.description.ilike(pattern)
        )
    total = db.scalar(count_statement) or 0
    rows = db.scalars(statement.order_by(Offer.created_at.desc()).limit(limit).offset(offset)).all()
    return OfferList(
        items=[OfferOut.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{offer_id}", response_model=OfferOut)
def get_offer(offer_id: str, db: Session = Depends(get_db)) -> OfferOut:
    row = db.get(Offer, offer_id)
    if row is None:
        raise AppError(404, "OFFER_NOT_FOUND", f"Offer '{offer_id}' does not exist.")
    return OfferOut.model_validate(row)


@router.patch("/{offer_id}", response_model=OfferOut)
def update_offer(
    offer_id: str,
    payload: OfferUpdate,
    db: Session = Depends(get_db),
    container: AppContainer = Depends(get_container),
) -> OfferOut:
    row = db.get(Offer, offer_id)
    if row is None:
        raise AppError(404, "OFFER_NOT_FOUND", f"Offer '{offer_id}' does not exist.")

    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(row, key, value)
    if "must_have_skills" in data:
        row.must_have_skills = container.skills.canonicalize_list(row.must_have_skills)
    if "nice_to_have_skills" in data:
        row.nice_to_have_skills = container.skills.canonicalize_list(row.nice_to_have_skills)

    text = f"{row.title} {row.description} {' '.join(row.must_have_skills or [])}"
    row.cleaned_text = container.preprocessor.clean_for_matching(text)
    db.commit()
    db.refresh(row)
    return OfferOut.model_validate(row)


@router.delete("/{offer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_offer(offer_id: str, db: Session = Depends(get_db)) -> None:
    row = db.get(Offer, offer_id)
    if row is None:
        raise AppError(404, "OFFER_NOT_FOUND", f"Offer '{offer_id}' does not exist.")
    db.delete(row)
    db.commit()
