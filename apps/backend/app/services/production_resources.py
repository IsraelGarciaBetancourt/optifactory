from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models import domain
from app.models.etl import DatasetRecord
from app.services.datasets import NoActiveDatasetError, get_active_dataset


def _natural_key(value: str) -> list[tuple[int, Any]]:
    """Sort codes such as M2 before M10 while keeping arbitrary codes stable."""
    return [
        (0, int(part)) if part.isdigit() else (1, part.casefold())
        for part in re.split(r"(\d+)", value)
        if part
    ]


def build_production_resources_overview(db: Session) -> dict[str, Any]:
    dataset, dataset_import = get_active_dataset(db)
    dataset_id = dataset.id

    product_codes = sorted(
        db.scalars(select(domain.products.c.product_code).where(domain.products.c.dataset_id == dataset_id)).all(),
        key=_natural_key,
    )
    machine_codes = sorted(
        db.scalars(select(domain.machines.c.machine_code).where(domain.machines.c.dataset_id == dataset_id)).all(),
        key=_natural_key,
    )
    period_values = sorted(
        db.scalars(select(domain.periods.c.period).where(domain.periods.c.dataset_id == dataset_id)).all()
    )
    stage_values = sorted(
        db.scalars(select(domain.stages.c.stage).where(domain.stages.c.dataset_id == dataset_id)).all()
    )
    scenario_count = db.scalar(
        select(func.count()).select_from(domain.scenarios).where(domain.scenarios.c.dataset_id == dataset_id)
    ) or 0
    product_parameters = db.execute(
        select(domain.product_lot_costs.c.minimum_lot_size, domain.product_lot_costs.c.initial_end_stock)
        .where(domain.product_lot_costs.c.dataset_id == dataset_id)
    ).all()
    has_complete_product_parameters = bool(product_parameters) and len(product_parameters) == len(product_codes)

    route_rows = db.execute(
        select(
            domain.product_stages.c.product_code,
            domain.product_stages.c.stage,
            domain.product_stages.c.sequence_order,
        ).where(domain.product_stages.c.dataset_id == dataset_id)
    ).all()

    product_machine_rows = db.execute(
        select(
            domain.product_machines.c.product_code,
            domain.product_machines.c.machine_code,
            domain.operation_times.c.production_time,
        )
        .select_from(
            domain.product_machines.outerjoin(
                domain.operation_times,
                and_(
                    domain.operation_times.c.dataset_id == domain.product_machines.c.dataset_id,
                    domain.operation_times.c.product_code == domain.product_machines.c.product_code,
                    domain.operation_times.c.machine_code == domain.product_machines.c.machine_code,
                ),
            )
        )
        .where(domain.product_machines.c.dataset_id == dataset_id)
    ).all()

    capacity_rows = db.execute(
        select(
            domain.machine_capacities.c.machine_code,
            domain.machine_capacities.c.period,
            domain.machine_capacities.c.regular_time,
            domain.machine_capacities.c.overtime,
        ).where(domain.machine_capacities.c.dataset_id == dataset_id)
    ).all()

    processing_time_count = len(
        db.execute(
            select(domain.operation_times.c.product_code, domain.operation_times.c.machine_code)
            .where(domain.operation_times.c.dataset_id == dataset_id)
        ).all()
    )

    routes_by_product: dict[str, list[dict[str, Any]]] = {code: [] for code in product_codes}
    machines_by_product: dict[str, list[dict[str, Any]]] = {code: [] for code in product_codes}
    products_by_machine: dict[str, list[dict[str, Any]]] = {code: [] for code in machine_codes}
    capacities_by_machine: dict[str, list[dict[str, Any]]] = {code: [] for code in machine_codes}

    for row in route_rows:
        routes_by_product.setdefault(row.product_code, []).append(
            {"stage": row.stage, "sequence_order": row.sequence_order}
        )
    for route in routes_by_product.values():
        route.sort(key=lambda item: (item["sequence_order"], item["stage"]))

    for row in product_machine_rows:
        product_machine = {
            "machine_code": row.machine_code,
            "production_time": row.production_time,
        }
        machine_product = {
            "product_code": row.product_code,
            "production_time": row.production_time,
        }
        machines_by_product.setdefault(row.product_code, []).append(product_machine)
        products_by_machine.setdefault(row.machine_code, []).append(machine_product)
    for product_machines in machines_by_product.values():
        product_machines.sort(key=lambda item: _natural_key(item["machine_code"]))
    for machine_products in products_by_machine.values():
        machine_products.sort(key=lambda item: _natural_key(item["product_code"]))

    for row in capacity_rows:
        capacities_by_machine.setdefault(row.machine_code, []).append(
            {
                "period": row.period,
                "regular_time": row.regular_time,
                "overtime": row.overtime,
            }
        )
    for capacities in capacities_by_machine.values():
        capacities.sort(key=lambda item: item["period"])

    products_payload = [
        {
            "product_code": code,
            "route": routes_by_product.get(code, []),
            "machines": machines_by_product.get(code, []),
        }
        for code in product_codes
    ]

    machines_payload = []
    for code in machine_codes:
        capacities = capacities_by_machine.get(code, [])
        machines_payload.append(
            {
                "machine_code": code,
                "products": products_by_machine.get(code, []),
                "capacities": capacities,
                "total_regular_time": sum(
                    (item["regular_time"] for item in capacities), Decimal("0")
                ),
                "total_overtime": sum(
                    (item["overtime"] for item in capacities), Decimal("0")
                ),
            }
        )

    total_regular_capacity = sum(
        (row.regular_time for row in capacity_rows), Decimal("0")
    )
    total_overtime_capacity = sum(
        (row.overtime for row in capacity_rows), Decimal("0")
    )

    simulation = db.scalar(select(DatasetRecord.payload).where(DatasetRecord.dataset_id == dataset_id, DatasetRecord.source_table_name == "SimulationConfig"))
    return {
        "dataset": {
            "id": dataset.id,
            "original_filename": dataset_import.original_filename,
            "version": dataset.version,
            "created_at": dataset.created_at,
        },
        "summary": {
            "product_count": len(product_codes),
            "machine_count": len(machine_codes),
            "stage_count": len(stage_values),
            "period_count": len(period_values),
            "scenario_count": scenario_count,
            "min_lot_size": min(row.minimum_lot_size for row in product_parameters) if has_complete_product_parameters else None,
            "max_lot_size": max(row.minimum_lot_size for row in product_parameters) if has_complete_product_parameters else None,
            "initial_inventory": sum((row.initial_end_stock for row in product_parameters), Decimal("0")) if has_complete_product_parameters else None,
            "route_relation_count": len(route_rows),
            "compatibility_count": len(product_machine_rows),
            "processing_time_count": processing_time_count,
            "capacity_record_count": len(capacity_rows),
            "total_regular_capacity": total_regular_capacity,
            "total_overtime_capacity": total_overtime_capacity,
        },
        "periods": period_values,
        "stages": stage_values,
        "products": products_payload,
        "machines": machines_payload,
        "simulation": simulation,
    }
