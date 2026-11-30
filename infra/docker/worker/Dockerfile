# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm

RUN groupadd --gid 1001 appgroup && \
    useradd --uid 1001 --gid appgroup --no-create-home appuser

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .
RUN rm -f .env

USER appuser

# Default: Celery worker + beat (beat runs separately in prod)
CMD ["celery", "-A", "workers.celery_app:celery_app", "worker", "--loglevel=info", "-c", "2"]
