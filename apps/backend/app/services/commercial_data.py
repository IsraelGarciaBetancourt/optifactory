from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import domain
from app.services.datasets import get_active_dataset


def _rows_as_dicts(db: Session, statement) -> list[dict[str, Any]]:
    return [dict(row) for row in db.execute(statement).mappings().all()]


def build_commercial_data_overview(db: Session) -> dict[str, Any]:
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

    scenarios = _rows_as_dicts(
        db,
        select(
            domain.scenarios.c.scenario,
            domain.scenarios.c.source_probability,
            domain.scenarios.c.normalized_probability,
        )
        .where(domain.scenarios.c.dataset_id == dataset_id)
        .order_by(domain.scenarios.c.scenario),
    )
    product_markets = _rows_as_dicts(
        db,
        select(domain.product_markets.c.product_code, domain.product_markets.c.market_code)
        .where(domain.product_markets.c.dataset_id == dataset_id)
        .order_by(domain.product_markets.c.product_code, domain.product_markets.c.market_code),
    )
    customer_markets = _rows_as_dicts(
        db,
        select(domain.customer_markets.c.customer_code, domain.customer_markets.c.market_code)
        .where(domain.customer_markets.c.dataset_id == dataset_id)
        .order_by(domain.customer_markets.c.customer_code, domain.customer_markets.c.market_code),
    )
    prices = _rows_as_dicts(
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
    non_contract_demands = _rows_as_dicts(
        db,
        select(
            domain.non_contract_demands.c.product_code,
            domain.non_contract_demands.c.market_code,
            domain.non_contract_demands.c.period,
            domain.non_contract_demands.c.scenario,
            domain.non_contract_demands.c.demand,
        )
        .where(domain.non_contract_demands.c.dataset_id == dataset_id)
        .order_by(
            domain.non_contract_demands.c.product_code,
            domain.non_contract_demands.c.market_code,
            domain.non_contract_demands.c.scenario,
            domain.non_contract_demands.c.period,
        ),
    )
    forecasts = _rows_as_dicts(
        db,
        select(
            domain.contract_forecasts.c.product_code,
            domain.contract_forecasts.c.customer_code,
            domain.contract_forecasts.c.period,
            domain.contract_forecasts.c.forecast,
            domain.contract_forecasts.c.market_code,
            domain.contract_forecasts.c.base_sales_price,
        )
        .where(domain.contract_forecasts.c.dataset_id == dataset_id)
        .order_by(
            domain.contract_forecasts.c.customer_code,
            domain.contract_forecasts.c.product_code,
            domain.contract_forecasts.c.period,
        ),
    )
    contract_demands = _rows_as_dicts(
        db,
        select(
            domain.contract_demands.c.product_code,
            domain.contract_demands.c.customer_code,
            domain.contract_demands.c.period,
            domain.contract_demands.c.scenario,
            domain.contract_demands.c.demand,
            domain.contract_demands.c.market_code,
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

    source_probability_total = sum(
        (row["source_probability"] for row in scenarios), Decimal("0")
    )
    normalized_probability_total = sum(
        (row["normalized_probability"] for row in scenarios), Decimal("0")
    )

    return {
        "dataset": {
            "id": dataset.id,
            "original_filename": dataset_import.original_filename,
            "version": dataset.version,
            "created_at": dataset.created_at,
        },
        "summary": {
            "product_count": len(products),
            "market_count": len(markets),
            "customer_count": len(customers),
            "scenario_count": len(scenarios),
            "period_count": len(periods),
            "price_count": len(prices),
            "non_contract_demand_count": len(non_contract_demands),
            "forecast_count": len(forecasts),
            "contract_demand_count": len(contract_demands),
            "contract_term_count": len(contract_terms),
            "source_probability_total": source_probability_total,
            "normalized_probability_total": normalized_probability_total,
        },
        "products": products,
        "markets": markets,
        "customers": customers,
        "periods": periods,
        "scenarios": scenarios,
        "product_markets": product_markets,
        "customer_markets": customer_markets,
        "non_contract_prices": prices,
        "non_contract_demands": non_contract_demands,
        "contract_forecasts": forecasts,
        "contract_demands": contract_demands,
        "contract_terms": contract_terms,
    }
