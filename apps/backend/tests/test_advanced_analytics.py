"""Comprehensive tests for extended MILP, Before-vs-After, Stochastic, Forecast/Stockout/Overstock, Maintenance, and Auth."""
from __future__ import annotations

import asyncio
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.etl.service import process_import
from app.main import app
from app.models.etl import DatasetImport
from app.models.user import User
from app.services.auth import create_access_token
from app.services.before_after import build_before_after_comparison
from app.services.inventory_analytics import build_inventory_analytics
from app.services.maintenance_analysis import build_maintenance_analysis
from app.services.production_optimization import OptimizationInputError, create_optimization_run, execute_optimization_run
from app.services.stochastic_decision import _evaluate_fixed_plan_on_scenario, _run_monte_carlo, build_stochastic_analysis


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


def _asgi_get(path: str, token: str | None = None) -> tuple[int, bytes]:
    async def invoke() -> tuple[int, bytes]:
        headers = [(b"host", b"testserver")]
        if token:
            headers.append((b"authorization", f"Bearer {token}".encode()))
        if "?" in path:
            raw_path, qs = path.split("?", 1)
        else:
            raw_path, qs = path, ""
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": raw_path,
            "raw_path": raw_path.encode(),
            "query_string": qs.encode(),
            "headers": headers,
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 1234),
            "root_path": "",
        }
        messages = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(msg):
            messages.append(msg)

        await app(scope, receive, send)
        status_code = next(m["status"] for m in messages if m["type"] == "http.response.start")
        body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
        return status_code, body

    return asyncio.run(invoke())


def _asgi_post(path: str, payload: dict, token: str | None = None) -> tuple[int, bytes]:
    body_bytes = json.dumps(payload).encode()

    async def invoke() -> tuple[int, bytes]:
        headers = [
            (b"host", b"testserver"),
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body_bytes)).encode()),
        ]
        if token:
            headers.append((b"authorization", f"Bearer {token}".encode()))
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": headers,
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 1234),
            "root_path": "",
        }
        messages = []
        sent = False

        async def receive():
            nonlocal sent
            if sent:
                return {"type": "http.request", "body": b"", "more_body": False}
            sent = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}

        async def send(msg):
            messages.append(msg)

        await app(scope, receive, send)
        status_code = next(m["status"] for m in messages if m["type"] == "http.response.start")
        body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
        return status_code, body

    return asyncio.run(invoke())


@pytest.mark.parametrize("made, contract_short, optional_short, margin", [(0, 2, 5, -10), (1, 1, 5, 5), (4, 0, 3, 26)])
def test_recourse_and_monte_carlo_count_all_unserved_meters(made, contract_short, optional_short, margin):
    demand = {("A", 1): Decimal(2)}
    revenue = {("A", 1): Decimal(20)}
    offers = {("A", "N1", 1): {"demand": Decimal(3), "price": Decimal(3)},
              ("A", "N2", 1): {"demand": Decimal(2), "price": Decimal(2)}}
    data = {"products": ["A"], "machines": ["Máquina"], "periods": [1],
            "scenarios": [{"scenario": 1, "normalized_probability": 1.0}],
            "product_data": {"A": {"initial_stock": Decimal(0), "cost": Decimal(0)}},
            "machine_costs": {"Máquina": (Decimal(0), Decimal(0))}, "holding_cost": Decimal("0.1"),
            "non_contract_by_scen": {1: offers}, "contract_demand_by_scen": {1: demand}, "contract_revenue_by_scen": {1: revenue}}
    plan = {"production": {("A", 1): made}, "regular_used": {("Máquina", 1): made}, "overtime_used": {("Máquina", 1): 0}}
    lp = _evaluate_fixed_plan_on_scenario(data, plan, demand, revenue, offers, 5)
    mc = _run_monte_carlo(data, plan, 5, 50, 0, 0, 42)
    assert (lp["shortage_units"], lp["unmet_optional"], lp["margin"]) == (contract_short, optional_short, margin)
    assert (mc["expected_contract_shortage"], mc["expected_optional_unmet"], mc["mean"]) == (contract_short, optional_short, margin)
    assert mc["expected_stockout_units"] == contract_short + optional_short


