# S15 · Go-live hardening

Status: shipped
Plan version: 2
Depends on: S05, S08, S09, S12, S13, S14
Locked: 2026-11-30 by Abiy
Shipped: 2026-12-02 · tag slice/S15

## Goal

After this slice the DC Catalog is ready to install on the client's server and go live:
- it runs over HTTPS with the client's certificate (a self-signed one until it arrives), with secure cookies and Django's deployment checks clean;
- administrators can turn on two-step sign-in with an authenticator app;
- the database is dumped every night, kept 30 days and copied to a network share off the VM, and a dump has been restored on a separate test machine;
- every page stays under 1 second with 10 pods of synthetic data;
- a deployment and restore runbook and an administrator guide are written;
- the go-live acceptance criteria are all ticked, with their evidence, in one record.

## Sources

- SLICES.md: S15 entry.
  - Optional authenticator-app sign-in for administrators; HTTPS in nginx with the client's certificate.
  - Nightly `pg_dump` kept 30 days and copied off the VM; restore tested on a test VM.
  - Performance check at 10 pods (synthetic data): every page under 1 second.
  - Deployment and restore runbook, administrator guide, and the full go-live acceptance run.
  - "Done when": every acceptance criterion is ticked.
  - Open questions that block it: "Server: Linux VM with Docker allowed? Where does the HTTPS certificate come from?" and "Who are the administrators?" (A1–A3 below).
- PRD:
  - NFR Security: HTTPS with the client's certificate; hashed passwords; account lockout; role check on every write; optional two-factor sign-in for administrators.
  - NFR Backup: nightly database dump kept 30 days and copied off the VM; a restore is tested before go-live.
  - NFR Performance: any page under 1 second at up to 10 pods (about 1,000 links and 15,000 ports).
  - NFR Availability: automatic container restart. NFR Maintainability: data model, administrator guide, deployment and restore runbook handed over at go-live. NFR Hosting: client VM, internal network only.
  - Architecture: Docker Compose with app, database and nginx for HTTPS; one VM with 2 vCPU, 4 GB RAM, 40 GB disk.
  - Data migration steps 3–5 (production import, physical audit) and the risks "only one person knows the system" (at least 2 administrators, guide and runbook) and "physical changes without updating the app" (audit every 6 months).
  - Go-live acceptance criteria (all ten), in particular "A nightly backup is restored successfully on a test VM" (S15).
- Wireframes:
  - WF-01 State C and note 5: "Two-step sign-in · Enter the 6-digit code from your authenticator app · Verify"; optional, recommended for administrators. Note 2: lock for 15 minutes after 5 failed attempts. Note 6: keep the deep link through sign-in.
  - WF-15: a "2FA" column (On / —) in the Users table; note 4: at least 2 administrators.
- Design: `design-system-decisions.md` (forms as in S01; nothing told by colour alone).
- Earlier slices that left work here:
  - S00 A1/A2: the server is a Linux VM with Docker Compose; HTTP on port 8080 until S15. `docs/QA.md` G3 adds `check --deploy` from S15.
  - S01: two-step sign-in, secure cookies, `check --deploy`, the named administrators for go-live (A7).
  - S03: production import and physical audit go into the runbook; TR02 must be confirmed identical to TR01 before the production import.
  - S10: the QR code address must be set (setting or `CATALOG_PUBLIC_URL`) before printing labels; a later address change needs reprinting.
  - S11 finding: static files keep their names between versions, so browsers keep an old style sheet after an update.
  - S12: retention and backup of the history.
- Data: loaded DC01 (377 links, 46 racks, 6,960 ports); the development database also has the S11–S14 checks (DC01-P03-IT10 and changes up to the S14 checks).

## Scope

**In**
- **HTTPS (server stack):**
  - nginx on the server listens on 443 with `certs/cert.pem` and `certs/key.pem` (a folder on the server, never committed); port 80 answers with a redirect to HTTPS; TLS 1.2 and 1.3 only.
  - Django with `DJANGO_HTTPS=1`: secure session and CSRF cookies, HSTS, redirect to HTTPS (the health check exempt); `manage.py check --deploy` clean.
  - Development keeps plain HTTP on 8080 (the override uses its own nginx file).
  - A script makes a self-signed test certificate until the client's arrives; the runbook says how to install the client's PEM files.
  - Static files get versioned names on the server (manifest storage), so an update never leaves an old style sheet in a browser (S11 finding).
