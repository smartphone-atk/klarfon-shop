FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
RUN useradd --create-home --uid 1000 app
# pg_dump (matches Postgres 17) and age for the nightly encrypted backup (ADR 0013).
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-17 age \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
# Static files are collected at build time with throwaway build settings.
RUN DJANGO_SETTINGS_MODULE=config.settings.build python manage.py collectstatic --noinput \
    && chmod +x docker-entrypoint.sh \
    && mkdir -p /app/media && chown app /app/media

USER app
EXPOSE 8000
ENTRYPOINT ["./docker-entrypoint.sh"]
# Render sets PORT; 8000 locally.
CMD ["sh", "-c", "exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-2}"]
