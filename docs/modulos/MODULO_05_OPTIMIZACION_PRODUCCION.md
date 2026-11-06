# Módulo 05 — Optimización de producción

## 1. Estado

El módulo está implementado y disponible desde **Optimización de producción**.
Consume el dataset activo de PostgreSQL, ejecuta el cálculo fuera de la
solicitud HTTP mediante Celery y guarda tanto la ejecución como sus resultados.

La implementación fue validada con `Data_Short.xlsx` y los seis escenarios de
demanda del archivo.

## 2. Propósito

El módulo recomienda, para cada producto y periodo:

- cantidad a producir;
- demanda contractual que debe cumplirse;
- demanda no contractual que conviene aceptar;
- inventario final;
- uso de capacidad regular y extraordinaria por máquina;
- ingresos, costos y margen total modelado.

El resultado es un plan académico de decisión. No es producción histórica ni
utilidad contable comprobada.

## 3. Modelo matemático

Se implementó un modelo de **programación lineal entera mixta (MILP)** con
Pyomo y el solver HiGHS. El modelo es determinístico: cada ejecución resuelve
un escenario de demanda seleccionado.

### Variables principales

| Variable | Significado |
|---|---|
| `production[p,t]` | Producción del producto `p` en el periodo `t` |
| `inventory[p,t]` | Inventario final del producto `p` |
| `lot_active[p,t]` | Variable binaria que activa producción y lote mínimo |
| `non_contract_sales[p,m,t]` | Demanda opcional aceptada por mercado |
| `regular_used[k,t]` | Capacidad regular utilizada de la máquina `k` |
| `overtime_used[k,t]` | Capacidad extraordinaria utilizada |

### Función objetivo

```text
maximizar
  ingresos contractuales
+ ingresos no contractuales aceptados
- costo de producto producido
- costo de capacidad regular utilizada
- costo de capacidad extraordinaria utilizada
- costo de inventario final
```

La demanda contractual genera un ingreso fijo para el escenario porque debe
cumplirse completamente. La demanda no contractual es una decisión del modelo.

### Restricciones

1. **Balance de inventario**

   ```text
   inventario anterior + producción
   = demanda contractual + ventas no contractuales + inventario final
   ```

2. **Cumplimiento contractual**

   Toda la demanda contractual del escenario forma parte obligatoria del
   balance. No existe una variable que permita rechazarla.

3. **Demanda opcional**

   ```text
   0 <= venta no contractual <= demanda disponible
   ```

4. **Capacidad por máquina y periodo**

   ```text
   suma(producción × tiempo de proceso)
   = capacidad regular usada + capacidad extraordinaria usada
   ```

   Cada uso queda limitado por la capacidad constante por máquina: se toma el
  valor regular y extraordinario del primer periodo del archivo y se aplica a
  todos los periodos. Los valores originales permanecen en el dataset.

5. **Lote mínimo**

   ```text
   producción >= lote mínimo × activación binaria
   producción <= capacidad máxima posible × activación binaria
   ```

6. **No negatividad**

   Producción, ventas, inventario y uso de capacidad no pueden ser negativos.

## 4. Tratamiento económico

- Todos los importes se muestran en USD por decisión del proyecto; el dataset
  no declara moneda.
- El precio contractual efectivo se calcula como
  `precio base × (1 - descuento)`.
- La flexibilidad identifica la condición contractual seleccionada, pero no
  reduce la demanda obligatoria.
- El costo de producto se aplica a cada unidad producida.
- El costo regular de máquina se aplica al uso regular calculado.
- `incremental_cost = 0.25` se interpreta como recargo relativo del 25% sobre
  el costo de máquina cuando se usa capacidad extraordinaria.
- El costo de almacenamiento se aplica al inventario final de cada periodo.
- Tiempos y capacidades se operan en su escala numérica fuente compatible. La
  unidad física sigue sin confirmarse y no se rotula como horas o segundos.

Estas reglas están registradas también en
[`optimization-assumptions.md`](../guias/optimization-assumptions.md).

## 5. Flujo asíncrono

```text
Usuario configura escenario y contrato
                 ↓
FastAPI crea optimization_run (queued)
                 ↓
Redis entrega el ID al worker Celery
                 ↓
Worker construye y resuelve el MILP con HiGHS
                 ↓
PostgreSQL guarda plan, ventas, máquinas y resumen
                 ↓
Frontend consulta el estado y muestra el resultado
```

El API no resuelve el MILP dentro de la solicitud HTTP. Solo encola el ID de la
ejecución. Si la página se recarga, el estado y el resultado se recuperan desde
PostgreSQL.

Después de instalar o actualizar este módulo debe reiniciarse el worker Celery
para que registre la tarea `optifactory.run_production_optimization`.

