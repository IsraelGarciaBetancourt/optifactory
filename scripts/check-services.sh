#!/usr/bin/env bash
set -euo pipefail

echo "Comprobando PostgreSQL en ${POSTGRES_HOST:-127.0.0.1}:${POSTGRES_PORT:-5432}..."
pg_isready \
  -h "${POSTGRES_HOST:-127.0.0.1}" \
  -p "${POSTGRES_PORT:-5432}" \
  -U "${POSTGRES_USER:-cable_io}"

echo "Comprobando Redis en ${REDIS_HOST:-127.0.0.1}:${REDIS_PORT:-6379}..."
redis-cli \
  -h "${REDIS_HOST:-127.0.0.1}" \
  -p "${REDIS_PORT:-6379}" \
  ping

echo "Servicios locales disponibles."
