"""Regression and acceptance tests for OptiFactory v4.1 corrections."""
from __future__ import annotations

from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from urllib.error import HTTPError
from uuid import uuid4

from alembic import command
from alembic.config import Config
from openpyxl import load_workbook
import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.etl.service import process_import
from app.models.etl import DatasetImport
from app.models.optimization import StochasticAnalysisRun
from app.services.before_after import build_before_after_comparison
from app.services.cuy_assistant import answer_cuy_question
from app.services.optimization_report import build_optimization_pdf, build_optimization_workbook
from app.services.production_optimization import create_optimization_run, execute_optimization_run
from app.services.production_scheduling import probe_scheduler_runtime


def _make_workbook_session() -> tuple[Session, object]:
    workbook = Path(__file__).resolve().parents[3] / "Data_Short.xlsx"
    digest = sha256(workbook.read_bytes()).hexdigest()
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = Session(engine)
    imported = DatasetImport(
        id=uuid4(),
        original_filename=workbook.name,
        stored_path=str(workbook),
        sha256=digest,
        file_size_bytes=workbook.stat().st_size,
        status="queued",
        phase="queued",
        source_metadata={},
    )
    db.add(imported)
    db.commit()
    assert process_import(db, imported.id).status == "succeeded"
    return db, engine


def test_integrated_economic_bridge_and_no_corrective_double_counting() -> None:
    db, engine = _make_workbook_session()
    try:
        runtime = probe_scheduler_runtime()
        assert runtime["node_available"] is True
        assert runtime["bridge_operational"] is True
        assert str(runtime["engine_fingerprint"]).startswith("v4.1:")

        # 1. Corrective integrated: fixed program cost MUST be 0 (no double-counting with simulated repairs)
        corr_run = execute_optimization_run(
            db,
            create_optimization_run(
                db,
                scenario=1,
                contract_code="QF",
                flexibility=Decimal("0.1"),
                maintenance_mode="corrective",
                changeover_time_per_lot=Decimal("14400"),
                setup_cost_per_lot=Decimal("120"),
                validate_schedule=True,
            ).id,
        )
        assert corr_run.status == "succeeded"
        s_corr = corr_run.result_summary
        assert s_corr["optimization_mode"] == "integrated"
        assert str(s_corr["engine_fingerprint"]).startswith("v4.1:")
        assert s_corr["maintenance_fixed_cost"] == pytest.approx(0.0, abs=0.01)
        assert s_corr["maintenance_repair_cost"] == pytest.approx(s_corr["maintenance_cost"], abs=0.01)
        assert s_corr["economic_bridge"]["bridge_residual"] == pytest.approx(0.0, abs=0.02)
        assert s_corr["schedule_certificate"]["base_upper_bound"] is not None

        # 2. Predictive integrated: fixed program cost == 14 * 440, plus any simulated repairs
        pred_run = execute_optimization_run(
            db,
            create_optimization_run(
                db,
                scenario=1,
                contract_code="QF",
                flexibility=Decimal("0.1"),
                maintenance_mode="predictive",
                changeover_time_per_lot=Decimal("7200"),
                setup_cost_per_lot=Decimal("120"),
                validate_schedule=True,
            ).id,
        )
        assert pred_run.status == "succeeded"
        s_pred = pred_run.result_summary
        assert s_pred["maintenance_fixed_cost"] == pytest.approx(14 * 440.0, abs=0.01)
        assert s_pred["economic_bridge"]["bridge_residual"] == pytest.approx(0.0, abs=0.02)

        # 3. Export parity (XLSX + PDF)
        xlsx_bytes = build_optimization_workbook(pred_run)
        book = load_workbook(BytesIO(xlsx_bytes))
        assert book.sheetnames[:5] == ["Resumen", "Productos", "Maquinas", "Ventas", "Entradas"]
        assert "Puente economico" in book.sheetnames
        pdf_bytes = build_optimization_pdf(pred_run)
        assert pdf_bytes.startswith(b"%PDF")
    finally:
        db.close()
        engine.dispose()


