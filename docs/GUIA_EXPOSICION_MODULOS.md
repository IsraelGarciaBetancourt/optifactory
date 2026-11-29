# Guion de exposición de OptiFactory

OptiFactory propone un plan de producción para una fábrica de cables eléctricos. El modelo maximiza el margen operativo previsto y exige cumplir el 100 % de los pedidos contractuales. El mantenimiento y los cambios de formato afectan la capacidad disponible. El análisis de inventario y pronóstico permite estimar quiebres y excesos de stock.

Para la demostración, abre el caso de estudio, carga un Excel y recorre el catálogo, la demanda y los costos. Ejecuta el optimizador y usa la misma corrida para mostrar el comparativo, la carga de máquinas, el inventario, la simulación 3D y los reportes.

## Configuración

**Presenta las unidades fijas del proyecto**

1. Identifica USD como la moneda de trabajo.
2. Explica que la demanda, la producción, las ventas y el inventario de cable se miden en metros.
3. Presenta los segundos como unidad base de proceso y capacidad y las horas como unidad de visualización en el simulador.

OptiFactory conserva los valores numéricos del Excel. El plan base nuevo guarda las unidades vigentes del proyecto. Los planes anteriores muestran su propio registro de unidades cuando está disponible. [Unidades del proyecto](guias/CONFIGURACION_UNIDADES.md)

### Términos para explicar

- **Segundos por metro (s/m).** Tiempo que necesita una máquina para procesar un metro de cable.
- **USD.** Dólares estadounidenses, la moneda de trabajo acordada para el proyecto.

**Transición de la demostración.** Cargar mis datos → 01 · Carga y revisión de datos.

## 00 · Contexto de la fábrica

**Tu recorrido del problema operativo al valor económico**

1. Identifica paradas de máquina, tiempos de cambio y stockout/overstock.
2. Formula el objetivo único (maximizar margen cumpliendo contratos) y restricciones.
3. Ejecuta, compara Antes vs. Ahora y valida predicciones futuras.

Las pantallas de datos muestran lo importado. Los módulos de resultados muestran planes optimizados, comparativos simulados y proyecciones analíticas para sustentar decisiones.

### Hilo de la exposición

1. **Problema operativo.** Las paradas imprevistas y los cambios de formato consumen tiempo de máquina. La planificación reactiva puede causar quiebres o excesos de inventario.
2. **Impacto económico.** Las paradas aumentan el gasto correctivo y reducen las horas útiles. Los quiebres pueden dejar pedidos rentables sin atender. Los excesos inmovilizan capital.
3. **Decisiones del plan.** El modelo elige la producción mensual por cable, las ventas opcionales, el inventario, el uso de tiempo regular y extraordinario y la activación de lotes mínimos.
4. **Evaluación.** Presenta el comparativo Antes vs. Ahora con el caso de referencia de 14 máquinas y 6 escenarios. Muestra los pronósticos Holt, SES y SMA, las estimaciones de desgaste y la distribución del margen en Monte Carlo.

### Términos para explicar

- **Dataset.** Una versión de los datos importados desde un archivo.
- **Plan.** Una propuesta de cuánto producir, vender y almacenar en cada período.

**Transición de la demostración.** Empezar con mi archivo → 01 · Carga y revisión de datos.

## 00 · Cómo se calcula el plan

**Entiende las ecuaciones, variables y restricciones del modelo**

1. Revisa el objetivo único (maximizar margen operativo cumpliendo 100 % de contratos).
2. Comprueba lotes mínimos, balance de inventario y tiempos de cambio/mantenimiento.
3. Explora la extensión estocástica de dos etapas y criterios bajo incertidumbre.

El cálculo maximiza ingresos menos costos dentro de las reglas activas. Puedes activar opciones operativas de mantenimiento y tiempo de cambio desde el módulo 05.

### Justificación de la función objetivo

