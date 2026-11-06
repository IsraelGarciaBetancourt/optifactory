# Contexto maestro para el agente de desarrollo

## Sistema de optimización de producción y simulación 3D — Fábrica de cables eléctricos

> **Estado:** especificación inicial para construir un prototipo académico funcional.  
> **Fecha:** 26 de octubre de 2026.  
> **Archivo de datos de entrada:** `Data_Short.xlsx` (debe estar disponible para el agente).  
> **Stack acordado:** **Next.js + React + TypeScript**, **FastAPI (Python)**, **PostgreSQL**, **Redis + Celery**.  
> **Ejecución local:** no se utilizará Docker por decisión del proyecto; cada servicio se ejecutará directamente en el equipo del desarrollador.  
> **Objetivo:** trabajo final del curso de **Investigación Operativa**.

---

## 1. Contexto y propósito

Construiremos un **sistema web de apoyo a decisiones para una fábrica académica de cables eléctricos**, que integre:

1. **ETL:** importar, validar, transformar y almacenar la información del Excel.
2. **Análisis operativo y económico:** consultar productos, máquinas, demanda, costos, precios, inventarios y restricciones.
3. **Optimización:** recomendar un plan de producción, uso de maquinaria, ventas e inventarios para los 12 periodos del caso.
4. **Simulación de escenarios:** probar cambios en demanda, costos, capacidad regular/extraordinaria y condiciones comerciales.
5. **Simulación visual 3D:** representar una planta virtual, el recorrido de los lotes y el estado de las máquinas **a partir de un cronograma generado por nuestro modelo**.
6. **Ejecución desacoplada:** cálculos pesados en trabajadores Celery usando Redis como cola, de modo que el usuario **pueda cambiar de página, seguir utilizando el sistema, recargar y volver después a consultar los resultados**.

**La prioridad académica es Investigación Operativa.** El 3D explica los resultados del optimizador; no reemplaza los cálculos ni debe ser solo una animación decorativa.

### Alcance honesto

- Este es un **caso académico publicado** que modela un fabricante de cables eléctricos; **no es una base contable auditada de una empresa comercial identificada**.
- Los ahorros y beneficios serán **resultados calculados dentro del modelo**, no ahorros reales demostrados en una planta existente.
- La información representa **periodos mensuales agregados**, no eventos reales minuto a minuto.
- El Excel **no incluye** recetas de materias primas, cantidades de cobre/plástico, planos físicos, posiciones reales de máquinas, consumo detallado de insumos ni registros de fallas. **No inventar esos datos ni presentarlos como originales.**
- Puede mostrarse el ingreso de un lote/material simbólico en el 3D, siempre rotulado como **representación ilustrativa**.

### Fuente y atribución

- Autor: **Daniel Filipe Pereira**.
- Dataset: **Flow-shop manufacturer marketing-operations data — small instance**.
- Mendeley Data: https://data.mendeley.com/datasets/ggfv832bgs/1
- DOI: https://doi.org/10.17632/ggfv832bgs.1
- Publicación: **23 de enero de 2023**.
- Licencia: **CC BY 4.0** (mantener autoría y enlace en el módulo «Acerca de los datos»).

La publicación explica que la instancia integra datos agregados comerciales y productivos de una familia de cables, incluyendo demanda contractual y no contractual, capacidad, tiempos de procesamiento, costos y precios.

---

## 2. Dataset recibido y verificado

El archivo `Data_Short.xlsx` contiene **tres hojas**, cada una con **varias tablas independientes dispuestas horizontalmente**. **No importar cada hoja como una sola tabla de base de datos.**

**Entidades principales:**

| Entidad | Cantidad |
|---|---:|
| Productos | 5 (`A`, `B`, `C`, `D`, `E`) |
| Máquinas | 14 |
| Etapas numeradas | 13 |
| Periodos | 12 |
| Mercados | 2 (`M1`, `M2`) |
| Cliente contractual | 1 (`C1`) |
| Escenarios de demanda | 6 |
| Relaciones producto–etapa–orden | 32 |
| Relaciones producto–máquina | 32 |

### 2.1. Hoja `Sets`

| Bloque del Excel | Registros | Uso |
|---|---:|---|
| Productos | 5 | Catálogo de cables |
| Mercados | 2 | Destinos comerciales |
| Clientes | 1 | Cliente contractual |
| Número de periodos | 1 valor: `12` | Horizonte de planificación |
| Producto–mercado | 8 | Productos vendidos por mercado |
| Cliente–mercado | 1 | Mercado del cliente |
| Producto–cliente | 5 | Productos asociados al cliente |
| Máquinas | 14 | Equipos productivos |
| Etapas | 13 | Identificadores de etapas |
| Producto–etapa–orden | 32 | Secuencia lógica de fabricación |
| Producto–máquina | 32 | Compatibilidad / participación de equipos |
| Contrato–flexibilidad | 5 | Opciones de flexibilidad `QF` |
| Escenario–probabilidad | 6 | Pesos de escenarios |

