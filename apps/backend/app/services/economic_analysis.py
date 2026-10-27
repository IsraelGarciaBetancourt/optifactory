from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import domain
from app.services.datasets import get_active_dataset


USD_ASSUMPTIONS = {
    "currency_code": "USD",
    "currency_symbol": "$",
    "currency_is_project_assumption": True,
    "currency_note": "USD fue seleccionado para el proyecto; el dataset original no declara la moneda.",
    "direct_margin_note": "Precio menos costo de producto. No equivale a utilidad neta contable.",
    "machine_costs_included_in_direct_margin": False,
    "holding_cost_included_in_direct_margin": False,
}


def _rows_as_dicts(db: Session, statement) -> list[dict[str, Any]]:
    return [dict(row) for row in db.execute(statement).mappings().all()]


def _average(values: list[Decimal]) -> Decimal:
    return sum(values, Decimal("0")) / len(values) if values else Decimal("0")


def _margin_percentage(margin: Decimal, price: Decimal) -> Decimal:
    return (margin / price * Decimal("100")) if price else Decimal("0")


def build_economic_analysis_overview(db: Session) -> dict[str, Any]:
    dataset, dataset_import = get_active_dataset(db)
    dataset_id = dataset.id

    products = list(db.scalars(
        select(domain.products.c.product_code)
        .where(domain.products.c.dataset_id == dataset_id)
        .order_by(domain.products.c.product_code)
    ))
    markets = list(db.scalars(
        select(domain.markets.c.market_code)
        .where(domain.markets.c.dataset_id == dataset_id)
        .order_by(domain.markets.c.market_code)
    ))
    customers = list(db.scalars(
        select(domain.customers.c.customer_code)
        .where(domain.customers.c.dataset_id == dataset_id)
        .order_by(domain.customers.c.customer_code)
    ))
    periods = list(db.scalars(
        select(domain.periods.c.period)
        .where(domain.periods.c.dataset_id == dataset_id)
        .order_by(domain.periods.c.period)
    ))
    scenarios = list(db.scalars(
        select(domain.scenarios.c.scenario)
        .where(domain.scenarios.c.dataset_id == dataset_id)
        .order_by(domain.scenarios.c.scenario)
    ))

    product_cost_rows = _rows_as_dicts(
        db,
        select(
            domain.product_lot_costs.c.product_code,
            domain.product_lot_costs.c.minimum_lot_size,
            domain.product_lot_costs.c.cost.label("product_cost"),
            domain.product_lot_costs.c.initial_end_stock.label("initial_stock"),
        )
        .where(domain.product_lot_costs.c.dataset_id == dataset_id)
        .order_by(domain.product_lot_costs.c.product_code),
    )
    machine_cost_rows = _rows_as_dicts(
        db,
        select(
            domain.overtime_costs.c.machine_code,
            domain.overtime_costs.c.cost,
            domain.overtime_costs.c.incremental_cost,
        )
        .where(domain.overtime_costs.c.dataset_id == dataset_id)
        .order_by(domain.overtime_costs.c.machine_code),
    )
    holding_cost = db.scalar(
        select(domain.holding_costs.c.holding_cost)
        .where(domain.holding_costs.c.dataset_id == dataset_id)
    ) or Decimal("0")

    product_cost_by_code = {
        row["product_code"]: row["product_cost"] for row in product_cost_rows
    }
    non_contract_prices = _rows_as_dicts(
        db,
        select(
            domain.non_contract_prices.c.product_code,
            domain.non_contract_prices.c.market_code,
            domain.non_contract_prices.c.period,
            domain.non_contract_prices.c.sales_price,
        )
        .where(domain.non_contract_prices.c.dataset_id == dataset_id)
        .order_by(
            domain.non_contract_prices.c.product_code,
            domain.non_contract_prices.c.market_code,
            domain.non_contract_prices.c.period,
        ),
    )
    contract_prices = _rows_as_dicts(
        db,
        select(
            domain.contract_forecasts.c.product_code,
            domain.contract_forecasts.c.customer_code,
            domain.contract_forecasts.c.market_code,
            domain.contract_forecasts.c.period,
            domain.contract_forecasts.c.base_sales_price,
        )
        .where(domain.contract_forecasts.c.dataset_id == dataset_id)
        .order_by(
            domain.contract_forecasts.c.customer_code,
            domain.contract_forecasts.c.product_code,
            domain.contract_forecasts.c.period,
        ),
    )

    non_contract_economics = []
    for row in non_contract_prices:
        product_cost = product_cost_by_code.get(row["product_code"], Decimal("0"))
        margin = row["sales_price"] - product_cost
        non_contract_economics.append(
            {
                **row,
                "product_cost": product_cost,
                "direct_unit_margin": margin,
                "direct_margin_pct": _margin_percentage(margin, row["sales_price"]),
            }
        )

    contract_economics = []
    for row in contract_prices:
        product_cost = product_cost_by_code.get(row["product_code"], Decimal("0"))
        margin = row["base_sales_price"] - product_cost
        contract_economics.append(
            {
                **row,
                "product_cost": product_cost,
                "base_direct_unit_margin": margin,
                "base_direct_margin_pct": _margin_percentage(margin, row["base_sales_price"]),
            }
        )

    non_contract_demands = _rows_as_dicts(
        db,
        select(
            domain.non_contract_demands.c.product_code,
            domain.non_contract_demands.c.period,
            domain.non_contract_demands.c.scenario,
            domain.non_contract_demands.c.demand,
            domain.non_contract_demands.c.market_code,
        )
        .where(domain.non_contract_demands.c.dataset_id == dataset_id)
        .order_by(
            domain.non_contract_demands.c.product_code,
            domain.non_contract_demands.c.market_code,
            domain.non_contract_demands.c.scenario,
            domain.non_contract_demands.c.period,
        ),
    )
    contract_demands = _rows_as_dicts(
        db,
        select(
            domain.contract_demands.c.product_code,
            domain.contract_demands.c.period,
            domain.contract_demands.c.scenario,
            domain.contract_demands.c.demand,
            domain.contract_demands.c.market_code,
            domain.contract_demands.c.customer_code,
        )
        .where(domain.contract_demands.c.dataset_id == dataset_id)
        .order_by(
            domain.contract_demands.c.customer_code,
            domain.contract_demands.c.product_code,
            domain.contract_demands.c.scenario,
            domain.contract_demands.c.period,
        ),
    )
    contract_terms = _rows_as_dicts(
        db,
        select(
            domain.contract_discounts.c.contract_code,
            domain.contract_discounts.c.customer_code,
            domain.contract_discounts.c.flexibility,
            domain.contract_discounts.c.discount,
        )
        .where(domain.contract_discounts.c.dataset_id == dataset_id)
        .order_by(domain.contract_discounts.c.customer_code, domain.contract_discounts.c.flexibility),
    )

    product_cost_values = [row["product_cost"] for row in product_cost_rows]
    non_contract_price_values = [row["sales_price"] for row in non_contract_prices]
    contract_price_values = [row["base_sales_price"] for row in contract_prices]

    return {
        "dataset": {
            "id": dataset.id,
            "original_filename": dataset_import.original_filename,
            "version": dataset.version,
            "created_at": dataset.created_at,
        },
        "assumptions": USD_ASSUMPTIONS,
        "summary": {
            "product_count": len(product_cost_rows),
            "machine_count": len(machine_cost_rows),
            "non_contract_price_count": len(non_contract_economics),
            "contract_price_count": len(contract_economics),
            "profitable_non_contract_price_count": sum(
                row["direct_unit_margin"] > 0 for row in non_contract_economics
            ),
            "profitable_contract_base_price_count": sum(
                row["base_direct_unit_margin"] > 0 for row in contract_economics
            ),
            "average_product_cost": _average(product_cost_values),
            "average_non_contract_price": _average(non_contract_price_values),
            "average_contract_base_price": _average(contract_price_values),
            "holding_cost": holding_cost,
        },
        "products": products,
        "markets": markets,
        "customers": customers,
        "periods": periods,
        "scenarios": scenarios,
        "product_costs": product_cost_rows,
        "machine_costs": machine_cost_rows,
        "non_contract_economics": non_contract_economics,
        "contract_economics": contract_economics,
        "non_contract_demands": non_contract_demands,
        "contract_demands": contract_demands,
        "contract_terms": contract_terms,
    }
