from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, insert, select, update
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import domain
from app.models.etl import Dataset, DatasetImport, DatasetRecord
from app.services.production_optimization import (
    OptimizationInputError,
    OptimizationSolveError,
    build_optimization_overview,
    create_optimization_run,
    create_contract_only_reference,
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


def test_lp_shadow_price_and_reduced_cost_match_manual_example() -> None:
    from pyomo.environ import ConcreteModel, Constraint, NonNegativeReals, Objective, Set, Var, maximize
    from app.services.lp_sensitivity import analyze_relaxation

    model = ConcreteModel()
    model.production = Var([("A", 1), ("B", 1)], domain=NonNegativeReals)
    model.optional_keys = Set(dimen=3, initialize=[])
    model.non_contract_sales = Var(model.optional_keys, domain=NonNegativeReals)
    a, b = model.production["A", 1], model.production["B", 1]
    model.regular_capacity = Constraint([("MX", 1)], rule=lambda *_: a + b <= 10)
    model.overtime_capacity = Constraint([("MX", 1)], rule=lambda *_: a + b <= 20)
    model.goal = Objective(expr=5 * a + 2 * b, sense=maximize)
    result = analyze_relaxation(model, integrated=False)
    assert result["solver"]["objective"] == pytest.approx(50)
    assert [row["shadow_price_usd_per_second"] for row in result["capacities"]] == pytest.approx([5, 0])
    assert [row["reduced_cost_usd_per_meter"] for row in result["reduced_costs"]] == pytest.approx([0, -3])
    model.regular_capacity["MX", 1].set_value(a + b <= 11)
    assert analyze_relaxation(model, integrated=False)["solver"]["objective"] == pytest.approx(55)


@pytest.mark.parametrize("transfer, time_per_unit, expected", [
    (1, 1, "schedule_optimal"),
    (8000, 6300, "schedule_feasible"),
    # Processing uses 150 h, but entrance transfer leaves less than 145 h.
    # A retry based on the 210 h limit alone repeats the rejected quantities.
    (236000, 4500, "schedule_feasible"),
    (756000, 6300, "SCHEDULE_NOT_FOUND"),
])
def test_monthly_optimization_replays_each_schedule_before_saving(transfer, time_per_unit, expected) -> None:
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        db.execute(update(domain.operation_times).values(production_time=time_per_unit))
        if transfer > 1:
            db.execute(update(domain.machine_capacities).values(regular_time=529200, overtime=226800))
            db.execute(update(domain.overtime_costs).values(cost=Decimal("0.0001")))
        db.add(DatasetRecord(dataset_id=dataset.id, import_id=dataset.source_import_id, source_table_name="SimulationConfig",
                             source_row=1, natural_key="simulation-v1", formula_columns=[], payload={
                                 "transportTime": transfer, "products": [{"code": "A", "batchSize": 120,
                                                                           "operations": [{"stage": 1, "machine": "MX"}]}],
                             }))
        db.commit()
        run = create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1"), validate_schedule=True)
        if expected == "SCHEDULE_NOT_FOUND":
            with pytest.raises(OptimizationSolveError) as error:
                execute_optimization_run(db, run.id)
            assert error.value.code == expected
            assert not run.product_plans
            assert "production_schedule" not in run.input_snapshot
            return

        result = execute_optimization_run(db, run.id)
        assert result.solver_status == expected
        assert result.result_summary["contract_demand_fulfilled"] == 40
        assert result.result_summary["schedule_optimality_proven"] is (expected == "schedule_optimal")
        assert (result.result_summary["schedule_attempts"] > 1) is (transfer > 1)
        assert result.result_summary["selected_attempt"] == (2 if transfer > 1 else 1)
        assert result.result_summary["schedule_gap_usd"] >= (0.01 if transfer > 1 else 0)
        schedule = result.input_snapshot["production_schedule"]
        assert [record["period"] for record in schedule] == [1, 2]
        assert all(0 < record["completion"] <= record["horizon"] == 210 * 3600 for record in schedule)
        assert [record["config"]["products"][0]["quantity"] for record in schedule] == [float(row.production) for row in result.product_plans]


def test_contract_only_reference_uses_saved_inputs_and_is_comparable() -> None:
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        optimized = execute_optimization_run(db, create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1")).id)
        assert optimized.result_summary["max_constraint_violation"] <= 0.001
        # Later changes to normalized data do not change a paired reference.
        db.execute(update(domain.product_lot_costs).where(domain.product_lot_costs.c.dataset_id == dataset.id).values(cost=1000))
        db.commit()
        reference = execute_optimization_run(db, create_contract_only_reference(db, optimized.id).id)
        assert reference.status == "succeeded"
        assert reference.input_snapshot["reference_for_run_id"] == str(optimized.id)
        assert reference.input_snapshot["model_data_sha256"] == optimized.input_snapshot["model_data_sha256"]
        assert reference.result_summary["contract_demand_fulfilled"] == optimized.result_summary["contract_demand_fulfilled"]
        assert reference.result_summary["non_contract_sales_accepted"] == 0
        assert reference.result_summary["product_cost"] == pytest.approx(80)
        assert reference.result_summary["modeled_margin"] <= optimized.result_summary["modeled_margin"]
        assert reference.result_summary["max_constraint_violation"] <= 0.001
        with pytest.raises(OptimizationInputError):
            create_contract_only_reference(db, reference.id)


def test_reference_rejects_tampered_snapshot() -> None:
    with make_session() as db:
        seed_optimization_dataset(db)
        optimized = execute_optimization_run(db, create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1")).id)
        reference = create_contract_only_reference(db, optimized.id)
        snapshot = dict(reference.input_snapshot)
        snapshot["model_data"] = {**snapshot["model_data"], "holding_cost": "999"}
        reference.input_snapshot = snapshot
        db.commit()
        with pytest.raises(OptimizationInputError, match="huella"):
            execute_optimization_run(db, reference.id)


def test_experiment_changes_only_snapshot_coefficients() -> None:
    from app.services.production_optimization import create_parameter_experiment
    with make_session() as db:
        seed_optimization_dataset(db)
        original = execute_optimization_run(db, create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1")).id)
        factors = {name: Decimal("1") for name in ("regular_capacity_factor", "overtime_capacity_factor", "price_factor", "product_cost_factor", "machine_cost_factor", "holding_cost_factor")}
        factors["price_factor"] = Decimal("1.2")
        experiment = create_parameter_experiment(db, original.id, factors)
        experiment = execute_optimization_run(db, experiment.id)
        assert experiment.status == "succeeded"
        assert experiment.input_snapshot["experiment_source_run_id"] == str(original.id)
        assert experiment.input_snapshot["model_data_sha256"] != original.input_snapshot["model_data_sha256"]
        assert experiment.result_summary["total_revenue"] == pytest.approx(original.result_summary["total_revenue"] * 1.2)
        assert experiment.result_summary["modeled_margin"] > original.result_summary["modeled_margin"]
        assert Decimal(original.input_snapshot["model_data"]["non_contract"][0][1]["price"]) == Decimal("10")
        assert experiment.result_summary["max_constraint_violation"] <= 0.001
        reference = execute_optimization_run(db, create_contract_only_reference(db, experiment.id).id)
        assert reference.input_snapshot["model_data_sha256"] == experiment.input_snapshot["model_data_sha256"]
        assert reference.result_summary["non_contract_sales_accepted"] == 0

        targeted = execute_optimization_run(db, create_parameter_experiment(db, original.id, {
            **factors, "regular_capacity_factor": Decimal("0.5"), "contract_demand_factor": Decimal("1.5"),
            "non_contract_demand_factor": Decimal("0.25"),
        }, capacity_machine_code="MX", capacity_period=2).id)
        assert [(row.period, row.regular_capacity) for row in targeted.machine_plans] == [(1, 100), (2, 50)]
        assert targeted.result_summary["contract_demand_fulfilled"] == 60
        assert targeted.result_summary["non_contract_demand_available"] == 50


def test_experiment_rejects_invalid_factors() -> None:
    from app.services.production_optimization import create_parameter_experiment
    with make_session() as db:
        seed_optimization_dataset(db)
        original = execute_optimization_run(db, create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1")).id)
        with pytest.raises(OptimizationInputError, match="factores"):
            create_parameter_experiment(db, original.id, {"price_factor": Decimal("-1")})


def test_xlsx_report_contains_run_and_inputs_and_escapes_formulas() -> None:
    from io import BytesIO
    from openpyxl import load_workbook
    from app.services.optimization_report import build_optimization_workbook
    with make_session() as db:
        seed_optimization_dataset(db)
        run = execute_optimization_run(db, create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1")).id)
        snapshot = dict(run.input_snapshot)
        snapshot["original_filename"] = "=danger"
        run.input_snapshot = snapshot
        book = load_workbook(BytesIO(build_optimization_workbook(run)), data_only=False)
        assert book.sheetnames[:5] == ["Resumen", "Productos", "Maquinas", "Ventas", "Entradas"]
        assert {"LP precios sombra", "LP costos reducidos"} <= set(book.sheetnames)
        summary = dict(book["Resumen"].values)
        assert summary["objective_value"] == pytest.approx(float(run.objective_value))
        assert summary["modeled_margin"] - summary["stockout_penalty_cost"] == pytest.approx(summary["objective_value"])
        assert summary["run_id"] == str(run.id)
        assert summary["modeled_margin"] == pytest.approx(run.result_summary["modeled_margin"])
        inputs = dict(book["Entradas"].values)
        assert inputs["original_filename"] == "'=danger"
        assert inputs["model_data_sha256"] == run.input_snapshot["model_data_sha256"]
        assert book["Productos"].max_row == len(run.product_plans) + 1


def test_experiment_reports_infeasible_when_capacity_removed() -> None:
    from app.services.production_optimization import create_parameter_experiment, OptimizationSolveError
    with make_session() as db:
        seed_optimization_dataset(db)
        original = execute_optimization_run(db, create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1")).id)
        factors = {name: Decimal("1") for name in ("regular_capacity_factor", "overtime_capacity_factor", "price_factor", "product_cost_factor", "machine_cost_factor", "holding_cost_factor")}
        factors["regular_capacity_factor"] = Decimal("0")
        factors["overtime_capacity_factor"] = Decimal("0")
        experiment = create_parameter_experiment(db, original.id, factors)
        with pytest.raises(OptimizationSolveError) as error:
            execute_optimization_run(db, experiment.id)
        assert error.value.code == "MODEL_INFEASIBLE"


def test_pdf_report_contains_selected_run() -> None:
    from app.services.optimization_report import build_optimization_pdf
    with make_session() as db:
        seed_optimization_dataset(db)
        run = execute_optimization_run(db, create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1")).id)
        pdf = build_optimization_pdf(run)
        assert pdf.startswith(b"%PDF-")
        assert len(pdf) > 2000


def test_capacities_use_first_period_for_each_machine() -> None:
    from app.services.production_optimization import _load_model_data
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        db.execute(update(domain.machine_capacities).where(domain.machine_capacities.c.dataset_id == dataset.id, domain.machine_capacities.c.period == 2).values(regular_time=40, overtime=5))
        db.commit()
        run = create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1"))
        data = _load_model_data(db, run)
        assert data["capacities"][("MX", 1)] == data["capacities"][("MX", 2)] == (Decimal("100"), Decimal("20"))
        result = execute_optimization_run(db, run.id)
        assert all(row.regular_capacity == 100 and row.overtime_capacity == 20 for row in result.machine_plans)
        source = db.execute(select(domain.machine_capacities.c.regular_time).where(domain.machine_capacities.c.dataset_id == dataset.id, domain.machine_capacities.c.period == 2)).scalar_one()
        assert source == 40


def test_new_run_uses_fixed_units_in_spite_of_old_settings() -> None:
    from app.models.project_settings import ProjectUnits
    with make_session() as db:
        seed_optimization_dataset(db)
        db.add(ProjectUnits(id=1, time_unit="minutes", quantity_unit="units")); db.commit()
        run = create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1"))
        result = execute_optimization_run(db, run.id)
        assert result.input_snapshot["units"] == {"currency": "USD", "time_unit": "seconds", "quantity_unit": "meters"}
        reference = execute_optimization_run(db, create_contract_only_reference(db, result.id).id)
        assert reference.input_snapshot["units"] == result.input_snapshot["units"]
        assert reference.objective_value < result.objective_value
