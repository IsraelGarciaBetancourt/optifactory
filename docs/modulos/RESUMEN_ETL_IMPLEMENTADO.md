# Resumen del ETL implementado

## 1. Propósito

El módulo ETL (Extract, Transform, Load) recibe archivos `.xlsx`, valida su
estructura y calidad, transforma sus valores y genera una versión normalizada
del dataset en PostgreSQL. Los módulos de optimización no consumen directamente
el Excel: utilizan únicamente el dataset relacional activo.

El contrato actual es `cable_dataset_v1` y contempla las tres hojas del modelo:

- `Sets`;
- `Operations`;
- `Sales`.

El contrato reconoce 23 tablas de Excel y sus destinos relacionales en
PostgreSQL.

## 2. Flujo funcional

```text
Seleccionar XLSX
      ↓
Inspección segura y previsualización
      ↓
Confirmación explícita del usuario
      ↓
Cola Redis + worker Celery
      ↓
Extracción y transformación por filas
      ↓
Validación de estructura, tipos, claves y referencias
      ↓
Staging auditable en dataset_records
      ↓
Materialización transaccional en tablas normalizadas
      ↓
Dataset versionado y activable
```

Si existe un error fatal, el dataset no se materializa ni se activa. Los datos
de staging y el reporte de calidad se conservan para auditoría.

## 3. Previsualización

Antes de enviar el archivo al worker, la interfaz muestra:

- hojas y tablas detectadas;
- rango físico de cada tabla;
- nombre de la tabla normalizada de destino;
- columnas y tipos lógicos;
- hasta las primeras 10 filas transformadas;
- celdas detectadas como fórmulas;
- advertencias de duplicidad y compatibilidad del contrato.

La previsualización no modifica PostgreSQL. La carga comienza únicamente cuando
el usuario confirma explícitamente.

## 4. Extracción y transformación

La extracción utiliza `openpyxl` en modo `read_only` y recorre las hojas sin
cargar el libro completo en memoria. El procesamiento se ejecuta en lotes y
recibe únicamente el `import_id` en Celery; el archivo no viaja dentro de
Redis.

Las transformaciones principales son:

- códigos de productos, mercados, clientes y máquinas se guardan como texto;
- enteros positivos se validan como enteros mayores que cero;
- costos, precios, tiempos, demanda e inventario se convierten usando
  `Decimal`;
- valores monetarios y cantidades negativas se rechazan;
- probabilidades deben estar entre `0` y `1`;
- se eliminan espacios innecesarios en códigos;
- se conserva el origen de las celdas calculadas mediante `formula_columns`.

Las fórmulas de Excel no se ejecutan en Python. Se importa el valor calculado
almacenado en el archivo y se registra que la celda provenía de una fórmula.

## 5. Validaciones de calidad

### Errores fatales

Bloquean la materialización del dataset:

- tabla obligatoria ausente;
- encabezados incompatibles;
- valores con tipo inválido;
- claves naturales duplicadas;
- referencias a catálogos inexistentes;
- periodos fuera del horizonte definido;
- fórmula sin valor calculado en caché;
- suma de probabilidades no válida.

### Advertencias

No bloquean la carga, pero quedan registradas:

- archivo con el mismo SHA-256 cargado anteriormente;
- columna opcional completada con un valor predeterminado;
- probabilidades normalizadas para que sumen `1`.

### Información

Documenta condiciones esperadas o trazabilidad:

- valor importado desde una fórmula;
- cantidad de filas distinta al archivo corto de referencia;
- volumen real mayor al perfil de `Data_Short.xlsx`.

El reporte del frontend agrupa las incidencias repetidas por regla, tabla y
valor. Por ejemplo, cientos de referencias a un mismo mercado se muestran como
una causa consolidada, con su desglose por tabla. También se pueden consultar
hasta 100 ejemplos individuales.

## 6. Tablas de staging y normalizadas

### Staging y auditoría

Las tablas de control conservan el origen de cada importación:

- `dataset_imports`: archivo, SHA-256, estado, progreso y errores generales;
- `import_blocks`: tablas, rangos y filas procesadas;
- `import_validation_issues`: incidencias por severidad, tabla, fila y columna;
- `dataset_records`: payload transformado por fila, clave natural y fórmulas.

### Dominio normalizado

Después de superar las validaciones, se cargan las tablas relacionales de
dominio, entre ellas:

