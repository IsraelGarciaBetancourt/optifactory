"""Single source of truth for OptiFactory operational assumptions across MILP, Before/After, Maintenance, Stochastic, and 3D Simulator."""
from __future__ import annotations

from decimal import Decimal
from typing import Any


MAINTENANCE_PROFILES: dict[str, dict[str, Any]] = {
    "corrective": {
        "downtime_pct": Decimal("12"),
        "cost_per_machine": Decimal("680"),
        "program_cost_per_machine": Decimal("0"),
        "repair_cost_per_failure": Decimal("680"),
        "mtbf_fraction": Decimal("0.25"),
        "label": "Correctivo (sin mantenimiento planificado)",
    },
    "preventive": {
        "downtime_pct": Decimal("3.5"),
        "cost_per_machine": Decimal("320"),
        "program_cost_per_machine": Decimal("320"),
        "repair_cost_per_failure": Decimal("400"),
        "mtbf_fraction": Decimal("0.6"),
        "label": "Preventivo programado",
    },
    "predictive": {
        "downtime_pct": Decimal("1.5"),
        "cost_per_machine": Decimal("440"),
        "program_cost_per_machine": Decimal("440"),
        "repair_cost_per_failure": Decimal("220"),
        "mtbf_fraction": Decimal("1.0"),
        "label": "Predictivo (CBM)",
    },
}

CHANGEOVER_TIME_PRESENT = Decimal("14400")   # 4 h en segundos
CHANGEOVER_TIME_IMPROVED = Decimal("7200")   # ~2 h (SMED)
SETUP_COST_PER_LOT = Decimal("120")
REACTIVE_CAPTURE_PCT = Decimal("85")
REACTIVE_BUFFER_PCT = Decimal("10")
EMERGENCY_PURCHASE_PREMIUM = Decimal("1.5")  # compra externa al 150 % del costo unitario
OVERSTOCK_COVERAGE_RATIO = Decimal("1.5")

COST_LEDGER_CATALOG: list[dict[str, str]] = [
    {
        "key": "product_cost",
        "symbol": "c_p",
        "label": "Costo unitario de producción",
        "unit": "USD/m",
        "formula": "sum_{p,t} c_p * x_{pt}",
        "provenance": "imported_excel",
        "scope": "Composición interna (materia prima / mano de obra / energía) no desagregada en la fuente académica.",
    },
    {
        "key": "regular_machine_cost",
        "symbol": "g_m",
        "label": "Uso de máquina en tiempo regular",
        "unit": "USD/s",
        "formula": "sum_{m,t} g_m * r_{mt}",
        "provenance": "imported_excel",
        "scope": "Convención en USD/s sobre carga acumulada (proceso + preparación).",
    },
    {
        "key": "overtime_machine_cost",
        "symbol": "g_m*(1+delta_m)",
        "label": "Uso de máquina en tiempo extraordinario",
        "unit": "USD/s",
        "formula": "sum_{m,t} g_m * (1 + delta_m) * o_{mt}",
        "provenance": "imported_excel",
        "scope": "Recargo porcentual relativo delta_m aplicado una sola vez sobre la tarifa base g_m.",
    },
    {
        "key": "holding_cost",
        "symbol": "h",
        "label": "Almacenamiento de inventario final",
        "unit": "USD/(m·periodo)",
        "formula": "h * sum_{p,t} I_{pt}",
        "provenance": "imported_excel",
        "scope": "Aplicado al stock de cierre de cada periodo.",
    },
    {
        "key": "setup_cost",
        "symbol": "F",
        "label": "Preparación / cambio de formato (setup)",
        "unit": "USD/cambio",
        "formula": "Integrado: secuencia DES sustituye F*sum k_{mt} (sin sumar ambos); Legacy: F*sum y_{pt}",
        "provenance": "configurable_parameter",
        "scope": "Supuesto académico configurable; en secuencia se reemplaza la cota agregada por los cambios efectivos.",
    },
    {
        "key": "maintenance_fixed_cost",
        "symbol": "C_H^{mant}",
        "label": "Programa fijo de mantenimiento del horizonte",
        "unit": "USD/horizonte",
        "formula": "|M| * C^{mant}_{prog}",
        "provenance": "academic_assumption",
        "scope": "Aplica a programas preventivo/predictivo o monto manual; en correctivo integrado es 0 USD porque no existe programa preventivo y las fallas se cobran por evento.",
    },
    {
        "key": "maintenance_repair_cost",
        "symbol": "C_{rep}^{seq}",
        "label": "Reparaciones correctivas por eventos en secuencia",
        "unit": "USD/evento",
        "formula": "sum_{eventos} c_{rep}",
        "provenance": "academic_assumption",
        "scope": "Calculado por el motor de eventos discretos (DES) en modo integrado; en modo legacy no se simulan eventos.",
    },
    {
        "key": "optional_penalty",
        "symbol": "lambda",
        "label": "Penalización por demanda opcional no atendida",
        "unit": "USD/m",
        "formula": "lambda * sum_{(p,n,t) in D} (d^N_{pnt} - q_{pnt})",
        "provenance": "configurable_parameter",
        "scope": "Resta en Z_A y Z_ef cuando lambda > 0; no altera el margen operativo antes de penalización (M_A, M_seq).",
    },
]


def as_dict() -> dict[str, Any]:
    """Serialize shared assumptions to float/str for API and frontend synchronization."""
    return {
        "maintenance_profiles": {
            key: {
                "downtime_pct": float(profile["downtime_pct"]),
                "cost_per_machine": float(profile["cost_per_machine"]),
                "program_cost_per_machine": float(profile["program_cost_per_machine"]),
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
        "cost_ledger_catalog": COST_LEDGER_CATALOG,
    }
