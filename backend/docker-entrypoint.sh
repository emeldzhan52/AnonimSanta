#!/bin/sh
# Старт контейнера: применяем миграции, затем запускаем сервер.
set -eu

echo "Применяю миграции Alembic…"
alembic upgrade head

echo "Запускаю сервер…"
# Один воркер: бот (webhook/polling) живёт внутри процесса и не должен дублироваться.
exec uvicorn app.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --workers 1 \
    --proxy-headers \
    --forwarded-allow-ips "*"
