# Módulo 03 — Demanda y ventas

## 1. Estado

El módulo está implementado y disponible desde **Demanda y ventas** en la
navegación principal. Trabaja únicamente con el dataset activo almacenado en
PostgreSQL y no modifica los valores importados.

La implementación fue validada contra `Data_Short.xlsx`, versión
`cable_dataset_v1`.

## 2. Propósito

El módulo reúne los parámetros comerciales que necesitará el optimizador para
determinar qué demanda puede atenderse, en qué mercado, bajo qué escenario y
con qué precio de referencia.

Permite distinguir claramente entre:

- demanda no contractual por escenario;
- precios del mercado no contractual;
- pronóstico base del cliente contractual;
- demanda contractual por escenario;
- precio contractual base;
- flexibilidad y descuento del contrato.

Estos datos son entradas de planificación. No representan producción ni ventas
históricas realizadas.

## 3. Regla de negocio acordada para la optimización

La fábrica debe cumplir obligatoriamente la demanda contractual. El cliente
contractual recibe el producto y cualquier reventa posterior queda fuera del
alcance del sistema.

La demanda no contractual representa una oportunidad de mercado. Se puede
atender únicamente cuando exista capacidad disponible y la operación sea
rentable según los costos y precios modelados.

El Módulo 05 deberá aplicar esta prioridad:

1. satisfacer la demanda contractual comprometida;
2. respetar producción, inventario, tiempos, capacidades y lotes mínimos;
3. utilizar la capacidad restante para atender demanda no contractual cuando
   mejore la rentabilidad modelada.

En forma simplificada:

```text
Ventas contractuales = demanda contractual comprometida
Ventas no contractuales <= demanda no contractual disponible
```

Esta regla no significa que la hoja `Sales` contenga ventas históricas. Sus
valores siguen siendo escenarios, pronósticos y parámetros comerciales para
calcular un plan futuro o alternativo.

## 4. Funcionalidades

### Resumen comercial

La cabecera identifica el dataset activo. Los indicadores presentan:

- número de mercados;
- número de clientes;
- número de escenarios y periodos;
- cantidad de precios y pronósticos;
- total de registros de demanda contractual y no contractual.

### Mercado no contractual

Incluye filtros por producto, mercado y escenario. Para la combinación elegida
muestra:

- demanda de cada periodo;
- precio de venta registrado por periodo;
- demanda total del horizonte;
- precio promedio descriptivo;
- gráfico combinado de demanda y precio;
- tabla con los valores exactos.

El precio promedio no se presenta como ingreso ni margen. El cálculo económico
corresponde al Módulo 04.

### Demanda contractual

Incluye filtros por cliente, producto y escenario. Presenta:

- pronóstico contractual base;
- demanda del escenario seleccionado;
- precio base del contrato;
- mercado asociado;
- totales del horizonte;
- gráfico comparativo y tabla detallada.

Pronóstico y demanda se conservan como conceptos diferentes.

### Escenarios y condiciones

La tercera vista muestra:

- probabilidad original de cada escenario;
- probabilidad normalizada usada en cálculos;
- suma de probabilidades originales y normalizadas;
- flexibilidad y descuento por contrato;
- productos y clientes asociados a cada mercado.

En `Data_Short.xlsx`, los seis valores originales son `0.17` y suman `1.02`.
El ETL conserva esos valores y almacena `0.1666666666666667` como probabilidad
normalizada. Debido a la precisión decimal, la suma almacenada es
`1.0000000000000002`; la interfaz la presenta como `1.0000`.

## 5. API

### `GET /api/v1/commercial-data/overview`

Devuelve una vista de solo lectura compuesta por:

- identificación del dataset activo;
- resumen de conteos;
- productos, mercados, clientes y periodos;
- escenarios y probabilidades;
- relaciones producto–mercado y cliente–mercado;
- precios y demandas no contractuales;
- pronósticos y demandas contractuales;
- condiciones de flexibilidad y descuento.

Si no existe un dataset activo, responde `404` con un mensaje funcional.

## 6. Tablas utilizadas

| Tabla PostgreSQL | Uso |
|---|---|
| `datasets` | Selección de la versión activa |
| `dataset_imports` | Nombre y trazabilidad del archivo |
| `products` | Catálogo de productos |
| `markets` | Catálogo de mercados |
| `customers` | Catálogo de clientes |
| `periods` | Horizonte de planificación |
| `scenarios` | Probabilidades originales y normalizadas |
| `product_markets` | Productos disponibles por mercado |
| `customer_markets` | Mercado asociado a cada cliente |
| `non_contract_prices` | Precios del mercado no contractual |
| `non_contract_demands` | Demanda no contractual por escenario |
| `contract_forecasts` | Pronóstico y precio base contractual |
| `contract_demands` | Demanda contractual por escenario |
| `contract_discounts` | Flexibilidad y descuento contractual |

Todas las consultas usan el mismo `dataset_id` activo.

## 7. Conteos comprobados

La consulta real a PostgreSQL devolvió:

| Entidad | Registros |
|---|---:|
| Productos | 5 |
| Mercados | 2 |
| Clientes | 1 |
| Escenarios | 6 |
| Periodos | 12 |
| Precios no contractuales | 96 |
| Demandas no contractuales | 576 |
| Pronósticos contractuales | 60 |
| Demandas contractuales | 360 |
| Condiciones contractuales | 5 |

## 8. Reglas de interpretación

- La demanda de un escenario no es una venta histórica.
- El pronóstico contractual no se reemplaza por la demanda del escenario.
- Los precios se muestran en USD por decisión del proyecto, dejando visible
  que la fuente original no confirma la moneda.
- No se calcula rentabilidad, ingreso esperado ni demanda atendida en este
  módulo.
- Las probabilidades originales se preservan aunque no sumen exactamente uno.
- Para cálculos probabilísticos posteriores se usarán las probabilidades
  normalizadas.
- Los filtros respetan las combinaciones producto–mercado y
  producto–cliente presentes en las tablas normalizadas.

Las unidades y su estado están descritas en
[`data-dictionary.md`](../guias/data-dictionary.md).

## 9. Componentes implementados

Backend:

- `apps/backend/app/api/v1/commercial_data.py`;
- `apps/backend/app/services/commercial_data.py`;
- `apps/backend/app/services/datasets.py`;
- `apps/backend/app/schemas/commercial_data.py`;
- `apps/backend/tests/test_commercial_data.py`.

Frontend:

- `apps/web/app/components/DemandSalesModule.tsx`;
- `apps/web/app/lib/commercial-data-types.ts`;
- integración del módulo en `apps/web/app/page.tsx`;
- estado disponible en `apps/web/app/lib/modules.ts`;
- estilos y adaptación móvil en `apps/web/app/globals.css`.

## 10. Verificación

Se ejecutaron:

```bash
cd apps/backend
PYTHONPATH=. ../../.venv/bin/pytest -q

cd apps/web
npx tsc --noEmit
npm run build
```

Resultados:

- 8 pruebas backend aprobadas;
- validación TypeScript aprobada;
- compilación de producción de Next.js aprobada;
- endpoint registrado en FastAPI;
- servicio validado contra el `Data_Short.xlsx` activo en PostgreSQL.

## 11. Fuera de alcance

El módulo no permite todavía:

- editar los datos del dataset original;
- crear escenarios alternativos;
- calcular ventas óptimas o demanda atendida;
- calcular ingresos, costos o rentabilidad;
- ejecutar el solver.

La edición y comparación de supuestos corresponderá al simulador de escenarios;
los resultados económicos se incorporarán en los módulos 04 y 05.
