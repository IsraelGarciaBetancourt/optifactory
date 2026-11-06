# Diccionario de datos

## Estado de las unidades

El Excel no declara de manera suficiente las unidades físicas o monetarias de
varios campos. El sistema conserva los valores originales y usa el siguiente
estado documental:

| Campo | Tabla normalizada | Significado funcional | Unidad | Estado |
|---|---|---|---|---|
| `product_code` | `products` | Identificador del producto | No aplica | Confirmado |
| `machine_code` | `machines` | Identificador de la máquina | No aplica | Confirmado |
| `stage` | `stages` | Identificador lógico de etapa | No aplica | Confirmado |
| `period` | `periods` | Posición dentro del horizonte de 12 periodos | Periodo agregado | Confirmado; no rotular como mes sin validar la fuente |
| `sequence_order` | `product_stages` | Orden de una etapa en la ruta del producto | Ordinal | Confirmado |
| `production_time` | `operation_times` | Tiempo de proceso para una combinación producto–máquina | Unidad física desconocida por unidad producida | Compatible con capacidad por supuesto del modelo |
| `regular_time` | `machine_capacities` | Capacidad regular disponible | Unidad física desconocida | Compatible con tiempo de proceso por supuesto del modelo |
| `overtime` | `machine_capacities` | Capacidad extraordinaria disponible | Unidad física desconocida | Compatible con tiempo de proceso por supuesto del modelo |
| `cost` | `overtime_costs` | Parámetro de costo asociado a máquina | USD por unidad fuente de capacidad utilizada | Supuesto del Módulo 05 |
| `incremental_cost` | `overtime_costs` | Recargo de capacidad extraordinaria | Proporción; `0.25` equivale a 25% | Supuesto del Módulo 05 |
| `minimum_lot_size` | `product_lot_costs` | Tamaño mínimo de lote | Cantidad desconocida | No confirmada |
| `cost` | `product_lot_costs` | Parámetro de costo por producto | USD por unidad de producto | Supuesto del proyecto para margen directo |
| `initial_end_stock` | `product_lot_costs` | Inventario inicial registrado | Cantidad desconocida | No confirmada |
| `holding_cost` | `holding_costs` | Parámetro de almacenamiento | USD por unidad inventariada y periodo | Supuesto del Módulo 05 |
| `sales_price` | `non_contract_prices` | Precio no contractual | USD por unidad de producto | Supuesto del proyecto |
| `demand` | `non_contract_demands` | Demanda por escenario | Cantidad desconocida | No confirmada |
| `forecast` | `contract_forecasts` | Pronóstico contractual | Cantidad desconocida | No confirmada |
| `base_sales_price` | `contract_forecasts` | Precio contractual base | USD por unidad de producto | Supuesto del proyecto |
| `discount` | `contract_discounts` | Descuento contractual | Proporción entre 0 y 1 | Confirmado |
| `source_probability` | `scenarios` | Probabilidad original del Excel | Proporción entre 0 y 1 | Confirmado |
| `normalized_probability` | `scenarios` | Probabilidad ajustada para sumar 1 | Proporción entre 0 y 1 | Confirmado |

## Reglas de uso

- No mostrar tiempos como horas, minutos o segundos hasta confirmar la unidad.
- Mostrar valores económicos como USD únicamente con la indicación visible de
  que es un supuesto del proyecto; el dataset original no confirma la moneda.
- No asumir que los periodos representan meses solo por su cantidad.
- No inferir una correspondencia etapa–máquina: son relaciones distintas en el
  archivo fuente.
- El Módulo 05 usa tiempos y capacidades sin convertirlos porque sus escalas
  numéricas son compatibles; esto no confirma su unidad física.
- El costo incremental de máquina se aplica como recargo relativo:
  `costo_extra = uso_extra × costo_base × (1 + incremental_cost)`.
- Toda unidad añadida en el futuro debe indicar su fuente o quedar marcada como
  supuesto académico configurable.
