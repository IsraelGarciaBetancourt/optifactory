from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.v1 import (
    auth_router,
    commercial_data_router,
    dataset_imports_router,
    economic_analysis_router,
    inventory_router,
    machinery_planning_router,
    production_optimization_router,
    production_resources_router,
)
from .api.v1.project_settings import router as project_settings_router
from .api.deps import get_current_user
from .config import get_settings

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(project_settings_router, prefix="/api/v1", dependencies=[Depends(get_current_user)])
app.include_router(dataset_imports_router, prefix="/api/v1", dependencies=[Depends(get_current_user)])
app.include_router(production_resources_router, prefix="/api/v1", dependencies=[Depends(get_current_user)])
app.include_router(commercial_data_router, prefix="/api/v1", dependencies=[Depends(get_current_user)])
app.include_router(economic_analysis_router, prefix="/api/v1", dependencies=[Depends(get_current_user)])
app.include_router(production_optimization_router, prefix="/api/v1", dependencies=[Depends(get_current_user)])
app.include_router(machinery_planning_router, prefix="/api/v1", dependencies=[Depends(get_current_user)])
app.include_router(inventory_router, prefix="/api/v1", dependencies=[Depends(get_current_user)])


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "api"}


@app.get("/api/v1", tags=["system"])
def api_root() -> dict[str, str]:
    return {"service": "optifactory", "message": "API inicial disponible"}