def test_archived_stochastic_analysis_is_retrievable(monkeypatch) -> None:
    from sqlalchemy import select
    from app.api.v1 import production_optimization
    from app.models.etl import Dataset

    db, engine = _make_workbook_session()
    try:
        user = User(id=uuid4(), username="stochastic_viewer", email="stochastic@example.org", hashed_password="unused", role="viewer", is_active=True)
        db.add(user)
        db.commit()
        dataset_id = str(db.scalar(select(Dataset.id)))
        token = create_access_token(user)
        app.dependency_overrides[get_db] = lambda: db
        snapshot = {"options": {"seed": 42}, "coefficients": {"products": ["A"]}}
        def fake_analysis(_db, *, include_snapshot=False, **_kwargs):
            return {"dataset": {"id": dataset_id}, "summary": {"vss": -1.0},
                    **({"input_snapshot": snapshot} if include_snapshot else {})}
        monkeypatch.setattr(production_optimization, "build_stochastic_analysis", fake_analysis)
        endpoint = "/api/v1/production-optimization/stochastic-analysis"
        status, body = _asgi_post(endpoint, {}, token)
        assert status == 201
        analysis_id = json.loads(body)["analysis_id"]
        status, body = _asgi_get(f"{endpoint}/runs/{analysis_id}", token)
        assert status == 200
        result = json.loads(body)
        assert result["input_snapshot"] == snapshot
        assert result["summary"]["vss"] == -1
    finally:
        app.dependency_overrides.pop(get_db, None)
        db.close()
        engine.dispose()


def test_extended_milp_dual_objective_lot_maintenance_and_regression() -> None:
    db, engine = _make_workbook_session()
    try:
        # 1. Canonical baseline regression untouched
        base_run = execute_optimization_run(
            db,
            create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1")).id,
        )
        assert float(base_run.objective_value) == pytest.approx(39534.66288321, abs=0.01)
        assert base_run.result_summary["objective_mode"] == "maximize_margin"
        assert base_run.result_summary["maintenance_mode"] == "none"

        # 2. Single OR objective: minimize_cost is explicitly rejected with clear explanation
        with pytest.raises(OptimizationInputError, match="único objetivo"):
            create_optimization_run(
                db,
                scenario=1,
                contract_code="QF",
                flexibility=Decimal("0.1"),
                objective_mode="minimize_cost",
            )

        # 3. Minimum lot toggle & multiplier
        relaxed_lot_run = execute_optimization_run(
            db,
            create_optimization_run(
                db,
                scenario=1,
                contract_code="QF",
                flexibility=Decimal("0.1"),
                enforce_min_lot=False,
            ).id,
        )
        assert float(relaxed_lot_run.objective_value) >= float(base_run.objective_value) - 0.01

        scaled_lot_run = execute_optimization_run(
            db,
            create_optimization_run(
                db,
                scenario=1,
                contract_code="QF",
                flexibility=Decimal("0.1"),
                enforce_min_lot=True,
                min_lot_multiplier=Decimal("1.5"),
            ).id,
        )
        assert scaled_lot_run.status == "succeeded"
        assert float(scaled_lot_run.objective_value) <= float(base_run.objective_value) + 0.01

        # 4. Changeover time + maintenance mode integrated in MILP
        maint_run = execute_optimization_run(
            db,
            create_optimization_run(
                db,
                scenario=1,
                contract_code="QF",
                flexibility=Decimal("0.1"),
                maintenance_mode="predictive",
                changeover_time_per_lot=Decimal("25"),
                setup_cost_per_lot=Decimal("50"),
            ).id,
        )
        assert maint_run.status == "succeeded"
        assert maint_run.result_summary["maintenance_mode"] == "predictive"
        assert maint_run.result_summary["downtime_pct_applied"] == pytest.approx(1.5)
        assert maint_run.result_summary["maintenance_cost"] == pytest.approx(14 * 440.0)
        assert maint_run.result_summary["setup_cost"] > 0
        assert maint_run.result_summary["active_lots_count"] > 0
    finally:
        db.close()
        engine.dispose()


