# S03 · Site build and import

Status: shipped
Plan version: 1
Depends on: S01, S02
Locked: 2026-11-13 by Abiy
Shipped: 2026-11-13 · tag slice/S03

## Goal

After this slice, DC01 exists in the catalog with all 46 racks built from the standard templates, and the 377 corrected links are loaded with 0 validation errors, each traceable to its Excel cell or the TR01 diagram. Administrators can bulk-import a link list from a page: upload, see every error by row in a dry run, then commit all rows or none. This closes milestone M1.

## Sources

- SLICES.md: S03 entry and its "Done when" (377 links, 0 errors; 14 spare fiber and 0 spare copper positions remain); milestone M1 gate; acceptance table row "All 377 links import with 0 validation errors and trace back to their source" → S03; open question "Is TR02 identical to TR01?" (confirm before the production import).
- PRD: Data migration (steps 1–5, the issue list, the dry run that must finish with 0 errors, "Excel is an export only"); Site topology and cabling standard (4 pods of NT01, NT02, IT01–IT09; CR01 in TR01 and TR02; link inventory 189 fiber + 188 copper); Administrator workflows → Bulk changes ("upload a CSV in the import format; a dry run lists every error before anything is saved, then the administrator commits all rows or none"); NFR Portability ("full export to Excel/CSV at any time, re-importable without loss", proven in S13).
- Wireframes: WF-14 Bulk import, notes 1–3 (upload → dry run → commit; every error with its row number before anything is saved; commit disabled until 0 errors, then all rows or none; the gate "377 links, 0 errors").
- Data: `data/corrected_links.csv`: 377 rows, columns `link_id, type, media, trunk_type, usable_ports, end_a, end_b, status, source_cell, original_excel_text, note`; types NT-IT 288, NT-NT 36, NT-TR 48, TR-TR 5; every row has a source cell (372 Excel cells, 5 "TR diagram" rows L0373–L0377); status "OK" on every row.
- Design: `design-system-decisions.md` (errors carry text and a mark, never colour alone; success never green); S01 base styles for forms, tables and messages.
- Builds on: S01 (`admin_required`, the viewer write guard, shared fixtures `admin_client` and `viewer_client`); S02 (`build_rack` and the seeded templates, `find_position`, `create_link`, `change_reason`, the database rules and their rule names, `catalog_link_number_seq`, `docs/data-model.md`).

## Scope

**In**
- Two link fields for traceability: source cell (for example `C2`, or `TR diagram`) and the original Excel text.
- `manage.py build_site DC01`: builds pods P01–P04 (NT01, NT02, IT01–IT09 each) and telecom rooms TR01 and TR02 (CR01 each) from the templates: 46 racks.
- The import format (the columns of `corrected_links.csv`), documented in `docs/import-format.md`, with a downloadable template; S13's export writes the same format.
- Import engine: parse and check every row, then apply all rows inside one transaction with a savepoint per row so database rule errors are reported per row too; a dry run always rolls back; a commit saves all rows only when there are 0 errors.
- Import rules: a new link ID is created with that number; a row identical to an existing link is left unchanged; a link ID that exists with different values is an error; a blank link ID gets the next number. Nothing is deleted or re-patched by an import.
- Every created link gets a history row with the importing user and the commit reason plus "(import #n, row r)"; the link number sequence moves past the highest imported number.
- Import record (`ImportBatch`): file name, file content, who, when, mode (dry run or commit), outcome, counts and the error list.
- `manage.py import_links FILE [--commit] --reason "…"` for the go-live run and operations.
- Bulk import page for administrators (WF-14): upload, dry run result with every error by row, commit with a reason, enabled only at 0 errors; template download.
- Loading `corrected_links.csv` into the development database through the page as the M1 rehearsal.

**Out** (belongs elsewhere)
- Export to Excel/CSV and the export → import → export round-trip check → S13 (the import here already accepts what S13 will write)
- Screens that show the imported data (elevations, panels, search, utilisation) → S04–S09
- Editing or re-patching links one at a time, and the rule messages on those forms → S11
- Import history as part of the change log, and reverting an import → S12
- Adding racks or pods from templates in the UI → S14
- The production import on the client's server and the physical audit (PRD migration steps 3–5) → S15 runbook and go-live
- Excel (.xlsx) upload: the import takes CSV; Excel's "CSV UTF-8" save works

