from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json
from math import isfinite

import pyomo
from typing import Any
from uuid import UUID

import highspy
from pyomo.environ import Binary, ConcreteModel, Constraint, ConstraintList, NonNegativeReals, Objective, Set, SolverFactory, Var, maximize, value
from pyomo.opt import TerminationCondition
from pyomo.contrib.solver.common.util import NoFeasibleSolutionError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.models import domain
from app.models.etl import Dataset, DatasetImport
from app.models.optimization import OptimizationMachinePlan, OptimizationMarketSale, OptimizationProductPlan, OptimizationRun
from app.services.datasets import get_active_dataset
from app.services.lp_sensitivity import analyze_relaxation
from app.services.operational_assumptions import MAINTENANCE_PROFILES
from app.services.production_scheduling import (
    MONTH_WINDOW,
    ProductionSchedulingError,
    compute_engine_fingerprint,
    evaluate_schedules,
    load_scheduling_inputs,
    scheduling_window,
)
from app.services.project_units import get_project_units
from app.services.solver_diagnostics import OptimizationSolveError, solution_residuals


ZERO = Decimal("0")
OUTPUT_QUANTUM = Decimal("0.00000001")
SCHEDULE_RETRY_LOAD_REDUCTION = 0.05
MAINTENANCE_MODE_DEFAULTS: dict[str, tuple[Decimal, Decimal, Decimal]] = {
    mode: (profile["downtime_pct"], profile["cost_per_machine"], profile["program_cost_per_machine"])
    for mode, profile in MAINTENANCE_PROFILES.items()
}


class OptimizationInputError(ValueError):
    pass


def _decimal(value_: float | int | Decimal) -> Decimal:
    numeric = Decimal(str(value_))
    if abs(numeric) < Decimal("0.000001"):
        numeric = ZERO
    return numeric.quantize(OUTPUT_QUANTUM)


def _float(value_: Decimal | int | float) -> float:
    return float(value_)


def _run_statement(run_id: UUID | None = None):
    statement = select(OptimizationRun).options(
        selectinload(OptimizationRun.product_plans),
        selectinload(OptimizationRun.machine_plans),
        selectinload(OptimizationRun.market_sales),
    )
    return statement.where(OptimizationRun.id == run_id) if run_id else statement


def get_optimization_run(db: Session, run_id: UUID) -> OptimizationRun | None:
    return db.scalar(_run_statement(run_id))


def build_optimization_overview(db: Session) -> dict[str, Any]:
    dataset, dataset_import = get_active_dataset(db)
    scenarios = [
        dict(row)
        for row in db.execute(
            select(
                domain.scenarios.c.scenario,
                domain.scenarios.c.source_probability,
                domain.scenarios.c.normalized_probability,
            )
            .where(domain.scenarios.c.dataset_id == dataset.id)
            .order_by(domain.scenarios.c.scenario)
        ).mappings()
    ]
    terms = [
        dict(row)
        for row in db.execute(
            select(
                domain.contract_discounts.c.contract_code,
                domain.contract_discounts.c.flexibility,
                domain.contract_discounts.c.discount,
            )
            .where(domain.contract_discounts.c.dataset_id == dataset.id)
            .distinct()
            .order_by(domain.contract_discounts.c.contract_code, domain.contract_discounts.c.flexibility)
        ).mappings()
    ]
    recent_runs = list(
        db.scalars(
            select(OptimizationRun)
            .where(OptimizationRun.dataset_id == dataset.id)
            .order_by(OptimizationRun.created_at.desc())
            .limit(10)
        )
    )
    return {
        "dataset": {
            "id": dataset.id,
            "original_filename": dataset_import.original_filename,
            "version": dataset.version,
            "created_at": dataset.created_at,
        },
        "scenarios": scenarios,
        "contract_terms": terms,
        "assumptions": {
            "currency_code": "USD",
            "currency_is_project_assumption": True,
            "model_type": "MILP determinístico por escenario",
            "solver": "HiGHS",
            "contract_demand_rule": "La demanda contractual del escenario se cumple completamente.",
            "non_contract_rule": "La demanda no contractual puede aceptarse parcialmente si mejora el objetivo.",
            "machine_cost_rule": "El costo de máquina se aplica al uso regular; el costo incremental es un recargo relativo para tiempo extraordinario.",
            "source_unit_rule": "Tiempos y capacidades se usan en su escala fuente compatible; su unidad física no está confirmada.",
        },
        "recent_runs": recent_runs,
    }


