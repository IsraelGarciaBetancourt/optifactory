# Guía de desarrollo local

Esta guía explica cómo iniciar OptiFactory directamente en macOS, sin Docker.
El proyecto utiliza los siguientes servicios y procesos:

- PostgreSQL 16: persistencia de datos.
- Redis: broker de mensajes para Celery.
- FastAPI/Uvicorn: API backend.
- Celery: worker para tareas pesadas.
- Next.js: frontend web.

## 1. Requisitos instalados

Verifica las herramientas principales:

```bash
node --version
python3 --version
brew --version
psql --version
redis-server --version
```

Si PostgreSQL o Redis todavía no están instalados:

```bash
brew install postgresql@16 redis
```

## 2. Configuración de variables

Desde la raíz del proyecto:

```bash
cp .env.example .env
```

El archivo `.env` es local y no debe subirse al repositorio. Si cambias una
credencial, actualiza también la configuración usada en pgAdmin.

## 3. Iniciar PostgreSQL y Redis

Inicia ambos servicios y configúralos para arrancar automáticamente con tu
usuario:

```bash
brew services start postgresql@16
brew services start redis
```

Comprueba que están disponibles:

```bash
./scripts/check-services.sh
```

La salida esperada incluye:

```text
127.0.0.1:5432 - accepting connections
PONG
Servicios locales disponibles.
```

## 4. Crear la base de datos

Solo es necesario hacerlo una vez por instalación local. Si el usuario o la
base ya existen, puedes omitir el comando que corresponda.

```bash
psql postgres -c "CREATE ROLE cable_io LOGIN PASSWORD 'change_me_local';"
createdb -O cable_io cable_io
```

Para comprobar la conexión con las credenciales del proyecto:

```bash
psql "postgresql://cable_io:change_me_local@localhost:5432/cable_io" \
  -c "SELECT current_database(), current_user;"
```

## 5. Iniciar la API

Desde la raíz del proyecto:

```bash
./scripts/migrate.sh
source .venv/bin/activate
./scripts/start-api.sh
```

El comando de migración crea o actualiza las tablas de auditoría, staging y
datasets del módulo ETL.

Endpoints de verificación:

- API: http://localhost:8000/docs
- Salud: http://localhost:8000/health

## 6. Iniciar el worker Celery

Abre otra terminal y ejecuta:

```bash
source .venv/bin/activate
./scripts/start-worker.sh
```

El worker usa un solo proceso (`pool=solo`) para el desarrollo local en
macOS. Esto evita problemas del pool `prefork` con el modelo de procesos de
macOS. La configuración se puede cambiar mediante `CELERY_POOL` y
`CELERY_CONCURRENCY`.

## 7. Iniciar el frontend

Abre una tercera terminal:

```bash
cd apps/web
npm run dev
```

La aplicación estará disponible en http://localhost:3000.

## 8. Credenciales para pgAdmin

En pgAdmin crea una nueva conexión mediante **Register → Server**.

### Pestaña General

| Campo | Valor |
|---|---|
| Name | `OptiFactory local` |

### Pestaña Connection

| Campo | Valor |
|---|---|
| Host name/address | `127.0.0.1` |
| Port | `5432` |
| Maintenance database | `postgres` |
| Username | `cable_io` |
| Password | `change_me_local` |
| Save password | Opcional |

Después de conectar, la base del proyecto se encuentra en:

```text
Servers
└── OptiFactory local
    └── Databases
        └── cable_io
```

La cadena equivalente para herramientas compatibles con PostgreSQL es:

```text
postgresql://cable_io:change_me_local@127.0.0.1:5432/cable_io
```

Estas credenciales son valores locales de desarrollo. Antes de compartir el
proyecto o desplegarlo, cambia la contraseña y actualiza `DATABASE_URL` en el
`.env` privado.

## 9. Orden recomendado de arranque

Para una sesión completa, usa cuatro terminales:

1. PostgreSQL y Redis: `brew services start ...`.
2. API: `./scripts/start-api.sh`.
3. Worker: `./scripts/start-worker.sh`.
4. Frontend: `cd apps/web && npm run dev`.

Si una tarea de optimización queda en cola, revisa primero que Redis esté
activo y que el worker Celery siga mostrando su cola en la terminal.

## 10. Detener servicios

Para detener PostgreSQL y Redis:

```bash
brew services stop postgresql@16
brew services stop redis
```

Los procesos de FastAPI, Celery y Next.js se detienen con `Ctrl+C` en sus
respectivas terminales.
