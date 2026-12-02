# S00 · Project foundation

Status: shipped
Plan version: 2
Depends on: —
Locked: 2026-11-12 by Abiy
Shipped: 2026-11-13 · tag slice/S00

## Goal

After this slice, `docker compose up` brings up the app, database and nginx, and a styled health page answers through nginx in the Night theme with fonts and HTMX served locally. Every later slice builds on this repository, test harness, base layout and set of QA gates.

## Sources

- SLICES.md: S00 entry (scope bullets and "Done when"); "Open questions that block slices" (server / Docker / certificate row).
- PRD: Overview (Django + PostgreSQL, on premises); Architecture and non-functional requirements (Django LTS, server-rendered + HTMX, PostgreSQL, Docker Compose with app/db/nginx, internal network only, automatic container restart, devices incl. 360 px phones, maintainability); Release plan → Risks ("A custom app needs ongoing upkeep": mainstream stack, Docker deployment, documented code).
- Wireframes: none specific. App shell structure (top bar: logo slot, "DC Catalog", nav, search, role, avatar) taken from WF-02…WF-15; only the logo slot and app name are built here.
- Design: `design-system-decisions.md`: Night theme tokens, Print theme tokens, Type (Inter / JetBrains Mono / Noto Sans Ethiopic; 14 px body; 36 px controls), Blue = action and focus.
- Builds on: nothing (first slice). Gate defaults: ship-slice `references/standard-gates.md`.

## Scope

**In**
- Git repository in this folder, single `main` branch, `.gitignore`, `.gitattributes` (LF line endings for files used in Linux containers), `.env.example` with placeholders only, short `README.md` (how to run, test, lint).
- Move sources into the repo: PRD, `SLICES.md`, `slices/`, `design-system-decisions.md`, `Wireframes/`, design-system canvas HTML and PNG → `docs/`; `corrected_links.csv` → `data/`. `.claude/settings.json` stays at the root.
- Django 5.2 LTS project on Python 3.12; settings read from environment variables; PostgreSQL 17 via psycopg 3; time zone Africa/Addis_Ababa.
- Docker: multi-stage `Dockerfile` (prod target with gunicorn, non-root user; dev target adds test and lint tools), `compose.yaml` with `app`, `db`, `nginx` (restart policy, db health check, only nginx publishes a port), `compose.override.yaml` for development (source bind mount, dev target).
- nginx proxies to the app and serves `/static/` itself.
- Health page `/health/`: public, styled with the base template, checks the database (200 "Database: OK" / 503 "Database: unavailable"), shows the app version and a one-line type specimen (Inter, JetBrains Mono, Ethiopic).
- Base template: Night theme by default, Print theme as CSS variables (applied by `data-theme="print"` and by `@media print`); top-bar shell with logo slot and "DC Catalog"; skip link; visible focus ring; viewport meta; HTMX loaded with the CSRF header set on `<body>`.
- Fonts (Inter, JetBrains Mono, Noto Sans Ethiopic, woff2 + OFL licence) and HTMX 2.x (+ licence) vendored under `static/`; no CDN.
- Tooling: pytest + pytest-django (tests run against PostgreSQL), ruff (lint + format), `docs/QA.md` with the standard gates adapted to this project, `scripts/smoke.py` for the through-nginx check.
- GitHub remote `origin` configured (private repository); no push (ship-slice pushes).

**Out** (belongs elsewhere)
- Sign-in, users, roles, sessions and idle timeout, password rules → S01
- Any domain model (site, rack, panel, position, port, link), labels, `django-simple-history` → S02
- Site build command, bulk import, loading `corrected_links.csv` into the database → S03
- Navigation items and every screen and component (position cards, elevations, buttons beyond the base focus/link styles) → S04 onwards, each with the slice that owns the screen
- QR codes and label sheets → S10, S16
- Print-theme PDF and Excel exports → S13 (S00 only defines the Print tokens)
- HTTPS with the client's certificate, `check --deploy`, admin 2FA, backups, performance at 10 pods, runbook → S15
- CI on GitHub (Actions): not planned; gates are run locally by work-slice and ship-slice

