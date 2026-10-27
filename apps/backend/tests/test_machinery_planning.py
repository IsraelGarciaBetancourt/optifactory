from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import domain
from app.models.etl import Dataset, DatasetImport
from app.models.optimization import OptimizationMachinePlan, OptimizationProductPlan, OptimizationRun
from app.schemas.machinery_planning import MachineryPlanningOverviewResponse
from app.services.machinery_planning import InvalidOptimizationRunError, build_machinery_planning_overview


def make_session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine)


def seed_plan(db: Session) -> OptimizationRun:
    dataset_import = DatasetImport(
        id=uuid4(),
        original_filename="Data_Short.xlsx",
        stored_path="/tmp/Data_Short.xlsx",
        sha256="m" * 64,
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
    db.execute(insert(domain.machines), [
        {"dataset_id": dataset.id, "machine_code": "MX"},
        {"dataset_id": dataset.id, "machine_code": "MY"},
    ])
    db.execute(insert(domain.operation_times), [
        {"dataset_id": dataset.id, "product_code": "A", "machine_code": "MX", "production_time": Decimal("0.9")},
        {"dataset_id": dataset.id, "product_code": "B", "machine_code": "MX", "production_time": Decimal("1")},
    ])

    run = OptimizationRun(
        dataset_id=dataset.id,
        scenario=4,
        contract_code="QF",
        flexibility=Decimal("0.1"),
        status="succeeded",
        phase="completed",
        solver_name="HiGHS",
        solver_version="1.15.1",
        solver_status="optimal",
        objective_value=Decimal("-100"),
        input_snapshot={},
        result_summary={},
    )
    db.add(run)
    db.flush()
    db.add_all([
        OptimizationProductPlan(run_id=run.id, product_code="A", period=1, production=100, contract_demand=100, non_contract_sales=0, ending_inventory=0, contract_revenue=0, non_contract_revenue=0, product_cost=0, holding_cost=0),
        OptimizationProductPlan(run_id=run.id, product_code="B", period=1, production=20, contract_demand=20, non_contract_sales=0, ending_inventory=0, contract_revenue=0, non_contract_revenue=0, product_cost=0, holding_cost=0),
        OptimizationProductPlan(run_id=run.id, product_code="A", period=2, production=Decimal("66.66666667"), contract_demand=0, non_contract_sales=0, ending_inventory=0, contract_revenue=0, non_contract_revenue=0, product_cost=0, holding_cost=0),
        OptimizationMachinePlan(run_id=run.id, machine_code="MX", period=1, regular_capacity=100, overtime_capacity=20, regular_used=100, overtime_used=10, utilization_pct=Decimal("91.66666667"), machine_cost=11),
        OptimizationMachinePlan(run_id=run.id, machine_code="MX", period=2, regular_capacity=100, overtime_capacity=20, regular_used=60, overtime_used=0, utilization_pct=50, machine_cost=6),
        OptimizationMachinePlan(run_id=run.id, machine_code="MY", period=1, regular_capacity=50, overtime_capacity=0, regular_used=0, overtime_used=0, utilization_pct=0, machine_cost=0),
    ])
    db.commit()
    return run


def test_builds_capacity_bottlenecks_and_product_loads() -> None:
    with make_session() as db:
        run = seed_plan(db)
        payload = build_machinery_planning_overview(db, run.id)
        response = MachineryPlanningOverviewResponse.model_validate(payload)

        assert response.selected_run.id == run.id
        assert response.summary.machine_count == 2
        assert response.summary.total_used == Decimal("170.00000000")
        assert response.summary.total_free_capacity == Decimal("120.00000000")
        assert response.summary.critical_machine_period_count == 1
        assert response.summary.machine_periods_with_overtime == 1
        assert response.summary.idle_machine_period_count == 1

        mx_period_1 = next(row for row in response.machine_periods if row.machine_code == "MX" and row.period == 1)
        assert mx_period_1.status == "critical"
        assert mx_period_1.free_capacity == Decimal("10.00000000")
        assert round(mx_period_1.utilization_pct, 2) == Decimal("91.67")

        product_a = next(row for row in response.product_machine_loads if row.product_code == "A" and row.period == 1)
        assert product_a.calculated_load == Decimal("90.0000000000000000")
        assert round(product_a.share_of_machine_load_pct, 2) == Decimal("81.82")


def test_rejects_run_outside_successful_active_dataset() -> None:
    with make_session() as db:
        seed_plan(db)
        with pytest.raises(InvalidOptimizationRunError, match="ejecución solicitada"):
            build_machinery_planning_overview(db, uuid4())