- **Two-step sign-in (administrators, optional):**
  - Time-based 6-digit codes (RFC 6238, 30 s, SHA-1), built with the Python standard library; codes one step before or after are accepted; a code can't be used twice.
  - "Two-step sign-in" on the administrator's account page: turn on with a QR code (and the key written out) for the authenticator app, confirmed by a first code; turn off with a current code.
  - At sign-in, an administrator with it turned on enters a code after the password (WF-01 State C); wrong codes count toward the same lock (5 failures, 15 minutes); the deep link is kept.
  - Users page: a "2FA" column (On / —); another administrator can turn it off for an account that lost its phone, with a reason; every change is an account event.
- **Backups:**
  - A `backup` service in the server stack makes a `pg_dump` custom-format dump every night (02:30 by default), checks that it can be read, keeps 30 days, and copies each dump to the off-VM folder (a network share mounted on the VM), which also keeps 30 days.
  - "Back up now" from the command line; the log says what was written, copied and pruned.
  - A restore script puts a dump back into a stack (stop the app, recreate the database, restore, start, migrate).
  - A restore check: a dump restored into a scratch database has the same row count in every table.
- **Performance at 10 pods:** a synthetic site DC02 with 10 pods and 2 telecom rooms, its standard links inside each pod and a mesh between pods, alongside loaded DC01; every main page under 1 second.
- **Documents:**
  - `docs/runbook.md`: server, install, certificate, network share, first start, administrators, production build and import, QR address and labels, backups, restore and the restore test, updates, troubleshooting.
  - `docs/admin-guide.md`: everyday administrator tasks.
  - `docs/acceptance.md`: the ten go-live criteria, each with where it is proven and its evidence, ticked at ship time.
- **Gates:** `docs/QA.md` G3 gains the `check --deploy` command with production settings, and the smoke check gains an HTTPS variant for the server stack.

**Out** (belongs elsewhere)
- Installing on the client's server, the client's real certificate, the real network share, the named administrators, the production import and the physical audit → done at installation by following the runbook (no slice).
- Restoring on the client's own test VM → repeated at installation by the runbook (A4).
- Port states and overrides in a re-importable export (S13 open question) → not in phase 1; noted under Open questions.
- LDAP or Active Directory sign-in → phase 2 (S01).
- Cable labels → S16. Read-only API → S17.
- Monitoring and alerting beyond the backup log and container restart → not required by the PRD.

## Data and migrations

- `accounts` migration `0002_two_step`: `User.totp_secret` (base32 text, blank when off), `User.totp_enabled_at` (when it was turned on), `User.totp_last_step` (the last accepted 30-second step, against reuse). Account event types gain "Two-step sign-in turned on", "turned off", "reset by an administrator" and "Two-step code wrong".
- No catalog changes; the 377 imported links and the change log are unchanged.
- The synthetic DC02 exists only inside its test (rolled back).

## Steps

- [x] **1. HTTPS settings and deployment checks.**
  - `DJANGO_HTTPS` in settings: secure cookies, HSTS (1 year), SSL redirect with `/health/` exempt.
  - `check --deploy` clean with production settings; `docs/QA.md` G3 command; `.env.example` gains `DJANGO_HTTPS`, `HTTPS_PORT` and the backup settings.

  Files: `config/settings.py`, `.env.example`, `docs/QA.md`, `tests/slices/test_s15_golive.py`. Done when: QA-01 passes. QA: S15-QA-01
- [x] **2. nginx with HTTPS on the server stack.**
  - `docker/nginx/https.conf` (443, certificates from `certs/`, 80 → 301, TLS 1.2/1.3); `default.conf` becomes `http.conf` for development; `compose.yaml` publishes `HTTPS_PORT` and mounts `certs/`; the override keeps HTTP.
  - Manifest static storage on the server stack.
  - `openssl` in the dev image and `scripts/make_test_cert.sh`; `scripts/https_check.py` for the server stack.

  Files: `docker/nginx/{https,http}.conf`, `compose.yaml`, `compose.override.yaml`, `Dockerfile`, `config/settings.py`, `scripts/{make_test_cert.sh,https_check.py}`, `.gitignore`. Done when: QA-02 passes. QA: S15-QA-02
