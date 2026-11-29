"""Two-stage stochastic MILP, EVPI/VSS, classical decision criteria, and Monte Carlo stress analysis."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json
import math
import random
from typing import Any

import highspy
import pyomo
from pyomo.environ import Binary, ConcreteModel, Constraint, NonNegativeReals, Objective, Set, Var, maximize, value
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import domain
from app.services.datasets import get_active_dataset
from app.services.operational_assumptions import MAINTENANCE_PROFILES
from app.services.production_optimization import OptimizationInputError, ZERO
from app.services.production_scheduling import compute_engine_fingerprint
from app.services.solver_diagnostics import solve_with_diagnostics


def _f(val: Decimal | int | float) -> float:
    return float(val)


def _r(val: float | Decimal, digits: int = 2) -> float:
    return round(float(val), digits)


def _contract_unit_price(demand, revenue, key) -> float:
    quantity = demand.get(key, ZERO)
    return _f(revenue.get(key, ZERO) / quantity) if quantity > ZERO else 0.0


def _snapshot_value(item):
    if isinstance(item, dict):
        return {json.dumps(key, ensure_ascii=False) if isinstance(key, tuple) else str(key): _snapshot_value(value_)
                for key, value_ in item.items()}
    if isinstance(item, (list, tuple)):
        return [_snapshot_value(value_) for value_ in item]
    return str(item) if isinstance(item, Decimal) else item


def _load_stochastic_dataset(
    db: Session,
    contract_code: str | None,
    flexibility: Decimal | None,
) -> dict[str, Any]:
    dataset, dataset_import = get_active_dataset(db)
    dataset_id = dataset.id

    scenarios_rows = db.execute(
        select(
            domain.scenarios.c.scenario,
            domain.scenarios.c.source_probability,
            domain.scenarios.c.normalized_probability,
        )
        .where(domain.scenarios.c.dataset_id == dataset_id)
        .order_by(domain.scenarios.c.scenario)
    ).mappings().all()
    if not scenarios_rows:
        raise OptimizationInputError("El dataset activo no contiene escenarios para el análisis estocástico.")

    terms_rows = db.execute(
        select(
            domain.contract_discounts.c.contract_code,
            domain.contract_discounts.c.customer_code,
            domain.contract_discounts.c.flexibility,
            domain.contract_discounts.c.discount,
        )
        .where(domain.contract_discounts.c.dataset_id == dataset_id)
        .order_by(domain.contract_discounts.c.contract_code, domain.contract_discounts.c.flexibility)
    ).mappings().all()
    if not terms_rows:
        raise OptimizationInputError("El dataset activo no contiene términos contractuales.")

    if contract_code is None or flexibility is None:
        chosen_contract = str(terms_rows[0]["contract_code"])
        chosen_flexibility = Decimal(terms_rows[0]["flexibility"])
    else:
        chosen_contract = contract_code
        chosen_flexibility = flexibility

    discounts = {
        row["customer_code"]: Decimal(row["discount"])
        for row in terms_rows
        if row["contract_code"] == chosen_contract and Decimal(row["flexibility"]) == chosen_flexibility
    }
    if not discounts:
        raise OptimizationInputError("La condición contractual seleccionada no existe en el dataset activo.")

    products = list(db.scalars(select(domain.products.c.product_code).where(domain.products.c.dataset_id == dataset_id).order_by(domain.products.c.product_code)))
    machines = list(db.scalars(select(domain.machines.c.machine_code).where(domain.machines.c.dataset_id == dataset_id).order_by(domain.machines.c.machine_code)))
    periods = list(db.scalars(select(domain.periods.c.period).where(domain.periods.c.dataset_id == dataset_id).order_by(domain.periods.c.period)))
    if not products or not machines or not periods:
        raise OptimizationInputError("El dataset no contiene productos, máquinas y periodos suficientes.")

    product_rows = db.execute(
        select(
            domain.product_lot_costs.c.product_code,
            domain.product_lot_costs.c.minimum_lot_size,
            domain.product_lot_costs.c.cost,
            domain.product_lot_costs.c.initial_end_stock,
        ).where(domain.product_lot_costs.c.dataset_id == dataset_id)
    ).all()
    product_data = {
        r.product_code: {"minimum_lot": r.minimum_lot_size, "cost": r.cost, "initial_stock": r.initial_end_stock}
        for r in product_rows
    }

    cap_rows = db.execute(
        select(
            domain.machine_capacities.c.machine_code,
            domain.machine_capacities.c.period,
            domain.machine_capacities.c.regular_time,
            domain.machine_capacities.c.overtime,
        ).where(domain.machine_capacities.c.dataset_id == dataset_id)
    ).all()
    raw_caps = {(r.machine_code, r.period): (r.regular_time, r.overtime) for r in cap_rows}
    first_period = periods[0]
    capacities = {(m, t): raw_caps[(m, first_period)] for m in machines for t in periods}

    op_rows = db.execute(
        select(domain.operation_times.c.product_code, domain.operation_times.c.machine_code, domain.operation_times.c.production_time)
        .where(domain.operation_times.c.dataset_id == dataset_id)
    ).all()
    operation_times = {(r.product_code, r.machine_code): r.production_time for r in op_rows if r.production_time > 0}

    mc_rows = db.execute(
        select(domain.overtime_costs.c.machine_code, domain.overtime_costs.c.cost, domain.overtime_costs.c.incremental_cost)
        .where(domain.overtime_costs.c.dataset_id == dataset_id)
    ).all()
    machine_costs = {r.machine_code: (r.cost, r.incremental_cost) for r in mc_rows}

    holding_cost = db.scalar(select(domain.holding_costs.c.holding_cost).where(domain.holding_costs.c.dataset_id == dataset_id)) or ZERO

    nc_rows = db.execute(
        select(
            domain.non_contract_demands.c.scenario,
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
        .where(domain.non_contract_demands.c.dataset_id == dataset_id)
    ).all()

    non_contract_by_scen: dict[int, dict[tuple[str, str, int], dict[str, Decimal]]] = defaultdict(dict)
    for r in nc_rows:
        non_contract_by_scen[r.scenario][(r.product_code, r.market_code, r.period)] = {
            "demand": r.demand,
            "price": r.sales_price,
        }

    c_rows = db.execute(
        select(
            domain.contract_demands.c.scenario,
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
        .where(domain.contract_demands.c.dataset_id == dataset_id)
    ).all()

    contract_demand_by_scen: dict[int, dict[tuple[str, int], Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    contract_revenue_by_scen: dict[int, dict[tuple[str, int], Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    for r in c_rows:
        if r.customer_code not in discounts:
            raise OptimizationInputError(f"Falta descuento para el cliente contractual {r.customer_code}.")
        eff_price = r.base_sales_price * (Decimal("1") - discounts[r.customer_code])
        contract_demand_by_scen[r.scenario][(r.product_code, r.period)] += r.demand
        contract_revenue_by_scen[r.scenario][(r.product_code, r.period)] += r.demand * eff_price

    # Normalize probabilities defensively
    scenarios = []
    prob_sum = sum(float(r["normalized_probability"]) for r in scenarios_rows)
    for r in scenarios_rows:
        p_norm = float(r["normalized_probability"]) / prob_sum if prob_sum > 0 else 1.0 / len(scenarios_rows)
        scenarios.append({
            "scenario": int(r["scenario"]),
            "source_probability": float(r["source_probability"]),
            "normalized_probability": p_norm,
        })

    return {
        "dataset": {"id": str(dataset.id), "original_filename": dataset_import.original_filename,
                    "version": dataset.version, "source_sha256": dataset_import.sha256},
        "contract_code": chosen_contract,
        "flexibility": chosen_flexibility,
        "scenarios": scenarios,
        "products": products,
        "machines": machines,
        "periods": periods,
        "product_data": product_data,
        "capacities": capacities,
        "operation_times": operation_times,
        "machine_costs": machine_costs,
        "holding_cost": holding_cost,
        "non_contract_by_scen": dict(non_contract_by_scen),
        "contract_demand_by_scen": {s: dict(d) for s, d in contract_demand_by_scen.items()},
        "contract_revenue_by_scen": {s: dict(d) for s, d in contract_revenue_by_scen.items()},
    }


def _solve_deterministic(
    base: dict[str, Any],
    c_dem: dict[tuple[str, int], Decimal],
    c_rev: dict[tuple[str, int], Decimal],
    nc_dict: dict[tuple[str, str, int], dict[str, Decimal]],
    shortage_pen_f: float,
    *,
    contract_only: bool = False,
) -> dict[str, Any]:
    products: list[str] = base["products"]
    machines: list[str] = base["machines"]
    periods: list[int] = base["periods"]
    operation_times: dict[tuple[str, str], Decimal] = base["operation_times"]
    capacities: dict[tuple[str, int], tuple[Decimal, Decimal]] = base["capacities"]
    product_data: dict[str, dict[str, Decimal]] = base["product_data"]
    machine_costs: dict[str, tuple[Decimal, Decimal]] = base["machine_costs"]
    holding_cost: Decimal = base["holding_cost"]

    prev_period = {periods[i]: periods[i - 1] if i > 0 else None for i in range(len(periods))}
    nc_by_pp: dict[tuple[str, int], list[tuple[str, str, int]]] = defaultdict(list)
    for k in nc_dict:
        nc_by_pp[(k[0], k[2])].append(k)

    prod_upper: dict[tuple[str, int], float] = {}
    for p in products:
        req = [m for m in machines if (p, m) in operation_times]
        for t in periods:
            prod_upper[(p, t)] = min(_f(capacities[(m, t)][0] + capacities[(m, t)][1]) / _f(operation_times[(p, m)]) for m in req)

    model = ConcreteModel()
    model.P = Set(initialize=products, ordered=True)
    model.T = Set(initialize=periods, ordered=True)
    model.M = Set(initialize=machines, ordered=True)
    model.NC = Set(initialize=list(nc_dict), dimen=3, ordered=True)
    model.production = Var(model.P, model.T, domain=NonNegativeReals)
    model.inventory = Var(model.P, model.T, domain=NonNegativeReals)
    model.lot_active = Var(model.P, model.T, domain=Binary)
    model.non_contract_sales = Var(model.NC, domain=NonNegativeReals)
    if contract_only:
        for k in model.NC:
            model.non_contract_sales[k].fix(0)
    model.regular_used = Var(model.M, model.T, domain=NonNegativeReals)
    model.overtime_used = Var(model.M, model.T, domain=NonNegativeReals)
    model.contract_shortage = Var(model.P, model.T, domain=NonNegativeReals,
                                  bounds=lambda _, p, t: (0, _f(c_dem.get((p, t), ZERO))))

    def inv_rule(m_, p: str, t: int):
        prev = prev_period[t]
        avail = _f(product_data[p]["initial_stock"]) if prev is None else m_.inventory[p, prev]
        opt = sum(m_.non_contract_sales[k] for k in nc_by_pp[(p, t)])
        delivered = _f(c_dem.get((p, t), ZERO)) - m_.contract_shortage[p, t]
        return avail + m_.production[p, t] == delivered + opt + m_.inventory[p, t]

    model.inv_bal = Constraint(model.P, model.T, rule=inv_rule)
    model.nc_lim = Constraint(model.NC, rule=lambda m_, p, n, t: m_.non_contract_sales[p, n, t] <= _f(nc_dict[(p, n, t)]["demand"]))
    model.min_lot = Constraint(model.P, model.T, rule=lambda m_, p, t: m_.production[p, t] >= _f(product_data[p]["minimum_lot"]) * m_.lot_active[p, t])
    model.max_lot = Constraint(model.P, model.T, rule=lambda m_, p, t: m_.production[p, t] <= prod_upper[(p, t)] * m_.lot_active[p, t])
    model.mach_bal = Constraint(
        model.M,
        model.T,
        rule=lambda m_, m, t: sum(m_.production[p, t] * _f(operation_times[(p, m)]) for p in products if (p, m) in operation_times) == m_.regular_used[m, t] + m_.overtime_used[m, t],
    )
    model.reg_cap = Constraint(model.M, model.T, rule=lambda m_, m, t: m_.regular_used[m, t] <= _f(capacities[(m, t)][0]))
    model.ovt_cap = Constraint(model.M, model.T, rule=lambda m_, m, t: m_.overtime_used[m, t] <= _f(capacities[(m, t)][1]))

    fixed_c_rev = _f(sum(c_rev.values(), ZERO))
    opt_rev = sum(model.non_contract_sales[k] * _f(nc_dict[k]["price"]) for k in nc_dict)
    p_cost = sum(model.production[p, t] * _f(product_data[p]["cost"]) for p in products for t in periods)
    r_cost = sum(model.regular_used[m, t] * _f(machine_costs[m][0]) for m in machines for t in periods)
    o_cost = sum(model.overtime_used[m, t] * _f(machine_costs[m][0] * (Decimal("1") + machine_costs[m][1])) for m in machines for t in periods)
    h_cost = sum(model.inventory[p, t] * _f(holding_cost) for p in products for t in periods)
    s_pen = sum(model.contract_shortage[p, t] * (shortage_pen_f + _contract_unit_price(c_dem, c_rev, (p, t)))
                for p in products for t in periods)

    model.obj = Objective(expr=fixed_c_rev + opt_rev - p_cost - r_cost - o_cost - h_cost - s_pen, sense=maximize)
    diagnostics = solve_with_diagnostics(model, label="el escenario estocástico")

    first_stage = {
        "production": {(p, t): value(model.production[p, t]) for p in products for t in periods},
        "regular_used": {(m, t): value(model.regular_used[m, t]) for m in machines for t in periods},
        "overtime_used": {(m, t): value(model.overtime_used[m, t]) for m in machines for t in periods},
    }
    total_prod = sum(first_stage["production"].values())
    opt_sales = sum(value(model.non_contract_sales[k]) for k in nc_dict)
    shortage_u = sum(value(model.contract_shortage[p, t]) for p in products for t in periods)
    max_util = 0.0
    for m in machines:
        for t in periods:
            cap = _f(capacities[(m, t)][0] + capacities[(m, t)][1])
            if cap > 0:
                max_util = max(max_util, (first_stage["regular_used"][(m, t)] + first_stage["overtime_used"][(m, t)]) / cap * 100.0)
    return {
        "margin": float(value(model.obj)),
        "first_stage": first_stage,
        "total_production": total_prod,
        "optional_sales": opt_sales,
        "contract_shortage_units": shortage_u,
        "max_utilization_pct": max_util,
        "solver": diagnostics,
    }


def _evaluate_fixed_plan_on_scenario(
    base: dict[str, Any],
    first_stage: dict[str, Any],
    c_dem: dict[tuple[str, int], Decimal],
    c_rev: dict[tuple[str, int], Decimal],
    nc_dict: dict[tuple[str, str, int], dict[str, Decimal]],
    shortage_pen_f: float,
) -> dict[str, Any]:
    """Exact LP recourse evaluation for a fixed first-stage production & machine plan."""
    products: list[str] = base["products"]
    machines: list[str] = base["machines"]
    periods: list[int] = base["periods"]
    product_data: dict[str, dict[str, Decimal]] = base["product_data"]
    machine_costs: dict[str, tuple[Decimal, Decimal]] = base["machine_costs"]
    holding_cost: Decimal = base["holding_cost"]

    prev_period = {periods[i]: periods[i - 1] if i > 0 else None for i in range(len(periods))}
    nc_by_pp: dict[tuple[str, int], list[tuple[str, str, int]]] = defaultdict(list)
    for k in nc_dict:
        nc_by_pp[(k[0], k[2])].append(k)

    model = ConcreteModel()
    model.P = Set(initialize=products, ordered=True)
    model.T = Set(initialize=periods, ordered=True)
    model.NC = Set(initialize=list(nc_dict), dimen=3, ordered=True)
    model.inventory = Var(model.P, model.T, domain=NonNegativeReals)
    model.non_contract_sales = Var(model.NC, domain=NonNegativeReals)
    model.contract_shortage = Var(model.P, model.T, domain=NonNegativeReals,
                                  bounds=lambda _, p, t: (0, _f(c_dem.get((p, t), ZERO))))

    def inv_rule(m_, p: str, t: int):
        prev = prev_period[t]
        avail = _f(product_data[p]["initial_stock"]) if prev is None else m_.inventory[p, prev]
        opt = sum(m_.non_contract_sales[k] for k in nc_by_pp[(p, t)])
        prod_val = first_stage["production"][(p, t)]
        delivered = _f(c_dem.get((p, t), ZERO)) - m_.contract_shortage[p, t]
        return avail + prod_val == delivered + opt + m_.inventory[p, t]

    model.inv_bal = Constraint(model.P, model.T, rule=inv_rule)
    model.nc_lim = Constraint(model.NC, rule=lambda m_, p, n, t: m_.non_contract_sales[p, n, t] <= _f(nc_dict[(p, n, t)]["demand"]))

    fixed_c_rev = _f(sum(c_rev.values(), ZERO))
    fixed_p_cost = sum(first_stage["production"][(p, t)] * _f(product_data[p]["cost"]) for p in products for t in periods)
    fixed_r_cost = sum(first_stage["regular_used"][(m, t)] * _f(machine_costs[m][0]) for m in machines for t in periods)
    fixed_o_cost = sum(first_stage["overtime_used"][(m, t)] * _f(machine_costs[m][0] * (Decimal("1") + machine_costs[m][1])) for m in machines for t in periods)

    opt_rev = sum(model.non_contract_sales[k] * _f(nc_dict[k]["price"]) for k in nc_dict)
    h_cost = sum(model.inventory[p, t] * _f(holding_cost) for p in products for t in periods)
    lost_revenue = sum(model.contract_shortage[p, t] * _contract_unit_price(c_dem, c_rev, (p, t))
                       for p in products for t in periods)
    s_pen = sum(model.contract_shortage[p, t] * shortage_pen_f for p in products for t in periods)

    model.obj = Objective(
        expr=fixed_c_rev - lost_revenue + opt_rev - fixed_p_cost - fixed_r_cost - fixed_o_cost - h_cost - s_pen,
        sense=maximize,
    )
    diagnostics = solve_with_diagnostics(model, label="la evaluación del plan fijo", relative_gap=0)

    shortage_units = sum(value(model.contract_shortage[p, t]) for p in products for t in periods)
    opt_sales = sum(value(model.non_contract_sales[k]) for k in nc_dict)
    unmet_opt = sum(max(0.0, _f(nc_dict[k]["demand"]) - value(model.non_contract_sales[k])) for k in nc_dict)
    return {
        "margin": float(value(model.obj)),
        "shortage_units": shortage_units,
        "optional_sales": opt_sales,
        "unmet_optional": unmet_opt,
        "contract_revenue": fixed_c_rev - value(lost_revenue),
        "contract_shortage_penalty": value(s_pen),
        "solver": diagnostics,
    }


def _solve_two_stage_stochastic(base: dict[str, Any], shortage_pen_f: float) -> dict[str, Any]:
    products: list[str] = base["products"]
    machines: list[str] = base["machines"]
    periods: list[int] = base["periods"]
    scenarios_info: list[dict[str, Any]] = base["scenarios"]
    scen_ids = [s["scenario"] for s in scenarios_info]
    probs = {s["scenario"]: s["normalized_probability"] for s in scenarios_info}
    operation_times: dict[tuple[str, str], Decimal] = base["operation_times"]
    capacities: dict[tuple[str, int], tuple[Decimal, Decimal]] = base["capacities"]
    product_data: dict[str, dict[str, Decimal]] = base["product_data"]
    machine_costs: dict[str, tuple[Decimal, Decimal]] = base["machine_costs"]
    holding_cost: Decimal = base["holding_cost"]
    nc_by_scen = base["non_contract_by_scen"]
    cd_by_scen = base["contract_demand_by_scen"]
    cr_by_scen = base["contract_revenue_by_scen"]

    prev_period = {periods[i]: periods[i - 1] if i > 0 else None for i in range(len(periods))}
    nc_keys_4d: list[tuple[str, str, int, int]] = []
    nc_by_pts: dict[tuple[str, int, int], list[tuple[str, str, int, int]]] = defaultdict(list)
    for s in scen_ids:
        for (p, n, t) in nc_by_scen.get(s, {}):
            k4 = (p, n, t, s)
            nc_keys_4d.append(k4)
            nc_by_pts[(p, t, s)].append(k4)

    prod_upper: dict[tuple[str, int], float] = {}
    for p in products:
        req = [m for m in machines if (p, m) in operation_times]
        for t in periods:
            prod_upper[(p, t)] = min(_f(capacities[(m, t)][0] + capacities[(m, t)][1]) / _f(operation_times[(p, m)]) for m in req)

    model = ConcreteModel()
    model.P = Set(initialize=products, ordered=True)
    model.T = Set(initialize=periods, ordered=True)
    model.M = Set(initialize=machines, ordered=True)
    model.S = Set(initialize=scen_ids, ordered=True)
    model.NCS = Set(initialize=nc_keys_4d, dimen=4, ordered=True)

    # First-stage decisions (Here-and-Now)
    model.production = Var(model.P, model.T, domain=NonNegativeReals)
    model.lot_active = Var(model.P, model.T, domain=Binary)
    model.regular_used = Var(model.M, model.T, domain=NonNegativeReals)
    model.overtime_used = Var(model.M, model.T, domain=NonNegativeReals)

    # Second-stage recourse decisions per scenario
    model.inventory = Var(model.P, model.T, model.S, domain=NonNegativeReals)
    model.non_contract_sales = Var(model.NCS, domain=NonNegativeReals)
    model.contract_shortage = Var(model.P, model.T, model.S, domain=NonNegativeReals,
                                  bounds=lambda _, p, t, s: (0, _f(cd_by_scen.get(s, {}).get((p, t), ZERO))))

    def inv_rule(m_, p: str, t: int, s: int):
        prev = prev_period[t]
        avail = _f(product_data[p]["initial_stock"]) if prev is None else m_.inventory[p, prev, s]
        opt = sum(m_.non_contract_sales[k4] for k4 in nc_by_pts[(p, t, s)])
        c_dem_val = _f(cd_by_scen.get(s, {}).get((p, t), ZERO))
        return avail + m_.production[p, t] == c_dem_val - m_.contract_shortage[p, t, s] + opt + m_.inventory[p, t, s]

    model.inv_bal = Constraint(model.P, model.T, model.S, rule=inv_rule)
    model.nc_lim = Constraint(model.NCS, rule=lambda m_, p, n, t, s: m_.non_contract_sales[p, n, t, s] <= _f(nc_by_scen[s][(p, n, t)]["demand"]))
    model.min_lot = Constraint(model.P, model.T, rule=lambda m_, p, t: m_.production[p, t] >= _f(product_data[p]["minimum_lot"]) * m_.lot_active[p, t])
    model.max_lot = Constraint(model.P, model.T, rule=lambda m_, p, t: m_.production[p, t] <= prod_upper[(p, t)] * m_.lot_active[p, t])
    model.mach_bal = Constraint(
        model.M,
        model.T,
        rule=lambda m_, m, t: sum(m_.production[p, t] * _f(operation_times[(p, m)]) for p in products if (p, m) in operation_times) == m_.regular_used[m, t] + m_.overtime_used[m, t],
    )
    model.reg_cap = Constraint(model.M, model.T, rule=lambda m_, m, t: m_.regular_used[m, t] <= _f(capacities[(m, t)][0]))
    model.ovt_cap = Constraint(model.M, model.T, rule=lambda m_, m, t: m_.overtime_used[m, t] <= _f(capacities[(m, t)][1]))

    first_stage_cost = (
        sum(model.production[p, t] * _f(product_data[p]["cost"]) for p in products for t in periods)
        + sum(model.regular_used[m, t] * _f(machine_costs[m][0]) for m in machines for t in periods)
        + sum(model.overtime_used[m, t] * _f(machine_costs[m][0] * (Decimal("1") + machine_costs[m][1])) for m in machines for t in periods)
    )
    expected_second_stage = 0.0
    for s in scen_ids:
        prob = probs[s]
        c_rev_s = _f(sum(cr_by_scen.get(s, {}).values(), ZERO))
        opt_rev_s = sum(model.non_contract_sales[k4] * _f(nc_by_scen[s][(k4[0], k4[1], k4[2])]["price"]) for k4 in nc_keys_4d if k4[3] == s)
        hold_s = sum(model.inventory[p, t, s] * _f(holding_cost) for p in products for t in periods)
        short_s = sum(model.contract_shortage[p, t, s] * (
            shortage_pen_f + _contract_unit_price(cd_by_scen.get(s, {}), cr_by_scen.get(s, {}), (p, t))
        ) for p in products for t in periods)
        expected_second_stage += prob * (c_rev_s + opt_rev_s - hold_s - short_s)

    model.obj = Objective(expr=expected_second_stage - first_stage_cost, sense=maximize)
    diagnostics = solve_with_diagnostics(model, label="el modelo estocástico de dos etapas", relative_gap=0.0005)

    first_stage = {
        "production": {(p, t): value(model.production[p, t]) for p in products for t in periods},
        "regular_used": {(m, t): value(model.regular_used[m, t]) for m in machines for t in periods},
        "overtime_used": {(m, t): value(model.overtime_used[m, t]) for m in machines for t in periods},
    }
    return {"objective": float(value(model.obj)), "first_stage": first_stage, "solver": diagnostics}


def _run_monte_carlo(
    base: dict[str, Any],
    first_stage: dict[str, Any],
    shortage_pen_f: float,
    iterations: int,
    demand_volatility_pct: float,
    breakdown_probability_pct: float,
    seed: int,
) -> dict[str, Any]:
    rng = random.Random(seed)
    products: list[str] = base["products"]
    machines: list[str] = base["machines"]
    periods: list[int] = base["periods"]
    scenarios_info: list[dict[str, Any]] = base["scenarios"]
    scen_ids = [s["scenario"] for s in scenarios_info]
    weights = [s["normalized_probability"] for s in scenarios_info]
    product_data = base["product_data"]
    machine_costs = base["machine_costs"]
    holding_f = _f(base["holding_cost"])
    nc_by_scen = base["non_contract_by_scen"]
    cd_by_scen = base["contract_demand_by_scen"]
    cr_by_scen = base["contract_revenue_by_scen"]

    fixed_p_cost = sum(first_stage["production"][(p, t)] * _f(product_data[p]["cost"]) for p in products for t in periods)
    fixed_r_cost = sum(first_stage["regular_used"][(m, t)] * _f(machine_costs[m][0]) for m in machines for t in periods)
    fixed_o_cost = sum(first_stage["overtime_used"][(m, t)] * _f(machine_costs[m][0] * (Decimal("1") + machine_costs[m][1])) for m in machines for t in periods)
    base_prod_cost = fixed_p_cost + fixed_r_cost + fixed_o_cost

    # Pre-index non-contract opportunities per (s, p, t) sorted descending by price
    nc_sorted: dict[tuple[int, str, int], list[tuple[float, float]]] = defaultdict(list)
    for s in scen_ids:
        for (p, n, t), item in nc_by_scen.get(s, {}).items():
            nc_sorted[(s, p, t)].append((_f(item["price"]), _f(item["demand"])))
        for key in nc_sorted:
            if key[0] == s:
                nc_sorted[key].sort(key=lambda pair: -pair[0])

    vol = demand_volatility_pct / 100.0
    brk_prob = breakdown_probability_pct / 100.0
    margins: list[float] = []
    contract_stockouts: list[float] = []
    optional_stockouts: list[float] = []

    for _ in range(iterations):
        s = rng.choices(scen_ids, weights=weights, k=1)[0]
        d_mult = max(0.4, rng.gauss(1.0, vol)) if vol > 0 else 1.0
        # Breakdown shock reduces effective production output in affected periods
        cap_mult_by_t = {
            t: (rng.uniform(0.75, 0.90) if rng.random() < brk_prob else 1.0)
            for t in periods
        }
        repair_cost_unit = float(MAINTENANCE_PROFILES["corrective"]["repair_cost_per_failure"])
        repair_cost = sum(repair_cost_unit for t in periods if cap_mult_by_t[t] < 1.0)

        sim_rev = 0.0
        sim_hold = 0.0
        sim_short_pen = 0.0
        sim_contract_short = 0.0
        sim_optional_short = 0.0
        inv = {p: _f(product_data[p]["initial_stock"]) for p in products}

        for t in periods:
            c_mult = cap_mult_by_t[t]
            for p in products:
                avail = inv[p] + first_stage["production"][(p, t)] * c_mult
                c_dem = _f(cd_by_scen.get(s, {}).get((p, t), ZERO)) * d_mult
                delivered = min(avail, c_dem)
                avail -= delivered
                short = c_dem - delivered
                sim_contract_short += short
                sim_short_pen += short * shortage_pen_f
                sim_rev += delivered * _contract_unit_price(cd_by_scen.get(s, {}), cr_by_scen.get(s, {}), (p, t))

                for price, dem in nc_sorted.get((s, p, t), []):
                    d_eff = dem * d_mult
                    sold = min(avail, d_eff) if price > holding_f and avail > 1e-9 else 0.0
                    avail -= sold
                    sim_rev += sold * price
                    sim_optional_short += d_eff - sold

                inv[p] = avail
                sim_hold += avail * holding_f

        margins.append(sim_rev - base_prod_cost - sim_hold - sim_short_pen - repair_cost)
        contract_stockouts.append(sim_contract_short)
        optional_stockouts.append(sim_optional_short)

    margins.sort()
    n = len(margins)
    mean_m = sum(margins) / n
    var_m = sum((x - mean_m) ** 2 for x in margins) / n
    std_m = math.sqrt(var_m)

    def pct(q: float) -> float:
        idx = min(n - 1, max(0, int(round(q * (n - 1)))))
        return margins[idx]

    worst_k = max(1, int(math.floor(0.05 * n)))
    cvar_5 = sum(margins[:worst_k]) / worst_k
    prob_pos = sum(1 for x in margins if x > 0) / n * 100.0

    min_v, max_v = margins[0], margins[-1]
    bins_count = 12
    step = (max_v - min_v) / bins_count if max_v > min_v else 1.0
    histogram = []
    for b in range(bins_count):
        lo = min_v + b * step
        hi = min_v + (b + 1) * step
        count = sum(1 for x in margins if (lo <= x < hi) or (b == bins_count - 1 and lo <= x <= hi))
        histogram.append({"bin_min": _r(lo), "bin_max": _r(hi), "label": f"${lo/1000:.1f}k", "count": count})

    return {
        "iterations": iterations,
        "demand_volatility_pct": demand_volatility_pct,
        "breakdown_probability_pct": breakdown_probability_pct,
        "mean": _r(mean_m),
        "std": _r(std_m),
        "min": _r(min_v),
        "max": _r(max_v),
        "p5": _r(pct(0.05)),
        "p25": _r(pct(0.25)),
        "p50": _r(pct(0.50)),
        "p75": _r(pct(0.75)),
        "p95": _r(pct(0.95)),
        "cvar_5": _r(cvar_5),
        "prob_positive_margin_pct": _r(prob_pos),
        "expected_stockout_units": _r((sum(contract_stockouts) + sum(optional_stockouts)) / n),
        "expected_contract_shortage": _r(sum(contract_stockouts) / n),
        "expected_optional_unmet": _r(sum(optional_stockouts) / n),
        "histogram": histogram,
    }


def build_stochastic_analysis(
    db: Session,
    *,
    contract_code: str | None = None,
    flexibility: Decimal | None = None,
    hurwicz_alpha: float = 0.5,
    shortage_penalty_multiplier: float = 2.5,
    monte_carlo_iterations: int = 300,
    demand_volatility_pct: float = 15.0,
    breakdown_probability_pct: float = 10.0,
    seed: int = 42,
    include_snapshot: bool = False,
) -> dict[str, Any]:
    base = _load_stochastic_dataset(db, contract_code, flexibility)
    scenarios_info = base["scenarios"]
    scen_ids = [s["scenario"] for s in scenarios_info]
    probs = {s["scenario"]: s["normalized_probability"] for s in scenarios_info}

    # Determine shortage penalty scale
    all_prices = [
        _f(item["price"])
        for scen_dict in base["non_contract_by_scen"].values()
        for item in scen_dict.values()
    ]
    for s in scen_ids:
        for k, dem in base["contract_demand_by_scen"].get(s, {}).items():
            if dem > ZERO:
                all_prices.append(_f(base["contract_revenue_by_scen"][s][k] / dem))
    max_price = max(all_prices, default=10.0)
    max_cost = max((_f(v["cost"]) for v in base["product_data"].values()), default=5.0)
    shortage_pen_f = max(max_price, max_cost) * shortage_penalty_multiplier

    # 1. Wait-and-See (WS) per scenario
    ws_results: dict[int, dict[str, Any]] = {}
    for s in scen_ids:
        ws_results[s] = _solve_deterministic(
            base,
            base["contract_demand_by_scen"].get(s, {}),
            base["contract_revenue_by_scen"].get(s, {}),
            base["non_contract_by_scen"].get(s, {}),
            shortage_pen_f,
        )
    ws_value = sum(probs[s] * ws_results[s]["margin"] for s in scen_ids)

    # 2. Two-Stage Stochastic MILP (RP)
    rp_res = _solve_two_stage_stochastic(base, shortage_pen_f)
    rp_first_stage = rp_res["first_stage"]
    rp_outcomes = {
        s: _evaluate_fixed_plan_on_scenario(
            base,
            rp_first_stage,
            base["contract_demand_by_scen"].get(s, {}),
            base["contract_revenue_by_scen"].get(s, {}),
            base["non_contract_by_scen"].get(s, {}),
            shortage_pen_f,
        )
        for s in scen_ids
    }
    rp_value = sum(probs[s] * rp_outcomes[s]["margin"] for s in scen_ids)

    # 3. Expected Value (Mean Demand) Solution (EEV)
    mean_c_dem: dict[tuple[str, int], Decimal] = defaultdict(lambda: ZERO)
    mean_c_rev: dict[tuple[str, int], Decimal] = defaultdict(lambda: ZERO)
    nc_acc: dict[tuple[str, str, int], dict[str, float]] = defaultdict(lambda: {"demand": 0.0, "price_weighted": 0.0, "prob_sum": 0.0})
    for s in scen_ids:
        p_dec = Decimal(str(probs[s]))
        for k, val in base["contract_demand_by_scen"].get(s, {}).items():
            mean_c_dem[k] += val * p_dec
        for k, val in base["contract_revenue_by_scen"].get(s, {}).items():
            mean_c_rev[k] += val * p_dec
        for k, item in base["non_contract_by_scen"].get(s, {}).items():
            nc_acc[k]["demand"] += _f(item["demand"]) * probs[s]
            nc_acc[k]["price_weighted"] += _f(item["price"]) * probs[s]
            nc_acc[k]["prob_sum"] += probs[s]
    mean_nc = {
        k: {
            "demand": Decimal(str(v["demand"])),
            "price": Decimal(str(v["price_weighted"] / v["prob_sum"])) if v["prob_sum"] > 0 else ZERO,
        }
        for k, v in nc_acc.items()
    }
    ev_res = _solve_deterministic(base, dict(mean_c_dem), dict(mean_c_rev), mean_nc, shortage_pen_f)
    eev_first_stage = ev_res["first_stage"]
    eev_outcomes = {
        s: _evaluate_fixed_plan_on_scenario(
            base,
            eev_first_stage,
            base["contract_demand_by_scen"].get(s, {}),
            base["contract_revenue_by_scen"].get(s, {}),
            base["non_contract_by_scen"].get(s, {}),
            shortage_pen_f,
        )
        for s in scen_ids
    }
    eev_value = sum(probs[s] * eev_outcomes[s]["margin"] for s in scen_ids)

    evpi = ws_value - rp_value
    vss = rp_value - eev_value
    tolerance = max(0.001, 1e-6 * max(abs(ws_value), abs(rp_value), abs(eev_value)))
    comparisons_consistent = evpi >= -tolerance and vss >= -tolerance
    value_solves = [*(row["solver"] for row in ws_results.values()), rp_res["solver"], ev_res["solver"],
                    *(row["solver"] for row in rp_outcomes.values()), *(row["solver"] for row in eev_outcomes.values())]

    # 4. Classical Decision Matrix across 5 Strategies
    worst_scen = min(scen_ids, key=lambda s: ws_results[s]["margin"])
    best_scen = max(scen_ids, key=lambda s: ws_results[s]["margin"])
    contract_only_res = _solve_deterministic(base, dict(mean_c_dem), dict(mean_c_rev), mean_nc, shortage_pen_f, contract_only=True)

    candidate_strategies = [
        ("Plan Estocástico (RP)", rp_first_stage),
        ("Plan Demanda Promedio (EEV)", eev_first_stage),
        (f"Plan Conservador (Base Esc. {worst_scen})", ws_results[worst_scen]["first_stage"]),
        (f"Plan Agresivo (Base Esc. {best_scen})", ws_results[best_scen]["first_stage"]),
        ("Plan Solo Contratos", contract_only_res["first_stage"]),
    ]

    payoff_matrix: list[dict[str, Any]] = []
    for name, fs in candidate_strategies:
        reused = rp_outcomes if fs is rp_first_stage else eev_outcomes if fs is eev_first_stage else None
        per_scen = {s: row["margin"] for s, row in reused.items()} if reused is not None else {
            s: _evaluate_fixed_plan_on_scenario(
                base,
                fs,
                base["contract_demand_by_scen"].get(s, {}),
                base["contract_revenue_by_scen"].get(s, {}),
                base["non_contract_by_scen"].get(s, {}),
                shortage_pen_f,
            )["margin"]
            for s in scen_ids
        }
        vals = list(per_scen.values())
        bayes = sum(probs[s] * per_scen[s] for s in scen_ids)
        laplace = sum(vals) / len(vals)
        wald = min(vals)
        maximax = max(vals)
        hurwicz = hurwicz_alpha * maximax + (1.0 - hurwicz_alpha) * wald
        payoff_matrix.append({
            "strategy": name,
            "scenario_margins": {str(s): _r(per_scen[s]) for s in scen_ids},
            "expected_value": _r(bayes),
            "laplace": _r(laplace),
            "wald_maximin": _r(wald),
            "maximax": _r(maximax),
            "hurwicz": _r(hurwicz),
            "savage_max_regret": 0.0,
        })

    # Compute Savage Minimax Regret across candidate strategies
    col_best = {
        str(s): max(row["scenario_margins"][str(s)] for row in payoff_matrix)
        for s in scen_ids
    }
    for row in payoff_matrix:
        row["savage_max_regret"] = _r(max(col_best[str(s)] - row["scenario_margins"][str(s)] for s in scen_ids))

    criteria_winners = {
        "bayes": max(payoff_matrix, key=lambda r: r["expected_value"])["strategy"],
        "laplace": max(payoff_matrix, key=lambda r: r["laplace"])["strategy"],
        "wald_maximin": max(payoff_matrix, key=lambda r: r["wald_maximin"])["strategy"],
        "maximax": max(payoff_matrix, key=lambda r: r["maximax"])["strategy"],
        "hurwicz": max(payoff_matrix, key=lambda r: r["hurwicz"])["strategy"],
        "savage_minimax_regret": min(payoff_matrix, key=lambda r: r["savage_max_regret"])["strategy"],
    }

    scenario_details = [
        {
            "scenario": s["scenario"],
            "source_probability": _r(s["source_probability"], 4),
            "normalized_probability": _r(s["normalized_probability"], 4),
            "wait_and_see_margin": _r(ws_results[s["scenario"]]["margin"]),
            "stochastic_rp_margin": _r(rp_outcomes[s["scenario"]]["margin"]),
            "eev_margin": _r(eev_outcomes[s["scenario"]]["margin"]),
            "ws_production": _r(ws_results[s["scenario"]]["total_production"]),
            "ws_optional_sales": _r(ws_results[s["scenario"]]["optional_sales"]),
            "rp_shortage_units": _r(rp_outcomes[s["scenario"]]["shortage_units"]),
            "eev_shortage_units": _r(eev_outcomes[s["scenario"]]["shortage_units"]),
            "ws_shortage_units": _r(ws_results[s["scenario"]]["contract_shortage_units"]),
            "ws_solver": ws_results[s["scenario"]]["solver"],
            "rp_recourse_solver": rp_outcomes[s["scenario"]]["solver"],
            "eev_recourse_solver": eev_outcomes[s["scenario"]]["solver"],
        }
        for s in scenarios_info
    ]

    first_stage_plan = [
        {
            "product_code": p,
            "total_production": _r(sum(rp_first_stage["production"][(p, t)] for t in base["periods"])),
            "active_periods": sum(1 for t in base["periods"] if rp_first_stage["production"][(p, t)] > 1e-4),
        }
        for p in base["products"]
    ]

    monte_carlo = _run_monte_carlo(
        base,
        rp_first_stage,
        shortage_pen_f,
        monte_carlo_iterations,
        demand_volatility_pct,
        breakdown_probability_pct,
        seed,
    )

    return {
        **({"input_snapshot": {
            "coefficients": _snapshot_value(base),
            "index_encoding": "compound keys are JSON arrays; decimals are strings",
            "model_code_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
            "engine_fingerprint": compute_engine_fingerprint(Path(__file__).resolve()),
            "solver_version": highspy.Highs().version(), "pyomo_version": pyomo.__version__,
            "options": {"hurwicz_alpha": hurwicz_alpha, "shortage_penalty_multiplier": shortage_penalty_multiplier,
                        "monte_carlo_iterations": monte_carlo_iterations, "demand_volatility_pct": demand_volatility_pct,
                        "breakdown_probability_pct": breakdown_probability_pct, "seed": seed},
        }} if include_snapshot else {}),
        "dataset": base["dataset"],
        "contract_code": base["contract_code"],
        "flexibility": float(base["flexibility"]),
        "hurwicz_alpha": hurwicz_alpha,
        "method": {
            "contract_policy": "lost_delivery_proportional_price",
            "contract_shortage_penalty_usd_per_m": shortage_pen_f,
            "shortage_penalty_multiplier": shortage_penalty_multiplier,
            "monte_carlo_seed": seed,
            "rp_solver": rp_res["solver"],
            "mean_demand_solver": ev_res["solver"],
            "value_comparison": {
                "evpi_raw_usd": evpi, "vss_raw_usd": vss, "tolerance_usd": tolerance,
                "consistent": comparisons_consistent,
                "solves_optimal_within_tolerance": all(row["optimal_within_tolerance"] for row in value_solves),
            },
        },
        "summary": {
            "wait_and_see_ws": _r(ws_value),
            "stochastic_rp": _r(rp_value),
            "expected_value_eev": _r(eev_value),
            "evpi": _r(evpi),
            "vss": _r(vss),
            "scenario_count": len(scenarios_info),
            "evpi_pct_of_rp": _r(evpi / abs(rp_value) * 100.0 if abs(rp_value) > 1e-6 else 0.0),
            "vss_pct_of_rp": _r(vss / abs(rp_value) * 100.0 if abs(rp_value) > 1e-6 else 0.0),
        },
        "scenarios": scenario_details,
        "decision_matrix": payoff_matrix,
        "criteria_winners": criteria_winners,
        "first_stage_plan": first_stage_plan,
        "monte_carlo": monte_carlo,
    }