**Validación relevante:** el archivo registra probabilidades `0.17` para los seis escenarios; la suma es `1.02`, aparentemente por redondeo. Guardar los valores originales y **normalizarlos para los cálculos probabilísticos**, registrando esta decisión.

Las rutas por producto que aparecen en el archivo son:

- **A:** etapas `1 → 2 → 5 → 7 → 11 → 13`.
- **B:** etapas `1 → 2 → 5 → 7 → 11 → 13`.
- **C:** etapas `1 → 2 → 5 → 7 → 11 → 13`.
- **D:** etapas `1 → 2 → 3 → 5 → 6 → 7 → 10 → 11 → 13`.
- **E:** etapas `1 → 2 → 5 → 7 → 11`.

**Advertencia:** las relaciones `producto–etapa–orden` y `producto–máquina` aparecen en bloques distintos; **no asumir que cada número de etapa identifica automáticamente una máquina determinada** sin verificar la correspondencia en el modelo original.

### 2.2. Hoja `Operations`

| Bloque / columnas principales | Registros | Uso |
|---|---:|---|
| `Machine`, `Period`, `Regular time`, `Overtime` | 168 | Capacidad mensual regular y extraordinaria |
| `Product`, `Machine`, `Production time` | 32 | Tiempo de proceso producto–máquina |
| `Machine`, `Cost`, `Incremental cost` | 14 | Costos asociados a máquinas y capacidad adicional |
| `Product`, `Minimum lot size`, `Cost`, `Initial_end_stock` | 5 | Costos de producto, lotes mínimos, stock inicial |
| `Holding cost` | 1 | Parámetro de almacenamiento |

**Importante:** algunas unidades físicas y monetarias no están explícitas en los encabezados. Conservar cifras originales y, antes de calcular o mostrar métricas, verificar el significado/unidad de `Production time`, `Regular time`, `Cost`, `Incremental cost` y `Holding cost` con la fuente académica. **No etiquetar automáticamente como segundos, dólares, soles o costo por hora.** Evitar doble conteo entre costos por producto y costos de máquina.

### 2.3. Hoja `Sales`

| Bloque / columnas principales | Registros | Uso |
|---|---:|---|
| `Product`, `Market`, `Period`, `Sales price` | 96 | Precios de venta por producto, mercado y periodo |
| `Product`, `Market`, `Period`, `Scenario`, `Demand` | 576 | Demanda no contractual por escenario |
| `Product`, `Customer`, `Period`, `Forecast`, `Market`, `Base Sales Price` | 60 | Pronósticos y precio base del cliente |
| `Product`, `Customer`, `Period`, `Scenario`, `Demand`, `Market` | 360 | Demanda contractual por escenario |
| `Contract`, `Customer`, `Flexibility`, `Discount` | 5 | Flexibilidad y descuentos contractuales |

**No confundir demanda por escenario con ventas históricas realizadas.** Los escenarios son entradas para planificación; **no hay un registro histórico de cuánto produjo realmente la planta**.

---

## 3. Funcionalidades / módulos del sistema

| ID | Módulo | Capacidades requeridas | Prioridad |
|---|---|---|---|
| M01 | **ETL y calidad de datos** | Importar Excel, separar bloques, validar, mostrar errores, registrar importaciones | **P0** |
| M02 | **Productos, etapas y máquinas** | Catálogos, relaciones, tiempos de proceso, capacidad por periodo | **P0** |
| M03 | **Demanda, ventas y contratos** | Precios, mercados, cliente, escenarios, descuentos | **P0** |
| M04 | **Costos y rentabilidad modelada** | Desglose de costos/ingresos; análisis comparativo sin confundirlo con utilidad neta | **P0** |
| M05 | **Optimización de producción** | Cantidad a producir por producto/periodo, uso de capacidad, ventas, lotes mínimos | **P0** |
| M06 | **Planificación de maquinaria** | Carga por equipo, horas regulares/extraordinarias, cuellos de botella | **P0/P1** |
| M07 | **Inventario** | Stock inicial, producción, ventas, stock final y costos de mantener inventario | **P0** |
| M08 | **Simulación de escenarios** | Duplicar un escenario, modificar supuestos, recalcular, comparar versiones | **P0** |
| M09 | **Simulador de fábrica 3D** | Máquinas, lotes, estados, recorrido y reproducción de un cronograma modelado | **P1** |
| M10 | **Dashboard y reportes** | Indicadores, tablas, gráficos, comparaciones y exportación | **P0/P1** |
| M11 | **Centro de tareas** | Trabajos en cola, en proceso, finalizados y fallidos; progreso; reintento | **P0** |

**P0 = versión mínima demostrable. P1 = ampliación tras validar el optimizador.** No construir todos los módulos visualmente antes de disponer de un modelo correcto.

