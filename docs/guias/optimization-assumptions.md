# Supuestos de optimización

Este documento registra decisiones académicas que no están completamente
determinadas por el dataset original. Deben mantenerse visibles y revisarse al
formular el modelo matemático.

## A01 — Moneda de trabajo

- **Decisión:** interpretar los valores monetarios como dólares estadounidenses
  (`USD`).
- **Origen:** decisión del usuario: trabajar en dólares estadounidenses en todo el proyecto.
- **Limitación:** la fuente original no declara la moneda.
- **Implementación:** mostrar USD en la interfaz sin alterar los valores
  almacenados ni aplicar conversión.

## A02 — Margen directo descriptivo

- **Decisión:** calcular `precio - costo de producto` como margen directo
  unitario.
- **Origen:** indicador descriptivo para preparar el optimizador.
- **Limitación:** no incluye máquina, capacidad adicional, inventario, impuestos
  ni otros gastos; no es utilidad neta.
- **Uso:** comparar oportunidades antes de disponer de un plan de producción.

## A03 — Prioridad de demanda

- **Demanda contractual:** debe cumplirse obligatoriamente.
- **Demanda no contractual:** puede atenderse hasta el límite disponible cuando
  exista capacidad y mejore la rentabilidad modelada.
- **Alcance:** la reventa posterior del cliente queda fuera del sistema.

Forma simplificada:

```text
ventas_contractuales = demanda_contractual
0 <= ventas_no_contractuales <= demanda_no_contractual
```

## A04 — Descuento contractual

- **Decisión implementada:** aplicar el descuento al precio contractual base:
  `precio_efectivo = precio_base × (1 - descuento)`.
- **Flexibilidad:** se conserva como parámetro del contrato, pero no reduce la
  demanda contractual obligatoria acordada para el prototipo.
- **Implementación:** la condición se selecciona al ejecutar el Módulo 05 y se
  conserva en el snapshot de entrada.

## A05 — Costos incorporados al plan

- El costo de producto se multiplica por la producción del periodo.
- El costo de máquina se multiplica por la capacidad regular utilizada.
- El parámetro incremental se interpreta como recargo relativo sobre el costo
  de máquina para capacidad extraordinaria; `0.25` significa 25% adicional.
- El costo de almacenamiento se multiplica por el inventario final del periodo.
- Esta agregación solo se realiza dentro de una solución con producción,
  capacidad e inventario definidos.

## A06 — Compatibilidad de tiempos y capacidades

- Los tiempos de proceso y las capacidades se usan en la misma escala numérica
  del archivo fuente.
- Desde la decisión del usuario de capacidad constante, se toma la capacidad
  regular y extraordinaria del primer periodo de cada máquina y se repite en
  todos los periodos. El valor puede diferir entre máquinas. Esta elección es
  un supuesto de trabajo, no una medición confirmada de capacidad nominal.
- El Excel conserva disponibilidades variables y no se modifica. El modelo
  aplica `producción × tiempo de proceso <= capacidad disponible`.
- El proyecto interpreta la capacidad en segundos y el tiempo de proceso en
  segundos por metro. El simulador muestra duraciones en horas.

## A07 — Naturaleza del modelo

- Se utiliza un MILP determinístico por escenario.
- Las cantidades de producción, inventario, ventas y capacidad son continuas.
- La activación de lotes mínimos es binaria.
- El solver utilizado es HiGHS a través de Pyomo.
- Una solución óptima puede tener margen negativo cuando el costo de cumplir la
  demanda contractual obligatoria supera los ingresos del escenario.

## A08 — Origen de los escenarios de demanda

- Los seis escenarios se importan desde `Sales_Contract_Demands` y
  `Sales_NonContract_Demands` del archivo `Data_Short.xlsx`.
- OptiFactory no genera ni modifica sus valores de demanda.
- Las probabilidades `0.17` se conservan como origen y se normalizan a
  `16.67%` para cálculos que necesiten probabilidades.
- La fuente pública describe el uso de escenarios, pero no documenta el método
  exacto de generación de cada valor; no se etiquetan como optimista,
  pesimista o histórico sin evidencia adicional.

## A09 — Lectura de capacidad y cuellos de botella

- La carga máquina–periodo se obtiene de
  `producción planificada × tiempo de proceso` y reconcilia con el uso regular
  más extraordinario calculado por el Módulo 05.
- La planificación es agregada por periodo; no contiene una secuencia de lotes,
  turnos ni tiempos de inicio y fin.
- Para diagnóstico visual se clasifica como `high` una utilización desde 75% y
  como `critical` una utilización desde 90%.
- Esos umbrales son supuestos del proyecto y no forman parte del archivo Excel
  ni de las restricciones del MILP.
- La capacidad libre incluye capacidad regular y extraordinaria todavía no
  utilizada; no implica disponibilidad física confirmada fuera del escenario.

## A10 — Inventario y almacenamiento

- El inventario inicial de cada producto procede de `Initial_end_stock`.
- Para los periodos posteriores, el inventario inicial es el inventario final
  del periodo anterior.
- El costo de almacenamiento se aplica al inventario final de cada periodo.
- No se modelan capacidad máxima de almacén, stock de seguridad, caducidad,
  ubicaciones físicas ni pedidos pendientes porque el dataset no los incluye.
- Un inventario final igual a cero no se etiqueta como faltante: el contrato ya
  fue satisfecho y las ventas no contractuales mostradas son las aceptadas por
  la solución.
- No existe una obligación de inventario terminal. Con costo de almacenamiento
  positivo, el modelo puede terminar el horizonte sin remanentes.

## A11 — Personal y preparación de máquinas en el alcance actual

- La fábrica se considera operativa para este caso académico. El modelo no
  decide cuántas personas contratar ni asigna turnos, y no incluye salarios o
  capacidad de personal como parámetros separados. Esto no significa que la
  planta funcione sin trabajadores, que la mano de obra no cueste o que su
  costo ya esté incluido en otro parámetro: su composición no está confirmada.
- Si parte del costo de personal fuera fijo e igual para todos los planes
  comparados, omitirlo no cambiaría cuál tiene el mayor margen, pero sí afectaría
  el valor de la utilidad total. Si dependiera de la producción, los turnos o
  las horas extraordinarias, o limitara la capacidad, podría cambiar la decisión.
- El modelo tiene una activación de lote mínimo, pero no modela costo ni tiempo
  de preparación o cambio de producto. No se presupone que esos tiempos o costos
  sean cero en una fábrica real. Si fueran relevantes y existieran datos, se
  evaluaría una ampliación explícita evitando el doble conteo.
- Por ahora se mantienen ambas cuestiones fuera del desglose separado, y se
  informa que el resultado es margen modelado, no utilidad neta completa. La
  necesidad de incorporar personal o setup puede reconsiderarse con el docente
  y con datos sustentados.
