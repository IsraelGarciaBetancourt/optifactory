# Plan de implementación — Módulo ETL y calidad de datos

## 1. Objetivo

Construir el módulo que permita importar archivos `.xlsx`, reconocer sus tablas,
validar estructura y contenido, transformar los valores, cargarlos en PostgreSQL
y producir un reporte de calidad trazable.

Este módulo es la base de los demás componentes del sistema. Productos,
maquinaria, demanda, costos, optimización, escenarios y reportes consumirán
datos activados por el ETL; no leerán directamente el Excel.

| Módulo consumidor | Salida del ETL que utilizará |
|---|---|
| Gestión de productos y maquinaria | Catálogos, rutas, compatibilidades, tiempos y capacidades |
| Gestión de demanda y ventas | Precios, demanda por escenario y contratos |
| Análisis de costos y rentabilidad | Costos de producto, máquina, horas extra e inventario |
| Optimización de producción | Todas las tablas normalizadas de una versión del dataset |
| Planificación de maquinaria | Rutas, tiempos, máquinas y capacidades |
| Gestión de inventarios | Stock inicial, lotes, demanda y costo de almacenamiento |
| Simulador de escenarios | Copia versionada de los parámetros importados |
| Simulador 3D | Rutas importadas más el cronograma calculado posteriormente |
| Dashboard y reportes | Calidad de importación y resultados de módulos posteriores |

El plan se basa en el archivo de prueba:

```text
docs/Data_de_Prueba/Data_Short.xlsx
```

La muestra es pequeña. El diseño debe soportar el archivo real de
aproximadamente 200 MB sin cargar el libro completo en memoria.

## Estado de implementación

La primera entrega funcional del backend ya cubre el contrato `v1`, la
inspección de las 23 tablas OOXML, la extracción en streaming por hoja, las
validaciones de tipos, claves, referencias, periodos y probabilidades, el
staging trazable en PostgreSQL, la tarea Celery y los endpoints de
previsualización, confirmación y reporte de calidad.

La carga conserva el origen transformado en `dataset_records` únicamente como
staging y auditoría. Después de superar todas las validaciones, el mismo trabajo
materializa el dataset dentro de una transacción en 23 tablas relacionales de
dominio. Todas están versionadas mediante `dataset_id` y son la fuente oficial
para los módulos de optimización.

## 2. Resultado esperado para el usuario

El flujo visible será:

1. El usuario selecciona un archivo `.xlsx`.
2. La API guarda el archivo de manera segura y devuelve una previsualización:
   tablas, columnas, tipos transformados y las primeras diez filas de cada tabla.
3. El usuario revisa la previsualización y confirma explícitamente la carga.
4. Solo tras la confirmación, un worker Celery procesa el archivo en segundo plano.
5. El usuario puede abandonar la página y consultar el trabajo después.
6. El sistema muestra tablas detectadas, filas procesadas, advertencias y
   errores por hoja, tabla, fila y campo.
7. Si no existen errores fatales, el dataset se activa de forma atómica.
8. Si existen errores fatales, ningún dato parcial queda disponible para los
   módulos posteriores.

```mermaid
flowchart LR
    U[Archivo XLSX] --> A[API: carga por streaming]
    A --> P[Previsualización y aprobación]
    P --> R[(Registro de importación)]
    P --> Q[Redis / Celery tras confirmar]
    Q --> M[Inspección OOXML]
    M --> E[Extracción por hoja y lotes]
    E --> V[Transformación y validación]
    V --> S[(Tablas staging)]
    S --> D{¿Errores fatales?}
    D -->|Sí| F[Importación fallida + reporte]
    D -->|No| P[(Dataset PostgreSQL activo)]
    P --> C[Módulos 2–10]
```

## 3. Perfil verificado del archivo de prueba

### 3.1. Características físicas

