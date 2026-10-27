from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.production_resources import ProductionResourcesOverviewResponse
from app.services.production_resources import NoActiveDatasetError, build_production_resources_overview

router = APIRouter(prefix="/production-resources", tags=["production resources"])


@router.get("/overview", response_model=ProductionResourcesOverviewResponse)
def get_production_resources_overview(
    db: Session = Depends(get_db),
) -> ProductionResourcesOverviewResponse:
    try:
        payload = build_production_resources_overview(db)
    except NoActiveDatasetError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return ProductionResourcesOverviewResponse.model_validate(payload)
