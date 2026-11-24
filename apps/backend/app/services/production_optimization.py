from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json

import pyomo
from typing import Any
from uuid import UUID

import highspy
from pyomo.environ import Binary, ConcreteModel, Constraint, NonNegativeReals, Objective, Set, SolverFactory, Var, maximize, value
from pyomo.opt import TerminationCondition
from pyomo.contrib.solver.common.util import NoFeasibleSolutionError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.models import domain
from app.models.etl import Dataset, DatasetImport
from app.models.optimization import OptimizationMachinePlan, OptimizationMarketSale, OptimizationProductPlan, OptimizationRun
from app.services.datasets import get_active_dataset
from app.services.operational_assumptions import MAINTENANCE_PROFILES
from app.services.project_units import get_project_units


ZERO = Decimal("0")
OUTPUT_QUANTUM = Decimal("0.00000001")
MAINTENANCE_MODE_DEFAULTS: dict[str, tuple[Decimal, Decimal]] = {
    mode: (profile["downtime_pct"], profile["cost_per_machine"])
    for mode, profile in MAINTENANCE_PROFILES.items()
}


class OptimizationInputError(ValueError):
    pass


class OptimizationSolveError(RuntimeError):
    def __init__(self, message: str, code: str = "SOLVER_ERROR") -> None:
        super().__init__(message)
        self.code = code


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
            "model_options": {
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


def create_contract_only_reference(db: Session, source_run_id: UUID) -> OptimizationRun:
    source = db.get(OptimizationRun, source_run_id)
    if source is None or source.status != "succeeded":
        raise OptimizationInputError("Selecciona una optimización completada para crear la referencia.")
    snapshot = source.input_snapshot or {}
    if snapshot.get("plan_type") not in ("optimized", "experiment") or not snapshot.get("model_data"):
        raise OptimizationInputError("Esta ejecución no tiene una instantánea completa; vuelve a optimizar antes de comparar.")
    if snapshot.get("model_code_sha256") != _model_code_hash() or source.solver_version != highspy.Highs().version() or snapshot.get("pyomo_version") != pyomo.__version__:
        raise OptimizationInputError("El código del modelo o la versión del solver cambiaron; vuelve a optimizar antes de comparar.")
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


def create_parameter_experiment(db: Session, source_run_id: UUID, factors: dict[str, Decimal]) -> OptimizationRun:
    """Create an independently versioned what-if run from a solved input snapshot."""
    source = db.get(OptimizationRun, source_run_id)
    snapshot = dict(source.input_snapshot or {}) if source else {}
    if not source or source.status != "succeeded" or snapshot.get("plan_type") not in ("optimized", "experiment") or not snapshot.get("model_data"):
        raise OptimizationInputError("Selecciona una optimización completada con instantánea completa.")
    if snapshot.get("model_code_sha256") != _model_code_hash() or source.solver_version != highspy.Highs().version() or snapshot.get("pyomo_version") != pyomo.__version__:
        raise OptimizationInputError("El código del modelo o la versión del solver cambiaron; vuelve a optimizar antes de simular.")
    encoded = snapshot["model_data"]
    digest = sha256(json.dumps(encoded, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if digest != snapshot.get("model_data_sha256"):
        raise OptimizationInputError("La instantánea de entrada no coincide con su huella.")
    expected = {"regular_capacity_factor", "overtime_capacity_factor", "price_factor", "product_cost_factor", "machine_cost_factor", "holding_cost_factor"}
    if set(factors) != expected or any(not factor.is_finite() or factor < 0 or factor > 3 for factor in factors.values()):
        raise OptimizationInputError("Los factores deben estar entre 0 y 3.")
    data = _decode_model_data(encoded)
    data["capacities"] = {key: (regular * factors["regular_capacity_factor"], extra * factors["overtime_capacity_factor"])
                          for key, (regular, extra) in data["capacities"].items()}
    for row in data["product_data"].values():
        row["cost"] *= factors["product_cost_factor"]
    data["machine_costs"] = {key: (cost * factors["machine_cost_factor"], increment)
                             for key, (cost, increment) in data["machine_costs"].items()}
    data["holding_cost"] *= factors["holding_cost_factor"]
    for row in data["non_contract"].values():
        row["price"] *= factors["price_factor"]
    data["contract_revenue"] = {key: revenue * factors["price_factor"] for key, revenue in data["contract_revenue"].items()}
    modified = _encode_model_data(data)
    snapshot.update({"plan_type": "experiment", "experiment_source_run_id": str(source.id),
                     "experiment_factors": {key: str(value) for key, value in factors.items()},
                     "model_data": modified,
                     "model_data_sha256": sha256(json.dumps(modified, sort_keys=True, separators=(",", ":")).encode()).hexdigest()})
    snapshot.pop("reference_for_run_id", None)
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
        if snapshot.get("model_code_sha256") != _model_code_hash():
            raise OptimizationInputError("El código del modelo cambió desde que se guardó la instantánea.")
        actual_hash = sha256(json.dumps(snapshot["model_data"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if actual_hash != snapshot.get("model_data_sha256"):
            raise OptimizationInputError("La instantánea de entrada no coincide con su huella.")
        if snapshot.get("solver_version") != highspy.Highs().version() or snapshot.get("pyomo_version") != pyomo.__version__:
            raise OptimizationInputError("La versión de Pyomo o del solver cambió desde que se guardó la instantánea.")
        data = _decode_model_data(snapshot["model_data"])
    else:
        data = _load_model_data(db, run)
        encoded = _encode_model_data(data)
        snapshot.update({"model_data": encoded,
                         "model_data_sha256": sha256(json.dumps(encoded, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
                         "capacity_policy": "first_period_constant_per_machine",
                         "capacity_reference_period": data["periods"][0],
                         "model_code_sha256": _model_code_hash(), "pyomo_version": pyomo.__version__,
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
        default_dt, default_mc = MAINTENANCE_MODE_DEFAULTS[maintenance_mode]
        effective_downtime_pct = raw_downtime_pct if raw_downtime_pct > ZERO else default_dt
        effective_maint_cost = raw_maint_cost if raw_maint_cost > ZERO else default_mc
    else:
        effective_downtime_pct = raw_downtime_pct
        effective_maint_cost = raw_maint_cost

    if effective_downtime_pct > ZERO:
        capacity_factor = Decimal("1") - (effective_downtime_pct / Decimal("100"))
        effective_capacities = {
            key: (reg * capacity_factor, ovt * capacity_factor)
            for key, (reg, ovt) in capacities.items()
        }
    else:
        effective_capacities = capacities

    changeover_f = _float(changeover_time_per_lot)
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
            for product in products
            if (product, machine) in operation_times
        )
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
    setup_cost_f = _float(setup_cost_per_lot)
    setup_cost_expression = sum(model.lot_active[product, period] * setup_cost_f for product in products for period in periods) if setup_cost_f > 0 else 0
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
    try:
        results = solver.solve(model, tee=False)
    except NoFeasibleSolutionError:
        # HiGHS cannot load a solution when none exists. Re-run without loading
        # to distinguish proven infeasibility from a time limit or other stop.
        results = solver.solve(model, tee=False, load_solutions=False)
    termination = results.solver.termination_condition
    if termination != TerminationCondition.optimal:
        code = "MODEL_INFEASIBLE" if termination == TerminationCondition.infeasible else "SOLVER_NOT_OPTIMAL"
        raise OptimizationSolveError(f"HiGHS terminó con estado {termination}.", code=code)

    # Check the solved equations and variable bounds before persisting a result.
    max_violation = 0.0
    for constraint in model.component_data_objects(Constraint, active=True):
        body = value(constraint.body)
        if constraint.lower is not None:
            max_violation = max(max_violation, value(constraint.lower) - body)
        if constraint.upper is not None:
            max_violation = max(max_violation, body - value(constraint.upper))
    for variable in model.component_data_objects(Var, active=True):
        solution = value(variable)
        if variable.lb is not None:
            max_violation = max(max_violation, variable.lb - solution)
        if variable.ub is not None:
            max_violation = max(max_violation, solution - variable.ub)
        if variable.is_binary() or variable.is_integer():
            max_violation = max(max_violation, abs(solution - round(solution)))
    if max_violation > 0.001:
        raise OptimizationSolveError(f"La solución incumple una restricción: residuo máximo {max_violation}.", code="INVALID_SOLUTION")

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

    for machine in machines:
        regular_rate, incremental_rate = machine_costs[machine]
        for period in periods:
            regular_capacity, overtime_capacity = effective_capacities[(machine, period)]
            regular_used = _decimal(value(model.regular_used[machine, period]))
            overtime_used = _decimal(value(model.overtime_used[machine, period]))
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

    raw_active_lots = sum(int(round(value(model.lot_active[product, period]))) for product in products for period in periods)
    active_lots_count = (
        raw_active_lots
        if (setup_cost_per_lot > ZERO or changeover_time_per_lot > ZERO)
        else sum(1 for row in product_plan_rows if row.production > ZERO)
    )
    total_setup_cost = _decimal(Decimal(raw_active_lots) * setup_cost_per_lot)
    total_maintenance_cost = _decimal(fixed_maintenance_cost)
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
    total_cost = (
        total_product_cost
        + total_regular_machine_cost
        + total_overtime_machine_cost
        + total_holding_cost
        + total_setup_cost
        + total_maintenance_cost
    )
    modeled_margin = total_revenue - total_cost
    service_rate = total_optional_sales / total_optional_demand * Decimal("100") if total_optional_demand else ZERO

    run.status = "succeeded"
    run.phase = "completed"
    run.solver_version = highspy.Highs().version()
    run.solver_status = str(termination)
    run.objective_value = _decimal(value(model.objective))
    run.result_summary = {
        "currency": "USD",
        "plan_type": snapshot.get("plan_type", "optimized"),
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
        "total_production": _float(_decimal(total_production)),
        "contract_demand_fulfilled": _float(_decimal(total_contract_demand)),
        "non_contract_demand_available": _float(_decimal(total_optional_demand)),
        "non_contract_sales_accepted": _float(_decimal(total_optional_sales)),
        "non_contract_service_rate_pct": _float(_decimal(service_rate)),
        "max_machine_utilization_pct": _float(_decimal(max_machine_utilization)),
        "contract_fulfillment_pct": 100.0,
        "objective_mode": objective_mode,
        "maintenance_mode": maintenance_mode,
        "downtime_pct_applied": _float(_decimal(effective_downtime_pct)),
        "active_lots_count": active_lots_count,
        "setup_cost": _float(total_setup_cost),
        "maintenance_cost": _float(total_maintenance_cost),
        "stockout_penalty_cost": _float(total_stockout_penalty_cost),
        "unmet_optional_demand": _float(_decimal(unmet_optional_demand)),
        "stockout_revenue_loss": _float(_decimal(stockout_revenue_loss)),
        "stockout_opportunity_cost": _float(_decimal(stockout_opportunity_cost)),
        "overstock_units": _float(_decimal(overstock_units)),
        "overstock_carrying_cost": _float(_decimal(overstock_carrying_cost)),
    }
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
