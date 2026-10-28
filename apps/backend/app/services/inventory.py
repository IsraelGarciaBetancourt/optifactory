from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import domain
from app.models.optimization import OptimizationProductPlan, OptimizationRun
from app.services.datasets import get_active_dataset


ZERO = Decimal("0")
BALANCE_TOLERANCE = Decimal("0.0001")

INVENTORY_ASSUMPTIONS = {
    "currency_code": "USD",
    "currency_is_project_assumption": True,
    "balance_formula": "inventario inicial + producción = demanda contractual + ventas no contractuales + inventario final",
    "storage_capacity_available": False,
    "safety_stock_modeled": False,
    "backorders_allowed": False,
    "zero_inventory_note": "Un cierre en cero significa que no queda remanente planificado; no demuestra por sí solo un faltante.",
}


class NoSuccessfulOptimizationError(LookupError):
    """Raised when there is no successful optimization to analyze."""


class InvalidOptimizationRunError(LookupError):
    """Raised when the requested run is not valid for the active dataset."""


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


def _row_status(ending_inventory: Decimal, balance_variance: Decimal) -> str:
    if abs(balance_variance) > BALANCE_TOLERANCE:
        return "imbalance"
    if ending_inventory <= BALANCE_TOLERANCE:
        return "zero"
    return "carried"


