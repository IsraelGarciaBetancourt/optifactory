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
