# Simulaciones, vista ilustrativa y reportes

## Simulador de escenarios

Una persona administradora puede partir de una ejecución optimizada completada
con instantánea completa y aplicar factores entre 0 % y 300 % a capacidad
regular, capacidad extraordinaria, precios, costo de producto, costo de máquina
y costo de inventario. Cada factor se aplica uniformemente a todos los
productos, máquinas y períodos correspondientes. El factor de precios modifica
tanto el ingreso contractual como el precio de las ventas opcionales. Los
cambios se realizan sobre una copia: no alteran el dataset ni la corrida origen.

Cada experimento guarda su identificador de origen, factores, coeficientes,
huella y versiones; usa el worker habitual y registra resultado, errores y
validación de factibilidad. Si el modelo es infactible se informa y no se
presenta como solución. Las condiciones que cambian no son históricas. Para
cambiar el escenario de demanda o la condición contractual del dataset, se
crea primero una ejecución nueva desde el optimizador.

Las comparaciones y exportaciones seleccionan corridas concretas. La interfaz
muestra las diez ejecuciones más recientes del dataset activo. Las ejecuciones
antiguas sin instantánea completa, o con versiones distintas del código del
modelo o solver, deben repetirse antes de derivar una simulación o referencia.

## Vista ilustrativa de fábrica

La vista usa el catálogo activo para presentar las etapas y asociaciones
producto-máquina, y una ejecución seleccionada del mismo dataset para mostrar
utilización agregada por período. La distribución en perspectiva es solo
didáctica: no representa ubicación física, secuencia entre máquinas, colas ni
tiempos reales. El modelo no contiene una simulación de eventos discretos.

## Exportación

Una ejecución completada puede exportarse a Excel o PDF mediante las rutas
autenticadas `/production-optimization/runs/{id}/report.xlsx` y
`/production-optimization/runs/{id}/report.pdf`. Ambos informes incluyen
identificadores, supuestos, resumen y tablas de productos, máquinas y ventas.
Excel incluye la instantánea de entrada completa disponible. El PDF incluye
las huellas y los factores de un experimento. Una corrida antigua sin
instantánea completa no obtiene datos reconstruidos de otra versión.

## Permisos

Los usuarios `viewer` pueden consultar y descargar resultados. Solo `admin`
puede importar o activar datasets y lanzar optimizaciones, referencias o
simulaciones. Tras actualizar, instalar los requisitos del backend y reiniciar
la API y el worker Celery.
