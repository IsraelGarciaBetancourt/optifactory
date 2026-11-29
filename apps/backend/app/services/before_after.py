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
from app.services.scenario_solver import simulate_reactive_policy, solve_margin_plan


def _r(val: float | Decimal, digits: int = 2) -> float:
    return round(float(val), digits)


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

    return {
        "run_id": str(run.id),
        "scenario": run.scenario,
        "contract_code": run.contract_code,
        "flexibility": float(run.flexibility),
        "base_run_margin": base_run_margin,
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
