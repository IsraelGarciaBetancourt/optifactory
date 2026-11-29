# OptiFactory

Sistema web académico de apoyo a la decisión para la planificación de una
fábrica de cables eléctricos. El proyecto integra importación y validación de
Excel, almacenamiento versionado en PostgreSQL, análisis operativo/económico y
optimización MILP de producción.

El proyecto corresponde a un caso de Investigación Operativa. Los resultados
calculados representan escenarios del modelo; no son registros contables ni
ahorros comprobados de una empresa real.

## Estado actual

Los módulos funcionales actuales son:

- previsualización de archivos `.xlsx` antes de cargarlos;
- detección de las 23 tablas distribuidas en las hojas `Sets`, `Operations` y
  `Sales`;
- validación de tipos, claves, referencias, periodos y probabilidades;
- reporte de errores fatales, advertencias e información;
- carga asíncrona mediante Celery + Redis;
- materialización transaccional en tablas relacionales de PostgreSQL;
- versionado y activación de datasets;
- interfaz Next.js para previsualizar importaciones y consultar su progreso.
- productos, rutas, máquinas, tiempos y capacidades;
- demanda contractual y no contractual por escenario;
- costos, precios y márgenes directos en USD como supuesto del proyecto;
- optimización MILP con demanda contractual obligatoria, demanda opcional,
  lotes mínimos, inventario y capacidad regular/extraordinaria;
- ejecuciones asíncronas persistidas mediante Celery, Redis y PostgreSQL.
- planificación agregada de maquinaria con carga por periodo, capacidad libre,
  uso extraordinario y detección diagnóstica de cuellos de botella.
- balance de inventarios por producto y periodo, con trazabilidad de entradas,
  salidas, remanentes y costos de almacenamiento;
- comparación con una referencia simulada de solo contratos;
- experimentos de demanda, precios y costos, capacidad por máquina y periodo, y sensibilidad de la relajación lineal;
- secuencias de lotes verificadas con el motor de eventos discretos y reproducibles en el 3D;
- programación estocástica de dos etapas, evaluación Monte Carlo y exportación de resultados.

El plan integrado usa una ventana de hasta 210 horas operativas por periodo.
La secuenciación detallada por turnos de personal y la medición ambiental
requieren sus propios datos.

## Arquitectura

| Capa | Tecnología |
| --- | --- |
| Frontend | Next.js, React, TypeScript, Tailwind CSS |
| API | FastAPI, Pydantic, Uvicorn |
| Persistencia | PostgreSQL, SQLAlchemy, Alembic |
| ETL | Python, openpyxl, contrato `cable_dataset_v1` |
| Trabajos en segundo plano | Celery + Redis |
| Optimización | Pyomo + HiGHS |
| Pruebas | pytest |

El flujo principal es:

```text
XLSX → previsualización → confirmación → Redis/Celery → validación → PostgreSQL
```

La API no ejecuta la carga ni la optimización pesada dentro de la solicitud
HTTP. Devuelve un identificador y el worker procesa el trabajo de forma
independiente.

## Requisitos

- macOS o Linux
- Python 3.11 o superior
- Node.js y npm
- PostgreSQL 16
- Redis

El flujo local no utiliza Docker. PostgreSQL y Redis deben estar instalados y
ejecutándose en el equipo.

## Instalación local

Desde la raíz del repositorio:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r apps/backend/requirements.txt

cd apps/web
npm install
cd ../..

cp .env.example .env
```

Si aún no tienes los servicios instalados en macOS:

```bash
brew install postgresql@16 redis
brew services start postgresql@16
brew services start redis
```

## Base de datos

Crea el usuario y la base una sola vez:

```bash
psql postgres -c "CREATE ROLE cable_io LOGIN PASSWORD 'change_me_local';"
createdb -O cable_io cable_io
```

Si el usuario ya existe, ejecuta únicamente el comando que falte. Después,
aplica las migraciones:

```bash
./scripts/migrate.sh
```

Puedes comprobar PostgreSQL y Redis con:

```bash
./scripts/check-services.sh
```

## Ejecución

Abre cuatro terminales desde la raíz del proyecto.

Terminal 1 — API:

```bash
./scripts/start-api.sh
```

Terminal 2 — worker Celery:

```bash
./scripts/start-worker.sh
```

Terminal 3 — frontend:

```bash
cd apps/web
npm run dev
```

Terminal 4 — opcional, para revisar servicios:

```bash
./scripts/check-services.sh
```

Direcciones disponibles:

- Aplicación web: <http://localhost:3000>
- Documentación interactiva de la API: <http://localhost:8000/docs>
- Salud de la API: <http://localhost:8000/health>

Para detener PostgreSQL y Redis:

```bash
brew services stop postgresql@16
brew services stop redis
```

Los procesos de la API, el worker y Next.js se detienen con `Ctrl+C`.

## Importar un dataset

1. Abre la aplicación en `http://localhost:3000`.
2. Entra al módulo **ETL y calidad de datos**.
3. Selecciona un archivo `.xlsx`.
4. Revisa las hojas, tablas, columnas, filas de muestra y advertencias.
5. Confirma la carga.
6. Espera a que Celery termine el procesamiento.
7. Revisa el reporte de calidad y activa la versión que utilizarán los demás
   módulos.

