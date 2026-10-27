from decimal import Decimal
from uuid import uuid4

from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import domain
from app.models.etl import Dataset, DatasetImport
from app.schemas.commercial_data import CommercialDataOverviewResponse
from app.services.commercial_data import build_commercial_data_overview


def make_session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine)


def seed_commercial_dataset(db: Session) -> Dataset:
    dataset_import = DatasetImport(
        id=uuid4(),
        original_filename="Data_Short.xlsx",
        stored_path="/tmp/Data_Short.xlsx",
        sha256="b" * 64,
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

    db.execute(insert(domain.products), [{"dataset_id": dataset_id, "product_code": "A"}])
    db.execute(insert(domain.markets), [{"dataset_id": dataset_id, "market_code": "M1"}])
    db.execute(insert(domain.customers), [{"dataset_id": dataset_id, "customer_code": "C1"}])
    db.execute(insert(domain.periods), [
        {"dataset_id": dataset_id, "period": 1},
        {"dataset_id": dataset_id, "period": 2},
    ])
    db.execute(insert(domain.scenarios), [
        {"dataset_id": dataset_id, "scenario": 1, "source_probability": Decimal("0.51"), "normalized_probability": Decimal("0.5")},
        {"dataset_id": dataset_id, "scenario": 2, "source_probability": Decimal("0.51"), "normalized_probability": Decimal("0.5")},
    ])
    db.execute(insert(domain.contracts), [
        {"dataset_id": dataset_id, "contract_code": "QF", "flexibility": Decimal("0.1")},
    ])
    db.execute(insert(domain.product_markets), [
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1"},
    ])
    db.execute(insert(domain.customer_markets), [
        {"dataset_id": dataset_id, "customer_code": "C1", "market_code": "M1"},
    ])
    db.execute(insert(domain.product_customers), [
        {"dataset_id": dataset_id, "product_code": "A", "customer_code": "C1"},
    ])
    db.execute(insert(domain.non_contract_prices), [
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1", "period": 1, "sales_price": Decimal("10")},
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1", "period": 2, "sales_price": Decimal("12")},
    ])
    db.execute(insert(domain.non_contract_demands), [
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1", "period": 1, "scenario": 1, "demand": Decimal("20")},
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1", "period": 2, "scenario": 1, "demand": Decimal("25")},
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1", "period": 1, "scenario": 2, "demand": Decimal("30")},
        {"dataset_id": dataset_id, "product_code": "A", "market_code": "M1", "period": 2, "scenario": 2, "demand": Decimal("35")},
    ])
    db.execute(insert(domain.contract_forecasts), [
        {"dataset_id": dataset_id, "product_code": "A", "customer_code": "C1", "period": 1, "forecast": Decimal("14"), "market_code": "M1", "base_sales_price": Decimal("9")},
        {"dataset_id": dataset_id, "product_code": "A", "customer_code": "C1", "period": 2, "forecast": Decimal("16"), "market_code": "M1", "base_sales_price": Decimal("9.5")},
    ])
    db.execute(insert(domain.contract_demands), [
        {"dataset_id": dataset_id, "product_code": "A", "customer_code": "C1", "period": 1, "scenario": 1, "demand": Decimal("13"), "market_code": "M1"},
        {"dataset_id": dataset_id, "product_code": "A", "customer_code": "C1", "period": 2, "scenario": 1, "demand": Decimal("17"), "market_code": "M1"},
    ])
    db.execute(insert(domain.contract_discounts), [
        {"dataset_id": dataset_id, "contract_code": "QF", "customer_code": "C1", "flexibility": Decimal("0.1"), "discount": Decimal("0.3")},
    ])
    db.commit()
    return dataset


def test_commercial_overview_preserves_scenarios_and_sales_inputs() -> None:
    with make_session() as db:
        dataset = seed_commercial_dataset(db)
        dataset_id = dataset.id
        overview = build_commercial_data_overview(db)
        response = CommercialDataOverviewResponse.model_validate(overview)

    assert response.dataset.id == dataset_id
    assert response.summary.market_count == 1
    assert response.summary.scenario_count == 2
    assert response.summary.price_count == 2
    assert response.summary.non_contract_demand_count == 4
    assert response.summary.forecast_count == 2
    assert response.summary.contract_demand_count == 2
    assert response.summary.source_probability_total == Decimal("1.02")
    assert response.summary.normalized_probability_total == Decimal("1.0")
    assert response.non_contract_demands[2].scenario == 2
    assert response.contract_terms[0].discount == Decimal("0.3")
