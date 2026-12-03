"""Resume upload, creation, listing, and deletion endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cv_match.api.helpers import new_id, resume_to_out, resume_to_summary
from cv_match.container import AppContainer
from cv_match.dependencies import get_container, get_db
from cv_match.errors import AppError
from cv_match.models import Resume
from cv_match.schemas import ResumeCreate, ResumeList, ResumeOut
from cv_match.services.parsing import infer_seniority, infer_years_experience

router = APIRouter(prefix="/resumes", tags=["resumes"])


def _create_resume(
    *,
    container: AppContainer,
    db: Session,
    text: str,
    candidate_name: str | None,
    filename: str | None,
    warnings: list[str] | None = None,
) -> Resume:
    processed = container.preprocessor.process(text)
    hits = container.skills.extract(text, fuzzy=True)
    years = infer_years_experience(text)
    row = Resume(
        id=new_id("r"),
        candidate_name=candidate_name,
        filename=filename,
        raw_text=text,
        cleaned_text=processed.cleaned,
        skills=[hit.canonical for hit in hits],
        warnings=[*processed.warnings, *(warnings or [])],
        years_experience=years,
        seniority=infer_seniority(text, years),
        industry=None,
    )
    db.add(row)
    db.flush()
    return row


@router.post("", response_model=ResumeOut, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    candidate_name: str | None = None,
    db: Session = Depends(get_db),
    container: AppContainer = Depends(get_container),
) -> ResumeOut:
    filename = Path(file.filename or "upload").name
    content = await file.read()
    if not content:
        raise AppError(422, "EMPTY_FILE", "The uploaded file is empty.")
    if len(content) > container.settings.max_upload_bytes:
        raise AppError(
            413,
            "PAYLOAD_TOO_LARGE",
            f"File exceeds the {container.settings.max_upload_mb} MB limit.",
        )
    try:
        parsed = container.parser.parse(filename, content)
    except ValueError as exc:
        message = str(exc)
        code = "UNSUPPORTED_FILE_TYPE" if "Unsupported file type" in message else "UNREADABLE_FILE"
        status_code = 415 if code == "UNSUPPORTED_FILE_TYPE" else 422
        raise AppError(status_code, code, message) from exc

    row = _create_resume(
        container=container,
        db=db,
        text=parsed.text,
        candidate_name=candidate_name,
        filename=filename,
        warnings=parsed.warnings,
    )
    if parsed.years_experience is not None:
        row.years_experience = parsed.years_experience
        row.seniority = parsed.seniority

    upload_dir = container.settings.upload_dir / row.id
    upload_dir.mkdir(parents=True, exist_ok=True)
    (upload_dir / filename).write_bytes(content)
    db.commit()
    db.refresh(row)
    return resume_to_out(row)


@router.post("/text", response_model=ResumeOut, status_code=status.HTTP_201_CREATED)
def create_resume_from_text(
    payload: ResumeCreate,
    db: Session = Depends(get_db),
    container: AppContainer = Depends(get_container),
) -> ResumeOut:
    row = _create_resume(
        container=container,
        db=db,
        text=payload.text,
        candidate_name=payload.candidate_name,
        filename=None,
    )
    db.commit()
    db.refresh(row)
    return resume_to_out(row)


@router.get("", response_model=ResumeList)
def list_resumes(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> ResumeList:
    total = db.scalar(select(func.count()).select_from(Resume)) or 0
    rows = db.scalars(
        select(Resume).order_by(Resume.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return ResumeList(
        items=[resume_to_summary(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{resume_id}", response_model=ResumeOut)
def get_resume(resume_id: str, db: Session = Depends(get_db)) -> ResumeOut:
    row = db.get(Resume, resume_id)
    if row is None:
        raise AppError(404, "RESUME_NOT_FOUND", f"Resume '{resume_id}' does not exist.")
    return resume_to_out(row)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(
    resume_id: str,
    db: Session = Depends(get_db),
    container: AppContainer = Depends(get_container),
) -> None:
    row = db.get(Resume, resume_id)
    if row is None:
        raise AppError(404, "RESUME_NOT_FOUND", f"Resume '{resume_id}' does not exist.")
    db.delete(row)
    db.commit()

    upload_dir = container.settings.upload_dir / resume_id
    if upload_dir.exists():
        for child in upload_dir.iterdir():
            if child.is_file():
                child.unlink()
        upload_dir.rmdir()
