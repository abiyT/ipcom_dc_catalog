# DC01 Port Mapping Catalog

On-premises web app that replaces the Excel rack elevation as the single source of truth for DC01's structured cabling. Django 5.2 LTS and PostgreSQL 17, run with Docker Compose behind nginx.

## Prerequisites

- Docker Desktop (Windows or macOS) or Docker Engine with the Compose plugin (Linux)
- Git

## First run

```
copy .env.example .env        # Windows (PowerShell: Copy-Item .env.example .env)
cp .env.example .env          # Linux / macOS
```

Edit `.env` and replace every `change-me` value. Then:

```
docker compose up -d --wait
```

Open <http://localhost:8080/health/>. It should say "Database: OK".

`docker compose` loads `compose.override.yaml` automatically: the dev image with your source mounted and reload on change. On the server, use only the production file: `docker compose -f compose.yaml up -d`.

## Tests and lint

```
docker compose run --rm app pytest -q
docker compose run --rm app pytest -k s00_qa03     # one QA point
docker compose run --rm app ruff check .
docker compose run --rm app ruff format --check .
```

The full list of gates every change must pass is in [`docs/QA.md`](docs/QA.md).

## On the server

Installing, backing up and restoring on the client's server: [`docs/runbook.md`](docs/runbook.md). Everyday tasks for administrators: [`docs/admin-guide.md`](docs/admin-guide.md). Go-live acceptance record: [`docs/acceptance.md`](docs/acceptance.md). Read-only API for other systems: [`docs/api.md`](docs/api.md).

## Where things are

| Path | What |
| --- | --- |
| `config/` | Django settings (all read from environment variables), URLs, WSGI/ASGI |
| `apps/` | Django apps (`core`: base pages such as `/health/`) |
| `templates/` | Base layout and page templates |
| `static/` | Design tokens and base CSS, vendored fonts and HTMX (see `static/vendor/VENDOR.md`) |
| `docker/` | Container entrypoint, nginx configuration (HTTP for development, HTTPS for the server) and the nightly backup |
| `tests/` | Tests; `tests/slices/` holds each slice's QA tests |
| `docs/` | PRD, slice list (`SLICES.md`) and plans (`slices/`), design system decisions, wireframes, QA gates |
| `data/` | `corrected_links.csv`, the 377 corrected links to import |
| `scripts/` | Smoke and HTTPS checks, test certificate, backup and restore checks, restore |

## How work is organised

The project is built in vertical slices listed in [`docs/SLICES.md`](docs/SLICES.md). Each slice is planned and locked, built, then shipped as one commit on `main` tagged `slice/Sxx`.
