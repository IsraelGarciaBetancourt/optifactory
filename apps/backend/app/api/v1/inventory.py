from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.inventory import InventoryOverviewResponse
from app.services.datasets import NoActiveDatasetError
from app.services.inventory import (
    InvalidOptimizationRunError,
    NoSuccessfulOptimizationError,
    build_inventory_overview,
)
from app.services.inventory_analytics import build_inventory_analytics


router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.get("/overview", response_model=InventoryOverviewResponse)
def get_inventory_overview(
    run_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
) -> InventoryOverviewResponse:
    try:
        payload = build_inventory_overview(db, run_id=run_id)
    except (NoActiveDatasetError, NoSuccessfulOptimizationError) as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except InvalidOptimizationRunError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return InventoryOverviewResponse.model_validate(payload)


@router.get("/analytics")
def get_inventory_analytics(
    run_id: UUID | None = Query(default=None),
    method: str = Query(default="holt"),
    alpha: float = Query(default=0.35, ge=0.05, le=0.95),
    beta: float = Query(default=0.20, ge=0.05, le=0.95),
    sma_window: int = Query(default=3, ge=1, le=6),
    forecast_horizon: int = Query(default=3, ge=1, le=6),
    overstock_coverage_ratio: float = Query(default=1.5, ge=0.5, le=4.0),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return build_inventory_analytics(
            db,
            run_id=run_id,
            method=method,
            alpha=alpha,
            beta=beta,
            sma_window=sma_window,
            forecast_horizon=forecast_horizon,
            overstock_coverage_ratio=overstock_coverage_ratio,
        )
    except (NoActiveDatasetError, NoSuccessfulOptimizationError) as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except InvalidOptimizationRunError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
