from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.machinery_planning import MachineryPlanningOverviewResponse
from app.services.datasets import NoActiveDatasetError
from app.services.machinery_planning import (
    InvalidOptimizationRunError,
    NoSuccessfulOptimizationError,
    build_machinery_planning_overview,
)


router = APIRouter(prefix="/machinery-planning", tags=["machinery planning"])


@router.get("/overview", response_model=MachineryPlanningOverviewResponse)
def get_machinery_planning_overview(
    run_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
) -> MachineryPlanningOverviewResponse:
    try:
        payload = build_machinery_planning_overview(db, run_id=run_id)
    except (NoActiveDatasetError, NoSuccessfulOptimizationError) as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except InvalidOptimizationRunError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return MachineryPlanningOverviewResponse.model_validate(payload)