## Data and migrations

- `catalog/0004_link_source`: `Link.source_cell` (text, up to 30 characters, blank allowed) and `Link.source_text` (the original Excel text, blank allowed), on `Link` and `HistoricalLink`.
- New app `imports`, migration `imports/0001_initial`: `ImportBatch` (file name, SHA-256 of the content, content, uploaded by, created at, mode `dry_run` or `commit`, outcome `clean`, `has_errors` or `committed`, row count, created / unchanged / error counts, errors as JSON, reason). Insert-only once committed, like other records (no deletes).
- Effect on the 377 links: this slice loads them. In the development database: 46 racks, 768 positions, 6,960 ports and 377 links after the rehearsal. Tests build and import into the test database.

## Steps

- [x] **1. Link source fields.** Add `source_cell` and `source_text` to `Link` (migration `0004_link_source`, history included); show them in `docs/data-model.md`. Files: `apps/catalog/models.py`, migration, `docs/data-model.md`. Done when: QA-01 passes and all S02 tests still pass. QA: S03-QA-01
- [x] **2. Build the site.** `manage.py build_site DC01 --reason "…"` (defaults: 4 pods with NT01, NT02, IT01–IT09; 2 telecom rooms with CR01) using S02's `build_rack`; refuses if the site already exists; prints the counts. Files: `apps/catalog/management/commands/build_site.py`, `apps/catalog/services.py`. Done when: QA-02 and QA-03 pass. QA: S03-QA-02, S03-QA-03
- [x] **3. Import format and row checks.** `apps/imports/fileformat.py`: read CSV (UTF-8 with or without BOM, comma, header required, all 11 columns), normalise values (`Fiber`/`fiber`; `MPO-24 (12 x LC duplex)`/`MPO-24`; `UTP trunk (6 x RJ45)`/`UTP-6`; status `OK` → active), and per-row checks: label syntax, unknown rack or panel with a hint, media and trunk type known, usable ports match the trunk, type matches the two racks' roles, link ID format, duplicate link ID in the file, position used twice in the file. `docs/import-format.md`. Files: `apps/imports/`, `docs/import-format.md`. Done when: QA-04, QA-05 and QA-18 pass. QA: S03-QA-04, S03-QA-05, S03-QA-18
- [x] **4. Import engine: dry run and all-or-none commit.** `apps/imports/services.py`: apply every valid row inside one transaction with a savepoint per row, translating database rule refusals (S02 rule names) into plain row messages; dry run always rolls back; commit rolls back everything if any row fails; reasons per row; sequence moved past the highest number; `ImportBatch` written outside the rolled-back work. Files: `apps/imports/{models,services}.py`, migration. Done when: QA-06, QA-07, QA-08, QA-11 and QA-13 pass. QA: S03-QA-06, S03-QA-07, S03-QA-08, S03-QA-11, S03-QA-13
- [x] **5. Existing links: unchanged or refused.** Rows identical to an existing link count as unchanged and write no history; a link ID that exists with different ends or values is an error naming the differing fields. Files: `apps/imports/services.py`. Done when: QA-12 passes. QA: S03-QA-12
- [x] **6. Command line import.** `manage.py import_links FILE [--commit] --reason "…" [--user USERNAME]`: prints rows, created, unchanged, errors and each error with its row; exits non-zero when there are errors. Files: `apps/imports/management/commands/import_links.py`. Done when: QA-14 passes. QA: S03-QA-14
- [x] **7. Load the corrected link list (M1 gate).** Tests that build DC01 and import `data/corrected_links.csv` end to end; fix anything the real file reveals within the import rules. Files: `tests/slices/test_s03_import.py`. Done when: QA-09 and QA-10 pass. QA: S03-QA-09, S03-QA-10
- [x] **8. Bulk import page.** `/import/` for administrators (WF-14): upload (CSV, up to 10 MB), dry run result with rows / valid / errors and an error table (row, label, problem), commit form with a required reason and the button enabled only at 0 errors, result after commit (created, unchanged), template download at `/import/template.csv`; Admin navigation gets "Import" next to "Users". Files: `apps/imports/{views,urls,forms}.py`, `templates/imports/`, `templates/includes/nav.html`, `config/urls.py`. Done when: QA-15, QA-16 and QA-17 pass. QA: S03-QA-15, S03-QA-16, S03-QA-17
- [x] **9. Rehearsal and visual check.** In the development database: `build_site DC01`, then upload `data/corrected_links.csv` on the page, dry run, commit; compare the page with WF-14. Done when: QA-19 and QA-20 pass when tried locally. QA: S03-QA-19, S03-QA-20

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s03_import.py` and run with `docker compose run --rm app pytest -k s03_qaNN`. "Built DC01" means `build_site DC01` in the test database; "the corrected list" is `data/corrected_links.csv` as committed.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S03-QA-01 | auto | Links keep their source | `pytest -k s03_qa01` | A link created with source cell `C2` and source text `DC01-P01-NT01-FPP42-01 -> DC01-P01-IT01-FPP41-01` stores both, and its history row has them | PRD Data migration ("source Excel cell kept on each row") |
| S03-QA-02 | auto | DC01 built from templates | `pytest -k s03_qa02` | Rooms P01–P04 (pod) and TR01, TR02 (telecom); 46 racks: 8 network (NT01, NT02 per pod), 36 IT (IT01–IT09 per pod), 2 cross-connect (CR01 per telecom room); 98 fiber and 94 copper panels; 392 fiber and 376 copper positions; 4,704 fiber and 2,256 copper ports; every rack has a history row with the build reason | PRD Site topology; SLICES S03 ("46 racks in all") |
| S03-QA-03 | auto | Build refuses an existing site | `pytest -k s03_qa03` | Running `build_site DC01` a second time fails with "DC01 already exists" and the rack count stays 46 | PRD rule 5 (nothing removed or duplicated) |
| S03-QA-04 | auto | File format accepted and checked | `pytest -k s03_qa04` | The corrected list parses to 377 rows (with and without a UTF-8 BOM, CRLF line ends); a file missing the `end_b` column is refused before any row with "Missing column: end_b"; an empty file is refused with "No rows" | WF-14 note 1; `docs/import-format.md` |
| S03-QA-05 | auto | Row checks with row numbers | `pytest -k s03_qa05` | In one file, each of these rows is reported with its row number (header = row 1) and message: `DC01-P03-NT02-FPP03-04` → "Unknown panel FPP03 (U3 is copper: CPP03?)"; `DC01-P01-NT1-FPP42-01` → "Not a position label"; media `Glass` → "Unknown media"; usable ports 8 on MPO-24 → "Usable ports must be 12 for MPO-24"; type `NT-NT` on an NT→IT row → "Type should be NT-IT"; link ID `L12A` → "Bad link ID"; a link ID repeated → "Link ID also on row n"; a position on two rows → "Position already used by row n" | WF-14 note 2 and its example errors |
| S03-QA-06 | auto | Database rules reported per row | `pytest -k s03_qa06` | A fiber row from `DC01-P01-NT01-FPP42-01` to copper `DC01-P01-IT01-CPP39-01` → "Media mismatch: fiber trunk on a copper panel"; a row joining `DC01-P01-NT01-FPP42-01` and `DC01-P01-NT01-FPP42-03` → "Both ends are on the same panel"; a position already linked in the catalog → "Position already used by L0001"; the other rows of the same file are still checked | PRD rules 1–3; WF-14 example "Media mismatch" |
| S03-QA-07 | auto | A dry run saves nothing | `pytest -k s03_qa07` | Dry run of the corrected list on built DC01: 377 rows, 377 valid, 0 errors; afterwards 0 links and 0 link history rows exist; an `ImportBatch` with mode dry run, outcome clean and those counts is recorded | WF-14 notes 1–2 ("before anything is saved") |
| S03-QA-08 | auto | Commit is all or none | `pytest -k s03_qa08` | The corrected list with one row changed to an occupied position: commit refused, 0 links saved, outcome has_errors, 1 error listed; the clean list: commit saves 377 links, outcome committed | WF-14 note 3; PRD Administrator workflows (all rows or none) |
| S03-QA-09 | auto | M1 gate: the 377 links load with 0 errors and trace back to their source | `pytest -k s03_qa09` | After build and commit: 377 active links (189 fiber, 188 copper; NT-IT 288, NT-NT 36, NT-TR 48, TR-TR 5); every link has a source cell (`L0001` → `C2`; `L0373`–`L0377` → `TR diagram`); 378 of 392 fiber positions in use, 14 spare; 376 of 376 copper positions in use, 0 spare | PRD acceptance "All 377 links import with 0 validation errors, and each traces back to its Excel cell or the TR01 diagram"; SLICES S03 "Done when"; M1 gate |
| S03-QA-10 | auto | Imported links are the right links | `pytest -k s03_qa10` | `L0298` joins `DC01-P03-NT01-FPP36-01` and `DC01-P03-IT07-FPP41-01`; all 8 positions of P03-IT07 are in use; `L0019` joins `DC01-P01-NT01-FPP34-03` and `DC01-TR01-CR01-FPP10-01` and `L0020` joins `DC01-P01-NT01-FPP34-04` and `DC01-TR02-CR01-FPP10-01`; `L0377` joins `DC01-TR01-CR01-CPP08-04` and `DC01-TR02-CR01-CPP08-04` (copper, UTP-6); for every row the imported ends, media and trunk type equal the file | `corrected_links.csv`; PRD link inventory |
| S03-QA-11 | auto | Link numbering continues after the import | `pytest -k s03_qa11` | After committing the corrected list, the next link created gets `L0378`; a row with a blank link ID in a later import gets the next free number | Labeling convention (IDs never reused) |
| S03-QA-12 | auto | Re-importing changes nothing | `pytest -k s03_qa12` | Committing the corrected list a second time: 377 unchanged, 0 created, 0 errors, no new history rows; a row `L0001` with end B `DC01-P01-IT02-FPP41-01` → "L0001 already exists with different values (end_b)" and nothing is saved | NFR Portability (round-trip in S13); PRD rule 5 |
| S03-QA-13 | auto | Every imported link has its history | `pytest -k s03_qa13` | Each of the 377 links has exactly one history row, user `abiy.admin`, reason "Go-live import (import #n, row r)" with r its file row (`L0001` → row 2) | PRD Data model (change record with reason) |
| S03-QA-14 | auto | Command line import | `pytest -k s03_qa14` | `import_links data/corrected_links.csv --reason "CLI test"` (dry run) prints "377 rows, 377 valid, 0 errors" and saves nothing; with `--commit --user abiy.admin` prints "377 created"; on a file with errors it lists each "row n: …" and exits non-zero | PRD Data migration step 2 |
| S03-QA-15 | auto | Only administrators can import | `pytest -k s03_qa15` | As `tech.viewer`: GET `/import/` and `/import/template.csv` → 403; POST upload and commit → 403 and no batch or link created; signed out → redirect to sign-in. S01-QA-13 still passes with the new routes | PRD roles (administrators run imports); acceptance "A viewer cannot change any data" |
| S03-QA-16 | auto | Upload, dry run and commit on the page | `pytest -k s03_qa16` | As `abiy.admin`: uploading the corrected list shows "377 rows · 377 valid · 0 errors" and an enabled Commit button; uploading a file with 3 errors shows "3 errors", a table with each row number, label and problem, a disabled Commit button and "Fix the errors and upload again. Commit is all-or-none."; posting a commit for that batch returns 400 and saves nothing; committing the clean batch without a reason is refused; with a reason it shows "377 created" | WF-14 notes 1–3 |
| S03-QA-17 | auto | CSV template download | `pytest -k s03_qa17` | `/import/template.csv` returns `text/csv` whose first line ~~is exactly~~ starts with `link_id,type,media,trunk_type,usable_ports,end_a,end_b,status,source_cell,original_excel_text,note`. Changed by S13 amendment v2 (2026-11-28): S13 adds the optional trunk-detail columns `cable_id,length_m,polarity,install_date` to the template, checked by S13-QA-01 | WF-14 ("Download CSV template") |
| S03-QA-18 | auto | Import format documented | `pytest -k s03_qa18` | `docs/import-format.md` lists all 11 columns with their allowed values, the status mapping (`OK` = active) and the rules for existing link IDs | S13 dependency (same format) |
| S03-QA-19 | manual | Import page matches WF-14 | 1. Sign in as an administrator. 2. Admin → Import. 3. Upload a copy of `corrected_links.csv` with one row's end changed to `DC01-P03-NT02-FPP03-04`. 4. Then upload the unchanged file. | Steps 1 Upload, 2 Dry run, 3 Commit all or none are shown; the file name and "377 rows" appear; the error table shows row, label and problem with a mark and text (not colour alone); Commit is disabled with "Fix the errors and upload again. Commit is all-or-none."; with the clean file Commit is enabled; layout as WF-14 | WF-14 |
| S03-QA-20 | manual | Go-live rehearsal in the development database | 1. `docker compose run --rm app python manage.py build_site DC01 --reason "Initial DC01 build"`. 2. Upload `data/corrected_links.csv` on the Import page. 3. Commit with reason "Go-live import rehearsal". | The build prints 46 racks, 768 positions, 6,960 ports; the dry run shows 377 rows, 377 valid, 0 errors; after commit the page shows "377 created"; the run takes under 1 minute | PRD Data migration steps 2 and 4; M1 gate |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1: TR02's rack layout is the same as TR01's (PRD assumption, issue 11, "client to confirm"). Both are built from the Telecom cross-connect template. If the client says otherwise before the production import, TR02 is corrected through a plan amendment or S14.
- A2: The import format is exactly the 11 columns of `corrected_links.csv`, and S13's export writes the same. `type` and `usable_ports` are checked against the data but not stored, because they follow from the racks and the trunk type.
- A3: An import only adds links. A row identical to an existing link is left unchanged; a link ID that exists with any different value is an error. Imports never delete, decommission or re-patch; those are done one at a time in the app (S11), with their own reasons.
- A4: Status `OK` (used in the corrected list) means active. The format also accepts `active`, `planned` and `decommissioned`.
- A5: The uploaded file is kept in the `ImportBatch` record (up to 10 MB, the nginx limit) so every import can be traced to its exact file.
- A6: A commit checks every row again at the moment of committing, because the catalog may have changed since the dry run.
- A7: Each imported link's history reason is the commit reason followed by "(import #n, row r)".
- A8: Row numbers count the header as row 1, as a spreadsheet shows them, so the first link is row 2.
- A9: Files are CSV in UTF-8, with or without a byte-order mark, comma-separated. Excel's "CSV UTF-8" format works; `.xlsx` upload is not supported.

## Open questions

- Is TR02 identical to TR01? — blocks: no (A1; must be confirmed before the production import in S15)
- PRD issue 4 (P4-NT02 U32 → P2 FPP30-02) is marked "Confirm on site" — blocks: no (imported as in the corrected list; the physical audit may change it)

## Risks

- The real file contains something the rules refuse → step 7 runs the real file in tests first; a refusal is fixed in the import rules only if the file is right, otherwise it is recorded as a data issue for the client (out-of-plan finding).
- A large dry run inside one transaction holds locks on endpoints → 377 rows is small; the dry run rolls back at once; imports are rare administrator actions.
- The import page and the command line drift apart → both call the same service; QA-14 and QA-16 use the same file and expect the same counts.
- Encoding issues from Excel (BOM, CRLF, semicolons in some locales) → BOM and CRLF are handled; a semicolon-separated file is refused with "Use comma-separated CSV (Excel: CSV UTF-8)".

## Approvals

- 2026-11-13 v1 approved and locked by Abiy

## Amendments

None yet.

## Out-of-plan findings

## Work log

- 2026-11-13 · started (the link from Claude to the PC was down; code written in Claude's workspace and delivered as a zip; preconditions checked by the first run script)
- 2026-11-13 · steps 1–8 · code written: Link.source_cell and source_text (catalog/0004_link_source, history included; docs/data-model.md); services.build_site and site_counts, `manage.py build_site`; apps/imports (fileformat.py: format, reading, row checks, PositionIndex with hints; services.py: dry run and all-or-none commit with a savepoint per row, database rule messages, existing links unchanged or refused, per-row reasons, link sequence guard; models.ImportBatch; `manage.py import_links`; upload, batch, commit and template views with WF-14 templates; Import nav item); docs/import-format.md; tests/slices/test_s03_import.py (18 QA tests plus one supporting test). ruff passes; the sequence guard SQL was checked in a local PostgreSQL (empty catalog starts at L0001, after 377 the next is L0378, never moves backwards) · apps/imports/, apps/catalog/, templates/imports/, docs/
- 2026-11-13 · first Docker run on the PC: preconditions OK (main; plan(S03): lock v1 on top of S02; only S03 files changed); `makemigrations imports` generated imports/0001_initial; catalog 0004 and imports 0001 applied; pytest 78 passed, 1 failed (S03-QA-11: a blank link ID got L0380 instead of L0379 because the dry run before the commit took 379 from the sequence and rolled back); ruff, check, makemigrations --check and smoke passed
- 2026-11-13 · step 4 (fix) · rows without a link ID now get the next free numbers worked out from the catalog and the sequence without calling it, inserted explicitly; the sequence moves only after a successful commit, so dry runs and failed commits never use up numbers · apps/imports/services.py
- 2026-11-13 · steps 1–8 · second Docker run on the PC after the fix: pytest 79 passed (S03-QA-01…18, one supporting S03 test, all S00–S02 tests) in 6 min 38 s; ruff check and format pass; makemigrations --check no changes
- 2026-11-13 · step 9 · rehearsal in the development database: `build_site DC01` (as demo.admin) printed 46 racks, 192 panels (98 fiber, 94 copper), 768 positions, 6,960 ports; on the Import page in the built-in browser, a copy of the corrected list with 3 errors (rows 2, 20, 88) showed "377 rows · 374 valid · 3 errors" with "Unknown panel FPP03 (U3 is copper: CPP03?)", "Unknown panel FPP02 (U2 is copper: CPP02?)" and "Position already used by row 12", Commit disabled with "Fix the errors and upload again. Commit is all-or-none." (layout as WF-14); the real corrected_links.csv dry-ran in 0.9 s to "377 rows · 377 valid · 0 errors" and committed with reason "Go-live import rehearsal" to "377 created · 0 unchanged" in under 6 s. The development database now holds DC01 with the 377 links (import #2)
- 2026-11-13 · ready

## QA record

### 2026-11-13 · plan v1 · ship run · all passed

Run on the developer PC (Windows, Docker Desktop) with `.git\s03-ship.cmd`, commands as in `docs/QA.md`.

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G1 | gate | pass | on `main`, the only branch; unpushed: `plan(S03): lock v1`; changed files all S03; `git fetch`: origin/main 0 commits ahead; no secrets; untracked `Claude outputs/` (chat downloads) not committed |
| G2 | gate | pass | `ruff check .` all passed; `ruff format --check .` 86 files already formatted |
| G3 | gate | pass | `manage.py check`: no issues |
| G4 | gate | pass | `makemigrations --check --dry-run`: no changes detected |
| G5 | gate | pass | `pytest -q -rA`: 79 passed (S03-QA-01…18, one supporting S03 test, all S00–S02 tests) in 1 min 25 s |
| G6 | gate | pass | dccatalog-app:dev and dccatalog-app:prod built; `up -d --wait` healthy |
| Smoke | gate | pass | `scripts/smoke.py http://nginx`: 5/5 |
| S03-QA-01 | auto | pass | `test_s03_qa01` passed |
| S03-QA-02 | auto | pass | `test_s03_qa02` passed |
| S03-QA-03 | auto | pass | `test_s03_qa03` passed |
| S03-QA-04 | auto | pass | `test_s03_qa04` passed |
| S03-QA-05 | auto | pass | `test_s03_qa05` passed |
| S03-QA-06 | auto | pass | `test_s03_qa06` passed |
| S03-QA-07 | auto | pass | `test_s03_qa07` passed |
| S03-QA-08 | auto | pass | `test_s03_qa08` passed |
| S03-QA-09 | auto | pass | `test_s03_qa09` passed |
| S03-QA-10 | auto | pass | `test_s03_qa10` passed |
| S03-QA-11 | auto | pass | `test_s03_qa11` passed |
| S03-QA-12 | auto | pass | `test_s03_qa12` passed |
| S03-QA-13 | auto | pass | `test_s03_qa13` passed |
| S03-QA-14 | auto | pass | `test_s03_qa14` passed |
| S03-QA-15 | auto | pass | `test_s03_qa15` passed |
| S03-QA-16 | auto | pass | `test_s03_qa16` passed |
| S03-QA-17 | auto | pass | `test_s03_qa17` passed |
| S03-QA-18 | auto | pass | `test_s03_qa18` passed |
| S03-QA-19 | manual | pass | confirmed by Abiy (import #1 with 3 errors and import #2 committed, as WF-14) |
| S03-QA-20 | manual | pass | confirmed by Abiy (development database: 46 racks, 768 positions, 6,960 ports; 377 rows, 0 errors; 377 created) |

Waivers: none. Milestone M1 gate met: 377 links, 0 errors.
