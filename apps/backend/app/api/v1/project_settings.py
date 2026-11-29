from typing import Any, Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from app.api.deps import get_current_user, require_admin
from app.services.kusky_config import get_assistant_config_status, save_assistant_config, test_openrouter_connection
from app.services.kusky_rag import get_static_and_codebase_chunks
from app.services.project_units import get_project_units

router = APIRouter(prefix="/settings", tags=["settings"])


class UnitsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    time_unit: Literal["seconds"]
    quantity_unit: Literal["meters"]


class AssistantConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gemini_api_key: str | None = Field(default=None, max_length=256)
    gemini_model: str | None = Field(default=None, max_length=64)
    clear_key: bool = False


@router.get("/units")
def read_units() -> dict[str, str]:
    return get_project_units()


@router.put("/units", dependencies=[Depends(require_admin)])
def update_units(request: UnitsRequest) -> dict[str, str]:
    return get_project_units()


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
def verify_assistant_connection() -> dict[str, Any]:
    return test_openrouter_connection()