Las ventas opcionales aportan ingresos que dependen de cuánto se acepta en cada mercado y período. Una función que solo minimiza costos carece de un incentivo para aceptar esos pedidos. En la **Referencia solo contratos** del módulo 05, el ingreso contractual es fijo y maximizar margen equivale a minimizar costos.

El costo del programa de mantenimiento elegido es un término fijo de la función objetivo. El efecto sobre las decisiones de producción viene de su impacto en la capacidad neta disponible, que depende de la fracción de paradas del escenario.

### Términos para explicar

- **Lote mínimo (L_p).** Cantidad mínima obligatoria al activar la producción de un cable.
- **Margen modelado.** Ingresos previstos menos los costos incluidos en el cálculo.

**Transición de la demostración.** Preparar un plan → 05 · Optimización de producción.

## 01 · Carga y revisión de datos

**Prepara el archivo que usará todo el sistema**

1. Selecciona tu archivo Excel (.xlsx).
2. Analiza la muestra y revisa los mensajes.
3. Confirma la carga y comprueba qué versión está activa.

La versión activa es la que consultan los demás módulos. Corrige los errores para completar la carga. Revisa también las advertencias que permiten continuar.

### Términos para explicar

- **Versión activa.** El archivo importado elegido para trabajar en el sistema.
- **Importar.** Leer el Excel, comprobar sus datos y guardarlos para usarlos.

**Transición de la demostración.** Revisar productos y máquinas → 02 · Productos y maquinaria.

## 02 · Productos y maquinaria

**Comprueba qué se puede fabricar y con qué equipos**

1. Busca un producto o una máquina.
2. Revisa su recorrido y sus tiempos.
3. Compara la capacidad disponible por período.

La capacidad es el tiempo disponible para trabajar. El tiempo de proceso indica cuánto necesita un producto en una máquina. Ambos deben usar la misma unidad.

El modelo fija la capacidad regular y extraordinaria de cada máquina con los valores del primer período. El archivo fuente deja la unidad física sin confirmar. Cuando el Excel incluye hojas de simulación, las asignaciones de etapa a máquina y las posiciones importadas son propuestas pendientes de validación en la fábrica.

### Términos para explicar

- **Ruta.** El recorrido de un producto por sus operaciones.
- **Lote mínimo.** La cantidad mínima que debe producirse cuando se decide fabricar un producto.

**Transición de la demostración.** Revisar demanda y precios → 03 · Demanda y ventas.

## 03 · Demanda y ventas

**Conoce los pedidos y las oportunidades de venta**

1. Elige ventas con contrato o sin contrato.
2. Selecciona producto, mercado y escenario.
3. Revisa la cantidad solicitada y los precios de cada período.

Las cantidades son escenarios y pronósticos de demanda para planificación. Las ventas realizadas y la producción histórica requerirían registros propios. Los precios se expresan en USD por decisión del proyecto. La fuente original deja la moneda sin especificar.

### Términos para explicar

- **Con contrato.** Pedidos que el plan debe atender completamente.
- **Sin contrato.** Demanda adicional que el plan puede atender si conviene.
- **Escenario.** Una situación de demanda que puedes elegir para calcular un plan.

**Transición de la demostración.** Entender los costos → 04 · Costos y rentabilidad.

## 04 · Costos y rentabilidad

**Entiende de dónde salen los ingresos y los costos**

1. Selecciona las condiciones comerciales.
2. Revisa precios y costos de productos y máquinas.
3. Lee qué incluye cada indicador antes de compararlo.

Este módulo analiza los datos económicos disponibles. Para conocer el margen de un plan completo, calcula una optimización en el módulo 05.

### Cómo presentar los costos

