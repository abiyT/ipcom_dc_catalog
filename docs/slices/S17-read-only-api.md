# S17 · Read-only API

Status: shipped
Plan version: 1
Depends on: S03
Locked: 2026-12-02 by Abiy
Shipped: 2026-12-03 · tag slice/S17

## Goal

After this slice, other systems can read the catalog as JSON: racks, panels, positions, ports and links, with the same labels, statuses and far ends the pages show, filtered and in pages. People who are signed in can open the API in their browser. Scripts and monitoring tools use a personal read-only API token that an administrator issues and can revoke. Nothing can be changed through the API.

## Sources

- SLICES.md: S17 entry (read-only JSON for racks, panels, positions, ports and links, with the same sign-in and roles; WF-18).
- PRD:
  - FR-15 (API: read-only JSON API for racks, panels, positions, ports and links, for future integrations; Should).
  - Users and roles: viewers read everything; only administrators change data; accounts are local; sessions expire after 30 minutes without activity.
  - Labeling convention: full labels (`DC01-P03-NT01-FPP36-01-P07`); link IDs never change.
  - Data model: ports n → n with one-to-one overrides; port status free, in use, faulty, reserved.
  - NFR Security (role check on every write), Performance (under 1 second at up to 10 pods, about 1,000 links and 15,000 ports), Maintainability (documented).
- Wireframes: WF-18 Exports and API.
  - The "Read-only API" card lists `GET /api/racks/`, `GET /api/panels/?rack=DC01-P03-NT01`, `GET /api/positions/?label=P03-IT07`, `GET /api/ports/?status=faulty`, `GET /api/links/?media=fiber` and "JSON · same sign-in and roles".
  - Note 3: FR-15 ("Should"), read-only JSON endpoints for future integrations, listed for administrators.
- Data: built and imported DC01 (S02, S03).
  - 46 racks (11 per pod: 2 network and 9 IT; 1 cross-connect per telecom room), 192 panels (98 fiber, 94 copper), 768 positions (754 in use, 14 spare), 6,960 ports (6,792 in use, 168 free), 377 links (189 fiber, 188 copper).
  - DC01-P03-NT01: 13 panels (7 fiber, 6 copper), 52 positions, 51 in use; FPP30-04 is spare.
  - DC01-P03-IT07: 2 panels, 8 positions, all in use; FPP41-01 → L0298.
  - L0298: Fiber, MPO-24, `DC01-P03-NT01-FPP36-01` / `DC01-P03-IT07-FPP41-01`, source cell Q67.
  - DC01-TR01-CR01: 29 links, 3 spare positions.
  - Synthetic DC02 (S15): 10 pods, 112 racks, 16,608 ports, 810 links.
- Builds on:
  - S01: local accounts, roles, `ViewerWriteGuardMiddleware`, `AccountEvent`, the Users page and its per-user actions with a reason, 30-minute sessions.
  - S02: models, labels (`labels.rack_label`, `position_label`, `port_label`, `link_id`), `Link.LIVE_STATUSES`.
  - S06: port status (faulty and reserved first, then in use when the position has a live link, else free).
  - S11: `services.far_end_port` (n → n with overrides).
  - S13: the Exports page (WF-18).
  - S15: two-step sign-in (a half-finished two-step sign-in is not signed in), synthetic DC02, the admin guide (S15-QA-11 fixes its `##` sections).

## Scope

**In**
- **Endpoints** (GET only; a new app `apps/api` under `/api/`):
  - `/api/`: an index with the site code and the five list URLs.
  - `/api/racks/` and `/api/racks/<id>/`
  - `/api/panels/` and `/api/panels/<id>/`
  - `/api/positions/` and `/api/positions/<id>/`
  - `/api/ports/` and `/api/ports/<id>/`
  - `/api/links/` and `/api/links/<link ID>/` (for example `/api/links/L0298/`)
