from .auth import router as auth_router
from .commercial_data import router as commercial_data_router
from .dataset_imports import router as dataset_imports_router
from .economic_analysis import router as economic_analysis_router
from .inventory import router as inventory_router
from .machinery_planning import router as machinery_planning_router
from .production_resources import router as production_resources_router
from .production_optimization import router as production_optimization_router

__all__ = [
    "auth_router",
    "commercial_data_router",
    "dataset_imports_router",
    "economic_analysis_router",
    "inventory_router",
    "machinery_planning_router",
    "production_resources_router",
    "production_optimization_router",
]
