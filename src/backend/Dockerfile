# Build context: repository root (needs pyproject.toml + uv.lock)
#   docker build -f src/backend/Dockerfile -t crm-backend .

# Official images through AWS's Docker Hub mirror (Docker Hub rate-limits anonymous pulls).
ARG PYTHON_VERSION=3.13

# ---------- Stage 1: resolve and install dependencies ----------
FROM public.ecr.aws/docker/library/python:${PYTHON_VERSION}-alpine AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv

WORKDIR /build

# Dependencies only: this layer is cached until pyproject/uv.lock change
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --frozen --no-dev --no-install-project

# Trim weight: keep only pt_BR/en translations, drop bundled test suites
RUN find /opt/venv -type d -path "*/locale/*" -prune \
        ! -name pt_BR ! -name en -exec rm -rf {} + \
    && find /opt/venv -type d -name tests -prune -exec rm -rf {} +

# ---------- Stage 2: minimal runtime ----------
FROM public.ecr.aws/docker/library/python:${PYTHON_VERSION}-alpine AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

RUN addgroup -S django && adduser -S -G django django

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --chown=django:django src/backend/ ./
RUN chmod +x cmd/django_entrypoint.sh cmd/realtime_entrypoint.sh \
    && mkdir -p staticfiles && chown django:django staticfiles

USER django
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=60s --retries=3 \
  CMD wget -qO- http://127.0.0.1:8000/api/health || exit 1

CMD ["/app/cmd/django_entrypoint.sh"]
