import type { SimulationConfig } from "./factory-simulation";

export type OptimizationNumeric = number | string;

export type ObjectiveMode = "maximize_margin";
export type MaintenanceMode = "none" | "corrective" | "preventive" | "predictive";

export type OptimizationRunCreatePayload = {
  scenario: number;
  contract_code: string;
  flexibility: OptimizationNumeric;
  objective_mode?: ObjectiveMode;
  enforce_min_lot?: boolean;
  min_lot_multiplier?: OptimizationNumeric;
  maintenance_mode?: MaintenanceMode;
  downtime_pct?: OptimizationNumeric;
  maintenance_cost_per_machine?: OptimizationNumeric;
  changeover_time_per_lot?: OptimizationNumeric;
  setup_cost_per_lot?: OptimizationNumeric;
  validate_schedule?: boolean;
};

export type OptimizationRunSummary = {
  id: string;
  dataset_id: string;
  scenario: number;
  contract_code: string;
  flexibility: OptimizationNumeric;
  status: "queued" | "running" | "succeeded" | "failed" | string;
  phase: string;
  solver_name: string;
  solver_version: string | null;
  solver_status: string | null;
  objective_value: OptimizationNumeric | null;
  result_summary: Record<string, OptimizationNumeric | string | null>;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};

export type OptimizationProductPlan = {
  product_code: string;
  period: number;
  production: OptimizationNumeric;
  contract_demand: OptimizationNumeric;
  non_contract_sales: OptimizationNumeric;
  ending_inventory: OptimizationNumeric;
  contract_revenue: OptimizationNumeric;
  non_contract_revenue: OptimizationNumeric;
  product_cost: OptimizationNumeric;
  holding_cost: OptimizationNumeric;
};

export type OptimizationMachinePlan = {
  machine_code: string;
  period: number;
  regular_capacity: OptimizationNumeric;
  overtime_capacity: OptimizationNumeric;
  regular_used: OptimizationNumeric;
  overtime_used: OptimizationNumeric;
  utilization_pct: OptimizationNumeric;
  machine_cost: OptimizationNumeric;
};

export type OptimizationMarketSale = {
  product_code: string;
  market_code: string;
  period: number;
  available_demand: OptimizationNumeric;
  accepted_sales: OptimizationNumeric;
  unit_price: OptimizationNumeric;
  revenue: OptimizationNumeric;
};

export type OptimizationRunDetail = OptimizationRunSummary & {
  input_snapshot: Record<string, unknown> & {
    machine_workload?: Array<{ machine_code: string; period: number; processing_seconds: OptimizationNumeric; setup_seconds: OptimizationNumeric }>;
    production_activations?: Array<{ product_code: string; period: number; active: 0 | 1 }>;
    lp_sensitivity?: {
      error?: string;
      solver?: { objective: number };
      capacities?: Array<{ machine_code: string; period: number; capacity_type: string; slack_seconds: number; shadow_price_usd_per_second: number | null }>;
      reduced_costs?: Array<{ product_code: string; period: number; market_code: string | null; reduced_cost_usd_per_meter: number | null }>;
    };
    production_schedule?: Array<{ period: number; horizon: number; completion: number; config: SimulationConfig | null; setup_cost: number }>;
  };
  product_plans: OptimizationProductPlan[];
  machine_plans: OptimizationMachinePlan[];
  market_sales: OptimizationMarketSale[];
};

export type ProductionOptimizationOverview = {
  dataset: {
    id: string;
    original_filename: string;
    version: string;
    created_at: string;
  };
  scenarios: Array<{
    scenario: number;
    source_probability: OptimizationNumeric;
    normalized_probability: OptimizationNumeric;
  }>;
  contract_terms: Array<{
    contract_code: string;
    flexibility: OptimizationNumeric;
    discount: OptimizationNumeric;
  }>;
  assumptions: {
    currency_code: string;
    currency_is_project_assumption: boolean;
    model_type: string;
    solver: string;
    contract_demand_rule: string;
    non_contract_rule: string;
    machine_cost_rule: string;
    source_unit_rule: string;
  };
  recent_runs: OptimizationRunSummary[];
};
