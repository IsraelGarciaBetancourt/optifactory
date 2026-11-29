export type MachineryNumeric = number | string;

export type MachineryPlanningRun = {
  id: string;
  scenario: number;
  contract_code: string;
  flexibility: MachineryNumeric;
  objective_value: MachineryNumeric;
  solver_name: string;
  solver_version: string | null;
  capacity_policy: string | null;
  created_at: string;
  finished_at: string | null;
};

export type MachinePeriodPlan = {
  machine_code: string;
  period: number;
  regular_capacity: MachineryNumeric;
  overtime_capacity: MachineryNumeric;
  total_capacity: MachineryNumeric;
  regular_used: MachineryNumeric;
  overtime_used: MachineryNumeric;
  total_used: MachineryNumeric;
  processing_seconds?: MachineryNumeric | null;
  setup_seconds?: MachineryNumeric | null;
  free_capacity: MachineryNumeric;
  utilization_pct: MachineryNumeric;
  regular_usage_pct: MachineryNumeric;
  overtime_usage_pct: MachineryNumeric;
  machine_cost: MachineryNumeric;
  status: "critical" | "high" | "normal" | "idle";
};

export type MachinePlanningSummary = {
  machine_code: string;
  total_regular_capacity: MachineryNumeric;
  total_overtime_capacity: MachineryNumeric;
  total_used: MachineryNumeric;
  total_free_capacity: MachineryNumeric;
  utilization_pct: MachineryNumeric;
  max_period_utilization_pct: MachineryNumeric;
  overtime_used: MachineryNumeric;
  periods_with_overtime: number;
  critical_periods: number;
  machine_cost: MachineryNumeric;
  status: "critical" | "high" | "normal" | "idle";
};

export type ProductMachineLoad = {
  product_code: string;
  machine_code: string;
  period: number;
  production: MachineryNumeric;
  production_time: MachineryNumeric;
  calculated_load: MachineryNumeric;
  share_of_machine_load_pct: MachineryNumeric;
};

export type MachineryPlanningOverview = {
  dataset: {
    id: string;
    original_filename: string;
    version: string;
    created_at: string;
  };
  selected_run: MachineryPlanningRun;
  available_runs: MachineryPlanningRun[];
  assumptions: {
    planning_level: string;
    source_unit_rule: string;
    critical_threshold_pct: MachineryNumeric;
    high_load_threshold_pct: MachineryNumeric;
    load_formula: string;
    scheduling_limitation: string;
  };
  summary: {
    machine_count: number;
    period_count: number;
    total_regular_capacity: MachineryNumeric;
    total_overtime_capacity: MachineryNumeric;
    total_regular_used: MachineryNumeric;
    total_overtime_used: MachineryNumeric;
    total_used: MachineryNumeric;
    total_free_capacity: MachineryNumeric;
    overall_utilization_pct: MachineryNumeric;
    max_utilization_pct: MachineryNumeric;
    critical_machine_period_count: number;
    high_load_machine_period_count: number;
    machine_periods_with_overtime: number;
    idle_machine_period_count: number;
    total_machine_cost: MachineryNumeric;
  };
  periods: number[];
  machines: string[];
  machine_periods: MachinePeriodPlan[];
  machine_summaries: MachinePlanningSummary[];
  product_machine_loads: ProductMachineLoad[];
};
