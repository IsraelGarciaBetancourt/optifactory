from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import domain
from app.models.optimization import OptimizationMachinePlan, OptimizationProductPlan, OptimizationRun
from app.services.datasets import get_active_dataset


CRITICAL_THRESHOLD = Decimal("90")
HIGH_LOAD_THRESHOLD = Decimal("75")
ZERO = Decimal("0")

MACHINERY_PLANNING_ASSUMPTIONS = {
    "planning_level": "Planificación agregada por máquina y periodo",
    "source_unit_rule": "El proyecto interpreta los tiempos y capacidades en segundos. Se conservan los valores del archivo.",
    "critical_threshold_pct": CRITICAL_THRESHOLD,
    "high_load_threshold_pct": HIGH_LOAD_THRESHOLD,
    "load_formula": "Carga de proceso = producción planificada × tiempo por metro. Uso total = carga de proceso + preparación.",
    "scheduling_limitation": "Los totales son mensuales. Para consultar la secuencia de lotes, abre el 3D y elige la misma corrida.",
}


class NoSuccessfulOptimizationError(LookupError):
    """Raised when machinery planning has no successful optimization to display."""


class InvalidOptimizationRunError(LookupError):
    """Raised when a requested run cannot be used by the active dataset."""


def _ratio(numerator: Decimal, denominator: Decimal) -> Decimal:
    return numerator / denominator * Decimal("100") if denominator else ZERO


def _load_status(utilization: Decimal, used: Decimal) -> str:
    if used <= ZERO:
        return "idle"
    if utilization >= CRITICAL_THRESHOLD:
        return "critical"
    if utilization >= HIGH_LOAD_THRESHOLD:
        return "high"
    return "normal"


def _run_payload(run: OptimizationRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "scenario": run.scenario,
        "contract_code": run.contract_code,
        "flexibility": run.flexibility,
        "objective_value": run.objective_value or ZERO,
        "solver_name": run.solver_name,
        "solver_version": run.solver_version,
        "capacity_policy": (run.input_snapshot or {}).get("capacity_policy"),
        "created_at": run.created_at,
        "finished_at": run.finished_at,
    }