| Origen XLSX | Tabla PostgreSQL |
|---|---|
| `Products` | `products` |
| `Markets` | `markets` |
| `Customers` | `customers` |
| `Periods` | `periods` |
| `Products_Markets` | `product_markets` |
| `Customers_Markets` | `customer_markets` |
| `Products_Customers` | `product_customers` |
| `Machines` | `machines` |
| `Stages` | `stages` |
| `Products_Stages` | `product_stages` |
| `Products_Machines` | `product_machines` |
| `Contracts` | `contracts` |
| `Scenarios` | `scenarios` |
| `Op_Capacities` | `machine_capacities` |
| `Op_Times_Costs` | `operation_times` |
| `Op_Overtime_Costs` | `overtime_costs` |
| `Op_Products_Lots_Costs` | `product_lot_costs` |
| `Op_Holding_Costs` | `holding_costs` |
| `Details_NonContract_Demands` | `non_contract_prices` |
| `Sales_NonContract_Demands` | `non_contract_demands` |
| `Forecast_Contract_Demands` | `contract_forecasts` |
| `Sales_Contract_Demands` | `contract_demands` |
| `Discount` | `contract_discounts` |

Todas las filas normalizadas incluyen `dataset_id`. Esto permite conservar
varias versiones sin mezclar datos entre archivos.

## 7. Versionado y duplicidad

Cada importación calcula el SHA-256 del archivo y puede crear una versión
independiente del dataset.

- Si el contenido ya produjo un dataset exitoso, el frontend ofrece usar la
  versión existente o crear otra versión inactiva.
- Si el archivo anterior falló, se registra como intento previo, pero no se
  ofrece como dataset reutilizable.
- Solo una versión puede estar activa para el uso normal del sistema.
- Activar una versión cambia la referencia activa; no copia ni borra las demás.
- Los datasets anteriores permanecen disponibles para auditoría y comparación.

## 8. Caso `Op_Products_Lots_Costs`

El contrato canónico conserva las columnas:

```text
Product | Minimum lot size | Cost | Initial_end_stock
```

El archivo real `Data.xlsx` no incluye `Minimum lot size`. Esa variante es
compatible y el ETL completa la columna con `0`, registrando la advertencia
`OPTIONAL_COLUMN_DEFAULTED`.

## 9. Estado de `Data.xlsx`

El archivo se extrae correctamente y contiene 23 tablas y 6,356 filas de
origen. Actualmente no se puede activar porque presenta una inconsistencia
referencial:

- `Sets!Markets` declara `#1`, `#3`, `#4`, `#5` y `#6`;
- `Sets!Customers_Markets` asigna el cliente `3291` al mercado `#2`;
- las tablas contractuales propagan `#2` a 384 filas;
- el catálogo `Markets` no contiene `#2`.

El ETL genera `UNKNOWN_REFERENCE` y bloquea la materialización para evitar
registros huérfanos. La corrección consiste en agregar `#2` al catálogo si es
un mercado válido, o reemplazar la asignación del cliente `3291` por el mercado
correcto y guardar nuevamente el Excel con las fórmulas recalculadas.

## 10. API principal

| Método | Endpoint | Función |
|---|---|---|
| `POST` | `/api/v1/datasets/preview` | Guarda e inspecciona un XLSX sin procesarlo definitivamente |
| `POST` | `/api/v1/dataset-imports/{id}/confirm` | Confirma y encola la importación |
| `GET` | `/api/v1/dataset-imports/{id}` | Consulta estado y progreso |
| `GET` | `/api/v1/dataset-imports/{id}/quality` | Obtiene incidencias y resumen agrupado |
| `GET` | `/api/v1/etl/overview` | Obtiene dataset activo, versiones y últimas cargas |
| `GET` | `/api/v1/datasets` | Lista datasets normalizados |
| `POST` | `/api/v1/datasets/{id}/activate` | Activa una versión existente |

## 11. Componentes principales

Backend:

- `apps/backend/app/etl/inspection.py`: inspección OOXML segura;
- `apps/backend/app/etl/contracts/cable_dataset_v1.py`: contrato de 23 tablas;
- `apps/backend/app/etl/service.py`: extracción y validación;
- `apps/backend/app/etl/materialize.py`: carga relacional;
- `apps/backend/app/models/domain.py`: esquema normalizado;
- `apps/backend/app/tasks.py`: tareas Celery.

Frontend:

- `apps/web/app/components/EtlModule.tsx`: pantalla independiente del ETL;
- `apps/web/app/lib/etl-types.ts`: tipos de preview, calidad y versiones;
- `apps/web/app/lib/modules.ts`: definición de módulos;
- `apps/web/app/components/ModulePlaceholder.tsx`: base independiente para los
  módulos aún no implementados.

## 12. Servicios locales

El ETL se ejecuta sin Docker utilizando:

- PostgreSQL local: base `cable_io`;
- Redis local: broker y backend de resultados;
- API FastAPI;
- worker Celery;
- frontend Next.js.

Para desarrollo, consultar [GUIA_DESARROLLO_LOCAL.md](../guias/GUIA_DESARROLLO_LOCAL.md).
El plan detallado y el perfil de las 23 tablas están en
[PLAN_IMPLEMENTACION_MODULO_ETL.md](../planes/PLAN_IMPLEMENTACION_MODULO_ETL.md).
