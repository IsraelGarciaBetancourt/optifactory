# Configuración de unidades

En **Configuración** se pueden declarar las unidades de tiempo y de cantidad del proyecto. La moneda permanece en dólares estadounidenses (USD), según la decisión acordada. Los usuarios con rol `viewer` pueden consultar los valores; solo `admin` puede modificarlos.

Por defecto, tiempo y cantidad aparecen como **Sin confirmar**. Las opciones son segundos, minutos u horas para tiempo y unidades, metros o kilómetros para cantidad. La configuración es compartida por el proyecto.

**Los cambios no convierten ni alteran los números del Excel, los datos importados o los resultados.** Por ejemplo, elegir horas declara que las cifras existentes de tiempo de proceso y capacidad se interpretan en horas; no divide, multiplica ni confirma que esa sea la unidad de la fuente. El tiempo de proceso y la capacidad deben estar en una escala compatible. Cambiar la unidad de cantidad también cambia la interpretación de precios y costos por cantidad, sin convertirlos.

Las nuevas ejecuciones guardan la configuración vigente al crearlas. Las referencias y simulaciones heredan la de su ejecución de origen. Una ejecución antigua sin ese registro aparece como **no registrada** y sus reportes no usan la configuración nueva para completar el dato. Los reportes Excel y PDF muestran la información guardada de cada corrida.

La pantalla y el indicador general muestran los supuestos actuales; el detalle de optimización muestra además las unidades de la corrida seleccionada. La fuente original no confirma la moneda ni las unidades físicas, por lo que deben validarse antes de presentarlas como hechos.

Para instalar el cambio en un entorno existente, aplicar las migraciones (`./scripts/migrate.sh`), actualizar y reiniciar la API y el worker, y volver a cargar la aplicación. No se requiere importar de nuevo el Excel. Si se desea que una corrida tenga unidades registradas, configurarlas y crear una nueva ejecución.