## Data and migrations

None of the project's own. Only Django's built-in migrations (contenttypes, auth, sessions, admin) are applied on start by the container entrypoint. No effect on the 377 links: `corrected_links.csv` is only moved to `data/`, byte-for-byte unchanged.

## Steps

- [x] **1. Repository and sources.** `git init -b main` in this folder; `.gitignore` (`.env`, `.venv/`, `__pycache__/`, `staticfiles/`, `media/`, `*.sqlite3`, `*.dump`, `*.sql.gz`, `*.pem`, `*.key`); `.gitattributes` (`* text=auto eol=lf`, binaries marked); move the sources into `docs/` and `data/` with `git mv`-friendly paths; `README.md` stub. Files: repo root, `docs/`, `data/`. Done when: the folder is a git repo on `main`, sources are at their new paths and unchanged (`corrected_links.csv` hash identical), and the QA-09 and QA-08 tests pass (written in step 2 once pytest exists; this step is not ticked until they pass). QA: S00-QA-08, S00-QA-09
- [x] **2. Django project, settings from environment, test harness.** `requirements.txt` (Django 5.2.x, psycopg[binary] 3.x, gunicorn; pinned), `requirements-dev.txt` (pytest, pytest-django, ruff, PyYAML; pinned), `pyproject.toml` (ruff: line length 100, rules E F W I B UP DJ; pytest config), `manage.py`, `config/` (settings, urls, wsgi, asgi), `apps/core/`. Settings read `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` (default off), `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `POSTGRES_DB/USER/PASSWORD/HOST/PORT`, `APP_VERSION`; a missing secret key with debug off raises `ImproperlyConfigured`. `.env.example` lists every variable with placeholder values. `tests/conftest.py`, `tests/slices/test_s00_foundation.py`. Done when: QA-01 and QA-08 pass. QA: S00-QA-01, S00-QA-08
- [x] **3. Docker images and Compose.** Multi-stage `Dockerfile` on `python:3.12-slim` (targets `prod` and `dev`; non-root user; `docker/entrypoint.sh` waits for the database, runs `migrate` and `collectstatic`, then starts gunicorn); `compose.yaml`: `db` = `postgres:17` with a named volume and `pg_isready` health check, `app` depends on `db` healthy, `nginx` = `nginx:1.27-alpine` (or current stable) publishing `${HTTP_PORT:-8080}:80`, all three `restart: unless-stopped`, shared static volume; `compose.override.yaml` (dev target, source bind mount, `DJANGO_DEBUG=1`); `docker/nginx/default.conf` (proxy to app, `/static/` from the volume with cache headers, `client_max_body_size` 10m for later imports); `.dockerignore`. Done when: `docker compose build` succeeds, `docker compose up -d --wait` reaches healthy, and QA-02 and QA-12 pass. QA: S00-QA-02, S00-QA-12
- [x] **4. Vendor fonts and HTMX.** `static/fonts/` with Inter (variable, woff2), JetBrains Mono (woff2, 400/600 or variable), Noto Sans Ethiopic (woff2) and their OFL licence files; `static/vendor/htmx.min.js` (2.x) and its licence; `static/vendor/VENDOR.md` recording source URL, version and SHA-256 of each file. Files: `static/`. Done when: QA-07 passes and the SHA-256 values in `VENDOR.md` match the files. QA: S00-QA-07
- [x] **5. Design tokens and base CSS.** `static/css/tokens.css`: all Night tokens on `:root, [data-theme="night"]` and all Print tokens on `[data-theme="print"]` and inside `@media print`, values exactly as in `design-system-decisions.md`; `static/css/base.css`: `@font-face` for the three families (`font-display: swap`), `--font-ui` (Inter, Noto Sans Ethiopic fallback), `--font-mono` (JetBrains Mono), 14 px body, link and focus styles (`--focus` ring, 2 px, visible on keyboard focus), skip link, top-bar shell, page container, no horizontal overflow at 360 px. Done when: QA-05, QA-06 and QA-13 pass. QA: S00-QA-05, S00-QA-06, S00-QA-13
- [x] **6. Base template and health page.** `templates/base.html` (`<html lang="en" data-theme="night">`, viewport meta, skip link to `#main`, top bar with logo slot + "DC Catalog" + empty `{% block nav %}`, `<main id="main">`, HTMX `<script defer>`, `hx-headers` with the CSRF token on `<body>`); `apps/core/views.py` `health` view (runs `SELECT 1`; 200 or 503), `templates/core/health.html` (status, version, type specimen including `DC01-P03-IT07-FPP41-01` in mono and an Amharic sample line). URL `/health/`. Done when: QA-03, QA-04 and QA-10 pass. QA: S00-QA-03, S00-QA-04, S00-QA-10
- [x] **7. Smoke check through nginx.** `scripts/smoke.py` (standard library only) takes a base URL and checks `/health/`, the CSS, HTMX and one font file; run inside the Compose network so it works the same on Windows and Linux: `docker compose run --rm app python scripts/smoke.py http://nginx`. Done when: QA-11 passes against a fresh `docker compose up -d --wait`. QA: S00-QA-11
- [x] **8. QA gates document and README.** `docs/QA.md`: gates G1–G6 from the defaults, with commands written for this project (`docker compose run --rm app …`), the secrets check, the smoke check, and how to run one QA point (`pytest -k s00_qa03`); `README.md`: prerequisites, first run (`copy .env.example .env`, `docker compose up -d --wait`), tests, lint, where docs live. Done when: QA-14 passes and a dry run of every gate in `docs/QA.md` passes. QA: S00-QA-14
- [x] **9. GitHub remote.** Add `https://github.com/abiyT/ipcom_dc_catalog.git` (already created, see A5) as `origin`; confirm access with `git ls-remote origin`. No push. Done when: QA-15 passes. QA: S00-QA-15
- [x] **10. Visual and device check.** Open the health page in a desktop browser and in device mode at 360 px, and print preview; fix anything that fails QA-16 to QA-19 within the S00 files. Done when: the manual points QA-16 to QA-19 pass when tried locally. QA: S00-QA-16, S00-QA-17, S00-QA-18, S00-QA-19

