# ---- build stage: resolve and install dependencies with uv ----
FROM python:3.12.11-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.7.13 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Install dependencies first so this layer caches across code changes
COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev --no-install-project

COPY app ./app
RUN uv sync --no-dev

# ---- runtime stage ----
FROM python:3.12.11-slim

RUN groupadd --system scraper && useradd --system --gid scraper --create-home scraper

WORKDIR /app
COPY --from=builder --chown=scraper:scraper /app/.venv ./.venv
COPY --chown=scraper:scraper app ./app
COPY --chown=scraper:scraper alembic.ini ./alembic.ini
COPY --chown=scraper:scraper migrations ./migrations

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

USER scraper
EXPOSE 8000

# Apply pending migrations, then serve
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