| Propiedad | Valor observado |
|---|---:|
| Formato | XLSX / OOXML comprimido |
| Tamaño físico | 68,568 bytes |
| Tamaño OOXML descomprimido | 331,959 bytes |
| Hojas | 3 |
| Tablas de Excel | 23 |
| Registros de datos | 1,442 |
| Celdas con fórmula | 7 |
| Celdas nulas dentro de las tablas | 0 |
| Duplicados en claves naturales propuestas | 0 |
| Referencias foráneas inexistentes | 0 |
| SHA-256 de la muestra revisada | `7c8c2367588a328cbb8a90d3f962dcb2c50bbb625ff244e611d2626def482370` |

Las hojas contienen varias tablas horizontales. No se debe interpretar cada
hoja como una única tabla rectangular. La extracción debe usar los nombres y
rangos de las tablas definidas dentro del XLSX, no posiciones rígidas como
`A1:D169`.

### 3.2. Hoja `Sets`

| Tabla XLSX | Filas | Columnas y tipos observados |
|---|---:|---|
| `Products` | 5 | `Product: texto` |
| `Markets` | 2 | `Market: texto` |
| `Customers` | 1 | `Customer: texto` |
| `Periods` | 1 | `N_periods: entero` |
| `Products_Markets` | 8 | `Product: texto`, `Market: texto` |
| `Customers_Markets` | 1 | `Customer: texto`, `Market: texto` |
| `Products_Customers` | 5 | `Product: texto`, `Customer: texto` |
| `Machines` | 14 | `Machine: entero en la muestra` |
| `Stages` | 13 | `Stage: entero` |
| `Products_Stages` | 32 | `Product: texto`, `Stage: entero`, `Order: entero` |
| `Products_Machines` | 32 | `Product: texto`, `Machine: entero en la muestra` |
| `Contracts` | 5 | `Contract: texto`, `Flexibility: decimal` |
| `Scenarios` | 6 | `Scenarios: entero`, `Probability: decimal` |

### 3.3. Hoja `Operations`

| Tabla XLSX | Filas | Columnas y tipos observados |
|---|---:|---|
| `Op_Capacities` | 168 | `Machine: entero`, `Period: entero`, `Regular time: entero`, `Overtime: entero` |
| `Op_Times_Costs` | 32 | `Product: texto`, `Machine: entero`, `Production time: decimal` |
| `Op_Overtime_Costs` | 14 | `Machine: entero`, `Cost: decimal`, `Incremental cost: decimal` |
| `Op_Products_Lots_Costs` | 5 | `Product: texto`, `Minimum lot size: entero (predeterminado 0 si no viene)`, `Cost: decimal`, `Initial_end_stock: entero` |
| `Op_Holding_Costs` | 1 | `Holding cost: decimal` |

### 3.4. Hoja `Sales`

| Tabla XLSX | Filas | Columnas y tipos observados |
|---|---:|---|
| `Details_NonContract_Demands` | 96 | `Product: texto`, `Market: texto`, `Period: entero`, `Sales price: decimal` |
| `Sales_NonContract_Demands` | 576 | `Product: texto`, `Market: texto`, `Period: entero`, `Scenario: entero`, `Demand: entero` |
| `Forecast_Contract_Demands` | 60 | `Product: texto`, `Customer: texto`, `Period: entero`, `Forecast: entero`, `Market: texto`, `Base Sales Price: decimal` |
| `Sales_Contract_Demands` | 360 | `Product: texto`, `Customer: texto`, `Period: entero`, `Scenario: entero`, `Demand: entero`, `Market: texto` |
| `Discount` | 5 | `Contract: texto`, `Customer: texto`, `Flexibility: decimal`, `Discount: decimal` |

### 3.5. Destinos y claves naturales propuestas

Todas las claves `UNIQUE` incluirán también `dataset_id` para permitir varias
versiones del mismo caso.

