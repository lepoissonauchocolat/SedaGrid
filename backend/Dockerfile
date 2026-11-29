FROM python:3.12-slim-bookworm AS dependency_builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

COPY pyproject.toml ./
COPY app ./app

RUN python3 -m venv /opt/sedagrid_venv \
    && /opt/sedagrid_venv/bin/pip install --upgrade pip \
    && /opt/sedagrid_venv/bin/pip install ".[postgres]"

FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/sedagrid_venv/bin:${PATH}"

RUN apt-get update \
    && apt-get install --yes --no-install-recommends ffmpeg libsndfile1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 sedagrid \
    && useradd --system --uid 10001 --gid sedagrid --create-home sedagrid

WORKDIR /workspace/backend

COPY --from=dependency_builder /opt/sedagrid_venv /opt/sedagrid_venv
COPY --chown=sedagrid:sedagrid alembic.ini ./
COPY --chown=sedagrid:sedagrid alembic ./alembic
COPY --chown=sedagrid:sedagrid app ./app
COPY --chown=sedagrid:sedagrid docker-entrypoint.sh ./docker-entrypoint.sh

RUN chmod 0755 /workspace/backend/docker-entrypoint.sh \
    && mkdir -p /workspace/storage /workspace/models \
    && chown -R sedagrid:sedagrid /workspace

USER sedagrid

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"

ENTRYPOINT ["/workspace/backend/docker-entrypoint.sh"]
