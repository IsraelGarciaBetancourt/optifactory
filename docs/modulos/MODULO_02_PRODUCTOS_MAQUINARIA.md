# Módulo 02 — Productos y maquinaria

## 1. Estado

El módulo está implementado y disponible desde la opción **Productos y
maquinaria** de la navegación principal. Consume exclusivamente las tablas
normalizadas del dataset activo en PostgreSQL; no vuelve a leer el Excel ni
mezcla versiones de datasets.

El archivo de referencia actual es `docs/Data_de_Prueba/Data_Short.xlsx`.

## 2. Propósito

Este módulo permite inspeccionar los recursos productivos antes de construir
el modelo de optimización. Responde cuatro preguntas:

1. ¿Qué productos contiene el dataset?
2. ¿Qué secuencia de etapas sigue cada producto?
3. ¿Qué máquinas están asociadas a cada producto y cuál es su tiempo de
   procesamiento registrado?
4. ¿Qué capacidad regular y extraordinaria tiene cada máquina por periodo?

La información sirve como entrada verificable para los módulos posteriores de
costos, optimización, planificación de maquinaria e inventarios.

## 3. Funcionalidades de la interfaz

### Resumen general

La cabecera muestra el nombre, versión y fecha del dataset activo. Los
indicadores presentan:

- número de productos;
- número de máquinas;
- número de etapas;
- número de periodos;
- cantidad de relaciones de ruta, compatibilidades y registros de capacidad.

### Productos y rutas

- búsqueda por código de producto;
- selección de un producto del catálogo;
- ruta ordenada de etapas;
- máquinas asociadas al producto;
- tiempo de procesamiento producto–máquina;
- cuando el dataset contiene hojas de simulación, asignación propuesta por etapa,
  tiempos de traslado, datos de lotes y consumos de material;
- identificación explícita de unidades no confirmadas.

### Máquinas

- búsqueda y selección por código de máquina;
- productos que puede procesar cada equipo;
- tiempo registrado para cada combinación producto–máquina;
- asignaciones propuestas de etapas y posición visual importada, cuando están disponibles;
- capacidad regular y extraordinaria de cada periodo;
- totales de capacidad para el horizonte completo.

### Capacidad por periodo

- filtro por cualquiera de los periodos del dataset;
- tabla comparativa de todas las máquinas;
- suma regular, extraordinaria y combinada;
- barra visual de composición de capacidad.

La capacidad mostrada es disponibilidad declarada. No representa utilización
real, carga asignada ni el resultado de una optimización.

## 4. API

### `GET /api/v1/production-resources/overview`

Devuelve una vista agrupada del dataset activo con:

- identificación y versión del dataset;
- indicadores generales;
- catálogo de periodos y etapas;
- productos con rutas y máquinas asociadas;
- máquinas con productos, tiempos y capacidades mensuales;
- datos de simulación validados de la versión activa, cuando se importaron.

Si no hay un dataset activo, responde con `404` y un mensaje funcional. El
endpoint es de solo lectura.

## 5. Tablas utilizadas

| Tabla PostgreSQL | Uso en el módulo |
|---|---|
| `datasets` | Identifica la versión activa |
| `dataset_imports` | Recupera el nombre del archivo de origen |
| `products` | Catálogo de productos |
| `machines` | Catálogo de máquinas |
| `stages` | Catálogo de etapas |
| `periods` | Horizonte de planificación |
| `product_stages` | Ruta y orden de etapas por producto |
| `product_machines` | Compatibilidad producto–máquina |
| `operation_times` | Tiempo de procesamiento por combinación |
| `machine_capacities` | Capacidad regular y extraordinaria por periodo |
| `dataset_records` | Configuración de simulación validada, si el Excel la incluye |

Todas las consultas se filtran por el mismo `dataset_id` activo.

## 6. Reglas de interpretación

- Una etapa no se considera automáticamente equivalente a una máquina.
- El orden original procede de `product_stages` y su `sequence_order`; las
  asignaciones etapa–máquina pueden proceder de `Sim_Rutas` y se presentan como
  propuestas, con su procedencia, hasta que se validen con la fábrica.
- La compatibilidad se obtiene de `product_machines`.
- El tiempo de procesamiento se enlaza por `dataset_id`, producto y máquina.
- No se inventan unidades para tiempos o capacidades.
- Los totales son sumas descriptivas de los valores fuente, no resultados
  económicos ni optimizados.
- Los códigos con componentes numéricos usan orden natural; por ejemplo,
  `M2` aparece antes de `M10`.

El estado de las unidades está documentado en
[`data-dictionary.md`](../guias/data-dictionary.md).

## 7. Componentes implementados

Backend:

- `apps/backend/app/api/v1/production_resources.py`;
- `apps/backend/app/services/production_resources.py`;
- `apps/backend/app/schemas/production_resources.py`;
- `apps/backend/tests/test_production_resources.py`.

Frontend:

- `apps/web/app/components/ProductsMachineryModule.tsx`;
- `apps/web/app/lib/production-resources-types.ts`;
- integración en `apps/web/app/page.tsx`;
- estilos responsivos en `apps/web/app/globals.css`.

## 8. Verificación

Se ejecutaron las siguientes comprobaciones:

```bash
cd apps/backend
PYTHONPATH=. ../../.venv/bin/pytest -q

cd apps/web
npm run build
```

Resultado de la implementación:

- 7 pruebas backend aprobadas;
- compilación y validación TypeScript de Next.js aprobadas;
- prueba del servicio con agrupación de rutas, orden natural de máquinas,
  capacidades y ausencia de dataset activo.

La comprobación posterior contra PostgreSQL confirmó el `Data_Short.xlsx`
activo con 5 productos, 14 máquinas, 13 etapas, 12 periodos, 32 relaciones de
ruta, 32 compatibilidades, 32 tiempos de proceso y 168 registros de capacidad.

## 9. Fuera de alcance

Este módulo todavía no:

- asigna carga a las máquinas;
- calcula utilización o cuellos de botella;
- optimiza producción;
- genera inventarios, ventas o rentabilidad;
- crea cronogramas de operaciones;
- alimenta una animación 3D.

Esas capacidades dependen de los módulos posteriores y deben usar estas
relaciones como datos de entrada validados.
