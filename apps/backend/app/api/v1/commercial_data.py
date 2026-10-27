from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.commercial_data import CommercialDataOverviewResponse
from app.services.commercial_data import build_commercial_data_overview
from app.services.datasets import NoActiveDatasetError

router = APIRouter(prefix="/commercial-data", tags=["commercial data"])


@router.get("/overview", response_model=CommercialDataOverviewResponse)
def get_commercial_data_overview(
    db: Session = Depends(get_db),
) -> CommercialDataOverviewResponse:
    try:
        payload = build_commercial_data_overview(db)
    except NoActiveDatasetError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return CommercialDataOverviewResponse.model_validate(payload)
