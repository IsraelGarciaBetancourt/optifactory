"""Reusable scenario MILP margin solver and heuristic reactive policy simulator."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from pyomo.environ import Binary, ConcreteModel, Constraint, NonNegativeReals, Objective, Set, Var, maximize, value

from app.services.operational_assumptions import OVERSTOCK_COVERAGE_RATIO
from app.services.production_optimization import ZERO
from app.services.solver_diagnostics import solve_with_diagnostics


def _f(val: Decimal | int | float) -> float:
    return float(val)


def _r(val: float | Decimal, digits: int = 2) -> float:
    return round(float(val), digits)


def _compute_common_kpis(
    *,
    products: list[str],
    machines: list[str],
    periods: list[int],
    non_contract: dict[tuple[str, str, int], dict[str, Decimal]],
    contract_demand: dict[tuple[str, int], Decimal],
    product_data: dict[str, dict[str, Decimal]],
    capacities: dict[tuple[str, int], tuple[Decimal, Decimal]],
    capacity_factor: float,
    inventory: dict[tuple[str, int], float],
    sales: dict[tuple[str, str, int], float],
    shortage_units: dict[tuple[str, int], float],
    regular_used: dict[tuple[str, int], float],
    overtime_used: dict[tuple[str, int], float],
) -> dict[str, Any]:
    nc_demand_by_pp: dict[tuple[str, int], float] = defaultdict(float)
    for k, item in non_contract.items():
        nc_demand_by_pp[(k[0], k[2])] += _f(item["demand"])

    next_period = {periods[i]: periods[i + 1] if i + 1 < len(periods) else None for i in range(len(periods))}
    cov_ratio = _f(OVERSTOCK_COVERAGE_RATIO)

    total_opt_demand = sum((_f(item["demand"]) for item in non_contract.values()), 0.0)
    total_opt_sales = sum(sales.values(), 0.0)
    total_shortage = sum(shortage_units.values(), 0.0)

    unmet_by_period: dict[int, float] = {t: 0.0 for t in periods}
    for k, item in non_contract.items():
        unmet_k = max(0.0, _f(item["demand"]) - sales.get(k, 0.0))
        unmet_by_period[k[2]] += unmet_k
    for (p, t), s_val in shortage_units.items():
        unmet_by_period[t] += s_val

    unmet_opt_units = sum(max(0.0, _f(item["demand"]) - sales.get(k, 0.0)) for k, item in non_contract.items())
    stockout_opp = sum(
        max(0.0, _f(item["demand"]) - sales.get(k, 0.0))
        * max(0.0, _f(item["price"] - product_data[k[0]]["cost"]))
        for k, item in non_contract.items()
    )

    max_util = 0.0
    for m in machines:
        for t in periods:
            cap = _f(capacities[(m, t)][0] + capacities[(m, t)][1]) * capacity_factor
            used = regular_used.get((m, t), 0.0) + overtime_used.get((m, t), 0.0)
            if cap > 1e-9:
                max_util = max(max_util, used / cap * 100.0)

    overstock_units = 0.0
    inventory_by_period: dict[int, float] = {t: 0.0 for t in periods}
    for p in products:
        for t in periods:
            inv_val = inventory.get((p, t), 0.0)
            inventory_by_period[t] += inv_val
            nxt = next_period[t]
            nxt_d = (_f(contract_demand.get((p, nxt), ZERO)) + nc_demand_by_pp[(p, nxt)]) if nxt is not None else 0.0
            ceiling = cov_ratio * nxt_d
            if inv_val > ceiling:
                overstock_units += inv_val - ceiling

    return {
        "service_rate_pct": _r(total_opt_sales / total_opt_demand * 100.0 if total_opt_demand > 0 else 0.0),
        "unmet_units": _r(unmet_opt_units + total_shortage),
        "stockout_opportunity_cost": _r(stockout_opp),
        "overstock_units": _r(overstock_units),
        "max_utilization_pct": _r(max_util),
        "non_contract_sales": _r(total_opt_sales),
        "unmet_by_period": {t: _r(v) for t, v in unmet_by_period.items()},
        "inventory_by_period": {t: _r(v) for t, v in inventory_by_period.items()},
    }


def solve_margin_plan(
    data: dict[str, Any],
    *,
    capacity_factor: float = 1.0,
    changeover_time: float = 0.0,
    setup_cost: float = 0.0,
    fixed_cost: float = 0.0,
    time_limit: int = 20,
) -> dict[str, Any]:
    """Solve the canonical maximize-margin MILP under modified operational conditions."""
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

    eff_caps = {
        key: (_f(reg) * capacity_factor, _f(ovt) * capacity_factor)
        for key, (reg, ovt) in capacities.items()
    }
    changeover_f = float(changeover_time)
    setup_cost_f = float(setup_cost)
    fixed_cost_f = float(fixed_cost)

    nc_by_pp: dict[tuple[str, int], list[tuple[str, str, int]]] = defaultdict(list)
    nc_dem_pp: dict[tuple[str, int], float] = defaultdict(float)
    for k, item in non_contract.items():
        nc_by_pp[(k[0], k[2])].append(k)
        nc_dem_pp[(k[0], k[2])] += _f(item["demand"])
    prev_period = {periods[i]: periods[i - 1] if i > 0 else None for i in range(len(periods))}

    prod_upper: dict[tuple[str, int], float] = {}
    for p in products:
        req = [m for m in machines if (p, m) in operation_times]
        rem_dem = 0.0
        for t in reversed(periods):
            rem_dem += _f(contract_demand.get((p, t), ZERO)) + nc_dem_pp[(p, t)]
            cap_bound = min(
                max(0.0, (eff_caps[(m, t)][0] + eff_caps[(m, t)][1]) - changeover_f)
                / _f(operation_times[(p, m)])
                for m in req
            )
            prod_upper[(p, t)] = min(cap_bound, max(_f(product_data[p]["minimum_lot"]), rem_dem))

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

    def inv_rule(m_, p: str, t: int):
        prev = prev_period[t]
        avail = _f(product_data[p]["initial_stock"]) if prev is None else m_.inventory[p, prev]
        opt_sales = sum(m_.non_contract_sales[k] for k in nc_by_pp[(p, t)])
        return avail + m_.production[p, t] == _f(contract_demand.get((p, t), ZERO)) + opt_sales + m_.inventory[p, t]

    model.inv_bal = Constraint(model.P, model.T, rule=inv_rule)
    model.nc_lim = Constraint(
        model.NC,
        rule=lambda m_, p, n, t: m_.non_contract_sales[p, n, t] <= _f(non_contract[(p, n, t)]["demand"]),
    )
    model.min_lot = Constraint(
        model.P,
        model.T,
        rule=lambda m_, p, t: m_.production[p, t] >= _f(product_data[p]["minimum_lot"]) * m_.lot_active[p, t],
    )
    model.max_lot = Constraint(
        model.P,
        model.T,
        rule=lambda m_, p, t: m_.production[p, t] <= prod_upper[(p, t)] * m_.lot_active[p, t],
    )

    def mach_rule(m_, m: str, t: int):
        load = sum(
            m_.production[p, t] * _f(operation_times[(p, m)])
            + (m_.lot_active[p, t] * changeover_f if changeover_f > 0 else 0)
            for p in products
            if (p, m) in operation_times
        )
        return load == m_.regular_used[m, t] + m_.overtime_used[m, t]

    model.mach_bal = Constraint(model.M, model.T, rule=mach_rule)
    model.reg_cap = Constraint(model.M, model.T, rule=lambda m_, m, t: m_.regular_used[m, t] <= eff_caps[(m, t)][0])
    model.ovt_cap = Constraint(model.M, model.T, rule=lambda m_, m, t: m_.overtime_used[m, t] <= eff_caps[(m, t)][1])

    fixed_c_rev = _f(sum(contract_revenue.values(), ZERO))
    opt_rev_expr = sum(model.non_contract_sales[k] * _f(non_contract[k]["price"]) for k in non_contract)
    p_cost_expr = sum(model.production[p, t] * _f(product_data[p]["cost"]) for p in products for t in periods)
    r_cost_expr = sum(model.regular_used[m, t] * _f(machine_costs[m][0]) for m in machines for t in periods)
    o_cost_expr = sum(model.overtime_used[m, t] * _f(machine_costs[m][0] * (Decimal("1") + machine_costs[m][1])) for m in machines for t in periods)
    h_cost_expr = sum(model.inventory[p, t] * _f(holding_cost) for p in products for t in periods)
    setup_expr = sum(model.lot_active[p, t] * setup_cost_f for p in products for t in periods) if setup_cost_f > 0 else 0

    model.objective = Objective(
        expr=fixed_c_rev + opt_rev_expr - p_cost_expr - r_cost_expr - o_cost_expr - h_cost_expr - setup_expr - fixed_cost_f,
        sense=maximize,
    )

    diagnostics = solve_with_diagnostics(model, label="el comparativo económico", time_limit=time_limit, relative_gap=0.002)

    production = {(p, t): max(0.0, float(value(model.production[p, t]))) for p in products for t in periods}
    inventory = {(p, t): max(0.0, float(value(model.inventory[p, t]))) for p in products for t in periods}
    sales = {k: max(0.0, float(value(model.non_contract_sales[k]))) for k in non_contract}
    regular_used = {(m, t): max(0.0, float(value(model.regular_used[m, t]))) for m in machines for t in periods}
    overtime_used = {(m, t): max(0.0, float(value(model.overtime_used[m, t]))) for m in machines for t in periods}
    lots_by_pt = {(p, t): int(round(float(value(model.lot_active[p, t])))) for p in products for t in periods}

    active_lots = sum(
        lots_by_pt[(p, t)] if (setup_cost_f > 0 or changeover_f > 0) else (1 if production[(p, t)] > 1e-6 else 0)
        for p in products for t in periods
    )

    total_c_rev = fixed_c_rev
    total_opt_rev = sum(sales[k] * _f(non_contract[k]["price"]) for k in non_contract)
    total_rev = total_c_rev + total_opt_rev
    p_cost = sum(production[(p, t)] * _f(product_data[p]["cost"]) for p in products for t in periods)
    r_cost = sum(regular_used[(m, t)] * _f(machine_costs[m][0]) for m in machines for t in periods)
    o_cost = sum(overtime_used[(m, t)] * _f(machine_costs[m][0] * (Decimal("1") + machine_costs[m][1])) for m in machines for t in periods)
    h_cost = sum(inventory[(p, t)] * _f(holding_cost) for p in products for t in periods)
    s_cost = sum(lots_by_pt[(p, t)] for p in products for t in periods) * setup_cost_f
    total_cost = p_cost + r_cost + o_cost + h_cost + s_cost + fixed_cost_f
    margin = total_rev - total_cost

    fixed_per_period = fixed_cost_f / max(1, len(periods))
    margin_by_period: dict[int, float] = {}
    cost_by_period: dict[int, float] = {}
    for t in periods:
        rev_t = sum(_f(contract_revenue.get((p, t), ZERO)) for p in products) + sum(
            sales[k] * _f(non_contract[k]["price"]) for k in non_contract if k[2] == t
        )
        cost_t = (
            sum(production[(p, t)] * _f(product_data[p]["cost"]) + inventory[(p, t)] * _f(holding_cost) for p in products)
            + sum(regular_used[(m, t)] * _f(machine_costs[m][0]) + overtime_used[(m, t)] * _f(machine_costs[m][0] * (Decimal("1") + machine_costs[m][1])) for m in machines)
            + sum(lots_by_pt[(p, t)] for p in products) * setup_cost_f
            + fixed_per_period
        )
        cost_by_period[t] = _r(cost_t)
        margin_by_period[t] = _r(rev_t - cost_t)

    kpis = _compute_common_kpis(
        products=products,
        machines=machines,
        periods=periods,
        non_contract=non_contract,
        contract_demand=contract_demand,
        product_data=product_data,
        capacities=capacities,
        capacity_factor=capacity_factor,
        inventory=inventory,
        sales=sales,
        shortage_units={},
        regular_used=regular_used,
        overtime_used=overtime_used,
    )

    return {
        "margin": _r(margin),
        "total_revenue": _r(total_rev),
        "total_cost": _r(total_cost),
        "breakdown": {
            "product": _r(p_cost),
            "regular": _r(r_cost),
            "overtime": _r(o_cost),
            "holding": _r(h_cost),
            "setup": _r(s_cost),
            "maintenance": _r(fixed_cost_f),
            "emergency": 0.0,
        },
        "production": production,
        "inventory": inventory,
        "sales": sales,
        "total_production": _r(sum(production.values())),
        "active_lots": active_lots,
        "margin_by_period": margin_by_period,
        "cost_by_period": cost_by_period,
        "solver": diagnostics,
        **kpis,
    }


def simulate_reactive_policy(
    data: dict[str, Any],
    *,
    capacity_factor: float,
    changeover_time: float,
    setup_cost: float,
    fixed_cost: float,
    capture_pct: float,
    buffer_pct: float,
    emergency_premium: float,
) -> dict[str, Any]:
    """Simulate reactive period-by-period production without MILP optimization."""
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

    capture_ratio = max(0.0, min(1.0, float(capture_pct) / 100.0))
    buffer_ratio = max(0.0, float(buffer_pct) / 100.0)
    changeover_f = float(changeover_time)
    setup_cost_f = float(setup_cost)
    fixed_cost_f = float(fixed_cost)
    premium_f = float(emergency_premium)

    inv = {p: _f(product_data[p]["initial_stock"]) for p in products}
    production: dict[tuple[str, int], float] = {}
    inventory: dict[tuple[str, int], float] = {}
    sales: dict[tuple[str, str, int], float] = {}
    shortage_units: dict[tuple[str, int], float] = {}
    regular_used: dict[tuple[str, int], float] = {(m, t): 0.0 for m in machines for t in periods}
    overtime_used: dict[tuple[str, int], float] = {(m, t): 0.0 for m in machines for t in periods}

    p_cost_total = 0.0
    r_cost_total = 0.0
    o_cost_total = 0.0
    h_cost_total = 0.0
    s_cost_total = 0.0
    emerg_cost_total = 0.0
    active_lots = 0
    total_rev = 0.0

    fixed_per_period = fixed_cost_f / max(1, len(periods))
    margin_by_period: dict[int, float] = {}
    cost_by_period: dict[int, float] = {}

    for t_idx, t in enumerate(periods):
        nxt = periods[t_idx + 1] if t_idx + 1 < len(periods) else None
        rem_reg = {m: _f(capacities[(m, t)][0]) * capacity_factor for m in machines}
        rem_ovt = {m: _f(capacities[(m, t)][1]) * capacity_factor for m in machines}

        t_rev = 0.0
        t_p_cost = 0.0
        t_h_cost = 0.0
        t_s_cost = 0.0
        t_emerg_cost = 0.0

        for p in products:
            req_machines = [m for m in machines if (p, m) in operation_times]
            c_dem = _f(contract_demand.get((p, t), ZERO))
            nxt_c_dem = _f(contract_demand.get((p, nxt), ZERO)) if nxt is not None else 0.0
            nc_keys = sorted([k for k in non_contract if k[0] == p and k[2] == t], key=lambda k: k[1])
            nc_targets = {k: _f(non_contract[k]["demand"]) * capture_ratio for k in nc_keys}

            target = c_dem + sum(nc_targets.values()) + buffer_ratio * nxt_c_dem
            need = max(0.0, target - inv[p])
            min_lot = _f(product_data[p]["minimum_lot"])

            if need > 1e-6 and req_machines:
                max_q = min(
                    max(0.0, (rem_reg[m] + rem_ovt[m]) - changeover_f) / _f(operation_times[(p, m)])
                    for m in req_machines
                )
                if max_q + 1e-6 >= min_lot:
                    q = min(max(need, min_lot), max_q)
                else:
                    q = 0.0
            else:
                q = 0.0

            production[(p, t)] = q
            if q > 1e-6:
                active_lots += 1
                t_s_cost += setup_cost_f
                t_p_cost += q * _f(product_data[p]["cost"])
                for m in req_machines:
                    need_time = q * _f(operation_times[(p, m)]) + changeover_f
                    use_reg = min(rem_reg[m], need_time)
                    rem_reg[m] -= use_reg
                    regular_used[(m, t)] += use_reg
                    leftover = max(0.0, need_time - use_reg)
                    use_ovt = min(rem_ovt[m], leftover)
                    rem_ovt[m] -= use_ovt
                    overtime_used[(m, t)] += use_ovt

            avail = inv[p] + q
            if avail + 1e-9 >= c_dem:
                avail -= c_dem
                short = 0.0
            else:
                short = c_dem - avail
                avail = 0.0
            shortage_units[(p, t)] = short
            t_emerg_cost += short * premium_f * _f(product_data[p]["cost"])
            t_rev += _f(contract_revenue.get((p, t), ZERO))

            for k in nc_keys:
                sold = min(avail, nc_targets[k])
                sales[k] = sold
                avail -= sold
                t_rev += sold * _f(non_contract[k]["price"])

            inv[p] = avail
            inventory[(p, t)] = avail
            t_h_cost += avail * _f(holding_cost)

        t_r_cost = sum(regular_used[(m, t)] * _f(machine_costs[m][0]) for m in machines)
        t_o_cost = sum(overtime_used[(m, t)] * _f(machine_costs[m][0] * (Decimal("1") + machine_costs[m][1])) for m in machines)
        t_cost = t_p_cost + t_r_cost + t_o_cost + t_h_cost + t_s_cost + fixed_per_period + t_emerg_cost

        total_rev += t_rev
        p_cost_total += t_p_cost
        r_cost_total += t_r_cost
        o_cost_total += t_o_cost
        h_cost_total += t_h_cost
        s_cost_total += t_s_cost
        emerg_cost_total += t_emerg_cost
        cost_by_period[t] = _r(t_cost)
        margin_by_period[t] = _r(t_rev - t_cost)

    total_cost = p_cost_total + r_cost_total + o_cost_total + h_cost_total + s_cost_total + fixed_cost_f + emerg_cost_total
    margin = total_rev - total_cost

    kpis = _compute_common_kpis(
        products=products,
        machines=machines,
        periods=periods,
        non_contract=non_contract,
        contract_demand=contract_demand,
        product_data=product_data,
        capacities=capacities,
        capacity_factor=capacity_factor,
        inventory=inventory,
        sales=sales,
        shortage_units=shortage_units,
        regular_used=regular_used,
        overtime_used=overtime_used,
    )

    return {
        "margin": _r(margin),
        "total_revenue": _r(total_rev),
        "total_cost": _r(total_cost),
        "breakdown": {
            "product": _r(p_cost_total),
            "regular": _r(r_cost_total),
            "overtime": _r(o_cost_total),
            "holding": _r(h_cost_total),
            "setup": _r(s_cost_total),
            "maintenance": _r(fixed_cost_f),
            "emergency": _r(emerg_cost_total),
        },
        "production": production,
        "inventory": inventory,
        "sales": sales,
        "total_production": _r(sum(production.values())),
        "active_lots": active_lots,
        "margin_by_period": margin_by_period,
        "cost_by_period": cost_by_period,
        "gap_note": None,
        **kpis,
    }


def build_independent_reference_plan(
    data: dict[str, Any],
    *,
    enforce_min_lot: bool = True,
    min_lot_multiplier: float = 1.0,
    maintenance_mode: str = "none",
    downtime_pct: float = 0.0,
    changeover_time: float = 0.0,
    setup_cost: float = 0.0,
    fixed_maintenance_cost: float = 0.0,
    stockout_penalty: float = 0.0,
    validate_schedule: bool = False,
    scheduling_inputs: dict[str, Any] | None = None,
    programming_window_seconds: float | None = None,
    min_optional_service_pct: float = 0.0,
    allow_optional_sales: bool = True,
) -> dict[str, Any]:
    """Build an independent academic conventional Lot-for-Lot (L4L) / FIFO month-by-month reference plan.

    Rules:
    - Never copies optimal quantities from the MILP run.
    - Uses identical dataset, scenario, initial stock, routes, capacities, costs, min-lot rule, and optional penalty.
    - Pass 1 (contract priority, catalog FIFO order): covers net contractual need of month t without multi-period pre-building.
    - Pass 2 (conventional optional fill, catalog FIFO order): uses remaining month-t capacity for month-t optional demand.
    - No external emergency purchases and no revenue on undelivered contracts; shortages are explicitly flagged.
    - When validate_schedule=True and scheduling_inputs are available, evaluates the resulting monthly quantities on the
      same DES engine in conventional FIFO order (no permutation search) for full parity with Module 09 3D.
    """
    from app.services.production_scheduling import MONTH_WINDOW, ProductionSchedulingError, evaluate_schedules, scheduling_window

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

    cap_factor = max(0.05, 1.0 - float(downtime_pct) / 100.0) if (downtime_pct > 0 and not validate_schedule) else 1.0
    window = (
        float(programming_window_seconds)
        if programming_window_seconds is not None
        else (scheduling_window(maintenance_mode, float(downtime_pct)) if validate_schedule else float(MONTH_WINDOW))
    )
    co_f = float(changeover_time)
    setup_f = float(setup_cost)
    fixed_maint_f = float(fixed_maintenance_cost)
    penalty_f = float(stockout_penalty)

    inv = {p: _f(product_data[p]["initial_stock"]) for p in products}
    production: dict[tuple[str, int], float] = {(p, t): 0.0 for p in products for t in periods}
    inventory: dict[tuple[str, int], float] = {}
    sales: dict[tuple[str, str, int], float] = {}
    shortage_units: dict[tuple[str, int], float] = {}
    delivered_contract: dict[tuple[str, int], float] = {}
    regular_used: dict[tuple[str, int], float] = {(m, t): 0.0 for m in machines for t in periods}
    overtime_used: dict[tuple[str, int], float] = {(m, t): 0.0 for m in machines for t in periods}
    active_by_pt: dict[tuple[str, int], int] = {(p, t): 0 for p in products for t in periods}
    contract_rev_by_pt: dict[tuple[str, int], float] = {}
    planned_production = {}
    completed_production = {}
    released_production = {}
    monthly_execution = {}
    des_schedules = []
    execution_errors = []
    setup_cost_by_period = {}
    repair_cost_by_period = {}

    for t in periods:
        rem_total: dict[str, float] = {}
        for m in machines:
            reg_c = _f(capacities[(m, t)][0]) * cap_factor
            ovt_c = _f(capacities[(m, t)][1]) * cap_factor
            cap_m = reg_c + ovt_c
            if validate_schedule:
                cap_m = min(cap_m, window)
            rem_total[m] = cap_m

        active_machines_count: dict[str, int] = {m: 0 for m in machines}
        q_t: dict[str, float] = {p: 0.0 for p in products}

        def _try_add(p: str, extra_need: float) -> float:
            if extra_need <= 1e-6:
                return 0.0
            req_m = [m for m in machines if (p, m) in operation_times]
            if not req_m:
                return 0.0
            already_active = q_t[p] > 1e-6
            # Approximate changeover reserve for additional distinct product on a machine
            max_add = float("inf")
            for m in req_m:
                co_add = (co_f if (not already_active and active_machines_count[m] >= 1) else 0.0) if validate_schedule else (co_f if not already_active else 0.0)
                avail_m = max(0.0, rem_total[m] - co_add)
                max_add = min(max_add, avail_m / _f(operation_times[(p, m)]))
            min_lot = (_f(product_data[p]["minimum_lot"]) * float(min_lot_multiplier)) if (enforce_min_lot and not already_active) else 0.0
            if max_add + 1e-6 < min_lot:
                return 0.0
            added = min(max(extra_need, min_lot), max_add)
            if added <= 1e-6:
                return 0.0
            for m in req_m:
                co_add = (co_f if (not already_active and active_machines_count[m] >= 1) else 0.0) if validate_schedule else (co_f if not already_active else 0.0)
                rem_total[m] = max(0.0, rem_total[m] - (added * _f(operation_times[(p, m)]) + co_add))
                if not already_active:
                    active_machines_count[m] += 1
            q_t[p] += added
            return added

        # Pass 1: contractual requirements in catalog order
        for p in products:
            c_dem = _f(contract_demand.get((p, t), ZERO))
            c_need = max(0.0, c_dem - inv[p])
            _try_add(p, c_need)

        # Pass 2: conventional optional demand fill in catalog order (no margin sorting, no lookahead)
        for p in products:
            c_dem = _f(contract_demand.get((p, t), ZERO))
            nc_keys = sorted([k for k in non_contract if k[0] == p and k[2] == t], key=lambda k: k[1])
            opt_dem = sum(_f(non_contract[k]["demand"]) for k in nc_keys) if allow_optional_sales else 0.0
            avail_after_contract = max(0.0, inv[p] + q_t[p] - c_dem)
            opt_need = max(0.0, opt_dem - avail_after_contract)
            _try_add(p, opt_need)

        # Observe the monthly deadline BEFORE allocating sales or carrying finished inventory.
        execution = None
        if validate_schedule and scheduling_inputs is not None:
            try:
                evaluated = evaluate_schedules(
                    scheduling_inputs, {t: q_t}, capacities, machine_costs,
                    changeover=co_f, setup_cost=setup_f, maintenance_mode=maintenance_mode,
                    downtime_pct=float(downtime_pct), mode="conventional",
                )
                if len(evaluated) != 1 or evaluated[0].get("failed"):
                    raise ProductionSchedulingError("La referencia no devolvió una evaluación mensual válida.")
                execution = evaluated[0]
                if any(q > 1e-6 for q in q_t.values()) and "completedByProduct" not in execution:
                    raise ProductionSchedulingError("Falta el desglose de producción terminada al cierre.")
                des_schedules.append(execution)
            except ProductionSchedulingError as error:
                execution_errors.append(f"P{t}: {error}")
        elif validate_schedule:
            execution_errors.append(f"P{t}: faltan rutas de simulación.")
        monthly_execution[t] = execution
        for p in products:
            planned_production[(p, t)] = q_t[p]
            # Fail closed: an unverified DES plan cannot create delivered meters.
            completed_production[(p, t)] = (
                float(execution.get("completedByProduct", {}).get(p, 0)) if execution is not None
                else (0.0 if validate_schedule else q_t[p])
            )
            released_production[(p, t)] = (
                float(execution.get("releasedByProduct", {}).get(p, 0)) if execution is not None
                else (q_t[p] if not validate_schedule else 0.0)
            )
        setup_cost_by_period[t] = float(execution.get("setupCost", 0)) if execution is not None else sum(q > 1e-6 for q in q_t.values()) * setup_f
        repair_cost_by_period[t] = float(execution.get("repairCost", 0)) if execution is not None else 0.0

        # Only finished goods available at the deadline may satisfy this month's demand.
        for p in products:
            q = completed_production[(p, t)]
            production[(p, t)] = q
            active_by_pt[(p, t)] = 1 if q > 1e-6 else 0
            c_dem = _f(contract_demand.get((p, t), ZERO))
            c_rev = _f(contract_revenue.get((p, t), ZERO))
            avail = inv[p] + q
            delivered = min(avail, c_dem)
            delivered_contract[(p, t)] = delivered
            short = max(0.0, c_dem - delivered)
            shortage_units[(p, t)] = short
            contract_rev_by_pt[(p, t)] = (c_rev * (delivered / c_dem)) if c_dem > 1e-9 else c_rev
            avail = max(0.0, avail - delivered)

            nc_keys = sorted([k for k in non_contract if k[0] == p and k[2] == t], key=lambda k: k[1])
            for k in nc_keys:
                sold = min(avail, _f(non_contract[k]["demand"])) if allow_optional_sales else 0.0
                sales[k] = sold
                avail = max(0.0, avail - sold)

            inv[p] = avail
            inventory[(p, t)] = avail

        # Aggregate machine regular/overtime split (overridden below by DES when validate_schedule=True)
        for m in machines:
            req_p = [p for p in products if (p, m) in operation_times and production[(p, t)] > 1e-6]
            proc_time = sum(production[(p, t)] * _f(operation_times[(p, m)]) for p in req_p)
            co_time = (max(0, len(req_p) - 1) * co_f) if validate_schedule else (len(req_p) * co_f)
            total_m = proc_time + co_time
            reg_cap = _f(capacities[(m, t)][0]) * cap_factor
            use_reg = min(reg_cap, total_m)
            use_ovt = max(0.0, total_m - use_reg)
            regular_used[(m, t)] = use_reg
            overtime_used[(m, t)] = use_ovt
            if execution is not None:
                usage = execution.get("usage", {}).get(m, {})
                regular_used[(m, t)] = float(usage.get("regular", 0))
                overtime_used[(m, t)] = float(usage.get("overtime", 0))

    # If integrated mode with scheduling inputs, evaluate the exact same DES engine in conventional FIFO order
    des_evaluated = validate_schedule and len(des_schedules) == len(periods) and not execution_errors
    repair_cost_total = sum(repair_cost_by_period.values())

    # Common economic evaluation
    total_contract_rev = sum(contract_rev_by_pt.values())
    total_opt_rev = sum(sales[k] * _f(non_contract[k]["price"]) for k in non_contract)
    total_rev = total_contract_rev + total_opt_rev
    # Academic period expense: released meters (including unfinished WIP), never a fabricated WIP resale value.
    p_cost_total = sum(released_production[(p, t)] * _f(product_data[p]["cost"]) for p in products for t in periods)
    r_cost_total = sum(regular_used[(m, t)] * _f(machine_costs[m][0]) for m in machines for t in periods)
    o_cost_total = sum(overtime_used[(m, t)] * _f(machine_costs[m][0] * (Decimal("1") + machine_costs[m][1])) for m in machines for t in periods)
    h_cost_total = sum(inventory[(p, t)] * _f(holding_cost) for p in products for t in periods)
    s_cost_total = sum(setup_cost_by_period.values())
    maint_total = fixed_maint_f + repair_cost_total
    total_cost = p_cost_total + r_cost_total + o_cost_total + h_cost_total + s_cost_total + maint_total
    modeled_margin = total_rev - total_cost
    optional_penalty_pn = sum(
        max(0.0, _f(non_contract[k]["demand"]) - sales.get(k, 0.0)) * penalty_f
        for k in non_contract
    ) if penalty_f > 0 else 0.0
    effective_objective_zef = modeled_margin - optional_penalty_pn

    fixed_per_period = fixed_maint_f / max(1, len(periods))
    margin_by_period: dict[int, float] = {}
    cost_by_period: dict[int, float] = {}
    des_by_period = {int(m["period"]): m for m in des_schedules}
    monthly_plans: list[dict[str, Any]] = []
    for t in periods:
        rev_c_t = sum(contract_rev_by_pt[(p, t)] for p in products)
        rev_o_t = sum(sales[k] * _f(non_contract[k]["price"]) for k in non_contract if k[2] == t)
        rev_t = rev_c_t + rev_o_t
        cost_t = (
            sum(released_production[(p, t)] * _f(product_data[p]["cost"]) + inventory[(p, t)] * _f(holding_cost) for p in products)
            + sum(
                regular_used[(m, t)] * _f(machine_costs[m][0])
                + overtime_used[(m, t)] * _f(machine_costs[m][0] * (Decimal("1") + machine_costs[m][1]))
                for m in machines
            )
            + setup_cost_by_period[t]
            + repair_cost_by_period[t]
            + fixed_per_period
        )
        cost_by_period[t] = _r(cost_t)
        margin_by_period[t] = _r(rev_t - cost_t)
        des_m = des_by_period.get(t)
        monthly_plans.append({
            "period": t,
            "production": {p: _r(production[(p, t)], 4) for p in products},
            "total_production": _r(sum(production[(p, t)] for p in products)),
            "planned_production": {p: _r(planned_production[(p, t)], 4) for p in products},
            "completed_production": {p: _r(completed_production[(p, t)], 4) for p in products},
            "released_production": {p: _r(released_production[(p, t)], 4) for p in products},
            "work_in_process": (des_m or {}).get("workInProcessByProduct", {}),
            "late_production": (des_m or {}).get("lateByProduct", {}),
            "unreleased_production": {p: _r(max(0, planned_production[(p, t)] - released_production[(p, t)]), 4) for p in products},
            "contract_demand": _r(sum(_f(contract_demand.get((p, t), ZERO)) for p in products)),
            "contract_delivered": _r(sum(delivered_contract[(p, t)] for p in products)),
            "contract_shortage": _r(sum(shortage_units[(p, t)] for p in products)),
            "optional_sales": _r(sum(sales[k] for k in non_contract if k[2] == t)),
            "ending_inventory": _r(sum(inventory[(p, t)] for p in products)),
            "period_revenue": _r(rev_t),
            "period_cost": _r(cost_t),
            "period_margin": _r(rev_t - cost_t),
            "schedule": {
                "horizon": des_m["horizon"],
                "completion": des_m.get("completion", 0),
                "completed_within_horizon": des_m.get("completedWithinHorizon", True),
                "finished_within_horizon": des_m.get("finishedWithinHorizon", 0),
                "overrun_seconds": des_m.get("overrunSeconds", 0),
                "config": des_m.get("config"),
                "setup_cost": des_m.get("setupCost", 0),
                "repair_cost": des_m.get("repairCost", 0),
                "breakdowns": des_m.get("breakdowns", 0),
                "changeovers": des_m.get("changeovers", 0),
            } if des_m else None,
        })

    total_contract_dem = sum(_f(contract_demand.get((p, t), ZERO)) for p in products for t in periods)
    total_contract_short = sum(shortage_units.values())
    contract_fulfillment_pct = _r(
        max(0.0, total_contract_dem - total_contract_short) / total_contract_dem * 100.0
        if total_contract_dem > 1e-9 else 100.0
    )
    contracts_fulfilled = total_contract_short <= 1e-6
    finishes = (not validate_schedule) or (des_evaluated and all(m.get("completedWithinHorizon", False) for m in des_schedules))
    capacity_ok = all(regular_used[(m, t)] <= _f(capacities[(m, t)][0]) * cap_factor + 1e-6
                      and overtime_used[(m, t)] <= _f(capacities[(m, t)][1]) * cap_factor + 1e-6
                      for m in machines for t in periods)
    lot_ok = all(q <= 1e-6 or not enforce_min_lot or q + 1e-6 >= _f(product_data[p]["minimum_lot"]) * min_lot_multiplier
                 for (p, _), q in planned_production.items())
    optional_required = sum(_f(v["demand"]) for v in non_contract.values()) * min_optional_service_pct / 100
    optional_ok = sum(sales.values()) + 1e-6 >= optional_required
    equivalent = contracts_fulfilled and finishes and capacity_ok and lot_ok and optional_ok and (des_evaluated or not validate_schedule)
    checks = {"des_required": validate_schedule, "des_evaluated": des_evaluated, "within_window": finishes,
              "capacity_satisfied": capacity_ok, "minimum_lots_satisfied": lot_ok,
              "optional_service_satisfied": optional_ok, "optional_service_required_m": _r(optional_required),
              "contracts_fulfilled": contracts_fulfilled}
    reasons = {"within_window": "finalización fuera de la ventana mensual", "capacity_satisfied": "capacidad excedida",
               "minimum_lots_satisfied": "lote mínimo incumplido", "optional_service_satisfied": "servicio opcional mínimo incumplido",
               "contracts_fulfilled": "contratos no cubiertos al cierre"}
    note = ("Comparación equivalente bajo las restricciones verificadas." if equivalent else
            "Comparación no equivalente: " + ", ".join(label for key, label in reasons.items() if not checks[key])
            + ("; evaluación DES incompleta" if validate_schedule and not des_evaluated else ""))

    kpis = _compute_common_kpis(
        products=products,
        machines=machines,
        periods=periods,
        non_contract=non_contract,
        contract_demand=contract_demand,
        product_data=product_data,
        capacities=capacities,
        capacity_factor=cap_factor,
        inventory=inventory,
        sales=sales,
        shortage_units=shortage_units,
        regular_used=regular_used,
        overtime_used=overtime_used,
    )

    return {
        "policy_name": "Referencia académica convencional (L4L mes a mes + despacho FIFO, sin MILP)",
        "des_evaluated": des_evaluated,
        "execution_errors": execution_errors,
        "validation_checks": checks,
        "accounting_policy": "Solo se venden metros terminados al cierre. El costo unitario de metros liberados se reconoce como gasto académico del período. WIP y producción tardía son diagnósticos, no stock vendible ni reposición automática; no se certifica un horizonte rodante con WIP entre meses.",
        "total_planned_production": _r(sum(planned_production.values())),
        "total_work_in_process": _r(sum(sum((m or {}).get("workInProcessByProduct", {}).values()) for m in monthly_execution.values())),
        "total_late_production": _r(sum(sum((m or {}).get("lateByProduct", {}).values()) for m in monthly_execution.values())),
        "margin": _r(modeled_margin),
        "effective_objective_zef": _r(effective_objective_zef),
        "optional_penalty_pn": _r(optional_penalty_pn),
        "total_revenue": _r(total_rev),
        "contract_revenue": _r(total_contract_rev),
        "non_contract_revenue": _r(total_opt_rev),
        "total_cost": _r(total_cost),
        "breakdown": {
            "product": _r(p_cost_total),
            "regular": _r(r_cost_total),
            "overtime": _r(o_cost_total),
            "holding": _r(h_cost_total),
            "setup": _r(s_cost_total),
            "maintenance": _r(maint_total),
            "maintenance_fixed": _r(fixed_maint_f),
            "maintenance_repair": _r(repair_cost_total),
            "emergency": 0.0,
        },
        "contracts_fulfilled": contracts_fulfilled,
        "contract_shortage_units": _r(total_contract_short),
        "contract_fulfillment_pct": contract_fulfillment_pct,
        "comparable_at_full_contract_service": equivalent,
        "comparability_note": note,
        "production": production,
        "inventory": inventory,
        "sales": sales,
        "total_production": _r(sum(production.values())),
        "active_lots": sum(active_by_pt.values()),
        "margin_by_period": margin_by_period,
        "cost_by_period": cost_by_period,
        "monthly_plans": monthly_plans,
        **kpis,
    }