### Vistas recomendadas (Next.js)

- `/dashboard`: vista general, indicadores y trabajos recientes.
- `/datos/importar`: importar Excel y consultar reporte de calidad.
- `/datos/productos`, `/datos/maquinas`, `/datos/demanda`, `/datos/costos`: exploración de datos.
- `/escenarios`: crear, clonar, editar y seleccionar escenario base.
- `/optimizacion`: configurar objetivos/parámetros y lanzar cálculo.
- `/resultados/[runId]`: ver plan, costos, limitaciones y comparativas.
- `/simulador/[runId]`: representación 3D de resultados de un plan.
- `/tareas`: trabajos del usuario, estado, errores y accesos a resultados.
- `/acerca`: fuentes, autor, licencia, decisiones de modelado y limitaciones.

---

## 4. Arquitectura acordada

| Capa | Tecnología | Responsabilidad |
|---|---|---|
| Frontend | **Next.js + React + TypeScript** | Páginas, filtros, gráficos, formularios y simulador 3D |
| UI | Tailwind CSS + shadcn/ui | Componentes reutilizables y diseño responsivo |
| Comunicación con API | TanStack Query + `fetch` | Consultas, caché, revalidación y sondeo de estado |
| Backend | **FastAPI + Pydantic** | API REST, validaciones, reglas de negocio, envío de tareas |
| Persistencia | **PostgreSQL** | Datos importados, versiones, escenarios, trabajos y resultados |
| ORM/migraciones | SQLAlchemy 2 + Alembic | Acceso y control del esquema |
| ETL | Python + Polars (u otra librería apropiada para Excel) | Lectura por rangos, normalización, validación y carga |
| Cola de tareas | **Redis** | Broker de mensajes; estado transitorio si se requiere |
| Ejecutores | **Celery Worker** | Cálculos de optimización y simulaciones fuera de FastAPI |
| Optimización | Pyomo + HiGHS (o equivalente validado) | Plan de producción y recursos; modelos con variables enteras si aplican |
| Planificación detallada | OR-Tools (según necesidad) | Secuenciación de operaciones en máquinas |
| Simulación de eventos | SimPy | Construcción de eventos temporales a partir del plan calculado |
| Visualización 3D | React Three Fiber + Three.js + Drei | Representación visual de la planta virtual |
| Gráficos | Recharts | Demanda, costos, producción, capacidad, inventario |

**No usar MongoDB para este caso.** PostgreSQL es adecuado porque el origen contiene relaciones entre productos, máquinas, periodos, clientes y escenarios; también puede almacenar parámetros variables en `JSONB`.

### Esquema de componentes

```mermaid
flowchart TD
  U[Usuario - navegador] --> FE[Next.js / React]
  FE -->|REST| API[FastAPI]
  API --> PG[(PostgreSQL)]
  API -->|encola trabajos| REDIS[(Redis - broker)]
  REDIS --> WORKER[Celery worker]
  WORKER --> PG
  WORKER --> ENGINE[Optimización / simulación Python]
  ENGINE --> WORKER
  FE -->|consultar estado / resultados| API
  FE --> THREE[React Three Fiber - 3D]
```

**Procesos y servicios iniciales de ejecución (sin contenedores):**

1. `frontend` — servidor de desarrollo Next.js (`npm run dev`).
2. `api` — servidor FastAPI/Uvicorn (`uvicorn app.main:app --reload`).
3. `worker` — proceso Celery independiente, compartiendo código Python con API.
4. `postgresql` — servicio PostgreSQL instalado localmente.
5. `redis-server` — servicio Redis instalado localmente.

El `worker` debe ser un **proceso/servicio independiente**, aunque API y worker compartan repositorio y módulos Python. Mantener **monolito modular**, no microservicios innecesarios. Para desarrollo se pueden usar `brew services`, scripts del proyecto o un supervisor local; Docker no forma parte del flujo requerido.

---

## 5. Redis + Celery: requisito fundamental de experiencia de usuario

### Problema a resolver

La optimización y las simulaciones pueden consumir tiempo y CPU. **El navegador no debe quedar bloqueado** ni exigir que el usuario espere en la misma pantalla.

### Flujo obligatorio

1. El usuario configura un escenario y pulsa **«Ejecutar optimización»**.
2. FastAPI **valida parámetros**, crea registro de ejecución en PostgreSQL con estado `queued` y envía **solo IDs/argumentos pequeños** a Celery a través de Redis.
3. La API responde enseguida con `202 Accepted` y un identificador `run_id`.
4. Next.js muestra una **tarjeta de trabajo en curso** o pantalla informativa (con fases del trabajo), y permite navegar normalmente.
5. Celery ejecuta el cálculo en otro proceso, consulta los parámetros desde PostgreSQL y actualiza allí su progreso.
6. Al completar, el worker guarda **resultados duraderos** en PostgreSQL y actualiza el estado a `succeeded` o `failed`.
7. El usuario, desde cualquier pantalla o después de recargar, encuentra el estado en **«Mis tareas»**. Al completarse, aparece un enlace a **«Ver resultados»** y, si corresponde, **«Abrir simulador 3D»**.

