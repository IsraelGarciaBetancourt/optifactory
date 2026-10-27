from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.production_optimization import (
    OptimizationOverviewResponse,
    OptimizationRunCreateRequest,
    OptimizationRunDetailResponse,
)
from app.services.datasets import NoActiveDatasetError
from app.services.production_optimization import (
    OptimizationInputError,
    build_optimization_overview,
    create_optimization_run,
    get_optimization_run,
    mark_optimization_failed,
)
from app.tasks import run_production_optimization_task


router = APIRouter(prefix="/production-optimization", tags=["production optimization"])


@router.get("/overview", response_model=OptimizationOverviewResponse)
def get_production_optimization_overview(db: Session = Depends(get_db)) -> OptimizationOverviewResponse:
    try:
        payload = build_optimization_overview(db)
    except NoActiveDatasetError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return OptimizationOverviewResponse.model_validate(payload)


@router.post("/runs", response_model=OptimizationRunDetailResponse, status_code=status.HTTP_202_ACCEPTED)
def start_production_optimization(
    request: OptimizationRunCreateRequest,
    db: Session = Depends(get_db),
) -> OptimizationRunDetailResponse:
    try:
        run = create_optimization_run(
            db,
            scenario=request.scenario,
            contract_code=request.contract_code,
            flexibility=request.flexibility,
        )
    except (NoActiveDatasetError, OptimizationInputError) as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error

    try:
        task = run_production_optimization_task.delay(str(run.id))
        run.celery_task_id = task.id
        db.commit()
        db.refresh(run)
    except Exception as error:
        db.rollback()
        mark_optimization_failed(db, run.id, OptimizationSolveQueueError())
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo encolar la optimización. Verifica Redis y el worker Celery.",
        ) from error
    return OptimizationRunDetailResponse.model_validate(run)


@router.get("/runs/{run_id}", response_model=OptimizationRunDetailResponse)
def get_production_optimization_run(run_id: UUID, db: Session = Depends(get_db)) -> OptimizationRunDetailResponse:
    run = get_optimization_run(db, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No existe la optimización solicitada.")
    return OptimizationRunDetailResponse.model_validate(run)


class OptimizationSolveQueueError(RuntimeError):
    code = "QUEUE_UNAVAILABLE"

    def __init__(self) -> None:
        super().__init__("No se pudo encolar la optimización.")
