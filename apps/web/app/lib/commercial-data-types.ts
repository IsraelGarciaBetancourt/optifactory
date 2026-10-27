export type CommercialNumericValue = number | string;

export type DemandScenario = {
  scenario: number;
  source_probability: CommercialNumericValue;
  normalized_probability: CommercialNumericValue;
};

export type NonContractPrice = {
  product_code: string;
  market_code: string;
  period: number;
  sales_price: CommercialNumericValue;
};

export type NonContractDemand = {
  product_code: string;
  market_code: string;
  period: number;
  scenario: number;
  demand: CommercialNumericValue;
};

export type ContractForecast = {
  product_code: string;
  customer_code: string;
  period: number;
  forecast: CommercialNumericValue;
  market_code: string;
  base_sales_price: CommercialNumericValue;
};

export type ContractDemand = {
  product_code: string;
  customer_code: string;
  period: number;
  scenario: number;
  demand: CommercialNumericValue;
  market_code: string;
};

export type ContractTerm = {
  contract_code: string;
  customer_code: string;
  flexibility: CommercialNumericValue;
  discount: CommercialNumericValue;
};

export type CommercialDataOverview = {
  dataset: {
    id: string;
    original_filename: string;
    version: string;
    created_at: string;
  };
  summary: {
    product_count: number;
    market_count: number;
    customer_count: number;
    scenario_count: number;
    period_count: number;
    price_count: number;
    non_contract_demand_count: number;
    forecast_count: number;
    contract_demand_count: number;
    contract_term_count: number;
    source_probability_total: CommercialNumericValue;
    normalized_probability_total: CommercialNumericValue;
  };
  products: string[];
  markets: string[];
  customers: string[];
  periods: number[];
  scenarios: DemandScenario[];
  product_markets: Array<{ product_code: string; market_code: string }>;
  customer_markets: Array<{ customer_code: string; market_code: string }>;
  non_contract_prices: NonContractPrice[];
  non_contract_demands: NonContractDemand[];
  contract_forecasts: ContractForecast[];
  contract_demands: ContractDemand[];
  contract_terms: ContractTerm[];
};
