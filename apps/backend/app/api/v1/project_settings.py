from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from app.api.deps import require_admin
from app.db.session import get_db
from app.models.project_settings import ProjectUnits
from app.services.project_units import get_project_units

router = APIRouter(prefix="/settings", tags=["settings"])


class UnitsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    time_unit: Literal["unconfirmed", "seconds", "minutes", "hours"]
    quantity_unit: Literal["unconfirmed", "units", "meters", "kilometers"]


@router.get("/units")
def read_units(db: Session = Depends(get_db)) -> dict[str, str]:
    return get_project_units(db)


@router.put("/units", dependencies=[Depends(require_admin)])
def update_units(request: UnitsRequest, db: Session = Depends(get_db)) -> dict[str, str]:
    settings = db.get(ProjectUnits, 1)
    if settings is None:
        settings = ProjectUnits(id=1)
        db.add(settings)
    settings.time_unit = request.time_unit
    settings.quantity_unit = request.quantity_unit
    db.commit()
    return get_project_units(db)