**Redis no es donde deben vivir permanentemente los resultados.** Usarlo como cola; PostgreSQL es la fuente de verdad para estado final, parámetros, métricas y eventos.

### Estados de trabajo

`queued` → `running` → `succeeded`  
Con estados alternativos: `failed`, `cancel_requested`, `cancelled`.

Datos mínimos de cada ejecución:

- `run_id`, `scenario_id`, `dataset_id`, `task_type` (`optimization`, `simulation`, opcionalmente `etl`).
- `celery_task_id` (si se creó), `status`, `phase` (validación/optimización/guardado/simulación).
- `progress_pct` **opcional**: solo si medimos avances reales; de lo contrario usar animación indeterminada y mensajes de fase, **nunca porcentaje inventado**.
- `created_at`, `started_at`, `finished_at`.
- `error_code`, `error_message` sanitizado, `result_summary` y ruta/ID de resultados.
- `input_snapshot` o referencia a versión inmutable de parámetros, para reproducir la ejecución.

### UI / UX de tareas

- Botón de ejecutar habilitado solo con entradas válidas.
- Estado visible en encabezado o bandeja lateral: «1 optimización en ejecución».
- Página `/tareas` con historial persistente de trabajos.
- Componente de carga: spinner + nombre de fase + opción **«Seguir usando el sistema»**.
- Actualización por **polling** cada 2–3 segundos mientras el trabajo está activo; detenerlo cuando finaliza. SSE/WebSocket son mejoras posteriores, no requisitos iniciales.
- Al terminar: aviso dentro de la app y acciones «Ver resultados», «Comparar», «Ver 3D».
- Si se pierde internet, recargar debe recuperar el estado desde PostgreSQL.
- En errores, mostrar mensaje explicativo y botón **«Reintentar»**, sin filtrar trazas privadas.
- Opcional: solicitar cancelación cooperativa; **no prometer cancelación instantánea** de un solver en ejecución.

### Seguridad y fiabilidad

- No pasar Excel completos ni matrices grandes como argumentos de Celery; enviar **IDs** y recuperar insumos desde PostgreSQL.
- Asegurar **idempotencia**: una tarea reintentada no debe duplicar resultados ni modificar otros escenarios.
- Guardar salidas y marcar `succeeded` únicamente después de persistirlas correctamente (transacción).
- Manejar fallas de encolamiento y estado `queued` sin worker; detectar trabajos atascados.
- Limitar trabajos concurrentes (por ejemplo 1–2 optimizaciones inicialmente, ajustable según CPU).
- Configurar timeouts, reintentos selectivos y validaciones del solver; no reintentar automáticamente indefinidamente un modelo inviable.
- Redis privado en red interna, con autenticación y persistencia apropiadas; revisar política de memoria/evicción.
- La semántica de entrega de la cola admite reentrega; diseñar deduplicación y manejo de tareas interrumpidas.
- La API **nunca** debe ejecutar el solver pesado dentro de la solicitud HTTP.

**Documentación técnica:** https://fastapi.tiangolo.com/tutorial/background-tasks/ y https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html

---

## 6. Propuesta de organización del backend

Mantener capas separadas para que ETL, reglas, optimizador y simulador puedan probarse independientemente.

```text
repo/
├── apps/
│   ├── web/                         # Next.js, React, TypeScript
│   │   ├── app/
│   │   ├── components/
│   │   │   ├── dashboard/
│   │   │   ├── jobs/
│   │   │   └── factory-3d/
│   │   ├── lib/
│   │   └── types/
│   └── backend/                     # FastAPI + Celery + Python
│       ├── app/
│       │   ├── api/v1/
│       │   ├── core/
│       │   ├── db/
│       │   ├── models/
│       │   ├── schemas/
│       │   ├── services/
│       │   ├── etl/
│       │   ├── optimization/
│       │   ├── scheduling/
│       │   ├── simulation/
│       │   └── tasks/               # Celery tasks
│       ├── alembic/
│       └── tests/
├── scripts/                         # Arranque local de API, worker y servicios
│   ├── start-api.sh
│   ├── start-worker.sh
│   └── check-services.sh
├── docs/
│   ├── data-dictionary.md
│   ├── data-quality.md
│   ├── optimization-assumptions.md
│   └── api.md
└── README.md
```

**Nota:** esta estructura es una propuesta inicial; adaptar solo si existe una razón concreta. Priorizar legibilidad frente a arquitecturas complejas.

---

## 7. Modelo de datos propuesto en PostgreSQL

### Datos de origen y trazabilidad

