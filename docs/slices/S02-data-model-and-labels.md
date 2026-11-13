# S02 · Data model and labels

Status: shipped
Plan version: 1
Depends on: S00
Locked: 2026-11-13 by Abiy
Shipped: 2026-11-13 · tag slice/S02

## Goal

After this slice, the catalog's structure exists in the database: site, rooms, racks, panels, trunk positions, ports and links, with the standard rack and panel templates. Labels are always computed from position, never typed, and links get permanent IDs. The PRD's connectivity rules are enforced by PostgreSQL itself, so no screen, import or script can store a conflict. Every change is kept in history with who, when, before/after and a required reason.

## Sources

- PRD: Site topology and cabling standard (trunk standard, panel layout per rack type, link inventory); Data model (entities, key fields, rules 1–6); Labeling convention (format, codes, short form, labels follow changes, permanent link IDs); Architecture ("uniqueness and media rules are enforced in the database as well as the forms"; audit "every change logged and kept for the life of the system"); NFR Maintainability ("documented data model").
- SLICES.md: S02 entry and its "Done when" ("each rule has a test that tries to break it and is refused by the database"); acceptance table row "Saving onto an occupied position, or with mismatched media, is refused" → S02 (database), S11 (forms).
- Wireframes: none (no screens). Labels and media tags used later by WF-04, WF-05, WF-06 follow this slice.
- Data: `data/corrected_links.csv` for real labels in the tests (for example L0001 `DC01-P01-NT01-FPP42-01` → `DC01-P01-IT01-FPP41-01`; L0019 and L0020 share telecom-room panel FPP10; P03-IT07 has 8 linked positions).
- Builds on: S00 (PostgreSQL 17, Docker, pytest harness, `docs/QA.md`), S01 (`accounts.User` as the history user; the viewer write guard and sign-in requirement already cover any future catalog view; shared test fixtures in `tests/conftest.py`).

## Scope

**In**
- New app `apps/catalog` with Site, Room, Rack, Panel, TrunkPosition, Port, Endpoint, Link and PortOverride, plus RackTemplate, RackTemplateSlot and PanelTemplate.
- Seeded standard templates from the PRD: Standard network rack, Standard IT rack, Telecom cross-connect; Fiber 1U (4 × MPO-24, 48 ports) and Copper 1U (4 × UTP-6, 24 ports).
- Build services: create a panel with its 4 positions and their ports (12 fiber or 6 copper); create a rack from a template.
- Labels computed from the hierarchy, full and short forms, for rack, panel, position, port and link; no label is stored or typed.
- Permanent link IDs (L0001…) from a database sequence, never reused or changed.
- Database-enforced rules: one live link per position; same media at both ends and on the link; trunk type fits both panels; no link within one panel or to itself; link ends and link ID never change; codes and numbers in range; nothing hard-deleted.
- Derived statuses: position in use / spare; port free / in use / faulty / reserved.
- Port mapping n → n with per-link overrides that require a reason.
- Change history on every catalog model with user, time, before/after and a reason that the database requires.
- `docs/data-model.md` describing the model, rules and labels (PRD maintainability).

**Out** (belongs elsewhere)
- Building DC01 (46 racks), the bulk import, loading the 377 links, the source Excel cell on each link → S03
- Any screen: elevation, panel, link, trace, search → S04–S08; QR codes and the rack's QR identifier → S10
- Forms that create, re-patch or decommission links, set port status or override a port, and show the rule messages to users → S11
- Change log screen and revert → S12
- Managing templates and adding racks or pods from the UI → S14
- Device ports and patch cords → phase 2 (only the generic endpoint is built now)
- Retiring rooms, racks or panels → not in phase 1 (nothing is removed; nothing hard-deleted)

## Data and migrations

