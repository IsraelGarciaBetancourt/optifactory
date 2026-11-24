"""Hybrid expert assistant (CuyBot IO) over any active Excel dataset, MILP runs, and IO-1 theory."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import json
import re
import unicodedata
from typing import Any
from urllib.request import Request, urlopen
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import domain
from app.models.optimization import OptimizationMachinePlan, OptimizationProductPlan, OptimizationRun
from app.services.datasets import NoActiveDatasetError, get_active_dataset
from app.services.operational_assumptions import as_dict as assumptions_as_dict
from app.services.production_optimization import get_optimization_run


def _norm(text: str) -> str:
    stripped = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in stripped if unicodedata.category(ch) != "Mn")


def _f(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    return float(value)


def _fmt_num(val: float, digits: int = 2) -> str:
    if abs(val - round(val)) < 1e-6 and digits == 0:
        return f"{round(val):,}"
    return f"{val:,.{digits}f}"


def _fmt_usd(val: float) -> str:
    sign = "-" if val < 0 else ""
    return f"{sign}${abs(val):,.2f}"


def _collect_live_context(db: Session, run_id: UUID | None = None) -> dict[str, Any]:
    dataset, dataset_import = get_active_dataset(db)
    dataset_id = dataset.id

    products = list(
        db.scalars(
            select(domain.products.c.product_code)
            .where(domain.products.c.dataset_id == dataset_id)
            .order_by(domain.products.c.product_code)
        )
    )
    machines = list(
        db.scalars(
            select(domain.machines.c.machine_code)
            .where(domain.machines.c.dataset_id == dataset_id)
            .order_by(domain.machines.c.machine_code)
        )
    )
    periods = list(
        db.scalars(
            select(domain.periods.c.period)
            .where(domain.periods.c.dataset_id == dataset_id)
            .order_by(domain.periods.c.period)
        )
    )
    markets = list(
        db.scalars(
            select(domain.markets.c.market_code)
            .where(domain.markets.c.dataset_id == dataset_id)
            .order_by(domain.markets.c.market_code)
        )
    )

    scenario_rows = db.execute(
        select(domain.scenarios.c.scenario, domain.scenarios.c.normalized_probability)
        .where(domain.scenarios.c.dataset_id == dataset_id)
        .order_by(domain.scenarios.c.scenario)
    ).all()

    prod_cost_rows = db.execute(
        select(
            domain.product_lot_costs.c.product_code,
            domain.product_lot_costs.c.minimum_lot_size,
            domain.product_lot_costs.c.cost,
            domain.product_lot_costs.c.initial_end_stock,
        )
        .where(domain.product_lot_costs.c.dataset_id == dataset_id)
        .order_by(domain.product_lot_costs.c.product_code)
    ).all()
    product_details = {
        r.product_code: {
            "minimum_lot": _f(r.minimum_lot_size),
            "unit_cost": _f(r.cost),
            "initial_stock": _f(r.initial_end_stock),
        }
        for r in prod_cost_rows
    }

    holding_cost = _f(
        db.scalar(select(domain.holding_costs.c.holding_cost).where(domain.holding_costs.c.dataset_id == dataset_id)),
        0.0,
    )

    first_p = periods[0] if periods else 1
    cap_rows = db.execute(
        select(
            domain.machine_capacities.c.machine_code,
            domain.machine_capacities.c.regular_time,
            domain.machine_capacities.c.overtime,
        ).where(
            domain.machine_capacities.c.dataset_id == dataset_id,
            domain.machine_capacities.c.period == first_p,
        )
    ).all()
    mc_rows = db.execute(
        select(
            domain.overtime_costs.c.machine_code,
            domain.overtime_costs.c.cost,
            domain.overtime_costs.c.incremental_cost,
        ).where(domain.overtime_costs.c.dataset_id == dataset_id)
    ).all()
    mc_map = {r.machine_code: (_f(r.cost), _f(r.incremental_cost)) for r in mc_rows}
    machine_details = {
        r.machine_code: {
            "regular_capacity": _f(r.regular_time),
            "overtime_capacity": _f(r.overtime),
            "regular_cost_rate": mc_map.get(r.machine_code, (0.0, 0.0))[0],
            "overtime_surcharge": mc_map.get(r.machine_code, (0.0, 0.0))[1],
        }
        for r in cap_rows
    }

    op_rows = db.execute(
        select(
            domain.operation_times.c.product_code,
            domain.operation_times.c.machine_code,
            domain.operation_times.c.production_time,
        ).where(domain.operation_times.c.dataset_id == dataset_id)
    ).all()
    product_routes: dict[str, list[dict[str, Any]]] = defaultdict(list)
    machine_products: dict[str, list[str]] = defaultdict(list)
    for r in op_rows:
        if _f(r.production_time) > 0:
            product_routes[r.product_code].append({"machine": r.machine_code, "time": _f(r.production_time)})
            machine_products[r.machine_code].append(r.product_code)

    contract_terms = db.execute(
        select(
            domain.contract_discounts.c.contract_code,
            domain.contract_discounts.c.flexibility,
            domain.contract_discounts.c.discount,
        )
        .where(domain.contract_discounts.c.dataset_id == dataset_id)
        .order_by(domain.contract_discounts.c.contract_code, domain.contract_discounts.c.flexibility)
    ).all()

    cd_rows = db.execute(
        select(domain.contract_demands.c.scenario, domain.contract_demands.c.product_code, domain.contract_demands.c.demand)
        .where(domain.contract_demands.c.dataset_id == dataset_id)
    ).all()
    ncd_rows = db.execute(
        select(domain.non_contract_demands.c.scenario, domain.non_contract_demands.c.product_code, domain.non_contract_demands.c.demand)
        .where(domain.non_contract_demands.c.dataset_id == dataset_id)
    ).all()

    contract_by_scen: dict[int, float] = defaultdict(float)
    nc_by_scen: dict[int, float] = defaultdict(float)
    for r in cd_rows:
        contract_by_scen[int(r.scenario)] += _f(r.demand)
    for r in ncd_rows:
        nc_by_scen[int(r.scenario)] += _f(r.demand)

    # Resolve run
    selected_run: OptimizationRun | None = None
    if run_id is not None:
        candidate = get_optimization_run(db, run_id)
        if candidate is not None and candidate.dataset_id == dataset_id and candidate.status == "succeeded":
            selected_run = candidate
    if selected_run is None:
        latest_id = db.scalar(
            select(OptimizationRun.id)
            .where(OptimizationRun.dataset_id == dataset_id, OptimizationRun.status == "succeeded")
            .order_by(OptimizationRun.created_at.desc())
            .limit(1)
        )
        if latest_id is not None:
            selected_run = get_optimization_run(db, latest_id)

    run_info: dict[str, Any] | None = None
    if selected_run is not None:
        summary = dict(selected_run.result_summary or {})
        prod_totals: dict[str, float] = defaultdict(float)
        final_inv_by_prod: dict[str, float] = {}
        last_period = periods[-1] if periods else 0
        for row in selected_run.product_plans:
            prod_totals[row.product_code] += _f(row.production)
            if row.period == last_period:
                final_inv_by_prod[row.product_code] = _f(row.ending_inventory)

        mach_stats: dict[str, dict[str, float]] = defaultdict(lambda: {"peak": 0.0, "sum_util": 0.0, "count": 0.0, "ovt": 0.0, "reg": 0.0})
        for mp in selected_run.machine_plans:
            st = mach_stats[mp.machine_code]
            u = _f(mp.utilization_pct)
            st["peak"] = max(st["peak"], u)
            st["sum_util"] += u
            st["count"] += 1.0
            st["reg"] += _f(mp.regular_used)
            st["ovt"] += _f(mp.overtime_used)

        ranked_machines = sorted(
            [
                {
                    "machine_code": m,
                    "peak_utilization_pct": round(st["peak"], 2),
                    "avg_utilization_pct": round(st["sum_util"] / max(1.0, st["count"]), 2),
                    "regular_used": round(st["reg"], 2),
                    "overtime_used": round(st["ovt"], 2),
                }
                for m, st in mach_stats.items()
            ],
            key=lambda x: (-x["peak_utilization_pct"], -x["avg_utilization_pct"]),
        )
        run_info = {
            "id": str(selected_run.id),
            "scenario": selected_run.scenario,
            "contract_code": selected_run.contract_code,
            "flexibility_pct": round(_f(selected_run.flexibility) * 100.0, 1),
            "objective_value": _f(selected_run.objective_value),
            "summary": summary,
            "production_by_product": {k: round(v, 2) for k, v in sorted(prod_totals.items())},
            "final_inventory_by_product": {k: round(v, 2) for k, v in sorted(final_inv_by_prod.items())},
            "ranked_machines": ranked_machines,
        }

    return {
        "dataset": {
            "id": str(dataset_id),
            "filename": dataset_import.original_filename,
            "version": dataset.version,
        },
        "counts": {
            "products": len(products),
            "machines": len(machines),
            "periods": len(periods),
            "markets": len(markets),
            "scenarios": len(scenario_rows),
        },
        "products": products,
        "machines": machines,
        "periods": periods,
        "markets": markets,
        "scenarios": [
            {
                "scenario": int(s.scenario),
                "prob_pct": round(_f(s.normalized_probability) * 100.0, 2),
                "contract_demand": round(contract_by_scen.get(int(s.scenario), 0.0), 2),
                "optional_demand": round(nc_by_scen.get(int(s.scenario), 0.0), 2),
            }
            for s in scenario_rows
        ],
        "contract_terms": [
            {"contract": t.contract_code, "flexibility_pct": round(_f(t.flexibility) * 100.0, 1), "discount_pct": round(_f(t.discount) * 100.0, 1)}
            for t in contract_terms[:10]
        ],
        "holding_cost": holding_cost,
        "product_details": product_details,
        "machine_details": machine_details,
        "product_routes": dict(product_routes),
        "machine_products": dict(machine_products),
        "run": run_info,
        "assumptions": assumptions_as_dict(),
    }


def _find_mentioned_product(q_norm: str, products: list[str]) -> str | None:
    for p in sorted(products, key=len, reverse=True):
        p_n = _norm(p)
        if re.search(rf"(?<![a-z0-9])(producto|cable|prod)?\s*{re.escape(p_n)}(?![a-z0-9])", q_norm):
            # Only treat single-letter code as a product when preceded by producto/cable/del/para or uppercase in raw text
            if len(p_n) == 1:
                if re.search(rf"\b(producto|cable|del|para|lote)\s+{re.escape(p_n)}\b", q_norm):
                    return p
            else:
                return p
    return None


def _find_mentioned_machine(q_norm: str, machines: list[str]) -> str | None:
    for m in sorted(machines, key=len, reverse=True):
        m_n = _norm(m)
        if re.search(rf"(?<![a-z0-9]){re.escape(m_n)}(?![a-z0-9])", q_norm):
            return m
    return None


def _has_any_phrase(q: str, phrases: tuple[str, ...]) -> bool:
    return any(p in q for p in phrases)


def _has_any_word(q: str, pattern: str) -> bool:
    return bool(re.search(pattern, q))


def _section_machine(ctx: dict[str, Any], machine_code: str) -> tuple[str, list[str], list[str]]:
    ds = ctx["dataset"]
    run = ctx["run"]
    md = ctx["machine_details"].get(machine_code, {})
    prods = ctx["machine_products"].get(machine_code, [])
    m_plan = next((x for x in (run["ranked_machines"] if run else []) if x["machine_code"] == machine_code), None)
    lines = [
        f"**Máquina {machine_code} (Excel `{ds['filename']}`):**",
        f"- **Capacidad por periodo (política P1):** regular `{_fmt_num(md.get('regular_capacity', 0), 0)}` + extra `{_fmt_num(md.get('overtime_capacity', 0), 0)}` u. tiempo.",
        f"- **Costo operativo:** `{_fmt_usd(md.get('regular_cost_rate', 0))}` por u. regular (recargo extra `{_fmt_num(md.get('overtime_surcharge', 0)*100, 1)}%`).",
        f"- **Productos atendidos ({len(prods)}):** {', '.join(prods) if prods else 'sin carga asignada'}.",
    ]
    highlights = [f"Máquina {machine_code}", f"Cap. reg: {_fmt_num(md.get('regular_capacity', 0), 0)}"]
    if m_plan and run:
        lines.append(
            f"- **En el plan activo (Esc. {run['scenario']}):** pico de utilización `{m_plan['peak_utilization_pct']}%`, promedio `{m_plan['avg_utilization_pct']}%`, uso extra `{_fmt_num(m_plan['overtime_used'], 0)}`."
        )
        highlights.append(f"Pico uso: {m_plan['peak_utilization_pct']}%")
    return "\n".join(lines), highlights, [
        "¿Cuál es el cuello de botella de la planta?",
        "¿Conviene mantenimiento predictivo o preventivo?",
        "Analiza el Excel activo completo",
    ]


def _section_product(ctx: dict[str, Any], product_code: str) -> tuple[str, list[str], list[str]]:
    ds = ctx["dataset"]
    run = ctx["run"]
    pd_info = ctx["product_details"].get(product_code, {})
    route = ctx["product_routes"].get(product_code, [])
    route_str = " → ".join(f"{r['machine']} ({r['time']}/u)" for r in route) if route else "sin ruta"
    lines = [
        f"**Producto {product_code} (`{ds['filename']}`):**",
        f"- **Costo variable unitario (`c_p`):** `{_fmt_usd(pd_info.get('unit_cost', 0))}` | **Lote mínimo (`L_p`):** `{_fmt_num(pd_info.get('minimum_lot', 0), 0)}` u. | **Stock inicial (`I_0`):** `{_fmt_num(pd_info.get('initial_stock', 0), 0)}` u.",
        f"- **Ruta y tiempos (`a_pm`):** {route_str}.",
    ]
    highlights = [
        f"Producto {product_code}",
        f"Lote mín L_p: {_fmt_num(pd_info.get('minimum_lot', 0), 0)}",
        f"Stock inicial: {_fmt_num(pd_info.get('initial_stock', 0), 0)}",
    ]
    if run:
        produced = run["production_by_product"].get(product_code, 0.0)
        inv_end = run["final_inventory_by_product"].get(product_code, 0.0)
        lines.append(
            f"- **En el plan activo (Esc. {run['scenario']}):** producción total `{_fmt_num(produced, 0)}` u. y cierre al último periodo en `{_fmt_num(inv_end, 0)}` u."
        )
        highlights.append(f"Producción plan: {_fmt_num(produced, 0)} u.")
    return "\n".join(lines), highlights, [
        "¿Qué variables usa el modelo IO-1?",
        "¿Hay stockout u overstock en este plan?",
        "¿Por qué maximizar margen y no minimizar costos?",
    ]


def _build_intent_sections(ctx: dict[str, Any], active_module: str | None) -> dict[str, tuple[str, list[str], list[str]]]:
    ds = ctx["dataset"]
    cnt = ctx["counts"]
    run = ctx["run"]
    assump = ctx["assumptions"]
    prod_preview = ", ".join(ctx["products"][:8]) + ("…" if cnt["products"] > 8 else "")
    sections: dict[str, tuple[str, list[str], list[str]]] = {}

    sections["business"] = (
        "**¿De qué trata la empresa y qué hace OptiFactory?**\n"
        f"- **Giro del negocio:** es una **planta industrial manufacturera de cables eléctricos** con **`{cnt['products']}` familias de productos** ({prod_preview}), **`{cnt['machines']}` máquinas** y un horizonte de **`{cnt['periods']}` periodos mensuales**.\n"
        f"- **Modelo comercial doble:** debe cumplir el **100 % de contratos obligatorios** (con descuentos pactados por flexibilidad) y decide cuánto vender de **demanda opcional en `{cnt['markets']}` mercados** según margen y capacidad, evaluado en **`{cnt['scenarios']}` escenarios**.\n"
        "- **Propósito de OptiFactory:** reemplazar la planificación reactiva mes a mes (**Antes**) por un gemelo analítico (**Ahora**) que integra MILP exacto, programación estocástica, mantenimiento predictivo, control de inventario y simulación 3D para vender más y aumentar utilidades.",
        ["Manufactura de cables eléctricos", "Contratos 100% + Mercado opcional", "Antes vs. Ahora (Valor comercial)"],
        ["¿Qué variables usa el modelo IO-1?", "¿Cómo está optimizada la planta?", "Analiza el Excel activo completo"],
    )

    sections["variables"] = (
        "**Variables de decisión, conjuntos y parámetros (IO-1):**\n"
        f"- **Conjuntos e índices:** productos *p* ∈ *P* (`{cnt['products']}`), máquinas *m* ∈ *M* (`{cnt['machines']}`), periodos *t* ∈ *T* (`{cnt['periods']}`), mercados opcionales *n* ∈ *N* (`{cnt['markets']}`), escenarios *s* ∈ *S* (`{cnt['scenarios']}`) y rutas activas (*p*,*m*) ∈ *A*.\n"
        "- **6 familias de variables de decisión:**\n"
        "  • `x_pt ≥ 0`: unidades a fabricar del cable *p* en el periodo *t*.\n"
        "  • `I_pt ≥ 0`: inventario final guardado al cierre del periodo *t*.\n"
        "  • `y_pt ∈ {0, 1}`: binaria de activación de lote (exige lote mínimo *L_p* y carga tiempo/costo de cambio SMED).\n"
        "  • `q_pnt ≥ 0`: unidades de demanda opcional aceptadas para venta en el mercado *n*.\n"
        "  • `r_mt ≥ 0` y `o_mt ≥ 0`: tiempo regular y tiempo extra consumidos en la máquina *m*.\n"
        "- **Parámetros clave del Excel:** demanda contractual/opcional (`d^C`, `d^N`), precios netos (`π^C`, `π^N`), costos (`c_p`, `g_m`, `δ_m`, `h`), lote mínimo (`L_p`), tiempos (`a_pm`, `T^cambio`) y paradas (`ρ`).",
        ["6 variables: x_pt, I_pt, y_pt, q_pnt, r_mt, o_mt", "Binaria y_pt ∈ {0,1}"],
        ["¿Cómo funciona la optimización MILP?", "¿Por qué maximizar margen y no minimizar costos?", "¿Cuál es el cuello de botella actual?"],
    )

    run_line = (
        f"- **Resultado vigente (`{ds['filename']}` · Esc. {run['scenario']}):** margen óptimo `Z* = {_fmt_usd(run['objective_value'])}`, producción `{_fmt_num(_f(run['summary'].get('total_production')), 0)}` u., servicio opcional `{_fmt_num(_f(run['summary'].get('non_contract_service_rate_pct')))}%` y pico de máquina `{_fmt_num(_f(run['summary'].get('max_machine_utilization_pct')))}%`."
        if run
        else f"- **Estado en `{ds['filename']}`:** archivo listo en BD; ve al **Módulo 05** para ejecutar el solver HiGHS sobre estos datos."
    )
    sections["how_optimized"] = (
        "**¿Cómo está optimizada la planta?**\n"
        "- **Motor exacto (Pyomo + HiGHS · MILP):** construye el modelo de Programación Lineal Entera Mixta con variables continuas y binarias `y_pt ∈ {0,1}`, garantizando el **óptimo global certificado** frente a decisiones reactivas.\n"
        "- **Criterio único:** maximiza el margen operativo neto (`Max Z = Ingresos contractuales + Ingresos opcionales − Costos de producción, máquina regular/extra, inventario, setup y mantenimiento`), cumpliendo 7 grupos de restricciones físicas y de capacidad neta `(1 − ρ)`.\n"
        f"{run_line}",
        ["Pyomo + HiGHS (Óptimo global)", *( [f"Z* = {_fmt_usd(run['objective_value'])}"] if run else [] )],
        ["¿Qué variables usa el modelo IO-1?", "¿Por qué maximizar margen y no minimizar costos?", "¿Cómo funciona la extensión estocástica?"],
    )

    margin_txt = f" En la corrida activa (Esc. {run['scenario']}) alcanza **`{_fmt_usd(run['objective_value'])}`**." if run else ""
    sections["objective_why"] = (
        "**¿Por qué maximizar margen y no minimizar costos en IO-1?**\n"
        "1. **Ingreso variable por ventas opcionales:** existen pedidos no contractuales `q_pnt` con precio propio `π^N_pnt`; si se minimizara solo el costo total, el solver fijaría `q_pnt = 0` y rechazaría ventas altamente rentables.\n"
        "2. **¿Cuándo sí equivale a minimizar costos?** Únicamente cuando el ingreso es fijo (sin demanda opcional); ese caso exacto está implementado como **«Referencia solo contratos»** en el **Módulo 05**.\n"
        f"3. **Ecuación vigente:** `Max Z = Ingresos totales − (Costo producto + Máquina regular + Tiempo extra + Inventario + Setup + Mant. fijo)`.{margin_txt}",
        ["Objetivo único: Max Z (Margen)", *([f"Z* activo: {_fmt_usd(run['objective_value'])}"] if run else [])],
        ["¿Qué variables usa el modelo IO-1?", "Explícame las 7 restricciones del modelo", "¿Qué dice el puente Antes vs. Ahora?"],
    )

    sections["constraints"] = (
        "**Los 7 grupos de restricciones del modelo IO-1 (Pyomo + HiGHS):**\n"
        "- **(1) Balance de inventario:** `I_{p,t-1} + x_pt − I_pt − ∑q_pnt = d^C_pt` (asegura el 100 % de contratos).\n"
        "- **(2) Demanda opcional:** `q_pnt ≤ d^N_pnt`.\n"
        "- **(3–4) Lote mínimo y cota superior en ruta:** `L_p · y_pt ≤ x_pt ≤ U_pt · y_pt`.\n"
        "- **(5–6) Carga y disponibilidad neta:** `∑(a_pm · x_pt + T^cambio · y_pt) = r_mt + o_mt`, limitado a `(1 − ρ)` de la capacidad de planta.\n"
        "- **(7) Dominios:** no negatividad e integralidad `y_pt ∈ {0, 1}`.\n"
        "- **Sensibilidad / What-If:** disponible en el **Módulo 08** variando capacidades, precios y costos entre 0 % y 300 %.",
        ["7 grupos de restricciones", "Sensibilidad 0 %–300 % en M08"],
        ["¿Qué variables usa el modelo IO-1?", "¿Cuál es el cuello de botella actual?", "¿Qué dice la extensión estocástica?"],
    )

    top_sc = ctx["scenarios"][0] if ctx["scenarios"] else None
    excel_lines = [
        f"**Análisis en vivo del Excel activo (`{ds['filename']}` · v{ds['version']}):**",
        f"- **Dimensión:** `{cnt['products']}` productos ({prod_preview}), `{cnt['machines']}` máquinas, `{cnt['periods']}` periodos, `{cnt['markets']}` mercados y `{cnt['scenarios']}` escenarios.",
        f"- **Inventario inicial (`I_0`):** `{_fmt_num(sum(p['initial_stock'] for p in ctx['product_details'].values()), 0)}` u. · **Tarifa holding (`h`):** `{ctx['holding_cost']}` USD/u.",
        "- **Lotes mínimos `L_p`:** " + ", ".join(f"{p}: {_fmt_num(ctx['product_details'][p]['minimum_lot'], 0)}" for p in ctx["products"][:6] if p in ctx["product_details"]) + ".",
    ]
    if top_sc:
        excel_lines.append(
            f"- **Demanda Escenario {top_sc['scenario']}:** contractual `{_fmt_num(top_sc['contract_demand'], 0)}` u. + opcional `{_fmt_num(top_sc['optional_demand'], 0)}` u."
        )
    if run:
        s = run["summary"]
        excel_lines.append(
            f"- **Plan optimizado (Esc. {run['scenario']} · {run['contract_code']}):** Margen `{_fmt_usd(run['objective_value'])}`, producción `{_fmt_num(_f(s.get('total_production')), 0)}` u., servicio opcional `{_fmt_num(_f(s.get('non_contract_service_rate_pct')))}%`."
        )
    excel_lines.append("- *Nota:* si subes un nuevo `.xlsx` en el **Módulo 01 (ETL)**, leeré sus cifras nuevas automáticamente.")
    sections["excel"] = (
        "\n".join(excel_lines),
        [f"Excel: {ds['filename']}", f"{cnt['products']} prod. · {cnt['machines']} máq.", f"{cnt['periods']} per. · {cnt['scenarios']} esc."],
        ["¿Qué máquina es el cuello de botella?", "¿Cuánto stockout y overstock hay?", "¿Cómo está optimizada la planta?"],
    )

    if run and run["ranked_machines"]:
        top3 = run["ranked_machines"][:3]
        sections["bottleneck"] = (
            f"**Capacidad y cuellos de botella (Esc. {run['scenario']} · `{ds['filename']}`):**\n"
            + "\n".join(
                f"- **Máquina {m['machine_code']}:** pico `{m['peak_utilization_pct']}%`, promedio `{m['avg_utilization_pct']}%`, tiempo extra `{_fmt_num(m['overtime_used'], 0)}` u."
                for m in top3
            )
            + f"\n- **Costo máquina total:** regular `{_fmt_usd(_f(run['summary'].get('regular_machine_cost')))}` + extra `{_fmt_usd(_f(run['summary'].get('overtime_machine_cost')))}`.",
            [f"Cuello: Máq. {top3[0]['machine_code']} ({top3[0]['peak_utilization_pct']}%)", f"Extra: {_fmt_usd(_f(run['summary'].get('overtime_machine_cost')))}"],
            [f"Detalle de la máquina {top3[0]['machine_code']}", "¿Conviene mantenimiento predictivo?", "¿Qué pasa en el Simulador 3D?"],
        )
    else:
        sections["bottleneck"] = (
            f"**Capacidad:** `{ds['filename']}` tiene `{cnt['machines']}` máquinas cargadas, pero falta ejecutar una corrida en el **Módulo 05** para medir saturación y tiempo extra.",
            [f"{cnt['machines']} máquinas cargadas"],
            ["¿Cómo está optimizada la planta?", "Analiza el Excel activo completo"],
        )

    profiles = assump["maintenance_profiles"]
    sections["before_after"] = (
        "**Puente comercial Antes vs. Ahora (A → B → C → D en Módulos 05B y 09):**\n"
        f"- **A · Antes (reactivo):** captura `{assump['reactive_capture_pct']}%`, colchón reactivo `{assump['reactive_buffer_pct']}%`, emergencia `{assump['emergency_purchase_premium']}x` costo, `{profiles['corrective']['downtime_pct']}%` de paradas correctivas y cambio `{assump['changeover_time_present']:,}` u.\n"
        "- **B · + MILP HiGHS:** optimiza lotes y elimina pedidos con margen negativo bajo el mismo entorno de A.\n"
        f"- **C · + Mantenimiento Predictivo:** baja paradas de `{profiles['corrective']['downtime_pct']}%` a `{profiles['predictive']['downtime_pct']}%` (`{_fmt_usd(profiles['predictive']['cost_per_machine'])}/máq`).\n"
        f"- **D · Ahora (OptiFactory + SMED):** reduce el cambio a `{assump['changeover_time_improved']:,}` u. (−50 %).",
        ["Puente A → B → C → D", f"Paradas: {profiles['corrective']['downtime_pct']}% → {profiles['predictive']['downtime_pct']}%"],
        ["¿Por qué el modelo A puede dar pérdida?", "¿Qué pasa en el Simulador 3D?", "Analiza mantenimiento predictivo vs. preventivo"],
    )

    sections["maintenance"] = (
        "**Mantenimiento, Durabilidad Weibull y Cambios SMED (Módulo 06):**\n"
        f"- **Correctivo (sin plan):** `{profiles['corrective']['downtime_pct']}%` paradas · `{_fmt_usd(profiles['corrective']['cost_per_machine'])}/máq` · falla `{_fmt_usd(profiles['corrective']['repair_cost_per_failure'])}`.\n"
        f"- **Preventivo:** `{profiles['preventive']['downtime_pct']}%` paradas · `{_fmt_usd(profiles['preventive']['cost_per_machine'])}/máq`.\n"
        f"- **Predictivo (CBM):** `{profiles['predictive']['downtime_pct']}%` paradas · `{_fmt_usd(profiles['predictive']['cost_per_machine'])}/máq` (mayor durabilidad restante).\n"
        f"- **Setup/Changeover:** `{assump['changeover_time_present']:,}` u. antes vs. `{assump['changeover_time_improved']:,}` u. con SMED (`{_fmt_usd(assump['setup_cost_per_lot'])}/lote`). Validación MILP exacta arriba en el **Módulo 06**.",
        [f"Predictivo: {profiles['predictive']['downtime_pct']}% downtime", f"Setup: {_fmt_usd(assump['setup_cost_per_lot'])}/lote"],
        ["¿Cuál es el cuello de botella?", "¿Qué dice el puente Antes vs. Ahora?", "¿Qué muestra el Simulador 3D?"],
    )

    inv_extra = ""
    inv_chips = [f"Holding h = {ctx['holding_cost']}/u.", f"Cobertura máx: {assump['overstock_coverage_ratio']}x"]
    if run:
        s = run["summary"]
        inv_extra = (
            f"\n- **En Esc. {run['scenario']}:** stockout opcional `{_fmt_num(_f(s.get('unmet_optional_demand')), 0)}` u. "
            f"(**costo de oportunidad `{_fmt_usd(_f(s.get('stockout_opportunity_cost')))}`**), overstock `{_fmt_num(_f(s.get('overstock_units')), 0)}` u. y holding `{_fmt_usd(_f(s.get('holding_cost')))}`."
        )
        inv_chips.append(f"Stockout: {_fmt_usd(_f(s.get('stockout_opportunity_cost')))}")
    sections["inventory"] = (
        "**Inventario, Forecast y Stockout vs. Overstock (Módulo 07):**\n"
        "- **Balance dinámico:** parte de `initial_end_stock` y controla `I_t = I_{t-1} + x_pt − Contratos − Opcionales`.\n"
        "- **Pronóstico:** compara **Holt**, **SES**, **SMA** y **Demanda Esperada Ponderada** (MAE, RMSE, MAPE, Bias) con proyección `P13–P15` al 90 %.\n"
        "- **Deficiencias:** **Stockout** mide margen dejado de ganar; **Overstock** mide exceso sobre cobertura objetivo."
        + inv_extra,
        inv_chips,
        ["Analiza el Excel activo completo", "¿Cuál es el cuello de botella actual?", "¿Por qué maximizar margen?"],
    )

    scens_txt = ", ".join(f"Esc.{s['scenario']} ({s['prob_pct']}%)" for s in ctx["scenarios"])
    sections["stochastic"] = (
        f"**Programación Estocástica de 2 Etapas y Criterios IO (Módulo 05B · {cnt['scenarios']} escenarios: `{scens_txt}`):**\n"
        "- **WS vs. RP vs. EEV:** calcula `EVPI = WS − RP ≥ 0` (valor de información perfecta) y `VSS = RP − EEV ≥ 0` (ventaja de planificar considerando incertidumbre frente al promedio).\n"
        "- **Matriz clásica y riesgo:** evalúa políticas bajo **Bayes, Laplace, Wald (Maximin), Maximax, Hurwicz (α) y Savage (Minimax Regret)** más simulación **Monte Carlo** (`P5–P95` y `CVaR 5%`).",
        [f"{cnt['scenarios']} escenarios", "EVPI = WS − RP", "VSS = RP − EEV"],
        ["¿De qué trata el negocio y cómo se optimiza?", "¿Qué variables usa el modelo IO-1?", "¿Qué dice Antes vs. Ahora?"],
    )

    sections["simulator_3d"] = (
        f"**Simulador 3D Flow-Shop (Módulo 09 · vista actual `{active_module or 'sistema'}`):**\n"
        "- **Layout ordenado:** máquinas paralelas frente a un transportador central (Entrada → Despacho) con bobinas 3D por color, vistas *Isométrica / Planta 2D / Enfocar máquina* y emparejamiento automático sin hojas `Sim_*`.\n"
        "- **4 estados + Gantt:** *Libre* (verde), *Ocupada* (ámbar), *Cambio SMED* (violeta) y *Parada* (rojo), con Gantt SVG y comparativa *Antes vs. Ahora* sincronizada con los supuestos del MILP.",
        ["Flow-Shop 3D + Bobinas", "Gantt SVG + Antes vs. Ahora"],
        ["¿Cuál es el cuello de botella actual?", "¿Cómo ayuda el mantenimiento predictivo?", "¿De qué trata la empresa?"],
    )
    return sections


def _match_intents(q: str) -> list[str]:
    intents: list[str] = []
    if _has_any_phrase(
        q,
        (
            "de que trata",
            "de que va",
            "que es optifactory",
            "sobre optifactory",
            "como funciona optifactory",
            "como funciona el sistema",
            "empresa",
            "negocio",
            "rubro",
            "a que se dedica",
            "que hace la",
            "que fabrica",
            "que vende",
            "para que sirve",
            "planta de cables",
            "contexto del problema",
        ),
    ):
        intents.append("business")

    if _has_any_phrase(
        q,
        (
            "variable",
            "incognita",
            "parametro",
            "conjunto",
            "indice",
            "simbolo",
            "x_pt",
            "y_pt",
            "i_pt",
            "q_pnt",
            "r_mt",
            "o_mt",
        ),
    ) or _has_any_word(q, r"\bvariables?\b"):
        intents.append("variables")

    if _has_any_phrase(
        q,
        (
            "como esta optimizado",
            "como esta optimizada",
            "como se optimiza",
            "como optimiza",
            "como funciona la optimizacion",
            "como resuelve",
            "como calcula",
            "solver",
            "pyomo",
            "highs",
            "milp",
            "metodo de optimizacion",
        ),
    ):
        intents.append("how_optimized")

    if _has_any_phrase(q, ("minimiz", "maximiz", "funcion objetivo", "por que no minimiz", "solo contrato", "margen o costo")) or (
        "objetivo" in q and "how_optimized" not in intents
    ):
        intents.append("objective_why")

    if _has_any_phrase(q, ("restriccion", "ecuacion", "formula", "modelo matematico", "holgura", "sensibilidad", "lote minimo", "investigacion operativa")) or _has_any_word(
        q, r"\bio[- ]?1\b"
    ):
        intents.append("constraints")

    if _has_any_phrase(q, ("excel", "dataset", "nuevo archivo", "subir", "etl", "analiza", "resumen", "cargar datos", "carga de datos")):
        intents.append("excel")

    if _has_any_phrase(q, ("cuello", "botella", "saturad", "utilizacion", "capacidad", "hora extra", "tiempo extra", "carga de maquina")) or _has_any_word(
        q, r"\buso\b"
    ):
        intents.append("bottleneck")

    if _has_any_phrase(q, ("antes y ahora", "antes vs", "vender", "puente", "heuristica", "reactiva", "propuesta comercial")) or _has_any_word(
        q, r"\b(a\s*->?\s*b|antes|ahora)\b"
    ):
        intents.append("before_after")

    if _has_any_phrase(q, ("mantenimiento", "predictivo", "preventivo", "correctivo", "durabilidad", "weibull", "mtbf", "mttr", "smed", "setup", "falla", "parada", "tiempo de cambio")):
        intents.append("maintenance")

    if _has_any_phrase(q, ("inventario", "stockout", "overstock", "forecast", "pronostico", "holt", "oportunidad", "quiebre", "exceso", "sobreinventario")):
        intents.append("inventory")

    if _has_any_phrase(q, ("estocastic", "escenario", "evpi", "vss", "monte carlo", "hurwicz", "wald", "savage", "bayes", "laplace", "incertidumbre")):
        intents.append("stochastic")

    if _has_any_phrase(q, ("simulador", "gantt", "bobina", "transporte", "simulacion")) or _has_any_word(q, r"\b3d\b"):
        intents.append("simulator_3d")

    return intents


def _build_local_answer(ctx: dict[str, Any], question: str, active_module: str | None) -> tuple[str, list[str], list[str]]:
    q = _norm(question).strip()
    ds = ctx["dataset"]
    cnt = ctx["counts"]

    mentioned_prod = _find_mentioned_product(q, ctx["products"])
    mentioned_mach = _find_mentioned_machine(q, ctx["machines"])
    intents = _match_intents(q)

    blocks: list[tuple[str, list[str], list[str]]] = []
    section_map = _build_intent_sections(ctx, active_module)

    if mentioned_mach:
        blocks.append(_section_machine(ctx, mentioned_mach))
    if mentioned_prod:
        blocks.append(_section_product(ctx, mentioned_prod))

    for intent in intents:
        # Avoid redundant constraint dump when only asking "variables del modelo IO-1" unless constraints/model explicitly asked
        if intent == "constraints" and "variables" in intents and not _has_any_phrase(q, ("restriccion", "ecuacion", "formula", "sensibilidad", "holgura", "lote minimo")):
            continue
        blocks.append(section_map[intent])

    if blocks:
        selected = blocks[:4]
        prefix = "¡Hola! Con gusto te explico:\n\n" if _has_any_word(q, r"^(hola|buenas|hey)\b") else ""
        answer = prefix + "\n\n".join(b[0] for b in selected)
        highlights: list[str] = []
        suggested: list[str] = []
        for _, hl, sq in selected:
            for item in hl:
                if item not in highlights:
                    highlights.append(item)
            for item in sq:
                if item not in suggested:
                    suggested.append(item)
        return answer, highlights[:4], suggested[:3]

    # Casual / conversational handling when NO domain intent or entity was matched
    if _has_any_word(q, r"\b(hola|holi|buenos dias|buenas tardes|buenas noches|buenas|hey|saludos|que tal|como estas|quien eres|como te llamas|kusky)\b"):
        return (
            f"¡Hola! Soy **Kusky**, el asistente inteligente de **OptiFactory** e **Investigación Operativa 1** 🐹⚡.\n\n"
            f"Ahora mismo tengo en vivo tu Excel **`{ds['filename']}`** (`{cnt['products']}` productos · `{cnt['machines']}` máquinas). "
            "Pregúntame de qué trata la empresa, qué variables usa el modelo, cómo optimizamos con HiGHS, o dime cualquier duda de un módulo.",
            [f"Excel activo: {ds['filename']}", "Asistente Kusky IO-1"],
            [
                "¿De qué trata la empresa y cómo se optimiza?",
                "¿Qué variables usa el modelo IO-1?",
                "Analiza el Excel activo completo",
            ],
        )

    if _has_any_word(q, r"\b(gracias|muchas gracias|genial|excelente|perfecto|chevere|listo|adios|chau|nos vemos|hasta luego)\b"):
        return (
            "¡Con mucho gusto! 🐹 Si te surge cualquier otra pregunta del negocio, los resultados de HiGHS o la sustentación de **Investigación Operativa 1**, aquí sigo atento.",
            ["Kusky listo para ayudar"],
            [
                "¿Por qué maximizar margen y no minimizar costos?",
                "¿Cuál es el cuello de botella actual?",
                "¿Qué dice el análisis Antes vs. Ahora?",
            ],
        )

    # Out-of-scope / playful response (e.g., "XDMO", "xd", jokes, unrelated chat)
    preview = question.strip()[:60]
    return (
        f"¡Jajaja! **`{preview}`** no es algo que atendamos aquí en la planta de cables 😅.\n\n"
        f"Soy **Kusky**, el ingeniero asistente de **OptiFactory** e **Investigación Operativa 1**: consúltame de qué va la empresa, "
        f"qué variables y restricciones usa el modelo MILP, cómo está optimizado o analicemos los datos reales de **`{ds['filename']}`**.",
        ["Fuera de alcance de planta", "Kusky · OptiFactory IO-1"],
        [
            "¿De qué trata la empresa y cómo se optimiza?",
            "¿Qué variables usa el modelo IO-1?",
            "Analiza el Excel activo completo",
        ],
    )


def _compact_llm_context(ctx: dict[str, Any], active_module: str | None) -> dict[str, Any]:
    return {
        "dataset": ctx["dataset"],
        "counts": ctx["counts"],
        "products": ctx["products"],
        "machines": ctx["machines"],
        "periods": ctx["periods"],
        "markets": ctx["markets"],
        "scenarios": ctx["scenarios"],
        "contract_terms": ctx["contract_terms"],
        "holding_cost": ctx["holding_cost"],
        "product_details": ctx["product_details"],
        "machine_details": ctx["machine_details"],
        "product_routes": ctx["product_routes"],
        "run": ctx["run"],
        "assumptions": ctx["assumptions"],
        "active_module": active_module,
    }


def _kusky_system_prompt() -> str:
    return (
        "Eres Kusky, un ingeniero industrial experto, inteligente y amigable que actúa como mascota/asistente de "
        "OptiFactory (software de planificación óptima para una planta manufacturera de cables eléctricos) y del curso "
        "Investigación Operativa 1. "
        "Reglas estrictas:\n"
        "1. Responde en español claro, preciso y estructurado usando EXCLUSIVAMENTE los datos reales proporcionados del "
        "Excel activo, la corrida MILP (Pyomo + HiGHS), supuestos operativos y teoría de Investigación Operativa 1.\n"
        "2. Atiende preguntas complejas y compuestas sobre el negocio (de qué trata la empresa), conjuntos, parámetros, "
        "variables de decisión (x_pt, I_pt, y_pt, q_pnt, r_mt, o_mt), función objetivo, restricciones (1)-(7), stockout/overstock, "
        "forecast, mantenimiento, durabilidad, programación estocástica (WS/RP/EEV/EVPI/VSS) y Simulador 3D.\n"
        "3. Recuerda que el modelo tiene un ÚNICO objetivo coherente: maximizar margen operativo cumpliendo 100 % de contratos; "
        "minimizar costos equivale solo a la «Referencia solo contratos» cuando el ingreso es fijo.\n"
        "4. Si el usuario escribe algo casual, broma o fuera del tema de la planta (como 'XD', 'XDMO', chistes, etc.), "
        "responde con humor amable y natural diciendo que eso no es algo que atiendan en la planta e invítalo a consultar "
        "sobre el negocio, el Excel o IO-1.\n"
        '5. Devuelve SIEMPRE JSON válido con claves exactas: '
        '{"answer": "texto en markdown bien formateado", "highlights": ["kpi o dato corto", ...], "suggested_questions": ["preg1", "preg2", "preg3"]}.'
    )


def _parse_llm_json(raw_text: str) -> dict[str, Any] | None:
    content = raw_text.strip()
    if content.startswith("```"):
        content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip() if "\n" in content else content.strip("`")
    parsed = json.loads(content)
    if isinstance(parsed, dict) and isinstance(parsed.get("answer"), str):
        return {
            "answer": parsed["answer"],
            "highlights": [str(x) for x in (parsed.get("highlights") or [])][:4],
            "suggested_questions": [str(x) for x in (parsed.get("suggested_questions") or [])][:3],
        }
    return None


def _try_gemini(ctx: dict[str, Any], question: str, active_module: str | None, history: list[dict[str, str]]) -> dict[str, Any] | None:
    settings = get_settings()
    if not settings.gemini_api_key:
        return None
    compact_ctx = _compact_llm_context(ctx, active_module)
    contents: list[dict[str, Any]] = [
        {"role": "user", "parts": [{"text": "Contexto en vivo de OptiFactory (JSON): " + json.dumps(compact_ctx, ensure_ascii=False, default=str)}]},
        {"role": "model", "parts": [{"text": "Entendido. Usaré exclusivamente estos datos en vivo de OptiFactory e Investigación Operativa 1 para responder."}]},
    ]
    prior = history[-6:]
    if prior and prior[-1].get("role") == "user" and prior[-1].get("content", "").strip() == question:
        prior = prior[:-1]
    for msg in prior:
        role = "model" if msg.get("role") == "assistant" else "user"
        text = str(msg.get("content", ""))[:1500].strip()
        if not text:
            continue
        if role == "model" and contents[-1]["role"] == "model":
            continue
        if role == "user" and contents[-1]["role"] == "user":
            contents[-1]["parts"][0]["text"] += "\n" + text
            continue
        contents.append({"role": role, "parts": [{"text": text}]})
    if contents[-1]["role"] == "user":
        contents.append({"role": "model", "parts": [{"text": "Continúa."}]})
    contents.append({"role": "user", "parts": [{"text": question}]})

    payload = {
        "systemInstruction": {"parts": [{"text": _kusky_system_prompt()}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.35,
            "maxOutputTokens": 1200,
            "responseMimeType": "application/json",
        },
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
    req = Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=25) as resp:
            raw = json.load(resp)
        parts = raw["candidates"][0]["content"]["parts"]
        raw_text = "".join(str(p.get("text", "")) for p in parts)
        parsed = _parse_llm_json(raw_text)
        if parsed is not None:
            parsed["model"] = f"gemini/{settings.gemini_model}"
            return parsed
    except Exception:
        return None
    return None


def _try_openrouter(ctx: dict[str, Any], question: str, active_module: str | None, history: list[dict[str, str]]) -> dict[str, Any] | None:
    settings = get_settings()
    if not settings.openrouter_api_key:
        return None
    compact_ctx = _compact_llm_context(ctx, active_module)
    prior = history[-6:]
    if prior and prior[-1].get("role") == "user" and prior[-1].get("content", "").strip() == question:
        prior = prior[:-1]
    messages = [
        {"role": "system", "content": _kusky_system_prompt()},
        {"role": "user", "content": "Contexto en vivo de OptiFactory: " + json.dumps(compact_ctx, ensure_ascii=False, default=str)},
        *[{"role": m["role"], "content": m["content"][:1500]} for m in prior],
        {"role": "user", "content": question},
    ]
    payload = {"model": settings.openrouter_model, "temperature": 0.25, "max_tokens": 1100, "messages": messages}
    req = Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {settings.openrouter_api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=25) as resp:
            raw = json.load(resp)
        content = str(raw["choices"][0]["message"]["content"])
        parsed = _parse_llm_json(content)
        if parsed is not None:
            parsed["model"] = str(raw.get("model", settings.openrouter_model))
            return parsed
    except Exception:
        return None
    return None


def answer_cuy_question(
    db: Session,
    question: str,
    *,
    active_module: str | None = None,
    run_id: UUID | None = None,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    clean_q = question.strip()
    try:
        ctx = _collect_live_context(db, run_id=run_id)
    except NoActiveDatasetError:
        return {
            "answer": (
                "Todavía no hay un Excel activo en el sistema. Ve al **Módulo 01 (Carga de datos)**, "
                "sube tu archivo `.xlsx` y actívalo para que pueda analizar sus productos, máquinas y resultados."
            ),
            "model": "cuybot-local-io1",
            "dataset_filename": None,
            "dataset_id": None,
            "run_id": None,
            "highlights": ["Sin dataset activo"],
            "suggested_questions": ["¿Por qué maximizar margen y no minimizar costos?", "¿Qué formato debe tener el Excel?"],
        }

    for provider in (_try_gemini, _try_openrouter):
        llm_res = provider(ctx, clean_q, active_module, history or [])
        if llm_res is not None:
            return {
                "answer": llm_res["answer"],
                "model": llm_res["model"],
                "dataset_filename": ctx["dataset"]["filename"],
                "dataset_id": ctx["dataset"]["id"],
                "run_id": ctx["run"]["id"] if ctx["run"] else None,
                "highlights": llm_res["highlights"],
                "suggested_questions": llm_res["suggested_questions"],
            }

    answer, highlights, suggested = _build_local_answer(ctx, clean_q, active_module)
    return {
        "answer": answer,
        "model": "cuybot-local-io1",
        "dataset_filename": ctx["dataset"]["filename"],
        "dataset_id": ctx["dataset"]["id"],
        "run_id": ctx["run"]["id"] if ctx["run"] else None,
        "highlights": highlights,
        "suggested_questions": suggested,
    }