- `dataset_imports`: archivo, nombre, versión, origen, fecha, conteos, hash y estado.
- `import_validation_issues`: hoja/bloque/fila, campo, regla y explicación.
- `datasets`: conjunto de datos importado y metadatos de fuente.

### Catálogos y relaciones

- `products`, `markets`, `customers`, `machines`, `stages`.
- `product_markets`, `product_customers`, `customer_markets`.
- `product_routes`: `product_id`, `stage_id`, `operation_order`.
- `product_machines`: relación de compatibilidad/participación.

### Operaciones y economía

- `machine_period_capacities`: `machine_id`, `period`, `regular_time`, `overtime`.
- `product_machine_times`: `product_id`, `machine_id`, `processing_time`.
- `machine_costs`: costos y costos incrementales.
- `product_costs`: costo por producto, lote mínimo y stock inicial (pueden separarse más adelante).
- `holding_cost_parameters`: costo de inventario.
- `sales_prices`: precio producto–mercado–periodo.
- `market_demand`: producto–mercado–periodo–escenario–demanda.
- `customer_forecasts`, `contract_demand`, `contract_terms`.
- `demand_scenario_probabilities`: valor original y valor normalizado.

### Escenarios y ejecuciones

- `scenarios`: escenario base o creado por usuario, con su versión del dataset.
- `scenario_overrides`: cambios de parámetros respecto del origen (por ejemplo `JSONB` validado y tipado en la API).
- `optimization_runs`: cola/estado, snapshot de entradas, metadatos del cálculo, errores.
- `plan_production`: producción por producto y periodo de una ejecución.
- `plan_sales`: ventas planificadas por producto, mercado y periodo.
- `plan_inventory`: inventario inicial/final por producto/periodo.
- `plan_machine_usage`: uso normal, extra y utilización por máquina/periodo.
- `run_metrics`: resumen económico y operacional con unidades y definición de cada KPI.
- `simulation_runs` y `simulation_events`: cronogramas, inicio/fin de trabajos, lotes y estados de máquinas.

**Reglas:** claves foráneas y restricciones `UNIQUE` según la clave natural de cada bloque; valores financieros con `NUMERIC`; conservar `dataset_id` en tablas importadas; no alterar la versión original al editar un escenario.

Este es el **modelo lógico inicial**, no una orden de crear decenas de tablas vacías: las migraciones deben corresponder a los módulos implementados.

---

## 8. Reglas del ETL

1. Permitir subir `Data_Short.xlsx` desde la interfaz (y disponer de un comando de importación para desarrollo).
2. Detectar exactamente las hojas `Sets`, `Operations`, `Sales` y extraer **cada bloque independientemente** según encabezados/rangos verificables.
3. Identificar claves, tipos, números de periodo, entidades y referencias cruzadas.
4. Conservar **archivo de origen y valores originales** para auditoría; cargar datos limpios en tablas normalizadas.
5. Validar, como mínimo:
   - 5 productos, 14 máquinas, 13 etapas, 12 periodos, 2 mercados, 1 cliente, 6 escenarios.
   - 168 capacidades máquina–periodo.
   - 32 tiempos producto–máquina.
   - 96 registros de precio.
   - 576 registros de demanda de mercado por escenario.
   - 60 pronósticos contractuales.
   - 360 demandas contractuales por escenario.
   - Los productos/máquinas/mercados referenciados existen.
   - No hay duplicaciones de combinaciones que deberían ser únicas.
   - Las cantidades, capacidades y tiempos no son negativas.
   - Probabilidades válidas para cálculos: guardar seis `0.17` originales y registrar normalización.
6. Mostrar reporte de importación con número de filas correctas, advertencias y errores, separado por bloque.
7. Si hay errores fatales, no dejar el dataset parcialmente activo. Usar transacción o estado de importación controlado.
8. Un archivo reimportado **no debe sobrescribir silenciosamente** la versión anterior.
9. **No inventar registros** para rellenar combinaciones producto–mercado que no existen en la fuente.

**Advertencia económica:** no inferir moneda/unidades por los encabezados. Crear archivo `docs/guias/data-dictionary.md` que documente unidades confirmadas, supuestas o desconocidas. Registrar explícitamente cualquier hipótesis necesaria.

---

## 9. Motor de optimización: alcance y validación

### Optimización inicial (P0)

Calcular un plan por **producto y mes**, sujeto a:

- Capacidad regular y extraordinaria de las máquinas.
- Tiempos de procesamiento producto–máquina registrados.
- Demanda por mercado/escenario y compromisos comerciales cuando se habiliten.
- Lotes mínimos (si se produce un producto en un periodo).
- Balance de inventario con stock inicial y almacenamiento.
- Precios, costos de producto, uso de máquinas y condiciones comerciales confirmadas.

**Objetivo económico:** mejorar la **rentabilidad modelada** (o minimizar los costos del plan con metas de venta/producción definidas). No presentar el resultado como utilidad neta contable.

### Reglas metodológicas

