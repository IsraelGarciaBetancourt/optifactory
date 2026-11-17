# Simulaciones, simulador 3D y reportes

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

## Simulador 3D de fábrica

La maqueta muestra una simulación de eventos de lotes con reloj virtual. El ETL
reconoce opcionalmente las hojas `Sim_Parametros`, `Sim_Productos`, `Sim_Rutas`,
`Sim_Maquinas`, `Sim_Traslados`, `Sim_Materiales` y `Sim_Consumos`, valida su
coherencia con las tablas originales y guarda los datos con la versión importada.
El módulo precarga esos datos y permite revisar productos, cantidades, lotes,
llegadas y asignaciones antes de comenzar. Los libros antiguos sin esas hojas
siguen funcionando con configuración manual.

Las asignaciones, ubicaciones, llegadas y materiales del archivo de ejemplo
son supuestos propuestos que deben validarse con la fábrica. Los tiempos de
proceso deben coincidir con `Op_Times_Costs`; las máquinas asignadas deben estar
relacionadas con el producto y cada traslado debe conectar etapas consecutivas.

Los lotes entran periódicamente, viajan entre operaciones y esperan en una
cola FIFO compartida por máquina. Cada máquina atiende un lote a la vez y el
tiempo de operación es el coeficiente producto–máquina del catálogo multiplicado
por la cantidad del lote. Se muestran el tiempo simulado, lotes ingresados y
terminados, máquinas ocupadas y colas; los controles permiten pausar y cambiar
la velocidad. La cantidad final puede dar lugar a un último lote parcial.

Por defecto, la simulación supone material suficiente para el plan; el optimizador
no calcula compras ni disponibilidad de materias primas. Opcionalmente se puede
activar el límite de materiales del archivo: si el stock es insuficiente, el lote
espera material. Se usa el tiempo de cada tramo
importado y el traslado general para la entrada o para tramos cuya asignación
fue modificada. No hay reposición de materiales. La simulación admite hasta
500 lotes y se ejecuta en la pantalla actual; no se guarda ni continúa al salir
o recargar. No modela turnos, averías, límites de cola ni calendarios de capacidad. Una ejecución
del optimizador aporta cifras agregadas de referencia y no se convierte
automáticamente en un cronograma. Los equipos, transportadores y movimientos
son una representación virtual. La lista permite consultar estados cuando no
hay WebGL. Los modelos proceden de Kenney Factory Kit 3.0, con licencia CC0;
la licencia se incluye junto a los archivos utilizados.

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
