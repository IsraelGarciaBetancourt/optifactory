"""Read-only, allowlisted queries for the assistant's verifiable evidence."""
from decimal import Decimal, InvalidOperation
import re
import unicodedata

from sqlalchemy import Integer, Numeric, func, select
from sqlalchemy.orm import Session

from app.models import domain
from app.models.optimization import OptimizationMachinePlan, OptimizationMarketSale, OptimizationProductPlan

PLAN_TABLES = {table.name: table for table in (
    OptimizationMachinePlan.__table__, OptimizationProductPlan.__table__, OptimizationMarketSale.__table__,
)}
TABLES = {table.name: table for table in domain.DOMAIN_TABLES} | PLAN_TABLES
HIDDEN = {"id", "dataset_id", "run_id"}
MAX_ROWS = 50


class EvidenceQueryError(ValueError):
    pass


def catalog() -> dict:
    result = {name: {"scope": "optimización seleccionada" if name in PLAN_TABLES else "dataset activo", "columns": [c.name for c in table.c if c.name not in HIDDEN]} for name, table in TABLES.items()}
    result["optimization_summary"] = {"scope": "optimización seleccionada", "description": "Resumen de margen, ingresos, costos, producción y estado del plan"}
    for name, table in TABLES.items():
        result[name]["numeric_columns"] = [c.name for c in table.c if c.name not in HIDDEN and isinstance(c.type, (Numeric, Integer))]
    result["optimization_context"] = {"scope": "optimización seleccionada", "description": "Parámetros y políticas guardadas de la ejecución: escenario, contrato, flexibilidad, capacidad, factores y supuestos"}
    return result



def canonical_queries(question: str) -> list[dict] | None:
    """Fix the meaning of supported standalone questions; do not override specific requests."""
    normalized = unicodedata.normalize("NFKD", question.casefold())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized).strip()
    patterns = (
        r"(?:que|cuales son las|cuales) maquinas (?:tienen|presentan|tienen la|presentan la) (?:mayor|mas alta) utilizacion(?: en (?:el plan|la optimizacion))?",
        r"(?:cuales son )?las maquinas (?:con|de) (?:mayor|mas alta) utilizacion(?: en (?:el plan|la optimizacion))?",
    )
    if any(re.fullmatch(pattern, normalized) for pattern in patterns):
        return [{"table": "optimization_machine_plans", "columns": ["machine_code"],
                 "aggregate": {"operation": "avg", "column": "utilization_pct"},
                 "order_by": "valor", "direction": "desc"}]
    return None