- Revisar significado de los costos antes de sumarlos; **evitar doble conteo**.
- Priorizar un modelo **reproducible, factible y verificable** sobre uno muy avanzado sin validación.
- Dejar explícito cuándo una restricción es **del dataset** y cuándo es una **decisión académica**.
- Mostrar estado del solver: solución óptima, factible no probada óptima, inviable, sin solución, timeout o error.
- Verificar independientemente consumos de capacidad, inventarios y límites de demanda.
- Utilizar un subconjunto reducido como prueba y contrastarlo con cálculos manuales o Excel Solver.
- La base presenta escenarios de demanda, **no un plan histórico ejecutado**. La comparación debe ser «escenario base calculado vs escenario alternativo calculado», o contra una heurística explícitamente identificada; nunca «producción real vs propuesta» sin datos reales de producción.

### Planificación detallada (P1)

Después de validar el modelo mensual:

- Construir cronogramas de lotes a nivel de operaciones a partir del plan agregado.
- Respetar orden de etapas, tiempos de proceso y capacidad de máquinas.
- Verificar o documentar la relación etapa–máquina; si no puede fundamentarse, usar asignaciones ilustrativas configurables, sin declararlas como observadas.
- Generar eventos `operation_started`, `operation_finished`, `lot_moved`, `machine_idle`, `lot_completed` para el simulador.
- Si no existen tiempos de traslados, fallas o preparaciones en la fuente, usar `0` o parámetros experimentales declarados; **no inventarlos silenciosamente**.

---

## 10. Simulador de escenarios (P0)

Crear una interfaz tipo *what-if*, con:

- **Escenario base:** una versión intacta de los parámetros del Excel.
- **Nuevo escenario:** copia del base con modificaciones aisladas.
- Cambios posibles: demanda seleccionada, probabilidad de escenarios, precios, costos, capacidad regular, horas extraordinarias, stock inicial, lotes mínimos y descuentos contractuales, cuando el modelo lo soporte.
- Acciones: «Guardar escenario», «Optimizar», «Ver resultados», «Comparar».
- Comparador de hasta dos o tres escenarios, con métricas: producción, ventas, inventario, rentabilidad modelada, carga de máquinas, horas extras y demanda atendida.
- Historial de ejecuciones; **cada resultado debe apuntar a su versión exacta de parámetros**.
- Para incertidumbre, comenzar comparando los seis escenarios de demanda publicados. Monte Carlo opcional en P1 y solo con supuestos probabilísticos documentados.

---

## 11. Simulador 3D (P1): diseño funcional

**Tecnología:** React Three Fiber / Three.js dentro de una vista cliente de Next.js. SimPy, si se necesita, genera eventos en backend; el frontend **reproduce**, no decide la optimización.

### Elementos 3D

- Planta **esquemática**, con máquinas identificadas por su código real del Excel.
- Lotes de los productos A–E identificados con colores/etiquetas.
- Rutas visuales entre máquinas/etapas basadas en el cronograma generado.
- Estados: `idle`, `processing`, `waiting`, `finished` y opcionalmente `unavailable` cuando el escenario lo declare.
- Panel lateral al seleccionar una máquina: código, productos asociados, carga calculada, operaciones planificadas, uso de capacidad.
- Línea de tiempo con controles: reproducir, pausar, reiniciar, avanzar, velocidad `1×`, `10×`, `100×`.
- Indicadores sincronizados: lotes procesados, máquinas ocupadas, órdenes pendientes, cuellos de botella.

### Límites del 3D

- **No simular consumo físico exacto de cobre, resinas o energía** sin una lista de materiales o parámetros adicionales verificables.
- La entrada de materia prima puede ser una **animación conceptual de un lote**, sin cantidades de materias primas atribuidas a la fuente.
- La ubicación de las máquinas será una **disposición ficticia educativa**, no un plano real.
- Los tiempos exactos de inicio/fin son **resultado de programación/simulación**, no tiempos históricos observados.
- Comenzar con geometría simple y animación funcional; mejorar calidad visual después de que los eventos estén bien calculados.

---

## 12. Diseño preliminar de API

| Método y ruta | Propósito |
|---|---|
| `POST /api/v1/datasets/import` | Importar y validar el Excel |
| `GET /api/v1/datasets` | Listar versiones importadas |
| `GET /api/v1/datasets/{id}/quality` | Ver errores/advertencias |
| `GET /api/v1/products` | Productos |
| `GET /api/v1/machines` | Máquinas, tiempos y capacidades |
| `GET /api/v1/demand` | Demanda filtrada por periodo/escenario |
| `GET /api/v1/costs` | Costos y precios, con sus unidades/metadatos |
| `POST /api/v1/scenarios` | Crear/clonar escenario |
| `GET /api/v1/scenarios` | Listar escenarios |
| `PATCH /api/v1/scenarios/{id}` | Modificar supuestos de un escenario |
| `POST /api/v1/optimization-runs` | Crear trabajo; devolver `202` + `run_id` |
| `GET /api/v1/jobs/{run_id}` | Estado/progreso/fase/errores |
| `GET /api/v1/optimization-runs/{run_id}/results` | Plan y métricas calculadas |
| `POST /api/v1/simulation-runs` | Solicitar simulación a partir de un plan |
| `GET /api/v1/simulation-runs/{id}/events` | Eventos cronológicos para 3D |
| `GET /api/v1/jobs` | Listado de tareas |