def create_optimization_run(
    db: Session,
    *,
    scenario: int,
    contract_code: str,
    flexibility: Decimal,
    objective_mode: str = "maximize_margin",
    enforce_min_lot: bool = True,
    min_lot_multiplier: Decimal = Decimal("1"),
    maintenance_mode: str = "none",
    downtime_pct: Decimal = ZERO,
    maintenance_cost_per_machine: Decimal = ZERO,
    changeover_time_per_lot: Decimal = ZERO,
    setup_cost_per_lot: Decimal = ZERO,
    stockout_penalty: Decimal = ZERO,
    min_optional_service_pct: Decimal = ZERO,
    validate_schedule: bool = False,
) -> OptimizationRun:
    dataset, dataset_import = get_active_dataset(db)
    scenario_exists = db.scalar(
        select(domain.scenarios.c.scenario).where(
            domain.scenarios.c.dataset_id == dataset.id,
            domain.scenarios.c.scenario == scenario,
        )
    )
    if scenario_exists is None:
        raise OptimizationInputError("El escenario seleccionado no existe en el dataset activo.")

    term_exists = db.scalar(
        select(domain.contract_discounts.c.contract_code).where(
            domain.contract_discounts.c.dataset_id == dataset.id,
            domain.contract_discounts.c.contract_code == contract_code,
            domain.contract_discounts.c.flexibility == flexibility,
        )
    )
    if term_exists is None:
        raise OptimizationInputError("La condición contractual seleccionada no existe en el dataset activo.")

    if objective_mode != "maximize_margin":
        raise OptimizationInputError(
            "El modelo usa un único objetivo: maximizar el margen operativo cumpliendo el 100 % de contratos. "
            "Minimizar costos equivale a la 'Referencia solo contratos' cuando el ingreso es fijo; con ventas opcionales rechazaría pedidos rentables."
        )
    if maintenance_mode not in ("none", "corrective", "preventive", "predictive"):
        raise OptimizationInputError("El modo de mantenimiento debe ser none, corrective, preventive o predictive.")

    run = OptimizationRun(
        dataset_id=dataset.id,
        scenario=scenario,
        contract_code=contract_code,
        flexibility=flexibility,
        status="queued",
        phase="queued",
        input_snapshot={
            "dataset_id": str(dataset.id),
            "dataset_version": dataset.version,
            "original_filename": dataset_import.original_filename,
            "source_sha256": dataset_import.sha256,
            "plan_type": "optimized",
            "optimization_mode": "integrated" if validate_schedule else "legacy",
            "scenario": scenario,
            "contract_code": contract_code,
            "flexibility": str(flexibility),
            "currency": "USD",
            "units": get_project_units(db),
            "objective": "maximize_total_modeled_margin",
            "contract_demand": "mandatory",
            "non_contract_demand": "optional",
            "capacity_policy": "first_period_constant_per_machine",
            "capacity_policy_note": "Capacidad regular y extraordinaria del primer periodo aplicada en todos los periodos; supuesto del proyecto.",
            "programming_window_seconds": MONTH_WINDOW if validate_schedule else None,
            "model_options": {
                "validate_schedule": validate_schedule,
                "optimization_mode": "integrated" if validate_schedule else "legacy",
                "objective_mode": objective_mode,
                "enforce_min_lot": enforce_min_lot,
                "min_lot_multiplier": str(min_lot_multiplier),
                "maintenance_mode": maintenance_mode,
                "downtime_pct": str(downtime_pct),
                "maintenance_cost_per_machine": str(maintenance_cost_per_machine),
                "changeover_time_per_lot": str(changeover_time_per_lot),
                "setup_cost_per_lot": str(setup_cost_per_lot),
                "stockout_penalty": str(stockout_penalty),
                "min_optional_service_pct": str(min_optional_service_pct),
            },
        },
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _load_model_data(db: Session, run: OptimizationRun) -> dict[str, Any]:
    dataset_id = run.dataset_id
    products = list(db.scalars(select(domain.products.c.product_code).where(domain.products.c.dataset_id == dataset_id).order_by(domain.products.c.product_code)))
    machines = list(db.scalars(select(domain.machines.c.machine_code).where(domain.machines.c.dataset_id == dataset_id).order_by(domain.machines.c.machine_code)))
    periods = list(db.scalars(select(domain.periods.c.period).where(domain.periods.c.dataset_id == dataset_id).order_by(domain.periods.c.period)))
    if not products or not machines or not periods:
        raise OptimizationInputError("El dataset no contiene productos, máquinas y periodos suficientes para optimizar.")

    product_rows = db.execute(
        select(
            domain.product_lot_costs.c.product_code,
            domain.product_lot_costs.c.minimum_lot_size,
            domain.product_lot_costs.c.cost,
            domain.product_lot_costs.c.initial_end_stock,
        ).where(domain.product_lot_costs.c.dataset_id == dataset_id)
    ).all()
    product_data = {
        row.product_code: {
            "minimum_lot": row.minimum_lot_size,
            "cost": row.cost,
            "initial_stock": row.initial_end_stock,
        }
        for row in product_rows
    }
    missing_products = sorted(set(products) - set(product_data))
    if missing_products:
        raise OptimizationInputError(f"Faltan costos o inventario inicial para: {', '.join(missing_products)}.")

    capacity_rows = db.execute(
        select(
            domain.machine_capacities.c.machine_code,
            domain.machine_capacities.c.period,
            domain.machine_capacities.c.regular_time,
            domain.machine_capacities.c.overtime,
        ).where(domain.machine_capacities.c.dataset_id == dataset_id)
    ).all()
    capacities = {(row.machine_code, row.period): (row.regular_time, row.overtime) for row in capacity_rows}
    missing_capacities = [(machine, period) for machine in machines for period in periods if (machine, period) not in capacities]
    if missing_capacities:
        raise OptimizationInputError("Faltan registros de capacidad para alguna combinación máquina–periodo.")
    # Uniform availability is a project assumption, not a correction to the source.
    # Each machine retains its own regular and overtime values from the first period.
    first_period = periods[0]
    capacities = {(machine, period): capacities[(machine, first_period)]
                  for machine in machines for period in periods}

    operation_rows = db.execute(
        select(domain.operation_times.c.product_code, domain.operation_times.c.machine_code, domain.operation_times.c.production_time)
        .where(domain.operation_times.c.dataset_id == dataset_id)
    ).all()
    operation_times = {(row.product_code, row.machine_code): row.production_time for row in operation_rows if row.production_time > 0}
    for product in products:
        if not any(key[0] == product for key in operation_times):
            raise OptimizationInputError(f"El producto {product} no tiene tiempos de procesamiento utilizables.")

    machine_cost_rows = db.execute(
        select(domain.overtime_costs.c.machine_code, domain.overtime_costs.c.cost, domain.overtime_costs.c.incremental_cost)
        .where(domain.overtime_costs.c.dataset_id == dataset_id)
    ).all()
    machine_costs = {row.machine_code: (row.cost, row.incremental_cost) for row in machine_cost_rows}
    if set(machines) - set(machine_costs):
        raise OptimizationInputError("Faltan parámetros de costo para alguna máquina.")

    holding_cost = db.scalar(select(domain.holding_costs.c.holding_cost).where(domain.holding_costs.c.dataset_id == dataset_id))
    if holding_cost is None:
        raise OptimizationInputError("Falta el parámetro de costo de inventario.")

    non_contract_rows = db.execute(
        select(
            domain.non_contract_demands.c.product_code,
            domain.non_contract_demands.c.market_code,
            domain.non_contract_demands.c.period,
            domain.non_contract_demands.c.demand,
            domain.non_contract_prices.c.sales_price,
        )
        .join(
            domain.non_contract_prices,
            (domain.non_contract_prices.c.dataset_id == domain.non_contract_demands.c.dataset_id)
            & (domain.non_contract_prices.c.product_code == domain.non_contract_demands.c.product_code)
            & (domain.non_contract_prices.c.market_code == domain.non_contract_demands.c.market_code)
            & (domain.non_contract_prices.c.period == domain.non_contract_demands.c.period),
        )
        .where(
            domain.non_contract_demands.c.dataset_id == dataset_id,
            domain.non_contract_demands.c.scenario == run.scenario,
        )
    ).all()
    non_contract = {
        (row.product_code, row.market_code, row.period): {"demand": row.demand, "price": row.sales_price}
        for row in non_contract_rows
    }

    discount_rows = db.execute(
        select(domain.contract_discounts.c.customer_code, domain.contract_discounts.c.discount)
        .where(
            domain.contract_discounts.c.dataset_id == dataset_id,
            domain.contract_discounts.c.contract_code == run.contract_code,
            domain.contract_discounts.c.flexibility == run.flexibility,
        )
    ).all()
    discounts = {row.customer_code: row.discount for row in discount_rows}
    contract_rows = db.execute(
        select(
            domain.contract_demands.c.product_code,
            domain.contract_demands.c.customer_code,
            domain.contract_demands.c.period,
            domain.contract_demands.c.demand,
            domain.contract_forecasts.c.base_sales_price,
        )
        .join(
            domain.contract_forecasts,
            (domain.contract_forecasts.c.dataset_id == domain.contract_demands.c.dataset_id)
            & (domain.contract_forecasts.c.product_code == domain.contract_demands.c.product_code)
            & (domain.contract_forecasts.c.customer_code == domain.contract_demands.c.customer_code)
            & (domain.contract_forecasts.c.period == domain.contract_demands.c.period),
        )
        .where(
            domain.contract_demands.c.dataset_id == dataset_id,
            domain.contract_demands.c.scenario == run.scenario,
        )
    ).all()
    contract_demand: dict[tuple[str, int], Decimal] = defaultdict(lambda: ZERO)
    contract_revenue: dict[tuple[str, int], Decimal] = defaultdict(lambda: ZERO)
    for row in contract_rows:
        if row.customer_code not in discounts:
            raise OptimizationInputError(f"Falta descuento para el cliente contractual {row.customer_code}.")
        effective_price = row.base_sales_price * (Decimal("1") - discounts[row.customer_code])
        contract_demand[(row.product_code, row.period)] += row.demand
        contract_revenue[(row.product_code, row.period)] += row.demand * effective_price

    return {
        "products": products,
        "machines": machines,
        "periods": periods,
        "product_data": product_data,
        "capacities": capacities,
        "operation_times": operation_times,
        "machine_costs": machine_costs,
        "holding_cost": holding_cost,
        "non_contract": non_contract,
        "contract_demand": dict(contract_demand),
        "contract_revenue": dict(contract_revenue),
    }


def _encode_model_data(data: dict[str, Any]) -> dict[str, Any]:
    """Store the actual coefficients, preserving decimals and tuple indices."""
    def convert(value_: Any) -> Any:
        if isinstance(value_, Decimal):
            return str(value_)
        if isinstance(value_, (list, tuple)):
            return [convert(item) for item in value_]
        if isinstance(value_, dict):
            return {key: convert(value) for key, value in value_.items()}
        return value_

    result = {key: convert(data[key]) for key in ("products", "machines", "periods", "product_data", "holding_cost")}
    for key in ("capacities", "operation_times", "machine_costs", "non_contract", "contract_demand", "contract_revenue"):
        result[key] = [[convert(index if isinstance(index, tuple) else (index,)), convert(value)]
                       for index, value in sorted(data[key].items())]
    return result


def _decode_model_data(snapshot: dict[str, Any]) -> dict[str, Any]:
    data = {key: snapshot[key] for key in ("products", "machines", "periods")}
    data["product_data"] = {key: {name: Decimal(value) for name, value in row.items()}
                            for key, row in snapshot["product_data"].items()}
    data["holding_cost"] = Decimal(snapshot["holding_cost"])
    for name in ("capacities", "operation_times", "machine_costs", "non_contract", "contract_demand", "contract_revenue"):
        rows = {}
        for index, value in snapshot[name]:
            key = index[0] if name == "machine_costs" else tuple(index)
            if name in ("capacities", "machine_costs"):
                rows[key] = tuple(Decimal(item) for item in value)
            elif name == "non_contract":
                rows[key] = {field: Decimal(item) for field, item in value.items()}
            else:
                rows[key] = Decimal(value)
        data[name] = rows
    return data


def _model_code_hash() -> str:
    return sha256(Path(__file__).read_bytes()).hexdigest()


def _verify_snapshot_fingerprints(snapshot: dict[str, Any], *, solver_version: str | None = None) -> None:
    if snapshot.get("model_code_sha256") != _model_code_hash():
        raise OptimizationInputError("El código del modelo cambió desde que se guardó la instantánea.")
    saved_fp = snapshot.get("engine_fingerprint")
    if saved_fp is not None and saved_fp != compute_engine_fingerprint():
        raise OptimizationInputError("La huella compuesta del motor (Python/TypeScript/supuestos) cambió desde que se guardó la instantánea.")
    expected_solver = solver_version if solver_version is not None else snapshot.get("solver_version")
    if expected_solver != highspy.Highs().version() or snapshot.get("pyomo_version") != pyomo.__version__:
        raise OptimizationInputError("La versión de Pyomo o del solver cambió desde que se guardó la instantánea.")


def create_contract_only_reference(db: Session, source_run_id: UUID) -> OptimizationRun:
    source = db.get(OptimizationRun, source_run_id)
    if source is None or source.status != "succeeded":
        raise OptimizationInputError("Selecciona una optimización completada para crear la referencia.")
    snapshot = dict(source.input_snapshot or {})
    if snapshot.get("plan_type") not in ("optimized", "experiment") or not snapshot.get("model_data"):
        raise OptimizationInputError("Esta ejecución no tiene una instantánea completa; vuelve a optimizar antes de comparar.")
    _verify_snapshot_fingerprints(snapshot, solver_version=source.solver_version)
    for field in ("production_schedule", "production_activations", "machine_workload", "lp_sensitivity"):
        snapshot.pop(field, None)
    reference = OptimizationRun(dataset_id=source.dataset_id, scenario=source.scenario,
                                contract_code=source.contract_code, flexibility=source.flexibility,
                                status="queued", phase="queued", input_snapshot={
                                    **snapshot, "plan_type": "contract_only", "reference_for_run_id": str(source.id),
                                    "non_contract_demand": "not_accepted",
                                }, result_summary={"plan_type": "contract_only", "reference_for_run_id": str(source.id)})
    db.add(reference)
    db.commit()
    db.refresh(reference)
    return reference


def create_parameter_experiment(db: Session, source_run_id: UUID, factors: dict[str, Decimal], *,
                                capacity_machine_code: str | None = None, capacity_period: int | None = None) -> OptimizationRun:
    """Create an independently versioned what-if run from a solved input snapshot."""
    source = db.get(OptimizationRun, source_run_id)
    snapshot = dict(source.input_snapshot or {}) if source else {}
    if not source or source.status != "succeeded" or snapshot.get("plan_type") not in ("optimized", "experiment") or not snapshot.get("model_data"):
        raise OptimizationInputError("Selecciona una optimización completada con instantánea completa.")
    _verify_snapshot_fingerprints(snapshot, solver_version=source.solver_version)
    encoded = snapshot["model_data"]
    digest = sha256(json.dumps(encoded, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if digest != snapshot.get("model_data_sha256"):
        raise OptimizationInputError("La instantánea de entrada no coincide con su huella.")
    expected = {"regular_capacity_factor", "overtime_capacity_factor", "price_factor", "product_cost_factor", "machine_cost_factor", "holding_cost_factor"}
    demand_factors = {"contract_demand_factor": Decimal(1), "non_contract_demand_factor": Decimal(1)}
    if not expected <= factors.keys() <= expected | demand_factors.keys() or any(not factor.is_finite() or factor < 0 or factor > 3 for factor in factors.values()):
        raise OptimizationInputError("Los factores deben estar entre 0 y 3.")
    factors = {**demand_factors, **factors}
    data = _decode_model_data(encoded)
    if capacity_machine_code is not None and capacity_machine_code not in data["machines"]:
        raise OptimizationInputError("La máquina seleccionada no existe en la corrida de origen.")
    if capacity_period is not None and capacity_period not in data["periods"]:
        raise OptimizationInputError("El periodo seleccionado no existe en la corrida de origen.")
    for (machine, period), (regular, extra) in data["capacities"].items():
        if (capacity_machine_code is None or machine == capacity_machine_code) and (capacity_period is None or period == capacity_period):
            data["capacities"][(machine, period)] = (regular * factors["regular_capacity_factor"], extra * factors["overtime_capacity_factor"])
    for row in data["product_data"].values():
        row["cost"] *= factors["product_cost_factor"]
    data["machine_costs"] = {key: (cost * factors["machine_cost_factor"], increment)
                             for key, (cost, increment) in data["machine_costs"].items()}
    data["holding_cost"] *= factors["holding_cost_factor"]
    for row in data["non_contract"].values():
        row["price"] *= factors["price_factor"]
        row["demand"] *= factors["non_contract_demand_factor"]
    data["contract_revenue"] = {key: revenue * factors["price_factor"] * factors["contract_demand_factor"]
                                for key, revenue in data["contract_revenue"].items()}
    data["contract_demand"] = {key: meters * factors["contract_demand_factor"] for key, meters in data["contract_demand"].items()}
    modified = _encode_model_data(data)
    snapshot.update({"plan_type": "experiment", "experiment_source_run_id": str(source.id),
                     "experiment_factors": {key: str(value) for key, value in factors.items()},
                     "experiment_capacity_scope": {"machine_code": capacity_machine_code, "period": capacity_period},
                     "model_data": modified,
                     "model_data_sha256": sha256(json.dumps(modified, sort_keys=True, separators=(",", ":")).encode()).hexdigest()})
    snapshot.pop("reference_for_run_id", None)
    for field in ("production_schedule", "production_activations", "machine_workload", "lp_sensitivity"):
        snapshot.pop(field, None)
    run = OptimizationRun(dataset_id=source.dataset_id, scenario=source.scenario, contract_code=source.contract_code,
                          flexibility=source.flexibility, status="queued", phase="queued", input_snapshot=snapshot,
                          result_summary={"plan_type": "experiment", "experiment_source_run_id": str(source.id)})
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def execute_optimization_run(db: Session, run_id: UUID) -> OptimizationRun:
    run = db.get(OptimizationRun, run_id)
    if run is None:
        raise OptimizationInputError("No existe la ejecución de optimización solicitada.")
    if run.status == "succeeded":
        existing = get_optimization_run(db, run_id)
        assert existing is not None
        return existing

    run.status = "running"
    run.phase = "building_model"
    run.started_at = datetime.now(timezone.utc)
    run.finished_at = None
    run.error_code = None
    run.error_message = None
    db.commit()

    snapshot = dict(run.input_snapshot or {})
    if snapshot.get("model_data"):
        _verify_snapshot_fingerprints(snapshot)
        actual_hash = sha256(json.dumps(snapshot["model_data"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if actual_hash != snapshot.get("model_data_sha256"):
            raise OptimizationInputError("La instantánea de entrada no coincide con su huella.")
        data = _decode_model_data(snapshot["model_data"])
    else:
        data = _load_model_data(db, run)
        encoded = _encode_model_data(data)
        snapshot.update({"model_data": encoded,
                         "model_data_sha256": sha256(json.dumps(encoded, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
                         "capacity_policy": "first_period_constant_per_machine",
                         "capacity_reference_period": data["periods"][0],
                         "model_code_sha256": _model_code_hash(),
                         "engine_fingerprint": compute_engine_fingerprint(),
                         "pyomo_version": pyomo.__version__,
                         "solver_version": highspy.Highs().version(),
                         "solver_options": {"time_limit": 120, "mip_rel_gap": 0.000001}})
        run.input_snapshot = snapshot
        db.commit()
    products: list[str] = data["products"]
    machines: list[str] = data["machines"]
    periods: list[int] = data["periods"]
    non_contract: dict[tuple[str, str, int], dict[str, Decimal]] = data["non_contract"]
    operation_times: dict[tuple[str, str], Decimal] = data["operation_times"]
    capacities: dict[tuple[str, int], tuple[Decimal, Decimal]] = data["capacities"]
    product_data: dict[str, dict[str, Decimal]] = data["product_data"]
    machine_costs: dict[str, tuple[Decimal, Decimal]] = data["machine_costs"]
    contract_demand: dict[tuple[str, int], Decimal] = data["contract_demand"]
    contract_revenue: dict[tuple[str, int], Decimal] = data["contract_revenue"]
    holding_cost: Decimal = data["holding_cost"]

    model_options = dict(snapshot.get("model_options") or {})
    validate_schedule = bool(model_options.get("validate_schedule", False))
    optimization_mode = "integrated" if validate_schedule else "legacy"
    snapshot["optimization_mode"] = optimization_mode
    objective_mode = str(model_options.get("objective_mode", "maximize_margin"))
    enforce_min_lot = bool(model_options.get("enforce_min_lot", True))
    min_lot_multiplier = Decimal(str(model_options.get("min_lot_multiplier", "1")))
    maintenance_mode = str(model_options.get("maintenance_mode", "none"))
    raw_downtime_pct = Decimal(str(model_options.get("downtime_pct", "0")))
    raw_maint_cost = Decimal(str(model_options.get("maintenance_cost_per_machine", "0")))
    changeover_time_per_lot = Decimal(str(model_options.get("changeover_time_per_lot", "0")))
    setup_cost_per_lot = Decimal(str(model_options.get("setup_cost_per_lot", "0")))
    stockout_penalty = Decimal(str(model_options.get("stockout_penalty", "0")))
    min_optional_service_pct = Decimal(str(model_options.get("min_optional_service_pct", "0")))

    if maintenance_mode in MAINTENANCE_MODE_DEFAULTS:
        default_dt, default_legacy_mc, default_program_mc = MAINTENANCE_MODE_DEFAULTS[maintenance_mode]
        effective_downtime_pct = raw_downtime_pct if raw_downtime_pct > ZERO else default_dt
        if raw_maint_cost > ZERO:
            effective_maint_cost = raw_maint_cost
            maint_fixed_origin = "custom_override_per_machine"
        elif validate_schedule:
            effective_maint_cost = default_program_mc
            maint_fixed_origin = (
                "excluded_in_corrective_integrated_paid_by_events"
                if maintenance_mode == "corrective"
                else "scheduled_program_per_machine"
            )
        else:
            effective_maint_cost = default_legacy_mc
            maint_fixed_origin = "legacy_aggregate_estimate_per_machine"
    else:
        effective_downtime_pct = raw_downtime_pct
        effective_maint_cost = raw_maint_cost
        maint_fixed_origin = "custom_override_per_machine" if raw_maint_cost > ZERO else "none"

    if effective_downtime_pct > ZERO and not validate_schedule:
        capacity_factor = Decimal("1") - (effective_downtime_pct / Decimal("100"))
        effective_capacities = {
            key: (reg * capacity_factor, ovt * capacity_factor)
            for key, (reg, ovt) in capacities.items()
        }
    else:
        effective_capacities = capacities

    # Legacy runs reserve preparation per activation. Integrated runs bound the required transitions separately.
    changeover_f = 0.0 if validate_schedule else _float(changeover_time_per_lot)
    production_upper: dict[tuple[str, int], float] = {}
    for product in products:
        required_machines = [machine for machine in machines if (product, machine) in operation_times]
        for period in periods:
            production_upper[(product, period)] = min(
                max(
                    0.0,
                    _float(effective_capacities[(machine, period)][0] + effective_capacities[(machine, period)][1])
                    - changeover_f,
                )
                / _float(operation_times[(product, machine)])
                for machine in required_machines
            )

    model = ConcreteModel()
    model.P = Set(initialize=products, ordered=True)
    model.T = Set(initialize=periods, ordered=True)
    model.M = Set(initialize=machines, ordered=True)
    model.NC = Set(initialize=list(non_contract), dimen=3, ordered=True)
    model.production = Var(model.P, model.T, domain=NonNegativeReals)
    model.inventory = Var(model.P, model.T, domain=NonNegativeReals)
    model.lot_active = Var(model.P, model.T, domain=Binary)
    model.non_contract_sales = Var(model.NC, domain=NonNegativeReals)
    if snapshot.get("plan_type") == "contract_only":
        for key in model.NC:
            model.non_contract_sales[key].fix(0)
    model.regular_used = Var(model.M, model.T, domain=NonNegativeReals)
    model.overtime_used = Var(model.M, model.T, domain=NonNegativeReals)
    routed_products = {machine: [product for product in products if (product, machine) in operation_times] for machine in machines}
    bound_switches = validate_schedule and (changeover_time_per_lot > ZERO or setup_cost_per_lot > ZERO)
    if bound_switches:
        model.minimum_switches = Var(model.M, model.T, domain=NonNegativeReals)
        model.switch_lower_bound = Constraint(model.M, model.T, rule=lambda model_, machine, period:
            model_.minimum_switches[machine, period] >= sum(model_.lot_active[p, period] for p in routed_products[machine]) - 1)

    previous_period = {period: periods[index - 1] if index else None for index, period in enumerate(periods)}
    nc_by_product_period: dict[tuple[str, int], list[tuple[str, str, int]]] = defaultdict(list)
    for key in non_contract:
        nc_by_product_period[(key[0], key[2])].append(key)

    def inventory_balance_rule(model_, product: str, period: int):
        previous = previous_period[period]
        available = _float(product_data[product]["initial_stock"]) if previous is None else model_.inventory[product, previous]
        optional_sales = sum(model_.non_contract_sales[key] for key in nc_by_product_period[(product, period)])
        return available + model_.production[product, period] == _float(contract_demand.get((product, period), ZERO)) + optional_sales + model_.inventory[product, period]

    model.inventory_balance = Constraint(model.P, model.T, rule=inventory_balance_rule)
    model.non_contract_limit = Constraint(model.NC, rule=lambda model_, product, market, period: model_.non_contract_sales[product, market, period] <= _float(non_contract[(product, market, period)]["demand"]))
    if enforce_min_lot:
        model.minimum_lot = Constraint(
            model.P,
            model.T,
            rule=lambda model_, product, period: model_.production[product, period] >= _float(product_data[product]["minimum_lot"] * min_lot_multiplier) * model_.lot_active[product, period],
        )
    model.maximum_lot = Constraint(model.P, model.T, rule=lambda model_, product, period: model_.production[product, period] <= production_upper[(product, period)] * model_.lot_active[product, period])

    if min_optional_service_pct > ZERO and snapshot.get("plan_type") != "contract_only" and non_contract:
        total_opt_demand_f = sum(_float(item["demand"]) for item in non_contract.values())
        if total_opt_demand_f > 0:
            model.min_optional_service = Constraint(
                expr=sum(model.non_contract_sales[key] for key in model.NC) >= (_float(min_optional_service_pct) / 100.0) * total_opt_demand_f
            )

    def machine_balance_rule(model_, machine: str, period: int):
        load = sum(
            model_.production[product, period] * _float(operation_times[(product, machine)])
            + (model_.lot_active[product, period] * changeover_f if changeover_f > 0 else 0)
            for product in routed_products[machine]
        )
        if bound_switches:
            load += model_.minimum_switches[machine, period] * _float(changeover_time_per_lot)
        return load == model_.regular_used[machine, period] + model_.overtime_used[machine, period]

    model.machine_balance = Constraint(model.M, model.T, rule=machine_balance_rule)
    model.regular_capacity = Constraint(model.M, model.T, rule=lambda model_, machine, period: model_.regular_used[machine, period] <= _float(effective_capacities[(machine, period)][0]))
    model.overtime_capacity = Constraint(model.M, model.T, rule=lambda model_, machine, period: model_.overtime_used[machine, period] <= _float(effective_capacities[(machine, period)][1]))

    fixed_contract_revenue = sum(contract_revenue.values(), ZERO)
    optional_revenue_expression = sum(model.non_contract_sales[key] * _float(non_contract[key]["price"]) for key in non_contract)
    product_cost_expression = sum(model.production[product, period] * _float(product_data[product]["cost"]) for product in products for period in periods)
    regular_machine_cost_expression = sum(model.regular_used[machine, period] * _float(machine_costs[machine][0]) for machine in machines for period in periods)
    overtime_machine_cost_expression = sum(model.overtime_used[machine, period] * _float(machine_costs[machine][0] * (Decimal("1") + machine_costs[machine][1])) for machine in machines for period in periods)
    holding_cost_expression = sum(model.inventory[product, period] * _float(holding_cost) for product in products for period in periods)
    setup_cost_f = 0.0 if validate_schedule else _float(setup_cost_per_lot)
    setup_cost_expression = sum(model.lot_active[product, period] * setup_cost_f for product in products for period in periods) if setup_cost_f > 0 else 0
    if bound_switches:
        setup_cost_expression = _float(setup_cost_per_lot) * sum(model.minimum_switches.values())
    fixed_maintenance_cost = Decimal(len(machines)) * effective_maint_cost
    fixed_maintenance_cost_f = _float(fixed_maintenance_cost) if fixed_maintenance_cost > ZERO else 0
    stockout_penalty_f = _float(stockout_penalty)
    stockout_penalty_expression = (
        sum((_float(non_contract[key]["demand"]) - model.non_contract_sales[key]) * stockout_penalty_f for key in non_contract)
        if stockout_penalty_f > 0
        else 0
    )

    model.objective = Objective(
        expr=_float(fixed_contract_revenue) + optional_revenue_expression - product_cost_expression - regular_machine_cost_expression - overtime_machine_cost_expression - holding_cost_expression - setup_cost_expression - fixed_maintenance_cost_f - stockout_penalty_expression,
        sense=maximize,
    )

    run.phase = "solving"
    db.commit()
    solver = SolverFactory("highs")
    solver.options["time_limit"] = 120
    solver.options["mip_rel_gap"] = 0.000001
    schedules = []
    schedule_usage = {}
    upper_bound = None
    attempts = (1.0, 0.98, 0.94, 0.88, 0.78, 0.65) if validate_schedule else (1.0,)
    failed_periods = set()
    best_schedule = None
    best_score = float("-inf")
    selected_attempt_index = 0
    selected_load_factor = 1.0
    load_factors_by_period: dict[int, float] = {}
    selected_load_factors_by_period: dict[int, float] = {}
    selected_candidate_status: str | None = None
    total_attempts_run = 0
    extra_attempt_after_success = False
    window = float(MONTH_WINDOW)
    if validate_schedule:
        window = scheduling_window(maintenance_mode, float(effective_downtime_pct))
        snapshot["programming_window_seconds"] = window
        load_limits = {key: min(window, _float(sum(capacity))) for key, capacity in effective_capacities.items()}
        model.window_load = Constraint(model.M, model.T, rule=lambda model_, machine, period:
            model_.regular_used[machine, period] + model_.overtime_used[machine, period] <= load_limits[(machine, period)])
        try:
            if "scheduling_inputs" not in snapshot:
                snapshot["scheduling_inputs"] = load_scheduling_inputs(db, run.dataset_id, data)
                run.input_snapshot = dict(snapshot)
                db.commit()
        except ProductionSchedulingError as error:
            raise OptimizationSolveError(str(error), code="INVALID_SCHEDULING_INPUT") from error
        model.schedule_capacity = ConstraintList()

    for attempt, factor in enumerate(attempts):
        total_attempts_run = attempt + 1
        if attempt:
            run.phase = "resolving_schedule"
            db.commit()
            solver.options["time_limit"] = 20
            for period in sorted(failed_periods):
                period_factor = factor
                if not extra_attempt_after_success:
                    # Cut below the rejected plan's peak utilization so the retry changes the plan.
                    peak_utilization = max(
                        (
                            value(model.regular_used[machine, period] + model.overtime_used[machine, period])
                            / load_limits[(machine, period)]
                            for machine in machines if load_limits[(machine, period)] > 0
                        ),
                        default=1.0,
                    )
                    period_factor = min(factor, peak_utilization * (1 - SCHEDULE_RETRY_LOAD_REDUCTION))
                if period_factor >= load_factors_by_period.get(period, 1.0):
                    continue
                load_factors_by_period[period] = period_factor
                for machine in machines:
                    model.schedule_capacity.add(model.regular_used[machine, period] + model.overtime_used[machine, period]
                                                <= period_factor * load_limits[(machine, period)])
        loaded = True
        try:
            results = solver.solve(model, tee=False)
        except NoFeasibleSolutionError:
            loaded = False
            results = solver.solve(model, tee=False, load_solutions=False)
        termination = results.solver.termination_condition
        has_incumbent = (validate_schedule and loaded and termination in (TerminationCondition.feasible, TerminationCondition.maxTimeLimit)
                         and value(model.objective, exception=False) is not None)
        if termination != TerminationCondition.optimal and not has_incumbent:
            if attempt:
                break
            code = "MODEL_INFEASIBLE" if termination == TerminationCondition.infeasible else "SOLVER_NOT_OPTIMAL"
            raise OptimizationSolveError(f"HiGHS terminó con estado {termination}.", code=code)
        if not validate_schedule:
            selected_candidate_status = str(termination)
            break
        if not attempt:
            bound = results.problem.upper_bound
            if bound is not None and isfinite(bound):
                upper_bound = max(float(bound), value(model.objective))
        run.phase = "validating_schedule"
        db.commit()
        try:
            schedules = evaluate_schedules(snapshot["scheduling_inputs"], {
                period: {product: float(_decimal(value(model.production[product, period]))) for product in products}
                for period in periods
            }, effective_capacities, machine_costs, changeover=float(changeover_time_per_lot),
                setup_cost=float(setup_cost_per_lot), maintenance_mode=maintenance_mode,
                downtime_pct=float(effective_downtime_pct))
        except ProductionSchedulingError as error:
            raise OptimizationSolveError(str(error), code="SCHEDULE_ENGINE_ERROR") from error
        failed_periods = {month["period"] for month in schedules if month.get("failed")}
        if failed_periods:
            if extra_attempt_after_success:
                break
            continue

        score = (value(model.objective) + value(regular_machine_cost_expression) + value(overtime_machine_cost_expression)
                 + value(setup_cost_expression) - sum(month["cost"] for month in schedules))
        if score > best_score:
            best_score = score
            selected_attempt_index = attempt
            selected_load_factor = factor
            selected_load_factors_by_period = load_factors_by_period.copy()
            selected_candidate_status = str(termination)
            best_schedule = (schedules, [(variable, value(variable)) for variable in model.component_data_objects(Var, active=True)])
        if extra_attempt_after_success or (upper_bound is not None and upper_bound - best_score <= 0.005):
            break
        # Try one alternative with more headroom in months where overtime or changeovers affect the objective.
        failed_periods = {month["period"] for month in schedules if month["setupCost"] or
                          any(usage["overtime"] > 0 for usage in month["usage"].values())}
        if not failed_periods:
            break
        extra_attempt_after_success = True

    if validate_schedule and best_schedule is None:
        months = ", ".join(str(period) for period in sorted(failed_periods))
        raise OptimizationSolveError(
            f"La búsqueda no encontró una secuencia dentro de la ventana operativa para los meses {months}. "
            "Revisa las rutas, los lotes y la disponibilidad. El resultado todavía no demuestra inviabilidad.",
            code="SCHEDULE_NOT_FOUND",
        )
    if best_schedule is not None:
        schedules, solution = best_schedule
        for variable, solved_value in solution:
            variable.set_value(solved_value, skip_validation=True)
        model.schedule_capacity.deactivate()
        schedule_usage = {month["period"]: month["usage"] for month in schedules}

    # Check the solved equations and variable bounds before persisting a result.
    residuals, normalized_residuals = solution_residuals(model)
    max_violation = max(residuals.values(), default=0.0)
    if max_violation > 0.001 or max(normalized_residuals.values(), default=0.0) > 1:
        raise OptimizationSolveError(f"La solución incumple una restricción: residuo máximo {max_violation}.", code="INVALID_SOLUTION")

    # Capture the exact aggregated MILP values of the selected candidate before building effective DES totals.
    agg_regular_machine_cost = _decimal(value(regular_machine_cost_expression))
    agg_overtime_machine_cost = _decimal(value(overtime_machine_cost_expression))
    agg_machine_cost = agg_regular_machine_cost + agg_overtime_machine_cost
    agg_setup_cost = _decimal(value(setup_cost_expression))
    agg_objective_za = _decimal(value(model.objective))

    db.execute(delete(OptimizationMarketSale).where(OptimizationMarketSale.run_id == run.id))
    db.execute(delete(OptimizationMachinePlan).where(OptimizationMachinePlan.run_id == run.id))
    db.execute(delete(OptimizationProductPlan).where(OptimizationProductPlan.run_id == run.id))

    product_plan_rows: list[OptimizationProductPlan] = []
    market_sale_rows: list[OptimizationMarketSale] = []
    machine_plan_rows: list[OptimizationMachinePlan] = []
    total_production = ZERO
    total_contract_demand = sum(contract_demand.values(), ZERO)
    total_optional_demand = sum((item["demand"] for item in non_contract.values()), ZERO)
    total_optional_sales = ZERO
    total_optional_revenue = ZERO
    total_product_cost = ZERO
    total_holding_cost = ZERO
    total_regular_machine_cost = ZERO
    total_overtime_machine_cost = ZERO
    max_machine_utilization = ZERO

    for key, item in non_contract.items():
        accepted = _decimal(value(model.non_contract_sales[key]))
        revenue = _decimal(accepted * item["price"])
        total_optional_sales += accepted
        total_optional_revenue += revenue
        market_sale_rows.append(
            OptimizationMarketSale(
                run_id=run.id,
                product_code=key[0],
                market_code=key[1],
                period=key[2],
                available_demand=item["demand"],
                accepted_sales=accepted,
                unit_price=item["price"],
                revenue=revenue,
            )
        )

    market_sales_lookup = {(row.product_code, row.period): ZERO for row in market_sale_rows}
    market_revenue_lookup = {(row.product_code, row.period): ZERO for row in market_sale_rows}
    for row in market_sale_rows:
        market_sales_lookup[(row.product_code, row.period)] = market_sales_lookup.get((row.product_code, row.period), ZERO) + row.accepted_sales
        market_revenue_lookup[(row.product_code, row.period)] = market_revenue_lookup.get((row.product_code, row.period), ZERO) + row.revenue

    for product in products:
        for period in periods:
            production = _decimal(value(model.production[product, period]))
            inventory = _decimal(value(model.inventory[product, period]))
            product_cost = _decimal(production * product_data[product]["cost"])
            inventory_cost = _decimal(inventory * holding_cost)
            total_production += production
            total_product_cost += product_cost
            total_holding_cost += inventory_cost
            product_plan_rows.append(
                OptimizationProductPlan(
                    run_id=run.id,
                    product_code=product,
                    period=period,
                    production=production,
                    contract_demand=contract_demand.get((product, period), ZERO),
                    non_contract_sales=market_sales_lookup.get((product, period), ZERO),
                    ending_inventory=inventory,
                    contract_revenue=contract_revenue.get((product, period), ZERO),
                    non_contract_revenue=market_revenue_lookup.get((product, period), ZERO),
                    product_cost=product_cost,
                    holding_cost=inventory_cost,
                )
            )

    machine_workload = []
    production_activations = {(p, t): int(round(value(model.lot_active[p, t]))) for p in products for t in periods}
    for machine in machines:
        regular_rate, incremental_rate = machine_costs[machine]
        for period in periods:
            regular_capacity, overtime_capacity = effective_capacities[(machine, period)]
            if validate_schedule:
                usage = schedule_usage[period].get(machine, {})
                regular_used = _decimal(usage.get("regular", 0))
                overtime_used = _decimal(usage.get("overtime", 0))
            else:
                regular_used = _decimal(value(model.regular_used[machine, period]))
                overtime_used = _decimal(value(model.overtime_used[machine, period]))
            processing = sum((_decimal(value(model.production[p, period])) * operation_times[(p, machine)]
                              for p in routed_products[machine]), ZERO)
            setup_time = (_decimal(usage.get("changeover", 0)) if validate_schedule else
                          changeover_time_per_lot * sum(production_activations[p, period] for p in routed_products[machine]))
            if abs(regular_used + overtime_used - processing - setup_time) > Decimal("0.001"):
                raise OptimizationSolveError("La carga guardada no cuadra con proceso y cambios de formato.", code="INVALID_WORKLOAD")
            machine_workload.append({"machine_code": machine, "period": period, "processing_seconds": str(_decimal(processing)),
                                     "setup_seconds": str(_decimal(setup_time))})
            combined_capacity = regular_capacity + overtime_capacity
            utilization = _decimal((regular_used + overtime_used) / combined_capacity * Decimal("100")) if combined_capacity else ZERO
            regular_cost = _decimal(regular_used * regular_rate)
            overtime_cost = _decimal(overtime_used * regular_rate * (Decimal("1") + incremental_rate))
            total_regular_machine_cost += regular_cost
            total_overtime_machine_cost += overtime_cost
            max_machine_utilization = max(max_machine_utilization, utilization)
            machine_plan_rows.append(
                OptimizationMachinePlan(
                    run_id=run.id,
                    machine_code=machine,
                    period=period,
                    regular_capacity=regular_capacity,
                    overtime_capacity=overtime_capacity,
                    regular_used=regular_used,
                    overtime_used=overtime_used,
                    utilization_pct=utilization,
                    machine_cost=regular_cost + overtime_cost,
                )
            )

    raw_active_lots = sum(production_activations.values())
    active_lots_count = (
        raw_active_lots
        if (setup_cost_per_lot > ZERO or changeover_time_per_lot > ZERO)
        else sum(1 for row in product_plan_rows if row.production > ZERO)
    )
    fixed_maint_dec = _decimal(fixed_maintenance_cost)
    repair_cost_dec = ZERO
    maintenance_events_count = 0
    total_setup_cost = _decimal(Decimal(raw_active_lots) * setup_cost_per_lot)
    if validate_schedule:
        total_setup_cost = _decimal(sum(month["setupCost"] for month in schedules))
        repair_cost_dec = _decimal(sum(month["repairCost"] for month in schedules))
        maintenance_events_count = int(sum(int(month.get("breakdowns", 0)) for month in schedules))
    total_maintenance_cost = _decimal(fixed_maint_dec + repair_cost_dec)
    total_stockout_penalty_cost = _decimal(
        sum((row.available_demand - row.accepted_sales) * stockout_penalty for row in market_sale_rows)
    )
    unmet_optional_demand = total_optional_demand - total_optional_sales
    stockout_revenue_loss = sum((row.available_demand - row.accepted_sales) * row.unit_price for row in market_sale_rows)
    stockout_opportunity_cost = sum(
        (row.available_demand - row.accepted_sales) * max(ZERO, row.unit_price - product_data[row.product_code]["cost"])
        for row in market_sale_rows
    )

    next_period_map = {periods[idx]: periods[idx + 1] if idx + 1 < len(periods) else None for idx in range(len(periods))}
    nc_demand_by_pp: dict[tuple[str, int], Decimal] = defaultdict(lambda: ZERO)
    for key, item in non_contract.items():
        nc_demand_by_pp[(key[0], key[2])] += item["demand"]
    overstock_units = ZERO
    for row in product_plan_rows:
        nxt = next_period_map[row.period]
        next_demand = (contract_demand.get((row.product_code, nxt), ZERO) + nc_demand_by_pp[(row.product_code, nxt)]) if nxt is not None else ZERO
        ceiling = Decimal("1.5") * next_demand
        if row.ending_inventory > ceiling:
            overstock_units += row.ending_inventory - ceiling
    overstock_carrying_cost = overstock_units * holding_cost

    total_contract_revenue = sum(contract_revenue.values(), ZERO)
    total_revenue = total_contract_revenue + total_optional_revenue
    agg_total_cost = (
        total_product_cost
        + agg_machine_cost
        + total_holding_cost
        + agg_setup_cost
        + fixed_maint_dec
    )
    aggregate_margin_ma = _decimal(total_revenue - agg_total_cost)
    aggregate_objective_za = _decimal(aggregate_margin_ma - total_stockout_penalty_cost)
    if abs(aggregate_objective_za - agg_objective_za) > Decimal("0.01"):
        aggregate_objective_za = agg_objective_za

    total_cost = (
        total_product_cost
        + total_regular_machine_cost
        + total_overtime_machine_cost
        + total_holding_cost
        + total_setup_cost
        + total_maintenance_cost
    )
    modeled_margin = total_revenue - total_cost
    effective_objective_zef = _decimal(modeled_margin - total_stockout_penalty_cost)
    seq_machine_cost = total_regular_machine_cost + total_overtime_machine_cost
    machine_cost_delta = _decimal(seq_machine_cost - agg_machine_cost)
    setup_cost_delta = _decimal(total_setup_cost - agg_setup_cost)
    za_minus_zef = _decimal(aggregate_objective_za - effective_objective_zef)
    bridge_residual = _decimal(za_minus_zef - (machine_cost_delta + setup_cost_delta + repair_cost_dec))
    service_rate = total_optional_sales / total_optional_demand * Decimal("100") if total_optional_demand else ZERO

    run.status = "succeeded"
    run.phase = "completed"
    run.solver_version = highspy.Highs().version()
    run.solver_status = str(selected_candidate_status or termination)
    run.objective_value = effective_objective_zef if validate_schedule else agg_objective_za
    run.result_summary = {
        "currency": "USD",
        "plan_type": snapshot.get("plan_type", "optimized"),
        "optimization_mode": optimization_mode,
        "engine_fingerprint": snapshot.get("engine_fingerprint"),
        "reference_for_run_id": snapshot.get("reference_for_run_id"),
        "experiment_source_run_id": snapshot.get("experiment_source_run_id"),
        "max_constraint_violation": max_violation,
        "validation_tolerance": 0.001,
        "total_revenue": _float(_decimal(total_revenue)),
        "contract_revenue": _float(_decimal(total_contract_revenue)),
        "non_contract_revenue": _float(_decimal(total_optional_revenue)),
        "total_cost": _float(_decimal(total_cost)),
        "product_cost": _float(_decimal(total_product_cost)),
        "regular_machine_cost": _float(_decimal(total_regular_machine_cost)),
        "overtime_machine_cost": _float(_decimal(total_overtime_machine_cost)),
        "holding_cost": _float(_decimal(total_holding_cost)),
        "modeled_margin": _float(_decimal(modeled_margin)),
        "aggregate_margin_ma": _float(aggregate_margin_ma),
        "aggregate_objective_za": _float(aggregate_objective_za),
        "effective_margin_mseq": _float(_decimal(modeled_margin)),
        "effective_objective_zef": float(run.objective_value),
        "optional_penalty_pn": _float(total_stockout_penalty_cost),
        "total_production": _float(_decimal(total_production)),
        "contract_demand_fulfilled": _float(_decimal(total_contract_demand)),
        "non_contract_demand_available": _float(_decimal(total_optional_demand)),
        "non_contract_sales_accepted": _float(_decimal(total_optional_sales)),
        "non_contract_service_rate_pct": _float(_decimal(service_rate)),
        "max_machine_utilization_pct": _float(_decimal(max_machine_utilization)),
        "contract_fulfillment_pct": 100.0,
        "objective_mode": objective_mode,
        "objective_value": float(run.objective_value),
        "maintenance_mode": maintenance_mode,
        "downtime_pct_applied": _float(_decimal(effective_downtime_pct)),
        "active_lots_count": active_lots_count,
        "setup_cost": _float(total_setup_cost),
        "maintenance_cost": _float(total_maintenance_cost),
        "maintenance_fixed_cost": _float(fixed_maint_dec),
        "maintenance_repair_cost": _float(repair_cost_dec),
        "maintenance_events_count": maintenance_events_count,
        "maintenance_policy_ledger": {
            "mode": maintenance_mode,
            "fixed_cost_origin": maint_fixed_origin,
            "fixed_cost_per_machine_applied": _float(_decimal(effective_maint_cost)),
            "fixed_cost_total_usd": _float(fixed_maint_dec),
            "repair_events_simulated": maintenance_events_count,
            "repair_cost_total_usd": _float(repair_cost_dec),
            "total_maintenance_cost_usd": _float(total_maintenance_cost),
            "exclusion_note": (
                "En modo integrado correctivo no se cobra programa preventivo fijo por máquina (0 USD); "
                "solo se contabilizan las reparaciones por falla simuladas en la secuencia, evitando doble cobro."
                if (validate_schedule and maintenance_mode == "corrective" and raw_maint_cost == ZERO)
                else (
                    "Modo integrado con programa fijo del horizonte más reparaciones residuales por evento simulado."
                    if validate_schedule and maintenance_mode in ("preventive", "predictive")
                    else "Modo agregado legacy sin simulación de eventos discretos de reparación."
                )
            ),
        },
        "economic_bridge": {
            "candidate_attempt": selected_attempt_index + 1,
            "candidate_load_factor": selected_load_factor,
            "aggregate_margin_ma": _float(aggregate_margin_ma),
            "aggregate_objective_za": _float(aggregate_objective_za),
            "effective_margin_mseq": _float(_decimal(modeled_margin)),
            "effective_objective_zef": float(run.objective_value),
            "optional_penalty_pn": _float(total_stockout_penalty_cost),
            "za_minus_zef": _float(za_minus_zef),
            "machine_cost_aggregate": _float(agg_machine_cost),
            "machine_cost_sequence": _float(_decimal(seq_machine_cost)),
            "machine_cost_delta": _float(machine_cost_delta),
            "setup_cost_aggregate": _float(agg_setup_cost),
            "setup_cost_sequence": _float(total_setup_cost),
            "setup_cost_delta": _float(setup_cost_delta),
            "maintenance_fixed_cost": _float(fixed_maint_dec),
            "repair_cost_sequence": _float(repair_cost_dec),
            "bridge_residual": _float(bridge_residual),
        },
        "stockout_penalty_cost": _float(total_stockout_penalty_cost),
        "unmet_optional_demand": _float(_decimal(unmet_optional_demand)),
        "stockout_revenue_loss": _float(_decimal(stockout_revenue_loss)),
        "stockout_opportunity_cost": _float(_decimal(stockout_opportunity_cost)),
        "overstock_units": _float(_decimal(overstock_units)),
        "overstock_carrying_cost": _float(_decimal(overstock_carrying_cost)),
    }
    snapshot["production_activations"] = [
        {"product_code": p, "period": t, "active": active} for (p, t), active in production_activations.items()
    ]
    snapshot["machine_workload"] = machine_workload
    snapshot["solver_residuals"] = {"absolute_by_family": residuals, "normalized_by_family": normalized_residuals}
    try:
        snapshot["lp_sensitivity"] = analyze_relaxation(model, integrated=validate_schedule)
    except OptimizationSolveError as error:
        snapshot["lp_sensitivity"] = {"error": str(error)}
    run.input_snapshot = snapshot
    if validate_schedule:
        valid_relaxation = all(inc >= ZERO for _, inc in machine_costs.values())
        difference = (upper_bound - float(run.objective_value)) if (upper_bound is not None and valid_relaxation) else None
        gap = max(0.0, difference) if difference is not None and difference >= -0.005 else None
        certified = gap is not None and gap <= 0.005
        run.solver_status = "schedule_optimal" if certified else "schedule_feasible"
        sched_inputs = snapshot.get("scheduling_inputs") or {}
        certificate_reason = (
            "Óptimo certificado para el modelo académico definido: la secuencia verificada alcanza la cota superior base (sin cortes exploratorios) dentro de la tolerancia de 0.005 USD."
            if certified
            else (
                f"Secuencia factible obtenida mediante búsqueda acotada (intento seleccionado #{selected_attempt_index + 1} de {total_attempts_run}, brecha frente a cota base: {gap:.4f} USD). No demuestra optimalidad global fuera del espacio explorado."
                if gap is not None
                else "Secuencia factible verificada dentro de la ventana de programación; sin cota superior certificable disponible."
            )
        )
        run.result_summary = {
            **run.result_summary,
            "schedule_optimality_proven": certified,
            "schedule_upper_bound": upper_bound,
            "schedule_gap_usd": gap,
            "schedule_attempts": total_attempts_run,
            "selected_attempt": selected_attempt_index + 1,
            "selected_load_factor": selected_load_factor,
            "schedule_certificate": {
                "status": run.solver_status,
                "optimality_certified_for_model": certified,
                "base_upper_bound": upper_bound,
                "effective_objective_zef": float(run.objective_value),
                "aggregate_candidate_objective_za": _float(aggregate_objective_za),
                "gap_usd": gap,
                "tolerance_usd": 0.005,
                "selected_attempt": selected_attempt_index + 1,
                "total_attempts_evaluated": total_attempts_run,
                "selected_load_factor": selected_load_factor,
                "applied_load_factors_by_period": {
                    str(period): factor for period, factor in selected_load_factors_by_period.items()
                },
                "candidate_solver_status": selected_candidate_status,
                "programming_window_seconds": window,
                "search_method": "permutations_le4_or_rotations_x_batch_factors_x_campaign_or_distributed",
                "search_limits": {
                    "max_lots": sched_inputs.get("maxLots", 40),
                    "batch_factors": [1, 0.5, 2, 4],
                    "exploratory_load_factors": list(attempts),
                    "retry_load_reduction": SCHEDULE_RETRY_LOAD_REDUCTION,
                },
                "status_reason": certificate_reason,
            },
        }
        run.input_snapshot = {**snapshot, "production_schedule": [
            {"period": month["period"], "horizon": month["horizon"], "completion": month["completion"],
             "config": month["config"], "setup_cost": month["setupCost"],
             "repair_cost": month.get("repairCost", 0), "breakdowns": month.get("breakdowns", 0),
             "changeovers": month.get("changeovers", 0)}
            for month in schedules
        ]}
    run.finished_at = datetime.now(timezone.utc)
    db.add_all(product_plan_rows)
    db.add_all(machine_plan_rows)
    db.add_all(market_sale_rows)
    db.commit()
    completed = get_optimization_run(db, run.id)
    assert completed is not None
    return completed


def mark_optimization_failed(db: Session, run_id: UUID, error: Exception) -> None:
    run = db.get(OptimizationRun, run_id)
    if run is None or run.status == "succeeded":
        return
    run.status = "failed"
    run.phase = "failed"
    run.finished_at = datetime.now(timezone.utc)
    run.error_code = getattr(error, "code", "OPTIMIZATION_FAILED")
    run.error_message = str(error)[:1000]
    db.commit()
