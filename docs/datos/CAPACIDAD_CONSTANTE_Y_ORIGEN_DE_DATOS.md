# Capacidad constante y origen de los datos en OptiFactory

**Caso de estudio:** `docs/Data_de_Prueba/Data_Short.xlsx`  
**Decisión de trabajo:** capacidad constante para cada máquina durante los 12 períodos.  
**Moneda del proyecto:** dólares estadounidenses (USD), sin convertir los valores originales.

## 1. ¿Por qué se hizo este cambio?

El docente observó que la pantalla mostraba capacidades distintas para la misma máquina en diferentes períodos y preguntó si eso significaba que había más o menos fábricas. No: los registros se refieren a las mismas máquinas, no a fábricas adicionales.

En una planta real, la disponibilidad de una máquina podría variar entre meses por calendario, turnos o mantenimiento sin que cambie el número de máquinas. Sin embargo, el Excel no explica el motivo de sus variaciones. Para este proyecto se acordó utilizar una **capacidad constante por máquina**, de modo que la regla sea clara y pueda explicarse al jurado.

## 2. De dónde salen los datos

El archivo de referencia es [`Data_Short.xlsx`](../Data_de_Prueba/Data_Short.xlsx), hoja **`Operations`**, tabla **`Op_Capacities`**. Sus columnas son:

| Columna del Excel | Significado utilizado en el proyecto |
|---|---|
| `Machine` | Código de la máquina. |
| `Period` | Período mensual al que corresponde el registro. |
| `Regular time` | Disponibilidad regular de la máquina en la escala del archivo. |
| `Overtime` | Disponibilidad extraordinaria de la máquina en la misma escala. |

El archivo contiene **14 máquinas, 12 períodos y 168 registros de capacidad**. El ETL importa los datos y los guarda por máquina y período. No modifica ni sobrescribe los valores originales del Excel.

### Ejemplo: máquina 316 en el archivo original

| Período | Regular original | Extraordinaria original |
|---:|---:|---:|
| 1 | 529.200 | 226.800 |
| 2 | 504.000 | 216.000 |
| 3 | 579.600 | 248.400 |
| 8 | 302.400 | 129.600 |

Estos valores variables pertenecen a la fuente. Se mantienen disponibles para consulta y no deben presentarse como el número de máquinas o fábricas.

## 3. Regla de capacidad constante aplicada

Para cada máquina, el optimizador toma **el valor regular y el extraordinario de su primer período** y los repite en todos los períodos del horizonte:

1. Busca la fila de esa máquina correspondiente al primer período del dataset.
2. Obtiene `Regular time` y `Overtime` de dicha fila.
3. Utiliza esos dos valores como límites de la misma máquina en cada período.
4. Conserva el archivo y los registros importados originales para trazabilidad.

Por ejemplo, para la máquina 316 el modelo utiliza lo siguiente tanto en el período 1 como en el 2, el 8 y los demás:

| Capacidad aplicada por período | Valor |
|---|---:|
| Regular | 529.200 |
| Extraordinaria | 226.800 |
| Total regular + extraordinaria | 756.000 |

La disponibilidad extraordinaria es un **límite posible**, no significa que necesariamente se utilice. El optimizador calcula cuánto tiempo regular y extraordinario necesita el plan.

En este archivo concreto, las 14 máquinas tienen los mismos valores de capacidad regular y extraordinaria en el primer período: **529.200 y 226.800**, respectivamente. La regla, no obstante, se aplica a cada máquina por separado: si otro dataset válido tuviera valores diferentes entre máquinas en su primer período, cada máquina conservaría sus propios valores.

**La elección del primer período es un supuesto del proyecto.** No se ha demostrado que ese período represente la capacidad nominal instalada ni una disponibilidad típica de la planta. Si se dispone de una ficha técnica o el docente indica otro valor de referencia, habrá que revisar el supuesto y volver a calcular los resultados.

El proyecto interpreta `Regular time` y `Overtime` como segundos y el tiempo de proceso como segundos por metro de cable. Con esta convención, que conserva las cifras del archivo, el primer período tiene 147 h regulares y 63 h extraordinarias por máquina. La fuente deja la unidad física sin confirmar. [Unidades del proyecto](../guias/CONFIGURACION_UNIDADES.md)

## 4. Cómo usa el modelo la capacidad

El Excel también proporciona un **tiempo de proceso por producto y máquina**, en la tabla `Op_Times_Costs`. El modelo multiplica la producción planificada de cada producto por su tiempo de proceso en la máquina y suma las cargas:

```text
Carga de la máquina en un período
  = suma de (producción del producto × tiempo de proceso en la máquina)

Carga de la máquina = uso regular + uso extraordinario
Uso regular        ≤ capacidad regular constante de esa máquina
Uso extraordinario ≤ capacidad extraordinaria constante de esa máquina
```

Por ejemplo, el tiempo del producto A en la máquina 316 es **5,112** en la escala del archivo. Si se planifican `x` unidades de A en un período, su contribución a la carga de esa máquina es `5,112 × x`. A esa carga se suman las contribuciones de los demás productos que usan la misma máquina.

