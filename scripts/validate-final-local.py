"""Seed a disposable SQLite validation app; never reads the operational database.

Run with PYTHONPATH=apps/backend and a fresh output directory argument.
The private browser token is written only under the ignored validation directory.
"""
import json
import os
from pathlib import Path
import secrets
import sys
from decimal import Decimal
from hashlib import sha256
from uuid import uuid4

output = Path(sys.argv[1]).resolve()
output.mkdir(parents=True, exist_ok=True)
db_path = output / "validation.sqlite3"
if db_path.exists():
    raise SystemExit("Choose a fresh directory: refusing to overwrite a database.")
os.environ["DATABASE_URL"] = "sqlite:///" + db_path.as_posix()
os.environ["JWT_SECRET_KEY"] = secrets.token_urlsafe(48)
os.environ["OPENROUTER_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["IMPORT_STORAGE_DIR"] = str(output)

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db.base import Base
from app.models.etl import DatasetImport
from app.models.user import User
from app.etl.service import process_import
from app.services.production_optimization import create_optimization_run, execute_optimization_run
from app.services.before_after import build_before_after_comparison
from app.services.optimization_report import build_optimization_workbook, build_optimization_pdf
from app.services.auth import create_access_token

engine = create_engine(os.environ["DATABASE_URL"])
Base.metadata.create_all(engine)
workbook = Path("Data_Short.xlsx").resolve()
with Session(engine) as db:
    imported = DatasetImport(id=uuid4(), original_filename=workbook.name, stored_path=str(workbook),
        sha256=sha256(workbook.read_bytes()).hexdigest(), file_size_bytes=workbook.stat().st_size,
        status="queued", phase="queued", source_metadata={})
    db.add(imported)
    db.commit()
    assert process_import(db, imported.id).status == "succeeded"
    run = execute_optimization_run(db, create_optimization_run(db, scenario=1, contract_code="QF",
        flexibility=Decimal("0.1"), validate_schedule=True, maintenance_mode="predictive",
        changeover_time_per_lot=Decimal(7200), setup_cost_per_lot=Decimal(120)).id)
    comparison = build_before_after_comparison(db, run.id)
    after = comparison["principal_comparison"]["after_principal"]
    assert abs(after["margin"] - run.result_summary["modeled_margin"]) < 0.011
    assert abs(after["effective_objective_zef"] - float(run.objective_value)) < 0.011
    assert abs(run.result_summary["economic_bridge"]["bridge_residual"]) < 0.02
    (output / "report.xlsx").write_bytes(build_optimization_workbook(run))
    (output / "report.pdf").write_bytes(build_optimization_pdf(run))
    user = User(id=uuid4(), email="validation@example.org", username="validation", role="viewer",
                hashed_password="unusable", is_active=True)
    db.add(user)
    db.commit()
    (output / "browser-token.json").write_text(json.dumps({"access_token": create_access_token(user),
        "refresh_token": "unused-local-validation", "expires_at": 9999999999999}), encoding="utf-8")
    evidence = {"run_id": str(run.id), "summary": run.result_summary,
                "principal_comparison": comparison["principal_comparison"]}
    (output / "evidence.json").write_text(json.dumps(evidence, default=str, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": run.status, "solver_status": run.solver_status,
        "margin": after["margin"], "objective": float(run.objective_value),
        "comparability": comparison["principal_comparison"]["comparability"]}, ensure_ascii=False), flush=True)

import uvicorn
uvicorn.run("app.main:app", host="127.0.0.1", port=8000, log_level="warning")