| Tabla XLSX | Tabla PostgreSQL | Clave natural dentro del dataset |
|---|---|---|
| `Products` | `products` | `product_code` |
| `Markets` | `markets` | `market_code` |
| `Customers` | `customers` | `customer_code` |
| `Periods` | campo `planning_periods` de `datasets` | un valor por dataset |
| `Products_Markets` | `product_markets` | producto + mercado |
| `Customers_Markets` | `customer_markets` | cliente + mercado |
| `Products_Customers` | `product_customers` | producto + cliente |
| `Machines` | `machines` | `machine_code` |
| `Stages` | `stages` | `stage_number` |
| `Products_Stages` | `product_routes` | producto + etapa; producto + orden también debe ser único |
| `Products_Machines` | `product_machines` | producto + máquina |
| `Contracts` | `contract_flexibilities` | contrato + flexibilidad |
| `Scenarios` | `demand_scenario_probabilities` | escenario |
| `Op_Capacities` | `machine_period_capacities` | máquina + periodo |
| `Op_Times_Costs` | `product_machine_times` | producto + máquina |
| `Op_Overtime_Costs` | `machine_costs` | máquina |
| `Op_Products_Lots_Costs` | `product_costs` | producto |
| `Op_Holding_Costs` | `holding_cost_parameters` | un valor por dataset |
| `Details_NonContract_Demands` | `sales_prices` | producto + mercado + periodo |
| `Sales_NonContract_Demands` | `market_demand` | producto + mercado + periodo + escenario |
| `Forecast_Contract_Demands` | `customer_forecasts` | producto + cliente + periodo |
| `Sales_Contract_Demands` | `contract_demand` | producto + cliente + periodo + escenario |
| `Discount` | `contract_terms` | contrato + cliente + flexibilidad |

### 3.6. Hallazgos que afectan al diseño

- Las seis probabilidades valen `0.17`; su suma es `1.02`. El ETL debe guardar
  el valor original, generar el valor normalizado para cálculos y registrar una
  advertencia de calidad.
- Hay siete celdas con fórmulas: seis probabilidades de escenario y el costo de
  almacenamiento. Se debe importar el valor calculado guardado en el libro y
  conservar como metadato que el origen era una fórmula.
- Los códigos de máquina son numéricos en la muestra, pero son identificadores.
  En PostgreSQL deben almacenarse como texto para no perder posibles ceros
  iniciales o códigos alfanuméricos del archivo real.
- Los encabezados no expresan todas las unidades. El ETL no debe convertir ni
  rotular tiempos y costos como horas, segundos, dólares o soles sin una
  confirmación documental.
- Los decimales de Excel son números binarios y pueden aparecer como
  `1.7944999999999995`. La transformación debe usar `Decimal` y una escala
  definida, sin depender de `float` para datos económicos.
- `docs/Data_de_Prueba/Data.xlsx` no incluye la columna `Minimum lot size` en
  `Op_Products_Lots_Costs`. El contrato v1 mantiene la columna en la tabla
  normalizada y asigna `0` a cada fila, registrando la regla
  `OPTIONAL_COLUMN_DEFAULTED` como advertencia no bloqueante.
- La misma revisión detectó una inconsistencia independiente: varias tablas
  de ventas referencian el mercado `#2`, pero el catálogo `Markets` del libro
  solo declara `#1`, `#3`, `#4`, `#5` y `#6`. El ETL la reporta como
  `UNKNOWN_REFERENCE` fatal para evitar cargar datos que no podrían enlazarse
  con el catálogo; debe corregirse el XLSX o confirmarse una regla de negocio
  antes de activar esa versión.
- Las cantidades de filas de `Data_Short.xlsx` son solo un perfil de referencia.
  Si el archivo real trae más filas, `UNEXPECTED_ROW_COUNT` se registra como
  información no bloqueante, no como advertencia de calidad.

## 4. Contrato de extracción

### 4.1. Tablas obligatorias

Las 23 tablas anteriores forman el contrato inicial. El inspector debe buscar
los nombres de tabla en la metadata OOXML del libro y comprobar:

- existencia de las hojas `Sets`, `Operations` y `Sales`;
- existencia de cada tabla obligatoria en la hoja esperada;
- encabezados exactos o variantes explícitamente versionadas; la variante de
  `Op_Products_Lots_Costs` sin `Minimum lot size` es válida y se completa con
  `0`, dejando una advertencia visible en el reporte de calidad;
- rango válido, sin solapamientos indebidos;
- número de columnas esperado;
- ausencia de encabezados vacíos o duplicados.

No se deben codificar como fuente de verdad los rangos observados. Una tabla
puede crecer de `A1:D169` a `A1:D500000` y debe seguir siendo reconocida por su
nombre y encabezados.

### 4.2. Versionado del contrato

Crear una definición declarativa por versión, por ejemplo:

```text
apps/backend/app/etl/contracts/cable_dataset_v1.py
```

Cada definición contendrá:

- hoja esperada;
- nombre de tabla XLSX;
- encabezados y alias permitidos;
- tipos lógicos;
- columnas obligatorias;
- clave natural;
- referencias a catálogos;
- reglas de nulabilidad, dominio y rango;
- tabla destino.

Si el archivo real cambia columnas o nombres, se añadirá una nueva versión del
contrato. No se modificará silenciosamente la interpretación de importaciones
anteriores.

## 5. Estrategia técnica para archivos de 200 MB

### 5.0. Dependencias previstas

| Paquete | Uso |
|---|---|
| `openpyxl` | Lectura de celdas en modo `read_only` y `data_only` |
| `polars` | Transformaciones y validaciones vectorizadas por lote |
| `defusedxml` | Lectura defensiva de metadata OOXML |
| `python-multipart` | Recepción del archivo mediante FastAPI |
| `psycopg` | Carga masiva con `COPY` |
| `SQLAlchemy` + `Alembic` | Modelos y migraciones |
| `Celery` + `Redis` | Ejecución asíncrona y cola |
| `pytest` | Pruebas unitarias, integración y regresión |

No se necesita pandas para el flujo principal. Evitarlo reduce copias de datos
y ayuda a mantener controlado el consumo de memoria.

### 5.1. Recepción del archivo

- Usar `UploadFile` de FastAPI y copiar en bloques a una ruta privada, por
  ejemplo `var/imports/{import_id}/source.xlsx`.
- Calcular SHA-256 durante la copia, sin volver a leer el archivo completo.
- No usar `await file.read()` sin tamaño: cargaría los 200 MB en memoria.
- Configurar un límite de tamaño explícito, inicialmente 300 MB o el valor
  confirmado para el caso real.
- Verificar espacio libre antes de aceptar la importación.
- Enviar a Celery solamente `import_id`; nunca enviar los bytes del Excel por
  Redis.

### 5.2. Inspección segura del XLSX

Antes de abrir celdas:

- verificar firma ZIP y estructura OOXML;
- rechazar archivos cifrados o corruptos;
- limitar número de entradas, tamaño total descomprimido y razón de compresión
  para reducir riesgo de ZIP bomb;
- comprobar nombres de hojas, tablas y rangos desde `workbook.xml`, relaciones
  y `xl/tables/*.xml`;
- registrar tamaño comprimido, tamaño descomprimido estimado, hash y versión de
  contrato detectada.

### 5.3. Lectura por streaming

Implementación recomendada:

1. Leer la metadata OOXML con `zipfile` y un parser XML seguro para obtener los
   rangos de las 23 tablas.
2. Abrir el libro con `openpyxl` en `read_only=True` y `data_only=True`.
3. Recorrer cada hoja una sola vez y repartir las celdas entre las tablas cuyos
   rangos correspondan a la fila actual.
4. Transformar y validar en lotes configurables, inicialmente de 5,000 a
   20,000 filas.
5. Usar Polars sobre cada lote para conversiones y reglas vectorizadas cuando
   resulte útil.
6. Insertar con `psycopg COPY` en tablas de staging, evitando un `INSERT` por
   fila.

