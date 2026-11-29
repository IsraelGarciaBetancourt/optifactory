"""Maintenance strategy (predictive/preventive/corrective), changeover, durability, and risk factor analytics."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import math
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import domain
from app.models.optimization import OptimizationMachinePlan, OptimizationProductPlan, OptimizationRun
from app.services.datasets import get_active_dataset
from app.services.machinery_planning import InvalidOptimizationRunError, NoSuccessfulOptimizationError, ZERO
from app.services.operational_assumptions import (
    CHANGEOVER_TIME_PRESENT,
    MAINTENANCE_PROFILES,
    SETUP_COST_PER_LOT,
)
from app.services.production_optimization import _decode_model_data, _load_model_data
from app.services.scenario_solver import solve_margin_plan


def _r(val: float | Decimal, digits: int = 2) -> float:
    return round(float(val), digits)


def build_maintenance_analysis(
    db: Session,
    *,
    run_id: UUID | None = None,
    maintenance_enabled: bool = True,
    strategy: str = "predictive",
    changeover_time: float = float(CHANGEOVER_TIME_PRESENT),
    changeover_cost: float = float(SETUP_COST_PER_LOT),
    preventive_cost_per_machine: float = float(MAINTENANCE_PROFILES["preventive"]["cost_per_machine"]),
    predictive_cost_per_machine: float = float(MAINTENANCE_PROFILES["predictive"]["cost_per_machine"]),
    corrective_cost_per_event: float = float(MAINTENANCE_PROFILES["corrective"]["repair_cost_per_failure"]),
    base_downtime_rate_pct: float = float(MAINTENANCE_PROFILES["corrective"]["downtime_pct"]),
    durability_life_factor: float = 1.35,
) -> dict[str, Any]:
    if strategy not in ("corrective", "preventive", "predictive"):
        strategy = "predictive"
    active_strategy = strategy if maintenance_enabled else "corrective"

    dataset, dataset_import = get_active_dataset(db)
    successful_runs = list(db.scalars(
        select(OptimizationRun)
        .where(OptimizationRun.dataset_id == dataset.id, OptimizationRun.status == "succeeded")
        .order_by(OptimizationRun.created_at.desc())
        .limit(25)
    ))
    if not successful_runs:
        raise NoSuccessfulOptimizationError("No hay una optimización exitosa para analizar mantenimiento y durabilidad.")

    if run_id is None:
        selected_run = successful_runs[0]
    else:
        selected_run = next((r for r in successful_runs if r.id == run_id), None)
        if selected_run is None:
            raise InvalidOptimizationRunError("La ejecución solicitada no existe, no terminó correctamente o no pertenece al dataset activo.")

    machine_rows = list(db.scalars(
        select(OptimizationMachinePlan)
        .where(OptimizationMachinePlan.run_id == selected_run.id)
        .order_by(OptimizationMachinePlan.period, OptimizationMachinePlan.machine_code)
    ))
    product_rows = list(db.scalars(
        select(OptimizationProductPlan)
        .where(OptimizationProductPlan.run_id == selected_run.id)
        .order_by(OptimizationProductPlan.period, OptimizationProductPlan.product_code)
    ))
    op_rows = db.execute(
        select(domain.operation_times.c.product_code, domain.operation_times.c.machine_code, domain.operation_times.c.production_time)
        .where(domain.operation_times.c.dataset_id == dataset.id)
    ).all()
    mc_rows = db.execute(
        select(domain.overtime_costs.c.machine_code, domain.overtime_costs.c.cost)
        .where(domain.overtime_costs.c.dataset_id == dataset.id)
    ).all()

    machine_rates = {r.machine_code: float(r.cost) for r in mc_rows}
    avg_machine_rate = (sum(machine_rates.values()) / len(machine_rates)) if machine_rates else 0.01
    products_by_machine: dict[str, set[str]] = defaultdict(set)
    for r in op_rows:
        if r.production_time > 0:
            products_by_machine[r.machine_code].add(r.product_code)

    prod_qty: dict[tuple[str, int], float] = {(r.product_code, r.period): float(r.production) for r in product_rows}
    gross_contrib = sum(
        float(r.contract_revenue) + float(r.non_contract_revenue) - float(r.product_cost) - float(r.holding_cost)
        for r in product_rows
    )
    total_fleet_used = sum(float(r.regular_used) + float(r.overtime_used) for r in machine_rows)
    margin_per_cap_unit = max(
        avg_machine_rate * 2.5,
        (gross_contrib / total_fleet_used) if total_fleet_used > 0 and gross_contrib > 0 else avg_machine_rate * 2.5,
    )

    by_machine: dict[str, list[OptimizationMachinePlan]] = defaultdict(list)
    for r in machine_rows:
        by_machine[r.machine_code].append(r)

    periods = sorted({r.period for r in machine_rows})
    machines_list: list[dict[str, Any]] = []

    strat_totals: dict[str, dict[str, float]] = {
        k: {"direct_maintenance_cost": 0.0, "corrective_repair_cost": 0.0, "unplanned_downtime": 0.0, "planned_downtime": 0.0, "breakdown_economic_loss": 0.0, "total_reliability_cost": 0.0, "durability_sum": 0.0, "reliability_sum": 0.0, "events": 0.0}
        for k in ("corrective", "preventive", "predictive")
    }

    total_changeovers = 0
    total_changeover_time = 0.0
    total_changeover_cost = 0.0
    total_fleet_cap = 0.0
    total_overtime_fleet = 0.0
    critical_periods_count = 0

    for machine_code in sorted(by_machine):
        m_rows = sorted(by_machine[machine_code], key=lambda r: r.period)
        reg_cap = sum(float(r.regular_capacity) for r in m_rows)
        ovt_cap = sum(float(r.overtime_capacity) for r in m_rows)
        tot_cap = reg_cap + ovt_cap
        reg_used = sum(float(r.regular_used) for r in m_rows)
        ovt_used = sum(float(r.overtime_used) for r in m_rows)
        tot_used = reg_used + ovt_used
        max_util = max((float(r.utilization_pct) for r in m_rows), default=0.0)
        avg_util = (tot_used / tot_cap * 100.0) if tot_cap > 0 else 0.0
        total_fleet_cap += tot_cap
        total_overtime_fleet += ovt_used
        critical_periods_count += sum(1 for r in m_rows if float(r.utilization_pct) >= 90.0)

        # Changeovers across periods
        compatible_prods = sorted(products_by_machine.get(machine_code, set()))
        co_count = 0
        last_single_prod: str | None = None
        for r in m_rows:
            active_prods = [p for p in compatible_prods if prod_qty.get((p, r.period), 0.0) > 1e-4]
            if len(active_prods) > 1:
                co_count += len(active_prods) - 1
                last_single_prod = active_prods[-1]
            elif len(active_prods) == 1:
                if last_single_prod is not None and active_prods[0] != last_single_prod:
                    co_count += 1
                last_single_prod = active_prods[0]
        co_time_tot = co_count * changeover_time
        co_cap_pct = (co_time_tot / tot_cap * 100.0) if tot_cap > 0 else 0.0
        co_cost_tot = co_count * changeover_cost
        total_changeovers += co_count
        total_changeover_time += co_time_tot
        total_changeover_cost += co_cost_tot

        # Wear & Durability
        nominal_life = max(1.0, tot_cap * durability_life_factor)
        ovt_ratio = ovt_used / max(1.0, tot_used)
        stress_mult = 1.0 + 0.35 * ovt_ratio + (0.20 if max_util >= 90.0 else (0.08 if max_util >= 75.0 else 0.0))
        raw_wear = min(95.0, (tot_used / nominal_life) * 100.0 * stress_mult)

        # Evaluate 3 strategies on this machine
        risk_factor = (0.6 + 0.8 * (max_util / 100.0) + 0.4 * ovt_ratio) if tot_used > 1e-6 else 0.0
        corr_downtime = tot_used * (base_downtime_rate_pct / 100.0) * risk_factor
        corr_events = ((tot_used / max(1.0, tot_cap)) * 3.5 * (max_util / 100.0 + 0.5)) if tot_used > 1e-6 else 0.0

        strat_machine: dict[str, dict[str, float]] = {}
        for s_key, wear_mult, event_mult, fixed_cost, planned_rate in [
            ("corrective", 1.12, 1.00, 0.0, 0.0),
            ("preventive", 0.82, 0.35, preventive_cost_per_machine if tot_used > 1e-6 else preventive_cost_per_machine * 0.25, 0.015),
            ("predictive", 0.74, 0.18, predictive_cost_per_machine if tot_used > 1e-6 else predictive_cost_per_machine * 0.30, 0.006),
        ]:
            s_wear = min(95.0, raw_wear * wear_mult)
            s_durability = max(5.0, 100.0 - s_wear)
            s_rel = math.exp(-((s_wear / 100.0) ** 1.8)) * 100.0
            s_events = corr_events * event_mult
            s_unplanned_dt = corr_downtime * event_mult
            s_planned_dt = tot_used * planned_rate
            s_repair_cost = s_events * corrective_cost_per_event
            s_econ_loss = (s_unplanned_dt + 0.25 * s_planned_dt) * margin_per_cap_unit
            s_total_cost = fixed_cost + s_repair_cost + s_econ_loss
            strat_machine[s_key] = {
                "wear_pct": s_wear,
                "durability_pct": s_durability,
                "reliability_pct": s_rel,
                "events": s_events,
                "unplanned_downtime": s_unplanned_dt,
                "planned_downtime": s_planned_dt,
                "direct_cost": fixed_cost,
                "repair_cost": s_repair_cost,
                "economic_loss": s_econ_loss,
                "total_cost": s_total_cost,
            }
            st = strat_totals[s_key]
            st["direct_maintenance_cost"] += fixed_cost
            st["corrective_repair_cost"] += s_repair_cost
            st["unplanned_downtime"] += s_unplanned_dt
            st["planned_downtime"] += s_planned_dt
            st["breakdown_economic_loss"] += s_econ_loss
            st["total_reliability_cost"] += s_total_cost
            st["durability_sum"] += s_durability
            st["reliability_sum"] += s_rel
            st["events"] += s_events

        act = strat_machine[active_strategy]
        mtbf = (tot_used / max(0.25, act["events"])) if tot_used > 1e-6 else 0.0
        mttr = (act["unplanned_downtime"] / max(0.25, act["events"])) if act["events"] > 1e-4 else 0.0

        risk_score = min(100.0, 0.45 * max_util + 0.35 * raw_wear + 20.0 * ovt_ratio) if tot_used > 1e-6 else 5.0
        risk_level = "critical" if risk_score >= 75 else ("elevated" if risk_score >= 55 else ("moderate" if risk_score >= 30 else "low"))

        # Recommended intervention period
        rec_period: int | None = None
        if tot_used > 1e-6:
            cum_used = 0.0
            for r in m_rows:
                cum_used += float(r.regular_used) + float(r.overtime_used)
                if float(r.utilization_pct) >= 75.0 or (cum_used / max(1.0, tot_cap) >= 0.45):
                    rec_period = r.period
                    break
            if rec_period is None:
                rec_period = max(m_rows, key=lambda r: float(r.utilization_pct)).period

        if risk_level == "critical":
            action_rec = f"Prioridad alta: monitoreo vibracional/térmico y parada programada antes de P{rec_period}."
        elif risk_level == "elevated":
            action_rec = f"Programar inspección preventiva en P{rec_period} y balancear carga extraordinaria."
        elif risk_level == "moderate":
            action_rec = f"Revisión estándar en P{rec_period}; optimizar secuencia para reducir cambios de formato."
        else:
            action_rec = "Baja exposición operativa; mantener inspección rutinaria."

        machines_list.append({
            "machine_code": machine_code,
            "total_capacity": _r(tot_cap),
            "total_used": _r(tot_used),
            "overtime_used": _r(ovt_used),
            "avg_utilization_pct": _r(avg_util),
            "max_utilization_pct": _r(max_util),
            "changeover_count": co_count,
            "changeover_time_total": _r(co_time_tot),
            "changeover_capacity_pct": _r(co_cap_pct),
            "changeover_cost_total": _r(co_cost_tot),
            "wear_pct": _r(act["wear_pct"]),
            "remaining_durability_pct": _r(act["durability_pct"]),
            "reliability_pct": _r(act["reliability_pct"]),
            "predicted_events": _r(act["events"]),
            "unplanned_downtime": _r(act["unplanned_downtime"]),
            "mtbf": _r(mtbf),
            "mttr": _r(mttr),
            "risk_score": _r(risk_score),
            "risk_level": risk_level,
            "recommended_intervention_period": rec_period,
            "action_recommendation": action_rec,
            "corrective_total_cost": _r(strat_machine["corrective"]["total_cost"]),
            "preventive_total_cost": _r(strat_machine["preventive"]["total_cost"]),
            "predictive_total_cost": _r(strat_machine["predictive"]["total_cost"]),
        })

    machines_list.sort(key=lambda m: (-m["risk_score"], m["machine_code"]))
    n_machines = max(1, len(machines_list))

    strategies_payload = []
    for s_key, s_label in [
        ("corrective", "Sin mantenimiento preventivo (Correctivo)"),
        ("preventive", "Mantenimiento Preventivo Programado"),
        ("predictive", "Mantenimiento Predictivo (CBM)"),
    ]:
        st = strat_totals[s_key]
        strategies_payload.append({
            "strategy": s_key,
            "label": s_label,
            "direct_maintenance_cost": _r(st["direct_maintenance_cost"]),
            "corrective_repair_cost": _r(st["corrective_repair_cost"]),
            "unplanned_downtime": _r(st["unplanned_downtime"]),
            "planned_downtime": _r(st["planned_downtime"]),
            "breakdown_economic_loss": _r(st["breakdown_economic_loss"]),
            "total_reliability_cost": _r(st["total_reliability_cost"]),
            "avg_durability_pct": _r(st["durability_sum"] / n_machines),
            "avg_reliability_pct": _r(st["reliability_sum"] / n_machines),
            "expected_failures": _r(st["events"]),
        })

    without_m = next(s for s in strategies_payload if s["strategy"] == "corrective")
    compare_target = strategy if strategy in ("preventive", "predictive") else "predictive"
    with_m = next(s for s in strategies_payload if s["strategy"] == compare_target)
    net_savings = without_m["total_reliability_cost"] - with_m["total_reliability_cost"]
    roi_pct = (net_savings / max(1.0, with_m["direct_maintenance_cost"])) * 100.0

    # MILP-validated comparison on the selected run snapshot
    snapshot = selected_run.input_snapshot or {}
    model_data = _decode_model_data(snapshot["model_data"]) if snapshot.get("model_data") else _load_model_data(db, selected_run)
    n_mach = len(model_data["machines"])
    corr_dt = float(MAINTENANCE_PROFILES["corrective"]["downtime_pct"])
    corr_prog = float(MAINTENANCE_PROFILES["corrective"]["cost_per_machine"]) * n_mach
    milp_without = solve_margin_plan(
        model_data,
        capacity_factor=max(0.05, 1.0 - corr_dt / 100.0),
        changeover_time=float(CHANGEOVER_TIME_PRESENT),
        setup_cost=float(SETUP_COST_PER_LOT),
        fixed_cost=corr_prog,
    )
    target_dt = float(MAINTENANCE_PROFILES[compare_target]["downtime_pct"])
    target_prog = (preventive_cost_per_machine if compare_target == "preventive" else predictive_cost_per_machine) * n_mach
    milp_with = solve_margin_plan(
        model_data,
        capacity_factor=max(0.05, 1.0 - target_dt / 100.0),
        changeover_time=float(CHANGEOVER_TIME_PRESENT),
        setup_cost=float(SETUP_COST_PER_LOT),
        fixed_cost=target_prog,
    )
    milp_comparison = {
        "without": {
            "strategy": "corrective",
            "margin": milp_without["margin"],
            "downtime_pct": corr_dt,
            "program_cost": _r(corr_prog),
        },
        "with": {
            "strategy": compare_target,
            "margin": milp_with["margin"],
            "downtime_pct": target_dt,
            "program_cost": _r(target_prog),
        },
        "margin_gain_usd": _r(milp_with["margin"] - milp_without["margin"]),
    }

    # 12-period durability & reliability fleet trajectory
    durability_trend: list[dict[str, Any]] = []
    cum_used_fleet = 0.0
    total_cap_denom = max(1.0, total_fleet_cap * durability_life_factor)
    for t in periods:
        p_used = sum(float(r.regular_used) + float(r.overtime_used) for r in machine_rows if r.period == t)
        cum_used_fleet += p_used
        base_cum_wear = min(92.0, (cum_used_fleet / total_cap_denom) * 100.0 * 1.15)
        durability_trend.append({
            "period": t,
            "label": f"P{t}",
            "corrective_durability": _r(max(5.0, 100.0 - min(95.0, base_cum_wear * 1.12))),
            "preventive_durability": _r(max(5.0, 100.0 - min(95.0, base_cum_wear * 0.82))),
            "predictive_durability": _r(max(5.0, 100.0 - min(95.0, base_cum_wear * 0.74))),
            "corrective_reliability": _r(math.exp(-((min(95.0, base_cum_wear * 1.12) / 100.0) ** 1.8)) * 100.0),
            "predictive_reliability": _r(math.exp(-((min(95.0, base_cum_wear * 0.74) / 100.0) ** 1.8)) * 100.0),
        })

    # 8 Operational Risk Variables derived from actual run metrics
    summary = selected_run.result_summary or {}
    max_fleet_util = max((m["max_utilization_pct"] for m in machines_list), default=0.0)
    stockout_opp = float(summary.get("stockout_opportunity_cost", 0.0) or 0.0)
    overstock_u = float(summary.get("overstock_units", 0.0) or 0.0)
    unmet_opt = float(summary.get("unmet_optional_demand", 0.0) or 0.0)
    avg_durability = next(s["avg_durability_pct"] for s in strategies_payload if s["strategy"] == active_strategy)

    affecting_variables = [
        {
            "variable": "Saturación de capacidad (Cuellos de botella)",
            "category": "Capacidad productiva",
            "measured_exposure": f"{critical_periods_count} periodos críticos (pico {max_fleet_util:.1f}%)",
            "severity": "Alta" if critical_periods_count > 0 or max_fleet_util >= 85 else "Media",
            "economic_impact": "Limita aceptación de ventas opcionales rentables y dispara tiempos extra.",
            "mitigation": "Balancear producción anticipada en meses de baja carga y proteger cuellos de botella.",
        },
        {
            "variable": "Uso de tiempo extraordinario",
            "category": "Costos de planta",
            "measured_exposure": f"{total_overtime_fleet:,.0f} s acumulados ({summary.get('overtime_machine_cost', 0):,.2f} USD)",
            "severity": "Alta" if total_overtime_fleet > 0.1 * total_fleet_used else ("Media" if total_overtime_fleet > 0 else "Baja"),
            "economic_impact": "Incrementa la tarifa de uso de máquina por el recargo de tiempo extra y acelera la fatiga mecánica.",
            "mitigation": "Reprogramar lotes hacia periodos regulares o aplicar mantenimiento predictivo.",
        },
        {
            "variable": "Tiempos de cambio de formato (Changeover / Setup)",
            "category": "Operaciones y lotes",
            "measured_exposure": f"{total_changeovers} cambios ({total_changeover_time:,.0f} s acumulados · ${total_changeover_cost:,.2f})",
            "severity": "Alta" if (total_changeover_time / max(1.0, total_fleet_cap) * 100.0) > 5 else "Media",
            "economic_impact": "Consume tiempo productivo neto y genera costos fijos por activación de lote.",
            "mitigation": "Agrupar campañas por familia de cable y respetar lotes mínimos óptimos (L_p).",
        },
        {
            "variable": "Desgaste acumulado y durabilidad de equipos",
            "category": "Activos físicos",
            "measured_exposure": f"Durabilidad restante promedio: {avg_durability:.1f}%",
            "severity": "Alta" if avg_durability < 65 else ("Media" if avg_durability < 82 else "Baja"),
            "economic_impact": "Reduce confiabilidad Weibull y eleva probabilidad de fallas catastróficas.",
            "mitigation": "Intervención predictiva basada en carga acumulada antes del umbral crítico.",
        },
        {
            "variable": "Paradas no programadas por falta de mantenimiento",
            "category": "Mantenimiento",
            "measured_exposure": f"${without_m['total_reliability_cost']:,.2f} impacto sin mantenimiento vs ${with_m['total_reliability_cost']:,.2f} con mantenimiento",
            "severity": "Alta",
            "economic_impact": "Causa paradas de máquina, incumplimiento contractual de emergencia y pérdida de margen.",
            "mitigation": f"Adoptar mantenimiento {compare_target} (ahorro neto estimado ${net_savings:,.2f}).",
        },
        {
            "variable": "Variabilidad de demanda entre escenarios",
            "category": "Incertidumbre comercial",
            "measured_exposure": f"Escenario activo #{selected_run.scenario} dentro de 6 escenarios posibles",
            "severity": "Alta",
            "economic_impact": "Un plan determinista rígido sufre pérdidas si la demanda real migra a otro escenario.",
            "mitigation": "Usar optimización estocástica de 2 etapas (EVPI / VSS) y matriz de decisión.",
        },
        {
            "variable": "Quiebres de stock (Stockout) y costo de oportunidad",
            "category": "Servicio y ventas",
            "measured_exposure": f"{unmet_opt:,.0f} u. no atendidas (costo oportunidad ${stockout_opp:,.2f})",
            "severity": "Alta" if stockout_opp > 1000 else ("Media" if stockout_opp > 0 else "Baja"),
            "economic_impact": "Margen directo dejado de ganar por falta de capacidad o inventario disponible.",
            "mitigation": "Priorizar clientes de mayor contribución unitaria y pronóstico Holt.",
        },
        {
            "variable": "Exceso de inventario (Overstock) y capital inmovilizado",
            "category": "Capital de trabajo",
            "measured_exposure": f"{overstock_u:,.0f} u. sobre cobertura objetivo",
            "severity": "Media" if overstock_u > 0 else "Baja",
            "economic_impact": "Eleva costo de almacenamiento (holding cost) e inmoviliza capital en cables.",
            "mitigation": "Ajustar producción al pronóstico dinámico y limitar remanente terminal P12.",
        },
    ]

    return {
        "dataset": {"id": str(dataset.id), "original_filename": dataset_import.original_filename, "version": dataset.version},
        "selected_run": {
            "id": str(selected_run.id),
            "scenario": selected_run.scenario,
            "contract_code": selected_run.contract_code,
            "flexibility": float(selected_run.flexibility),
        },
        "maintenance_enabled": maintenance_enabled,
        "active_strategy": active_strategy,
        "parameters": {
            "changeover_time": changeover_time,
            "changeover_cost": changeover_cost,
            "preventive_cost_per_machine": preventive_cost_per_machine,
            "predictive_cost_per_machine": predictive_cost_per_machine,
            "corrective_cost_per_event": corrective_cost_per_event,
            "base_downtime_rate_pct": base_downtime_rate_pct,
            "durability_life_factor": durability_life_factor,
            "margin_per_capacity_unit": _r(margin_per_cap_unit, 4),
        },
        "with_vs_without": {
            "without_maintenance": without_m,
            "with_maintenance": with_m,
            "net_savings_usd": _r(net_savings),
            "roi_pct": _r(roi_pct),
            "downtime_reduction_pct": _r((without_m["unplanned_downtime"] - with_m["unplanned_downtime"]) / max(1e-6, without_m["unplanned_downtime"]) * 100.0) if without_m["unplanned_downtime"] > 0 else 0.0,
            "durability_gain_pts": _r(with_m["avg_durability_pct"] - without_m["avg_durability_pct"]),
        },
        "milp_comparison": milp_comparison,
        "strategies": strategies_payload,
        "changeover_summary": {
            "total_changeovers": total_changeovers,
            "total_changeover_time": _r(total_changeover_time),
            "changeover_capacity_pct": _r(total_changeover_time / max(1.0, total_fleet_cap) * 100.0),
            "total_changeover_cost": _r(total_changeover_cost),
        },
        "machines": machines_list,
        "durability_trend": durability_trend,
        "affecting_variables": affecting_variables,
    }
