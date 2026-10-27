from decimal import Decimal
from uuid import uuid4

from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import domain
from app.models.etl import Dataset, DatasetImport
from app.schemas.economic_analysis import EconomicAnalysisOverviewResponse
from app.services.economic_analysis import build_economic_analysis_overview


def make_session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine)


def seed_economic_dataset(db: Session) -> Dataset:
    dataset_import = DatasetImport(
        id=uuid4(),
        original_filename="Data_Short.xlsx",
        stored_path="/tmp/Data_Short.xlsx",
        sha256="c" * 64,
        file_size_bytes=1024,
        status="succeeded",
        phase="completed",
        progress_rows=1442,
        source_metadata={},
    )
    dataset = Dataset(
        id=uuid4(),
        source_import=dataset_import,
        version="cable_dataset_v1",
        is_active=True,
    )
    db.add(dataset)
    db.flush()
    dataset_id = dataset.id

    db.execute(insert(domain.products), [
        {"dataset_id": dataset_id, "product_code": "A"},
        {"dataset_id": dataset_id, "product_code": "B"},
    ])
    db.execute(insert(domain.markets), [{"dataset_id": dataset_id, "market_code": "M1"}])
    db.execute(insert(domain.customers), [{"dataset_id": dataset_id, "customer_code": "C1"}])
    db.execute(insert(domain.machines), [{"dataset_id": dataset_id, "machine_code": "MX"}])
    db.execute(insert(domain.periods), [{"dataset_id": dataset_id, "period": 1}])
    db.execute(insert(domain.scenarios), [
        {"dataset_id": dataset_id, "scenario": 1, "source_probability": Decimal("1"), "normalized_probability": Decimal("1")},
    ])
    db.execute(insert(domain.contracts), [
        {"dataset_id": dataset_id, "contract_code": "QF", "flexibility": Decimal("0.1")},
    ])
    db.execute(insert(domain.product_lot_costs), [
        {"dataset_id": dataset_id, "product_code": "A", "minimum_lot_size": 10, "cost": Decimal("4"), "initial_end_stock": 2},
        {"dataset_id": dataset_id, "product_code": "B", "minimum_lot_size": 5, "cost": Decimal("6"), "initial_end_stock": 1},
    ])
    db.execute(insert(domain.overtime_costs), [
        {"dataset_id": dataset_id, "machine_code": "MX", "cost": Decimal("0.2"), "incremental_cost": Decimal("0.5")},
    ])
    db.execute(insert(domain.holding_costs), [
        {"dataset_id": dataset_id, "holding_cost": Decimal("0.01")},
    ])
    db.execute(insert(domain.non_contract_prices), [
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1", "period": 1, "sales_price": Decimal("10")},
        {"dataset_id": dataset_id, "product_code": "B", "market_code": "M1", "period": 1, "sales_price": Decimal("5")},
    ])
    db.execute(insert(domain.non_contract_demands), [
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1", "period": 1, "scenario": 1, "demand": Decimal("20")},
        {"dataset_id": dataset_id, "product_code": "B", "market_code": "M1", "period": 1, "scenario": 1, "demand": Decimal("30")},
    ])
    db.execute(insert(domain.contract_forecasts), [
        {"dataset_id": dataset_id, "product_code": "A", "customer_code": "C1", "period": 1, "forecast": 10, "market_code": "M1", "base_sales_price": Decimal("8")},
    ])
    db.execute(insert(domain.contract_demands), [
        {"dataset_id": dataset_id, "product_code": "A", "customer_code": "C1", "period": 1, "scenario": 1, "demand": 12, "market_code": "M1"},
    ])
    db.execute(insert(domain.contract_discounts), [
        {"dataset_id": dataset_id, "contract_code": "QF", "customer_code": "C1", "flexibility": Decimal("0.1"), "discount": Decimal("0.25")},
    ])
    db.commit()
    return dataset


def test_economic_overview_calculates_only_direct_product_margin() -> None:
    with make_session() as db:
        dataset = seed_economic_dataset(db)
        dataset_id = dataset.id
        response = EconomicAnalysisOverviewResponse.model_validate(
            build_economic_analysis_overview(db)
        )

    assert response.dataset.id == dataset_id
    assert response.assumptions.currency_code == "USD"
    assert response.assumptions.currency_is_project_assumption is True
    assert response.assumptions.machine_costs_included_in_direct_margin is False
    assert response.summary.average_product_cost == Decimal("5")
    assert response.summary.profitable_non_contract_price_count == 1
    assert response.non_contract_economics[0].direct_unit_margin == Decimal("6")
    assert response.non_contract_economics[0].direct_margin_pct == Decimal("60")
    assert response.non_contract_economics[1].direct_unit_margin == Decimal("-1")
    assert response.contract_economics[0].base_direct_unit_margin == Decimal("4")
    assert response.machine_costs[0].incremental_cost == Decimal("0.5")
    assert response.summary.holding_cost == Decimal("0.01")