## 6. Persistencia

La migración `0003_optimization_runs` incorpora:

| Tabla | Contenido |
|---|---|
| `optimization_runs` | Configuración, estado, solver, objetivo, errores y resumen |
| `optimization_product_plans` | Producción, contrato, venta opcional e inventario |
| `optimization_machine_plans` | Capacidad y utilización regular/extraordinaria |
| `optimization_market_sales` | Demanda opcional disponible y aceptada por mercado |

El `input_snapshot` conserva dataset, versión, escenario, contrato,
flexibilidad, moneda y regla de demanda para reproducibilidad.

## 7. API

| Método | Endpoint | Uso |
|---|---|---|
| `GET` | `/api/v1/production-optimization/overview` | Configuración y ejecuciones recientes |
| `POST` | `/api/v1/production-optimization/runs` | Crea y encola una optimización |
| `GET` | `/api/v1/production-optimization/runs/{run_id}` | Estado y resultados persistidos |

Ejemplo de solicitud:

```json
{
  "scenario": 1,
  "contract_code": "QF",
  "flexibility": 0.1
}
```

## 8. Interfaz

La pantalla permite:

- seleccionar escenario y condición contractual;
- iniciar una ejecución sin bloquear la navegación;
- consultar estado en cola, construcción, resolución, éxito o error;
- revisar margen, ingresos y desglose de costos;
- comparar producción, contrato, demanda opcional e inventario por periodo;
- consultar el plan producto–periodo;
- identificar las mayores utilizaciones de maquinaria;
- volver a abrir ejecuciones anteriores.

## 9. Validación con `Data_Short.xlsx`

Con la capacidad constante del primer periodo, `QF`, flexibilidad `0.10` y
  descuento `0.30`, los márgenes obtenidos son:

| Escenario | Margen modelado USD |
|---:|---:|
| 1 | 39,534.66 |
| 2 | -11,116.32 |
| 3 | 121,335.68 |
| 4 | -69,522.26 |
| 5 | 65,366.31 |
| 6 | 76,273.18 |

**Resultados históricos del modelo anterior**, que utilizaba los valores de
capacidad variables del archivo por periodo (no corresponden al modelo actual):

| Escenario | Cumplimiento contractual | Demanda opcional atendida | Máxima utilización | Margen modelado USD |
|---:|---:|---:|---:|---:|
| 1 | 100% | 78.44% | 70.56% | 39,545.28 |
| 2 | 100% | 77.50% | 100.00% | -12,652.49 |
| 3 | 100% | 74.74% | 49.81% | 121,335.68 |
| 4 | 100% | 76.29% | 98.22% | -69,607.74 |
| 5 | 100% | 80.36% | 70.00% | 65,389.53 |
| 6 | 100% | 79.95% | 80.44% | 76,217.35 |

Los escenarios 2 y 4 son óptimos pero negativos. Esto no es una contradicción:
el contrato es obligatorio y puede causar una pérdida modelada. El solver
optimiza la parte controlable y no incumple el contrato para fabricar un
resultado artificialmente positivo.

### Análisis histórico del escenario 4

Las siguientes cifras corresponden al modelo anterior con capacidad variable.
La corrida observada en la interfaz usa `QF`, flexibilidad `10%` y descuento
`30%`. Su resultado se explica así:

```text
Ingresos contractuales             USD   620,325.90
Ingresos no contractuales          USD 1,302,023.89
Total ingresos                     USD 1,922,349.79

Costo de producto                  USD 1,419,622.55
Costo de máquina regular           USD   540,651.19
Costo de horas extra              USD    29,473.16
Costo de inventario                USD     2,210.64
Total costos                       USD 1,991,957.54

Margen modelado                    USD   -69,607.74
```

El descuento afecta especialmente a los productos D y E:

| Producto | Demanda contractual | Precio efectivo | Costo producto | Margen unitario directo |
|---|---:|---:|---:|---:|
| D | 110,227 | USD 5.0670 | USD 5.4019 | **USD -0.3350** |
| E | 33,244 | USD 0.5115 | USD 0.6501 | **USD -0.1386** |

D y E representan 143,471 de las 175,865 unidades contractuales del escenario
4, aproximadamente 81.6%. El contrato del producto D genera por sí solo una
contribución directa aproximada de USD -36,920.53 antes de maquinaria e
inventario. Además, la capacidad llega a 98.22% y se usan horas extra.

Por eso “óptimo” significa “mejor solución factible bajo estas obligaciones”,
no “resultado positivo”. Para obtener un margen positivo habría que renegociar
el descuento, modificar la demanda contractual o cambiar costos/capacidad; el
modelo no puede simplemente rechazar el contrato.

