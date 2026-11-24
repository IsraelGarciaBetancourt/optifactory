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
from app.services.maintenance_analysis import build_maintenance_analysis
from app.services.operational_assumptions import (
    CHANGEOVER_TIME_PRESENT,
    MAINTENANCE_PROFILES,
    SETUP_COST_PER_LOT,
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


@router.get("/maintenance-analysis")
def get_maintenance_analysis(
    run_id: UUID | None = Query(default=None),
    maintenance_enabled: bool = Query(default=True),
    strategy: str = Query(default="predictive"),
    changeover_time: float = Query(default=float(CHANGEOVER_TIME_PRESENT), ge=0.0, le=100000.0),
    changeover_cost: float = Query(default=float(SETUP_COST_PER_LOT), ge=0.0, le=500000.0),
    preventive_cost_per_machine: float = Query(default=float(MAINTENANCE_PROFILES["preventive"]["cost_per_machine"]), ge=0.0, le=500000.0),
    predictive_cost_per_machine: float = Query(default=float(MAINTENANCE_PROFILES["predictive"]["cost_per_machine"]), ge=0.0, le=500000.0),
    corrective_cost_per_event: float = Query(default=float(MAINTENANCE_PROFILES["corrective"]["repair_cost_per_failure"]), ge=0.0, le=500000.0),
    base_downtime_rate_pct: float = Query(default=float(MAINTENANCE_PROFILES["corrective"]["downtime_pct"]), ge=0.0, le=60.0),
    durability_life_factor: float = Query(default=1.35, ge=0.5, le=5.0),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return build_maintenance_analysis(
            db,
            run_id=run_id,
            maintenance_enabled=maintenance_enabled,
            strategy=strategy,
            changeover_time=changeover_time,
            changeover_cost=changeover_cost,
            preventive_cost_per_machine=preventive_cost_per_machine,
            predictive_cost_per_machine=predictive_cost_per_machine,
            corrective_cost_per_event=corrective_cost_per_event,
            base_downtime_rate_pct=base_downtime_rate_pct,
            durability_life_factor=durability_life_factor,
        )
    except (NoActiveDatasetError, NoSuccessfulOptimizationError) as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except InvalidOptimizationRunError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