- **Margen directo por unidad.** Precio de venta menos costo de producto. En ventas opcionales, la contribución potencial supone atender toda la demanda con margen directo positivo. El optimizador determina cuánto puede aceptarse.
- **Ventas contractuales.** El descuento de la condición elegida modifica el precio efectivo. La demanda contractual se mantiene obligatoria y la flexibilidad permanece registrada como condición del contrato.
- **Costo de producto.** Se aplica a cada unidad producida. La pantalla también muestra el lote mínimo y el inventario inicial por producto.
- **Costo de máquina.** Multiplica el tiempo regular por su tarifa. La tarifa extraordinaria se calcula como la regular multiplicada por `1 + recargo`. Muestra el cálculo con la tarifa y el recargo de una máquina del Excel.
- **Costo de almacenamiento.** Multiplica el inventario al cierre de cada período por la tarifa de almacenamiento. Con 1.000 unidades al cierre, multiplica la tarifa por 1.000 para ilustrarlo.

El plan integra los costos de producto, máquina y almacenamiento. El margen directo se limita al costo de producto. La utilidad contable requeriría incorporar impuestos y otros gastos. Usar USD como moneda de trabajo conserva los valores importados en PostgreSQL.

### Términos para explicar

- **Ingreso.** Importe previsto por las ventas.
- **Costo de inventario.** Costo de mantener productos almacenados al final de cada período.
- **Margen.** La diferencia entre los ingresos y los costos considerados.

**Transición de la demostración.** Calcular mi plan → 05 · Optimización de producción.

## 05 · Optimización de producción

**Calcula cuánto producir, vender y almacenar para maximizar margen**

1. Elige escenario de demanda y condición de contrato.
2. Configura lote mínimo L_p, mantenimiento y tiempo de cambio.
3. Comprueba el resultado y compáralo frente al presente en el módulo 05B.

El modelo maximiza el margen operativo cumpliendo el 100 % de los pedidos contractuales. La referencia solo contratos equivale a minimizar costos con ingreso fijo.

El margen se expresa en USD y se calcula para el escenario, el descuento contractual y las reglas activas de la corrida. La capacidad regular y extraordinaria se toma del primer período de cada máquina. Las cifras representan producción y margen planificados. La corrida guardada permite consultar las unidades, las decisiones y el desglose de cálculo.

### Términos para explicar

- **Maximizar margen.** El objetivo único del MILP es maximizar los ingresos totales menos los costos operativos.
- **Solución óptima.** El mejor resultado que encontró el cálculo dentro de sus reglas y datos.
- **Sin solución factible.** No se encontró un plan que cumpla todas las reglas.

**Transición de la demostración.** Comparar Antes vs. Ahora → 05B · Antes vs. Ahora y Estocástico.

## 05B · Antes vs. Ahora y Estocástico

**Demuestra el beneficio frente al presente y decide bajo incertidumbre**

1. Compara la situación actual simulada (Antes) contra OptiFactory (Ahora).
2. Evalúa los 6 escenarios juntos con el modelo estocástico (EVPI y VSS).
3. Revisa la matriz de criterios (Bayes, Wald, Hurwicz, Savage) y Monte Carlo.

El comparativo cuantifica el beneficio incremental sobre exactamente el mismo dataset y escenario. El modelo estocástico determina el mejor plan único ante demanda incierta.

### Cómo presentar el comparativo

Usa los márgenes calculados de **Antes (A)** y **Ahora (D)**. Muestra la diferencia en USD y, cuando el margen de partida permita calcularla, la mejora porcentual. El puente de margen muestra el aporte incremental de cada etapa.

1. **A. Práctica reactiva simulada.** Heurística mensual con orden alfabético, compras de emergencia y colchón de inventario.
2. **B. Optimización MILP.** Usa las condiciones de A con decisiones optimizadas. El efecto de la optimización es B − A.
3. **C. Mantenimiento predictivo.** Reduce la fracción modelada de paradas. El efecto incremental es C − B.
4. **D. Reducción de tiempos de cambio (SMED).** Aplica el cambio más rápido. El efecto incremental es D − C.

La cifra de referencia corresponde al margen de la corrida guardada. Presenta el comparativo como una estimación a partir de los supuestos seleccionados. Una comparación con la operación real requeriría datos históricos de planta.

