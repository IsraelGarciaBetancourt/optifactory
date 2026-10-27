# Módulo 06 — Planificación de maquinaria

## 1. Estado

El módulo está implementado y disponible desde **Planificación de maquinaria**.
Consume una ejecución exitosa y persistida del Módulo 05 y convierte su plan de
producción en una lectura operativa de carga, capacidad, horas extraordinarias,
holgura y cuellos de botella por máquina y periodo.

No se agregó una migración: las tablas creadas por el Módulo 05 ya conservan el
resultado necesario. El Módulo 06 es una capa analítica reproducible sobre esos
datos y no vuelve a ejecutar el solver.

## 2. Propósito

El módulo permite responder:

- ¿cuánta carga recibe cada máquina en cada periodo?;
- ¿cuánta capacidad regular y extraordinaria se usa?;
- ¿qué capacidad queda libre?;
- ¿en qué periodos se utiliza capacidad extraordinaria?;
- ¿qué equipos se acercan a su límite y pueden ser cuellos de botella?;
- ¿qué productos generan la carga de una máquina?;
- ¿cuál es el costo de maquinaria incluido en la solución elegida?

El Módulo 05 decide las cantidades óptimas. El Módulo 06 explica cómo esas
cantidades consumen la capacidad productiva.

## 3. Fuente de los resultados

La pantalla abre por defecto la ejecución exitosa más reciente del dataset
activo. También permite elegir entre las últimas 25 ejecuciones exitosas.

Solo se aceptan resultados que:

1. pertenezcan al dataset activo;
2. tengan estado `succeeded`;
3. conserven sus planes de producto y maquinaria en PostgreSQL.

Las tablas consultadas son:

| Tabla | Uso en el módulo |
|---|---|
| `optimization_runs` | Escenario, contrato, solver, objetivo y fechas |
| `optimization_machine_plans` | Capacidad y uso regular/extra por máquina-periodo |
| `optimization_product_plans` | Producción optimizada por producto-periodo |
| `operation_times` | Tiempo de proceso por producto y máquina |

Si todavía no existe una ejecución exitosa, la API indica que primero debe
ejecutarse el Módulo 05.

## 4. Cálculos

### 4.1. Carga de producto sobre máquina

Para cada producto `p`, máquina `m` y periodo `t`:

```text
carga[p,m,t] = producción_planificada[p,t] × tiempo_proceso[p,m]
```

La suma de las cargas de producto debe reconciliar con la carga persistida por
el optimizador:

```text
suma_producto(carga[p,m,t])
= uso_regular[m,t] + uso_extraordinario[m,t]
```

### 4.2. Capacidad y utilización

```text
capacidad_total = capacidad_regular + capacidad_extraordinaria
uso_total       = uso_regular + uso_extraordinario
capacidad_libre = capacidad_total - uso_total
utilización %   = uso_total / capacidad_total × 100
```

La utilización global se calcula con la razón entre la suma de todos los usos
y la suma de todas las capacidades. No es el promedio simple de porcentajes.

### 4.3. Clasificación diagnóstica

| Estado | Regla implementada |
|---|---|
| `critical` | utilización mayor o igual a 90% |
| `high` | utilización mayor o igual a 75% y menor a 90% |
| `normal` | utilización mayor a 0% y menor a 75% |
| `idle` | carga igual a 0 |

Los umbrales de 75% y 90% son una decisión visual del proyecto para priorizar
la revisión. No proceden de `Data_Short.xlsx` y no modifican la optimización.

## 5. API

| Método | Endpoint | Uso |
|---|---|---|
| `GET` | `/api/v1/machinery-planning/overview` | Abre el último plan exitoso |
| `GET` | `/api/v1/machinery-planning/overview?run_id={uuid}` | Abre una ejecución específica |

La respuesta contiene:

- dataset y ejecución seleccionada;
- ejecuciones disponibles;
- supuestos y umbrales visibles;
- resumen global;
- detalle por máquina-periodo;
- resumen por máquina;
- contribución de cada producto a la carga de cada máquina-periodo.

