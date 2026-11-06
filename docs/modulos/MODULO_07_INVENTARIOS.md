# Módulo 07 — Inventarios

## 1. Estado

El módulo está implementado y disponible desde **Inventarios**. Consume una
ejecución exitosa del Módulo 05 y presenta el balance de inventario por
producto y periodo, junto con el costo de almacenamiento incorporado en la
función objetivo.

No se agregó una migración. El resultado necesario ya está persistido en
`optimization_product_plans`, y el stock inicial y la tasa de almacenamiento
proceden de las tablas normalizadas del dataset activo.

## 2. Propósito

El módulo permite responder:

- ¿con cuánto inventario inicia cada producto?;
- ¿cuánto se produce y cuánto queda disponible en cada periodo?;
- ¿cuánto sale para cubrir demanda contractual y ventas no contractuales?;
- ¿cuánto inventario queda al cierre de cada periodo?;
- ¿en qué periodo se alcanza el mayor inventario?;
- ¿cuánto cuesta mantener los remanentes planificados?;
- ¿el balance matemático reconcilia sin diferencias?;

El módulo no vuelve a optimizar. Explica el inventario de una solución ya
calculada y permite cambiar entre ejecuciones exitosas guardadas.

## 3. Balance implementado

Para cada producto `p` y periodo `t`:

```text
inventario_inicial[p,t] + producción[p,t]
= demanda_contractual[p,t]
+ ventas_no_contractuales[p,t]
+ inventario_final[p,t]
```

El inventario inicial de un periodo se obtiene así:

```text
primer periodo:  stock inicial importado desde Operations
demás periodos: inventario final del periodo anterior
```

También se calculan:

```text
disponible      = inventario inicial + producción
salida total    = demanda contractual + ventas no contractuales
desviación      = disponible - salida total - inventario final
costo inventario = inventario final × tasa de almacenamiento
```

La desviación debe ser cero o muy cercana a cero por precisión numérica.

## 4. Interpretación de estados

| Estado | Significado |
|---|---|
| `carried` | queda inventario planificado al cierre del periodo |
| `zero` | el periodo termina sin remanente |
| `imbalance` | la desviación absoluta supera `0.0001` y debe revisarse |

Un cierre en cero **no significa automáticamente un faltante**. En el modelo:

- toda la demanda contractual se cumple obligatoriamente;
- las ventas no contractuales son solo las cantidades aceptadas por el
  optimizador;
- no existen pedidos pendientes o `backorders`;
- no existe una regla de stock de seguridad;
- no se exige inventario terminal mínimo.

Como mantener inventario tiene costo, es razonable que la solución termine el
horizonte con inventario cero cuando ya atendió todas las salidas decididas.

## 5. Fuente de datos

| Tabla | Uso |
|---|---|
| `optimization_runs` | Ejecución, escenario, contrato, objetivo y solver |
| `optimization_product_plans` | Producción, demanda, ventas, inventario final y costo |
| `product_lot_costs` | Inventario inicial por producto |
| `holding_costs` | Tasa de almacenamiento del dataset |

La pantalla abre la ejecución exitosa más reciente del dataset activo y
permite elegir entre las últimas 25. Una ejecución solicitada debe pertenecer
al dataset activo y tener estado `succeeded`.

## 6. API

| Método | Endpoint | Uso |
|---|---|---|
| `GET` | `/api/v1/inventory/overview` | Abre el último plan exitoso |
| `GET` | `/api/v1/inventory/overview?run_id={uuid}` | Abre una ejecución específica |

La respuesta contiene:

- dataset y corrida seleccionada;
- lista de corridas disponibles;
- supuestos y limitaciones;
- resumen del horizonte;
- resumen por periodo;
- resumen por producto;
- balance detallado producto–periodo.

## 7. Interfaz

La pantalla incluye:

- selector de ejecución optimizada;
- inventario final, pico de inventario, costo de almacenamiento y máxima
  desviación del balance;
- gráfico del horizonte con producción, demanda contractual, ventas no
  contractuales e inventario final;
- reconciliación acumulada de entradas y salidas;
- tarjetas de producto con inventario final, pico y costo;
- evolución detallada del producto seleccionado;
- tabla con inventario inicial, producción, disponible, salidas, inventario
  final, costo y estado;
- auditoría completa filtrable por periodo.

## 8. Validación con PostgreSQL local

Se comprobó el módulo con la corrida guardada del escenario 4, contrato `QF`
y flexibilidad `0.10`:

| Indicador | Resultado |
|---|---:|
| Productos | 5 |
| Periodos | 12 |
| Inventario inicial | 48,953.00 |
| Producción total | 626,577.00 |
| Demanda contractual atendida | 175,865.00 |
| Ventas no contractuales atendidas | 499,665.00 |
| Salida total | 675,530.00 |
| Inventario final del horizonte | 0.00 |
| Inventario máximo agregado | 62,352.26 en periodo 2 |
| Producto-periodos con remanente | 32 |
| Producto-periodos con cierre en cero | 28 |
| Costo de almacenamiento | USD 2,210.64 |
| Tasa fuente | 0.008333 |
| Máxima desviación del balance | 0.00 |

La reconciliación del horizonte es exacta:

```text
48,953 inventario inicial
+ 626,577 producción
= 675,530 salidas
+ 0 inventario final
```

Los cinco productos terminan el periodo 12 en cero. Esto es consistente con
la ausencia de stock terminal obligatorio y con el costo positivo de mantener
inventario; no representa demanda contractual incumplida.

## 9. Alcance y limitaciones

El archivo no contiene:

- capacidad máxima del almacén;
- dimensiones, volumen o peso por producto;
- ubicaciones físicas o posiciones de almacenamiento;
- stock de seguridad;
- caducidad o deterioro;
- tiempos de recepción y despacho;
- pedidos pendientes;
- movimientos históricos reales.

Por esas ausencias el módulo no muestra porcentaje de ocupación del almacén ni
afirma que un inventario cero sea un quiebre de stock. Los valores son
resultados de planificación del escenario, no movimientos físicos observados.

La moneda se presenta como USD por decisión del proyecto. El dataset original
no declara la moneda y no se realiza conversión.

## 10. Pruebas

Se agregó `test_inventory.py`, que verifica:

- stock inicial y arrastre entre periodos;
- entradas, salidas e inventario final;
- costo acumulado de almacenamiento;
- picos y cierres en cero;
- desviación del balance;
- validación del esquema de respuesta;
- rechazo de ejecuciones no disponibles.

## 11. Archivos principales

| Capa | Archivo |
|---|---|
| Servicio | `apps/backend/app/services/inventory.py` |
| Esquemas API | `apps/backend/app/schemas/inventory.py` |
| Endpoint | `apps/backend/app/api/v1/inventory.py` |
| Pruebas | `apps/backend/tests/test_inventory.py` |
| Interfaz | `apps/web/app/components/InventoryModule.tsx` |
| Tipos frontend | `apps/web/app/lib/inventory-types.ts` |
| Estilos | `apps/web/app/globals.css` |

## 12. Siguiente módulo

El siguiente módulo es el **Módulo 08 — Simulador de escenarios**. Permitirá
modificar supuestos controlados, ejecutar nuevas optimizaciones y comparar sus
resultados con una corrida base sin alterar el dataset original.
