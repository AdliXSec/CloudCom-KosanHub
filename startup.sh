#!/usr/bin/env bash
# Startup script untuk Azure App Service (Linux, Publish: Code).
# Di Azure Portal -> Web App -> Settings -> Configuration / General settings:
#   Startup Command: bash startup.sh
set -euo pipefail

export FLASK_APP="${FLASK_APP:-wsgi.py}"
export WORKER_POLL_SECONDS="${WORKER_POLL_SECONDS:-5}"

mkdir -p kosanhub/static/images/rooms

if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
    echo "[startup] Menjalankan migrasi database (flask db upgrade)..."
    flask db upgrade
fi

if [ "${AUTO_SEED:-1}" = "1" ]; then
    echo "[startup] Menjalankan seeder (flask seed)..."
    flask seed
fi

if [ "${RUN_WORKER:-1}" = "1" ]; then
    echo "[startup] Menjalankan background worker (worker.py)..."
    python worker.py &
fi

echo "[startup] Menjalankan Gunicorn pada port ${PORT:-8000}..."
exec gunicorn \
    --bind "0.0.0.0:${PORT:-8000}" \
    --workers "${GUNICORN_WORKERS:-2}" \
    --worker-class gthread \
    --threads "${GUNICORN_THREADS:-4}" \
    --timeout "${GUNICORN_TIMEOUT:-600}" \
    wsgi:app
