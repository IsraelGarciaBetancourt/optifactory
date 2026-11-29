"""Full-software + live-Excel BM25 RAG retriever for Kusky."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import math
from pathlib import Path
import re
import unicodedata
from typing import Any


@dataclass(frozen=True)
class RagChunk:
    chunk_id: str
    source: str
    title: str
    text: str
    category: str = "software"


_STOPWORDS = frozenset(
    {
        "de", "la", "el", "en", "y", "a", "los", "las", "un", "una", "unos", "unas", "del",
        "al", "por", "para", "con", "sin", "que", "es", "son", "se", "su", "sus", "lo", "le",
        "les", "me", "te", "nos", "como", "cual", "cuales", "donde", "cuando", "porque", "pero",
        "mas", "muy", "ya", "si", "no", "o", "u", "este", "esta", "estos", "estas", "ese", "esa",
        "eso", "hay", "ser", "esta", "estan", "tiene", "tienen", "puede", "pueden", "todo", "toda",
        "sobre", "entre", "desde", "hasta", "cada", "aqui", "alli", "tambien", "solo", "asi",
    }
)

_SYNONYMS: dict[str, tuple[str, ...]] = {
    "software": ("sistema", "aplicacion", "optifactory", "plataforma", "herramienta", "app"),
    "sistema": ("software", "optifactory", "plataforma", "aplicacion"),
    "app": ("software", "sistema", "optifactory", "aplicacion"),
    "modulo": ("modulos", "pantalla", "seccion", "menu", "pestana"),
    "modulos": ("modulo", "pantallas", "secciones", "menu"),
    "empresa": ("negocio", "fabrica", "planta", "industria", "cables", "caso"),
    "negocio": ("empresa", "fabrica", "planta", "comercial", "cables"),
    "optimizar": ("optimizacion", "optimizado", "solver", "highs", "pyomo", "milp"),
    "optimizacion": ("optimizar", "solver", "highs", "pyomo", "milp"),
    "variables": ("variable", "incognitas", "x_pt", "y_pt", "i_pt", "q_pnt", "r_mt", "o_mt"),
    "pdf": ("reporte", "reportes", "exportar", "excel", "xlsx", "informe"),
    "reporte": ("reportes", "pdf", "exportar", "xlsx", "informe"),
    "login": ("autenticacion", "jwt", "usuarios", "roles", "admin", "viewer", "seguridad"),
    "roles": ("rol", "permisos", "admin", "viewer", "login", "usuarios", "seguridad"),
    "excel": ("xlsx", "dataset", "etl", "hojas", "tablas", "archivo"),
    "mantenimiento": ("predictivo", "preventivo", "correctivo", "durabilidad", "weibull", "smed", "falla"),
    "inventario": ("stock", "stockout", "overstock", "forecast", "pronostico", "holt", "almacenamiento"),
    "simulador": ("3d", "gantt", "bobinas", "flow", "escena", "maqueta", "eventos"),
    "estocastico": ("incertidumbre", "escenarios", "evpi", "vss", "monte", "carlo", "wald", "savage", "bayes"),
    "tecnologias": ("arquitectura", "stack", "backend", "frontend", "nextjs", "fastapi", "postgres", "docker"),
    "arquitectura": ("tecnologias", "stack", "backend", "frontend", "uml", "docker", "celery", "redis"),
}


def _norm(text: str) -> str:
    stripped = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in stripped if unicodedata.category(ch) != "Mn")


def _tokenize(text: str, *, expand_synonyms: bool = False) -> list[str]:
    normed = _norm(text)
    raw_tokens = re.findall(r"[a-z0-9_]+", normed)
    tokens: list[str] = []
    for tok in raw_tokens:
        if len(tok) < 2 or tok in _STOPWORDS:
            continue
        tokens.append(tok)
        if expand_synonyms and tok in _SYNONYMS:
            tokens.extend(_SYNONYMS[tok])
    return tokens


# ── Layer 1: Curated full-software knowledge corpus (available locally AND in Docker/VPS) ──
_STATIC_SOFTWARE_CHUNKS: tuple[RagChunk, ...] = (
    RagChunk(
        chunk_id="sw-overview",
        source="Software · Visión General",
        title="Qué es OptiFactory y qué problema resuelve",
        text=(
            "OptiFactory es una plataforma web industrial y académica de Investigación Operativa 1 diseñada para "
            "planificar, optimizar y simular la producción de una fábrica manufacturera de cables eléctricos. "
            "Integra ingesta ETL de libros Excel (23 tablas de dominio), optimización matemática exacta MILP con "
            "Pyomo + HiGHS, análisis económico y comercial, comparativa Antes vs. Ahora para sustentar valor "
            "comercial, programación estocástica en 6 escenarios, mantenimiento predictivo/preventivo/correctivo "
            "con durabilidad Weibull, control de inventarios con forecast y stockout/overstock, asistente What-If, "
            "simulador 3D de eventos discretos y exportación de reportes PDF y Excel."
        ),
    ),
    RagChunk(
        chunk_id="sw-architecture",
        source="Software · Arquitectura y Stack",
        title="Arquitectura técnica, tecnologías y despliegue Docker/VPS",
        text=(
            "Arquitectura full-stack desacoplada: Frontend en Next.js 16 (App Router, React 19, TypeScript, "
            "estética Liquid Glass, Recharts para gráficas y Three.js / React Three Fiber para el Simulador 3D); "
            "Backend en FastAPI (Python 3.12+, SQLAlchemy, Pydantic) con solver MILP Pyomo + HiGHS, cola asíncrona "
            "Celery + Redis y base de datos PostgreSQL 16 (o SQLite en modo local). Despliegue listo para Docker "
            "Compose y Coolify/VPS con 5 servicios: db, redis, api, worker y web, más PWA (sw.js v2 network-first)."
        ),
    ),
    RagChunk(
        chunk_id="sw-auth-roles",
        source="Software · Seguridad y Roles",
        title="Autenticación JWT, usuarios y permisos (Administrador vs. Solo consulta)",
        text=(
            "OptiFactory usa autenticación JWT (access token de 8 h y refresh token de 30 días) con contraseñas "
            "hasheadas. Existen dos roles: Administrador (admin) puede subir y activar Excels en ETL, cambiar "
            "unidades y API key de Gemini en Configuración, ejecutar corridas MILP y crear experimentos What-If; "
            "Solo consulta (viewer) puede explorar todos los módulos, gráficas, simulador 3D, reportes y consultar "
            "a Kusky sin alterar los datos del servidor."
        ),
    ),
    RagChunk(
        chunk_id="sw-modules-map",
        source="Software · Mapa de Módulos",
        title="Lista completa de todos los módulos de OptiFactory",
        text=(
            "OptiFactory organiza el flujo en 14 pantallas: Configuración (unidades y clave Gemini), "
            "00 Contexto de la fábrica (caso y UML), 00 Cómo se calcula el plan (modelo IO-1), "
            "01 Carga y revisión de datos (ETL), 02 Productos y maquinaria, 03 Demanda y ventas, "
            "04 Costos y rentabilidad, 05 Optimización de producción (MILP HiGHS), "
            "05B Antes vs. Ahora y Estocástico, 06 Planificación de maquinaria y mantenimiento, "
            "07 Inventarios y forecast, 08 Asistente What-If, 09 Simulador 3D de fábrica y "
            "10 Resultados y reportes PDF/XLSX."
        ),
        category="overview",
    ),
    RagChunk(
        chunk_id="sw-mod-settings",
        source="Módulo Configuración",
        title="Configuración: unidades del proyecto y API de Gemini para Kusky",
        text=(
            "El módulo Configuración permite al administrador definir las unidades interpretadas del proyecto "
            "(moneda fija USD, unidad de tiempo/capacidad y unidad de cantidad de producto) y configurar la "
            "API key de Gemini y modelo (gemini-2.5-flash, gemini-2.5-pro, gemini-2.0-flash) para activar "
            "Kusky con Gemini + RAG, incluyendo botón de prueba de conexión."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-00-context",
        source="Módulo 00 · Contexto",
        title="Módulo 00 (Contexto de la fábrica): caso de estudio y diagramas UML",
        text=(
            "La vista 'Contexto de la fábrica' (Módulo 00) presenta el caso real de fabricación de cables "
            "eléctricos, el problema operativo Antes vs. Ahora y 3 diagramas UML interactivos en SVG "
            "(Diagrama de Clases, Diagrama de Secuencia y Diagrama de Casos de Uso / Arquitectura)."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-00-model",
        source="Módulo 00 · Modelo Matemático",
        title="Módulo 00 (Cómo se calcula el plan): formulación matemática IO-1",
        text=(
            "La vista 'Cómo se calcula el plan' (Módulo 00) documenta la formulación formal de Investigación "
            "Operativa 1 ejecutada con Pyomo + HiGHS: conjuntos P, M, T, N, S, A; parámetros del Excel; "
            "6 variables de decisión (x_pt, I_pt, y_pt, q_pnt, r_mt, o_mt); función objetivo única Max Z "
            "(maximizar margen operativo cumpliendo 100 % de contratos); 7 grupos de restricciones numeradas "
            "(1)-(7), extensión estocástica de 2 etapas (EVPI/VSS) y puente causal A->B->C->D."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-01-etl",
        source="Módulo 01 · ETL",
        title="Módulo 01: Carga y revisión de datos Excel (ETL de 23 tablas)",
        text=(
            "El Módulo 01 (ETL) permite subir cualquier libro .xlsx compatible con el contrato de 23 tablas "
            "(Sets, Operations, Sales y hojas opcionales Sim_*), valida tipos, duplicados, claves foráneas y calidad "
            "de datos con previsualización antes de confirmar, detecta archivos repetidos por hash SHA-256, guarda "
            "versiones históricas y permite activar cualquier versión de Excel. Al activar un nuevo Excel, todos "
            "los módulos (02 al 10) y Kusky se actualizan automáticamente a ese dataset."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-02",
        source="Módulo 02 · Catálogo",
        title="Módulo 02: Productos y maquinaria (catálogo, rutas y capacidades)",
        text=(
            "El Módulo 02 (Productos y maquinaria) muestra el catálogo técnico cargado del Excel activo: cada "
            "familia de cables con su ruta tecnológica ordenada por máquinas, tiempos unitarios a_pm, lote mínimo "
            "L_p e inventario inicial I_0, además de la ficha de cada máquina con su capacidad regular y tiempo "
            "extraordinario por periodo."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-03",
        source="Módulo 03 · Demanda y Ventas",
        title="Módulo 03: Demanda y ventas por mercado, periodo y escenario",
        text=(
            "El Módulo 03 (Demanda y ventas) analiza la demanda mensual contractual obligatoria frente a la "
            "demanda opcional en mercados no contractuales, filtrable por producto, mercado y escenario, "
            "mostrando las probabilidades normalizadas de los 6 escenarios y los términos de descuento/flexibilidad "
            "de cada contrato."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-04",
        source="Módulo 04 · Costos y Rentabilidad",
        title="Módulo 04: Costos y rentabilidad (estructura económica y márgenes)",
        text=(
            "El Módulo 04 (Costos y rentabilidad) desglosa la estructura económica antes de optimizar: costos "
            "variables unitarios de producción c_p, tarifas horarias regulares de máquina g_m y recargos de "
            "tiempo extra delta_m, tarifa de almacenamiento h, precios netos tras descuentos contractuales "
            "(como QF 10 %) y márgenes unitarios estimados por cable."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-05",
        source="Módulo 05 · Optimización MILP",
        title="Módulo 05: Optimización de producción con Pyomo + HiGHS",
        text=(
            "El Módulo 05 resuelve el modelo MILP con HiGHS eligiendo escenario, contrato, flexibilidad, activación "
            "de lote mínimo L_p (y multiplicador), estrategia de mantenimiento (correctivo/preventivo/predictivo) "
            "y tiempo/costo de cambio (setup). Mantiene un único objetivo académico: maximizar margen operativo "
            "cumpliendo 100 % de contratos. Incluye además el botón 'Referencia solo contratos' que fija q_pnt = 0 "
            "para mostrar el caso equivalente de minimización de costos con ingreso fijo."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-05b",
        source="Módulo 05B · Antes vs. Ahora y Estocástico",
        title="Módulo 05B: Puente comercial Antes vs. Ahora (A->B->C->D) y Decisión Estocástica",
        text=(
            "El Módulo 05B demuestra el retorno comercial de OptiFactory en 4 etapas causales: A (Antes: práctica "
            "reactiva con paradas correctivas 12 % y cambio lento 14,400 u.), B (+ MILP HiGHS), C (+ Mantenimiento "
            "predictivo bajando paradas a 1.5 %) y D (Ahora: + SMED reduciendo cambio a 7,200 u.). En su segunda "
            "pestaña resuelve Programación Estocástica de 2 etapas sobre los 6 escenarios calculando WS, RP, EEV, "
            "EVPI = WS - RP >= 0 y VSS = RP - EEV >= 0, matriz de 6 criterios clásicos de IO (Bayes, Laplace, Wald "
            "Maximin, Maximax, Hurwicz alpha y Savage Minimax Regret) y simulación Monte Carlo con VaR P5 y CVaR 5 %."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-06",
        source="Módulo 06 · Maquinaria y Mantenimiento",
        title="Módulo 06: Planificación de maquinaria, mantenimiento, durabilidad y SMED",
        text=(
            "El Módulo 06 muestra la carga regular y extraordinaria de las máquinas por periodo y ofrece un panel "
            "de Mantenimiento, Durabilidad y Cambio de Formato: compara estrategia Correctiva (sin plan, 12 % "
            "paradas), Preventiva (4.5 % paradas) y Predictiva CBM (1.5 % paradas), estima durabilidad restante y "
            "confiabilidad Weibull (MTBF/MTTR), cuantifica 8 variables de riesgo operativo e incluye el bloque "
            "'Impacto validado con el MILP' que re-ejecuta HiGHS para medir el beneficio económico real en USD."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-07",
        source="Módulo 07 · Inventarios y Forecast",
        title="Módulo 07: Control de inventarios, Forecast (Holt/SES/SMA) y Stockout vs. Overstock",
        text=(
            "El Módulo 07 rastrea inventario inicial, producción, ventas contractuales/opcionales y stock final "
            "mensual. Incluye pronóstico comparativo de demanda (Holt doble suavizamiento, SES, SMA y Demanda "
            "Esperada Ponderada) evaluado con MAE, RMSE, MAPE y Bias proyectando P13-P15 con banda al 90 %. "
            "Cuantifica dos deficiencias críticas: Stockout (unidades opcionales no atendidas y su costo de "
            "oportunidad en margen perdido) y Overstock (exceso sobre cobertura objetivo, capital inmovilizado y "
            "costo de almacenamiento adicional)."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-08",
        source="Módulo 08 · Asistente y What-If",
        title="Módulo 08: Asistente de escenarios y análisis de sensibilidad What-If",
        text=(
            "El Módulo 08 permite formular preguntas sobre una corrida optimizada con evidencia verificable y "
            "lanzar experimentos de sensibilidad What-If multiplicando capacidades de máquina, demanda, precios "
            "o costos entre 0 % y 300 %, recalculando HiGHS para comparar el nuevo margen y utilización contra la "
            "corrida base."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-09",
        source="Módulo 09 · Simulador 3D",
        title="Módulo 09: Simulador 3D Flow-Shop de eventos discretos y Gantt en vivo",
        text=(
            "El Módulo 09 visualiza la planta en 3D (Three.js / React Three Fiber) con layout Flow-Shop paralelo "
            "ordenado alrededor de un transportador central (Entrada -> Despacho), bobinas 3D por producto, "
            "etiquetas WebGL nativas (sprites sin errores de DOM), 3 vistas de cámara (Isométrica, Planta 2D y "
            "Enfocar máquina), 4 estados en tiempo real (Libre verde, Ocupada ámbar, Cambio SMED violeta, Parada "
            "roja), diagrama de Gantt SVG en vivo, emparejamiento automático cuando el Excel no trae hojas Sim_* "
            "y comparativa lado a lado Antes vs. Ahora usando los mismos supuestos del MILP."
        ),
    ),
    RagChunk(
        chunk_id="sw-mod-10",
        source="Módulo 10 · Reportes",
        title="Módulo 10: Historial de ejecuciones y exportación de reportes Excel y PDF",
        text=(
            "El Módulo 10 lista todas las ejecuciones MILP guardadas, permite comparar escenarios lado a lado "
            "(margen, costos, servicio opcional y utilización pico) y descargar reportes ejecutivos completos en "
            "formato Excel (.xlsx con hojas de resumen, producción, inventario y maquinaria) y PDF listo para "
            "presentación gerencial o defensa universitaria."
        ),
    ),
    RagChunk(
        chunk_id="sw-kusky",
        source="Software · Kusky IA",
        title="Cómo funciona Kusky (RAG sobre todo el software + API de Gemini + Excel en vivo)",
        text=(
            "Kusky es el asistente flotante de OptiFactory impulsado por un motor RAG (Retrieval-Augmented "
            "Generation) con recuperación BM25 que indexa toda la arquitectura del software, los 14 módulos, los "
            "servicios del backend y los datos en vivo del Excel activo y última corrida MILP. Se conecta a la API "
            "de Gemini (gemini-2.5-flash por defecto) configurando GEMINI_API_KEY en el módulo Configuración o en "
            ".env / Coolify, con respaldo automático en OpenRouter o motor RAG local."
        ),
    ),
)


def _extract_python_summary(path: Path) -> RagChunk | None:
    try:
        src = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return None
    if not src.strip():
        return None
    doc_match = re.match(r'\s*(?:"""([\s\S]*?)"""|\'\'\'([\s\S]*?)\'\'\')', src)
    doc = (doc_match.group(1) or doc_match.group(2) or "").strip() if doc_match else ""
    routes = re.findall(r'@router\.(get|post|put|delete|patch)\(\s*["\']([^"\']+)["\']', src)
    funcs = re.findall(r"^def\s+([a-zA-Z][a-zA-Z0-9_]*)\(", src, flags=re.MULTILINE)
    public_funcs = [f for f in funcs if not f.startswith("_")][:12]

    parts: list[str] = []
    if doc:
        parts.append(doc[:360])
    if routes:
        parts.append("Endpoints API: " + ", ".join(f"{m.upper()} {p}" for m, p in routes[:14]))
    if public_funcs:
        parts.append("Funciones principales: " + ", ".join(public_funcs))
    if not parts:
        return None
    return RagChunk(
        chunk_id=f"code-{path.stem}",
        source=f"Código · {path.parent.name}/{path.name}",
        title=f"Servicio/API {path.stem.replace('_', ' ')}",
        text=" | ".join(parts),
        category="code",
    )


def _extract_markdown_chunks(path: Path, max_chunks: int = 8) -> list[RagChunk]:
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return []
    if not content.strip():
        return []
    sections = re.split(r"\n(?=#{1,3}\s+)", content)
    chunks: list[RagChunk] = []
    for idx, sec in enumerate(sections[:max_chunks]):
        cleaned = re.sub(r"\s+", " ", sec).strip()
        if len(cleaned) < 60:
            continue
        heading_match = re.match(r"#{1,3}\s+(.{3,90})", sec.strip())
        title = heading_match.group(1).strip() if heading_match else path.stem
        chunks.append(
            RagChunk(
                chunk_id=f"doc-{path.stem}-{idx}",
                source=f"Doc · {path.name}",
                title=title,
                text=cleaned[:650],
                category="doc",
            )
        )
    return chunks


@lru_cache(maxsize=1)
def get_static_and_codebase_chunks() -> tuple[RagChunk, ...]:
    """Build and cache software knowledge chunks from embedded docs + backend/repo files."""
    chunks: list[RagChunk] = list(_STATIC_SOFTWARE_CHUNKS)
    app_dir = Path(__file__).resolve().parents[1]  # apps/backend/app

    for subdir in ("api/v1", "services"):
        target = app_dir / subdir
        if target.is_dir():
            for py_file in sorted(target.glob("*.py")):
                if py_file.name.startswith("__"):
                    continue
                chunk = _extract_python_summary(py_file)
                if chunk is not None:
                    chunks.append(chunk)

    # Optional monorepo root docs when running outside minimal Docker backend image
    repo_root = app_dir.parents[2] if len(app_dir.parents) >= 3 else app_dir.parent
    for md_name in ("README.md", "AGENT_CONTEXT_FABRICA_CABLES_IO.md", "docs/README.md"):
        md_path = repo_root / md_name
        if md_path.is_file():
            chunks.extend(_extract_markdown_chunks(md_path, max_chunks=6))

    return tuple(chunks)


def build_live_chunks(ctx: dict[str, Any]) -> list[RagChunk]:
    """Turn the active Excel dataset + latest MILP run into searchable RAG chunks."""
    ds = ctx["dataset"]
    cnt = ctx["counts"]
    run = ctx["run"]
    chunks: list[RagChunk] = []

    prod_list = ", ".join(ctx["products"][:15])
    mach_list = ", ".join(ctx["machines"][:18])
    sc_txt = ", ".join(f"Esc.{s['scenario']} ({s['prob_pct']}% · contr={s['contract_demand']:.0f} · opc={s['optional_demand']:.0f})" for s in ctx["scenarios"])
    chunks.append(
        RagChunk(
            chunk_id="live-dataset",
            source=f"Excel activo · {ds['filename']}",
            title=f"Resumen en vivo del dataset {ds['filename']} (v{ds['version']})",
            text=(
                f"Dataset activo {ds['filename']} versión {ds['version']}: {cnt['products']} productos ({prod_list}), "
                f"{cnt['machines']} máquinas ({mach_list}), {cnt['periods']} periodos, {cnt['markets']} mercados opcionales, "
                f"{cnt['scenarios']} escenarios ({sc_txt}), tarifa de almacenamiento holding_cost h = {ctx['holding_cost']} USD/u."
            ),
            category="live",
        )
    )

    if run:
        s = run["summary"]
        top_m = ", ".join(
            f"Máq.{m['machine_code']} (pico {m['peak_utilization_pct']}%, prom {m['avg_utilization_pct']}%, extra {m['overtime_used']:.0f})"
            for m in run["ranked_machines"][:5]
        )
        chunks.append(
            RagChunk(
                chunk_id="live-run",
                source=f"MILP Activo · Esc.{run['scenario']}",
                title=f"Resultados optimizados del Escenario {run['scenario']} ({run['contract_code']})",
                text=(
                    f"Corrida MILP activa para {ds['filename']}: Escenario {run['scenario']}, contrato {run['contract_code']} "
                    f"(flexibilidad {run['flexibility_pct']}%). Margen operativo óptimo Z* = ${run['objective_value']:,.2f}, "
                    f"ingresos ${float(s.get('total_revenue', 0)):,.2f}, costos ${float(s.get('total_cost', 0)):,.2f}, "
                    f"producción total {float(s.get('total_production', 0)):,.0f} u., servicio opcional "
                    f"{float(s.get('non_contract_service_rate_pct', 0)):,.2f}%, stockout opcional "
                    f"{float(s.get('unmet_optional_demand', 0)):,.0f} u. (costo oportunidad ${float(s.get('stockout_opportunity_cost', 0)):,.2f}), "
                    f"overstock {float(s.get('overstock_units', 0)):,.0f} u., pico de utilización "
                    f"{float(s.get('max_machine_utilization_pct', 0)):,.2f}%. Máquinas críticas: {top_m}."
                ),
                category="live",
            )
        )

    for p in ctx["products"]:
        pd_info = ctx["product_details"].get(p, {})
        route = ctx["product_routes"].get(p, [])
        route_str = " -> ".join(f"{r['machine']} ({r['time']}/u)" for r in route) if route else "sin ruta"
        plan_extra = ""
        if run:
            plan_extra = (
                f" Plan activo: producción {run['production_by_product'].get(p, 0):,.0f} u., "
                f"inventario final {run['final_inventory_by_product'].get(p, 0):,.0f} u."
            )
        chunks.append(
            RagChunk(
                chunk_id=f"live-prod-{p}",
                source=f"Excel · Producto {p}",
                title=f"Producto cable {p} en {ds['filename']}",
                text=(
                    f"Producto {p}: costo unitario c_p = ${pd_info.get('unit_cost', 0):,.2f}, "
                    f"lote mínimo L_p = {pd_info.get('minimum_lot', 0):,.0f} u., "
                    f"stock inicial I_0 = {pd_info.get('initial_stock', 0):,.0f} u., ruta: {route_str}.{plan_extra}"
                ),
                category="live",
            )
        )

    for m in ctx["machines"]:
        md = ctx["machine_details"].get(m, {})
        prods = ctx["machine_products"].get(m, [])
        m_plan = next((x for x in (run["ranked_machines"] if run else []) if x["machine_code"] == m), None)
        plan_extra = (
            f" Uso en plan activo: pico {m_plan['peak_utilization_pct']}%, prom {m_plan['avg_utilization_pct']}%, extra {m_plan['overtime_used']:,.0f}."
            if m_plan
            else ""
        )
        chunks.append(
            RagChunk(
                chunk_id=f"live-mach-{m}",
                source=f"Excel · Máquina {m}",
                title=f"Máquina {m} en {ds['filename']}",
                text=(
                    f"Máquina {m}: capacidad regular {md.get('regular_capacity', 0):,.0f}, "
                    f"extra {md.get('overtime_capacity', 0):,.0f}, tarifa regular ${md.get('regular_cost_rate', 0):,.4f}, "
                    f"recargo extra {md.get('overtime_surcharge', 0)*100:.1f}%, productos: {', '.join(prods) or 'ninguno'}.{plan_extra}"
                ),
                category="live",
            )
        )

    return chunks


def retrieve_rag_chunks(
    question: str,
    ctx: dict[str, Any] | None = None,
    *,
    top_k: int = 6,
) -> tuple[list[dict[str, Any]], int]:
    """Score all software + codebase + live Excel chunks with BM25 and return top_k."""
    corpus: list[RagChunk] = list(get_static_and_codebase_chunks())
    if ctx is not None:
        corpus.extend(build_live_chunks(ctx))

    total_chunks = len(corpus)
    query_tokens = _tokenize(question, expand_synonyms=True)
    if not query_tokens or not corpus:
        return [], total_chunks

    doc_tokens: list[tuple[Counter[str], Counter[str], int]] = []
    df: Counter[str] = Counter()
    total_len = 0
    for ch in corpus:
        t_toks = _tokenize(ch.title)
        b_toks = _tokenize(ch.text + " " + ch.source)
        all_toks = t_toks + b_toks
        total_len += len(all_toks)
        t_cnt = Counter(t_toks)
        b_cnt = Counter(b_toks)
        doc_tokens.append((t_cnt, b_cnt, len(all_toks)))
        for uniq in set(all_toks):
            df[uniq] += 1

    avgdl = max(1.0, total_len / total_chunks)
    k1 = 1.5
    b = 0.75
    unique_query = list(dict.fromkeys(query_tokens))

    scored: list[tuple[float, RagChunk]] = []
    for ch, (t_cnt, b_cnt, dl) in zip(corpus, doc_tokens):
        score = 0.0
        for term in unique_query:
            n_q = df.get(term, 0)
            if n_q == 0:
                continue
            idf = math.log(1.0 + (total_chunks - n_q + 0.5) / (n_q + 0.5))
            tf = b_cnt.get(term, 0) + 2.5 * t_cnt.get(term, 0)
            if tf <= 0:
                continue
            score += idf * ((tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * dl / avgdl)))
        if score > 0:
            # Slight preference for curated software docs & live data over raw code summaries
            if ch.category == "software":
                score *= 1.15
            elif ch.category == "live":
                score *= 1.10
            scored.append((score, ch))

    scored.sort(key=lambda item: -item[0])
    top = [
        {
            "id": ch.chunk_id,
            "source": ch.source,
            "title": ch.title,
            "text": ch.text,
            "category": ch.category,
            "score": round(sc, 3),
        }
        for sc, ch in scored[:top_k]
    ]
    return top, total_chunks