## 6. Interfaz

La pantalla incluye:

- selector de ejecución optimizada;
- indicadores de utilización global, uso extraordinario, periodos críticos y
  costo de maquinaria;
- gráfico apilado de uso regular, uso extraordinario y capacidad libre por
  máquina para el periodo elegido;
- listado de las diez mayores utilizaciones;
- tabla de capacidad, uso, holgura y estado por máquina-periodo;
- selector y curva de utilización de una máquina a través del horizonte;
- desglose de productos que generan carga, con carga calculada y participación.

Al seleccionar un cuello de botella o una máquina en la tabla, el detalle del
equipo se actualiza sin recalcular la optimización.

## 7. Validación con PostgreSQL local

La implementación se comprobó contra la corrida guardada del escenario 4 con
contrato `QF` y flexibilidad `0.10`:

| Indicador | Resultado observado |
|---|---:|
| Máquinas | 14 |
| Periodos | 12 |
| Registros máquina-periodo | 168 |
| Utilización global | 24.29% |
| Utilización máxima | 98.22% |
| Máquina-periodos críticos | 3 |
| Máquina-periodos con carga alta | 2 |
| Máquina-periodos con uso extraordinario | 14 |
| Máquina-periodos sin carga | 38 |
| Costo total de maquinaria | USD 570,124.34 |

Los tres puntos críticos observados fueron:

| Máquina | Periodo | Utilización |
|---|---:|---:|
| `338` | 2 | 98.22% |
| `316` | 2 | 98.06% |
| `316` | 1 | 94.00% |

Se validaron 250 contribuciones producto–máquina–periodo. La mayor diferencia
entre la suma recalculada de cargas y el uso persistido fue
`0.00000013608`, atribuible a precisión decimal del solver.

## 8. Pruebas

Se agregó `test_machinery_planning.py`, que verifica:

- selección de una ejecución exitosa del dataset activo;
- totales de uso y capacidad libre;
- detección de carga crítica, extraordinaria e inactiva;
- cálculo de carga producto–máquina y su participación;
- validación del esquema de respuesta;
- rechazo de una ejecución inexistente o no disponible.

## 9. Alcance y limitaciones

Este módulo realiza **planificación agregada por periodo**. No es un programa
detallado de planta y no calcula:

- turno, fecha u hora de ejecución;
- orden exacto de lotes dentro de un periodo;
- tiempos de inicio y fin;
- cambios de formato, preparación o limpieza;
- operadores o calendarios laborales;
- fallas, mantenimiento o paradas no incluidas en el archivo;
- asignación alternativa entre máquinas equivalentes.

Los tiempos y capacidades conservan la escala numérica del origen. La unidad
física no está confirmada, por lo que la interfaz no los denomina horas,
minutos ni segundos. Una secuenciación detallada requeriría datos adicionales
y un modelo posterior, por ejemplo CP-SAT u otro modelo de scheduling.

## 10. Archivos principales

| Capa | Archivo |
|---|---|
| Servicio | `apps/backend/app/services/machinery_planning.py` |
| Esquemas API | `apps/backend/app/schemas/machinery_planning.py` |
| Endpoint | `apps/backend/app/api/v1/machinery_planning.py` |
| Pruebas | `apps/backend/tests/test_machinery_planning.py` |
| Interfaz | `apps/web/app/components/MachineryPlanningModule.tsx` |
| Tipos frontend | `apps/web/app/lib/machinery-planning-types.ts` |
| Estilos | `apps/web/app/globals.css` |

## 11. Siguiente módulo

El siguiente módulo funcional es el **Módulo 07 — Inventarios**. Reutilizará
el balance ya resuelto por el Módulo 05 para explicar stock inicial,
producción, demanda contractual, ventas no contractuales, inventario final y
costo de almacenamiento por producto y periodo.
