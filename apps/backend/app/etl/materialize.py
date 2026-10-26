from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Table, insert, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import domain
from app.models.etl import DatasetRecord

settings = get_settings()

TARGET_TABLE_BY_SOURCE: dict[str, str] = {
    "Products": "products",
    "Markets": "markets",
    "Customers": "customers",
    "Periods": "periods",
    "Machines": "machines",
    "Stages": "stages",
    "Contracts": "contracts",
    "Scenarios": "scenarios",
    "Products_Markets": "product_markets",
    "Customers_Markets": "customer_markets",
    "Products_Customers": "product_customers",
    "Products_Stages": "product_stages",
    "Products_Machines": "product_machines",
    "Op_Capacities": "machine_capacities",
    "Op_Times_Costs": "operation_times",
    "Op_Overtime_Costs": "overtime_costs",
    "Op_Products_Lots_Costs": "product_lot_costs",
    "Op_Holding_Costs": "holding_costs",
    "Details_NonContract_Demands": "non_contract_prices",
    "Sales_NonContract_Demands": "non_contract_demands",
    "Forecast_Contract_Demands": "contract_forecasts",
    "Sales_Contract_Demands": "contract_demands",
    "Discount": "contract_discounts",
}


def decimal(value: Any) -> Decimal:
    return Decimal(str(value))


Mapper = Callable[[dict[str, Any]], dict[str, Any]]

MATERIALIZERS: tuple[tuple[str, Table, Mapper], ...] = (
    ("Products", domain.products, lambda p: {"product_code": p["Product"]}),
    ("Markets", domain.markets, lambda p: {"market_code": p["Market"]}),
    ("Customers", domain.customers, lambda p: {"customer_code": p["Customer"]}),
    ("Machines", domain.machines, lambda p: {"machine_code": p["Machine"]}),
    ("Stages", domain.stages, lambda p: {"stage": p["Stage"]}),
    ("Contracts", domain.contracts, lambda p: {"contract_code": p["Contract"], "flexibility": decimal(p["Flexibility"])}),
    (
        "Scenarios",
        domain.scenarios,
        lambda p: {
            "scenario": p["Scenarios"],
            "source_probability": decimal(p.get("Probability_original", p["Probability"])),
            "normalized_probability": decimal(p.get("Probability_normalized", p["Probability"])),
        },
    ),
    ("Products_Markets", domain.product_markets, lambda p: {"product_code": p["Product"], "market_code": p["Market"]}),
    ("Customers_Markets", domain.customer_markets, lambda p: {"customer_code": p["Customer"], "market_code": p["Market"]}),
    ("Products_Customers", domain.product_customers, lambda p: {"product_code": p["Product"], "customer_code": p["Customer"]}),
    ("Products_Stages", domain.product_stages, lambda p: {"product_code": p["Product"], "stage": p["Stage"], "sequence_order": p["Order"]}),
    ("Products_Machines", domain.product_machines, lambda p: {"product_code": p["Product"], "machine_code": p["Machine"]}),
    (
        "Op_Capacities",
        domain.machine_capacities,
        lambda p: {"machine_code": p["Machine"], "period": p["Period"], "regular_time": decimal(p["Regular time"]), "overtime": decimal(p["Overtime"])},
    ),
    (
        "Op_Times_Costs",
        domain.operation_times,
        lambda p: {"product_code": p["Product"], "machine_code": p["Machine"], "production_time": decimal(p["Production time"])},
    ),
    (
        "Op_Overtime_Costs",
        domain.overtime_costs,
        lambda p: {"machine_code": p["Machine"], "cost": decimal(p["Cost"]), "incremental_cost": decimal(p["Incremental cost"])},
    ),
    (
        "Op_Products_Lots_Costs",
        domain.product_lot_costs,
        lambda p: {"product_code": p["Product"], "minimum_lot_size": decimal(p["Minimum lot size"]), "cost": decimal(p["Cost"]), "initial_end_stock": decimal(p["Initial_end_stock"])},
    ),
    ("Op_Holding_Costs", domain.holding_costs, lambda p: {"holding_cost": decimal(p["Holding cost"])}),
    (
        "Details_NonContract_Demands",
        domain.non_contract_prices,
        lambda p: {"product_code": p["Product"], "market_code": p["Market"], "period": p["Period"], "sales_price": decimal(p["Sales price"])},
    ),
    (
        "Sales_NonContract_Demands",
        domain.non_contract_demands,
        lambda p: {"product_code": p["Product"], "market_code": p["Market"], "period": p["Period"], "scenario": p["Scenario"], "demand": decimal(p["Demand"])},
    ),
    (
        "Forecast_Contract_Demands",
        domain.contract_forecasts,
        lambda p: {"product_code": p["Product"], "customer_code": p["Customer"], "period": p["Period"], "forecast": decimal(p["Forecast"]), "market_code": p["Market"], "base_sales_price": decimal(p["Base Sales Price"])},
    ),
    (
        "Sales_Contract_Demands",
        domain.contract_demands,
        lambda p: {"product_code": p["Product"], "customer_code": p["Customer"], "period": p["Period"], "scenario": p["Scenario"], "demand": decimal(p["Demand"]), "market_code": p["Market"]},
    ),
    (
        "Discount",
        domain.contract_discounts,
        lambda p: {"contract_code": p["Contract"], "customer_code": p["Customer"], "flexibility": decimal(p["Flexibility"]), "discount": decimal(p["Discount"])},
    ),
)


def _source_payloads(session: Session, import_id: UUID, source_table: str):
    statement = (
        select(DatasetRecord.payload)
        .where(DatasetRecord.import_id == import_id, DatasetRecord.source_table_name == source_table)
        .order_by(DatasetRecord.source_row)
        .execution_options(yield_per=settings.import_batch_size)
    )
    return session.scalars(statement)


def _insert_batches(session: Session, target: Table, rows: list[dict[str, Any]]) -> None:
    for start in range(0, len(rows), settings.import_batch_size):
        session.execute(insert(target), rows[start : start + settings.import_batch_size])


def materialize_dataset(session: Session, *, import_id: UUID, dataset_id: UUID) -> dict[str, int]:
    """Copy validated staging records into relational tables in FK-safe order."""
    counts: dict[str, int] = {}

    period_payload = session.scalar(
        select(DatasetRecord.payload).where(
            DatasetRecord.import_id == import_id,
            DatasetRecord.source_table_name == "Periods",
        )
    )
    if period_payload is None:
        raise ValueError("No se encontró el horizonte de planificación validado.")
    period_rows = [{"dataset_id": dataset_id, "period": period} for period in range(1, int(period_payload["N_periods"]) + 1)]
    _insert_batches(session, domain.periods, period_rows)
    counts[domain.periods.name] = len(period_rows)

    for source_table, target, mapper in MATERIALIZERS:
        rows = [{"dataset_id": dataset_id, **mapper(payload)} for payload in _source_payloads(session, import_id, source_table)]
        _insert_batches(session, target, rows)
        counts[target.name] = len(rows)

    session.flush()
    return counts
