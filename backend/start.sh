#!/bin/sh
# Arranque en Railway: aplica migraciones, junta los estáticos del admin y levanta gunicorn.
# Railway define $PORT; en local se puede probar con PORT=8000 sh backend/start.sh (Linux/macOS).
set -e
cd "$(dirname "$0")"

python manage.py migrate --noinput
python manage.py createcachetable
python manage.py collectstatic --noinput

exec gunicorn config.wsgi \
    --bind "0.0.0.0:${PORT:-8000}" \
    --workers "${WEB_CONCURRENCY:-2}" \
    --timeout 30 \
    --access-logfile -
