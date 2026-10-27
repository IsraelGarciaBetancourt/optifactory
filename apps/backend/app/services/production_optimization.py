from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

import highspy
from pyomo.environ import Binary, ConcreteModel, Constraint, NonNegativeReals, Objective, Set, SolverFactory, Var, maximize, value
from pyomo.opt import TerminationCondition
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.models import domain
from app.models.etl import Dataset, DatasetImport
from app.models.optimization import OptimizationMachinePlan, OptimizationMarketSale, OptimizationProductPlan, OptimizationRun
from app.services.datasets import get_active_dataset


ZERO = Decimal("0")
OUTPUT_QUANTUM = Decimal("0.00000001")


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
            "machine_cost_rule": "El costo de máquina se aplica al uso regular; el costo incremental es un recargo relativo para horas extra.",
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
            "scenario": scenario,
            "contract_code": contract_code,
            "flexibility": str(flexibility),
            "currency": "USD",
            "objective": "maximize_total_modeled_margin",
            "contract_demand": "mandatory",
            "non_contract_demand": "optional",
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

    data = _load_model_data(db, run)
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

    production_upper: dict[tuple[str, int], float] = {}
    for product in products:
        required_machines = [machine for machine in machines if (product, machine) in operation_times]
        for period in periods:
            production_upper[(product, period)] = min(
                _float(capacities[(machine, period)][0] + capacities[(machine, period)][1])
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
    model.minimum_lot = Constraint(model.P, model.T, rule=lambda model_, product, period: model_.production[product, period] >= _float(product_data[product]["minimum_lot"]) * model_.lot_active[product, period])
    model.maximum_lot = Constraint(model.P, model.T, rule=lambda model_, product, period: model_.production[product, period] <= production_upper[(product, period)] * model_.lot_active[product, period])

    def machine_balance_rule(model_, machine: str, period: int):
        load = sum(
            model_.production[product, period] * _float(operation_times[(product, machine)])
            for product in products
            if (product, machine) in operation_times
        )
        return load == model_.regular_used[machine, period] + model_.overtime_used[machine, period]

    model.machine_balance = Constraint(model.M, model.T, rule=machine_balance_rule)
    model.regular_capacity = Constraint(model.M, model.T, rule=lambda model_, machine, period: model_.regular_used[machine, period] <= _float(capacities[(machine, period)][0]))
    model.overtime_capacity = Constraint(model.M, model.T, rule=lambda model_, machine, period: model_.overtime_used[machine, period] <= _float(capacities[(machine, period)][1]))

    fixed_contract_revenue = sum(contract_revenue.values(), ZERO)
    optional_revenue_expression = sum(model.non_contract_sales[key] * _float(non_contract[key]["price"]) for key in non_contract)
    product_cost_expression = sum(model.production[product, period] * _float(product_data[product]["cost"]) for product in products for period in periods)
    regular_machine_cost_expression = sum(model.regular_used[machine, period] * _float(machine_costs[machine][0]) for machine in machines for period in periods)
    overtime_machine_cost_expression = sum(model.overtime_used[machine, period] * _float(machine_costs[machine][0] * (Decimal("1") + machine_costs[machine][1])) for machine in machines for period in periods)
    holding_cost_expression = sum(model.inventory[product, period] * _float(holding_cost) for product in products for period in periods)
    model.objective = Objective(
        expr=_float(fixed_contract_revenue) + optional_revenue_expression - product_cost_expression - regular_machine_cost_expression - overtime_machine_cost_expression - holding_cost_expression,
        sense=maximize,
    )

    run.phase = "solving"
    db.commit()
    solver = SolverFactory("highs")
    solver.options["time_limit"] = 120
    solver.options["mip_rel_gap"] = 0.000001
    results = solver.solve(model, tee=False)
    termination = results.solver.termination_condition
    if termination != TerminationCondition.optimal:
        code = "MODEL_INFEASIBLE" if termination == TerminationCondition.infeasible else "SOLVER_NOT_OPTIMAL"
        raise OptimizationSolveError(f"HiGHS terminó con estado {termination}.", code=code)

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
            regular_capacity, overtime_capacity = capacities[(machine, period)]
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

    total_contract_revenue = sum(contract_revenue.values(), ZERO)
    total_revenue = total_contract_revenue + total_optional_revenue
    total_cost = total_product_cost + total_regular_machine_cost + total_overtime_machine_cost + total_holding_cost
    modeled_margin = total_revenue - total_cost
    service_rate = total_optional_sales / total_optional_demand * Decimal("100") if total_optional_demand else ZERO

    run.status = "succeeded"
    run.phase = "completed"
    run.solver_version = highspy.Highs().version()
    run.solver_status = str(termination)
    run.objective_value = _decimal(value(model.objective))
    run.result_summary = {
        "currency": "USD",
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
