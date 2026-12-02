# syntax=docker/dockerfile:1
# DC Catalog application image.
#   prod: what runs on the server (gunicorn, no test or lint tools)
#   dev:  adds pytest, ruff, git and openssl for local work and QA (selected by compose.override.yaml)

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
# Home is /home/app, not /app: tools such as gunicorn write runtime files (its control
# socket) under $HOME, which must stay out of the source tree mounted at /app in development.
RUN groupadd --system app && useradd --system --gid app --home-dir /home/app --create-home --shell /usr/sbin/nologin app
COPY requirements.txt ./
RUN pip install -r requirements.txt

FROM base AS prod
COPY --chown=app:app . .
RUN mkdir -p /app/staticfiles && chown app:app /app/staticfiles
USER app
EXPOSE 8000
ENTRYPOINT ["sh", "/app/docker/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]

FROM base AS dev
RUN apt-get update \
    && apt-get install -y --no-install-recommends git openssl \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-dev.txt ./
RUN pip install -r requirements-dev.txt
COPY --chown=app:app . .
RUN mkdir -p /app/staticfiles && chown app:app /app/staticfiles
USER app
EXPOSE 8000
ENTRYPOINT ["sh", "/app/docker/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--reload", "--access-logfile", "-"]
