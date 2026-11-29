from collections import defaultdict
from pathlib import Path
import json
import re
import subprocess

from sqlalchemy import select

from app.models import domain
from app.models.etl import DatasetRecord
from app.services.operational_assumptions import MAINTENANCE_PROFILES


MONTH_WINDOW = 210 * 3600


class ProductionSchedulingError(RuntimeError):
    pass


def scheduling_window(maintenance_mode, downtime_pct):
    return MONTH_WINDOW * (1 - downtime_pct / 100) if maintenance_mode == "none" else MONTH_WINDOW


def load_scheduling_inputs(db, dataset_id, data):
    imported = db.scalar(select(DatasetRecord.payload).where(
        DatasetRecord.dataset_id == dataset_id, DatasetRecord.source_table_name == "SimulationConfig",
    )) or {}
    profiles = {row["code"]: row for row in imported.get("products", [])}
    stages = defaultdict(list)
    for product, stage, _ in db.execute(select(
        domain.product_stages.c.product_code, domain.product_stages.c.stage, domain.product_stages.c.sequence_order,
    ).where(domain.product_stages.c.dataset_id == dataset_id).order_by(domain.product_stages.c.sequence_order, domain.product_stages.c.stage)):
        stages[product].append(stage)

    def natural_key(code):
        return tuple((1, int(part)) if part.isdecimal() else (0, part.casefold()) for part in re.split(r"(\d+)", code))

    products = {}
    for product in data["products"]:
        profile = profiles.get(product, {})
        times = {m: float(time) for (p, m), time in data["operation_times"].items() if p == product}
        routes = profile.get("operations", [])
        if not routes and len(stages[product]) == len(times):
            routes = [{"stage": stage, "machine": machine} for stage, machine in zip(stages[product], sorted(times, key=natural_key))]
        if len(routes) != len(times) or {row["machine"] for row in routes} != set(times):
            raise ProductionSchedulingError(f"El cable {product} necesita una ruta completa para optimizar con el 3D. Revisa las hojas Sim_Rutas y Operations.")
        products[product] = {
            "operations": [
                {"machine": row["machine"], "stage": row["stage"], "timePerUnit": times[row["machine"]],
                 **({"transferTime": float(row["transferTime"])} if "transferTime" in row else {})}
                for row in routes
            ],
            "firstArrival": float(profile.get("firstArrival", 0)),
            "arrivalInterval": float(profile.get("arrivalInterval", imported.get("transportTime", 1))),
            "batchSize": float(profile["batchSize"]) if "batchSize" in profile else None,
        }
    return {"products": products, "transportTime": float(imported.get("transportTime", 1)),
            "maxLots": imported.get("maxLots", 40)}


def evaluate_schedules(inputs, production, capacities, machine_costs, *, changeover, setup_cost, maintenance_mode, downtime_pct):
    profile = MAINTENANCE_PROFILES.get(maintenance_mode)
    horizon = scheduling_window(maintenance_mode, downtime_pct)
    maintenance = {"mode": "none"}
    if profile and downtime_pct:
        interval = MONTH_WINDOW * float(profile["mtbf_fraction"])
        maintenance = {"mode": maintenance_mode, "breakdownInterval": interval,
                       "repairDuration": interval * downtime_pct / (100 - downtime_pct),
                       "repairCost": float(profile["repair_cost_per_failure"])}

    months = []
    for period, quantities in production.items():
        products = []
        for code, quantity in quantities.items():
            if quantity > 0:
                source = inputs["products"][code]
                products.append({**source, "code": code, "quantity": quantity,
                                 "batchSize": source["batchSize"] or quantity / 10})
        machines = [
            {"code": machine, "regularCapacity": float(capacities[(machine, period)][0]),
             "overtimeCapacity": float(capacities[(machine, period)][1]), "regularRate": float(rate),
             "overtimeRate": float(rate * (1 + premium))}
            for machine, (rate, premium) in machine_costs.items()
        ]
        months.append({"period": period, "horizon": horizon, "machines": machines, "config": {
            "products": products, "transportTime": inputs["transportTime"], "maxLots": inputs["maxLots"],
            "changeoverTime": changeover, "maintenanceProfile": maintenance,
        }})

    app_path = Path(__file__).resolve().parents[2]
    script = app_path / "scheduler/scripts/simulate-production.mjs"
    if not script.is_file():
        script = app_path.parent / "web/scripts/simulate-production.mjs"
    try:
        result = subprocess.run(["node", "--experimental-strip-types", str(script)], check=True, capture_output=True,
                                text=True, input=json.dumps({"months": months, "setupRate": setup_cost}), timeout=30)
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        raise ProductionSchedulingError("El motor de simulación no pudo validar el plan. Verifica que el worker tenga Node.js 22 o superior y los archivos del simulador.") from error
