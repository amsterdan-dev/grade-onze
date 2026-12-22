FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
FROM python:3.15.3-slim-bookworm@sha256:d774b04182cb28e408cc2857045ca7de23fcd4e813e901ea7c7038c0f43c8017 AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/api/src \
    PATH="/opt/venv/bin:$PATH" UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
WORKDIR /app/api
RUN groupadd -g 1000 app && useradd -m -u 1000 -g app app && mkdir /opt/venv && chown app:app /opt/venv /app/api

FROM base AS tools
COPY --from=uv /uv /usr/local/bin/uv
USER app

FROM tools AS dev
COPY --chown=app:app api/pyproject.toml api/uv.lock ./
RUN uv sync --locked --all-groups
COPY --chown=app:app api/ ./

FROM tools AS deps
COPY --chown=app:app api/pyproject.toml api/uv.lock ./
RUN uv sync --locked --no-dev

FROM base AS runtime
COPY --from=deps /opt/venv /opt/venv
COPY api/src src
COPY api/alembic.ini .
COPY api/migrations migrations
USER app
CMD ["uvicorn", "marketplace.bootstrap.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log"]