Archivo de prueba recomendado:

```text
docs/Data_de_Prueba/Data_Short.xlsx
```

También se incluye una versión más grande en:

```text
docs/Data_de_Prueba/Data.xlsx
```

Una importación con errores fatales no se activa ni deja datos parciales
disponibles para el resto del sistema. Las advertencias no bloqueantes quedan
registradas para que puedan revisarse.

## API del módulo ETL

Las rutas de los módulos requieren un token de acceso JWT obtenido mediante
`POST /api/v1/auth/login`. `/health` y los endpoints de inicio y renovación
de sesión permanecen públicos. El rol `viewer` puede consultar y exportar; solo `admin` puede importar o activar
datasets e iniciar optimizaciones, referencias y simulaciones.

Con la API ejecutándose, los endpoints principales son:

| Método | Endpoint | Uso |
| --- | --- | --- |
| `POST` | `/api/v1/datasets/preview` | Sube un XLSX y genera una previsualización |
| `POST` | `/api/v1/dataset-imports/{id}/confirm` | Confirma y encola la importación |
| `GET` | `/api/v1/dataset-imports/{id}` | Consulta el estado de una importación |
| `GET` | `/api/v1/dataset-imports/{id}/quality` | Consulta los problemas de calidad |
| `GET` | `/api/v1/etl/overview` | Consulta datasets e importaciones recientes |
| `POST` | `/api/v1/datasets/{id}/activate` | Activa una versión válida |

Ejemplo de previsualización desde la terminal:

```bash
curl -X POST http://localhost:8000/api/v1/datasets/preview \
  -H "Authorization: Bearer <token_de_acceso>" \
  -F "file=@docs/Data_de_Prueba/Data_Short.xlsx"
```

## Pruebas

Con el entorno virtual activado:

```bash
PYTHONPATH=apps/backend pytest apps/backend/tests
```

Las pruebas del contrato verifican, entre otros puntos, que el archivo de
prueba contiene 23 tablas, 1.442 registros de origen y 7 celdas con fórmulas.

## Documentación

Consulta el [índice de documentación](docs/README.md) para encontrar guías, módulos, planes y notas de datos.

## Estructura del repositorio

```text
apps/backend/                 API, ETL, modelos, migraciones y pruebas
apps/web/                     aplicación Next.js
docs/                         documentación organizada por tema
docs/Data_de_Prueba/          archivos XLSX de prueba
scripts/                      arranque, migraciones y comprobaciones
.env.example                  variables de entorno de referencia
```

## Variables de entorno importantes

Las variables se configuran en `.env` a partir de `.env.example`:

- `DATABASE_URL`: conexión de PostgreSQL;
- `CELERY_BROKER_URL`: Redis usado como broker;
- `CELERY_RESULT_BACKEND`: backend de resultados de Celery;
- `NEXT_PUBLIC_API_BASE_URL`: URL de la API visible desde el navegador;
- `IMPORT_STORAGE_DIR`: ubicación local de archivos subidos;
- `MAX_UPLOAD_BYTES`: tamaño máximo de un archivo de importación.

No subas `.env` al repositorio ni guardes credenciales reales en el código.

## Fuente de los datos

El caso de estudio utiliza el dataset **Flow-shop manufacturer
marketing-operations data — small instance**, de Daniel Filipe Pereira,
publicado en Mendeley Data bajo licencia CC BY 4.0:

- <https://data.mendeley.com/datasets/ggfv832bgs/1>
- <https://doi.org/10.17632/ggfv832bgs.1>

El archivo contiene datos agregados de productos, máquinas, capacidades,
costos, precios y demanda por escenarios. OptiFactory interpreta las cantidades
de cable en metros, los importes en USD y los tiempos y las capacidades en segundos.
El simulador 3D muestra en horas la duración del mes seleccionado. Esta convención
conserva los valores numéricos del archivo. Consulta las [unidades del proyecto](docs/guias/CONFIGURACION_UNIDADES.md).

## Documentación adicional

- [Índice de documentación](docs/README.md)
- [Contexto funcional y arquitectura](AGENT_CONTEXT_FABRICA_CABLES_IO.md)

## Asistente de escenarios

Para hacer preguntas sobre una ejecución guardada, configura `OPENROUTER_API_KEY`
en el archivo local `.env` y reinicia la API. `OPENROUTER_MODEL` permite elegir
el modelo; el valor predeterminado es `~openai/gpt-luna-latest`. La clave se
usa únicamente en el backend y no debe compartirse ni subirse al repositorio.
Las consultas nuevas envían la pregunta, las preguntas recientes y el catálogo
con las definiciones de campos a OpenRouter. Los registros se consultan en
PostgreSQL y se presentan con su fuente. Las interpretaciones validadas se guardan
por dataset y ejecución, mientras las cifras se vuelven a consultar cada vez.
Solo los administradores pueden iniciar consultas. Para calcular condiciones
nuevas se debe ejecutar una simulación. Aplica la migración
`0006_assistant_query_plans` antes de iniciar la API; el contenedor lo hace al arrancar.
Consulta [las fuentes y límites del asistente](docs/modulos/ASISTENTE_FUENTES_Y_LIMITES.md).
