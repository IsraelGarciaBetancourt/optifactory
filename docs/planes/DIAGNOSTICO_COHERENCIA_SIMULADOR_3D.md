# Diagnóstico: coherencia entre optimización y simulación 3D

Este diagnóstico corresponde al libro de ejemplo importado que contiene las hojas `Sim_*`. Los valores de simulación marcados como propuestos en ese libro son supuestos del caso académico; no son mediciones de una fábrica.

## Datos disponibles

- `Operations / Op_Capacities`: capacidad regular y extraordinaria por máquina y periodo. Por ejemplo, la máquina 316 tiene 529.200 y 226.800 para el periodo 1.
- `Operations / Op_Times_Costs`: tiempo por unidad de cada combinación de producto y máquina. Por ejemplo, A en 316 tiene coeficiente 5,112.
- `Operations / Op_Products_Lots_Costs`: costo, inventario inicial y tamaño mínimo de producción por producto y periodo. Para A el mínimo es 18.000. El optimizador impone ese mínimo a la producción agregada cuando se produce; no determina cuántos lotes físicos se mueven en el 3D.
- `Sets / Products_Stages` y `Products_Machines`: orden de etapas por producto y máquinas asociadas por producto. No hay una relación original que identifique qué máquina corresponde a cada etapa.
- `Sim_Rutas`, `Sim_Productos` y `Sim_Traslados`: datos complementarios de demostración; el propio libro indica que las asignaciones, cantidades, llegadas y traslados son propuestas. Las unidades físicas del tiempo y la cantidad no están confirmadas.

En las rutas propuestas, 530 y 728 se asignan al producto E. Si no se produce E en un periodo, es esperable que no se usen en esa animación. Las asignaciones propuestas para cada producto cubren las máquinas asociadas a ese producto en el libro revisado; esto no demuestra que la correspondencia etapa–máquina sea real.

## Límite del optimizador actual

Por cada máquina y periodo, el optimizador calcula la suma de producción por producto multiplicada por su tiempo y limita el uso regular y extraordinario a las capacidades. También satisface el balance de inventario y las demás restricciones documentadas. Esto prueba factibilidad del modelo agregado, no la existencia de un calendario detallado de lotes con precedencias, traslados y máquinas ocupadas de una en una.

La simulación detallada introduce ese calendario mediante reglas de llegada y colas adicionales. Esas reglas pueden producir colas o una duración incompatible con el periodo, aunque el plan agregado cumpla las capacidades. La configuración de presentación cambia tamaños y llegadas con fines de visualización: no valida factibilidad temporal.

## Lo que falta para garantizar la coincidencia

1. Definir duración y unidad del periodo, calendario de uso regular y extraordinario, y tratamiento del trabajo que cruza periodos. Las capacidades por máquina no bastan por sí solas para deducir esas reglas.
2. Definir o adoptar como supuesto explícito la asignación de máquina a cada etapa y los tiempos de traslado, además de una política de división en lotes.
3. Construir un programa de operaciones que respete precedencia, no solape el uso de la misma máquina y cumpla la disponibilidad por periodo; comprobar su factibilidad, en lugar de asumirla.
4. Comparar por producto las cantidades planificadas y terminadas, y por máquina la carga programada con el plan del módulo 06. Mostrar cualquier diferencia y no presentar una animación como programación factible cuando no se haya verificado.
5. Si el programa no es factible, indicar la causa y ajustar los supuestos o incorporar la secuenciación al modelo antes de afirmar que el plan se cumple en el periodo.

No se ha validado una ejecución concreta: durante esta revisión no fue posible conectar con PostgreSQL local. Las verificaciones deben ejecutarse con el dataset activo y una ejecución guardada del usuario.

## Comprobación de la ejecución guardada

Se comprobó la ejecución `9c986a55-1945-41aa-9b70-f6168ed67be4`, escenario 2, periodo 1. El plan produce A: 23.244, B: 18.000, C: 14.000, D: 5.000 y E: 0. Con las rutas propuestas del Excel, una configuración de 40 lotes completa las 60.244 unidades en 632.802,9624 unidades de tiempo frente a una ventana común supuesta de 756.000. Las cargas calculadas coinciden con las cargas guardadas por máquina.

La ventana supone disponibilidad continua de todas las máquinas para la suma de sus capacidades regular y extraordinaria; no se han programado por separado turnos regulares y extraordinarios. Este resultado valida la secuencia bajo esos supuestos, no prueba que el calendario real sea factible. El simulador verifica cantidades, cargas y finalización antes de iniciar para el periodo elegido y rechaza configuraciones que no pasan estas comprobaciones.