### Origen e interpretación de los escenarios

Los seis escenarios ya vienen en `Data_Short.xlsx`, en las tablas
`Sales_Contract_Demands` y `Sales_NonContract_Demands`. OptiFactory no los
generó ni alteró sus demandas. Cada uno contiene valores distintos por
producto, mercado, cliente y periodo:

| Escenario | Demanda contractual | Demanda no contractual | Demanda total |
|---:|---:|---:|---:|
| 1 | 110,878 | 484,919 | 595,797 |
| 2 | 163,440 | 789,574 | 953,014 |
| 3 | 49,800 | 207,769 | 257,569 |
| 4 | 175,865 | 654,970 | 830,835 |
| 5 | 87,619 | 337,580 | 425,199 |
| 6 | 125,978 | 532,436 | 658,414 |

El catálogo asigna `0.17` a cada escenario. Como la suma es `1.02` por
redondeo, el ETL conserva el valor original y normaliza la probabilidad de uso
al `16.67%` para cada escenario. Las probabilidades no se usan para resolver
la corrida individual del Módulo 05; se utilizarán en una comparación robusta
o probabilística posterior.

La [ficha pública del dataset](https://data.mendeley.com/datasets/ggfv832bgs/1)
confirma que incluye escenarios de demanda contractual y no contractual. El
[artículo asociado](https://www.sciencedirect.com/science/article/pii/S0925527323000993)
describe un enfoque robusto basado en distintos estimados de demanda, pero la documentación pública no
detalla si estos seis valores fueron generados mediante simulación, datos
históricos o criterio experto. Por tanto, el sistema los trata como escenarios
de planificación, no como predicciones históricas ni como escenarios con
etiquetas oficiales de “optimista” o “pesimista”.

## 10. Verificación técnica

- 11 pruebas de backend aprobadas;
- prueba MILP automatizada con lotes, contrato, demanda opcional y horas extra;
- seis escenarios reales resueltos como óptimos con HiGHS 1.15.1;
- migración aplicada correctamente en PostgreSQL;
- Redis respondió `PONG`;
- corrida asíncrona recibida y completada por Celery en 1.35 segundos;
- endpoint de resumen validado con respuesta HTTP `200`;
- tipado TypeScript y compilación de Next.js verificados.

## 11. Límites actuales

- Resuelve un escenario por ejecución; la optimización estocástica conjunta
  corresponde a una ampliación posterior.
- No realiza secuenciación intraperiodo ni calendario minuto a minuto.
- No modela materias primas, cambios de configuración, fallas o posiciones
  físicas porque el Excel no contiene esos datos.
- No interpreta la flexibilidad como permiso para incumplir demanda.
- No conoce el procedimiento original con el que se construyeron los seis
  escenarios; esa trazabilidad no está incluida en el Excel.
- El margen es un resultado del modelo académico, no utilidad neta auditada.

Los resultados persistidos alimentarán los módulos 06 (maquinaria), 07
(inventario), 08 (escenarios), 09 (simulación 3D) y 10 (reportes).

## 10. Comparación y explicación de una corrida

Las ejecuciones nuevas guardan en `input_snapshot` los coeficientes efectivos
utilizados, su huella SHA-256, el hash del código del modelo, la huella del
archivo original, las versiones de Pyomo y HiGHS y las opciones del solver.
Una ejecución anterior sin estos datos debe repetirse antes de generar una
referencia. Esto no convierte el archivo original en datos históricos reales.

Desde una ejecución optimizada completa se puede crear una referencia «solo
contratos». Fija todas las ventas no contractuales en cero y optimiza el mismo
objetivo con los mismos coeficientes y restricciones; como el ingreso
contractual es fijo, esto minimiza el costo del plan contractual. La referencia
queda vinculada al `run_id` de origen y se ejecuta asíncronamente. Se rechaza
si cambió el código del modelo o la versión del solver/Pyomo. En el worker se
verifica nuevamente la huella de los coeficientes antes de resolver.

La comparación es entre dos políticas simuladas y no acredita una mejora
histórica. Se muestra diferencia relativa solo si el margen base es positivo.
Antes de persistir cualquiera de las dos soluciones se comprueban restricciones,
límites e integridad de las variables con tolerancia absoluta de 0.001; el
residuo máximo se guarda con la corrida. La explicación visual usa datos y
resultados de la misma ejecución para mostrar balances, carga de máquina,
ingresos y costos; las cifras visuales pueden diferir por redondeo.

La API autenticada recibe `POST /api/v1/production-optimization/runs/{id}/reference`
y devuelve una corrida encolada, consultable mediante el endpoint de detalle
habitual. Tras actualizar el backend hay que reiniciar API y worker Celery.
