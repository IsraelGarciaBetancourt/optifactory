from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import domain
from app.models.etl import Dataset, DatasetImport
from app.services.production_optimization import (
    OptimizationInputError,
    build_optimization_overview,
    create_optimization_run,
    execute_optimization_run,
)


def make_session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine)


def seed_optimization_dataset(db: Session) -> Dataset:
    dataset_import = DatasetImport(
        id=uuid4(),
        original_filename="Data_Short.xlsx",
        stored_path="/tmp/Data_Short.xlsx",
        sha256="d" * 64,
        file_size_bytes=1024,
        status="succeeded",
        phase="completed",
        progress_rows=100,
        source_metadata={},
    )
    dataset = Dataset(id=uuid4(), source_import=dataset_import, version="cable_dataset_v1", is_active=True)
    db.add(dataset)
    db.flush()
    dataset_id = dataset.id

    db.execute(insert(domain.products), [{"dataset_id": dataset_id, "product_code": "A"}])
    db.execute(insert(domain.markets), [{"dataset_id": dataset_id, "market_code": "M1"}])
    db.execute(insert(domain.customers), [{"dataset_id": dataset_id, "customer_code": "C1"}])
    db.execute(insert(domain.machines), [{"dataset_id": dataset_id, "machine_code": "MX"}])
    db.execute(insert(domain.periods), [
        {"dataset_id": dataset_id, "period": 1},
        {"dataset_id": dataset_id, "period": 2},
    ])
    db.execute(insert(domain.scenarios), [
        {"dataset_id": dataset_id, "scenario": 1, "source_probability": Decimal("1"), "normalized_probability": Decimal("1")},
    ])
    db.execute(insert(domain.contracts), [
        {"dataset_id": dataset_id, "contract_code": "QF", "flexibility": Decimal("0.1")},
    ])
    db.execute(insert(domain.product_machines), [
        {"dataset_id": dataset_id, "product_code": "A", "machine_code": "MX"},
    ])
    db.execute(insert(domain.operation_times), [
        {"dataset_id": dataset_id, "product_code": "A", "machine_code": "MX", "production_time": Decimal("1")},
    ])
    db.execute(insert(domain.machine_capacities), [
        {"dataset_id": dataset_id, "machine_code": "MX", "period": 1, "regular_time": 100, "overtime": 20},
        {"dataset_id": dataset_id, "machine_code": "MX", "period": 2, "regular_time": 100, "overtime": 20},
    ])
    db.execute(insert(domain.product_lot_costs), [
        {"dataset_id": dataset_id, "product_code": "A", "minimum_lot_size": 10, "cost": Decimal("2"), "initial_end_stock": 0},
    ])
    db.execute(insert(domain.overtime_costs), [
        {"dataset_id": dataset_id, "machine_code": "MX", "cost": Decimal("0.1"), "incremental_cost": Decimal("0.5")},
    ])
    db.execute(insert(domain.holding_costs), [{"dataset_id": dataset_id, "holding_cost": Decimal("0.01")}])
    db.execute(insert(domain.non_contract_prices), [
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1", "period": 1, "sales_price": Decimal("10")},
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1", "period": 2, "sales_price": Decimal("10")},
    ])
    db.execute(insert(domain.non_contract_demands), [
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1", "period": 1, "scenario": 1, "demand": 100},
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1", "period": 2, "scenario": 1, "demand": 100},
    ])
    db.execute(insert(domain.contract_forecasts), [
        {"dataset_id": dataset_id, "product_code": "A", "customer_code": "C1", "period": 1, "forecast": 20, "market_code": "M1", "base_sales_price": Decimal("8")},
        {"dataset_id": dataset_id, "product_code": "A", "customer_code": "C1", "period": 2, "forecast": 20, "market_code": "M1", "base_sales_price": Decimal("8")},
    ])
    db.execute(insert(domain.contract_demands), [
        {"dataset_id": dataset_id, "product_code": "A", "customer_code": "C1", "period": 1, "scenario": 1, "demand": 20, "market_code": "M1"},
        {"dataset_id": dataset_id, "product_code": "A", "customer_code": "C1", "period": 2, "scenario": 1, "demand": 20, "market_code": "M1"},
    ])
    db.execute(insert(domain.contract_discounts), [
        {"dataset_id": dataset_id, "contract_code": "QF", "customer_code": "C1", "flexibility": Decimal("0.1"), "discount": Decimal("0.25")},
    ])
    db.commit()
    return dataset


def test_milp_fulfills_contract_and_optimizes_optional_sales() -> None:
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        overview = build_optimization_overview(db)
        run = create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1"))
        result = execute_optimization_run(db, run.id)

        assert overview["dataset"]["id"] == dataset.id
        assert overview["assumptions"]["model_type"].startswith("MILP")
        assert result.status == "succeeded"
        assert result.solver_status == "optimal"
        assert result.result_summary["contract_fulfillment_pct"] == 100.0
        assert result.result_summary["contract_demand_fulfilled"] == 40.0
        assert result.result_summary["non_contract_sales_accepted"] == 200.0
        assert sum(row.production for row in result.product_plans) == Decimal("240.00000000")
        assert sum(row.overtime_used for row in result.machine_plans) == Decimal("40.00000000")
        assert all(row.production >= Decimal("10") for row in result.product_plans if row.production > 0)


def test_create_run_rejects_unknown_scenario() -> None:
    with make_session() as db:
        seed_optimization_dataset(db)
        with pytest.raises(OptimizationInputError, match="escenario"):
            create_optimization_run(db, scenario=99, contract_code="QF", flexibility=Decimal("0.1"))
