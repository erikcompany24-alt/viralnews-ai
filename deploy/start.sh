#!/bin/sh
set -e
mkdir -p "${MEDIA_DIR:-/data/media}"
# Si la plataforma no da Redis, se arranca uno local dentro del contenedor (sólo para pruebas)
export REDIS_URL="${REDIS_URL:-redis://127.0.0.1:6379/0}"
export WORKER_CONCURRENCY="${WORKER_CONCURRENCY:-2}"
exec supervisord -c /etc/supervisord.conf
