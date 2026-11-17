"""Dataset-scoped retrieval rules and reusable, validated query interpretations."""
import hashlib
import json
import re
import unicodedata

from sqlalchemy.exc import IntegrityError

from app.models.assistant import AssistantQueryPlan

# Bump when changing interpretation rules; saved plans from older rules are not reused.
RETRIEVAL_VERSION = 1


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def unsupported_question(question: str) -> str | None:
    text = normalize(question)
    if re.search(r"\b(colas?|esperas?|wip|trabajos pendientes)\b", text):
        return ("El dataset y la optimización seleccionada no guardan longitudes de cola ni tiempos de espera. "
                "No puedo identificar qué máquina tiene más cola con estos datos. "
                "La utilización mide el uso de capacidad y no demuestra por sí sola una cola. "
                "Puedes consultar la utilización por máquina y período como referencia, o incorporar mediciones de espera.")
    if re.search(r"\b(compr\w*|adquir\w*|invert\w*|inversion)\b", text) and re.search(r"\b(maquinas?|equipos?|capacidad)\b", text):
        return ("No hay una evaluación de inversión guardada que permita recomendar la compra de una máquina. "
                "Necesitamos comparar el plan actual con un escenario de capacidad adicional y conocer el costo de compra y operación. "
                "La utilización del plan puede servir como referencia, pero no basta para justificar una compra.")
    return None


def retrieval_context(dataset, dataset_import, run) -> dict:
    """Source identifiers + metric definitions; contains no individual database rows."""
    return {
        "dataset": {"id": str(dataset.id), "archivo": dataset_import.original_filename, "version": dataset.version},
        "plan": None if run is None else {"id": str(run.id), "scenario": run.scenario, "contract_code": run.contract_code, "status": run.status},
        "definitions": {
            "utilization_pct": "Porcentaje de capacidad usada en UNA máquina y UN período. No representa colas ni esperas. Promedio aritmético y máximo son métricas diferentes.",
            "modeled_margin": "Margen del plan calculado, no utilidad histórica observada. Está en optimization_summary.",
            "production": "Producción planificada por producto y período; no producción real observada.",
            "dataset_vs_plan": "Las tablas del dataset contienen entradas originales. Las tablas optimization_* contienen resultados calculados y pueden usar políticas o factores distintos a las entradas originales.",
            "missing": "No existen mediciones de cola, tiempos de espera, averías, inversión ni costos de compra de equipos en estas fuentes.",
            "scenarios": "Las demandas originales pueden abarcar varios escenarios; no sumarlas entre escenarios como si fueran demanda simultánea. Para un plan específico filtrar por su escenario.",
        },
    }


def plan_key(dataset_id, run_id, question, history) -> str:
    normalized = normalize(question)
    # Explicit standalone questions retain the same interpretation even if repeated later.
    followup = len(normalized.split()) < 6 or bool(re.match(r"^(y |eso |esa |ese |esas |esos |ahora |tambien |lo mismo )", normalized))
    previous = [normalize(m.content) for m in history if m.role == "user"] if followup else []
    value = [RETRIEVAL_VERSION, str(dataset_id), str(run_id or ""), normalized, previous]
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()


def save_plan(db, key, dataset_id, run_id, selection):
    # Unique key handles simultaneous identical requests; the first validated interpretation wins.
    existing = db.get(AssistantQueryPlan, key)
    if existing is None:
        try:
            with db.begin_nested():
                db.add(AssistantQueryPlan(context_key=key, dataset_id=dataset_id, run_id=run_id, selection=selection))
                db.flush()
        except IntegrityError:
            pass
        existing = db.get(AssistantQueryPlan, key)
    db.commit()
    return existing.selection if existing is not None else selection
