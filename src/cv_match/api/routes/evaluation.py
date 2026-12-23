"""Evaluation run endpoints with background execution."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cv_match.api.helpers import new_id
from cv_match.container import AppContainer
from cv_match.dependencies import get_container, get_db
from cv_match.errors import AppError
from cv_match.models import EvaluationRun
from cv_match.schemas import (
    DatasetInfo,
    DatasetsResponse,
    EvaluationRequest,
    EvaluationRunList,
    EvaluationRunOut,
)

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


def _execute_run(container: AppContainer, run_id: str, payload: EvaluationRequest) -> None:
    with container.db.session() as db:
        run = db.get(EvaluationRun, run_id)
        if run is None:
            return
        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        db.commit()

        try:
            metrics = container.evaluation.evaluate(
                dataset=payload.dataset,
                methods=list(payload.methods),
                k=payload.k,
                sample_size=payload.sample_size,
                seed=payload.seed,
                pool_strategy=payload.pool_strategy,
                max_offers_per_resume=payload.max_offers_per_resume,
            )
            run.metrics = metrics
            run.status = "completed"
            run.error = None
        except Exception as exc:  # recorded for the client and logs
            run.status = "failed"
            run.error = str(exc)
        finally:
            run.finished_at = datetime.now(timezone.utc)
            db.commit()


@router.post(
    "/runs",
    response_model=EvaluationRunOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_evaluation_run(
    payload: EvaluationRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    container: AppContainer = Depends(get_container),
) -> EvaluationRunOut:
    run = EvaluationRun(
        id=new_id("er"),
        dataset=payload.dataset,
        methods=list(payload.methods),
        k=payload.k,
        sample_size=payload.sample_size,
        seed=payload.seed,
        status="queued",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    background_tasks.add_task(_execute_run, container, run.id, payload)
    return EvaluationRunOut.model_validate(run)


@router.get("/runs", response_model=EvaluationRunList)
def list_evaluation_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> EvaluationRunList:
    total = db.scalar(select(func.count()).select_from(EvaluationRun)) or 0
    rows = db.scalars(
        select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return EvaluationRunList(
        items=[EvaluationRunOut.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/runs/{run_id}", response_model=EvaluationRunOut)
def get_evaluation_run(run_id: str, db: Session = Depends(get_db)) -> EvaluationRunOut:
    row = db.get(EvaluationRun, run_id)
    if row is None:
        raise AppError(
            404, "EVALUATION_RUN_NOT_FOUND", f"Evaluation run '{run_id}' does not exist."
        )
    return EvaluationRunOut.model_validate(row)


@router.get("/datasets", response_model=DatasetsResponse)
def list_datasets(container: AppContainer = Depends(get_container)) -> DatasetsResponse:
    return DatasetsResponse(
        datasets=[DatasetInfo(**item) for item in container.datasets.list_datasets()]
    )
