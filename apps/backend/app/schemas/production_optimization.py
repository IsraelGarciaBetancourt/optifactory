from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class OptimizationDatasetResponse(BaseModel):
    id: UUID
    original_filename: str
    version: str
    created_at: datetime


class OptimizationScenarioResponse(BaseModel):
    scenario: int
    source_probability: Decimal
    normalized_probability: Decimal


class OptimizationContractTermResponse(BaseModel):
    contract_code: str
    flexibility: Decimal
    discount: Decimal


class OptimizationAssumptionsResponse(BaseModel):
    currency_code: str
    currency_is_project_assumption: bool
    model_type: str
    solver: str
    contract_demand_rule: str
    non_contract_rule: str
    machine_cost_rule: str
    source_unit_rule: str


class OptimizationRunCreateRequest(BaseModel):
    scenario: int = Field(ge=1)
    contract_code: str = Field(min_length=1, max_length=64)
    flexibility: Decimal = Field(ge=0, le=1)
    objective_mode: str = "maximize_margin"
    enforce_min_lot: bool = True
    min_lot_multiplier: Decimal = Field(default=Decimal("1"), ge=0, le=5)
    maintenance_mode: Literal["none", "corrective", "preventive", "predictive"] = "none"
    downtime_pct: Decimal = Field(default=Decimal("0"), ge=0, le=60)
    maintenance_cost_per_machine: Decimal = Field(default=Decimal("0"), ge=0, le=1000000)
    changeover_time_per_lot: Decimal = Field(default=Decimal("0"), ge=0, le=100000)
    setup_cost_per_lot: Decimal = Field(default=Decimal("0"), ge=0, le=1000000)
    stockout_penalty: Decimal = Field(default=Decimal("0"), ge=0, le=10000)
    min_optional_service_pct: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    validate_schedule: bool = True


class OptimizationExperimentRequest(BaseModel):
    regular_capacity_factor: Decimal = Field(default=Decimal("1"), ge=0, le=3)
    overtime_capacity_factor: Decimal = Field(default=Decimal("1"), ge=0, le=3)
    price_factor: Decimal = Field(default=Decimal("1"), ge=0, le=3)
    product_cost_factor: Decimal = Field(default=Decimal("1"), ge=0, le=3)
    machine_cost_factor: Decimal = Field(default=Decimal("1"), ge=0, le=3)
    holding_cost_factor: Decimal = Field(default=Decimal("1"), ge=0, le=3)
    contract_demand_factor: Decimal = Field(default=Decimal("1"), ge=0, le=3)
    non_contract_demand_factor: Decimal = Field(default=Decimal("1"), ge=0, le=3)
    capacity_machine_code: str | None = Field(default=None, min_length=1, max_length=64)
    capacity_period: int | None = Field(default=None, ge=1)


class OptimizationRunSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dataset_id: UUID
    scenario: int
    contract_code: str
    flexibility: Decimal
    status: str
    phase: str
    solver_name: str
    solver_version: str | None
    solver_status: str | None
    objective_value: Decimal | None
    result_summary: dict[str, Any]
    error_code: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class OptimizationProductPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_code: str
    period: int
    production: Decimal
    contract_demand: Decimal
    non_contract_sales: Decimal
    ending_inventory: Decimal
    contract_revenue: Decimal
    non_contract_revenue: Decimal
    product_cost: Decimal
    holding_cost: Decimal


class OptimizationMachinePlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    machine_code: str
    period: int
    regular_capacity: Decimal
    overtime_capacity: Decimal
    regular_used: Decimal
    overtime_used: Decimal
    utilization_pct: Decimal
    machine_cost: Decimal


class OptimizationMarketSaleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_code: str
    market_code: str
    period: int
    available_demand: Decimal
    accepted_sales: Decimal
    unit_price: Decimal
    revenue: Decimal


class OptimizationRunDetailResponse(OptimizationRunSummaryResponse):
    input_snapshot: dict[str, Any]
    product_plans: list[OptimizationProductPlanResponse] = Field(default_factory=list)
    machine_plans: list[OptimizationMachinePlanResponse] = Field(default_factory=list)
    market_sales: list[OptimizationMarketSaleResponse] = Field(default_factory=list)


class OptimizationOverviewResponse(BaseModel):
    dataset: OptimizationDatasetResponse
    scenarios: list[OptimizationScenarioResponse]
    contract_terms: list[OptimizationContractTermResponse]
    assumptions: OptimizationAssumptionsResponse
    recent_runs: list[OptimizationRunSummaryResponse]
