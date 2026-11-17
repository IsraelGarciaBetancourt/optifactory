# Asistente: recuperación de datos y límites

La fuente de verdad es PostgreSQL. La recuperación es estructurada: se consulta el
contenido del dataset activo y de la ejecución seleccionada mediante tablas,
columnas, filtros y operaciones permitidos. No existe un índice vectorial ni se
han creado embeddings. Un índice semántico de documentos podría añadirse si se
incorporan manuales o informes; los cálculos deben seguir en SQL.

## Flujo

1. Autenticación de administrador y validación del dataset activo y la ejecución.
2. Comprobación de límites conocidos: colas y esperas no están almacenadas; una
   recomendación de compra necesita un estudio de inversión. No se reemplazan por
   una tabla de utilización.
3. Preguntas comunes tienen un criterio fijo. Las demás se interpretan con el
   catálogo permitido, las definiciones de métricas y los identificadores de las
   fuentes. El proveedor no recibe las filas de datos.
4. Una interpretación validada se guarda en `assistant_query_plans`, vinculada al
   dataset y la ejecución. Se vuelven a consultar los datos en cada pregunta; no
   se guardan respuestas factuales en esa tabla. Las preguntas de seguimiento
   incorporan las preguntas previas a la clave de contexto.
5. Se devuelven valores y fuentes con identificadores de dataset y ejecución.
   Las consultas sin agregación incluyen siempre sus dimensiones (máquina,
   producto, período, mercado o escenario) para evitar resultados ambiguos.

## Significado de las métricas

- Utilización es uso de capacidad por máquina y período; no mide longitud de cola.
- Un promedio aritmético de utilización no equivale a utilización ponderada.
- Producción, ventas y margen del optimizador son resultados modelados.
- Las entradas del dataset pueden diferir de las capacidades o costos usados en
  un plan por sus políticas y factores. `optimization_context` permite recuperar
  los parámetros y supuestos guardados de esa ejecución.
- Una demanda de varios escenarios no debe sumarse como demanda simultánea.

## Operación

La migración `0006_assistant_query_plans` crea el registro de interpretaciones.
El arranque del contenedor API ejecuta `alembic upgrade head`. Para ejecución sin
Docker también debe aplicarse esa migración antes de iniciar la API.

El caché separa datasets y planes. El cambio de reglas de interpretación debe
incrementar `RETRIEVAL_VERSION` en `assistant_context.py`.

## Límites actuales

El modelo puede interpretar incorrectamente una pregunta nueva. Mostrar fuente,
filtros y operación permite revisar esa interpretación. Los controles evitan SQL
libre y acceso a tablas de usuarios. Las consultas recuperan hasta 50 filas o
grupos, con aviso cuando hay más. No se ofrecen recomendaciones de inversión
basadas únicamente en utilización. No se recuperan métricas del simulador 3D
como si fueran mediciones reales de colas.