## QA points

Run by ship-slice. Automated points name the exact test or command; manual points give exact steps and the expected result. Tests live in `tests/slices/test_s00_foundation.py` and run with `docker compose run --rm app pytest -k s00_qaNN`.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S00-QA-01 | auto | Settings come from environment variables | `pytest -k s00_qa01` | With `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS=dc.example.local`, `POSTGRES_DB=x` set, settings load with `DEBUG False`, `ALLOWED_HOSTS ['dc.example.local']`, database NAME `x`, ENGINE `django.db.backends.postgresql`, `TIME_ZONE 'Africa/Addis_Ababa'`; with `DJANGO_SECRET_KEY` unset and debug off, loading settings raises `ImproperlyConfigured` | SLICES S00 bullet 2 |
| S00-QA-02 | auto | Tests and app run on PostgreSQL 17 | `pytest -k s00_qa02` | `connection.vendor == 'postgresql'` and `170000 <= connection.pg_version < 180000` | SLICES S00 bullet 2; PRD Architecture (Database) |
| S00-QA-03 | auto | Health page renders through the base template | `pytest -k s00_qa03` | `GET /health/` returns 200 without sign-in; HTML contains `Database: OK`, the `APP_VERSION` value, `<html lang="en" data-theme="night">`, a skip link to `#main`, `<main id="main">`, the text `DC Catalog`, links to `/static/css/tokens.css` and `/static/css/base.css`, a `defer` script for `/static/vendor/htmx.min.js`, and an `hx-headers` attribute carrying `X-CSRFToken` | SLICES S00 bullets 3–4 |
| S00-QA-04 | auto | Health page reports a database failure | `pytest -k s00_qa04` | With the database check forced to raise `OperationalError`, `GET /health/` returns 503 and contains `Database: unavailable` and no traceback or connection details | PRD NFR Availability (automatic restart relies on an honest health check) |
| S00-QA-05 | auto | Night and Print tokens match the design system exactly | `pytest -k s00_qa05` | Parsing `static/css/tokens.css`: the Night block defines all 19 Night tokens (`--bg #0B0F1C` … `--reserved #B49CFF`, `--fiber #F79133`, `--fiber-tint #2B1D12`, `--fiber-text #FFB673`, the three copper equivalents, `--spare #6B7698`) and the Print block (present under both `[data-theme="print"]` and `@media print`) defines all 6 Print tokens (`--p-paper #FFFFFF` … `--p-rule #9CA3AF`), every value equal (case-insensitive) to `design-system-decisions.md` | design-system-decisions (Night, Print tokens) |
| S00-QA-06 | auto | Text tokens meet 4.5:1 contrast | `pytest -k s00_qa06` | Computed WCAG contrast of `--ink` and `--muted` on each of `--bg`, `--surface`, `--raised`, of white on `--action`, and of `--p-ink` on `--p-paper` is ≥ 4.5 (expected lowest: `--muted` on `--raised` ≈ 6.6; white on `--action` ≈ 5.7) | qa-points-guide rule 8; design-system-decisions |
| S00-QA-07 | auto | Fonts and HTMX are served locally | `pytest -k s00_qa07` | `collectstatic --dry-run` succeeds; static finders locate `vendor/htmx.min.js` (version string 2.x inside) and at least one woff2 per family (Inter, JetBrains Mono, Noto Sans Ethiopic); `base.css` has an `@font-face` for each family pointing at a local `/static/fonts/` path; OFL licence files are present | SLICES S00 bullet 4 |
| S00-QA-08 | auto | No secrets can be committed | `pytest -k s00_qa08` | `git check-ignore` matches `.env`, `.venv/x`, `staticfiles/x`, `backup.dump`, `server.key`; `.env.example` exists and contains every environment variable that settings read (same key set, compared programmatically) and its secret values are placeholders (`change-me…`), not real-looking keys | SLICES S00 bullet 1; conventions (never commit secrets) |
| S00-QA-09 | auto | Sources moved into the repo unchanged | `pytest -k s00_qa09` | `docs/` holds the PRD, `SLICES.md`, `slices/S00-project-foundation.md`, `design-system-decisions.md` and `docs/Wireframes/` with 18 `NN-*.html` + `index.html`; `data/corrected_links.csv` has header `link_id,type,media,trunk_type,usable_ports,end_a,end_b,status,source_cell,original_excel_text,note`, 377 data rows, 377 unique link IDs from `L0001` to `L0377`; none of these remain at the repository root | SLICES S00 bullet 6; PRD Data migration (377 links) |
| S00-QA-10 | auto | No external URLs in pages or static assets | `pytest -k s00_qa10` | The rendered `/health/` HTML and every file under `templates/` and `static/css`, `static/vendor/*.js` contain no `http://` or `https://` reference to another host in `src`, `href`, `url(…)` or `@import` (licence and comment text excluded); no `<link>` or `<script>` points off-site | SLICES S00 bullet 4 (no CDN); PRD Hosting (internal network only) |
| S00-QA-11 | auto | The styled health page answers through nginx | `docker compose up -d --wait` then `docker compose run --rm app python scripts/smoke.py http://nginx` | Exit code 0; reports `/health/` 200 with response header `Server: nginx` and body containing `Database: OK`; `/static/css/tokens.css`, `/static/vendor/htmx.min.js` and one `/static/fonts/*.woff2` return 200 served by nginx with a `Cache-Control` header | SLICES S00 "Done when" |
| S00-QA-12 | auto | Compose shape: three services, restart, health, one public port | `pytest -k s00_qa12` | Parsing `compose.yaml`: services exactly `app`, `db`, `nginx`; each `restart: unless-stopped`; `db` image `postgres:17…` with a health check and a named data volume; `app` `depends_on` `db` with `condition: service_healthy`; only `nginx` has `ports`; no secret values written inline (environment comes from `.env`). Changed by S15 amendment v2 (2026-11-30): the services are `app`, `db`, `nginx` and the `backup` helper, all under the same rules | PRD Architecture (Deployment); NFR Availability, Hosting |
| S00-QA-13 | auto | Base CSS sets type and fits a 360 px screen | `pytest -k s00_qa13` | `base.css` sets `box-sizing: border-box` globally, body font-size `14px`, `font-family` starting with the Inter variable; no fixed width above 360 px on `body`, `.topbar`, `.page` or `main` | PRD NFR Devices (360 px); design-system Type |
| S00-QA-14 | auto | `docs/QA.md` lists the standard gates with runnable commands | `pytest -k s00_qa14` | `docs/QA.md` has rows G1–G6 with commands `git status --porcelain`, `ruff check .`, `ruff format --check .`, `python manage.py check`, `python manage.py makemigrations --check --dry-run`, `pytest -q`, `docker compose build`, plus the smoke command from QA-11 | standard-gates.md ("S00 creates it") |
| S00-QA-15 | auto | Git: one branch, GitHub remote reachable | `git branch --list`, `git remote get-url origin`, `git ls-remote origin` | Current and only local branch is `main`; `origin` is `https://github.com/abiyT/ipcom_dc_catalog.git`; `git ls-remote origin` exits 0 and lists no branch other than `main` (empty before the first push) | SLICES S00 bullet 1; conventions (main only) |
| S00-QA-16 | manual | Night theme look in a desktop browser | 1. `docker compose up -d --wait`. 2. Open `http://localhost:8080/health/` in Chrome or Edge. 3. Compare with the Night theme on the design-system canvas. | Page background is near-black navy (#0B0F1C); text is light (#E8ECF7); top bar shows the logo slot and "DC Catalog"; the status line reads "Database: OK"; the label `DC01-P03-IT07-FPP41-01` is in a monospace face; nothing looks unstyled | design-system-decisions (Direction B, Night tokens) |
| S00-QA-17 | manual | Fonts load locally, nothing from the internet | 1. On the same page open DevTools → Network, tick "Disable cache", reload. 2. Filter by Domain. 3. Inspect the heading → Computed → Rendered fonts; repeat for the mono label and the Amharic line. | Every request goes to `localhost:8080`; rendered fonts are Inter, JetBrains Mono and Noto Sans Ethiopic respectively; the Amharic line shows Ethiopic letters, not boxes | SLICES S00 bullet 4; design-system Type |
| S00-QA-18 | manual | Keyboard focus and 360 px phone width | 1. Reload the page and press Tab. 2. DevTools device mode, width 360 px. | First Tab shows the "Skip to content" link; the focused element has a clearly visible blue ring; at 360 px there is no horizontal scroll bar and the top bar is not clipped | PRD NFR Devices; design-system (Blue = focus) |
| S00-QA-19 | manual | Print theme applies when printing | Press Ctrl+P on the health page. | Print preview shows white paper with dark (#111827) text and no dark background; brand blue used for the app name if shown | design-system-decisions (Print theme) |

Standard gates (lint, Django checks, migrations check, full test suite, image build) always run as well; they are not listed here.

## Assumptions

- A1 (answers the blocking question "Linux VM with Docker allowed?"): the production server will be a Linux VM running Docker Compose, as the PRD proposes. S00 does not deploy to the client server; if the client rules Docker out, the deployment shape is amended before S15.
- A2: HTTP only in S00, on host port 8080 (`HTTP_PORT` in `.env`). HTTPS with the client's certificate is S15.
- A3: Development and QA run on your Windows PC with Docker Desktop (WSL 2 backend) and internet access for image pulls and for downloading fonts and HTMX once. The device shell I use cannot reach PyPI or Docker Hub.
- A4: The repository root is this `DC Catalog` folder. The design-system canvas HTML and the PNG go to `docs/design/`.
- A5 (amended v2): GitHub repository `abiyT/ipcom_dc_catalog` (`https://github.com/abiyT/ipcom_dc_catalog.git`), private and empty, created by you with the GitHub CLI on 2026-11-12.
- A6: No official reversed Awash Bank logo file is available yet. The top bar has a sized logo slot holding the text "Awash Bank" until the artwork is supplied; the logo is not redrawn.
- A7: The health page is public (no sign-in) and shows only status and app version, no host names, credentials or stack traces.
- A8: The top bar's navigation stays empty in S00; each nav item is added by the slice that ships its screen.

## Open questions

- Which server will host the app, and where does its HTTPS certificate come from? — blocks: no (A1, A2; needed by S15)
- Is Docker Desktop installed on your PC, and can it pull images (no proxy restrictions)? — blocks: work on S00 (not the plan)
- Official reversed logo artwork (SVG preferred) — blocks: no (A6)

## Risks

- Windows line endings break `entrypoint.sh` or `.env` inside Linux containers → `.gitattributes` forces LF; entrypoint invoked via `sh`; QA-11 runs on a fresh clone-like state.
- The folder path contains spaces (`D:\WORK FILES\…`) → all scripts quote paths; Compose uses relative paths only.
- Git inside the connected folder cannot delete its own lock files until file deletion is allowed for this folder → before step 1, deletion permission is requested once for the `DC Catalog` folder (or git is run from your own terminal).
- Vendored files drift or get corrupted → SHA-256 recorded in `static/vendor/VENDOR.md`; QA-07 checks presence and version.
- Moving `SLICES.md` and `slices/` into `docs/` while the workflow is running → the move happens in step 1, before any other edit; the plugin looks for `docs/SLICES.md` first.

## Approvals

- 2026-11-12 v1 approved and locked by Abiy
- 2026-11-12 v2 (amendment) approved by Abiy

## Amendments

- v2 · 2026-11-12 · The GitHub repository was created as `abiyT/ipcom_dc_catalog` instead of the assumed `dc01-port-catalog` · Steps changed: 9 (repository already exists; only add `origin`) · QA points changed: S00-QA-15 (expected `origin` URL is now concrete); none added or removed · Assumption A5 updated.

## Out-of-plan findings

## Work log

- 2026-11-12 · started
- 2026-11-12 · step 1 · git repo on main in this folder (core.autocrlf false, core.fileMode false); PRD, SLICES.md, slices/, design-system-decisions.md, Wireframes/ → docs/; canvas HTML + PNG → docs/design/; corrected_links.csv → data/ (SHA-256 unchanged); .gitignore, .gitattributes, README.md. QA-08, QA-09 pass (run without Django in the workspace; rerun in Docker) · .gitignore, .gitattributes, README.md, docs/, data/
- 2026-11-12 · steps 2–8 · code written: config/ (settings from env), apps/core (health view, context processor), templates/, static/css (tokens, base), vendored fonts + HTMX with VENDOR.md checksums, Dockerfile (prod/dev), compose.yaml + compose.override.yaml, docker/ (entrypoint, nginx), scripts/smoke.py, docs/QA.md, tests/slices/test_s00_foundation.py. ruff check and format pass. Django could not be run in the workspace (no PyPI access), so steps 2, 3, 4, 6, 7, 8 stay unticked until the tests run in Docker on the PC
- 2026-11-12 · step 5 · tokens.css (19 Night + 6 Print tokens, Print under [data-theme="print"] and @media print) and base.css; QA-05, QA-06, QA-13 pass · static/css/
- 2026-11-12 · step 9 · origin = https://github.com/abiyT/ipcom_dc_catalog.git; git ls-remote must be run on the PC (no GitHub access from the device shell) · .git/config
- 2026-11-12 · step 3 · first Docker build on the PC failed: gunicorn 26.2.2 exists as a GitHub tag but was never published to PyPI; pinned gunicorn==26.2.0 (latest 26.x on PyPI) · requirements.txt
- 2026-11-12 · step 10 · checked in the app's built-in browser against the running stack: Night background #0B0F1C and ink #E8ECF7; only localhost:8080 requests (page, 2 CSS, HTMX 2.0.11, 3 font files); Inter, JetBrains Mono and Noto Sans Ethiopic loaded; first Tab focuses "Skip to content" with a 2 px #9AA6F5 ring; at 360 px no horizontal scroll (scrollWidth 360). QA-16, QA-17, QA-18 pass; QA-19 (print preview) still to check
- 2026-11-12 · step 3 · pytest and ruff were "not found" in the app container: the prod and dev targets were both tagged dccatalog-app:latest, so `docker compose -f compose.yaml build` replaced the dev image. App image now tagged dccatalog-app:prod (compose.yaml) and dccatalog-app:dev (compose.override.yaml) · compose.yaml, compose.override.yaml
- 2026-11-12 · step 9 · on the PC: `git ls-remote origin` exits 0 with no output (repository reachable and empty); only branch main; origin https://github.com/abiyT/ipcom_dc_catalog.git. QA-15 passes · .git/config
- 2026-11-12 · steps 3, 7 · on the PC: dev and prod images build, stack comes up, smoke check passes (5/5 URLs 200 from nginx), `manage.py check` no issues, `makemigrations --check` no changes. QA-11 passes
- 2026-11-12 · note · Noto Sans Ethiopic woff2 taken from the Fontsource font-files repository (Ethiopic subset, variable weight, OFL), because notofonts publishes only TTF/OTF in git and converting needed a library that couldn't be built here · static/fonts/, static/vendor/VENDOR.md
- 2026-11-12 · steps 2, 3, 4, 6, 8 · on the PC in the dev container: `pytest -q` 13 passed (S00-QA-01 to QA-10, QA-12 to QA-14, incl. PostgreSQL 17 for QA-02); `ruff check` all passed; `ruff format --check` 18 files already formatted · tests/slices/test_s00_foundation.py
- 2026-11-12 · step 10 · Print theme checked in the built-in browser by switching to data-theme="print" (same token values as @media print): white #FFFFFF background, #111827 ink, #9CA3AF rules, no dark surfaces; 2 @media print rule groups loaded. QA-19 to be confirmed with Ctrl+P at ship
- 2026-11-12 · dry run of the ship gates · G1 only S00 files untracked (89, incl. docs and data), secrets check empty, .env ignored; G2 pass; G3 no issues; G4 no changes detected; G5 13 passed; G6 dev and prod images build; smoke check passed; QA-15 pass
- 2026-11-12 · ready
- 2026-11-12 · step 3 (fix after ship run 1) · container user home moved from /app to /home/app so gunicorn's control socket stays out of the mounted source; `.gunicorn/` added to .gitignore · Dockerfile, .gitignore
- 2026-11-13 · gates and automated QA rerun on the PC after the fix (ship run 2) · ready

## QA record

### 2026-11-12 · plan v2 · ship run 1 · stopped at commit (G1)

Run on the developer PC (Windows, Docker Desktop) in the dev container, `docker compose run --rm app …`, stack up with `docker compose up -d --wait`. Gates G2–G6 and the automated points ran at 20:00–20:01 on the final code; only `docs/slices/S00-project-foundation.md` and `docs/SLICES.md` (status lines) changed afterwards.

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G1 | gate | pass | 89 untracked files, all S00; no commits yet; secrets check empty; `.env` ignored |
| G2 | gate | pass | `ruff check .` all passed; `ruff format --check .` 18 files already formatted |
| G3 | gate | pass | `manage.py check`: no issues |
| G4 | gate | pass | `makemigrations --check --dry-run`: no changes detected |
| G5 | gate | pass | `pytest -q`: 13 passed |
| G6 | gate | pass | `docker compose build` (dccatalog-app:dev) and `docker compose -f compose.yaml build` (dccatalog-app:prod) |
| Smoke | gate | pass | `scripts/smoke.py http://nginx`: 5/5 URLs 200 from nginx |
| S00-QA-01 | auto | pass | in the 13 passed |
| S00-QA-02 | auto | pass | PostgreSQL 17 |
| S00-QA-03 | auto | pass | |
| S00-QA-04 | auto | pass | |
| S00-QA-05 | auto | pass | |
| S00-QA-06 | auto | pass | |
| S00-QA-07 | auto | pass | |
| S00-QA-08 | auto | pass | |
| S00-QA-09 | auto | pass | |
| S00-QA-10 | auto | pass | |
| S00-QA-11 | auto | pass | smoke check above |
| S00-QA-12 | auto | pass | |
| S00-QA-13 | auto | pass | |
| S00-QA-14 | auto | pass | |
| S00-QA-15 | auto | pass | only `main`; origin https://github.com/abiyT/ipcom_dc_catalog.git; `git ls-remote origin` exit 0, empty |
| S00-QA-16 | manual | pass | confirmed by Abiy |
| S00-QA-17 | manual | pass | confirmed by Abiy |
| S00-QA-18 | manual | pass | confirmed by Abiy |
| S00-QA-19 | manual | pass | confirmed by Abiy |

Waivers: none.

Result: not shipped. `git add -A` on the PC failed: gunicorn 26 creates its control socket at `$HOME/.gunicorn/gunicorn.ctl`, the container user's home was `/app`, and in development `/app` is the bind-mounted working folder, so a Unix socket appeared in the repository and git could not index it. G1 (clean change set) fails. Back to in-progress for a fix in step 3 (Docker images).

### 2026-11-13 · plan v2 · ship run 2 · all passed

Rerun after the step 3 fix (container user home /home/app; `.gunicorn/` ignored). Same machine and method as run 1.

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G1 | gate | pass | 89 untracked files, all S00; the old gunicorn socket removed itself when the old container stopped and no new one appears in the tree (an empty, ignored `.gunicorn/` folder remains); secrets check empty; `.env` ignored |
| G2 | gate | pass | `ruff check .` all passed; `ruff format --check .` 18 files already formatted |
| G3 | gate | pass | `manage.py check` no issues (run 1; no Python or settings change since) |
| G4 | gate | pass | `makemigrations --check` no changes (run 1; no model change since) |
| G5 | gate | pass | `pytest -q`: 13 passed in 4.97 s on the rebuilt dev image |
| G6 | gate | pass | dccatalog-app:dev and dccatalog-app:prod built; `up -d --wait` db, app, nginx Healthy |
| Smoke | gate | pass | the 5 checks of `scripts/smoke.py`, run from the browser against the recreated stack: all 200, `Server: nginx`, `Cache-Control: max-age=3600` on static files |
| S00-QA-01 to QA-10, QA-12 to QA-14 | auto | pass | in the 13 passed |
| S00-QA-11 | auto | pass | smoke above |
| S00-QA-15 | auto | pass | unchanged since run 1: only `main`; origin reachable and empty |
| S00-QA-16 to QA-19 | manual | pass | confirmed by Abiy in run 1; templates and static files are unchanged since (run 2 changed only Dockerfile and .gitignore) |

Waivers: none.
