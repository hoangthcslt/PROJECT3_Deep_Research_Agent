#!/usr/bin/env sh
set -eu

echo "[mowsis-backend] Running Alembic database migrations..."
alembic upgrade head

echo "[mowsis-backend] Starting FastAPI server on ${APP_HOST:-0.0.0.0}:${APP_PORT:-8000}..."
exec uvicorn app.main:app --host "${APP_HOST:-0.0.0.0}" --port "${APP_PORT:-8000}"
