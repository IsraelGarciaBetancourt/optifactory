from typing import Any, Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, require_admin
from app.db.session import get_db
from app.models.project_settings import ProjectUnits
from app.services.kusky_config import get_assistant_config_status, save_assistant_config, test_gemini_connection
from app.services.kusky_rag import get_static_and_codebase_chunks
from app.services.project_units import get_project_units

router = APIRouter(prefix="/settings", tags=["settings"])


class UnitsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    time_unit: Literal["unconfirmed", "seconds", "minutes", "hours"]
    quantity_unit: Literal["unconfirmed", "units", "meters", "kilometers"]


class AssistantConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gemini_api_key: str | None = Field(default=None, max_length=256)
    gemini_model: str | None = Field(default=None, max_length=64)
    clear_key: bool = False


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


@router.get("/assistant", dependencies=[Depends(get_current_user)])
def read_assistant_config() -> dict[str, Any]:
    return get_assistant_config_status(rag_chunks_indexed=len(get_static_and_codebase_chunks()))


@router.put("/assistant", dependencies=[Depends(require_admin)])
def update_assistant_config(request: AssistantConfigRequest) -> dict[str, Any]:
    return save_assistant_config(
        gemini_api_key=request.gemini_api_key,
        gemini_model=request.gemini_model,
        clear_key=request.clear_key,
        rag_chunks_indexed=len(get_static_and_codebase_chunks()),
    )


@router.post("/assistant/test", dependencies=[Depends(require_admin)])
def verify_assistant_gemini() -> dict[str, Any]:
    return test_gemini_connection()