La capacidad fija es un límite de tiempo disponible en la escala del modelo, no una cantidad fija de producción. Las unidades que se pueden fabricar dependen de la mezcla de productos y de los tiempos que cada uno requiere en las máquinas.

## 5. Dónde se aplica y cómo se conserva

- El cambio se aplica al cargar los datos para el optimizador en [`production_optimization.py`](../../apps/backend/app/services/production_optimization.py). Se verifica primero que existan registros para todas las combinaciones máquina–período; luego se toman los valores del primer período de cada máquina.
- La pantalla **Productos y maquinaria → Capacidad constante** presenta los límites que usa el modelo. La ficha de cada máquina permite consultar las disponibilidades originales del Excel.
- Cada ejecución nueva registra la política `first_period_constant_per_machine`, el período de referencia y los coeficientes efectivos en su instantánea. Los reportes conservan esa trazabilidad.
- Las ejecuciones anteriores pueden contener capacidad variable. La interfaz las identifica como anteriores; para aplicar la nueva regla es necesario ejecutar otra vez el optimizador.
- Las simulaciones pueden aplicar factores uniformes de capacidad a una copia de la ejecución seleccionada. El experimento queda separado y no modifica los valores del archivo ni la corrida original.

## 6. Efecto sobre los resultados

Se probó el archivo `Data_Short.xlsx` con HiGHS 1.15.1, contrato QF, flexibilidad del 10 % y descuento del 30 %. El proyecto interpreta los importes como USD.

| Escenario | Modelo anterior: capacidad variable del Excel | Modelo actual: capacidad constante | Diferencia actual − anterior |
|---:|---:|---:|---:|
| 1 | 39.545,28 | 39.534,66 | −10,62 |
| 2 | −12.652,49 | −11.116,32 | +1.536,18 |
| 3 | 121.335,68 | 121.335,68 | 0,00 |
| 4 | −69.607,74 | −69.522,26 | +85,48 |
| 5 | 65.389,53 | 65.366,31 | −23,21 |
| 6 | 76.217,35 | 76.273,18 | +55,84 |

Las diferencias se calculan con valores sin redondear y se muestran con dos decimales. Son cambios **del resultado modelado debidos a un supuesto distinto de capacidad**, no ganancias o pérdidas reales comprobadas. Los seis escenarios se resolvieron bajo la nueva regla; los escenarios 2 y 4 todavía presentan márgenes negativos.

La prueba automatizada del escenario 1 comprueba el objetivo de **39.534,66288321 USD**, con tolerancia absoluta de 0,01, y verifica que las capacidades aplicadas sean constantes por máquina, además de balances, límites de ventas y carga. La referencia anterior de **39.545,28060305 USD** corresponde al modelo con capacidad variable y debe identificarse como histórica.

## 7. Otros supuestos que acompañan la explicación

- **Moneda:** el usuario eligió USD para el proyecto. La fuente original no confirma su moneda; las cifras se interpretan en USD sin conversión.
- **Personal y preparación:** el modelo no calcula por separado salarios, disponibilidad de trabajadores ni costos o tiempos de preparación. Esto no afirma que una fábrica real no tenga trabajadores o no requiera preparación. Tampoco está confirmado si esos costos están incluidos en el costo de producto.
- **Resultado económico:** se muestra como **margen modelado**, no como utilidad neta completa. Incorporar costos de personal o preparación que dependan del plan podría cambiar la recomendación y requiere datos sustentados.
- **Flexibilidad QF e inventario inicial/final:** el código aplica el descuento de la condición seleccionada, mantiene obligatoria la demanda contractual y usa `Initial_end_stock` como inventario inicial. Esas interpretaciones siguen pendientes de confirmación con la fuente o el docente.

## 8. Cómo explicarlo en la exposición

> La fábrica mantiene las mismas 14 máquinas durante los 12 meses. Para simplificar el caso y atender la observación sobre capacidad constante, tomamos la disponibilidad regular y extraordinaria del primer mes de cada máquina y la usamos como límite en todos los meses. El Excel original contiene valores mensuales variables, pero no explica por qué cambian; por eso conservamos esos datos como fuente y aclaramos que nuestra regla es un supuesto del proyecto. La producción posible depende del tiempo que cada cable ocupa en las máquinas. Si se confirma otra capacidad representativa, se vuelve a resolver el modelo.

## 9. Comprobación técnica

La prueba de regresión está en [`test_reference_dataset.py`](../../apps/backend/tests/test_reference_dataset.py). Desde la raíz del proyecto se puede ejecutar:

```bash
PYTHONPATH=apps/backend .venv/bin/pytest apps/backend/tests/test_reference_dataset.py -q
```

La comprobación usa una base SQLite temporal; no activa ni modifica el dataset de la aplicación. Para que la regla se refleje en una instalación existente hay que actualizar el código, reiniciar la API y el worker, y ejecutar una corrida nueva.
