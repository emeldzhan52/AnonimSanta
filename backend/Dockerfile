# syntax=docker/dockerfile:1

# --- Сборка: ставим зависимости в виртуальное окружение ---
FROM python:3.12-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

RUN pip install "uv>=0.11,<0.12"

WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY alembic.ini docker-entrypoint.sh ./
COPY alembic ./alembic
COPY app ./app

# --- Рантайм: только Python, окружение и код, без uv и компиляторов ---
FROM python:3.12-slim AS runtime

RUN groupadd --system --gid 10001 santa \
    && useradd --system --uid 10001 --gid santa --no-create-home --shell /usr/sbin/nologin santa

WORKDIR /app
COPY --from=builder --chown=santa:santa /app /app

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER santa
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"]

ENTRYPOINT ["./docker-entrypoint.sh"]
