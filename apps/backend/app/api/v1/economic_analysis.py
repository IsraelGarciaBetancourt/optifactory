from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.economic_analysis import EconomicAnalysisOverviewResponse
from app.services.datasets import NoActiveDatasetError
from app.services.economic_analysis import build_economic_analysis_overview

router = APIRouter(prefix="/economic-analysis", tags=["economic analysis"])


@router.get("/overview", response_model=EconomicAnalysisOverviewResponse)
def get_economic_analysis_overview(
    db: Session = Depends(get_db),
) -> EconomicAnalysisOverviewResponse:
    try:
        payload = build_economic_analysis_overview(db)
    except NoActiveDatasetError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return EconomicAnalysisOverviewResponse.model_validate(payload)
