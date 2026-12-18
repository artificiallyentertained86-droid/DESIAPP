# Build context is the repository root (see docker-compose.yml), because the API reads
# config/, prompts/ and schemas/ from there.

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /srv/backend
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt
COPY config /srv/config
COPY prompts /srv/prompts
COPY schemas /srv/schemas
COPY data /srv/data

# Development and test image: adds pytest and ruff, and the tests.
FROM base AS dev
COPY backend/requirements-dev.txt ./
RUN pip install -r requirements-dev.txt
COPY backend /srv/backend
COPY openapi.yaml /srv/openapi.yaml
CMD ["python", "-m", "pytest"]

# Runtime image: no test tools, runs as a non-root user.
FROM base AS runtime
COPY backend/app /srv/backend/app
COPY backend/alembic /srv/backend/alembic
COPY backend/alembic.ini /srv/backend/alembic.ini
COPY backend/scripts /srv/backend/scripts
RUN useradd --create-home --uid 10001 app && mkdir -p /srv/var/images && chown -R app /srv
ENV IMAGE_DIR=/srv/var/images
USER app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/v1/health')"
# Migrate, import the food table if it is empty (DECISIONS D1.15), then serve.
# Behind a proxy, set FORWARDED_ALLOW_IPS so uvicorn trusts its X-Forwarded-Proto (D7.7).
CMD ["sh", "-c", "alembic upgrade head && python -m app.foods.seed --if-empty && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