def test_before_after_principal_uses_persisted_run_and_independent_reference() -> None:
    db, engine = _make_workbook_session()
    try:
        run = execute_optimization_run(
            db,
            create_optimization_run(
                db,
                scenario=1,
                contract_code="QF",
                flexibility=Decimal("0.1"),
                maintenance_mode="predictive",
                changeover_time_per_lot=Decimal("7200"),
                setup_cost_per_lot=Decimal("120"),
                validate_schedule=True,
            ).id,
        )
        ba = build_before_after_comparison(db, run.id)
        pc = ba["principal_comparison"]
        assert pc["source_of_truth"] == "persisted_principal_run"
        after = pc["after_principal"]
        before = pc["before_reference"]

        # Exact parity with persisted principal run (no silent substitution by auxiliary step_d)
        assert after["run_id"] == str(run.id)
        assert after["margin"] == pytest.approx(float(run.result_summary["modeled_margin"]), abs=0.01)
        assert after["effective_objective_zef"] == pytest.approx(float(run.objective_value), abs=0.01)
        assert after["optimization_mode"] == "integrated"

        # Independent academic reference: zero emergency outsourcing, independent monthly plans
        assert before["emergency_outsourcing_cost"] == 0.0
        assert before["des_evaluated"] is True
        assert len(before["monthly_plans"]) == 12
        assert len(after["monthly_plans"]) == 12
        ref_prods = [m["production"] for m in before["monthly_plans"]]
        opt_prods = [m["production"] for m in after["monthly_plans"]]
        assert ref_prods != opt_prods
        assert pc["delta"]["margin_delta_usd"] == pytest.approx(after["margin"] - before["margin"], abs=0.02)
    finally:
        db.close()
        engine.dispose()


def test_isolated_alembic_migration_0006_to_0007_and_stochastic_persistence(tmp_path: Path, monkeypatch) -> None:
    from app.config import get_settings

    db_file = tmp_path / "alembic_test.sqlite3"
    db_url = f"sqlite:///{db_file.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()

    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    eng = create_engine(db_url)
    try:
        # Prepare pre-0007 schema (all tables except stochastic_analysis_runs) and stamp at 0006
        pre_0007_tables = [t for t in Base.metadata.sorted_tables if t.name != "stochastic_analysis_runs"]
        Base.metadata.create_all(eng, tables=pre_0007_tables)
        command.stamp(cfg, "0006_assistant_query_plans")
        assert "stochastic_analysis_runs" not in inspect(eng).get_table_names()

        # Upgrade 0006 -> 0007
        command.upgrade(cfg, "0007_stochastic_analysis_runs")
        assert "stochastic_analysis_runs" in inspect(eng).get_table_names()

        # Verify insert/read on migrated table
        with Session(eng) as session:
            row = StochasticAnalysisRun(
                dataset_id=uuid4(),
                input_snapshot={"seed": 42, "engine_fingerprint": "v4.1:test"},
                results={"summary": {"stochastic_rp": 1000.0}, "contract_code": "QF", "flexibility": 0.1},
            )
            session.add(row)
            session.commit()
            fetched = session.get(StochasticAnalysisRun, row.id)
            assert fetched is not None
            assert fetched.results["summary"]["stochastic_rp"] == 1000.0
    finally:
        eng.dispose()
        get_settings.cache_clear()


def test_kusky_openrouter_errors_fallback_cleanly_to_local_rag(monkeypatch) -> None:
    from types import SimpleNamespace

    db, engine = _make_workbook_session()
    try:
        from app.services import cuy_assistant

        monkeypatch.setattr(
            cuy_assistant,
            "get_settings",
            lambda: SimpleNamespace(openrouter_api_key="sk-or-test-dummy", openrouter_model="openai/gpt-6-luna"),
        )

        # Case 1: HTTP 401
        def fail_401(*_args, **_kwargs):
            raise HTTPError("https://openrouter.ai/api/v1/chat/completions", 401, "Unauthorized", {}, None)

        monkeypatch.setattr(cuy_assistant, "urlopen", fail_401)
        res1 = answer_cuy_question(db, question="Analiza el Excel activo", active_module="etl")
        assert res1["engine"] == "local-rag"
        assert "Data_Short.xlsx" in res1["answer"]

        # Case 2: Timeout
        def fail_timeout(*_args, **_kwargs):
            raise TimeoutError("timed out")

        monkeypatch.setattr(cuy_assistant, "urlopen", fail_timeout)
        res2 = answer_cuy_question(db, question="¿Por qué maximizar margen?", active_module="model")
        assert res2["engine"] == "local-rag"
        assert len(res2["answer"]) > 20

        # Case 3: Invalid JSON payload
        class BadResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return b"not-valid-json"

        monkeypatch.setattr(cuy_assistant, "urlopen", lambda *_args, **_kwargs: BadResponse())
        res3 = answer_cuy_question(db, question="¿Qué variables usa el modelo?", active_module="model")
        assert res3["engine"] == "local-rag"
        assert "x_pt" in res3["answer"]
    finally:
        db.close()
        engine.dispose()
