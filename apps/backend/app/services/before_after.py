"""Before-vs-After ("Antes / Práctica Actual" vs "Ahora / OptiFactory") 4-step bridge service."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.services.operational_assumptions import (
    CHANGEOVER_TIME_IMPROVED,
    CHANGEOVER_TIME_PRESENT,
    EMERGENCY_PURCHASE_PREMIUM,
    MAINTENANCE_PROFILES,
    REACTIVE_BUFFER_PCT,
    REACTIVE_CAPTURE_PCT,
    SETUP_COST_PER_LOT,
)
from app.services.production_optimization import (
    OptimizationInputError,
    _decode_model_data,
    _load_model_data,
    get_optimization_run,
)
from app.services.production_scheduling import ProductionSchedulingError, load_scheduling_inputs, compute_engine_fingerprint
from app.services.scenario_solver import (
    build_independent_reference_plan,
    simulate_reactive_policy,
    solve_margin_plan,
)


def _r(val: float | Decimal, digits: int = 2) -> float:
    return round(float(val), digits)


def _extract_principal_run_evaluation(
    run: Any,
    data: dict[str, Any],
) -> dict[str, Any]:
    """Extract 'Después (Corrida principal)' strictly from the persisted OptimizationRun without re-solving."""
    summary = dict(run.result_summary or {})
    snapshot = dict(run.input_snapshot or {})
    periods: list[int] = data["periods"]
    model_options = dict(snapshot.get("model_options") or {})
    validate_schedule = bool(model_options.get("validate_schedule", False) or snapshot.get("production_schedule"))
    optimization_mode = str(summary.get("optimization_mode") or ("integrated" if validate_schedule else "legacy"))

    total_revenue = _r(float(summary.get("total_revenue", 0.0)))
    total_cost = _r(float(summary.get("total_cost", 0.0)))
    modeled_margin = _r(float(summary.get("effective_margin_mseq", summary.get("modeled_margin", 0.0))))
    effective_zef = _r(float(summary.get("effective_objective_zef", run.objective_value or modeled_margin)))
    aggregate_ma = _r(float(summary.get("aggregate_margin_ma", modeled_margin)))
    aggregate_za = _r(float(summary.get("aggregate_objective_za", effective_zef)))
    optional_pn = _r(float(summary.get("optional_penalty_pn", summary.get("stockout_penalty_cost", 0.0))))
    maint_fixed = _r(float(summary.get("maintenance_fixed_cost", summary.get("maintenance_cost", 0.0))))
    maint_repair = _r(float(summary.get("maintenance_repair_cost", 0.0)))
    maint_total = _r(float(summary.get("maintenance_cost", maint_fixed + maint_repair)))
    setup_cost_val = _r(float(summary.get("setup_cost", 0.0)))
    fixed_per_period = maint_fixed / max(1, len(periods))

    sched_by_period = {int(item["period"]): item for item in (snapshot.get("production_schedule") or [])}
    prod_rows_by_t: dict[int, list[Any]] = {t: [] for t in periods}
    for row in getattr(run, "product_plans", []) or []:
        if int(row.period) in prod_rows_by_t:
            prod_rows_by_t[int(row.period)].append(row)
    mach_rows_by_t: dict[int, list[Any]] = {t: [] for t in periods}
    for row in getattr(run, "machine_plans", []) or []:
        if int(row.period) in mach_rows_by_t:
            mach_rows_by_t[int(row.period)].append(row)
    sales_rows_by_t: dict[int, list[Any]] = {t: [] for t in periods}
    for row in getattr(run, "market_sales", []) or []:
        if int(row.period) in sales_rows_by_t:
            sales_rows_by_t[int(row.period)].append(row)

    setup_per_lot = float(model_options.get("setup_cost_per_lot", 0.0))
    margin_by_period: dict[int, float] = {}
    cost_by_period: dict[int, float] = {}
    unmet_by_period: dict[int, float] = {}
    inventory_by_period: dict[int, float] = {}
    monthly_plans: list[dict[str, Any]] = []
    for t in periods:
        p_rows = prod_rows_by_t[t]
        m_rows = mach_rows_by_t[t]
        s_rows = sales_rows_by_t[t]
        sched_m = sched_by_period.get(t)
        rev_t = sum(float(r.contract_revenue) + float(r.non_contract_revenue) for r in p_rows)
        p_cost_t = sum(float(r.product_cost) + float(r.holding_cost) for r in p_rows)
        m_cost_t = sum(float(r.machine_cost) for r in m_rows)
        if sched_m is not None:
            setup_t = float(sched_m.get("setup_cost", 0.0))
            repair_t = float(sched_m.get("repair_cost", 0.0))
        else:
            active_t = sum(1 for r in p_rows if float(r.production) > 1e-6)
            setup_t = active_t * setup_per_lot
            repair_t = 0.0
        cost_t = p_cost_t + m_cost_t + setup_t + repair_t + fixed_per_period
        unmet_t = sum(max(0.0, float(r.available_demand) - float(r.accepted_sales)) for r in s_rows)
        inv_t = sum(float(r.ending_inventory) for r in p_rows)
        cost_by_period[t] = _r(cost_t)
        margin_by_period[t] = _r(rev_t - cost_t)
        unmet_by_period[t] = _r(unmet_t)
        inventory_by_period[t] = _r(inv_t)
        monthly_plans.append({
            "period": t,
            "production": {str(r.product_code): _r(float(r.production), 4) for r in p_rows},
            "total_production": _r(sum(float(r.production) for r in p_rows)),
            "contract_demand": _r(sum(float(r.contract_demand) for r in p_rows)),
            "contract_delivered": _r(sum(float(r.contract_demand) for r in p_rows)),
            "contract_shortage": 0.0,
            "optional_sales": _r(sum(float(r.non_contract_sales) for r in p_rows)),
            "ending_inventory": _r(inv_t),
            "period_revenue": _r(rev_t),
            "period_cost": _r(cost_t),
            "period_margin": _r(rev_t - cost_t),
            "schedule": sched_m,
        })

    return {
        "run_id": str(run.id),
        "dataset_id": str(run.dataset_id),
        "optimization_mode": optimization_mode,
        "solver_status": run.solver_status,
        "engine_fingerprint": summary.get("engine_fingerprint") or snapshot.get("engine_fingerprint"),
        "schedule_certificate": summary.get("schedule_certificate"),
        "margin": modeled_margin,
        "effective_objective_zef": effective_zef,
        "aggregate_margin_ma": aggregate_ma,
        "aggregate_objective_za": aggregate_za,
        "optional_penalty_pn": optional_pn,
        "total_revenue": total_revenue,
        "contract_revenue": _r(float(summary.get("contract_revenue", 0.0))),
        "non_contract_revenue": _r(float(summary.get("non_contract_revenue", 0.0))),
        "total_cost": total_cost,
        "product_cost": _r(float(summary.get("product_cost", 0.0))),
        "regular_machine_cost": _r(float(summary.get("regular_machine_cost", 0.0))),
        "overtime_machine_cost": _r(float(summary.get("overtime_machine_cost", 0.0))),
        "holding_cost": _r(float(summary.get("holding_cost", 0.0))),
        "maintenance_breakdown_cost": maint_total,
        "maintenance_fixed_cost": maint_fixed,
        "maintenance_repair_cost": maint_repair,
        "setup_cost": setup_cost_val,
        "emergency_outsourcing_cost": 0.0,
        "contracts_fulfilled": True,
        "contract_shortage_units": 0.0,
        "contract_fulfillment_pct": 100.0,
        "stockout_unmet_units": _r(float(summary.get("unmet_optional_demand", 0.0))),
        "stockout_opportunity_cost": _r(float(summary.get("stockout_opportunity_cost", 0.0))),
        "overstock_units": _r(float(summary.get("overstock_units", 0.0))),
        "total_production": _r(float(summary.get("total_production", 0.0))),
        "non_contract_sales": _r(float(summary.get("non_contract_sales_accepted", 0.0))),
        "service_rate_pct": _r(float(summary.get("non_contract_service_rate_pct", 0.0))),
        "max_utilization_pct": _r(float(summary.get("max_machine_utilization_pct", 0.0))),
        "active_lots": int(summary.get("active_lots_count", 0)),
        "margin_by_period": margin_by_period,
        "cost_by_period": cost_by_period,
        "unmet_by_period": unmet_by_period,
        "inventory_by_period": inventory_by_period,
        "monthly_plans": monthly_plans,
    }


def _to_before_after_metrics(res: dict[str, Any]) -> dict[str, Any]:
    bd = res["breakdown"]
    return {
        "margin": res["margin"],
        "total_revenue": res["total_revenue"],
        "total_cost": res["total_cost"],
        "product_cost": bd["product"],
        "regular_machine_cost": bd["regular"],
        "overtime_machine_cost": bd["overtime"],
        "holding_cost": bd["holding"],
        "maintenance_breakdown_cost": bd["maintenance"],
        "setup_cost": bd["setup"],
        "emergency_outsourcing_cost": bd["emergency"],
        "stockout_unmet_units": res["unmet_units"],
        "stockout_opportunity_cost": res["stockout_opportunity_cost"],
        "overstock_units": res["overstock_units"],
        "total_production": res["total_production"],
        "non_contract_sales": res["non_contract_sales"],
        "service_rate_pct": res["service_rate_pct"],
        "max_utilization_pct": res["max_utilization_pct"],
        "active_lots": res["active_lots"],
        "solver": res.get("solver"),
    }


def _step_summary(key: str, label: str, res: dict[str, Any]) -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "margin": res["margin"],
        "total_revenue": res["total_revenue"],
        "total_cost": res["total_cost"],
        "service_rate_pct": res["service_rate_pct"],
        "unmet_units": res["unmet_units"],
        "overstock_units": res["overstock_units"],
        "max_utilization_pct": res["max_utilization_pct"],
        "active_lots": res["active_lots"],
    }


def build_before_after_comparison(
    db: Session,
    run_id: UUID,
    *,
    present_downtime_pct: Decimal = MAINTENANCE_PROFILES["corrective"]["downtime_pct"],
    present_changeover_time: Decimal = CHANGEOVER_TIME_PRESENT,
    present_setup_cost: Decimal = SETUP_COST_PER_LOT,
    present_corrective_cost_per_machine: Decimal = MAINTENANCE_PROFILES["corrective"]["cost_per_machine"],
    present_overstock_buffer_pct: Decimal = REACTIVE_BUFFER_PCT,
    present_commercial_capture_pct: Decimal = REACTIVE_CAPTURE_PCT,
) -> dict[str, Any]:
    run = get_optimization_run(db, run_id)
    if run is None or run.status != "succeeded":
        raise OptimizationInputError("Selecciona una optimización completada para comparar Antes vs. Ahora.")

    snapshot = run.input_snapshot or {}
    data = _decode_model_data(snapshot["model_data"]) if snapshot.get("model_data") else _load_model_data(db, run)

    n_machines = len(data["machines"])
    periods: list[int] = data["periods"]

    cap_present = max(0.05, 1.0 - float(present_downtime_pct) / 100.0)
    co_present = float(present_changeover_time)
    setup_f = float(present_setup_cost)
    corr_fixed = n_machines * float(present_corrective_cost_per_machine)

    pred_downtime_pct = float(MAINTENANCE_PROFILES["predictive"]["downtime_pct"])
    cap_pred = max(cap_present, max(0.05, 1.0 - pred_downtime_pct / 100.0))
    pred_fixed = n_machines * float(MAINTENANCE_PROFILES["predictive"]["cost_per_machine"])
    co_improved = min(co_present, float(CHANGEOVER_TIME_IMPROVED))

    # A: Antes (práctica actual - política reactiva heurística, sin MILP)
    step_a = simulate_reactive_policy(
        data,
        capacity_factor=cap_present,
        changeover_time=co_present,
        setup_cost=setup_f,
        fixed_cost=corr_fixed,
        capture_pct=float(present_commercial_capture_pct),
        buffer_pct=float(present_overstock_buffer_pct),
        emergency_premium=float(EMERGENCY_PURCHASE_PREMIUM),
    )

    # B: + Optimización (MILP bajo las mismas condiciones operativas de A)
    step_b = solve_margin_plan(
        data,
        capacity_factor=cap_present,
        changeover_time=co_present,
        setup_cost=setup_f,
        fixed_cost=corr_fixed,
    )

    # C: + Mantenimiento predictivo (MILP con menor downtime y programa predictivo)
    step_c = solve_margin_plan(
        data,
        capacity_factor=cap_pred,
        changeover_time=co_present,
        setup_cost=setup_f,
        fixed_cost=pred_fixed,
    )

    # D: Ahora (OptiFactory + SMED: reduce changeover manteniendo predictivo)
    step_d = solve_margin_plan(
        data,
        capacity_factor=cap_pred,
        changeover_time=co_improved,
        setup_cost=setup_f,
        fixed_cost=pred_fixed,
    )

    present_metrics = _to_before_after_metrics(step_a)
    optimized_metrics = _to_before_after_metrics(step_d)

    eff_opt = _r(step_b["margin"] - step_a["margin"])
    eff_maint = _r(step_c["margin"] - step_b["margin"])
    eff_smed = _r(step_d["margin"] - step_c["margin"])

    steps = [
        _step_summary("A", "Antes (práctica actual)", step_a),
        _step_summary("B", "+ Optimización (MILP)", step_b),
        _step_summary("C", "+ Mantenimiento predictivo", step_c),
        _step_summary("D", "Ahora (OptiFactory + SMED)", step_d),
    ]
    bridge = [
        {"label": "Optimizar decisiones", "value": eff_opt},
        {"label": "Mantenimiento predictivo", "value": eff_maint},
        {"label": "Reducción tiempo de cambio", "value": eff_smed},
    ]

    period_comparison = [
        {
            "period": t,
            "present_margin": step_a["margin_by_period"][t],
            "optimized_margin": step_d["margin_by_period"][t],
            "present_cost": step_a["cost_by_period"][t],
            "optimized_cost": step_d["cost_by_period"][t],
            "present_unmet_demand": step_a["unmet_by_period"][t],
            "optimized_unmet_demand": step_d["unmet_by_period"][t],
            "present_inventory": step_a["inventory_by_period"][t],
            "optimized_inventory": step_d["inventory_by_period"][t],
        }
        for t in periods
    ]

    cost_bridge = [
        {"category": "Producto", "present": present_metrics["product_cost"], "optimized": optimized_metrics["product_cost"], "difference": _r(optimized_metrics["product_cost"] - present_metrics["product_cost"])},
        {"category": "Máquina regular", "present": present_metrics["regular_machine_cost"], "optimized": optimized_metrics["regular_machine_cost"], "difference": _r(optimized_metrics["regular_machine_cost"] - present_metrics["regular_machine_cost"])},
        {"category": "Tiempo extra", "present": present_metrics["overtime_machine_cost"], "optimized": optimized_metrics["overtime_machine_cost"], "difference": _r(optimized_metrics["overtime_machine_cost"] - present_metrics["overtime_machine_cost"])},
        {"category": "Almacenamiento", "present": present_metrics["holding_cost"], "optimized": optimized_metrics["holding_cost"], "difference": _r(optimized_metrics["holding_cost"] - present_metrics["holding_cost"])},
        {"category": "Mantenimiento / Paradas", "present": present_metrics["maintenance_breakdown_cost"], "optimized": optimized_metrics["maintenance_breakdown_cost"], "difference": _r(optimized_metrics["maintenance_breakdown_cost"] - present_metrics["maintenance_breakdown_cost"])},
        {"category": "Setup / Cambios", "present": present_metrics["setup_cost"], "optimized": optimized_metrics["setup_cost"], "difference": _r(optimized_metrics["setup_cost"] - present_metrics["setup_cost"])},
        {"category": "Emergencias / Outsourcing", "present": present_metrics["emergency_outsourcing_cost"], "optimized": optimized_metrics["emergency_outsourcing_cost"], "difference": _r(optimized_metrics["emergency_outsourcing_cost"] - present_metrics["emergency_outsourcing_cost"])},
        {"category": "Costo oportunidad stockout", "present": present_metrics["stockout_opportunity_cost"], "optimized": optimized_metrics["stockout_opportunity_cost"], "difference": _r(optimized_metrics["stockout_opportunity_cost"] - present_metrics["stockout_opportunity_cost"])},
    ]

    margin_gain = _r(optimized_metrics["margin"] - present_metrics["margin"])
    margin_imp_pct = _r(margin_gain / present_metrics["margin"] * 100.0) if present_metrics["margin"] > 0 else None
    cost_red = _r(present_metrics["total_cost"] - optimized_metrics["total_cost"])
    rev_gain = _r(optimized_metrics["total_revenue"] - present_metrics["total_revenue"])
    stockout_red = _r(present_metrics["stockout_opportunity_cost"] - optimized_metrics["stockout_opportunity_cost"])
    service_gain = _r(optimized_metrics["service_rate_pct"] - present_metrics["service_rate_pct"])
    roi_pct = _r(margin_gain / max(1.0, optimized_metrics["total_cost"]) * 100.0)

    sign = "+" if margin_gain >= 0 else ""
    pitch_headline = (
        f"Antes (práctica reactiva): ${present_metrics['margin']:,.2f} · "
        f"Ahora (OptiFactory): ${optimized_metrics['margin']:,.2f} · "
        f"Diferencia de margen modelado: {sign}${margin_gain:,.2f} "
        f"(MILP ${eff_opt:+,.2f} | Mant. ${eff_maint:+,.2f} | Cambio SMED ${eff_smed:+,.2f})"
    )

    summary = run.result_summary or {}
    base_run_margin = _r(float(summary.get("modeled_margin", 0.0)))

    # --- Comparación Principal (Fuente única de verdad: Corrida principal persistida vs. Referencia académica independiente) ---
    after_principal = _extract_principal_run_evaluation(run, data)
    model_options = dict(snapshot.get("model_options") or {})
    validate_schedule_principal = after_principal["optimization_mode"] == "integrated"
    scheduling_inputs = snapshot.get("scheduling_inputs")
    if validate_schedule_principal and scheduling_inputs is None:
        try:
            scheduling_inputs = load_scheduling_inputs(db, run.dataset_id, data)
        except ProductionSchedulingError:
            scheduling_inputs = None

    before_ref_raw = build_independent_reference_plan(
        data,
        enforce_min_lot=bool(model_options.get("enforce_min_lot", True)),
        min_lot_multiplier=float(model_options.get("min_lot_multiplier", 1.0)),
        maintenance_mode=str(summary.get("maintenance_mode", model_options.get("maintenance_mode", "none"))),
        downtime_pct=float(summary.get("downtime_pct_applied", model_options.get("downtime_pct", 0.0))),
        changeover_time=float(model_options.get("changeover_time_per_lot", 0.0)),
        setup_cost=float(model_options.get("setup_cost_per_lot", 0.0)),
        fixed_maintenance_cost=after_principal["maintenance_fixed_cost"],
        stockout_penalty=float(model_options.get("stockout_penalty", 0.0)),
        validate_schedule=validate_schedule_principal,
        scheduling_inputs=scheduling_inputs,
        programming_window_seconds=snapshot.get("programming_window_seconds"),
        min_optional_service_pct=float(model_options.get("min_optional_service_pct", 0)) if snapshot.get("plan_type") != "contract_only" else 0.0,
        allow_optional_sales=snapshot.get("plan_type") != "contract_only",
    )
    before_reference = {
        **_to_before_after_metrics(before_ref_raw),
        "policy_name": before_ref_raw["policy_name"],
        "des_evaluated": before_ref_raw["des_evaluated"],
        "effective_objective_zef": before_ref_raw["effective_objective_zef"],
        "optional_penalty_pn": before_ref_raw["optional_penalty_pn"],
        "contract_revenue": before_ref_raw["contract_revenue"],
        "non_contract_revenue": before_ref_raw["non_contract_revenue"],
        "maintenance_fixed_cost": before_ref_raw["breakdown"]["maintenance_fixed"],
        "maintenance_repair_cost": before_ref_raw["breakdown"]["maintenance_repair"],
        "contracts_fulfilled": before_ref_raw["contracts_fulfilled"],
        "contract_shortage_units": before_ref_raw["contract_shortage_units"],
        "contract_fulfillment_pct": before_ref_raw["contract_fulfillment_pct"],
        "comparable_at_full_contract_service": before_ref_raw["comparable_at_full_contract_service"],
        "comparability_note": before_ref_raw["comparability_note"],
        "monthly_plans": before_ref_raw["monthly_plans"],
        "validation_checks": before_ref_raw["validation_checks"],
        "execution_errors": before_ref_raw["execution_errors"],
        "accounting_policy": before_ref_raw["accounting_policy"],
        "total_planned_production": before_ref_raw["total_planned_production"],
        "total_work_in_process": before_ref_raw["total_work_in_process"],
        "total_late_production": before_ref_raw["total_late_production"],
    }

    saved_months = snapshot.get("production_schedule") or []
    after_schedule_verified = (validate_schedule_principal and len(saved_months) == len(periods)
                               and all(m.get("completion", float("inf")) <= m.get("horizon", 0) + 1e-6 for m in saved_months)
                               and all(float(r.regular_used) <= float(r.regular_capacity) + 1e-6
                                       and float(r.overtime_used) <= float(r.overtime_capacity) + 1e-6 for r in run.machine_plans))
    same_engine = snapshot.get("engine_fingerprint") == compute_engine_fingerprint()
    same_evaluator = before_reference["des_evaluated"] and after_schedule_verified and same_engine
    comparable = before_reference["comparable_at_full_contract_service"] and (same_evaluator if validate_schedule_principal else True)
    before_reference["comparable_at_full_contract_service"] = comparable
    if validate_schedule_principal and not same_evaluator:
        before_reference["comparability_note"] = (
            "Comparación no equivalente: no se acreditó DES con la misma versión en ambos planes. "
            + (before_reference["comparability_note"] if not before_ref_raw["comparable_at_full_contract_service"] else "")
        ).strip()

    p_margin_delta = _r(after_principal["margin"] - before_reference["margin"])
    p_zef_delta = _r(after_principal["effective_objective_zef"] - before_reference["effective_objective_zef"])
    p_margin_imp_pct = (
        _r(p_margin_delta / abs(before_reference["margin"]) * 100.0)
        if abs(before_reference["margin"]) > 1e-6 else None
    )
    principal_period_comparison = [
        {
            "period": t,
            "before_margin": before_ref_raw["margin_by_period"][t],
            "after_margin": after_principal["margin_by_period"][t],
            "before_cost": before_ref_raw["cost_by_period"][t],
            "after_cost": after_principal["cost_by_period"][t],
            "before_unmet_demand": before_ref_raw["unmet_by_period"][t],
            "after_unmet_demand": after_principal["unmet_by_period"][t],
            "before_inventory": before_ref_raw["inventory_by_period"][t],
            "after_inventory": after_principal["inventory_by_period"][t],
        }
        for t in periods
    ]
    principal_cost_bridge = [
        {"category": "Producto", "before": before_reference["product_cost"], "after": after_principal["product_cost"], "difference": _r(after_principal["product_cost"] - before_reference["product_cost"])},
        {"category": "Máquina regular", "before": before_reference["regular_machine_cost"], "after": after_principal["regular_machine_cost"], "difference": _r(after_principal["regular_machine_cost"] - before_reference["regular_machine_cost"])},
        {"category": "Tiempo extra", "before": before_reference["overtime_machine_cost"], "after": after_principal["overtime_machine_cost"], "difference": _r(after_principal["overtime_machine_cost"] - before_reference["overtime_machine_cost"])},
        {"category": "Almacenamiento", "before": before_reference["holding_cost"], "after": after_principal["holding_cost"], "difference": _r(after_principal["holding_cost"] - before_reference["holding_cost"])},
        {"category": "Mantenimiento / Paradas", "before": before_reference["maintenance_breakdown_cost"], "after": after_principal["maintenance_breakdown_cost"], "difference": _r(after_principal["maintenance_breakdown_cost"] - before_reference["maintenance_breakdown_cost"])},
        {"category": "Setup / Cambios", "before": before_reference["setup_cost"], "after": after_principal["setup_cost"], "difference": _r(after_principal["setup_cost"] - before_reference["setup_cost"])},
    ]

    principal_comparison = {
        "source_of_truth": "persisted_principal_run",
        "before_reference": before_reference,
        "after_principal": after_principal,
        "delta": {
            "margin_delta_usd": p_margin_delta,
            "effective_objective_delta_usd": p_zef_delta,
            "margin_improvement_pct": p_margin_imp_pct,
            "revenue_delta_usd": _r(after_principal["total_revenue"] - before_reference["total_revenue"]),
            "cost_delta_usd": _r(after_principal["total_cost"] - before_reference["total_cost"]),
            "optional_opportunity_cost_delta_usd": _r(after_principal["stockout_opportunity_cost"] - before_reference["stockout_opportunity_cost"]),
            "service_rate_delta_pts": _r(after_principal["service_rate_pct"] - before_reference["service_rate_pct"]),
            "contract_shortage_delta_units": _r(after_principal["contract_shortage_units"] - before_reference["contract_shortage_units"]),
            "overstock_delta_units": _r(after_principal["overstock_units"] - before_reference["overstock_units"]),
        },
        "period_comparison": principal_period_comparison,
        "cost_bridge": principal_cost_bridge,
        "comparability": {
            "same_dataset": True,
            "same_scenario": True,
            "same_operational_assumptions": True,
            "same_evaluator": same_evaluator,
            "after_schedule_verified": after_schedule_verified,
            "same_engine_version": same_engine,
            "reference_checks": before_reference["validation_checks"],
            "before_contracts_fulfilled": before_reference["contracts_fulfilled"],
            "comparable_at_full_contract_service": before_reference["comparable_at_full_contract_service"],
            "note": before_reference["comparability_note"],
        },
    }

    return {
        "run_id": str(run.id),
        "scenario": run.scenario,
        "contract_code": run.contract_code,
        "flexibility": float(run.flexibility),
        "base_run_margin": base_run_margin,
        "principal_comparison": principal_comparison,
        "auxiliary_laboratory_note": (
            "Los bloques A/B/C/D corresponden a un laboratorio auxiliar de políticas operativas con modelos agregados "
            "separados (A incluye compras externas de emergencia; B, C y D reoptimizan un MILP agregado auxiliar). "
            "No sustituyen el resultado de la corrida principal persistida del Módulo 05."
        ),
        "present_assumptions": {
            "present_downtime_pct": float(present_downtime_pct),
            "present_changeover_time": float(present_changeover_time),
            "present_setup_cost": float(present_setup_cost),
            "present_corrective_cost_per_machine": float(present_corrective_cost_per_machine),
            "present_overstock_buffer_pct": float(present_overstock_buffer_pct),
            "present_commercial_capture_pct": float(present_commercial_capture_pct),
        },
        "present": present_metrics,
        "optimized": optimized_metrics,
        "steps": steps,
        "bridge": bridge,
        "delta": {
            "margin_gain_usd": margin_gain,
            "margin_improvement_pct": margin_imp_pct,
            "cost_reduction_usd": cost_red,
            "revenue_gain_usd": rev_gain,
            "stockout_reduction_usd": stockout_red,
            "service_rate_gain_pts": service_gain,
            "roi_pct": roi_pct,
            "margin_delta_over_optimized_operating_cost_pct": roi_pct,
            "pitch_headline": pitch_headline,
            "academic_note": (
                "El estado 'Antes (A)' aplica una política reactiva heurística mes a mes (sin MILP, orden alfabético, "
                "compras de emergencia y colchón reactivo) sobre el mismo dataset y escenario. B, C y D recalculan "
                "modelos agregados con abastecimiento interno. La descomposición secuencial depende del orden "
                "y de las reglas de cada política. Las cifras son márgenes del caso simulado."
            ),
        },
        "period_comparison": period_comparison,
        "cost_bridge": cost_bridge,
    }