No se abrirá una vez el libro por cada tabla ni se convertirá una hoja completa
a pandas. Para la muestra esto sería aceptable, pero en 200 MB provocaría
lecturas repetidas y consumo innecesario de memoria.

### 5.4. Fórmulas

- Importar el valor calculado almacenado en el XLSX (`data_only=True`).
- Detectar mediante OOXML qué celdas contenían fórmulas.
- Guardar `source_was_formula`, la fórmula original cuando sea seguro y el
  valor calculado.
- Generar error si una fórmula no tiene valor calculado en caché, porque Python
  no debe ejecutar fórmulas de Excel.
- Nunca ejecutar macros, enlaces externos ni contenido activo.

### 5.5. Objetivos de rendimiento iniciales

Los límites definitivos se fijarán después de medir el archivo real. Como
punto de partida:

- memoria máxima del worker: menor a 1 GB durante la importación;
- una sola importación grande concurrente en desarrollo;
- progreso basado en filas realmente extraídas respecto de los rangos
  conocidos, no porcentajes inventados;
- archivos temporales eliminados solo después de persistir resultados y
  conservar el original según la política de auditoría;
- importación reanudable o reiniciable de forma idempotente por `import_id`.

## 6. Modelo de persistencia del ETL

### 6.1. Control y auditoría

#### `dataset_imports`

- `id` UUID;
- `original_filename`;
- `stored_path`;
- `sha256`;
- `file_size_bytes`;
- `status`: `uploaded`, `queued`, `inspecting`, `extracting`, `validating`,
  `loading`, `succeeded`, `failed`;
- `contract_version`;
- `created_at`, `started_at`, `finished_at`;
- `error_code`, `error_message` sanitizado;
- `source_metadata` JSONB.

#### `import_blocks`

Una fila por tabla XLSX:

- `import_id`, `sheet_name`, `source_table_name`, `source_range`;
- `rows_declared`, `rows_extracted`, `rows_valid`, `rows_rejected`;
- `status`, `started_at`, `finished_at`;
- `column_profile` JSONB.

#### `import_validation_issues`

- `import_id`, `block_id`;
- `severity`: `info`, `warning`, `error`, `fatal`;
- `rule_code` estable;
- `source_row`, `source_column`, `raw_value` truncado;
- `message` comprensible;
- `details` JSONB para valores técnicos no sensibles.

#### `datasets`

- identifica una versión válida e inmutable del conjunto de datos;
- referencia su importación de origen;
- permite seleccionar cuál versión está activa;
- evita que un escenario modifique los datos originales.

### 6.2. Staging

Crear tablas de staging asociadas a `import_id`. Deben incluir:

- número de fila de origen;
- valor original por columna cuando sea necesario;
- valor transformado;
- indicador de fórmula;
- estado de validación.

La carga a tablas finales se realiza en una transacción después de superar las
validaciones fatales. Un reintento debe limpiar o reutilizar únicamente el
staging del mismo `import_id`, sin duplicar un dataset válido.

### 6.3. Tablas de dominio

La migración `0002_normalized_domain` crea:

- catálogos: `products`, `markets`, `customers`, `periods`, `machines`,
  `stages`, `contracts`, `scenarios`;
- relaciones: `product_markets`, `customer_markets`, `product_customers`,
  `product_stages`, `product_machines`;
- operaciones: `machine_capacities`, `operation_times`, `overtime_costs`,
  `product_lot_costs`, `holding_costs`;
- ventas: `non_contract_prices`, `non_contract_demands`,
  `contract_forecasts`, `contract_demands`, `contract_discounts`.

Todas conservan `dataset_id`; sus claves primarias compuestas representan las
claves naturales y sus claves foráneas impiden referencias inconsistentes.

## 7. Mapeo de tipos recomendado

