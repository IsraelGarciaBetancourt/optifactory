"""Reusable scenario MILP margin solver and heuristic reactive policy simulator."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from pyomo.environ import Binary, ConcreteModel, Constraint, NonNegativeReals, Objective, Set, SolverFactory, Var, maximize, value
from pyomo.opt import TerminationCondition
from pyomo.contrib.solver.common.util import NoFeasibleSolutionError

from app.services.operational_assumptions import OVERSTOCK_COVERAGE_RATIO
from app.services.production_optimization import OptimizationSolveError, ZERO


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

    solver = SolverFactory("highs")
    solver.options["time_limit"] = time_limit
    solver.options["mip_rel_gap"] = 0.002
    loaded = True
    try:
        res = solver.solve(model, tee=False)
    except NoFeasibleSolutionError:
        loaded = False
        res = solver.solve(model, tee=False, load_solutions=False)

    termination = res.solver.termination_condition
    has_feasible = loaded and value(model.objective, exception=False) is not None
    if not has_feasible or termination not in (
        TerminationCondition.optimal,
        TerminationCondition.feasible,
        TerminationCondition.maxTimeLimit,
    ):
        raise OptimizationSolveError(f"HiGHS no encontró solución factible en scenario_solver: {termination}.")

    gap_note = (
        f"Solución factible dentro del límite de {time_limit} s (terminación: {termination})."
        if termination != TerminationCondition.optimal
        else None
    )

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
        "gap_note": gap_note,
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
