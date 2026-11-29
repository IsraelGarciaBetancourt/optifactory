# Diagnóstico: coherencia entre optimización y simulación 3D

Este diagnóstico corresponde al libro de ejemplo importado que contiene las hojas `Sim_*`. Los valores de simulación marcados como propuestos en ese libro son supuestos del caso académico; no son mediciones de una fábrica.

Este documento registra el diagnóstico previo a la integración 05–3D. Las corridas nuevas guardan una secuencia verificada por periodo antes de informar un plan como viable. Consulta [Unidades del proyecto](../guias/CONFIGURACION_UNIDADES.md) para el flujo vigente.

## Auditoría desde el Excel hasta el mes simulado

| Dato | Fuente | Aplicación |
| --- | --- | --- |
| Capacidad por máquina | `Operations / Op_Capacities` | El módulo 05 usa los valores regulares y extra del primer periodo en los meses del plan. Contexto muestra esos valores en horas y marca si varían entre máquinas. |
| Metros y precio de venta | Tablas de demanda y precios de `Sales` | La demanda contractual es obligatoria. La demanda sin contrato limita las ventas opcionales. Cada fila de demanda requiere un precio para su combinación comercial y periodo. |
| Metros de inventario y lote mínimo | `Operations / Op_Products_Lots_Costs` | El saldo inicial alimenta el balance. El mínimo base se aplica cuando el producto se fabrica y la restricción está habilitada. |
| Proceso y preparación | `Operations / Op_Times_Costs` y opciones de cada corrida | El 05 acumula el tiempo de proceso por metro. Si se configura preparación, reserva ese tiempo una vez por producto activo y máquina del periodo. El 3D incluye esta reserva al cotejar la carga guardada. |
| Orden de etapas y traslados | `Sets` y hojas opcionales `Sim_*` | La ruta debe usar una vez cada máquina con tiempo de proceso positivo para ese producto. Las asignaciones propuestas y los traslados se verifican por separado del volumen planificado. |

En una importación aislada de `Data_Short.xlsx`, el escenario 1 con contrato QF y flexibilidad 0,1 produjo un margen de USD 39.534,66. La máxima desviación numérica de las restricciones que registró el módulo 05 fue menor que 0,000001. El primer mes planificó 55.000 m de cable y tuvo 210 h de capacidad base por máquina.

| Secuencia evaluada con los supuestos de Ahora | Metros terminados | Cambios de formato | Duración simulada |
| --- | ---: | ---: | ---: |
| Llegadas distribuidas | 55.000 | 232 | 248,84 h |
| Llegadas agrupadas por producto | 55.000 | 20 | 173,40 h |

La prueba usa las asignaciones automáticas y el traslado por defecto de `Data_Short.xlsx`. El 3D evalúa las dos secuencias, elige la de menor duración prevista para «Ahora» entre las que pasan la comprobación base, y aplica esa misma secuencia en «Antes» y «Ahora». La factibilidad se refiere a esa secuencia y a la disponibilidad continua supuesta. Un calendario real de turnos y paradas requiere sus propios datos. Una prueba adicional del optimizador con 7.200 s de preparación por producto activo y máquina alcanzó el límite de 120 s de HiGHS antes de certificar un óptimo.

El archivo grande `docs/Data_de_Prueba/Data.xlsx` queda pendiente de corregir en origen. El mercado `#2` se usa en `Customers_Markets`, `Forecast_Contract_Demands` y `Sales_Contract_Demands` y falta en el catálogo `Sets / Markets`. La importación lo rechaza e identifica el código. La asociación correcta debe confirmarse con quien mantiene el archivo.

## Datos disponibles

- `Operations / Op_Capacities`: capacidad regular y extraordinaria por máquina y periodo. Por ejemplo, la máquina 316 tiene 529.200 y 226.800 para el periodo 1.
- `Operations / Op_Times_Costs`: tiempo por unidad de cada combinación de producto y máquina. Por ejemplo, A en 316 tiene coeficiente 5,112.
- `Operations / Op_Products_Lots_Costs`: costo, inventario inicial y tamaño mínimo de producción por producto y periodo. Para A el mínimo es 18.000. El optimizador impone ese mínimo a la producción agregada cuando se produce; no determina cuántos lotes físicos se mueven en el 3D.
- `Sets / Products_Stages` y `Products_Machines`: orden de etapas por producto y máquinas asociadas por producto. No hay una relación original que identifique qué máquina corresponde a cada etapa.
- `Sim_Rutas`, `Sim_Productos` y `Sim_Traslados`: datos complementarios de demostración; el propio libro indica que las asignaciones, cantidades, llegadas y traslados son propuestas. Las unidades físicas del tiempo y la cantidad no están confirmadas.

En las rutas propuestas, 530 y 728 se asignan al producto E. Si no se produce E en un periodo, es esperable que no se usen en esa animación. Las asignaciones propuestas para cada producto cubren las máquinas asociadas a ese producto en el libro revisado; esto no demuestra que la correspondencia etapa–máquina sea real.

## Límite del optimizador actual

Por cada máquina y periodo, el optimizador calcula la suma de producción por producto multiplicada por su tiempo y limita el uso regular y extraordinario a las capacidades. También satisface el balance de inventario y las demás restricciones documentadas. Esto prueba factibilidad del modelo agregado, no la existencia de un calendario detallado de lotes con precedencias, traslados y máquinas ocupadas de una en una.

La simulación detallada introduce tiempos de llegada y colas que pueden producir una duración incompatible con el periodo aunque el plan agregado cumpla las capacidades. El módulo 09 comprueba si el escenario simulado cabe en la ventana, bajo sus supuestos de disponibilidad continua, traslados, preparación y paradas.

## Lo que falta para garantizar la coincidencia

1. Definir duración y unidad del periodo, calendario de uso regular y extraordinario, y tratamiento del trabajo que cruza periodos. Las capacidades por máquina no bastan por sí solas para deducir esas reglas.
2. Definir o adoptar como supuesto explícito la asignación de máquina a cada etapa y los tiempos de traslado, además de una política de división en lotes.
3. Construir un programa de operaciones que respete precedencia, no solape el uso de la misma máquina y cumpla la disponibilidad por periodo; comprobar su factibilidad, en lugar de asumirla.
4. Comparar por producto las cantidades planificadas y terminadas, y por máquina la carga programada con el plan del módulo 06. Mostrar cualquier diferencia y no presentar una animación como programación factible cuando no se haya verificado.
5. Si el programa no es factible, indicar la causa y ajustar los supuestos o incorporar la secuenciación al modelo antes de afirmar que el plan se cumple en el periodo.

Para evaluar una corrida del usuario, vuelve a comprobar los resultados con el dataset activo y las condiciones guardadas de esa corrida.

## Comprobación de la ejecución guardada

Se comprobó la ejecución `9c986a55-1945-41aa-9b70-f6168ed67be4`, escenario 2, periodo 1. El plan produce A: 23.244, B: 18.000, C: 14.000, D: 5.000 y E: 0. Con las rutas propuestas del Excel, una configuración de 40 lotes completa las 60.244 unidades en 632.802,9624 unidades de tiempo frente a una ventana común supuesta de 756.000. Las cargas calculadas coinciden con las cargas guardadas por máquina.

La ventana supone disponibilidad continua de todas las máquinas para la suma de sus capacidades regular y extraordinaria; no se han programado por separado turnos regulares y extraordinarios. Este resultado valida la secuencia bajo esos supuestos, no prueba que el calendario real sea factible. El simulador verifica cantidades, cargas y finalización antes de iniciar para el periodo elegido y rechaza configuraciones que no pasan estas comprobaciones.
