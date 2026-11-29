# Unidades del proyecto

| Magnitud | Unidad fija |
| --- | --- |
| Moneda | Dólar estadounidense (USD) |
| Demanda, producción, ventas, lotes e inventario de cable | Metros (m) |
| Tiempo de proceso por metro de cable | Segundos por metro (s/m) |
| Capacidad por máquina y período, traslados y cambios de formato | Segundos (s) |
| Duraciones y ventana operativa del simulador 3D | Horas (h) |

Las unidades se fijan como convención de OptiFactory. Se conservan los valores numéricos del Excel. Los precios y costos por longitud se interpretan en USD/m y la tarifa de uso de una máquina en USD/s. La ficha del dataset confirma los 12 meses del caso y describe los campos de tiempo sin declarar sus unidades físicas. [Ficha del dataset](https://data.mendeley.com/datasets/ggfv832bgs/1)

## Horizonte del plan y duración simulada

El optimizador planifica 12 períodos mensuales en el caso de referencia. Las corridas nuevas verifican con el motor del 3D una ventana común de **210 h operativas por mes**, junto con los límites regular y extra de cada máquina. En el archivo de referencia, las 14 máquinas tienen una capacidad base de 529.200 s regulares (147 h) y 226.800 s extra (63 h). El 3D reproduce la secuencia guardada del mes seleccionado.

El simulador divide los segundos entre 3.600 para mostrar la duración en horas. La duración de la animación se elige aparte. Los tiempos de paradas y cambios acumulados en varias máquinas se muestran como horas-máquina. El motor también permite reproducir corridas anteriores con la configuración manual del simulador.

## Corridas guardadas

Configuración muestra los valores fijos para todos los usuarios. Una corrida base nueva guarda USD, metros y segundos. Las referencias y experimentos guardan las unidades de su corrida de origen. El registro original y los reportes de corridas antiguas conservan las unidades con que se guardaron. El simulador aplica la convención vigente a las cifras de origen al representar un plan.
