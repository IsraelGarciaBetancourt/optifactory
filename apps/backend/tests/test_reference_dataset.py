"""Regression against the complete workbook, including independent feasibility checks."""
from hashlib import sha256
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.etl.service import process_import
from app.models.etl import DatasetImport
from app.services.production_optimization import _load_model_data, create_contract_only_reference, create_optimization_run, execute_optimization_run


def test_reference_workbook_solution_is_reproducible_and_feasible() -> None:
    workbook = Path(__file__).resolve().parents[3] / "Data_Short.xlsx"
    digest = sha256(workbook.read_bytes()).hexdigest()
    assert digest == "7c8c2367588a328cbb8a90d3f962dcb2c50bbb625ff244e611d2626def482370"
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        imported = DatasetImport(id=uuid4(), original_filename=workbook.name, stored_path=str(workbook),
                                 sha256=digest, file_size_bytes=workbook.stat().st_size,
                                 status="queued", phase="queued", source_metadata={})
        db.add(imported)
        db.commit()
        assert process_import(db, imported.id).status == "succeeded"
        run = create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1"))
        run = execute_optimization_run(db, run.id)
        data = _load_model_data(db, run)
        assert float(run.objective_value) == pytest.approx(39534.66288321, abs=0.01, rel=0)
        assert run.result_summary["modeled_margin"] == pytest.approx(float(run.objective_value), abs=0.01, rel=0)
        assert run.input_snapshot["capacity_policy"] == "first_period_constant_per_machine"
        assert run.input_snapshot["capacity_reference_period"] == 1
        for machine in data["machines"]:
            assert all(data["capacities"][(machine, period)] == data["capacities"][(machine, data["periods"][0])] for period in data["periods"])
        products = {(row.product_code, row.period): row for row in run.product_plans}
        for (product, period), row in products.items():
            prior = data["product_data"][product]["initial_stock"] if period == data["periods"][0] else products[(product, period - 1)].ending_inventory
            assert float(prior + row.production - row.contract_demand - row.non_contract_sales - row.ending_inventory) == pytest.approx(0, abs=0.001)
            assert row.production == 0 or row.production + Decimal("0.001") >= data["product_data"][product]["minimum_lot"]
        for row in run.market_sales:
            assert -0.001 <= float(row.accepted_sales) <= float(row.available_demand) + 0.001
        for row in run.machine_plans:
            load = sum(products[(product, row.period)].production * time for (product, machine), time in data["operation_times"].items() if machine == row.machine_code)
            assert float(load) == pytest.approx(float(row.regular_used + row.overtime_used), abs=0.001, rel=0)
            assert float(row.regular_used) <= float(row.regular_capacity) + 0.001
            assert float(row.overtime_used) <= float(row.overtime_capacity) + 0.001
        from app.services.optimization_report import build_optimization_pdf, build_optimization_workbook
        assert build_optimization_pdf(run).startswith(b"%PDF-")
        assert build_optimization_workbook(run).startswith(b"PK")
        reference = execute_optimization_run(db, create_contract_only_reference(db, run.id).id)
        assert reference.status == "succeeded"
        assert reference.result_summary["non_contract_sales_accepted"] == 0
        assert reference.result_summary["contract_demand_fulfilled"] == run.result_summary["contract_demand_fulfilled"]
        assert reference.result_summary["max_constraint_violation"] <= 0.001
        assert reference.objective_value <= run.objective_value
    engine.dispose()