def build_machinery_planning_overview(db: Session, run_id: UUID | None = None) -> dict[str, Any]:
    dataset, dataset_import = get_active_dataset(db)

    successful_runs = list(db.scalars(
        select(OptimizationRun)
        .where(
            OptimizationRun.dataset_id == dataset.id,
            OptimizationRun.status == "succeeded",
        )
        .order_by(OptimizationRun.created_at.desc())
        .limit(25)
    ))
    if not successful_runs:
        raise NoSuccessfulOptimizationError(
            "No hay una optimización exitosa para planificar maquinaria. Ejecuta primero el Módulo 05."
        )

    if run_id is None:
        selected_run = successful_runs[0]
    else:
        selected_run = next((run for run in successful_runs if run.id == run_id), None)
        if selected_run is None:
            raise InvalidOptimizationRunError(
                "La ejecución solicitada no existe, no terminó correctamente o no pertenece al dataset activo."
            )

    machine_plan_rows = list(db.scalars(
        select(OptimizationMachinePlan)
        .where(OptimizationMachinePlan.run_id == selected_run.id)
        .order_by(OptimizationMachinePlan.period, OptimizationMachinePlan.machine_code)
    ))
    product_plan_rows = list(db.scalars(
        select(OptimizationProductPlan)
        .where(OptimizationProductPlan.run_id == selected_run.id)
        .order_by(OptimizationProductPlan.period, OptimizationProductPlan.product_code)
    ))
    snapshot = selected_run.input_snapshot or {}
    saved_times = (snapshot.get("model_data") or {}).get("operation_times")
    operation_rows = [{"product_code": p, "machine_code": m, "production_time": Decimal(seconds)}
                      for (p, m), seconds in saved_times] if saved_times is not None else db.execute(
        select(
            domain.operation_times.c.product_code,
            domain.operation_times.c.machine_code,
            domain.operation_times.c.production_time,
        )
        .where(domain.operation_times.c.dataset_id == dataset.id)
        .order_by(domain.operation_times.c.machine_code, domain.operation_times.c.product_code)
    ).mappings().all()

    machine_periods: list[dict[str, Any]] = []
    workload = {(row["machine_code"], row["period"]): row for row in snapshot.get("machine_workload", [])}
    machine_load_totals: dict[tuple[str, int], Decimal] = {}
    for row in machine_plan_rows:
        total_capacity = row.regular_capacity + row.overtime_capacity
        total_used = row.regular_used + row.overtime_used
        utilization = _ratio(total_used, total_capacity)
        breakdown = workload.get((row.machine_code, row.period))
        machine_load_totals[(row.machine_code, row.period)] = total_used
        machine_periods.append({
            "machine_code": row.machine_code,
            "period": row.period,
            "regular_capacity": row.regular_capacity,
            "overtime_capacity": row.overtime_capacity,
            "total_capacity": total_capacity,
            "regular_used": row.regular_used,
            "overtime_used": row.overtime_used,
            "total_used": total_used,
            "processing_seconds": breakdown["processing_seconds"] if breakdown else None,
            "setup_seconds": breakdown["setup_seconds"] if breakdown else None,
            "free_capacity": max(total_capacity - total_used, ZERO),
            "utilization_pct": utilization,
            "regular_usage_pct": _ratio(row.regular_used, row.regular_capacity),
            "overtime_usage_pct": _ratio(row.overtime_used, row.overtime_capacity),
            "machine_cost": row.machine_cost,
            "status": _load_status(utilization, total_used),
        })

    products_by_period = {(row.product_code, row.period): row.production for row in product_plan_rows}
    product_machine_loads: list[dict[str, Any]] = []
    for operation in operation_rows:
        for (product_code, period), production in products_by_period.items():
            if product_code != operation["product_code"] or production <= ZERO:
                continue
            calculated_load = production * operation["production_time"]
            machine_total = machine_load_totals.get((operation["machine_code"], period), ZERO)
            product_machine_loads.append({
                "product_code": product_code,
                "machine_code": operation["machine_code"],
                "period": period,
                "production": production,
                "production_time": operation["production_time"],
                "calculated_load": calculated_load,
                "share_of_machine_load_pct": _ratio(calculated_load, machine_total),
            })
    product_machine_loads.sort(key=lambda row: (row["period"], row["machine_code"], row["product_code"]))

    by_machine: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in machine_periods:
        by_machine[row["machine_code"]].append(row)

    machine_summaries: list[dict[str, Any]] = []
    for machine_code, rows in sorted(by_machine.items()):
        regular_capacity = sum((row["regular_capacity"] for row in rows), ZERO)
        overtime_capacity = sum((row["overtime_capacity"] for row in rows), ZERO)
        total_used = sum((row["total_used"] for row in rows), ZERO)
        total_capacity = regular_capacity + overtime_capacity
        utilization = _ratio(total_used, total_capacity)
        machine_summaries.append({
            "machine_code": machine_code,
            "total_regular_capacity": regular_capacity,
            "total_overtime_capacity": overtime_capacity,
            "total_used": total_used,
            "total_free_capacity": max(total_capacity - total_used, ZERO),
            "utilization_pct": utilization,
            "max_period_utilization_pct": max((row["utilization_pct"] for row in rows), default=ZERO),
            "overtime_used": sum((row["overtime_used"] for row in rows), ZERO),
            "periods_with_overtime": sum(row["overtime_used"] > ZERO for row in rows),
            "critical_periods": sum(row["status"] == "critical" for row in rows),
            "machine_cost": sum((row["machine_cost"] for row in rows), ZERO),
            "status": _load_status(utilization, total_used),
        })
    machine_summaries.sort(key=lambda row: (-row["max_period_utilization_pct"], row["machine_code"]))

    total_regular_capacity = sum((row["regular_capacity"] for row in machine_periods), ZERO)
    total_overtime_capacity = sum((row["overtime_capacity"] for row in machine_periods), ZERO)
    total_regular_used = sum((row["regular_used"] for row in machine_periods), ZERO)
    total_overtime_used = sum((row["overtime_used"] for row in machine_periods), ZERO)
    total_used = total_regular_used + total_overtime_used
    total_capacity = total_regular_capacity + total_overtime_capacity

    return {
        "dataset": {
            "id": dataset.id,
            "original_filename": dataset_import.original_filename,
            "version": dataset.version,
            "created_at": dataset.created_at,
        },
        "selected_run": _run_payload(selected_run),
        "available_runs": [_run_payload(run) for run in successful_runs],
        "assumptions": MACHINERY_PLANNING_ASSUMPTIONS,
        "summary": {
            "machine_count": len(by_machine),
            "period_count": len({row["period"] for row in machine_periods}),
            "total_regular_capacity": total_regular_capacity,
            "total_overtime_capacity": total_overtime_capacity,
            "total_regular_used": total_regular_used,
            "total_overtime_used": total_overtime_used,
            "total_used": total_used,
            "total_free_capacity": max(total_capacity - total_used, ZERO),
            "overall_utilization_pct": _ratio(total_used, total_capacity),
            "max_utilization_pct": max((row["utilization_pct"] for row in machine_periods), default=ZERO),
            "critical_machine_period_count": sum(row["status"] == "critical" for row in machine_periods),
            "high_load_machine_period_count": sum(row["status"] == "high" for row in machine_periods),
            "machine_periods_with_overtime": sum(row["overtime_used"] > ZERO for row in machine_periods),
            "idle_machine_period_count": sum(row["status"] == "idle" for row in machine_periods),
            "total_machine_cost": sum((row["machine_cost"] for row in machine_periods), ZERO),
        },
        "periods": sorted({row["period"] for row in machine_periods}),
        "machines": sorted(by_machine),
        "machine_periods": machine_periods,
        "machine_summaries": machine_summaries,
        "product_machine_loads": product_machine_loads,
    }