- [x] **3. Time-based codes.** `apps/accounts/totp.py` (secret, code, verify with ±1 step and no reuse, `otpauth://` address); the `User` fields and migration `0002_two_step`. Files: `apps/accounts/{totp,models}.py`, `apps/accounts/migrations/0002_two_step.py`. Done when: QA-03 passes. QA: S15-QA-03
- [x] **4. Turn two-step sign-in on and off.** Account page section for administrators: QR code (segno) and key, confirm with a code; turn off with a code; account events. Files: `apps/accounts/{views,services,urls,forms}.py`, `templates/accounts/two_step*.html`. Done when: QA-04 passes. QA: S15-QA-04
- [x] **5. The second sign-in step.** After the password, administrators with it on enter a code (WF-01 State C); the lock counts wrong codes; the deep link is kept; a half-finished sign-in ends after 5 minutes. Files: `apps/accounts/{views,services}.py`, `templates/accounts/sign_in_code.html`. Done when: QA-05 passes. QA: S15-QA-05
- [x] **6. Users page and reset by another administrator.** "2FA" column; "Turn off two-step sign-in" for another administrator's account with a reason. Files: `apps/accounts/{views,services}.py`, `templates/accounts/{users,user_action}.html`. Done when: QA-06 passes. QA: S15-QA-06
- [x] **7. Nightly backups.** `docker/backup.sh` and the `backup` service: schedule, `pg_dump -Fc`, read check, 30-day prune locally and in the off-VM folder, "now" mode, log lines. (v2) The shipped S00-QA-12 check allows the `backup` service next to `app`, `db` and `nginx`, with the same rules (restart, no inline secrets, only nginx publishes ports). Files: `docker/backup.sh`, `compose.yaml`, `.env.example`, `scripts/backup_check.sh`, `tests/slices/test_s00_foundation.py` and `docs/slices/S00-project-foundation.md` (v2). Done when: QA-07 and the amended S00-QA-12 pass. QA: S15-QA-07
- [x] **8. Restore and the restore check.** `scripts/restore.sh` (into a stack) and `scripts/restore_check.sh` (dump → scratch database → equal row counts in every table, then drop the scratch database). Files: `scripts/{restore,restore_check}.sh`. Done when: QA-08 passes. QA: S15-QA-08
- [x] **9. Performance at 10 pods.** A synthetic DC02 builder (10 pods from the standard templates, the standard links inside each pod and a mesh between pods) used by a test that times every main page. Fix any page that is too slow, within this slice. Files: `apps/catalog/synthetic.py`, `tests/slices/test_s15_golive.py`, and any page code that needs it. Done when: QA-09 passes. QA: S15-QA-09
- [x] **10. Runbook and administrator guide.** `docs/runbook.md` and `docs/admin-guide.md`, written from the scripts and pages as they are. Files: `docs/{runbook,admin-guide}.md`, `README.md` (links). Done when: QA-10 and QA-11 pass. QA: S15-QA-10, S15-QA-11
- [x] **11. Acceptance record and viewer recheck.** `docs/acceptance.md` with the ten criteria, where each is proven and the evidence to fill at ship time; viewers can't reach any new page. Files: `docs/acceptance.md`, `tests/slices/test_s15_golive.py`. Done when: QA-12 and QA-13 pass. QA: S15-QA-12, S15-QA-13
- [x] **12. Hands-on checks.** HTTPS in a browser, two-step sign-in with a real authenticator app, the restore on a separate test machine, and the go-live checks a person must do. Done when: QA-14 to QA-17 pass when tried locally. QA: S15-QA-14, S15-QA-15, S15-QA-16, S15-QA-17

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s15_golive.py` and run with `docker compose run --rm app pytest -k s15_qaNN`; QA-02, QA-07 and QA-08 run their scripts as written. Database tests use loaded DC01 unless stated, and their changes are rolled back.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S15-QA-01 | auto | Deployment settings | `pytest -k s15_qa01`, then `docker compose run --rm -e DJANGO_DEBUG=0 -e DJANGO_HTTPS=1 -e DJANGO_SECRET_KEY=<50 random characters> -e DJANGO_ALLOWED_HOSTS=dccatalog.test app python manage.py check --deploy --fail-level WARNING` | **Test:** with `DJANGO_HTTPS=1` the settings have `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` and `SECURE_SSL_REDIRECT` true, `SECURE_HSTS_SECONDS` 31536000, and `/health/` exempt from the redirect; a request to `/sign-in/` with `X-Forwarded-Proto: http` is redirected to `https://`, and one with `https` gets a `Strict-Transport-Security` header; without the flag none of this applies (development). **Command:** "System check identified no issues (0 silenced)." | NFR Security; S01 out-of-scope note; QA.md G3 |
| S15-QA-02 | auto | HTTPS server stack | `scripts/make_test_cert.sh`, then `docker compose -f compose.yaml -p dccatalog-https up -d --wait` with `HTTP_PORT=18080`, `HTTPS_PORT=18443`, `DJANGO_HTTPS=1`; `docker compose -f compose.yaml -p dccatalog-https run --rm app python scripts/https_check.py nginx`; then `down -v` | Ends with "HTTPS check passed." after: `http://nginx/sign-in/` answers 301 to `https://…/sign-in/`; `https://nginx/health/` (test certificate) is 200 with "Database: OK"; `/sign-in/` over HTTPS has `Strict-Transport-Security: max-age=31536000`, and its `csrftoken` cookie is `Secure`; TLS 1.1 is refused; the page's style sheets have versioned names (`/static/css/base.<hash>.css`) and load with 200. The development stack still answers on `http://localhost:8080`. | NFR Security (HTTPS with the client's certificate); S11 finding |
| S15-QA-03 | auto | Time-based codes | `pytest -k s15_qa03` | RFC 6238 SHA-1 test values with the 20-byte secret "12345678901234567890": time 59 gives "287082", time 1111111109 gives "081804", time 1234567890 gives "005924". A code from 30 s before or after is accepted, from 60 s is refused; the same step accepted twice is refused the second time. The `otpauth://totp/DC%20Catalog:abiy.admin?secret=…&issuer=DC%20Catalog` address carries a 32-character base32 secret. | WF-01 note 5 |
| S15-QA-04 | auto | Turn two-step sign-in on and off | `pytest -k s15_qa04` | As `abiy.admin`, `/account/two-step/` shows "Two-step sign-in: off", a QR code (SVG) and the key in groups of four; posting a wrong code → "That code didn't match. Check the time on your phone and try again." and it stays off; the right code → "Two-step sign-in is on." and account event "Two-step sign-in turned on". Turning off needs a current code; then "Two-step sign-in is off." and event "turned off". As `tech.viewer` the page returns 403 (administrators only). | WF-01 note 5; NFR Security |
| S15-QA-05 | auto | Second sign-in step | `pytest -k s15_qa05` | `abiy.admin` with two-step on, signing in at `/sign-in/?next=/r/<IT07 id>/` with the right password, is not signed in yet and sees "Two-step sign-in" and "Enter the 6-digit code from your authenticator app."; the right code signs in and goes to `/r/<IT07 id>/`. Four wrong codes show "Wrong code. 1 attempt left before the account locks for 15 minutes." (counting the password attempts of the same lock); the fifth locks the account with the S01 lock message. A code entered more than 5 minutes after the password → "Sign-in took too long. Start again." Administrators without two-step and all viewers sign in as before. | WF-01 notes 2, 5, 6 |
| S15-QA-06 | auto | Users page and reset | `pytest -k s15_qa06` | `/users/` has a "2FA" column: "On" for `abiy.admin` (two-step on), "—" for the others. `second.admin` turns it off for `abiy.admin` with reason "Lost phone" → "Two-step sign-in is off for abiy.admin."; event "Two-step sign-in reset by an administrator" with the reason; `abiy.admin` then signs in with the password only. Without a reason → "Give a reason." and nothing changes. An administrator can't reset their own account there (they use their account page). | WF-15; S15 A5 |
| S15-QA-07 | auto | Nightly backups | `scripts/backup_check.sh` | Ends with "Backup check passed." after it runs the backup service once in "now" mode against the development database with a temporary local and off-VM folder: one file `dccatalog-<YYYY-MM-DD-HHMM>.dump` in each, readable by `pg_restore --list`; dumps dated 31 days back are pruned from both folders and ones 29 days back are kept; the log names the dump, its size, the copy and the pruned files. The service's schedule defaults to 02:30 (`BACKUP_TIME`), 30 days (`BACKUP_KEEP_DAYS`) and the off-VM folder `BACKUP_OFFSITE_DIR`; it has `restart: unless-stopped`. | NFR Backup |
| S15-QA-08 | auto | Restore check | `scripts/restore_check.sh` | Ends with "Restore check passed." after restoring a fresh dump of the development database into a scratch database: every table of the catalog, imports and accounts apps (catalog rows, links, history, changes, users, account events) has the same row count as the source, `django_migrations` lists the same migrations, and the scratch database is dropped afterwards. | NFR Backup; go-live acceptance (restore) |
| S15-QA-09 | auto | Performance at 10 pods | `pytest -k s15_qa09` | With synthetic DC02 next to DC01 (DC02: 10 pods, 2 telecom rooms, 112 racks, 16,608 ports, 810 links: 75 inside each pod and 60 mesh), each of these takes under 1 second: DC02 site overview, a DC02 pod view, the DC02-P10-NT01 elevation, a panel view, a link page, a trace from DC02-P10-NT01-FPP42-01, search "P10-NT01", utilisation (site and a pod), the change log, the phone rack page, the Grow page and the link list CSV of DC02. The database then holds over 1,100 links and over 15,000 ports. | NFR Performance |
| S15-QA-10 | auto | Runbook | `pytest -k s15_qa10` | `docs/runbook.md` has the sections Server, Install, Certificate, Network share, First start, Administrators, Production build and import, QR address and labels, Backups, Restore, Restore test, Updates, Troubleshooting; it names every script it uses (`make_test_cert.sh`, `restore.sh`, `restore_check.sh`, `backup_check.sh`) and every `.env` setting in `.env.example`, and each of those exists. | NFR Maintainability; S03, S10 notes |
| S15-QA-11 | auto | Administrator guide | `pytest -k s15_qa11` | `docs/admin-guide.md` has the sections Users and roles, Two-step sign-in, Re-patch a link, Add or decommission a link, Trunk details and port status, Change log and revert, Bulk import, Exports, Grow the site, QR labels, Audit; each page it names exists in the URL configuration. | NFR Maintainability; PRD risk (only one person knows the system) |
| S15-QA-12 | auto | Acceptance record | `pytest -k s15_qa12` | `docs/acceptance.md` lists the ten PRD go-live criteria word for word, each with the slice and QA points that prove it (for example "A standard IT rack … 72 ports" → S14-QA-02, S14-QA-18) and an Evidence column. At ship time every row is ticked with its evidence. | SLICES S15 "Done when" |
| S15-QA-13 | auto | Viewers change nothing (recheck) | `pytest -k s15_qa13` | As `tech.viewer`: `/account/two-step/` and the reset action on `/users/` return 403 for GET and POST; viewers' sign-in has no second step. No account event or user field changes. | Go-live acceptance (a viewer cannot change any data) |
| S15-QA-14 | manual | HTTPS in a browser | 1. Run `scripts/make_test_cert.sh` and start the server stack (`-p dccatalog-https`, ports 18080/18443). 2. Open `http://localhost:18080/` and `https://localhost:18443/` in a browser; accept the test certificate. 3. Sign in and open a rack. | `http` goes to `https`; the browser shows a secure connection with the test certificate's name; pages and styles load; sign-in works. Then `down -v`. | NFR Security |
| S15-QA-15 | manual | Two-step sign-in with a real app | 1. As an administrator on the development build, Account → Two-step sign-in. 2. Scan the QR code with an authenticator app on a phone and confirm with its code. 3. Sign out and sign in again with the password and the phone's code. 4. Turn it off again. | The app shows "DC Catalog" with the username; its codes work at sign-in; the page and messages match WF-01 State C. | WF-01 State C |
| S15-QA-16 | manual | Restore on a separate test machine | 1. Run "back up now" on the development stack. 2. Start a separate server stack on the PC as the test machine (`-p dccatalog-restoretest`, its own ports and empty volumes). 3. Restore the dump into it with `scripts/restore.sh`. 4. Sign in there. | The test stack shows the same site totals, rack count, link count and latest changes as the development stack at the time of the dump, the history drawer opens, and an export downloads. Then `down -v`. | Go-live acceptance (a nightly backup is restored on a test VM), per A4 |
| S15-QA-17 | manual | Go-live checks a person makes | 1. On a phone over the HTTPS test stack (or the development build if the phone can't reach it), scan a rack QR label. 2. Time an administrator re-patching a link from the rack page, with a reason. 3. Tick each row of `docs/acceptance.md` with its evidence. | The scan opens that rack's page after sign-in and any panel is one tap away; the re-patch takes under 2 minutes and the change log shows before and after; all ten criteria are ticked. | Go-live acceptance (all) |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1 (answers "Linux VM with Docker allowed?"): the server is a Linux VM with Docker Compose, as in S00 A1.
- A2 (answers "Where does the HTTPS certificate come from?"): the client provides a certificate and key as PEM files (`cert.pem` with the chain, `key.pem`), placed in `certs/` on the server; until then a self-signed test certificate is used. Agreed 2026-11-30.
- A3: the off-VM copy goes to a network share (SMB or NFS) mounted on the VM; the backup service copies each dump there (`BACKUP_OFFSITE_DIR`). Mounting the share is a runbook step. Agreed 2026-11-30.
- A4: the restore test is proven at S15 ship on the PC as a separate test machine (a fresh server stack with its own volumes); the runbook repeats it on the client's test VM at installation. Agreed 2026-11-30.
- A5: an administrator who loses their phone gets back in when another administrator turns two-step sign-in off for them, with a reason; there are no recovery codes. The PRD's minimum of 2 administrators makes this possible. Agreed 2026-11-30. The command-line `create_admin` remains the break-glass for the last administrator.
- A6: two-step sign-in is for administrators only and optional; viewers sign in with a password as before.
- A7: the TOTP secret is stored in the database as text; database dumps are therefore kept as sensitive as the database (runbook).
- A8: the named administrators for go-live and the production import are done at installation by the runbook, not in this slice.

## Open questions

- Who are the administrators for go-live, and roughly how many viewers? — blocks: no (A8; installation).
- Port states and overrides are not in any re-importable export (S13). Is that acceptable for go-live, or a phase 2 item? — blocks: no (decide with the client; noted in the acceptance record).
- Which network share and which hostname will the server have? — blocks: no (A2, A3; settings in `.env`).

## Risks

- **The slice is large** (12 steps: security, operations, documents). Mitigation: steps are independent; if it runs long, split into S15a (HTTPS, two-step) and S15b (backups, performance, documents, acceptance) through an amendment.
- **Locking out every administrator with two-step sign-in.** Mitigation: another administrator can reset it (A5); `create_admin` on the server is the last resort; the runbook says so.
- **Backups silently stop.** Mitigation: the backup log lines and a "check the last backup" step in the runbook's weekly routine; container restart.
- **A page is slow at 10 pods.** Mitigation: QA-09 names every page; fixes happen in step 9.
- **The HTTPS test stack collides with the development stack** (ports, volumes). Mitigation: its own project name and ports, and `down -v` after each check.

## Approvals

- 2026-11-30 v1 approved and locked by Abiy
- 2026-11-30 v2 approved by Abiy

## Amendments

- v2 · 2026-11-30 · The shipped S00-QA-12 requires `compose.yaml` to have exactly the services app, db and nginx, but step 7 adds the `backup` service. S00-QA-12 now allows the backup helper with the same rules for every service. · Step 7 changed · QA changed: S00-QA-12 (in the S00 plan, noted there). Also noted: the development nginx file keeps the name `default.conf` (S10-QA-17 reads it); step 2's rename to `http.conf` is dropped.

## Out-of-plan findings

## Work log

- 2026-11-30 · started
- 2026-11-30 · step 1 · `DJANGO_HTTPS` (secure cookies, HSTS 1 year with subdomains and preload so `check --deploy` has no warnings, SSL redirect with `/health/` exempt); `check --deploy` command in `docs/QA.md` G3; `.env.example` gains `DJANGO_HTTPS`, `HTTPS_PORT` and the backup settings · `config/settings.py`, `.env.example`, `docs/QA.md`
- 2026-11-30 · step 2 · `docker/nginx/https.conf.template` (rendered by the nginx image with `HTTPS_PORT`; 80 → 301; TLS 1.2/1.3); the development file keeps its name `default.conf` (amendment v2 note: S10-QA-17 reads it) and the override renders the server template into an unused folder; `compose.yaml` publishes `HTTPS_PORT` and mounts `certs/`; app gets `DJANGO_HTTPS` from `.env` or the shell; manifest static storage whenever `DEBUG` is off; `openssl` in the dev image; `scripts/make_test_cert.sh`, `scripts/https_check.py`; `certs/`, `backups-offsite/` ignored by git and Docker · `docker/nginx/*`, `compose*.yaml`, `Dockerfile`, `scripts/*`, `.gitignore`, `.dockerignore`
- 2026-11-30 · step 3 · `apps/accounts/totp.py` (RFC 6238, standard library), `User.totp_*` fields, migration `0002_two_step` generated by Django; four account event types
- 2026-11-30 · step 4 · `/account/two-step/` (QR code with segno, key in groups of four, confirm with a code; off with a current code); "Two-step sign-in" in the account menu for administrators · `apps/accounts/{views,services,urls}.py`, `templates/accounts/two_step.html`, `templates/includes/account.html`, `static/css/base.css`
- 2026-11-30 · step 5 · second step after the password; the code form posts to `/sign-in/` with `step=code` and `/sign-in/code/` only shows it, so the S01-QA-13 rule (viewers get 403 on every write except the sign-in and password views) holds without change; wrong codes use the same lock; 5-minute limit · `apps/accounts/views.py`, `templates/accounts/sign_in_code.html`
- 2026-11-30 · step 6 · "2FA" column; "Turn off two-step sign-in" in the row menu for other administrators, with a reason (event detail) · `templates/accounts/{users,user_action}.html`, `apps/accounts/views.py`
- 2026-11-30 · step 7 · `docker/backup.sh` and the `backup` service (postgres:17; schedule, `pg_dump -Fc`, read check, 30-day prune locally and off-VM, copy only into a folder with the `.dccatalog-offsite` marker, `now` mode); S00-QA-12 allows the backup service (v2) · `docker/backup.sh`, `compose.yaml`, `scripts/backup_check.sh`, `tests/slices/test_s00_foundation.py`
- 2026-11-30 · step 8 · `scripts/restore.sh` (also `latest`) and `scripts/restore_check.sh` (35 tables and 31 migrations compared) · `scripts/*`
- 2026-11-30 · step 9 · `apps/catalog/synthetic.py` (DC02: 10 pods, 112 racks, 16,608 ports, 810 links) and the page timings; no page needed a fix
- 2026-11-30 · step 10 · `docs/runbook.md`, `docs/admin-guide.md`, README links
- 2026-11-30 · step 11 · `docs/acceptance.md` (the ten criteria word for word, where each is proven, evidence to fill at ship); viewer recheck · `tests/slices/test_s15_golive.py`
- 2026-12-01 · runs · run 2: ruff clean, no migration changes, `check` and `check --deploy` clean, S15/S01/S00 points 48 passed, backup and restore checks passed, HTTPS check of the server stack passed; run 3: full suite 270 passed (36 min), backup copied off-VM, restore into a separate test stack (47 racks, 381 links, 13 changes). (Run 1's log never appeared, but its migration and folders did; run 4 compared nothing because the script was passed the wrong way.)
- 2026-12-01 · step 12 · tried locally: QA-14 HTTPS — the server stack checks passed by script (run 2); the built-in browser refuses the self-signed test certificate, so the in-browser look is for the ship run in a normal browser. QA-16 restore on a separate test stack — after restoring the newest dump, `scripts/compare_stack.py` (a small helper, also in the runbook) printed the same in both stacks: 6 rooms, 47 racks, 381 links (377 active), 7,032 ports, 13 changes, the same site overview figures and latest three changes, history page and export 200. QA-15 (authenticator app on a phone) and QA-17 (QR scan on a phone, timed re-patch, ticking the acceptance record) need Abiy's phone and are done at the ship run
- 2026-12-01 · run 6: ruff clean, S15 points 12 passed · ready
- 2026-12-02 · QA-15 fix after the failed ship run: the two-step QR code is drawn with a viewBox (segno `omitsize=True`), so it scales to its 200 px box instead of being cropped; QA-04's test checks the viewBox · `apps/accounts/views.py`, `tests/slices/test_s15_golive.py`. Run 7: ruff clean, S15 points 12 passed; on the page the QR shows whole and OpenCV decodes it from a screenshot as `otpauth://totp/DC%20Catalog:demo.admin?secret=…&issuer=DC%20Catalog`, matching the key shown · ready

## QA record

### QA run 2026-12-01 (plan v2) · FAILED

The first ship run's output went to the window only (a `)` in a status line closed the logging block; the same had hit run 1), so it was run again; this is the second run.

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits |
| G1 | gate | pass | only S15 files changed (plus the S00 test, amendment v2); secrets check empty (`.env`, `certs/`, `backups/` ignored); unpushed: plan(S15) lock v1, amend v2 |
| G2 | gate | pass | ruff check and format clean (136 files) |
| G3 | gate | pass | `check`: no issues; `check --deploy` with production settings: "System check identified no issues (0 silenced)." |
| G4 | gate | pass | no changes detected; accounts 0002_two_step applied |
| G5 | gate | pass | 270 passed in 19 min 57 s |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed." |
| S15-QA-01, 03–06, 09–13 | auto | pass | 12 passed in 19 s (QA-09: DC02 built and every page timed in 8 s) |
| S15-QA-02 | auto | pass | "HTTPS check passed.": 301 to https://nginx:18443/sign-in/, health 200, HSTS max-age=31536000, Secure csrftoken, versioned style sheets, TLS 1.1 refused |
| S15-QA-07 | auto | pass | "Backup check passed." |
| S15-QA-08 | auto | pass | "Restore check passed.": 35 tables and 31 migrations equal, scratch database dropped |
| S15-QA-14 | manual | pass | checked by Abiy in his browser: http://localhost:18080 goes to https://localhost:18443, the test certificate shows, the sign-in page and its styles load |
| S15-QA-15 | manual | **fail** | checked by Claude (Abiy asked Claude to check): the QR code on Account → Two-step sign-in is cut off at the right and bottom. The SVG from segno has width and height 245 but no viewBox, and the page sets it to 200 px, so the box crops it instead of scaling it; OpenCV cannot decode it from the page, and a phone would fail the same way. The key written under it is complete. |
| S15-QA-16 | manual | not run | left for the next ship run (the server-side comparison of this run matched: 47 racks, 381 links, 377 active, 7,032 ports, 13 changes, same overview and latest changes) |
| S15-QA-17 | manual | not run | left for the next ship run |

Next: work-slice S15 to make the QR code scale to its box (segno `omitsize=True` gives a viewBox) and a test that the SVG has a viewBox; then ship again.

### QA run 2026-12-02 (plan v2) · PASSED

Run after the QA-15 fix (QR code drawn with a viewBox); log `.git/s15-ship2.log`.

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits |
| G1 | gate | pass | only S15 files changed (plus the S00 test, amendment v2); secrets check empty (`.env`, `certs/`, `backups/` ignored); unpushed: plan(S15) lock v1, amend v2 |
| G2 | gate | pass | ruff check: all checks passed; ruff format: 136 files already formatted |
| G3 | gate | pass | `check` and `check --deploy` with production settings: "System check identified no issues (0 silenced)." |
| G4 | gate | pass | no changes detected |
| G5 | gate | pass | 270 passed in 7 min 53 s |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed." |
| S15-QA-01, 03–06, 09–13 | auto | pass | 12 passed in 20 s (QA-04 now also checks the QR code has a viewBox and no fixed size) |
| S15-QA-02 | auto | pass | "HTTPS check passed." |
| S15-QA-07 | auto | pass | "Backup check passed.": one new dump locally and off-site, readable by pg_restore, 31-day-old dumps pruned, 29-day-old kept |
| S15-QA-08 | auto | pass | "Restore check passed.": tables and migrations equal, scratch database dropped |
| S15-QA-14 | manual | pass | checked by Abiy on 2026-12-01 (http → https, test certificate, sign-in and styles); the HTTPS stack set-up has not changed since |
| S15-QA-15 | manual | pass | checked by Claude on the development build (Abiy asked Claude to check). With no phone at hand, the QR code was read from the page with OpenCV and the codes were worked out by a separate TOTP calculator, the same way an authenticator app does it. The QR code shows whole and reads as `otpauth://totp/DC%20Catalog:demo.admin?secret=…&issuer=DC%20Catalog`, matching the key under it; confirming with a code turned it on ("Two-step sign-in is on."). Signed out, opened `/racks/31/`: password, then the WF-01 State C page ("Two-step sign-in · Enter the 6-digit code from your authenticator app.", lost-phone note, Start again); a correct code landed on DC01-P03-IT07. Two wrong entries on the way (Claude's typing slips) showed "Wrong code. 4 attempts left …", then 3. Turned off with a later code: "Two-step sign-in is off." |
| S15-QA-16 | manual | pass | checked by Claude: "back up now" wrote `dccatalog-2026-12-02-1024.dump` (340K); restored into the separate stack `dccatalog-restoretest` (ports 28080/28443, own volumes); `scripts/compare_stack.py`, signed in as an administrator, printed the same in both stacks: 6 rooms, 47 racks, 381 links (377 active), 7,032 ports, 13 changes, the same overview figures and latest three changes (#13 add rack DC01-P03-IT10, #12 edit template, #11 revert); history page 200, links export 200. The built-in browser refuses the self-signed certificate, so the stack was checked from the server side |
| S15-QA-17 | manual | pass | checked by Claude on the development build: the DC01-P03-IT07 label on `/qr/labels/` (P03 sheet) decodes to `http://localhost:8080/r/31/`; signed out at phone size it opened sign-in, then the IT07 phone page with FPP41 and CPP39 and every position one tap away. Re-patch of L0379 from the IT07 rack page (Edit link → spare DC01-P03-NT01-FPP30-04 → reason → review → save) took 31 s; change #14 shows L0379 Active → Decommissioned and L0382 created with both ends, with the reason. `docs/acceptance.md`: all ten rows ticked with evidence |

Test stacks `dccatalog-https` and `dccatalog-restoretest` removed with `down -v` after the run.