### Términos para explicar

- **EVPI.** Valor esperado de conocer de antemano cuál escenario ocurrirá.
- **VSS.** Mejora del margen esperado de la solución estocástica frente a usar un plan basado en la demanda promedio.

**Transición de la demostración.** Revisar maquinaria y mantenimiento → 06 · Planificación de maquinaria.

## 06 · Planificación de maquinaria

**Evalúa capacidad, mantenimiento, cambio y durabilidad**

1. Revisa la carga por máquina y los cuellos de botella.
2. Compara el impacto económico de operar Con vs. Sin mantenimiento.
3. Consulta tiempos de cambio, desgaste, confiabilidad Weibull y variables de riesgo.

La carga regular y extraordinaria proviene del plan del módulo 05. Las curvas de desgaste Weibull y los modelos de mantenimiento y cambio permiten estimar paradas evitables, vida útil restante y períodos de intervención según los parámetros elegidos. El proyecto interpreta los tiempos y capacidades como segundos según la escala numérica del Excel.

### Términos para explicar

- **Preventivo vs Predictivo.** Estrategias para reducir paradas no programadas y prolongar durabilidad.
- **Tiempo de cambio.** Tiempo de preparación (changeover) consumido al alternar productos en una máquina.

**Transición de la demostración.** Revisar inventario y forecast → 07 · Inventarios.

## 07 · Inventarios

**Controla inventario, pronóstico y pérdidas por stockout u overstock**

1. Verifica el registro de stock inicial y balance mensual.
2. Compara métodos de forecast (Holt, SES, SMA, Esperado) y proyecciones P13–P15.
3. Cuantifica el costo de oportunidad por stockout y el capital en overstock.

El inventario inicial de cada producto se toma de `Operations / Prod_Lot_Cost_Stock`, campo `initial_end_stock`. El inventario al cierre resulta de sumar la producción al saldo anterior y restar las entregas contractuales y las ventas opcionales. El plan aplica la tarifa de almacenamiento al remanente mensual.

El saldo mostrado corresponde al escenario optimizado. Un cierre en cero indica que el período terminó sin remanente planificado. Comprueba la demanda sin atender antes de atribuirle un quiebre. Los pronósticos y los umbrales de cobertura complementan el balance mensual.

### Términos para explicar

- **Stockout.** Demanda disponible sin atender. Su costo de oportunidad estima el margen dejado de ganar.
- **Overstock.** Inventario que excede la cobertura objetivo del siguiente período.

**Transición de la demostración.** Consultar mi plan al asistente → 08 · Asistente.

## 08 · Asistente

**Pregunta por tus datos y entiende el plan elegido**

1. Comprueba el archivo activo y el plan seleccionado.
2. Haz una pregunta concreta sobre un indicador.
3. Revisa el resultado y los detalles de su fuente.

Puedes preguntar por producción, ventas previstas, costos e inventario. Si faltan datos, el asistente debe indicarlo. Los promedios y los máximos responden preguntas diferentes.

### Términos para explicar

- **Fuente.** El archivo o resultado guardado del que sale una respuesta.
- **Simular cambios.** Volver a calcular con otras condiciones para comparar resultados.

**Transición de la demostración.** Explorar el plan en 3D → 09 · Simulador 3D de fábrica.

## 09 · Simulador 3D de fábrica

**Explora cómo podrían avanzar los lotes por la fábrica**

1. Selecciona un plan y un período.
2. Revisa las condiciones e inicia la simulación.
3. Selecciona una máquina para ver su estado y sus lotes.

### Cómo explicar la simulación

El simulador de eventos discretos construye lotes y llegadas a partir de las cantidades del plan. Verifica la ventana de ejecución y la carga del módulo 05. Cada máquina atiende un lote a la vez, por orden de llegada. El tiempo de operación es el tiempo unitario del catálogo multiplicado por el tamaño del lote. Las colas y los movimientos son estimaciones de la simulación.

