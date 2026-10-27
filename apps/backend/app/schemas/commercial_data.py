from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class CommercialDatasetResponse(BaseModel):
    id: UUID
    original_filename: str
    version: str
    created_at: datetime


class CommercialSummaryResponse(BaseModel):
    product_count: int
    market_count: int
    customer_count: int
    scenario_count: int
    period_count: int
    price_count: int
    non_contract_demand_count: int
    forecast_count: int
    contract_demand_count: int
    contract_term_count: int
    source_probability_total: Decimal
    normalized_probability_total: Decimal


class DemandScenarioResponse(BaseModel):
    scenario: int
    source_probability: Decimal
    normalized_probability: Decimal


class ProductMarketResponse(BaseModel):
    product_code: str
    market_code: str


class CustomerMarketResponse(BaseModel):
    customer_code: str
    market_code: str


class NonContractPriceResponse(BaseModel):
    product_code: str
    market_code: str
    period: int
    sales_price: Decimal


class NonContractDemandResponse(BaseModel):
    product_code: str
    market_code: str
    period: int
    scenario: int
    demand: Decimal


class ContractForecastResponse(BaseModel):
    product_code: str
    customer_code: str
    period: int
    forecast: Decimal
    market_code: str
    base_sales_price: Decimal


class ContractDemandResponse(BaseModel):
    product_code: str
    customer_code: str
    period: int
    scenario: int
    demand: Decimal
    market_code: str


class ContractTermResponse(BaseModel):
    contract_code: str
    customer_code: str
    flexibility: Decimal
    discount: Decimal


class CommercialDataOverviewResponse(BaseModel):
    dataset: CommercialDatasetResponse
    summary: CommercialSummaryResponse
    products: list[str]
    markets: list[str]
    customers: list[str]
    periods: list[int]
    scenarios: list[DemandScenarioResponse]
    product_markets: list[ProductMarketResponse]
    customer_markets: list[CustomerMarketResponse]
    non_contract_prices: list[NonContractPriceResponse]
    non_contract_demands: list[NonContractDemandResponse]
    contract_forecasts: list[ContractForecastResponse]
    contract_demands: list[ContractDemandResponse]
    contract_terms: list[ContractTermResponse]
