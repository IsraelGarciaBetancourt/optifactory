FROM node:22-bookworm-slim AS node-runtime
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl libatomic1 libstdc++6 \
    && rm -rf /var/lib/apt/lists/*

COPY apps/backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY apps/backend .
COPY --from=node-runtime /usr/local/bin/node /usr/local/bin/node
COPY apps/web/scripts/simulate-production.mjs ./scheduler/scripts/
COPY apps/web/app/lib/factory-simulation.ts apps/web/app/lib/operational-assumptions.ts apps/web/app/lib/production-schedule.ts ./scheduler/app/lib/

RUN python -c "from app.main import app; from app.services.auth import hash_password; hash_password('build-check')" && \
    node --version && \
    printf '{"months":[],"setupRate":0}' | node --experimental-strip-types /app/scheduler/scripts/simulate-production.mjs > /dev/null

RUN chmod +x docker-entrypoint.sh && \
    mkdir -p /app/var/imports

EXPOSE 8000

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["api"]