**Formato JSON consistente** de estados y errores; respuestas paginadas en listados; endpoint de salud `/health` (API) y chequeos de Redis/PostgreSQL para despliegue. Validación exhaustiva de DTOs con Pydantic.

### Contrato mínimo de creación de una optimización

**Solicitud** (ejemplo conceptual):

```json
{ "scenario_id": "<uuid>", "model": "production_planning_v1" }
```

**Respuesta HTTP 202:**

```json
{ "run_id": "<uuid>", "status": "queued", "status_url": "/api/v1/jobs/<uuid>" }
```

**Consulta posterior de estado:**

```json
{
  "run_id": "<uuid>",
  "status": "running",
  "phase": "solving",
  "progress_pct": null,
  "message": "Resolviendo plan de producción"
}
```

El frontend no debe asumir que `202` significa que la optimización concluyó.

---

## 13. Despliegue y configuración

### Entorno local sin Docker

El entorno de desarrollo se ejecuta directamente en el sistema operativo. PostgreSQL y Redis se instalan como servicios locales (por ejemplo, con Homebrew en macOS); FastAPI, Celery y Next.js se ejecutan desde sus respectivos entornos de desarrollo.

Variables de entorno propuestas (sin valores secretos):

```dotenv
# Backend y worker
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/cable_io
CELERY_BROKER_URL=redis://localhost:6379/0
# Opcional para estado transitorio de Celery; estado duradero en PostgreSQL
CELERY_RESULT_BACKEND=redis://localhost:6379/1

# Frontend
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1

# Aplicación
APP_ENV=development
CORS_ORIGINS=http://localhost:3000
```

- Usar secretos reales **solo en `.env` privado** o gestor de secretos, nunca en commits.
- Todos los servicios se conectan mediante `localhost` y puertos locales configurables; no usar nombres de servicio de Docker.
- Mantener PostgreSQL y Redis enlazados a la interfaz local durante el desarrollo; no exponerlos públicamente.
- Configurar backups de PostgreSQL, integridad de migraciones y persistencia del servicio Redis.
- En desarrollo local puede usarse Redis sin contraseña enlazado a `localhost`; en un entorno compartido configurar autenticación y persistencia adecuada (AOF según el nivel de tolerancia a pérdida de mensajes). No confiar en Redis como archivo histórico de resultados.
- Añadir un script de comprobación de salud para PostgreSQL, Redis y API; al iniciar recuperar o marcar ejecuciones huérfanas según reglas conocidas.
- Registrar logs de API y worker con identificador `run_id`; no incluir contraseñas ni datasets completos en logs.
- Si el trabajo final es una demostración académica con pocos usuarios, bastan límites modestos de concurrencia y recursos.
- En macOS, el script local puede usar el pool `solo` de Celery para evitar problemas del modelo `prefork`; la concurrencia inicial recomendada es `1`.

**No agregar Docker, microservicios, Kafka, MongoDB ni Kubernetes salvo que surja una necesidad real y sea aprobado explícitamente.**

---

## 14. Orden de construcción para el agente

### Fase 0 — Preparación

- Crear monorepo, scripts de arranque local, variables de entorno de ejemplo, `.gitignore`, README y migraciones.
- Levantar Next.js, FastAPI, PostgreSQL, Redis y Celery directamente en el equipo, con comprobaciones de salud.
- Hacer prueba mínima de trabajo Celery lanzado desde FastAPI y consultable desde Next.js.

### Fase 1 — ETL y datos (**entregable prioritario**)

- Leer `Data_Short.xlsx`, separar bloques y normalizarlos.
- Aplicar migraciones de catálogos y datos de operaciones/ventas.
- Crear interfaz de importación con resumen y advertencias.
- Escribir diccionario de datos y pruebas de integridad.

### Fase 2 — Análisis y escenarios

- Construir pantallas de productos, máquinas, capacidades, demanda, precios y costos.
- Crear escenario base inmutable y editor de nuevos escenarios.
- Agregar KPIs descriptivos, distinguiéndolos de resultados optimizados.

### Fase 3 — Optimización + tareas asíncronas (**núcleo de IO**)

- Implementar y validar un primer modelo de planificación mensual.
- Exponer API para ejecutar, consultar y guardar planes.
- Ejecutar el cálculo en worker Celery; mostrar estado en `/tareas`.
- Validar solución, restricciones y costos; agregar comparación de escenarios.