- **Objects.** Every object has its `id`, its full `label` (or `link_id`), `url` (its API address) and `page_url` (its page in the app). Labels are always the full form.
  - Rack: room, room type, code, role (`network`, `it`, `cross_connect`), height, panels, positions, positions in use, `phone_url` (`/r/<id>/`).
  - Panel: rack, U, media, positions, ports per position, positions in use.
  - Position: rack, panel, number, media, state (`in_use`, `planned`, `spare`), link (ID and status, or null), far end (full label, or null).
  - Port: position, number, status (`in_use`, `free`, `faulty`, `reserved`), condition, note, link, far-end port (full label, following overrides; null when spare or when an override leaves it without a partner).
  - Link: link ID, status, media, trunk type, end A and end B (full labels, with rack labels), cable ID, length, polarity, install date, note, source cell, and active port overrides (A port, B port, reason).
- **Filters** (case-insensitive values; unknown values refused with 400 and a plain message):
  - racks: `room` (P03), `role`, `label` (part of the full label, for example `P03-IT07`);
  - panels: `rack` (full rack label), `room`, `media`, `label`;
  - positions: `rack`, `panel` (full panel label), `room`, `media`, `state`, `label`;
  - ports: `rack`, `panel`, `position` (full position label), `room`, `media`, `status`, `label`;
  - links: `media`, `status` (`active`, `planned`, `decommissioned` or `all`; default active and planned), `rack` (either end), `room` (either end), `label` (part of either end's label).
- **Paging:** lists come in pages, 100 by default, `page_size` up to 1,000. Each list answer gives `count`, `page`, `pages`, `page_size`, `next`, `previous` (relative URLs that keep the filters) and `results`.
  - The order is the site order: rooms (pods first), rack role and code, U top-down, position, port; links by link ID.
  - Refused: `page_size` outside 1–1,000 or not a number (400); a page past the end (404).
- **Sign-in (same accounts and roles):**
  - A signed-in browser session works as is; a half-finished two-step sign-in does not count.
  - An API token works with `Authorization: Bearer <token>` and acts as its user, with that user's role. A token in the query string is ignored.
  - Answers:
    - nothing usable: 401 `{"detail": "Sign in or send an API token."}` with `WWW-Authenticate: Bearer`;
    - an unknown or revoked token, or one whose user is disabled: 401 `{"detail": "Invalid or revoked API token."}`;
    - a session user who must set a new password: 403 `{"detail": "Set a new password before using the API."}`.
  - Every API answer is JSON, including 404s.
- **Read-only:** POST, PUT, PATCH and DELETE change nothing.
  - A viewer or anyone not signed in gets 403 (the S01 rule).
  - An administrator gets 405 `{"detail": "The API is read-only."}` with `Allow: GET, HEAD, OPTIONS`.
- **API tokens (administrators):**
  - On Admin → Users, each user's menu gets "API tokens" (`/users/<id>/api-tokens/`). It lists the user's tokens with name, prefix (`dcc_AbC1…`), created (when, by whom), last used, and Active or Revoked (when, by whom).
  - "Issue token" asks for a name (for example "NMS sync") and a reason. The token (`dcc_` plus 40 random characters) is shown once with "Copy it now; it can't be shown again." Only its SHA-256 hash and prefix are stored.
  - "Revoke" asks for a reason and stops the token at once.
  - Issuing and revoking are recorded as account events with the actor, the user, the token name and the reason.
  - Any active user can hold tokens; the guide recommends a dedicated viewer account for each integration.
- **Where it is listed:**
  - a "Read-only API" card on the Exports page (WF-18) with the five example GETs as links, "JSON · same sign-in and roles", and a pointer to the API guide;
  - `docs/api.md` (sign-in and tokens, every endpoint, its fields and filters, paging, errors, and examples with `curl` and PowerShell);
  - an "API tokens" subsection under "Users and roles" in `docs/admin-guide.md`.

**Out** (belongs elsewhere)
- Writing through the API (create, re-patch, decommission) → not planned; changes go through the forms, with their reasons.
- Endpoints for rooms, templates, the change log or utilisation → not planned (FR-15 names racks, panels, positions, ports and links).
- Tokens that expire on a date, per-endpoint scopes, rate limits → not planned; tokens are read-only and revocable.
- An OpenAPI or Swagger file → not planned; `docs/api.md` documents the API.
- Users managing their own tokens → not planned; administrators issue and revoke them.
- LDAP or Active Directory sign-in → later phase (PRD).

## Data and migrations

- New model `ApiToken` in `apps/accounts`:
  - `user` (the user it acts as), `name`;
  - `prefix` (the first 8 characters after `dcc_`), `key_hash` (SHA-256, unique);
  - `created_at`, `created_by`, `last_used_at`;
  - `revoked_at`, `revoked_by`, `revoke_reason`.
  - Never deleted.
- `AccountEvent.Type` gains `api_token_issued` and `api_token_revoked`.
- Both are in migration `accounts/0003_api_tokens`.
- No change to the catalog data; the 377 imported links are unchanged.
- No new dependency: JSON answers are built with Django's `JsonResponse` (no REST framework).

## Steps

- [x] **1. API tokens: model and service.**
  - `ApiToken`, the event types and migration `0003_api_tokens`.
  - `services.issue_api_token(user, name, by, reason)` returns the token once; `revoke_api_token(token, by, reason)`; `user_for_api_token(raw)` checks the hash, refuses revoked tokens and disabled users, and updates `last_used_at` (at most once a minute).

  Files: `apps/accounts/{models,services}.py`, `apps/accounts/migrations/0003_api_tokens.py`, `tests/slices/test_s17_api.py`. Done when: QA-01 passes. QA: S17-QA-01
- [x] **2. API core.**
  - New app `apps/api` (in `INSTALLED_APPS`, URLs under `/api/`).
  - An `api_view` wrapper: `@login_not_required`, signs in from the session or the Bearer token, and answers JSON 401/403/405 as listed under Scope. Its methods are GET, HEAD and OPTIONS, so the S01 middleware still refuses writes from viewers.
  - JSON 404 for unknown objects and API URLs.
  - The paging helper; the `/api/` index.

  Files: `apps/api/{__init__,apps,auth,paging,views,urls}.py`, `config/{settings,urls}.py`, tests. Done when: QA-02, QA-03 and QA-04 pass (QA-04 against the ports list once step 4 is done). QA: S17-QA-02, S17-QA-03, S17-QA-04
- [x] **3. Racks and panels.** Lists and details with their fields, filters and order, counting positions in use per rack and panel in one query each. Files: `apps/api/{serializers,views,filters}.py`, tests. Done when: QA-05 and QA-06 pass. QA: S17-QA-05, S17-QA-06
- [x] **4. Positions and ports.**
  - Lists and details with state, link and far end.
  - Port status as the panel page shows it, and the far-end port with overrides, worked out for a whole page at once (no query per row).

  Files: `apps/api/{serializers,views,filters}.py`, tests. Done when: QA-07 and QA-08 pass. QA: S17-QA-07, S17-QA-08
- [x] **5. Links.** List and detail by link ID, with the default statuses, the filters on either end, trunk details and active overrides. Files: `apps/api/{serializers,views,filters}.py`, tests. Done when: QA-09 passes. QA: S17-QA-09
- [x] **6. Token pages for administrators.**
  - "API tokens" in each user's menu on the Users page.
  - The token list, "Issue token" (name and reason; the token shown once), and "Revoke" (reason).
  - Administrators only.

  Files: `apps/accounts/{views,urls,forms}.py`, `templates/accounts/{api_tokens,api_token_issued}.html`, `templates/accounts/users.html`, tests. Done when: QA-10 passes. QA: S17-QA-10
- [x] **7. Exports card and guides.**
  - The "Read-only API" card on the Exports page.
  - `docs/api.md`.
  - The "API tokens" subsection (`###`) under "Users and roles" in the admin guide.
  - The README docs list.

  Files: `templates/catalog/exports.html`, `static/css/*`, `docs/api.md`, `docs/admin-guide.md`, `README.md`, tests. Done when: QA-11 passes and S15-QA-11 still passes. QA: S17-QA-11
- [x] **8. Speed at 10 pods.** Check the lists at DC02 size and keep the number of database queries per request fixed whatever the page size. Files: `apps/api/*`, tests. Done when: QA-12 passes. QA: S17-QA-12
- [x] **9. Hands-on checks.**
  - Issue a token in the app and call the API from PowerShell with it.
  - Revoke it and call again.
  - Open the API in a signed-in browser and look at the Exports card.

  Done when: QA-13 and QA-14 pass when tried locally. QA: S17-QA-13, S17-QA-14

## QA points

Run by ship-slice. Automated points name the exact test or command; manual points give exact steps and the expected result. Unless stated, automated points run on freshly loaded DC01.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S17-QA-01 | auto | Tokens: issue, check, revoke | `pytest -k s17_qa01` | `issue_api_token(tech.viewer, "NMS sync", by abiy.admin, reason "Monitoring")` returns a token matching `dcc_[A-Za-z0-9_-]{40}`. The stored row has its 8-character prefix and a 64-character SHA-256 hash, and the token text appears in no column. `user_for_api_token(token)` gives tech.viewer and sets `last_used_at`; a second call within a minute leaves it unchanged. A token with one character changed gives None. After `revoke_api_token(…, reason "Replaced")`: None, with `revoked_at` and `revoked_by` set. A token of a disabled user gives None. Two account events: `api_token_issued` and `api_token_revoked`, each with actor abiy.admin, target tech.viewer, the name and the reason. A token row can't be deleted. | FR-15; NFR Security; Audit |
| S17-QA-02 | auto | Sign-in, same roles | `pytest -k s17_qa02` | For each of `/api/`, `/api/racks/`, `/api/links/L0298/`: with no session and no token, 401 JSON "Sign in or send an API token." with `WWW-Authenticate: Bearer`. A signed-in viewer session and an administrator session get 200 JSON. A Bearer token of tech.viewer with no session gets 200. `Authorization: Bearer dcc_wrong…` and a revoked token get 401 "Invalid or revoked API token."; so does a token whose user has been disabled. `?token=<valid token>` with no header gets 401. A session user who must set a new password gets 403 "Set a new password before using the API." A session halfway through two-step sign-in (password accepted, code not yet entered) gets 401. Every answer is `application/json`. | FR-15 (same sign-in and roles); S01; S15 |
| S17-QA-03 | auto | Read-only | `pytest -k s17_qa03` | For every API URL (index, five lists, five details), POST, PUT, PATCH and DELETE: a viewer session, a token alone and no sign-in each get 403; an administrator session gets 405 JSON "The API is read-only." with `Allow: GET, HEAD, OPTIONS`. Counts of links, ports, changes and tokens are the same before and after. HEAD and OPTIONS answer 200. | FR-15 (read-only); NFR Security; S01-QA-13 rule |
| S17-QA-04 | auto | Paging | `pytest -k s17_qa04` | `/api/ports/` gives count 6,960, page 1, pages 70, page_size 100, 100 results, next `/api/ports/?page=2`, previous null. `?page=70` gives 60 results, next null, previous `/api/ports/?page=69`. `?status=free&page_size=50` gives count 168, pages 4, next `/api/ports/?status=free&page_size=50&page=2`. `?page_size=1000` gives 7 pages. `page_size` 0, 1001 or "x": 400 "page_size must be a whole number from 1 to 1000." `?page=71`: 404 "Page 71 does not exist; there are 70 pages." `?page=x`: 400 "page must be a whole number." Paging through all 70 pages gives each of the 6,960 ports once, in site order. | FR-15; NFR Performance |
| S17-QA-05 | auto | Index and racks | `pytest -k s17_qa05` | `/api/` gives `{"site": "DC01", "endpoints": {"racks": "/api/racks/", "panels": "/api/panels/", "positions": "/api/positions/", "ports": "/api/ports/", "links": "/api/links/"}}`. `/api/racks/`: count 46, first DC01-P01-NT01, last DC01-TR02-CR01. `?room=P03` gives 11; `?role=network` gives 8; `?label=p03-it07` gives 1. Its object: label DC01-P03-IT07, room P03, room_type pod, code IT07, role it, height_u 42, panels 2, positions 8, positions_in_use 8, `url` `/api/racks/<id>/`, `page_url` `/racks/<id>/`, `phone_url` `/r/<id>/`; the detail URL gives the same object. Refused: `?role=storage` 400 "role must be network, it or cross_connect."; `?room=P09` 400 "Unknown room: P09."; `/api/racks/99999/` 404 JSON "No rack with id 99999." | FR-15; WF-18 |
| S17-QA-06 | auto | Panels | `pytest -k s17_qa06` | `/api/panels/` count 192; `?media=fiber` 98; `?media=copper` 94. `?rack=DC01-P03-NT01` gives 13, in order U42 … U2: the first is DC01-P03-NT01-FPP42, 7 fiber and 6 copper. Object DC01-P03-NT01-FPP36: rack DC01-P03-NT01, u 36, media fiber, positions 4, ports_per_position 12, positions_in_use 4. `?rack=dc01-p03-nt01` works the same. Refused: `?rack=DC01-P09-NT01` 400 "Unknown rack: DC01-P09-NT01."; `?media=coax` 400 "media must be fiber or copper." | FR-15; WF-18 (`/api/panels/?rack=DC01-P03-NT01`) |
| S17-QA-07 | auto | Positions | `pytest -k s17_qa07` | `/api/positions/` count 768. `?label=P03-IT07` gives 8: DC01-P03-IT07-FPP41-01 has state in_use, link `{"link_id": "L0298", "status": "active"}`, far_end DC01-P03-NT01-FPP36-01. `?state=spare` gives 14, including DC01-P03-NT01-FPP30-04 with link null and far_end null. `?rack=DC01-TR01-CR01&state=spare` gives 3; `?rack=DC01-P03-NT01` gives 52. After adding pod P05 with planned links, its positions with planned links have state planned and link status planned. Refused: `?state=busy` 400 "state must be in_use, planned or spare." | FR-15; WF-18 (`/api/positions/?label=P03-IT07`) |
| S17-QA-08 | auto | Ports | `pytest -k s17_qa08` | `/api/ports/` count 6,960. `?status=in_use` gives 6,792, `?status=free` 168, `?status=faulty` 0. Set DC01-P03-NT01-FPP36-01-P07 faulty with note "Dirty connector". Then `?status=faulty` gives 1: label DC01-P03-NT01-FPP36-01-P07, status faulty, condition faulty, note "Dirty connector", link L0298, far_end_port DC01-P03-IT07-FPP41-01-P07. With override A-P07 → B-P08 on L0298, its far_end_port is …-P08. `?position=DC01-P03-IT07-FPP41-01` gives 12 ports, P01 … P12. `?status=broken` 400 "status must be in_use, free, faulty or reserved." | FR-15; WF-18 (`/api/ports/?status=faulty`); data model (overrides) |
| S17-QA-09 | auto | Links | `pytest -k s17_qa09` | `/api/links/` count 377. `?media=fiber` gives 189, `?media=copper` 188. `/api/links/L0298/` (also `l0298`): status active, media fiber, trunk_type MPO-24, end_a `{"label": "DC01-P03-NT01-FPP36-01", "rack": "DC01-P03-NT01"}`, end_b DC01-P03-IT07-FPP41-01, cable_id "", length_m null, polarity "", install_date null, source_cell Q67, overrides [], page_url `/links/L0298/`. `?rack=DC01-P03-IT07` gives 8; `?room=TR01` 29; `?label=FPP36-01` gives L0298 among its results. After re-patching L0298 to spare DC01-P03-NT01-FPP30-04: the default list excludes L0298; `?status=decommissioned` gives 1 (L0298); `?status=all` 378. Recording cable ID "C-0298", length 7.5 and install date 2026-11-01 on the new link shows "C-0298", "7.5" and "2026-11-01". `/api/links/L9999/` 404 JSON "No link L9999." `?status=gone` 400 "status must be active, planned, decommissioned or all." | FR-15; WF-18 (`/api/links/?media=fiber`); FR-05 fields |
| S17-QA-10 | auto | Token pages | `pytest -k s17_qa10` | As abiy.admin, the Users page menu for tech.viewer has "API tokens" (`/users/<id>/api-tokens/`). "Issue token" with name "NMS sync" and reason "Monitoring" shows the token once with "Copy it now; it can't be shown again." The list then shows NMS sync, its prefix, the date "by abiy.admin", last used "Never" and Active. Reloading the list shows no token text. Empty name: "Give the token a name."; empty reason: "Give a reason." "Revoke" with reason "Replaced" shows Revoked, the date and "by abiy.admin". As tech.viewer, the token pages give 403 and the menu item is absent. | FR-15; NFR Security (role check on every write); Audit |
| S17-QA-11 | auto | Exports card and guides | `pytest -k s17_qa11` | `/exports/` has a "Read-only API" card with links `/api/racks/`, `/api/panels/?rack=DC01-P03-NT01`, `/api/positions/?label=P03-IT07`, `/api/ports/?status=faulty` and `/api/links/?media=fiber`, the text "JSON · same sign-in and roles", and a mention of `docs/api.md`. `docs/api.md` has the sections Sign-in and tokens, Paging, Errors, Racks, Panels, Positions, Ports, Links and Examples. Every `/api/…` path in it resolves. The admin guide has "### API tokens", and S15-QA-11 passes. | WF-18 note 3; NFR Maintainability |
| S17-QA-12 | auto | Speed at 10 pods | `pytest -k s17_qa12` | With synthetic DC02 built (10 pods, 16,608 ports, 810 links): `/api/ports/?page_size=1000`, `/api/positions/?page_size=1000`, `/api/links/?page_size=1000`, `/api/panels/?page_size=1000` and `/api/racks/` each answer in under 1 second. The number of database queries for the ports list is the same at page_size 10 and 1,000. | NFR Performance |
| S17-QA-13 | manual | A script with a token | 1. Sign in as an administrator; Admin → Users → menu of a viewer account → API tokens → Issue token "PowerShell test", with a reason; copy the token. 2. In PowerShell: `$h = @{Authorization = "Bearer <token>"}` then `Invoke-RestMethod "http://localhost:8080/api/links/?media=fiber" -Headers $h`. 3. `Invoke-RestMethod "http://localhost:8080/api/ports/?status=faulty" -Headers $h`. 4. Revoke the token in the app, then run step 2 again. | Step 2 shows count, pages and results with link IDs and full end labels. Step 3 lists the faulty ports with their far ends (or count 0). The list shows "Last used" with today's time. After revoking, PowerShell reports 401 with "Invalid or revoked API token." | FR-15 (future integrations) |
| S17-QA-14 | manual | In the browser and on the Exports page | 1. Signed in, open `http://localhost:8080/api/` and `/api/racks/?room=P03`. 2. Open Exports and compare its API card with WF-18. 3. Sign out and open `/api/racks/` again. | Steps 1: readable JSON, 11 racks in P03 with labels and links. Step 2: the card lists the five GETs as in WF-18, with "JSON · same sign-in and roles"; each link opens its JSON. Step 3: 401 JSON "Sign in or send an API token." | WF-18; FR-15 |

Standard gates (lint, Django checks, migrations check, full test suite) always run as well; they are not listed here.

## Assumptions

- A1 (agreed 2026-12-02): signed-in browser sessions work as is, and administrators can issue personal read-only API tokens (shown once, stored hashed, revocable, logged) for scripts and integrations. A token has its user's role; the API is read-only for everyone.
- A2 (agreed 2026-12-02): lists come in pages of 100, `page_size` up to 1,000, with count, next and previous.
- A3 (agreed 2026-12-02): `/api/links/` returns active and planned links unless `status` says otherwise (`decommissioned` or `all`).
- A4: tokens don't expire on a date; administrators revoke them. The guide recommends a dedicated viewer account per integration.
- A5: no REST framework is added; JSON answers use Django alone, so there is no new dependency to maintain.
- A6: rack, panel and position filters take full labels (`DC01-P03-NT01`), as in WF-18; `label` matches part of a full label (`P03-IT07`), as in WF-18's positions example.

## Open questions

- Which systems will call the API first (for example a network monitoring tool)? This doesn't block: the endpoints follow FR-15 and WF-18.

## Risks

- A token copied into a script could leak. → Tokens are read-only, shown once, stored hashed, revocable at once, and tied to a user who can be disabled; each use updates "last used".
- Far-end ports with overrides for 1,000 ports could be slow. → Worked out per page in bulk; QA-12 times it at DC02 size and checks the query count.
- The S01 write guard and the API's own 405 differ by role. → QA-03 checks both.

## Approvals

- 2026-12-02 v1 approved and locked by Abiy

## Amendments

None yet.

## Out-of-plan findings

## Work log

- 2026-12-02 · started
- 2026-12-02 · step 1 · `ApiToken` (user, name, prefix, SHA-256 `key_hash`, created and revoked by and at, last used; delete refused) and the account event types `api_token_issued` / `api_token_revoked` in `accounts/0003_api_tokens`; services `issue_api_token` (token `dcc_` + `secrets.token_urlsafe(30)`, returned once), `revoke_api_token`, `user_for_api_token` (refuses unknown, revoked and disabled; last used updated at most once a minute) · `apps/accounts/{models,services}.py`, `apps/accounts/migrations/0003_api_tokens.py`, `tests/slices/test_s17_api.py`
- 2026-12-02 · step 2 · new app `apps/api` under `/api/`: `api_view` (login_not_required, csrf_exempt; GET/HEAD/OPTIONS; Bearer token first, else the session; JSON 401/403/405), JSON errors via `ApiError`, `page_of` (100 by default, up to 1,000; next/previous keep the filters), `/api/` index and a JSON 404 for unknown API addresses. Small change implied by "every API answer is JSON": the S01 write guard answers viewers' writes under `/api/` with JSON 403 "The API is read-only." instead of the HTML 403 page (still 403) · `apps/api/{__init__,apps,auth,paging,views,urls}.py`, `config/{settings,urls}.py`, `apps/accounts/middleware.py`
- 2026-12-02 · steps 3–5 · filters (full-label lookups for rack, panel and position; `label` matched against labels built in the database with Concat/LPad; states and statuses with `Exists` on live links) and bulk serializers for racks, panels, positions, ports (status as the panel page; far-end port with overrides via `panel_view.far_port_number`) and links (default active and planned); lists in site order · `apps/api/{filters,serializers,views}.py`
- 2026-12-02 · step 6 · Users page menu item "API tokens"; `/users/<id>/api-tokens/` (list, issue with name and reason, token shown once on the answer page, never cached), `/users/<id>/api-tokens/<token>/revoke/` (reason) · `apps/accounts/{views,urls}.py`, `templates/accounts/{api_tokens,api_token_issued,api_token_revoke,users}.html`
- 2026-12-02 · step 7 · "Read-only API" card on Exports with the five WF-18 GETs; `docs/api.md`; "### API tokens" under "Users and roles" in the admin guide; README link · `templates/catalog/exports.html`, `static/css/exports.css`, `docs/api.md`, `docs/admin-guide.md`, `README.md`
- 2026-12-02 · step 8 · DC02 (16,608 ports) locally: 1,000-row pages of ports 0.25 s, positions 0.32 s, links 0.20 s, panels 0.11 s; racks 0.07 s; ports list uses the same number of queries at page_size 10 and 1,000 · tests

- 2026-12-03 · dry run (`.git/s17-run1.log`, after Docker Desktop was started): `0003_api_tokens` applied; ruff check and format clean (148 files); `check` no issues; no migration changes; S17 points 12 passed; full suite 294 passed
- 2026-12-03 · step 9 · tried locally on the development build. QA-13: Users → demo.viewer → API tokens → issued "PowerShell test" (reason given); the token was shown once ("Copy it now; it can't be shown again.") and never again on the list. Called from the browser with only the Bearer header and no session (as a script would): `/api/links/?media=fiber` 200 with count 189 on 2 pages, first L0001 with full end labels; `/api/ports/?status=faulty` 3 ports with far-end ports (null for the S06 sample port, whose position is spare since L0298 was re-patched); without the token 401 "Sign in or send an API token."; the list showed last used today and Active; after Revoke (reason given) the list showed "Revoked … by demo.admin" and the same call answered 401 "Invalid or revoked API token." PowerShell itself is for the ship run. QA-14: signed in, `/api/` and `/api/racks/?room=P03` show readable JSON (12 racks on this data: the 11 imported plus IT10 from S14); the Exports card lists the five WF-18 GETs with "JSON · same sign-in and roles", each answering 200; signed out, `/api/racks/` gives 401 JSON. Fixed on the way: on long addresses the "GET" badge broke over two lines ("GE / T"); now only the address wraps (`static/css/exports.css`; seen after the next restart, checked in the page meanwhile)
- 2026-12-03 · ready

## QA record

### QA run 2026-12-03 (plan v1) · PASSED

Log `.git/s17-ship.log`.

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits |
| G1 | gate | pass | only S17 files changed; secrets check empty and no token text in code or docs; unpushed: plan(S17) lock v1 |
| G2 | gate | pass | ruff check: all checks passed; ruff format: 148 files already formatted |
| G3 | gate | pass | `check` and `check --deploy` with production settings: "System check identified no issues (0 silenced)." |
| G4 | gate | pass | no changes detected (`accounts/0003_api_tokens` in the change set) |
| G5 | gate | pass | 294 passed in 10 min 45 s |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed." |
| HTTPS | gate | pass | "HTTPS check passed." on the server stack; stack removed with `down -v` |
| Backup, restore | gate | pass | "Backup check passed.", "Restore check passed." (the new table included) |
| S17-QA-01 to S17-QA-12 | auto | pass | 12 passed in 20 s |
| S17-QA-13 | manual | pass | checked by Claude on the rebuilt development build (Abiy asked Claude to check), with the browser making the calls a script would make (only the Bearer header, no session cookie), not PowerShell: Users → demo.viewer → API tokens → Issue token "Ship check" (reason given) showed the token once with "Copy it now; it can't be shown again."; `/api/links/?media=fiber` 200, count 189 on 2 pages, first L0001 `DC01-P01-NT01-FPP42-01 / DC01-P01-IT01-FPP41-01`; `/api/ports/?status=faulty` 200, 3 ports with far-end ports (null for DC01-P03-NT01-FPP36-01-P06, whose position is spare on this data); without the token 401 "Sign in or send an API token."; the list showed last used 12:07, Active, and never the token text; after Revoke (reason given): "Revoked 3 Dec 2026 12:07 by demo.admin" and the same call 401 "Invalid or revoked API token." |
| S17-QA-14 | manual | pass | checked by Claude: signed in, `/api/` gives the site and the five lists; `/api/racks/?room=P03` readable JSON with 12 racks (the 11 imported plus IT10 from S14 on this data); the Exports card "Read-only API" lists the five WF-18 GETs with "JSON · same sign-in and roles", each answering 200 `application/json` (47 racks, 13 panels, 8 positions, 3 faulty ports, 189 fiber links), GET badges on one line; signed out, `/api/racks/` gives 401 `{"detail": "Sign in or send an API token."}` |
