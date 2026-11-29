export type NumericValue = number | string;

export type ImportedSimulation = {
  schemaVersion: number;
  transportTime: NumericValue;
  maxLots: number;
  speed: NumericValue;
  provenance: string;
  machines: Record<string, { x: NumericValue; z: NumericValue; origin: string }>;
  materials: Array<{ code: string; description: string; stock: NumericValue; unit: string; origin: string }>;
  products: Array<{
    code: string; enabled: boolean; quantity: NumericValue; batchSize: NumericValue; arrivalInterval: NumericValue; firstArrival: NumericValue; origin: string;
    materials: Array<{ material: string; perUnit: NumericValue; unit: string; origin: string }>;
    operations: Array<{ stage: number; order: number; machine: string; timePerUnit: NumericValue; origin: string; transferTime?: NumericValue }>;
  }>;
};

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
  simulation?: ImportedSimulation | null;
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
    scenario_count: number;
    min_lot_size?: NumericValue | null;
    max_lot_size?: NumericValue | null;
    initial_inventory?: NumericValue | null;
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