| Tipo lógico | PostgreSQL | Observación |
|---|---|---|
| Códigos de producto, mercado, cliente, máquina y contrato | `VARCHAR` o `TEXT` | No tratarlos como cantidades aunque Excel los guarde como números |
| Periodo, escenario, etapa y orden | `SMALLINT` | Validar enteros positivos y dominio permitido |
| Demanda, pronóstico, inventario, lote y capacidad | `NUMERIC(20,6)` | La muestra usa enteros, pero el contrato no debe truncar decimales válidos sin confirmación |
| Tiempos de proceso | `NUMERIC(20,8)` | Unidad todavía no confirmada |
| Costos, precios, descuentos y flexibilidad | `NUMERIC(20,10)` | Convertir mediante `Decimal`, no `float` |
| Probabilidad original/normalizada | `NUMERIC(20,12)` | Guardar ambos valores |
| Metadatos variables | `JSONB` | Solo para auditoría y datos no relacionales |

La precisión final debe confirmarse con el archivo real y el significado de las
unidades. Los valores originales no se deben redondear destructivamente.

## 8. Reglas de calidad

### 8.1. Errores fatales

- archivo no XLSX, corrupto, cifrado o con estructura insegura;
- falta una hoja o tabla obligatoria;
- falta una columna obligatoria;
- encabezados duplicados;
- tipo imposible de convertir;
- claves naturales duplicadas;
- referencias a producto, máquina, mercado, cliente, etapa o escenario
  inexistentes;
- periodo fuera del horizonte declarado;
- valores negativos donde el dominio no los permite;
- probabilidad fuera de `0..1`, suma no positiva o desviación respecto de `1`
  superior al umbral normalizable definido por el contrato;
- fórmula sin valor calculado;
- número de filas extraídas diferente al rango declarado por la tabla.

Un error fatal impide activar el dataset completo.

### 8.2. Advertencias

- suma de probabilidades distinta de `1`, pero dentro del umbral permitido para
  normalización documentada;
- valores provenientes de fórmulas;
- columnas adicionales no reconocidas;
- diferencias respecto de los conteos conocidos de la instancia corta;
- unidades todavía desconocidas;
- reimportación de un archivo con el mismo SHA-256;
- espacios, mayúsculas o representaciones que fueron normalizadas sin cambiar
  el significado.

### 8.3. Reglas verificadas para esta instancia

- 5 productos, 2 mercados, 1 cliente, 14 máquinas, 13 etapas, 12 periodos y
  6 escenarios;
- 168 capacidades máquina-periodo;
- 32 tiempos producto-máquina;
- 96 precios producto-mercado-periodo;
- 576 demandas no contractuales por escenario;
- 60 pronósticos contractuales;
- 360 demandas contractuales por escenario;
- periodos dentro de `1..12`;
- escenarios dentro de `1..6`;
- suma original de probabilidades `1.02` y normalización documentada.

Estos conteos pertenecen a la instancia corta verificada. Para el archivo real
deben configurarse como perfil esperado por versión, no quedar dispersos como
constantes dentro del código.

## 9. Organización propuesta del código

```text
apps/backend/app/
├── api/v1/
│   └── dataset_imports.py
├── models/
│   ├── dataset.py
│   └── import_job.py
├── schemas/
│   └── dataset_import.py
├── etl/
│   ├── contracts/
│   │   └── cable_dataset_v1.py
│   ├── inspection/
│   │   ├── xlsx_security.py
│   │   └── ooxml_metadata.py
│   ├── extraction/
│   │   ├── workbook_stream.py
│   │   └── batch.py
│   ├── transformation/
│   │   ├── decimal_casts.py
│   │   └── normalizers.py
│   ├── validation/
│   │   ├── structural.py
│   │   ├── domains.py
│   │   └── relationships.py
│   ├── loading/
│   │   ├── staging.py
│   │   └── activation.py
│   └── service.py
└── tasks/
    └── dataset_import.py
```

La lógica de extracción y validación debe poder probarse sin FastAPI ni
Celery. La tarea Celery solo orquesta fases, persistencia de estado y manejo de
errores.

