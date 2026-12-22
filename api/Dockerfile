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
RUN --mount=type=cache,id=grade-onze-uv-dev,target=/home/app/.cache/uv,uid=1000,gid=1000 \
    uv sync --locked --all-groups
COPY --chown=app:app api/ ./

FROM python:3.15.3-alpine@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b AS minimal
RUN apk add --no-cache busybox=1.38.0-r13 busybox-binsh=1.38.0-r13 ssl_client=1.38.0-r13 sqlite-libs=3.54.1-r1
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/api/src \
    PATH="/opt/venv/bin:$PATH" UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
WORKDIR /app/api
RUN addgroup -g 1000 app && adduser -D -u 1000 -G app app && mkdir /opt/venv && chown app:app /opt/venv /app/api
USER app

FROM minimal AS deps
COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=app:app api/pyproject.toml api/uv.lock ./
RUN --mount=type=cache,id=grade-onze-uv-runtime,target=/home/app/.cache/uv,uid=1000,gid=1000 \
    uv sync --locked --no-dev
COPY --chown=app:app api/src src
RUN find src -type d -name tests -prune -exec rm -rf {} +

FROM minimal AS runtime
COPY --from=deps /opt/venv /opt/venv
COPY --from=deps /app/api/src src
COPY api/alembic.ini .
COPY api/migrations migrations
USER app
CMD ["uvicorn", "marketplace.bootstrap.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log"]
