"""Read the disposable validation DB and export non-sensitive UI evidence, without solving again."""
import json
import os
from pathlib import Path
import sys

output = Path(sys.argv[1]).resolve()
os.environ["DATABASE_URL"] = "sqlite:///" + (output / "validation.sqlite3").as_posix()
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.services.production_optimization import build_optimization_overview, get_optimization_run
from app.services.production_resources import build_production_resources_overview
from app.schemas.production_optimization import OptimizationOverviewResponse, OptimizationRunDetailResponse
from app.schemas.production_resources import ProductionResourcesOverviewResponse
from uuid import UUID

evidence = json.loads((output / "evidence.json").read_text(encoding="utf-8"))
pc = evidence["principal_comparison"]
with Session(create_engine(os.environ["DATABASE_URL"])) as db:
    fixtures = {
        "/auth/me": {"id": "visual", "username": "validation", "email": "validation@example.org", "role": "viewer", "is_active": True, "full_name": "Validación aislada"},
        "/production-resources/overview": ProductionResourcesOverviewResponse.model_validate(build_production_resources_overview(db)).model_dump(mode="json"),
        "/production-optimization/overview": OptimizationOverviewResponse.model_validate(build_optimization_overview(db)).model_dump(mode="json"),
        f"/production-optimization/runs/{evidence['run_id']}": OptimizationRunDetailResponse.model_validate(get_optimization_run(db, UUID(evidence["run_id"]))).model_dump(mode="json"),
    }
    fixtures[f"/production-optimization/runs/{evidence['run_id']}/before-after"] = {
        "run_id": evidence["run_id"], "scenario": 1, "contract_code": "QF", "flexibility": 0.1,
        "principal_comparison": pc, "steps": [], "bridge": [], "period_comparison": [], "cost_bridge": [],
        "present": pc["before_reference"], "optimized": pc["after_principal"], "delta": {},
        "auxiliary_laboratory_note": "Captura visual: comparación principal de la corrida real de prueba; laboratorio auxiliar omitido de este fixture.",
    }
    (output / "visual-fixtures.json").write_text(json.dumps(fixtures, ensure_ascii=False), encoding="utf-8")
print("Read-only visual fixtures exported from disposable run.")
