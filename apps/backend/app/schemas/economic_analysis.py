from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class EconomicDatasetResponse(BaseModel):
    id: UUID
    original_filename: str
    version: str
    created_at: datetime


class EconomicAssumptionsResponse(BaseModel):
    currency_code: str
    currency_symbol: str
    currency_is_project_assumption: bool
    currency_note: str
    direct_margin_note: str
    machine_costs_included_in_direct_margin: bool
    holding_cost_included_in_direct_margin: bool


class EconomicSummaryResponse(BaseModel):
    product_count: int
    machine_count: int
    non_contract_price_count: int
    contract_price_count: int
    profitable_non_contract_price_count: int
    profitable_contract_base_price_count: int
    average_product_cost: Decimal
    average_non_contract_price: Decimal
    average_contract_base_price: Decimal
    holding_cost: Decimal


class ProductCostResponse(BaseModel):
    product_code: str
    minimum_lot_size: Decimal
    product_cost: Decimal
    initial_stock: Decimal


class MachineCostResponse(BaseModel):
    machine_code: str
    cost: Decimal
    incremental_cost: Decimal


class NonContractEconomicResponse(BaseModel):
    product_code: str
    market_code: str
    period: int
    sales_price: Decimal
    product_cost: Decimal
    direct_unit_margin: Decimal
    direct_margin_pct: Decimal


class ContractEconomicResponse(BaseModel):
    product_code: str
    customer_code: str
    market_code: str
    period: int
    base_sales_price: Decimal
    product_cost: Decimal
    base_direct_unit_margin: Decimal
    base_direct_margin_pct: Decimal


class EconomicDemandResponse(BaseModel):
    product_code: str
    period: int
    scenario: int
    demand: Decimal
    market_code: str
    customer_code: str | None = None


class EconomicContractTermResponse(BaseModel):
    contract_code: str
    customer_code: str
    flexibility: Decimal
    discount: Decimal


class EconomicAnalysisOverviewResponse(BaseModel):
    dataset: EconomicDatasetResponse
    assumptions: EconomicAssumptionsResponse
    summary: EconomicSummaryResponse
    products: list[str]
    markets: list[str]
    customers: list[str]
    periods: list[int]
    scenarios: list[int]
    product_costs: list[ProductCostResponse]
    machine_costs: list[MachineCostResponse]
    non_contract_economics: list[NonContractEconomicResponse]
    contract_economics: list[ContractEconomicResponse]
    non_contract_demands: list[EconomicDemandResponse]
    contract_demands: list[EconomicDemandResponse]
    contract_terms: list[EconomicContractTermResponse]
