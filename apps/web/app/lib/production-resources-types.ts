export type NumericValue = number | string;

export type ProductRouteStage = {
  stage: number;
  sequence_order: number;
};

export type ProductMachine = {
  machine_code: string;
  production_time: NumericValue | null;
};

export type ProductResource = {
  product_code: string;
  route: ProductRouteStage[];
  machines: ProductMachine[];
};

export type MachineCapacity = {
  period: number;
  regular_time: NumericValue;
  overtime: NumericValue;
};

export type MachineResource = {
  machine_code: string;
  products: Array<{ product_code: string; production_time: NumericValue | null }>;
  capacities: MachineCapacity[];
  total_regular_time: NumericValue;
  total_overtime: NumericValue;
};

export type ProductionResourcesOverview = {
  dataset: {
    id: string;
    original_filename: string;
    version: string;
    created_at: string;
  };
  summary: {
    product_count: number;
    machine_count: number;
    stage_count: number;
    period_count: number;
    route_relation_count: number;
    compatibility_count: number;
    processing_time_count: number;
    capacity_record_count: number;
    total_regular_capacity: NumericValue;
    total_overtime_capacity: NumericValue;
  };
  periods: number[];
  stages: number[];
  products: ProductResource[];
  machines: MachineResource[];
};