def collect_evidence(db: Session, dataset_id, run, queries: list) -> list[dict]:
    if not isinstance(queries, list) or len(queries) > 4:
        raise EvidenceQueryError("La selección de consultas no es válida.")
    evidence = []
    for query in queries:
        if not isinstance(query, dict):
            raise EvidenceQueryError("La selección de consultas no es válida.")
        name = query.get("table")
        if name == "optimization_context":
            if run is None:
                evidence.append({"source": name, "scope": "optimización seleccionada", "rows": [], "note": "Selecciona una optimización completada para consultar sus supuestos."})
            else:
                keys = ("capacity_policy", "capacity_policy_note", "plan_type", "experiment_factors", "units", "currency", "objective", "contract_demand", "non_contract_demand")
                context = {"scenario": run.scenario, "contract_code": run.contract_code, "flexibility": run.flexibility, "solver_status": run.solver_status}
                context.update({key: run.input_snapshot[key] for key in keys if key in run.input_snapshot})
                evidence.append({"source": name, "scope": "optimización seleccionada", "rows": [context], "truncated": False})
            continue
        if name == "optimization_summary":
            if run is None:
                evidence.append({"source": name, "scope": "optimización seleccionada", "rows": [], "note": "Selecciona una optimización completada para consultar su resumen."})
            else:
                evidence.append({"source": name, "scope": "optimización seleccionada", "rows": [run.result_summary], "truncated": False})
            continue
        if name not in TABLES:
            raise EvidenceQueryError("La fuente solicitada no está permitida.")
        table = TABLES[name]
        plan = name in PLAN_TABLES
        scope = "optimización seleccionada" if plan else "dataset activo"
        if plan and run is None:
            evidence.append({"source": name, "scope": scope, "rows": [], "note": "Selecciona una optimización completada para consultar estos datos."})
            continue
        allowed = {c.name: c for c in table.c if c.name not in HIDDEN}
        columns = query.get("columns", list(allowed))
        if not isinstance(columns, list) or (not columns and not query.get("aggregate")) or len(columns) > len(allowed) or any(not isinstance(c, str) or c not in allowed for c in columns) or len(set(columns)) != len(columns):
            raise EvidenceQueryError("Las columnas solicitadas no están permitidas.")
        filters = query.get("filters") or {}
        if not isinstance(filters, dict) or len(filters) > 5:
            raise EvidenceQueryError("Los filtros solicitados no son válidos.")
        aggregate = query.get("aggregate")
        if aggregate is None:
            dimensions = [c.name for c in table.primary_key.columns if c.name not in HIDDEN]
            if plan:
                dimensions = ["machine_code", "period"] if name == "optimization_machine_plans" else ["product_code", "period"] + (["market_code"] if name == "optimization_market_sales" else [])
            columns = list(dict.fromkeys(dimensions + columns))
        metric = None
        if aggregate is not None:
            if not isinstance(aggregate, dict) or aggregate.get("operation") not in ("sum", "avg", "min", "max", "count"):
                raise EvidenceQueryError("La operación solicitada no está permitida.")
            operation, field = aggregate["operation"], aggregate.get("column")
            if field not in allowed or (operation in ("sum", "avg") and not isinstance(allowed[field].type, (Integer, Numeric))):
                raise EvidenceQueryError("La columna de agregación no está permitida.")
            if operation == "sum" and (field.endswith("_pct") or "probability" in field or field in {"flexibility", "discount"}):
                raise EvidenceQueryError("No se pueden sumar porcentajes o probabilidades.")
            metric = getattr(func, operation)(allowed[field]).label("valor")
        statement = select(*(allowed[column] for column in columns), *([metric] if metric is not None else [])).where(table.c.run_id == run.id if plan else table.c.dataset_id == dataset_id)
        if metric is not None:
            statement = statement.group_by(*(allowed[column] for column in columns))
        for key, value in filters.items():
            if key not in allowed or not isinstance(value, (str, int, float)) or isinstance(value, bool) or len(str(value)) > 100:
                raise EvidenceQueryError("El filtro solicitado no está permitido.")
            column = allowed[key]
            try:
                if isinstance(column.type, Integer):
                    number = Decimal(str(value))
                    if not number.is_finite() or number != number.to_integral_value() or abs(number) > 2147483647:
                        raise ValueError()
                    value = int(number)
                elif isinstance(column.type, Numeric):
                    value = Decimal(str(value))
                    if not value.is_finite():
                        raise ValueError()
                else:
                    value = str(value)
            except (ValueError, InvalidOperation, OverflowError):
                raise EvidenceQueryError("El valor del filtro no es válido.") from None
            statement = statement.where(column == value)
        order = query.get("order_by")
        direction = query.get("direction", "asc")
        if direction not in ("asc", "desc") or (order is not None and order not in allowed and not (order == "valor" and metric is not None)) or (metric is not None and order is not None and order not in columns and order != "valor"):
            raise EvidenceQueryError("El orden solicitado no está permitido.")
        if order:
            order_column = metric if order == "valor" else allowed[order]
            statement = statement.order_by(order_column.desc() if direction == "desc" else order_column.asc())
        # Stable ordering for equal values, including an explicitly requested ranking.
        for column in table.primary_key.columns:
            if column.name not in HIDDEN and column.name != order and (metric is None or column.name in columns):
                statement = statement.order_by(column.asc())
        rows = db.execute(statement.limit(MAX_ROWS + 1)).mappings().all()
        evidence.append({"source": name, "scope": scope, "rows": [dict(row) for row in rows[:MAX_ROWS]], "truncated": len(rows) > MAX_ROWS, "aggregation": aggregate, "filters": filters, "order_by": order, "direction": direction if order else None})
    return evidence
