export type InventoryNumeric = number | string;

export type InventoryRun = {
  id: string;
  scenario: number;
  contract_code: string;
  flexibility: InventoryNumeric;
  objective_value: InventoryNumeric;
  solver_name: string;
  solver_version: string | null;
  capacity_policy: string | null;
  created_at: string;
  finished_at: string | null;
};

export type InventoryPeriodSummary = {
  period: number;
  opening_inventory: InventoryNumeric;
  production: InventoryNumeric;
  available_inventory: InventoryNumeric;
  contract_demand: InventoryNumeric;
  non_contract_sales: InventoryNumeric;
  total_outflow: InventoryNumeric;
  ending_inventory: InventoryNumeric;
  holding_cost: InventoryNumeric;
};

export type InventoryProductPeriod = InventoryPeriodSummary & {
  product_code: string;
  balance_variance: InventoryNumeric;
  status: "carried" | "zero" | "imbalance";
};

export type InventoryProductSummary = {
  product_code: string;
  initial_inventory: InventoryNumeric;
  total_production: InventoryNumeric;
  total_contract_demand: InventoryNumeric;
  total_non_contract_sales: InventoryNumeric;
  total_outflow: InventoryNumeric;
  inventory_carried_total: InventoryNumeric;
  final_inventory: InventoryNumeric;
  peak_inventory: InventoryNumeric;
  peak_inventory_period: number | null;
  periods_with_stock: number;
  periods_without_stock: number;
  holding_cost: InventoryNumeric;
  max_abs_balance_variance: InventoryNumeric;
  status: "carried" | "zero" | "imbalance";
};

export type InventoryOverview = {
  dataset: {
    id: string;
    original_filename: string;
    version: string;
    created_at: string;
  };
  selected_run: InventoryRun;
  available_runs: InventoryRun[];
  assumptions: {
    currency_code: string;
    currency_is_project_assumption: boolean;
    balance_formula: string;
    storage_capacity_available: boolean;
    safety_stock_modeled: boolean;
    backorders_allowed: boolean;
    zero_inventory_note: string;
  };
  summary: {
    product_count: number;
    period_count: number;
    initial_inventory_total: InventoryNumeric;
    total_production: InventoryNumeric;
    total_contract_demand: InventoryNumeric;
    total_non_contract_sales: InventoryNumeric;
    total_outflow: InventoryNumeric;
    inventory_carried_total: InventoryNumeric;
    final_inventory_total: InventoryNumeric;
    peak_total_inventory: InventoryNumeric;
    peak_inventory_period: number | null;
    product_periods_with_stock: number;
    product_periods_without_stock: number;
    products_without_final_stock: number;
    total_holding_cost: InventoryNumeric;
    holding_cost_rate: InventoryNumeric;
    max_abs_balance_variance: InventoryNumeric;
  };
  products: string[];
  periods: number[];
  period_summaries: InventoryPeriodSummary[];
  product_summaries: InventoryProductSummary[];
  inventory_rows: InventoryProductPeriod[];
};
