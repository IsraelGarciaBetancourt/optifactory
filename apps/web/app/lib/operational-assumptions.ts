/**
 * Mirror of apps/backend/app/services/operational_assumptions.py.
 * Keep values synchronized with the backend single source of truth.
 */
export const MAINTENANCE_PROFILES = {
  corrective: {
    downtime_pct: 12,
    cost_per_machine: 680,
    program_cost_per_machine: 0,
    repair_cost_per_failure: 680,
    mtbf_fraction: 0.25,
    label: "Correctivo (sin mantenimiento planificado)",
  },
  preventive: {
    downtime_pct: 3.5,
    cost_per_machine: 320,
    program_cost_per_machine: 320,
    repair_cost_per_failure: 400,
    mtbf_fraction: 0.6,
    label: "Preventivo programado",
  },
  predictive: {
    downtime_pct: 1.5,
    cost_per_machine: 440,
    program_cost_per_machine: 440,
    repair_cost_per_failure: 220,
    mtbf_fraction: 1.0,
    label: "Predictivo (CBM)",
  },
} as const;

export const CHANGEOVER_TIME_PRESENT = 14400; // 4 h en segundos
export const CHANGEOVER_TIME_IMPROVED = 7200; // ~2 h (SMED)
export const SETUP_COST_PER_LOT = 120;
export const REACTIVE_CAPTURE_PCT = 85;
export const REACTIVE_BUFFER_PCT = 10;
export const EMERGENCY_PURCHASE_PREMIUM = 1.5;
export const OVERSTOCK_COVERAGE_RATIO = 1.5;
