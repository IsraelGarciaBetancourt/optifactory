"""Single source of truth for OptiFactory operational assumptions across MILP, Before/After, Maintenance, Stochastic, and 3D Simulator."""
from __future__ import annotations

from decimal import Decimal
from typing import Any


MAINTENANCE_PROFILES: dict[str, dict[str, Any]] = {
    "corrective": {
        "downtime_pct": Decimal("12"),
        "cost_per_machine": Decimal("680"),
        "repair_cost_per_failure": Decimal("680"),
        "mtbf_fraction": Decimal("0.25"),
        "label": "Correctivo (sin mantenimiento planificado)",
    },
    "preventive": {
        "downtime_pct": Decimal("3.5"),
        "cost_per_machine": Decimal("320"),
        "repair_cost_per_failure": Decimal("400"),
        "mtbf_fraction": Decimal("0.6"),
        "label": "Preventivo programado",
    },
    "predictive": {
        "downtime_pct": Decimal("1.5"),
        "cost_per_machine": Decimal("440"),
        "repair_cost_per_failure": Decimal("220"),
        "mtbf_fraction": Decimal("1.0"),
        "label": "Predictivo (CBM)",
    },
}

CHANGEOVER_TIME_PRESENT = Decimal("14400")   # u. de tiempo del dataset (~4 h si la unidad es segundos)
CHANGEOVER_TIME_IMPROVED = Decimal("7200")   # ~2 h (SMED)
SETUP_COST_PER_LOT = Decimal("120")
REACTIVE_CAPTURE_PCT = Decimal("85")
REACTIVE_BUFFER_PCT = Decimal("10")
EMERGENCY_PURCHASE_PREMIUM = Decimal("1.5")  # compra externa al 150 % del costo unitario
OVERSTOCK_COVERAGE_RATIO = Decimal("1.5")


def as_dict() -> dict[str, Any]:
    """Serialize shared assumptions to float/str for API and frontend synchronization."""
    return {
        "maintenance_profiles": {
            key: {
                "downtime_pct": float(profile["downtime_pct"]),
                "cost_per_machine": float(profile["cost_per_machine"]),
                "repair_cost_per_failure": float(profile["repair_cost_per_failure"]),
                "mtbf_fraction": float(profile["mtbf_fraction"]),
                "label": str(profile["label"]),
            }
            for key, profile in MAINTENANCE_PROFILES.items()
        },
        "changeover_time_present": float(CHANGEOVER_TIME_PRESENT),
        "changeover_time_improved": float(CHANGEOVER_TIME_IMPROVED),
        "setup_cost_per_lot": float(SETUP_COST_PER_LOT),
        "reactive_capture_pct": float(REACTIVE_CAPTURE_PCT),
        "reactive_buffer_pct": float(REACTIVE_BUFFER_PCT),
        "emergency_purchase_premium": float(EMERGENCY_PURCHASE_PREMIUM),
        "overstock_coverage_ratio": float(OVERSTOCK_COVERAGE_RATIO),
    }