### Fase 4 — Cronograma y simulación

- Construir cronograma de operaciones verificable a partir de resultados.
- Registrar eventos con tiempos simulados y máquinas/lotes referenciados.
- Implementar una planta 3D simple, con reproducción y selección de máquinas.

### Fase 5 — Calidad y demostración

- Pruebas automáticas y de integración; datos de referencia reproducibles.
- Evaluar escenarios y producir resultados exportables.
- Documentar limitaciones, fuentes, modelo, flujo de tareas y pasos para la demo.

**Entrega incremental:** cada fase debe ser utilizable antes de avanzar. Si falta tiempo, priorizar **ETL + optimización + Redis/Celery + resultados**; el 3D puede empezar como recorrido esquemático de pocas máquinas.

---

## 15. Criterios de aceptación del proyecto

El agente debe considerar el prototipo demostrable **solo cuando**:

- [ ] Se puede levantar con instrucciones reproducibles y variables de entorno documentadas.
- [ ] Se importa `Data_Short.xlsx` sin convertir las tres hojas en tres tablas gigantes con columnas vacías.
- [ ] El ETL reconoce cantidades de registros descritas arriba y reporta desviaciones.
- [ ] El dataset original queda identificado, atribuido y separado de escenarios editados.
- [ ] Se muestran correctamente productos, máquinas, capacidades, demanda, costos y precios.
- [ ] Existe un plan optimizado calculado con un solver real, no cifras aleatorias ni hardcodeadas.
- [ ] El plan satisface restricciones verificadas; los resultados informan estado del solver y supuestos.
- [ ] El usuario puede iniciar una optimización, **salir de la página**, trabajar en otra sección, volver y consultar el estado.
- [ ] La página de tareas muestra `queued`, `running`, `succeeded` y `failed` de forma persistente incluso al recargar.
- [ ] Los resultados se almacenan en PostgreSQL y no se pierden cuando Redis limpia su caché.
- [ ] El sistema compara al menos el escenario base con otro escenario modificado.
- [ ] La simulación 3D (P1) reproduce eventos generados a partir de un plan, sin presentarlos como operaciones históricas reales.
- [ ] Los indicadores de costos distinguen parámetros originales, supuestos y resultados calculados.
- [ ] Hay documentación mínima del modelo, su validación, las fuentes de datos y los límites del sistema.

---

## 16. Instrucciones explícitas para el agente que construirá el sistema

1. **Trata este documento como contexto de negocio/arquitectura**, no como código preexistente.
2. **Inspecciona el archivo Excel original antes de generar migraciones o formular el modelo**. Los encabezados se repiten y cada hoja agrupa varios bloques.
3. Construye **primero** un ETL fiable y un diccionario de datos; después el optimizador; luego el 3D.
4. No inventes consumos de materias primas, máquinas reales, coordenadas de planta ni costos no publicados. Cualquier ampliación debe estar rotulada como **supuesto académico configurable**.
5. No mezcles datasets de otras publicaciones con `Data_Short.xlsx` sin demostrar equivalencias de productos y máquinas.
6. Mantén el código modular y probado. Separar las clases/funciones del solver del framework FastAPI.
7. Usa **Redis + Celery** para los cálculos largos; Postgres para resultados duraderos y trazabilidad.
8. No afirmes ahorros reales: presenta **comparaciones modeladas y reproducibles**.
9. Explica decisiones de modelado y ambigüedades en `docs/guias/optimization-assumptions.md`, en vez de ocultarlas.
10. **Empieza por la Fase 0 y Fase 1** y deja un entorno funcional con datos importados antes de añadir complejidad.

### Referencias de implementación

- Dataset oficial: https://data.mendeley.com/datasets/ggfv832bgs/1
- FastAPI: https://fastapi.tiangolo.com/
- FastAPI y tareas pesadas: https://fastapi.tiangolo.com/tutorial/background-tasks/
- Celery y Redis: https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html
- PostgreSQL: https://www.postgresql.org/docs/
- SQLAlchemy: https://docs.sqlalchemy.org/
- Pyomo: https://pyomo.readthedocs.io/
- OR-Tools: https://developers.google.com/optimization
- SimPy: https://simpy.readthedocs.io/
- React Three Fiber: https://r3f.docs.pmnd.rs/

---

**Resumen ejecutivo:** desarrollar un monolito modular **Next.js + FastAPI + PostgreSQL**, con **Redis + Celery** para ejecutar cálculos de Investigación Operativa y simulación en segundo plano. El proyecto parte de un dataset académico abierto sobre una fábrica de cables (5 productos, 14 máquinas, 12 meses, costos, precios, capacidades y escenarios). La aplicación importa y valida los datos, optimiza planes de producción, compara escenarios y, posteriormente, reproduce una fábrica virtual 3D vinculada a los resultados calculados. La trazabilidad de los datos y la honestidad sobre las hipótesis son requisitos del trabajo final.