def build_inventory_overview(db: Session, run_id: UUID | None = None) -> dict[str, Any]:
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
            "No hay una optimización exitosa para analizar inventarios. Ejecuta primero el Módulo 05."
        )

    if run_id is None:
        selected_run = successful_runs[0]
    else:
        selected_run = next((run for run in successful_runs if run.id == run_id), None)
        if selected_run is None:
            raise InvalidOptimizationRunError(
                "La ejecución solicitada no existe, no terminó correctamente o no pertenece al dataset activo."
            )

    plan_rows = list(db.scalars(
        select(OptimizationProductPlan)
        .where(OptimizationProductPlan.run_id == selected_run.id)
        .order_by(OptimizationProductPlan.product_code, OptimizationProductPlan.period)
    ))
    initial_stock_rows = db.execute(
        select(
            domain.product_lot_costs.c.product_code,
            domain.product_lot_costs.c.initial_end_stock,
        )
        .where(domain.product_lot_costs.c.dataset_id == dataset.id)
        .order_by(domain.product_lot_costs.c.product_code)
    ).mappings().all()
    initial_stock = {row["product_code"]: row["initial_end_stock"] for row in initial_stock_rows}
    holding_cost_rate = db.scalar(
        select(domain.holding_costs.c.holding_cost)
        .where(domain.holding_costs.c.dataset_id == dataset.id)
    ) or ZERO

    inventory_rows: list[dict[str, Any]] = []
    previous_ending = dict(initial_stock)
    for row in plan_rows:
        opening = previous_ending.get(row.product_code, ZERO)
        total_outflow = row.contract_demand + row.non_contract_sales
        available = opening + row.production
        variance = available - total_outflow - row.ending_inventory
        inventory_rows.append({
            "product_code": row.product_code,
            "period": row.period,
            "opening_inventory": opening,
            "production": row.production,
            "available_inventory": available,
            "contract_demand": row.contract_demand,
            "non_contract_sales": row.non_contract_sales,
            "total_outflow": total_outflow,
            "ending_inventory": row.ending_inventory,
            "holding_cost": row.holding_cost,
            "balance_variance": variance,
            "status": _row_status(row.ending_inventory, variance),
        })
        previous_ending[row.product_code] = row.ending_inventory

    by_period: dict[int, list[dict[str, Any]]] = defaultdict(list)
    by_product: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in inventory_rows:
        by_period[row["period"]].append(row)
        by_product[row["product_code"]].append(row)

    period_summaries: list[dict[str, Any]] = []
    for period, rows in sorted(by_period.items()):
        period_summaries.append({
            "period": period,
            "opening_inventory": sum((row["opening_inventory"] for row in rows), ZERO),
            "production": sum((row["production"] for row in rows), ZERO),
            "available_inventory": sum((row["available_inventory"] for row in rows), ZERO),
            "contract_demand": sum((row["contract_demand"] for row in rows), ZERO),
            "non_contract_sales": sum((row["non_contract_sales"] for row in rows), ZERO),
            "total_outflow": sum((row["total_outflow"] for row in rows), ZERO),
            "ending_inventory": sum((row["ending_inventory"] for row in rows), ZERO),
            "holding_cost": sum((row["holding_cost"] for row in rows), ZERO),
        })

    product_summaries: list[dict[str, Any]] = []
    for product_code, rows in sorted(by_product.items()):
        rows.sort(key=lambda row: row["period"])
        peak_row = max(rows, key=lambda row: row["ending_inventory"], default=None)
        final_inventory = rows[-1]["ending_inventory"] if rows else initial_stock.get(product_code, ZERO)
        max_variance = max((abs(row["balance_variance"]) for row in rows), default=ZERO)
        product_summaries.append({
            "product_code": product_code,
            "initial_inventory": initial_stock.get(product_code, ZERO),
            "total_production": sum((row["production"] for row in rows), ZERO),
            "total_contract_demand": sum((row["contract_demand"] for row in rows), ZERO),
            "total_non_contract_sales": sum((row["non_contract_sales"] for row in rows), ZERO),
            "total_outflow": sum((row["total_outflow"] for row in rows), ZERO),
            "inventory_carried_total": sum((row["ending_inventory"] for row in rows), ZERO),
            "final_inventory": final_inventory,
            "peak_inventory": peak_row["ending_inventory"] if peak_row else ZERO,
            "peak_inventory_period": peak_row["period"] if peak_row else None,
            "periods_with_stock": sum(row["ending_inventory"] > BALANCE_TOLERANCE for row in rows),
            "periods_without_stock": sum(row["ending_inventory"] <= BALANCE_TOLERANCE for row in rows),
            "holding_cost": sum((row["holding_cost"] for row in rows), ZERO),
            "max_abs_balance_variance": max_variance,
            "status": "imbalance" if max_variance > BALANCE_TOLERANCE else ("zero" if final_inventory <= BALANCE_TOLERANCE else "carried"),
        })

    peak_period = max(period_summaries, key=lambda row: row["ending_inventory"], default=None)
    final_period = max(by_period, default=None)
    final_inventory_total = (
        sum((row["ending_inventory"] for row in by_period[final_period]), ZERO)
        if final_period is not None else sum(initial_stock.values(), ZERO)
    )

    return {
        "dataset": {
            "id": dataset.id,
            "original_filename": dataset_import.original_filename,
            "version": dataset.version,
            "created_at": dataset.created_at,
        },
        "selected_run": _run_payload(selected_run),
        "available_runs": [_run_payload(run) for run in successful_runs],
        "assumptions": INVENTORY_ASSUMPTIONS,
        "summary": {
            "product_count": len(by_product),
            "period_count": len(by_period),
            "initial_inventory_total": sum(initial_stock.values(), ZERO),
            "total_production": sum((row["production"] for row in inventory_rows), ZERO),
            "total_contract_demand": sum((row["contract_demand"] for row in inventory_rows), ZERO),
            "total_non_contract_sales": sum((row["non_contract_sales"] for row in inventory_rows), ZERO),
            "total_outflow": sum((row["total_outflow"] for row in inventory_rows), ZERO),
            "inventory_carried_total": sum((row["ending_inventory"] for row in inventory_rows), ZERO),
            "final_inventory_total": final_inventory_total,
            "peak_total_inventory": peak_period["ending_inventory"] if peak_period else ZERO,
            "peak_inventory_period": peak_period["period"] if peak_period else None,
            "product_periods_with_stock": sum(row["ending_inventory"] > BALANCE_TOLERANCE for row in inventory_rows),
            "product_periods_without_stock": sum(row["ending_inventory"] <= BALANCE_TOLERANCE for row in inventory_rows),
            "products_without_final_stock": sum(row["final_inventory"] <= BALANCE_TOLERANCE for row in product_summaries),
            "total_holding_cost": sum((row["holding_cost"] for row in inventory_rows), ZERO),
            "holding_cost_rate": holding_cost_rate,
            "max_abs_balance_variance": max((abs(row["balance_variance"]) for row in inventory_rows), default=ZERO),
        },
        "products": sorted(by_product),
        "periods": sorted(by_period),
        "period_summaries": period_summaries,
        "product_summaries": product_summaries,
        "inventory_rows": sorted(inventory_rows, key=lambda row: (row["period"], row["product_code"])),
    }