- Dependency: `django-simple-history` added to `requirements.txt` (3.13.x; pin the newest 3.x that pip finds on PyPI at build time and record it).
- `catalog/0001_initial`: all catalog and template models, unique and check constraints, historical tables (one `Historical…` table per catalog model, with `history_change_reason` as a non-null text field).
- `catalog/0002_database_rules`: PostgreSQL trigger functions and triggers (`RunSQL`, with reverse SQL): link rules, immutable link fields, port-override rules, panel U within rack height, no DELETE on any catalog table, and a non-empty-reason check on every historical table.
- `catalog/0003_standard_templates`: data migration seeding the 2 panel templates and 3 rack templates with their slots.
- `catalog_link_number_seq` sequence for link numbers.
- No effect on the 377 links yet: they are loaded in S03. The rules are designed so all 377 load with 0 errors (2 links share each telecom-room fiber panel position set; no position is used twice).

## Steps

- [x] **1. Catalog app, history library and locations.** Add `django-simple-history` (requirements, `INSTALLED_APPS`, `HistoryRequestMiddleware`); create `apps/catalog` with Site, Room (type pod or telecom) and Rack (role network, IT or cross-connect; height 42 U by default); check constraints for codes (`DC\d{2}`, `P\d{2}` for pods and `TR\d{2}` for telecom rooms, `NT|IT|CR` + 2 digits matching the role); unique codes within their parent; rack labels. Test fixtures in `tests/conftest.py` for site DC01 with rooms P01 and TR01. Files: `apps/catalog/`, `config/settings.py`, `requirements.txt`, `tests/conftest.py`. Done when: migrations apply and QA-01 and QA-02 pass. QA: S02-QA-01, S02-QA-02
- [x] **2. Panels, positions, ports and endpoints.** Panel (rack, U, media, positions 4, ports per position 12 or 6, panel template), TrunkPosition (number 01–04, one-to-one Endpoint), Port (number, condition ok / faulty / reserved, note), Endpoint (kind: trunk position; phase 2 adds device port); `build_panel()` creating 4 positions with their endpoints and ports; labels and short labels for panel, position and port. Files: `apps/catalog/{models,services,labels}.py`. Done when: QA-03, QA-04 and QA-05 pass. QA: S02-QA-03, S02-QA-04, S02-QA-05
- [x] **3. Templates and building racks.** PanelTemplate, RackTemplate and RackTemplateSlot; data migration seeding the 5 standard templates from the PRD panel layout; `build_rack(room, code, template, reason)`. Files: `apps/catalog/`, `apps/catalog/migrations/0003_standard_templates.py`. Done when: QA-06 and QA-07 pass. QA: S02-QA-06, S02-QA-07
- [x] **4. Links and permanent link IDs.** Link (number from `catalog_link_number_seq`, `link_id` L0001…, end A and end B as Endpoints, media, trunk type MPO-24 or UTP-6, cable ID, length in metres, MPO polarity method, install date, status planned / active / decommissioned, note); link label "end A / end B"; numbers can be set explicitly (for S03's import) and are never reused. Files: `apps/catalog/`. Done when: QA-08 passes. QA: S02-QA-08
- [x] **5. Database rules for links.** Migration `0002_database_rules` with a `BEFORE INSERT OR UPDATE` trigger on links: refuse a position that already has a planned or active link (locking both endpoints so two saves at once cannot both pass); refuse different media between the two panels or between the panels and the link; refuse a trunk type whose media or port count does not fit both panels; refuse both ends on one panel or the same endpoint twice; refuse changes to `number`, `end_a` or `end_b` after creation. Each refusal is a PostgreSQL check violation with a plain message and a stable rule name. Files: `apps/catalog/migrations/0002_database_rules.py`. Done when: QA-09 to QA-13 pass, through the ORM and through raw SQL. QA: S02-QA-09, S02-QA-10, S02-QA-11, S02-QA-12, S02-QA-13
- [x] **6. Nothing hard-deleted.** `BEFORE DELETE` triggers on every catalog table and every historical table refuse the delete; models also refuse `delete()` with a clear message. Files: migration `0002`, `apps/catalog/models.py`. Done when: QA-14 passes. QA: S02-QA-14
- [x] **7. Derived statuses.** Position status in use / spare from its planned or active link; port status in use / free from the link, overridden by faulty or reserved; decommissioning a link makes both positions spare at once and keeps the link. Files: `apps/catalog/{models,services}.py`. Done when: QA-15 and QA-16 pass. QA: S02-QA-15, S02-QA-16
- [x] **8. Port mapping and overrides.** PortOverride (link, port number at end A, port number at end B, reason); database rules: unique per link and side, numbers within the trunk's port count, reason not empty; `far_end_port(port)` returning the port at the other end (n → n unless overridden). Files: `apps/catalog/`, migration `0002`. Done when: QA-17 and QA-18 pass. QA: S02-QA-17, S02-QA-18
- [x] **9. Change history with a required reason.** `HistoricalRecords` on every catalog model with `history_change_reason` as a non-null text field plus a database check that it is not empty; a `change_reason("…")` context manager (and `user`) that services use; history user from the request (middleware) or the context; labels recomputed after a move with the old values kept in history. Files: `apps/catalog/history.py`, models, migrations. Done when: QA-19, QA-20 and QA-21 pass. QA: S02-QA-19, S02-QA-20, S02-QA-21
- [x] **10. Phase-2 endpoint and documentation.** Confirm link ends reference the generic Endpoint (not TrunkPosition), so phase 2 adds device ports without migrating links; write `docs/data-model.md` (entities, rules with their database rule names, label format, history and reasons). Files: `docs/data-model.md`, tests. Done when: QA-22 and QA-23 pass. QA: S02-QA-22, S02-QA-23

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s02_data_model.py` and run with `docker compose run --rm app pytest -k s02_qaNN`. Fixture: site DC01, pod P01 with NT01, NT02 (Standard network rack) and IT01, IT02 (Standard IT rack), telecom rooms TR01 and TR02 with CR01 (Telecom cross-connect), all built by `build_rack` with reason "Test fixture". "Refused by the database" means an `IntegrityError` both through the ORM (model `objects.create`/`save`, bypassing services) and through a raw SQL statement.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S02-QA-01 | auto | Location labels | `pytest -k s02_qa01` | Rack NT01 in P01 has label `DC01-P01-NT01`; CR01 in TR01 has `DC01-TR01-CR01`; no catalog table has a label column | Labeling convention |
| S02-QA-02 | auto | Codes and uniqueness enforced by the database | `pytest -k s02_qa02` | Refused by the database: room code `P1`, a pod coded `TR03`, rack code `NT1`, a network rack coded `IT03`, a second `NT01` in P01, a second `P01` in DC01 | Labeling convention (codes) |
| S02-QA-03 | auto | Panel, position and port labels, full and short | `pytest -k s02_qa03` | `DC01-P01-NT01-FPP42`, `DC01-P01-NT01-FPP42-03`, `DC01-P01-NT01-FPP42-03-P07`, `DC01-TR01-CR01-FPP10-02`, `DC01-P01-IT01-CPP39-04-P06`; short forms `FPP42`, `FPP42-03`, `FPP42-03-P07` | Labeling convention |
| S02-QA-04 | auto | A panel is created with its positions and ports | `pytest -k s02_qa04` | `build_panel` for fiber U42 gives 4 positions numbered 01–04, 48 ports (P01–P12 each) and 4 endpoints; for copper U39 gives 4 positions and 24 ports (P01–P06 each) | PRD rule 4; trunk standard |
| S02-QA-05 | auto | Numbers in range, enforced by the database | `pytest -k s02_qa05` | Refused by the database: position number 5, port number 13, port number 0, ports per position 8, panel U 43 in a 42 U rack, a second panel at U42 in NT01 | Labeling convention; panel layout |
| S02-QA-06 | auto | Standard templates seeded | `pytest -k s02_qa06` | Panel templates Fiber 1U (fiber, 4 positions, MPO-24, 12 ports) and Copper 1U (copper, 4, UTP-6, 6); Standard network rack fiber at U42, 40, 38, 36, 34, 32, 30 and copper at U9, 8, 6, 5, 3, 2; Standard IT rack FPP41 and CPP39; Telecom cross-connect FPP13, 11, 10 and CPP8, 6, 5, 3, 2 | PRD Administrator workflows (templates); panel layout |
| S02-QA-07 | auto | Racks built from templates | `pytest -k s02_qa07` | IT01 has 2 panels, 8 positions, 72 ports, first port `DC01-P01-IT01-FPP41-01-P01`, last `DC01-P01-IT01-CPP39-04-P06`; NT01 has 13 panels, 52 positions, 480 ports; CR01 has 8 panels, 32 positions, 264 ports | Acceptance "standard IT rack … 2 panels, 8 positions and 72 ports" (structure; UI in S14) |
| S02-QA-08 | auto | Permanent link IDs | `pytest -k s02_qa08` | First links get L0001, L0002, L0003; after decommissioning L0002 the next link is L0004 (never reused); L0001's label is `DC01-P01-NT01-FPP42-01 / DC01-P01-IT01-FPP41-01`; moving NT01's FPP42 panel to U40 changes the label but not L0001; updating a link's number is refused by the database; link number 10000 shows as `L10000` | Labeling convention (link IDs never change) |
| S02-QA-09 | auto | One live link per position | `pytest -k s02_qa09` | With L0001 active on `DC01-P01-NT01-FPP42-01`, a link from it to `DC01-P01-IT02-FPP41-01` is refused by the database, as end A or as end B, and also when the existing link is only planned; after decommissioning L0001 the new link is accepted. `DC01-P01-NT01-FPP34-03 → DC01-TR01-CR01-FPP10-01` and `DC01-P01-NT02-FPP34-03 → DC01-TR01-CR01-FPP10-02` are both accepted (shared telecom panel) | PRD rule 1; acceptance "occupied position … refused" |
| S02-QA-10 | auto | Same media at both ends | `pytest -k s02_qa10` | Refused by the database: `DC01-P01-NT01-FPP42-02 ↔ DC01-P01-IT01-CPP39-01`; also a copper link between two fiber positions | PRD rule 2; acceptance "mismatched media … refused" |
| S02-QA-11 | auto | Trunk type fits both panels | `pytest -k s02_qa11` | Refused by the database: a fiber link with trunk type UTP-6, a copper link with MPO-24 | PRD rule 2 |
| S02-QA-12 | auto | No link within one panel or to itself | `pytest -k s02_qa12` | Refused by the database: `DC01-P01-NT01-FPP42-01 ↔ DC01-P01-NT01-FPP42-03`, and a link with the same endpoint at both ends | PRD rule 3 |
| S02-QA-13 | auto | Link ends never change | `pytest -k s02_qa13` | Updating L0001's end A or end B is refused by the database (a re-patch decommissions and creates a new link, S11) | PRD Administrator workflows (re-patch) |
| S02-QA-14 | auto | Nothing hard-deleted | `pytest -k s02_qa14` | For every catalog model and every historical table, `DELETE` is refused by the database (raw SQL), and `instance.delete()` raises; the rows are still there | PRD rule 5 |
| S02-QA-15 | auto | Position status follows its link | `pytest -k s02_qa15` | On a fresh IT01 all 8 positions are spare; after L0001 is created, `DC01-P01-IT01-FPP41-01` is in use; after decommissioning, spare again while L0001 still exists with status decommissioned | PRD rule 5; data model (position status) |
| S02-QA-16 | auto | Port status | `pytest -k s02_qa16` | Ports of a linked position are "in use", of a spare position "free"; marking `DC01-P01-IT01-FPP41-01-P03` faulty shows "faulty" whether or not the position is linked; reserved shows "reserved" | Data model (port status) |
| S02-QA-17 | auto | Port n maps to port n | `pytest -k s02_qa17` | For L0001, `far_end_port` of `DC01-P01-NT01-FPP42-01-P07` is `DC01-P01-IT01-FPP41-01-P07`, and back; a spare position's port has no far end | PRD rule 4 |
| S02-QA-18 | auto | Port override with a reason | `pytest -k s02_qa18` | Override L0001 A-P03 → B-P05 with reason "Core 3 damaged": `far_end_port(A-P03)` is B-P05 and back; A-P05 now has no far end; refused by the database: an override without a reason, port number 13, a second override for A-P03 or for B-P05 on L0001 | PRD rule 4 |
| S02-QA-19 | auto | Every change is recorded with user, time and reason | `pytest -k s02_qa19` | Creating L0001 as `abiy.admin` with reason "Initial import test" writes one history row with that user, a timestamp, the reason and the field values; decommissioning writes a second row whose diff shows status active → decommissioned | PRD data model (change record); NFR Audit |
| S02-QA-20 | auto | A reason is required by the database | `pytest -k s02_qa20` | Saving a rack, panel, port or link without a reason raises an error and nothing is saved; inserting a historical row with an empty reason by raw SQL is refused by the database | SLICES S02 ("a reason on every change") |
| S02-QA-21 | auto | Labels follow moves; old values kept | `pytest -k s02_qa21` | Moving NT01's FPP42 to U40 (with a reason) changes `DC01-P01-NT01-FPP42-03` to `DC01-P01-NT01-FPP40-03`; the panel's history still shows U42 before the move | Labeling convention (labels follow changes) |
| S02-QA-22 | auto | Link ends are generic endpoints | `pytest -k s02_qa22` | `Link.end_a` and `Link.end_b` reference `Endpoint`; every trunk position has exactly one endpoint of kind "trunk position"; an endpoint with no trunk position (phase-2 style) can be created | PRD rule 6 |
| S02-QA-23 | auto | Data model documented | `pytest -k s02_qa23` | `docs/data-model.md` exists and names every catalog model and every database rule name used in the triggers | NFR Maintainability |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here. No manual points: this slice has no screens.

## Assumptions

- A1: A position counts as taken when its link is planned or active, not only active. A planned link (S14) reserves the position, so two planned links can never compete for it. PRD rule 1 says "active"; this is the stricter reading.
- A2: Statuses are derived, not stored: a position is in use when it has a planned or active link; a port is in use or free from that, unless an administrator marks it faulty or reserved (stored as the port's condition). This keeps statuses from drifting out of step with links.
- A3: Link ends are fixed once created. A re-patch decommissions the old link and creates a new one (as the PRD workflow says), so links never move silently.
- A4: Port overrides are pairs (A port → B port) per link, one-to-one. A port whose partner number is taken by an override has no far end until another override gives it one.
- A5: Trunk types are MPO-24 (fiber, 12 ports) and UTP-6 (copper, 6 ports); a trunk fits a panel when media and ports per position match.
- A6: Rooms, racks and panels are never removed in phase 1. Delete is refused on every catalog table; retiring hardware would be a later addition.
- A7: The integer link number is the permanent ID; it is shown as `L` plus at least 4 digits. S03 loads L0001–L0377 with their own numbers and moves the sequence past 377.
- A8: The rack's permanent ID for QR codes (S10) is its database ID; no extra field is added now.

## Open questions

- Is TR02 identical to TR01? — blocks: no (the Telecom cross-connect template is used for both; confirmed before the production import in S03)
- MPO polarity method and cassette type — blocks: no (stored as an optional field; values come with S07/S11)

## Risks

- Database triggers are harder to read than Python → one migration file with commented SQL, rule names listed in `docs/data-model.md`, and a test for every rule through raw SQL.
- Two administrators save links to the same position at the same moment → the trigger locks both endpoints first, so the second save waits and then fails cleanly.
- Building a rack writes thousands of history rows (DC01 has about 7,000 ports) → acceptable for a one-time build; history rows are written in bulk inside one transaction.
- The history library version from GitHub may not be on PyPI (as with gunicorn in S00) → pin the newest version pip actually finds, recorded in the work log.

## Approvals

- 2026-11-13 v1 approved and locked by Abiy

## Amendments

None yet.

## Out-of-plan findings

## Work log

- 2026-11-13 · started
- 2026-11-13 · steps 1–10 · code written: apps/catalog (models for Site, Room, Rack, Panel, TrunkPosition, Port, Endpoint, Link, PortOverride and the three template models, all with CatalogHistory; labels.py; services.py with build_panel, build_rack, create_link, decommission_link, set_port_condition, add_port_override, move_panel, far_end_port, find_position; history.py with change_reason and the pre-save reason guard), migrations 0002_database_rules (sequence, link/panel/override triggers, no-delete triggers, non-empty reason checks) and 0003_standard_templates, settings (simple_history app and middleware), requirements (django-simple-history 3.13.0, found on PyPI), docs/data-model.md, tests (dc01 and position fixtures, 23 QA tests plus one supporting test). The trigger SQL was applied to stand-in tables in a local PostgreSQL 16 and every rule refused as expected, forward and reverse; ruff passes · apps/catalog/, docs/data-model.md, tests/
- 2026-11-13 · steps 1–10 · first Docker run on the PC: `makemigrations catalog` generated 0001_initial (imports sorted and formatted by ruff); migrations applied; pytest 59 passed, 1 failed (S02-QA-20: a rack built by build_rack kept its reason on the object, so a later save of that object passed the reason guard with the old reason); ruff, manage.py check, makemigrations --check and smoke passed · apps/catalog/migrations/0001_initial.py
- 2026-11-13 · step 9 (fix) · build_panel and build_rack now give reasons through change_reason(...) instead of setting them on the object, and a post_save handler forgets an object's reason and history user once its history row is written, so a reason covers exactly one save · apps/catalog/{services,history,apps}.py
- 2026-11-13 · steps 1–10 · after the fix on the PC: pytest 60 passed (S02-QA-01…23, the supporting test, and all S00 and S01 tests); ruff check all passed; ruff format 47 files already formatted
- 2026-11-13 · ready

## QA record

### 2026-11-13 · plan v1 · ship run · all passed

Run on the developer PC (Windows, Docker Desktop) from PowerShell, commands as in `docs/QA.md`, log `.git\s02-ship.log`. The link from Claude to the PC was down, so the results were read from the pasted log summary.

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G1 | gate | pass | on `main`; unpushed: `plan(S02): lock v1`; changed files all S02 (`apps/catalog/`, settings, requirements, conftest, S02 tests, `docs/data-model.md`, plan and SLICES.md); `git fetch`: origin/main 0 commits ahead; no secrets; the untracked `Claude outputs/` download folder is not part of the slice and is not committed |
| G2 | gate | pass | `ruff check .` all passed; `ruff format --check .` 47 files already formatted |
| G3 | gate | pass | `manage.py check`: no issues |
| G4 | gate | pass | `makemigrations --check --dry-run`: no changes detected |
| G5 | gate | pass | `pytest -q`: 60 passed (S02-QA-01…23, one supporting S02 test, all S00 and S01 tests) |
| G6 | gate | pass | dccatalog-app:dev and dccatalog-app:prod built; `up -d --wait` db, app, nginx healthy |
| Smoke | gate | pass | `scripts/smoke.py http://nginx`: passed |
| S02-QA-01 | auto | pass | `test_s02_qa01` passed |
| S02-QA-02 | auto | pass | `test_s02_qa02` passed |
| S02-QA-03 | auto | pass | `test_s02_qa03` passed |
| S02-QA-04 | auto | pass | `test_s02_qa04` passed |
| S02-QA-05 | auto | pass | `test_s02_qa05` passed |
| S02-QA-06 | auto | pass | `test_s02_qa06` passed |
| S02-QA-07 | auto | pass | `test_s02_qa07` passed |
| S02-QA-08 | auto | pass | `test_s02_qa08` passed |
| S02-QA-09 | auto | pass | `test_s02_qa09` passed |
| S02-QA-10 | auto | pass | `test_s02_qa10` passed |
| S02-QA-11 | auto | pass | `test_s02_qa11` passed |
| S02-QA-12 | auto | pass | `test_s02_qa12` passed |
| S02-QA-13 | auto | pass | `test_s02_qa13` passed |
| S02-QA-14 | auto | pass | `test_s02_qa14` passed |
| S02-QA-15 | auto | pass | `test_s02_qa15` passed |
| S02-QA-16 | auto | pass | `test_s02_qa16` passed |
| S02-QA-17 | auto | pass | `test_s02_qa17` passed |
| S02-QA-18 | auto | pass | `test_s02_qa18` passed |
| S02-QA-19 | auto | pass | `test_s02_qa19` passed |
| S02-QA-20 | auto | pass | `test_s02_qa20` passed |
| S02-QA-21 | auto | pass | `test_s02_qa21` passed |
| S02-QA-22 | auto | pass | `test_s02_qa22` passed |
| S02-QA-23 | auto | pass | `test_s02_qa23` passed |

No manual points (no screens in this slice). Waivers: none.
