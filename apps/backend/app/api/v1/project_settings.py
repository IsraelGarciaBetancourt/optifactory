from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from app.api.deps import require_admin
from app.services.project_units import get_project_units

router = APIRouter(prefix="/settings", tags=["settings"])


class UnitsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    time_unit: Literal["seconds"]
    quantity_unit: Literal["meters"]


@router.get("/units")
def read_units() -> dict[str, str]:
    return get_project_units()


@router.put("/units", dependencies=[Depends(require_admin)])
def update_units(request: UnitsRequest) -> dict[str, str]:
    return get_project_units()
