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

El optimizador planifica 12 períodos mensuales en el caso de referencia. El simulador reproduce la producción de **un mes seleccionado**. Su ventana operativa corresponde a la menor capacidad total entre las máquinas utilizadas para esa producción. En el primer mes del caso, las 14 máquinas comparten la misma capacidad base de 529.200 s regulares (147 h) y 226.800 s extra (63 h), para una ventana de 210 h.

El simulador divide los segundos entre 3.600 para mostrar la duración en horas. Por ejemplo, 898.180,8 s equivalen a 249,49 h. Con una ventana de 210 h, el cronograma simulado excede la disponibilidad en un 18,81 %. La duración de la animación se elige aparte. Los tiempos de paradas y cambios acumulados en varias máquinas se muestran como horas-máquina.

## Corridas guardadas

Configuración muestra los valores fijos para todos los usuarios. Una corrida base nueva guarda USD, metros y segundos. Las referencias y experimentos guardan las unidades de su corrida de origen. El registro original y los reportes de corridas antiguas conservan las unidades con que se guardaron. El simulador aplica la convención vigente a las cifras de origen al representar un plan.
