# syntax=docker/dockerfile:1
# Build context: repository root (the uv workspace).

FROM python:3.13-slim-trixie AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13.17 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0
WORKDIR /app

# Third-party dependencies first, for layer caching.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=apps/api/pyproject.toml,target=apps/api/pyproject.toml \
    --mount=type=bind,source=packages/core/pyproject.toml,target=packages/core/pyproject.toml \
    uv sync --frozen --no-dev --no-install-workspace --package structa-api

COPY pyproject.toml uv.lock ./
COPY packages/core packages/core
# Workspace member metadata only: uv reads every member to use uv.lock.
# structa-datagen, structa-evals, structa-llm and structa-migrate are not installed in this image.
COPY packages/agent/pyproject.toml packages/agent/pyproject.toml
COPY packages/datagen/pyproject.toml packages/datagen/pyproject.toml
COPY packages/llm/pyproject.toml packages/llm/pyproject.toml
COPY packages/migrate/pyproject.toml packages/migrate/pyproject.toml
COPY evals/pyproject.toml evals/pyproject.toml
COPY apps/api apps/api
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable --package structa-api

FROM python:3.13-slim-trixie
RUN useradd --system --uid 10001 --no-create-home app
COPY --from=builder /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
CMD ["uvicorn", "structa_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
