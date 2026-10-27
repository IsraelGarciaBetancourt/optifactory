export type EconomicNumericValue = number | string;

export type ProductCost = {
  product_code: string;
  minimum_lot_size: EconomicNumericValue;
  product_cost: EconomicNumericValue;
  initial_stock: EconomicNumericValue;
};

export type MachineCost = {
  machine_code: string;
  cost: EconomicNumericValue;
  incremental_cost: EconomicNumericValue;
};

export type NonContractEconomic = {
  product_code: string;
  market_code: string;
  period: number;
  sales_price: EconomicNumericValue;
  product_cost: EconomicNumericValue;
  direct_unit_margin: EconomicNumericValue;
  direct_margin_pct: EconomicNumericValue;
};

export type ContractEconomic = {
  product_code: string;
  customer_code: string;
  market_code: string;
  period: number;
  base_sales_price: EconomicNumericValue;
  product_cost: EconomicNumericValue;
  base_direct_unit_margin: EconomicNumericValue;
  base_direct_margin_pct: EconomicNumericValue;
};

export type EconomicDemand = {
  product_code: string;
  period: number;
  scenario: number;
  demand: EconomicNumericValue;
  market_code: string;
  customer_code: string | null;
};

export type EconomicContractTerm = {
  contract_code: string;
  customer_code: string;
  flexibility: EconomicNumericValue;
  discount: EconomicNumericValue;
};

export type EconomicAnalysisOverview = {
  dataset: {
    id: string;
    original_filename: string;
    version: string;
    created_at: string;
  };
  assumptions: {
    currency_code: string;
    currency_symbol: string;
    currency_is_project_assumption: boolean;
    currency_note: string;
    direct_margin_note: string;
    machine_costs_included_in_direct_margin: boolean;
    holding_cost_included_in_direct_margin: boolean;
  };
  summary: {
    product_count: number;
    machine_count: number;
    non_contract_price_count: number;
    contract_price_count: number;
    profitable_non_contract_price_count: number;
    profitable_contract_base_price_count: number;
    average_product_cost: EconomicNumericValue;
    average_non_contract_price: EconomicNumericValue;
    average_contract_base_price: EconomicNumericValue;
    holding_cost: EconomicNumericValue;
  };
  products: string[];
  markets: string[];
  customers: string[];
  periods: number[];
  scenarios: number[];
  product_costs: ProductCost[];
  machine_costs: MachineCost[];
  non_contract_economics: NonContractEconomic[];
  contract_economics: ContractEconomic[];
  non_contract_demands: EconomicDemand[];
  contract_demands: EconomicDemand[];
  contract_terms: EconomicContractTerm[];
};
