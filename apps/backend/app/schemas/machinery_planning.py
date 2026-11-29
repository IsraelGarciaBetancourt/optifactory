from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class MachineryPlanningDatasetResponse(BaseModel):
    id: UUID
    original_filename: str
    version: str
    created_at: datetime


class MachineryPlanningRunResponse(BaseModel):
    id: UUID
    scenario: int
    contract_code: str
    flexibility: Decimal
    objective_value: Decimal
    solver_name: str
    solver_version: str | None
    capacity_policy: str | None = None
    created_at: datetime
    finished_at: datetime | None


class MachineryPlanningAssumptionsResponse(BaseModel):
    planning_level: str
    source_unit_rule: str
    critical_threshold_pct: Decimal
    high_load_threshold_pct: Decimal
    load_formula: str
    scheduling_limitation: str


class MachineryPlanningSummaryResponse(BaseModel):
    machine_count: int
    period_count: int
    total_regular_capacity: Decimal
    total_overtime_capacity: Decimal
    total_regular_used: Decimal
    total_overtime_used: Decimal
    total_used: Decimal
    processing_seconds: Decimal | None = None
    setup_seconds: Decimal | None = None
    total_free_capacity: Decimal
    overall_utilization_pct: Decimal
    max_utilization_pct: Decimal
    critical_machine_period_count: int
    high_load_machine_period_count: int
    machine_periods_with_overtime: int
    idle_machine_period_count: int
    total_machine_cost: Decimal


class MachinePeriodResponse(BaseModel):
    machine_code: str
    period: int
    regular_capacity: Decimal
    overtime_capacity: Decimal
    total_capacity: Decimal
    regular_used: Decimal
    overtime_used: Decimal
    total_used: Decimal
    free_capacity: Decimal
    utilization_pct: Decimal
    regular_usage_pct: Decimal
    overtime_usage_pct: Decimal
    machine_cost: Decimal
    status: str


class MachineSummaryResponse(BaseModel):
    machine_code: str
    total_regular_capacity: Decimal
    total_overtime_capacity: Decimal
    total_used: Decimal
    total_free_capacity: Decimal
    utilization_pct: Decimal
    max_period_utilization_pct: Decimal
    overtime_used: Decimal
    periods_with_overtime: int
    critical_periods: int
    machine_cost: Decimal
    status: str


class ProductMachineLoadResponse(BaseModel):
    product_code: str
    machine_code: str
    period: int
    production: Decimal
    production_time: Decimal
    calculated_load: Decimal
    share_of_machine_load_pct: Decimal


class MachineryPlanningOverviewResponse(BaseModel):
    dataset: MachineryPlanningDatasetResponse
    selected_run: MachineryPlanningRunResponse
    available_runs: list[MachineryPlanningRunResponse]
    assumptions: MachineryPlanningAssumptionsResponse
    summary: MachineryPlanningSummaryResponse
    periods: list[int]
    machines: list[str]
    machine_periods: list[MachinePeriodResponse]
    machine_summaries: list[MachineSummaryResponse]
    product_machine_loads: list[ProductMachineLoadResponse]
