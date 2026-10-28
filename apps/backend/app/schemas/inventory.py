from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class InventoryDatasetResponse(BaseModel):
    id: UUID
    original_filename: str
    version: str
    created_at: datetime


class InventoryRunResponse(BaseModel):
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


class InventoryAssumptionsResponse(BaseModel):
    currency_code: str
    currency_is_project_assumption: bool
    balance_formula: str
    storage_capacity_available: bool
    safety_stock_modeled: bool
    backorders_allowed: bool
    zero_inventory_note: str


class InventorySummaryResponse(BaseModel):
    product_count: int
    period_count: int
    initial_inventory_total: Decimal
    total_production: Decimal
    total_contract_demand: Decimal
    total_non_contract_sales: Decimal
    total_outflow: Decimal
    inventory_carried_total: Decimal
    final_inventory_total: Decimal
    peak_total_inventory: Decimal
    peak_inventory_period: int | None
    product_periods_with_stock: int
    product_periods_without_stock: int
    products_without_final_stock: int
    total_holding_cost: Decimal
    holding_cost_rate: Decimal
    max_abs_balance_variance: Decimal


class InventoryPeriodResponse(BaseModel):
    period: int
    opening_inventory: Decimal
    production: Decimal
    available_inventory: Decimal
    contract_demand: Decimal
    non_contract_sales: Decimal
    total_outflow: Decimal
    ending_inventory: Decimal
    holding_cost: Decimal


class InventoryProductPeriodResponse(BaseModel):
    product_code: str
    period: int
    opening_inventory: Decimal
    production: Decimal
    available_inventory: Decimal
    contract_demand: Decimal
    non_contract_sales: Decimal
    total_outflow: Decimal
    ending_inventory: Decimal
    holding_cost: Decimal
    balance_variance: Decimal
    status: str


class InventoryProductSummaryResponse(BaseModel):
    product_code: str
    initial_inventory: Decimal
    total_production: Decimal
    total_contract_demand: Decimal
    total_non_contract_sales: Decimal
    total_outflow: Decimal
    inventory_carried_total: Decimal
    final_inventory: Decimal
    peak_inventory: Decimal
    peak_inventory_period: int | None
    periods_with_stock: int
    periods_without_stock: int
    holding_cost: Decimal
    max_abs_balance_variance: Decimal
    status: str


class InventoryOverviewResponse(BaseModel):
    dataset: InventoryDatasetResponse
    selected_run: InventoryRunResponse
    available_runs: list[InventoryRunResponse]
    assumptions: InventoryAssumptionsResponse
    summary: InventorySummaryResponse
    products: list[str]
    periods: list[int]
    period_summaries: list[InventoryPeriodResponse]
    product_summaries: list[InventoryProductSummaryResponse]
    inventory_rows: list[InventoryProductPeriodResponse]
