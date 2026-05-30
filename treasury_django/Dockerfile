# syntax=docker/dockerfile:1.7
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install deps first so the layer caches between code edits.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Non-root user + writable data dir for the SQLite file.
RUN useradd --create-home --shell /bin/bash app && \
    mkdir -p /app/data /app/staticfiles && \
    chown -R app:app /app

# Collect hashed static files for WhiteNoise. SECRET_KEY / DEBUG are unused
# during collectstatic but Django still imports settings, so the fallback
# values in settings.py are enough.
RUN python manage.py collectstatic --noinput

USER app

EXPOSE 8000

# Run migrations on container start, then hand off to gunicorn.
# Override the CMD for worker / beat (see docker-compose.yml).
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn treasury_app.wsgi:application --bind 0.0.0.0:8000 --workers 3 --access-logfile -"]
