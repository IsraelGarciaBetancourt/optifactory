import logging

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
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


@app.exception_handler(SQLAlchemyError)
async def database_error_response(request: Request, error: SQLAlchemyError) -> JSONResponse:
    # A handled error passes through CORS and the browser can show the actionable message.
    # Avoid logging SQL parameters, credentials or user data.
    logging.getLogger(__name__).error("Database request failed: %s", type(error).__name__)
    original = getattr(error, "orig", None)
    missing_table = getattr(original, "sqlstate", None) == "42P01"
    detail = ("Falta aplicar una migración de la base de datos. Ejecuta bash scripts/migrate.sh y vuelve a intentarlo."
              if missing_table else "No se pudo consultar la base de datos. Comprueba que PostgreSQL esté disponible y revisa el registro de la API.")
    return JSONResponse(status_code=503, content={"detail": detail})
