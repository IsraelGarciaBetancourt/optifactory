from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import domain
from app.models.etl import Dataset, DatasetImport
from app.services.production_resources import NoActiveDatasetError, build_production_resources_overview


def make_session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine)


def seed_active_dataset(db: Session) -> Dataset:
    dataset_import = DatasetImport(
        id=uuid4(),
        original_filename="Data_Short.xlsx",
        stored_path="/tmp/Data_Short.xlsx",
        sha256="a" * 64,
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
    db.execute(insert(domain.machines), [
        {"dataset_id": dataset_id, "machine_code": "M10"},
        {"dataset_id": dataset_id, "machine_code": "M2"},
    ])
    db.execute(insert(domain.periods), [
        {"dataset_id": dataset_id, "period": 1},
        {"dataset_id": dataset_id, "period": 2},
    ])
    db.execute(insert(domain.stages), [
        {"dataset_id": dataset_id, "stage": 1},
        {"dataset_id": dataset_id, "stage": 5},
    ])
    db.execute(insert(domain.product_stages), [
        {"dataset_id": dataset_id, "product_code": "A", "stage": 5, "sequence_order": 2},
        {"dataset_id": dataset_id, "product_code": "A", "stage": 1, "sequence_order": 1},
        {"dataset_id": dataset_id, "product_code": "B", "stage": 1, "sequence_order": 1},
    ])
    db.execute(insert(domain.product_machines), [
        {"dataset_id": dataset_id, "product_code": "A", "machine_code": "M10"},
        {"dataset_id": dataset_id, "product_code": "A", "machine_code": "M2"},
        {"dataset_id": dataset_id, "product_code": "B", "machine_code": "M2"},
    ])
    db.execute(insert(domain.operation_times), [
        {"dataset_id": dataset_id, "product_code": "A", "machine_code": "M10", "production_time": Decimal("2.5")},
        {"dataset_id": dataset_id, "product_code": "A", "machine_code": "M2", "production_time": Decimal("1.25")},
        {"dataset_id": dataset_id, "product_code": "B", "machine_code": "M2", "production_time": Decimal("3")},
    ])
    db.execute(insert(domain.machine_capacities), [
        {"dataset_id": dataset_id, "machine_code": "M2", "period": 1, "regular_time": 100, "overtime": 10},
        {"dataset_id": dataset_id, "machine_code": "M2", "period": 2, "regular_time": 120, "overtime": 12},
        {"dataset_id": dataset_id, "machine_code": "M10", "period": 1, "regular_time": 80, "overtime": 8},
        {"dataset_id": dataset_id, "machine_code": "M10", "period": 2, "regular_time": 90, "overtime": 9},
    ])
    db.commit()
    return dataset


def test_overview_groups_routes_machines_and_capacities() -> None:
    with make_session() as db:
        dataset = seed_active_dataset(db)
        overview = build_production_resources_overview(db)

    assert overview["dataset"]["id"] == dataset.id
    assert overview["summary"]["product_count"] == 2
    assert overview["summary"]["machine_count"] == 2
    assert overview["summary"]["route_relation_count"] == 3
    assert overview["summary"]["capacity_record_count"] == 4
    assert overview["summary"]["total_regular_capacity"] == Decimal("390")
    assert overview["summary"]["total_overtime_capacity"] == Decimal("39")
    assert [item["machine_code"] for item in overview["machines"]] == ["M2", "M10"]
    assert [item["stage"] for item in overview["products"][0]["route"]] == [1, 5]
    assert [item["machine_code"] for item in overview["products"][0]["machines"]] == ["M2", "M10"]
    assert overview["machines"][0]["capacities"][1]["regular_time"] == Decimal("120")


def test_overview_requires_an_active_dataset() -> None:
    with make_session() as db:
        with pytest.raises(NoActiveDatasetError, match="dataset activo"):
            build_production_resources_overview(db)