El plan del caso cubre 12 meses y el 3D muestra un mes a la vez. Lee por separado la duración simulada en horas, la ventana operativa de ese mes y la duración de la animación. Si el escenario excede la ventana, muestra también cuánto la excede.

Las rutas, ubicaciones y parámetros provienen de las hojas de simulación del Excel cuando están disponibles. Las asignaciones son propuestas pendientes de validación en fábrica. Si se cambia una máquina, los tramos afectados aplican el tiempo general de traslado. Si faltan las hojas, se puede revisar o editar la asignación propuesta de etapa a máquina antes de ejecutar.

Muestra el modo **Ahora** para reproducir la secuencia y las condiciones de la corrida. En las corridas nuevas, verifica cuánto tardó cada mes frente a su ventana de hasta 210 horas. El modo **Antes** aplica un perfil correctivo de referencia a la misma secuencia.

### Términos para explicar

- **Lote.** Un grupo de unidades que avanza junto por las operaciones.
- **Cola simulada.** Lotes que esperan una máquina durante esta simulación.

**Transición de la demostración.** Descargar los resultados → 10 · Resultados y reportes.

## 10 · Resultados y reportes

**Comparte un plan con sus resultados y supuestos**

1. Elige un plan guardado.
2. Comprueba el escenario y la fecha.
3. Descarga Excel para analizar o PDF para compartir.

Cada reporte corresponde a una ejecución concreta. Comprueba que el archivo y el plan sean los correctos antes de compartirlo.

### Términos para explicar

- **Ejecución.** Un cálculo guardado con sus condiciones, fecha y resultados.
- **Supuestos.** Condiciones adoptadas por el modelo que deben tenerse en cuenta al interpretar el plan.

**Transición de la demostración.** Preparar otro plan → 05 · Optimización de producción.

## Evidencia para la defensa

1. Usa una sola corrida para mostrar la demanda, la capacidad, el balance de inventario y el margen. En el desglose económico, comprueba que el objetivo es el margen menos la penalización opcional.
2. Elige una máquina y un mes en «¿Cómo se calcula?». Verifica que proceso más preparación da el mismo uso total que tiempo regular más extraordinario. Si la corrida tiene secuencia 3D, reproduce ese mismo mes.
3. Compara el estado del plan viable con su cota superior. Cuando la brecha es positiva, muestra ambos valores. Para sensibilidad, usa primero un cambio de capacidad en una sola máquina y mes. Después muestra su precio sombra en el LP e identifica la restricción y la unidad USD/s.
4. En el 05B, explica qué se decide antes de observar el escenario y cómo se contabilizan las entregas después. Usa el análisis guardado para conservar el archivo de origen, las opciones y la semilla con los resultados.

## Ética y sostenibilidad

| Aspecto | Qué se puede presentar | Datos necesarios para cuantificar |
| --- | --- | --- |
| Energía | Tiempo de proceso, preparación y espera por máquina | Potencia en kW por estado y consumo medido en kWh |
| Materiales y residuos | Metros de cable producidos y límites de la simulación | Receta por cable, disponibilidad, merma y destino de residuos |
| Trabajo y seguridad | Capacidad regular y extraordinaria de maquinaria | Turnos, personal disponible, descansos y reglas aplicables |
| Cumplimiento de contratos | Entregas obligatorias del Modelo 05 y faltantes evaluados en el 05B | Condiciones de entrega, prioridad de clientes y penalizaciones vigentes si se aplica a una empresa |
| Transparencia | Identificador de corrida, archivo, unidades, opciones y estado del solver | Registro de procedencia para cada coeficiente de un caso real |

Para estimar energía, multiplica la potencia de cada estado por sus horas y suma los resultados. Para estimar emisiones, multiplica los kWh por el factor de emisión de la fuente eléctrica. Presenta cifras ambientales cuando esos datos estén disponibles. La comparación de márgenes del caso simulado tampoco acredita beneficios históricos.
