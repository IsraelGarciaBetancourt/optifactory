# UML del sistema OptiFactory

El docente pidió UML del sistema en las indicaciones aportadas por el equipo. Estos diagramas describen la arquitectura implementada; no representan una planta física ni un modelo de mantenimiento observado.

## Entidades principales (diagrama de clases)

```mermaid
classDiagram
  DatasetImport "1" --> "0..1" Dataset : origina
  DatasetImport "1" --> "*" DatasetRecord : valida
  Dataset "1" --> "*" OptimizationRun : entradas versionadas
  OptimizationRun "1" --> "*" OptimizationProductPlan : cantidades e inventario
  OptimizationRun "1" --> "*" OptimizationMachinePlan : uso efectivo
  OptimizationRun "1" --> "*" OptimizationMarketSale : ventas
  Dataset "1" --> "*" StochasticAnalysisRun : escenarios
  class OptimizationRun {
    UUID id
    JSON input_snapshot
    JSON result_summary
    Decimal objective_value
    String solver_status
  }
  class StochasticAnalysisRun {
    UUID id
    JSON input_snapshot
    JSON results
  }
```

Fuentes: `apps/backend/app/models/etl.py`, `domain.py`, `optimization.py`. Las tablas de catálogo se relacionan mediante dataset_id; las secuencias se conservan en el snapshot, no en una tabla de eventos independiente.

## Importación (diagrama de secuencia)

```mermaid
sequenceDiagram
  actor Admin as Administrador
  participant UI as Frontend
  participant API as FastAPI
  participant Queue as Redis/Celery
  participant ETL as Worker ETL
  participant DB as PostgreSQL
  Admin->>UI: Seleccionar Excel y revisar preview
  UI->>API: Confirmar importación (JWT admin)
  API->>DB: Guardar importación
  API->>Queue: Encolar identificador
  Queue->>ETL: Procesar
  ETL->>ETL: Validar estructura, referencias y tipos
  alt Datos válidos
    ETL->>DB: Materializar dataset versionado
  else Errores fatales
    ETL->>DB: Guardar reporte de errores
  end
  UI->>API: Consultar progreso/calidad
  API->>DB: Leer estado
  API-->>UI: Resultado de importación
```

Fuentes: `api/v1/dataset_imports.py`, `tasks.py`, `etl/service.py`, `etl/materialize.py`.

## Optimización y reproducción (diagrama de secuencia)

```mermaid
sequenceDiagram
  actor Admin as Administrador
  actor Viewer as Usuario de consulta
  participant UI as Frontend
  participant API as FastAPI
  participant Worker as Celery
  participant MILP as Pyomo/HiGHS
  participant DES as Node/TypeScript
  participant DB as PostgreSQL
  Admin->>UI: Configurar corrida
  UI->>API: Crear corrida (JWT admin)
  API->>DB: Guardar entradas y estado
  API->>Worker: Encolar corrida
  Worker->>MILP: Resolver modelo agregado
  loop Candidatos acotados del modo integrado
    Worker->>DES: Evaluar cantidades y secuencias
    DES-->>Worker: Uso, costos y finalización
    Worker->>MILP: Reintentar con holgura si corresponde
  end
  Worker->>DB: Guardar mejor candidato, puente y secuencia
  Viewer->>UI: Consultar resultado/3D/reporte
  UI->>API: Consultar corrida guardada
  API->>DB: Leer snapshot y planes
  API-->>UI: M_seq, Z_ef, cantidades y secuencia
  UI->>UI: Reproducir misma configuración DES
```

El modo legacy no invoca la validación DES. Las consultas 05B recalculan la referencia académica con sus parámetros; el DESPUÉS principal proviene de la corrida guardada. Los administradores inician trabajos y los usuarios de consulta leen/exportan según permisos.

Fuentes: `production_optimization.py`, `production_scheduling.py`, `production-schedule.ts`, `before_after.py`, `FactoryVisualizationModule.tsx`, `api/deps.py`.
