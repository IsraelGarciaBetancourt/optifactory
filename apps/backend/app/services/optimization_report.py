"""Export one persisted run and its own inputs without consulting the active dataset."""
from io import BytesIO
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from app.models.optimization import OptimizationRun


def _safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _flatten(value: Any, path: str = ""):
    if isinstance(value, dict):
        for key, item in sorted(value.items()):
            yield from _flatten(item, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _flatten(item, f"{path}[{index}]")
    else:
        yield path, value


def _run_units(run: OptimizationRun) -> str:
    units = (run.input_snapshot or {}).get("units")
    if not units:
        return "No registradas en esta corrida"
    time = {"unconfirmed": "sin confirmar", "seconds": "segundos", "minutes": "minutos", "hours": "horas"}
    quantity = {"unconfirmed": "sin confirmar", "units": "unidades", "meters": "metros", "kilometers": "kilómetros"}
    return f"Moneda: {units.get('currency', 'no registrada')}; tiempo: {time.get(units.get('time_unit'), 'no registrado')}; cantidad: {quantity.get(units.get('quantity_unit'), 'no registrada')}"


def build_optimization_workbook(run: OptimizationRun) -> bytes:
    if run.status != "succeeded":
        raise ValueError("Solo se pueden exportar ejecuciones completadas.")
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Resumen"
    summary.append(["Campo", "Valor"])
    for key, val in [
        ("run_id", str(run.id)), ("dataset_id", str(run.dataset_id)), ("escenario", run.scenario),
        ("contrato", run.contract_code), ("flexibilidad", run.flexibility), ("estado", run.status),
        ("solver", run.solver_name), ("version_solver", run.solver_version), ("solver_status", run.solver_status),
        ("inicio", run.started_at.isoformat() if run.started_at else ""),
        ("fin", run.finished_at.isoformat() if run.finished_at else ""),
        ("alcance", "Simulación académica. Las unidades son supuestos del proyecto y no convierten los valores de origen."),
        ("unidades_corrida", _run_units(run)),
        ("fuente_del_caso_de_referencia", "https://data.mendeley.com/datasets/ggfv832bgs/1"),
    ]:
        summary.append([_safe(key), _safe(val)])
    for key, val in _flatten(run.result_summary):
        summary.append([_safe(key), _safe(val)])
    if "objective_value" not in run.result_summary:
        summary.append(["objective_value", _safe(run.objective_value)])

    for title, rows, fields in [
        ("Productos", run.product_plans, ("product_code", "period", "production", "contract_demand", "non_contract_sales", "ending_inventory", "contract_revenue", "non_contract_revenue", "product_cost", "holding_cost")),
        ("Maquinas", run.machine_plans, ("machine_code", "period", "regular_capacity", "overtime_capacity", "regular_used", "overtime_used", "utilization_pct", "machine_cost")),
        ("Ventas", run.market_sales, ("product_code", "market_code", "period", "available_demand", "accepted_sales", "unit_price", "revenue")),
    ]:
        sheet = workbook.create_sheet(title)
        sheet.append(list(fields))
        for row in rows:
            sheet.append([_safe(getattr(row, field)) for field in fields])
    snapshot = run.input_snapshot or {}
    inputs = workbook.create_sheet("Entradas")
    inputs.append(["Parametro", "Valor"])
    for key, val in _flatten(snapshot):
        inputs.append([_safe(key), _safe(val)])
    bridge = (run.result_summary or {}).get("economic_bridge")
    if isinstance(bridge, dict):
        bridge_sheet = workbook.create_sheet("Puente economico")
        bridge_sheet.append(["Concepto", "Valor"])
        for key, val in _flatten(bridge):
            bridge_sheet.append([_safe(key), _safe(val)])
    if snapshot.get("production_schedule"):
        schedule = workbook.create_sheet("Validacion 3D")
        schedule.append(["Periodo", "Duración en horas", "Ventana en horas", "Cambios", "Fallas", "Costo setup (USD)", "Costo reparación (USD)"])
        for month in snapshot["production_schedule"]:
            schedule.append([
                month["period"],
                month["completion"] / 3600,
                month["horizon"] / 3600,
                month.get("changeovers", 0),
                month.get("breakdowns", 0),
                month.get("setup_cost", 0),
                month.get("repair_cost", 0),
            ])
    lp = snapshot.get("lp_sensitivity") or {}
    if lp.get("solver"):
        for title, rows, fields in [
            ("LP precios sombra", lp["capacities"], ("machine_code", "period", "capacity_type", "slack_seconds", "shadow_price_usd_per_second")),
            ("LP costos reducidos", lp["reduced_costs"], ("product_code", "period", "market_code", "reduced_cost_usd_per_meter")),
        ]:
            sheet = workbook.create_sheet(title)
            sheet.append(list(fields))
            for row in rows:
                sheet.append([_safe(row[key]) for key in fields])
    for sheet in workbook:
        sheet.freeze_panes = "A2"
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for column in range(1, sheet.max_column + 1):
            sheet.column_dimensions[get_column_letter(column)].width = 24 if column > 1 else 45
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def build_optimization_pdf(run: OptimizationRun) -> bytes:
    """Render an audit-friendly report of one completed run."""
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    if run.status != "succeeded":
        raise ValueError("Solo se pueden exportar ejecuciones completadas.")
    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=landscape(A4), leftMargin=30, rightMargin=30, topMargin=30, bottomMargin=30)
    styles = getSampleStyleSheet()
    body = []
    def paragraph(text: str, style: str = "BodyText") -> None:
        body.append(Paragraph(escape(text), styles[style]))
        body.append(Spacer(1, 7))
    def table(headers: list[str], rows: list[list[Any]]) -> None:
        data = [headers] + [[str(_safe(value) if value is not None else "") for value in row] for row in rows]
        item = LongTable(data, repeatRows=1, hAlign="LEFT")
        item.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6eef5")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        body.append(item)
        body.append(Spacer(1, 12))
    paragraph("OptiFactory · Informe de ejecución", "Title")
    paragraph(f"Corrida {run.id} · Dataset {run.dataset_id} · Escenario {run.scenario} · Contrato {run.contract_code} · Flexibilidad {run.flexibility}")
    paragraph(f"Estado: {run.status} · Terminación: {run.solver_status or 'no registrada'} · Solver: {run.solver_name} {run.solver_version or ''} · Finalizada: {run.finished_at.isoformat() if run.finished_at else 'no disponible'}")
    paragraph("Caso académico: los resultados son simulaciones, no resultados históricos. Las unidades son supuestos y no convierten los datos de origen.")
    paragraph("Fuente del caso de referencia: https://data.mendeley.com/datasets/ggfv832bgs/1 · CC BY 4.0")
    snapshot = run.input_snapshot or {}
    opt_mode = (run.result_summary or {}).get("optimization_mode") or snapshot.get("optimization_mode", "no registrado")
    paragraph(f"Modo de optimización: {opt_mode} · Unidades de la corrida: {_run_units(run)}")
    paragraph(f"Tipo de plan: {snapshot.get('plan_type', 'no registrado')} · Corrida de origen: {snapshot.get('experiment_source_run_id', snapshot.get('reference_for_run_id', 'no aplica'))}")
    paragraph(f"Archivo: {snapshot.get('original_filename', 'no registrado')} · SHA-256: {snapshot.get('source_sha256', 'no registrado')}")
    paragraph(f"Huella de coeficientes: {snapshot.get('model_data_sha256', 'no disponible')} · Huella motor: {snapshot.get('engine_fingerprint', 'no registrada')} · Pyomo: {snapshot.get('pyomo_version', 'no registrado')}")
    paragraph(f"Política de capacidad: {snapshot.get('capacity_policy', 'no registrada; puede corresponder al modelo anterior')} · Período de referencia: {snapshot.get('capacity_reference_period', 'no registrado')}")
    if snapshot.get("experiment_factors"):
        paragraph("Factores de simulación (1 = 100 %): " + ", ".join(f"{key}: {val}" for key, val in snapshot["experiment_factors"].items()))
    if not snapshot.get("model_data"):
        paragraph("Esta ejecución antigua no conserva una instantánea completa de coeficientes.")
    paragraph("Resumen económico y puente ZA -> Zef", "Heading2")
    fields = [
        ("Modo de ejecución", "optimization_mode"),
        ("Margen agregado antes de penalización (M_A)", "aggregate_margin_ma"),
        ("Objetivo del MILP agregado (Z_A)", "aggregate_objective_za"),
        ("Margen efectivo modelado de secuencia (M_seq)", "modeled_margin"),
        ("Penalización opcional (P_N)", "stockout_penalty_cost"),
        ("Resultado efectivo modelado después de penalización (Z_ef)", "effective_objective_zef"),
        ("Ingresos totales", "total_revenue"),
        ("Costo total efectivo", "total_cost"),
        ("Ingreso contractual", "contract_revenue"),
        ("Ingreso opcional", "non_contract_revenue"),
        ("Costo de producto", "product_cost"),
        ("Costo de máquina regular", "regular_machine_cost"),
        ("Costo de máquina extraordinario", "overtime_machine_cost"),
        ("Costo de inventario", "holding_cost"),
        ("Costo de setup / cambios", "setup_cost"),
        ("Mantenimiento fijo del horizonte", "maintenance_fixed_cost"),
        ("Reparaciones por eventos en secuencia", "maintenance_repair_cost"),
        ("Costo total de mantenimiento y reparaciones", "maintenance_cost"),
        ("Producción total (m)", "total_production"),
        ("Contrato satisfecho (m)", "contract_demand_fulfilled"),
        ("Ventas opcionales (m)", "non_contract_sales_accepted"),
        ("Utilización máxima (%)", "max_machine_utilization_pct"),
        ("Residuo máximo", "max_constraint_violation"),
        ("Tolerancia", "validation_tolerance"),
    ]
    economics = [[label, run.result_summary.get(key, "no disponible")] for label, key in fields]
    economics.insert(6, ["Valor objetivo persistido (run.objective_value)", run.objective_value])
    table(["Indicador", "Valor"], economics)
    if snapshot.get("production_schedule"):
        paragraph("Secuencia validada por el motor 3D", "Heading2")
        paragraph(f"Cota superior del objetivo en USD: {run.result_summary.get('schedule_upper_bound')} · Brecha en USD: {run.result_summary.get('schedule_gap_usd')}")
        table(["Periodo", "Duración en horas", "Ventana en horas"], [
            [month["period"], round(month["completion"] / 3600, 2), round(month["horizon"] / 3600, 2)]
            for month in snapshot["production_schedule"]
        ])
    paragraph("Plan por producto y período", "Heading2")
    table(["Producto", "Período", "Producción", "Contrato", "Venta opcional", "Inventario", "Ingreso", "Costo producto", "Costo inventario"],
          [[row.product_code, row.period, row.production, row.contract_demand, row.non_contract_sales, row.ending_inventory,
            row.contract_revenue + row.non_contract_revenue, row.product_cost, row.holding_cost] for row in run.product_plans])
    paragraph("Capacidad por máquina y período", "Heading2")
    table(["Máquina", "Período", "Cap. regular", "Cap. extra", "Uso regular", "Uso extra", "Utilización (%)", "Costo"],
          [[row.machine_code, row.period, row.regular_capacity, row.overtime_capacity, row.regular_used,
            row.overtime_used, row.utilization_pct, row.machine_cost] for row in run.machine_plans])
    paragraph("Ventas por mercado", "Heading2")
    table(["Producto", "Mercado", "Período", "Demanda", "Venta", "Precio", "Ingreso"],
          [[row.product_code, row.market_code, row.period, row.available_demand, row.accepted_sales, row.unit_price, row.revenue]
           for row in run.market_sales])
    doc.build(body)
    return stream.getvalue()
