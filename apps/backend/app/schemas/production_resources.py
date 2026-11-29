from datetime import datetime
from decimal import Decimal
from uuid import UUID
from typing import Any

from pydantic import BaseModel


class ProductionDatasetResponse(BaseModel):
    id: UUID
    original_filename: str
    version: str
    created_at: datetime


class ProductionResourcesSummaryResponse(BaseModel):
    product_count: int
    machine_count: int
    stage_count: int
    period_count: int
    scenario_count: int
    min_lot_size: Decimal | None = None
    max_lot_size: Decimal | None = None
    initial_inventory: Decimal | None = None
    route_relation_count: int
    compatibility_count: int
    processing_time_count: int
    capacity_record_count: int
    total_regular_capacity: Decimal
    total_overtime_capacity: Decimal


class ProductRouteStageResponse(BaseModel):
    stage: int
    sequence_order: int


class ProductMachineResponse(BaseModel):
    machine_code: str
    production_time: Decimal | None


class ProductResourceResponse(BaseModel):
    product_code: str
    route: list[ProductRouteStageResponse]
    machines: list[ProductMachineResponse]


class MachineProductResponse(BaseModel):
    product_code: str
    production_time: Decimal | None


class MachineCapacityResponse(BaseModel):
    period: int
    regular_time: Decimal
    overtime: Decimal


class MachineResourceResponse(BaseModel):
    machine_code: str
    products: list[MachineProductResponse]
    capacities: list[MachineCapacityResponse]
    total_regular_time: Decimal
    total_overtime: Decimal


class ProductionResourcesOverviewResponse(BaseModel):
    dataset: ProductionDatasetResponse
    summary: ProductionResourcesSummaryResponse
    periods: list[int]
    stages: list[int]
    products: list[ProductResourceResponse]
    machines: list[MachineResourceResponse]
    simulation: dict[str, Any] | None = None