## 10. API mínima

### `POST /api/v1/datasets/preview`

- recibe `multipart/form-data`;
- transmite el archivo a disco por bloques;
- crea un `dataset_imports` con estado `awaiting_confirmation`;
- devuelve las tablas detectadas, sus columnas y hasta diez filas transformadas
  por tabla;
- informa versiones anteriores con el mismo SHA-256 y cuál está activa;
- no encola ningún trabajo.

### `POST /api/v1/dataset-imports/{import_id}/confirm`

- comprueba que la previsualización sigue pendiente de aprobación;
- bloquea archivos duplicados salvo que el usuario autorice explícitamente
  `force_duplicate=true`;
- cambia el estado a `queued`;
- encola únicamente `import_id` y responde `202 Accepted`.

### `GET /api/v1/dataset-imports/{import_id}`

Devuelve estado, fase actual, tablas procesadas, filas procesadas y mensaje
sanitizado.

### `GET /api/v1/dataset-imports/{import_id}/quality`

Devuelve resumen y listado paginado de problemas, con filtros por hoja, tabla,
gravedad y regla.

### `GET /api/v1/datasets`

Lista datasets válidos, versión, origen, fecha, hash y estado activo.

### `POST /api/v1/datasets/{dataset_id}/activate`

Activa explícitamente una versión válida. Puede omitirse si la política inicial
activa automáticamente la primera importación correcta.

## 11. Plan de construcción

### Fase ETL-0 — Contrato y benchmark

- convertir el perfil de las 23 tablas en contratos declarativos;
- confirmar la estructura del archivo real sin copiar datos sensibles a las
  pruebas;
- registrar unidades conocidas, desconocidas y supuestas;
- medir tiempo, memoria y tamaño descomprimido con el archivo real;
- fijar límites de carga y tamaño de lote a partir de esas mediciones.

**Salida:** contrato `v1`, perfil reproducible y criterio de rendimiento.

### Fase ETL-1 — Persistencia y estados

- crear migraciones para `dataset_imports`, `import_blocks`,
  `import_validation_issues` y `datasets`;
- modelar estados y transiciones permitidas;
- almacenar hash, archivo, metadata y errores sanitizados;
- añadir recuperación de trabajos interrumpidos.

**Salida:** una importación puede registrarse y consultarse aunque todavía no
extraiga datos.

### Fase ETL-2 — Inspector XLSX

- validar seguridad y estructura ZIP/OOXML;
- descubrir hojas, nombres de tablas, rangos y encabezados;
- identificar fórmulas y valores en caché;
- comparar la estructura con el contrato `v1`;
- generar problemas estructurales por código de regla.

**Salida:** reporte de estructura para `Data_Short.xlsx` sin cargar PostgreSQL.

### Fase ETL-3 — Extracción y transformación por lotes

- implementar recorrido único por hoja;
- convertir identificadores a texto preservando el valor;
- convertir decimales con `Decimal`;
- adjuntar hoja, tabla y fila de origen;
- producir lotes de tamaño configurable;
- escribir pruebas unitarias por tipo y tabla.

**Salida:** las 1,442 filas de la muestra se extraen con valores y trazabilidad
correctos.

### Fase ETL-4 — Validación de calidad

- validar nulidad, tipos, rangos y no negatividad;
- validar claves naturales y relaciones entre tablas;
- validar periodos, escenarios y combinaciones esperadas;
- conservar y normalizar probabilidades;
- separar advertencias de errores fatales;
- generar resumen por bloque.

**Salida:** el archivo de prueba produce cero errores fatales y una advertencia
por la suma `1.02`, además de informar las fórmulas detectadas.

### Fase ETL-5 — Staging y activación transaccional

- cargar lotes mediante PostgreSQL `COPY`;
- verificar conteos de staging contra extracción;
- mover datos válidos a tablas de dominio en una transacción;
- crear un `dataset_id` inmutable;
- impedir duplicados ante reintentos;
- no activar importaciones con errores fatales.