def test_before_after_stochastic_inventory_and_maintenance_services() -> None:
    db, engine = _make_workbook_session()
    try:
        run = execute_optimization_run(
            db,
            create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1")).id,
        )

        # 5. Before vs After 4-step bridge comparison (A -> B -> C -> D)
        ba = build_before_after_comparison(db, run.id)
        assert len(ba["steps"]) == 4
        steps = ba["steps"]
        assert steps[1]["margin"] >= steps[0]["margin"] - 0.01
        assert steps[2]["margin"] >= steps[1]["margin"] - 0.01
        assert steps[3]["margin"] >= steps[2]["margin"] - 0.01
        bridge_sum = sum(item["value"] for item in ba["bridge"])
        assert steps[0]["margin"] + bridge_sum == pytest.approx(steps[3]["margin"], abs=0.05)
        assert ba["optimized"]["margin"] > ba["present"]["margin"]
        assert ba["delta"]["margin_gain_usd"] > 0
        assert len(ba["period_comparison"]) == 12
        assert len(ba["cost_bridge"]) == 8
        assert "Ahora (OptiFactory)" in ba["delta"]["pitch_headline"]

        # 6. Stochastic Decision Analysis (all 6 scenarios, WS >= RP >= EEV, EVPI/VSS, Decision Matrix, Monte Carlo)
        stoch = build_stochastic_analysis(db, contract_code="QF", flexibility=Decimal("0.1"), monte_carlo_iterations=120)
        assert stoch["summary"]["scenario_count"] == 6
        assert len(stoch["scenarios"]) == 6
        ws = stoch["summary"]["wait_and_see_ws"]
        rp = stoch["summary"]["stochastic_rp"]
        eev = stoch["summary"]["expected_value_eev"]
        assert ws >= rp - 0.1
        assert rp >= eev - 0.1
        assert stoch["summary"]["evpi"] == pytest.approx(ws - rp, abs=0.02)
        assert stoch["summary"]["vss"] == pytest.approx(rp - eev, abs=0.02)
        assert len(stoch["decision_matrix"]) == 5
        assert set(stoch["criteria_winners"]) == {"bayes", "laplace", "wald_maximin", "maximax", "hurwicz", "savage_minimax_regret"}
        mc = stoch["monte_carlo"]
        assert mc["iterations"] == 120
        assert mc["min"] <= mc["p5"] <= mc["p25"] <= mc["p50"] <= mc["p75"] <= mc["p95"] <= mc["max"]
        assert len(mc["histogram"]) == 12

        # 7. Inventory Analytics (Forecast, Stockout Opportunity Cost, Overstock)
        inv = build_inventory_analytics(db, run_id=run.id, method="holt", forecast_horizon=3)
        assert inv["inventory_registration"]["registered"] is True
        assert {row["method"] for row in inv["forecast"]["model_comparison"]} == {"holt", "ses", "sma", "naive", "expected_scenarios"}
        assert inv["forecast"]["evaluation_periods"] == 10
        assert inv["forecast"]["recommended_method"] in {"holt", "ses", "sma"}
        assert len(inv["forecast"]["aggregate_series"]) == 15  # 12 historical + 3 projections
        assert len(inv["forecast"]["product_forecasts"]) == 5
        assert inv["stockout"]["summary"]["total_optional_demand"] > 0
        assert inv["stockout"]["summary"]["total_opportunity_cost_usd"] >= 0
        assert inv["overstock"]["summary"]["total_overstock_units"] >= 0

        # 8. Maintenance, Durability, Changeover, MILP comparison & Risk Variables
        maint = build_maintenance_analysis(db, run_id=run.id, maintenance_enabled=True, strategy="predictive")
        assert len(maint["strategies"]) == 3
        assert len(maint["machines"]) == 14
        assert len(maint["durability_trend"]) == 12
        assert len(maint["affecting_variables"]) == 8
        assert maint["milp_comparison"]["with"]["margin"] >= maint["milp_comparison"]["without"]["margin"] - 0.01
        assert maint["with_vs_without"]["net_savings_usd"] > 0
        assert maint["changeover_summary"]["total_changeovers"] >= 0
        assert maint["with_vs_without"]["with_maintenance"]["avg_durability_pct"] >= maint["with_vs_without"]["without_maintenance"]["avg_durability_pct"]

        # 9. Auth protection & authenticated HTTP access on all new GET endpoints
        user = User(id=uuid4(), username="viewer_adv", email="viewer_adv@example.org", hashed_password="unused", role="viewer", is_active=True)
        db.add(user)
        db.commit()
        token = create_access_token(user)

        endpoints = [
            "/api/v1/production-optimization/assumptions",
            f"/api/v1/production-optimization/runs/{run.id}/before-after",
            "/api/v1/production-optimization/stochastic-analysis?contract_code=QF&flexibility=0.1&monte_carlo_iterations=60",
            f"/api/v1/inventory/analytics?run_id={run.id}",
            f"/api/v1/machinery-planning/maintenance-analysis?run_id={run.id}",
        ]
        app.dependency_overrides[get_db] = lambda: db
        try:
            for ep in endpoints:
                unauth_status, _ = _asgi_get(ep)
                assert unauth_status in (401, 403)
                auth_status, _ = _asgi_get(ep, token)
                assert auth_status == 200

            # 10. CuyBot IO endpoint: auth protection + live Excel & IO-1 answers
            cuy_ep = "/api/v1/production-optimization/cuy-chat"
            unauth_post, _ = _asgi_post(cuy_ep, {"question": "Analiza el Excel activo"})
            assert unauth_post in (401, 403)

            cuy_excel_status, cuy_excel_body = _asgi_post(
                cuy_ep, {"question": "Analiza el Excel activo completo", "active_module": "etl"}, token
            )
            assert cuy_excel_status == 200
            excel_data = json.loads(cuy_excel_body.decode())
            assert excel_data["dataset_filename"] == "Data_Short.xlsx"
            assert "Data_Short.xlsx" in excel_data["answer"]

            cuy_io_status, cuy_io_body = _asgi_post(
                cuy_ep, {"question": "¿Por qué maximizar margen y no minimizar costos?", "active_module": "model"}, token
            )
            assert cuy_io_status == 200
            io_data = json.loads(cuy_io_body.decode())
            assert "Referencia solo contratos" in io_data["answer"]
            assert len(io_data["suggested_questions"]) >= 1

            cuy_xd_status, cuy_xd_body = _asgi_post(
                cuy_ep, {"question": "XDMO", "active_module": "simulation"}, token
            )
            assert cuy_xd_status == 200
            xd_data = json.loads(cuy_xd_body.decode())
            assert "Jajaja" in xd_data["answer"]
            assert "no es algo que atendamos" in xd_data["answer"]
            assert "Margen operativo óptimo" not in xd_data["answer"]

            cuy_complex_status, cuy_complex_body = _asgi_post(
                cuy_ep,
                {
                    "question": "¿De qué va el negocio, qué variables estamos usando y cómo está optimizado?",
                    "active_module": "context",
                },
                token,
            )
            assert cuy_complex_status == 200
            complex_data = json.loads(cuy_complex_body.decode())
            assert "cable" in complex_data["answer"].lower()
            assert "x_pt" in complex_data["answer"]
            assert "y_pt" in complex_data["answer"]
            assert "HiGHS" in complex_data["answer"]
            assert "MILP" in complex_data["answer"]
            assert complex_data["engine"] in ("gemini-rag", "openrouter-rag", "local-rag")
            assert len(complex_data["rag_sources"]) >= 1

            cuy_sw_status, cuy_sw_body = _asgi_post(
                cuy_ep,
                {
                    "question": "¿De qué trata este software y qué módulos tiene?",
                    "active_module": "context",
                },
                token,
            )
            assert cuy_sw_status == 200
            sw_data = json.loads(cuy_sw_body.decode())
            assert "OptiFactory" in sw_data["answer"]
            assert "Módulo" in sw_data["answer"] or "módulo" in sw_data["answer"].lower()
            assert len(sw_data["rag_sources"]) >= 1

            cuy_roles_status, cuy_roles_body = _asgi_post(
                cuy_ep,
                {
                    "question": "¿Cómo funcionan los roles, reportes PDF y el módulo 04 de costos?",
                    "active_module": "reports",
                },
                token,
            )
            assert cuy_roles_status == 200
            roles_data = json.loads(cuy_roles_body.decode())
            assert "PDF" in roles_data["answer"] or "pdf" in roles_data["answer"].lower()

            # Single-module precision: asking about Module 04 must explain ONLY Module 04, not dump all 14 modules
            cuy_m4_status, cuy_m4_body = _asgi_post(
                cuy_ep,
                {"question": "¿Qué hace el módulo 04?", "active_module": "costs"},
                token,
            )
            assert cuy_m4_status == 200
            m4_data = json.loads(cuy_m4_body.decode())
            assert "Módulo 04" in m4_data["answer"]
            assert "Módulo 09" not in m4_data["answer"]
            assert "Módulo 10" not in m4_data["answer"]

            # Contextual "este módulo" resolves to active_module only
            cuy_ctx_status, cuy_ctx_body = _asgi_post(
                cuy_ep,
                {"question": "¿Para qué sirve este módulo?", "active_module": "inventory"},
                token,
            )
            assert cuy_ctx_status == 200
            ctx_data = json.loads(cuy_ctx_body.decode())
            assert "Módulo 07" in ctx_data["answer"]
            assert "Módulo 09" not in ctx_data["answer"]

            # 11. Assistant Gemini/RAG config endpoint
            cfg_status, cfg_body = _asgi_get("/api/v1/settings/assistant", token)
            assert cfg_status == 200
            cfg_data = json.loads(cfg_body.decode())
            assert cfg_data["rag_chunks_indexed"] >= 10
            assert cfg_data["active_engine"] in ("gemini-rag", "openrouter-rag", "local-rag")
        finally:
            app.dependency_overrides.clear()
    finally:
        db.close()
        engine.dispose()
