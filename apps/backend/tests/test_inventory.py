from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import domain
from app.models.etl import Dataset, DatasetImport
from app.models.optimization import OptimizationProductPlan, OptimizationRun
from app.schemas.inventory import InventoryOverviewResponse
from app.services.inventory import InvalidOptimizationRunError, build_inventory_overview


def make_session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine)


def seed_inventory_plan(db: Session) -> OptimizationRun:
    dataset_import = DatasetImport(
        id=uuid4(),
        original_filename="Data_Short.xlsx",
        stored_path="/tmp/Data_Short.xlsx",
        sha256="i" * 64,
        file_size_bytes=1024,
        status="succeeded",
        phase="completed",
        progress_rows=10,
        source_metadata={},
    )
    dataset = Dataset(id=uuid4(), source_import=dataset_import, version="cable_dataset_v1", is_active=True)
    db.add(dataset)
    db.flush()
    db.execute(insert(domain.products), [
        {"dataset_id": dataset.id, "product_code": "A"},
        {"dataset_id": dataset.id, "product_code": "B"},
    ])
    db.execute(insert(domain.product_lot_costs), [
        {"dataset_id": dataset.id, "product_code": "A", "minimum_lot_size": 1, "cost": 2, "initial_end_stock": 10},
        {"dataset_id": dataset.id, "product_code": "B", "minimum_lot_size": 1, "cost": 2, "initial_end_stock": 5},
    ])
    db.execute(insert(domain.holding_costs), [{"dataset_id": dataset.id, "holding_cost": Decimal("0.1")}])

    run = OptimizationRun(
        dataset_id=dataset.id,
        scenario=1,
        contract_code="QF",
        flexibility=Decimal("0.1"),
        status="succeeded",
        phase="completed",
        solver_name="HiGHS",
        solver_version="1.15.1",
        solver_status="optimal",
        objective_value=100,
        input_snapshot={},
        result_summary={},
    )
    db.add(run)
    db.flush()
    db.add_all([
        OptimizationProductPlan(run_id=run.id, product_code="A", period=1, production=20, contract_demand=15, non_contract_sales=5, ending_inventory=10, contract_revenue=0, non_contract_revenue=0, product_cost=0, holding_cost=1),
        OptimizationProductPlan(run_id=run.id, product_code="A", period=2, production=10, contract_demand=10, non_contract_sales=5, ending_inventory=5, contract_revenue=0, non_contract_revenue=0, product_cost=0, holding_cost=Decimal("0.5")),
        OptimizationProductPlan(run_id=run.id, product_code="B", period=1, production=0, contract_demand=5, non_contract_sales=0, ending_inventory=0, contract_revenue=0, non_contract_revenue=0, product_cost=0, holding_cost=0),
        OptimizationProductPlan(run_id=run.id, product_code="B", period=2, production=8, contract_demand=0, non_contract_sales=8, ending_inventory=0, contract_revenue=0, non_contract_revenue=0, product_cost=0, holding_cost=0),
    ])
    db.commit()
    return run


def test_builds_inventory_balance_and_summaries() -> None:
    with make_session() as db:
        run = seed_inventory_plan(db)
        payload = build_inventory_overview(db, run.id)
        response = InventoryOverviewResponse.model_validate(payload)

        assert response.selected_run.id == run.id
        assert response.summary.product_count == 2
        assert response.summary.period_count == 2
        assert response.summary.initial_inventory_total == Decimal("15.00000000")
        assert response.summary.total_production == Decimal("38.00000000")
        assert response.summary.total_outflow == Decimal("48.00000000")
        assert response.summary.final_inventory_total == Decimal("5.00000000")
        assert response.summary.peak_total_inventory == Decimal("10.00000000")
        assert response.summary.peak_inventory_period == 1
        assert response.summary.total_holding_cost == Decimal("1.50000000")
        assert response.summary.max_abs_balance_variance == Decimal("0E-8")

        a_period_2 = next(row for row in response.inventory_rows if row.product_code == "A" and row.period == 2)
        assert a_period_2.opening_inventory == Decimal("10.00000000")
        assert a_period_2.available_inventory == Decimal("20.00000000")
        assert a_period_2.ending_inventory == Decimal("5.00000000")
        assert a_period_2.status == "carried"

        product_b = next(row for row in response.product_summaries if row.product_code == "B")
        assert product_b.final_inventory == Decimal("0E-8")
        assert product_b.status == "zero"
        assert response.assumptions.storage_capacity_available is False


def test_rejects_unknown_inventory_run() -> None:
    with make_session() as db:
        seed_inventory_plan(db)
        with pytest.raises(InvalidOptimizationRunError, match="ejecución solicitada"):
            build_inventory_overview(db, uuid4())