**Salida:** PostgreSQL contiene una versión trazable y consultable del dataset.

### Fase ETL-6 — Celery y API

- implementar upload por streaming;
- encolar únicamente `import_id`;
- persistir fase, conteos y progreso medido;
- manejar timeout, archivo ausente, worker caído y reintento idempotente;
- implementar endpoints de estado y calidad.

**Salida:** el usuario puede cargar, navegar, recargar y volver al resultado de
la importación.

### Fase ETL-7 — Interfaz web

- formulario de carga con extensión y tamaño visibles;
- tarjeta de trabajo activo con fase real;
- resumen de tablas y conteos;
- filtros de errores y advertencias;
- acciones para reintentar, descargar reporte y abrir el dataset válido;
- aviso explícito cuando una importación no fue activada.

**Salida:** flujo completo demostrable desde Next.js.

### Fase ETL-8 — Pruebas de volumen y endurecimiento

- generar una fixture grande sintética sin datos privados;
- medir memoria, CPU, tiempo, disco temporal y velocidad de `COPY`;
- probar archivo corrupto, ZIP bomb simulado, columnas faltantes, duplicados,
  referencias inválidas y fórmulas sin caché;
- probar caída del worker y repetición de una tarea;
- documentar límites reales y procedimiento de recuperación.

**Salida:** evidencia de que el diseño procesa el volumen real dentro de los
recursos del equipo.

## 12. Estrategia de pruebas

### Unitarias

- detección de rangos y tablas OOXML;
- conversión de cada tipo lógico;
- normalización de identificadores y probabilidades;
- reglas de calidad con mensajes estables;
- clasificación `warning`, `error` y `fatal`.

### Integración

- `Data_Short.xlsx` completo hacia una PostgreSQL de prueba;
- conteos exactos de las 23 tablas;
- claves y relaciones correctas;
- reimportación con el mismo hash;
- rollback cuando una tabla falla;
- tarea Celery que persiste resultado y estado.

### Rendimiento

- fixture con millones de filas o tamaño cercano a 200 MB;
- una pasada por hoja;
- consumo de memoria acotado;
- lotes y `COPY` medidos;
- dos importaciones concurrentes para confirmar el límite configurado.

## 13. Criterios de aceptación del módulo ETL

- [ ] Acepta `.xlsx` sin cargar todo el archivo en RAM.
- [ ] Detecta las 3 hojas y las 23 tablas por metadata, no por rangos fijos.
- [ ] Extrae exactamente las 1,442 filas de la muestra.
- [ ] Preserva archivo, hash, tabla y fila de origen.
- [ ] Usa tipos decimales seguros para costos, precios y probabilidades.
- [ ] Detecta las 7 celdas con fórmula y usa valores calculados existentes.
- [ ] Conserva probabilidades originales y genera valores normalizados.
- [ ] Detecta claves duplicadas y referencias inexistentes.
- [ ] No activa datos parciales cuando hay errores fatales.
- [ ] Carga PostgreSQL por lotes y de forma transaccional.
- [ ] Es idempotente ante reintentos del mismo `import_id`.
- [ ] Ejecuta la importación grande en Celery y persiste el estado.
- [ ] La UI muestra reportes por hoja, tabla, fila, campo y gravedad.
- [ ] Se ha medido con un archivo cercano al volumen real de 200 MB.
- [ ] Los módulos posteriores consumen `dataset_id`, no el archivo Excel.

## 14. Fuera del alcance de esta etapa

- ejecutar el modelo de optimización;
- crear escenarios editables;
- calcular rentabilidad o ahorros;
- construir el cronograma o simulador 3D;
- deducir unidades monetarias o temporales no confirmadas;
- ejecutar fórmulas, macros o enlaces externos del Excel.

Una vez cumplidos los criterios anteriores, el siguiente módulo puede construir
los catálogos de productos y maquinaria sobre un dataset importado, válido e
inmutable.
