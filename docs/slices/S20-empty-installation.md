# S20 · Empty installation

Status: shipped
Plan version: 1
Depends on: S05, S09, S10, S13, S16, S17, S19
Locked: 2026-12-07 by Abiy
Shipped: 2026-12-07 · tag slice/S20

## Goal

After this slice, a new installation explains itself instead of showing "Page not found". Until DC01 is built, Home and every page that needs the site (Site, Utilisation, Exports, QR and cable labels, Grow) show one clear page: "DC01 isn't built yet". Administrators get a **Build DC01** button on that page, which builds the 46 racks from the standard templates with a reason and then points to Import for the link list. Viewers are told that an administrator builds it. The API answers with the same message as JSON. Once DC01 exists, Home opens the site overview instead of the old placeholder text.

## Sources

- Change requested by Abiy on 2026-12-07, after a new installation (S19 default account) answered "Page not found (404) · No Site matches the given query." on `/sites/DC01/` and `/utilisation/`. He chose a **Build DC01** button (over a message only, or build-and-import in one go) and **Home opens the DC01 overview**.
- PRD:
  - Data migration step 2 (build the site from the standard templates) and the runbook's "Production build and import".
  - Every catalog change needs a reason and a role check (NFR Security, Audit).
  - Maintainability: the runbook and admin guide cover installation.
- Builds on:
  - S03: `services.build_site()` (4 pods × NT01, NT02, IT01–IT09; TR01 and TR02 with CR01; 46 racks; refuses an existing site with `SiteExists`), the `build_site` command, the Import page (`/import/`).
  - S05: the site overview `/sites/<code>/`, `settings.CATALOG_SITE`, the top bar's **Site** link.
  - S09: Utilisation and its CSV/XLSX; S10: QR label sheets; S16: cable labels; S13: Grow (`/grow/`, `/grow/pod/`); S12: Exports.
  - S11: the reason field (`catalog/_reason_field.html`), "Every catalog change needs a reason.", the change log.
  - S17: the API's JSON errors.
  - S19: a fresh installation's first administrator (`admin`), which lands on Home after setting its password.
- Measured locally: `build_site` takes about 2 seconds (46 racks, 192 panels, 768 positions, 6,960 ports), well inside one web request.

## Scope

**In**
- **"Not built yet" page.** While the configured site (`CATALOG_SITE`, DC01) does not exist, these URLs answer **404 with a friendly page** inside the normal layout (top bar, Night theme) instead of Django's error page:
  - `/sites/DC01/` (only the configured code; any other unknown code keeps the plain 404);
  - `/utilisation/`, `/utilisation/export.csv`, `/utilisation/export.xlsx`;
  - `/exports/`, `/exports/links.csv`, `/exports/links.xlsx`, `/exports/grid.xlsx`;
  - `/qr/labels/`, `/qr/labels.pdf`, `/labels/cables/`, `/labels/cables.pdf`;
  - `/grow/`, `/grow/pod/` (still administrators only: viewers keep 403).

  The page says "DC01 isn't built yet" and "The catalog has no racks yet. Build DC01 from the standard templates, then import the link list."
  - **Administrators** see the build form: what it builds ("4 pods and 2 telecom rooms: 46 racks from the standard templates on Admin → Templates"), the reason field prefilled "Initial DC01 build", and the **Build DC01** button.
  - **Viewers** see "An administrator builds it. Ask a DC Catalog administrator." and no form.
- **Build DC01.** `POST /sites/DC01/build/`, administrators only, with a required reason:
  - builds the site with `services.build_site` (the standard shape, as `manage.py build_site DC01`), recorded in the change log with the user and the reason;
  - then redirects to the site overview with "Built DC01: 46 racks, 192 panels (98 fiber, 94 copper), 768 positions, 6,960 ports. Next: import the link list on Import." (Import is a link to `/import/`);
  - an empty reason builds nothing and shows "Every catalog change needs a reason." on the page;
  - if the site already exists: nothing changes, and it redirects to the overview with "DC01 already exists. Nothing was changed.";
  - viewers get 403; GET gets 405; any other code than the configured site gets 404.
- **Home.** `/` (signed in) redirects to the site overview when DC01 exists, and shows the "not built yet" page (status 200) when it doesn't. The old placeholder ("The rack, panel and link screens are added step by step …") goes. Sign-in still redirects to `/`.
- **API.** While the site is not built, the API endpoints that need it (`/api/`, `/api/racks/`, `/api/panels/`, `/api/positions/`, `/api/ports/`, `/api/links/`) answer 404 `{"detail": "Site DC01 is not built yet."}`.
- **Existing tests that used Home as "a page that opens when signed in"** (S01-QA-06, -09, -11, -16, -17, -23 and S04-QA-01) switch to `/racks/` or follow the redirect; what they check is unchanged.
- **Docs:** the runbook's "Production build and import" step 2 gains the button as the alternative to the command; an admin guide subsection "### Empty installation" under "## Grow the site"; a dated note in the PRD's Data migration ("changed 2026-12-07, S20").

**Out** (not planned)
- Importing the link list from the button. Import (`/import/`) does that, with its dry run (the runbook keeps the audit between build and import).
- Choosing the number of pods, IT racks or telecom rooms on the page (the command keeps those options), or building a second site.
- Racks, Search, Trace, History, Templates, Import and QR address: they already open on an empty installation (empty lists), so they stay as they are.
- The production 404 page and `DJANGO_DEBUG` on a server (configuration: the runbook already says `DJANGO_DEBUG=0`).
- Pages for one rack, room, panel or link by id (`/racks/<id>/` and so on): an unknown id stays a plain 404.

## Data and migrations

None. No model or field changes. The build uses the existing `build_site`, so an installation built from the button is the same as one built with the command, and the 377 links import into it unchanged.

## Steps

- [x] **1. "Not built yet" page.** A way for the listed views to get the configured site or answer the friendly page (404) when it is missing; the template (admin form, viewer text) in the Night theme; applied to the site overview (configured code only), Utilisation, Exports, QR and cable labels and Grow. Files: `apps/catalog/views.py`, `apps/catalog/export_views.py`, `apps/catalog/grow_views.py`, a new `templates/catalog/site_not_built.html` (and CSS if needed), `tests/slices/test_s20_empty_installation.py`. Done when: QA-01 passes. QA: S20-QA-01
- [x] **2. Build DC01.** The `site_build` view and URL, the form on the page, the messages. Files: `apps/catalog/views.py`, `apps/catalog/urls.py`, the template, tests. Done when: QA-03 passes. QA: S20-QA-03
- [x] **3. Home.** `/` redirects to the overview or shows the page; remove the placeholder; switch the S01 and S04 tests that used Home to `/racks/` or `follow=True`. Files: `apps/core/views.py`, `templates/core/home.html`, `tests/slices/test_s01_accounts.py`, `tests/slices/test_s04_elevation.py`, tests. Done when: QA-02 and QA-05 pass. QA: S20-QA-02, S20-QA-05
- [x] **4. API.** The JSON 404 for the site endpoints. Files: `apps/api/views.py`, tests. Done when: QA-04 passes and the S17 tests pass. QA: S20-QA-04
- [x] **5. Docs.** Runbook, admin guide, PRD note. Files: `docs/runbook.md`, `docs/admin-guide.md`, `docs/DC01 Port Mapping Catalog — Product Requirements Document.md`, tests. Done when: QA-06 passes and S15-QA-11 still passes. QA: S20-QA-06
- [x] **6. Hands-on fresh install.** On an empty stack: sign in, see the page, build, import, Home. Done when: QA-07 passes when tried locally. QA: S20-QA-07

## QA points

Run by ship-slice. Automated points name the exact test or command; manual points give exact steps and the expected result. Automated points that need an unbuilt site set `CATALOG_SITE` to `DC09` (a code no test builds), so read "DC09" for "DC01" in their texts.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S20-QA-01 | auto | "Not built yet" page | `pytest -k s20_qa01` | With `CATALOG_SITE = "DC09"`, signed in as an administrator, each of `/sites/DC09/`, `/utilisation/`, `/utilisation/export.csv`, `/utilisation/export.xlsx`, `/exports/`, `/exports/links.csv`, `/exports/links.xlsx`, `/exports/grid.xlsx`, `/qr/labels/`, `/qr/labels.pdf`, `/labels/cables/`, `/labels/cables.pdf`, `/grow/`, `/grow/pod/` answers 404 with an HTML page that has the top bar, the heading "DC09 isn't built yet", the sentence "The catalog has no racks yet. Build DC09 from the standard templates, then import the link list.", a form posting to `/sites/DC09/build/` with a reason field holding "Initial DC09 build" and a **Build DC09** button. As a viewer, the same pages (except Grow, which stays 403) show the heading and "An administrator builds it. Ask a DC Catalog administrator." and no form. `/sites/XX99/` is still Django's plain 404 without that heading. | Change request 2026-12-07 |
| S20-QA-02 | auto | Home | `pytest -k s20_qa02` | With `CATALOG_SITE = "DC09"`: `/` answers 200 with the "DC09 isn't built yet" page (form for an administrator, text for a viewer), and the text "added step by step" appears nowhere. With DC01 loaded (`loaded` fixture, default settings): `/` redirects (302) to `/sites/DC01/` for an administrator and a viewer. Signed out, `/` still redirects to `/sign-in/`, and signing in still redirects to `/`. | Change request 2026-12-07 |
| S20-QA-03 | auto | Build DC09 button | `pytest -k s20_qa03` | With `CATALOG_SITE = "DC09"`, an administrator POSTs `/sites/DC09/build/` with reason "Initial DC09 build": 302 to `/sites/DC09/`; site DC09 exists with rooms P01–P04, TR01, TR02 and 46 racks; one change set with that reason and that user; the overview shows "Built DC09: 46 racks, 192 panels (98 fiber, 94 copper), 768 positions, 6,960 ports. Next: import the link list on Import." with a link to `/import/`; `/utilisation/` and `/exports/` then answer 200. A second POST changes nothing (still 46 racks, still one change set) and shows "DC09 already exists. Nothing was changed.". Before the build: an empty reason builds nothing and the page shows "Every catalog change needs a reason."; a viewer's POST gets 403 and builds nothing; GET gets 405; `/sites/XX99/build/` gets 404. | Change request 2026-12-07; NFR Security, Audit |
| S20-QA-04 | auto | API | `pytest -k s20_qa04` | With `CATALOG_SITE = "DC09"` and a valid read-only token, `/api/`, `/api/racks/`, `/api/panels/`, `/api/positions/`, `/api/ports/`, `/api/links/` answer 404 with JSON `{"detail": "Site DC09 is not built yet."}`. The S17 tests pass. | Change request 2026-12-07 |
| S20-QA-05 | auto | Nothing else changes | `pytest -k "s20_qa05 or s01_ or s04_ or s05_"` | With DC01 loaded, `/sites/DC01/`, `/utilisation/`, `/exports/` and `/qr/labels/` answer 200 as before; `/racks/999999/` is still a plain 404. All S01, S04 and S05 tests pass (S01-QA-06, -09, -11, -16, -17, -23 and S04-QA-01 now use `/racks/` or follow Home's redirect, checking the same things). | Regression |
| S20-QA-06 | auto | Docs | `pytest -k s20_qa06` | The runbook's "Production build and import" step 2 names the **Build DC01** button on Home as an alternative to `build_site`. The admin guide has "### Empty installation" under "## Grow the site". The PRD's Data migration has a note with "S20" and "2026-12-07". S15-QA-11 passes. | NFR Maintainability |
| S20-QA-07 | manual | Fresh install, end to end | 1. Start an empty stack on port 38080 (`.git\s19-fresh3.cmd` or the same with S20). 2. Sign in as `admin` / `admin` and set a new password. 3. Look at Home, then click **Site** and **Utilisation** in the top bar. 4. On Home, keep the reason and click **Build DC01**. 5. Follow **Import**, upload `data/corrected_links.csv`, check the dry run, commit with a reason. 6. Open Home again. 7. Remove the stack with `down -v`. | Step 3: Home, Site and Utilisation each show "DC01 isn't built yet" with the Build DC01 form in the Night theme, no Django error page. Step 4: the overview opens with 4 pods and 2 telecom rooms (46 racks) and the "Built DC01 …" message. Step 5: dry run 377 rows, 0 errors; the commit succeeds. Step 6: Home opens the DC01 overview. | Change request 2026-12-07 |

Standard gates (lint, Django checks, migrations check, full test suite) always run as well; they are not listed here.

## Assumptions

- A1 (agreed 2026-12-07): administrators build DC01 from a button; the link list is imported separately on Import.
- A2 (agreed 2026-12-07): Home opens the site overview once DC01 exists; the placeholder text goes.
- A3: the "not built yet" pages answer 404 (the thing asked for doesn't exist yet), except Home, which answers 200.
- A4: the button builds the standard shape only (4 pods with NT01, NT02, IT01–IT09; TR01 and TR02 with CR01), as the command does by default.
- A5: tests use an unbuilt site code (`DC09`) through `CATALOG_SITE`, because the shared test database may already hold DC01.

## Open questions

- None that block.

## Risks

- An administrator builds DC01 on a server that was meant to receive a restored backup. → The button only appears while the site is missing; a reason is required and recorded; a restore (`pg_restore`) replaces the database anyway.
- Two administrators click Build at the same time. → `build_site` refuses an existing site in one transaction; the second gets "DC01 already exists. Nothing was changed."

## Approvals

- 2026-12-07 v1 approved and locked by Abiy

## Amendments

None yet.

## Out-of-plan findings

None yet.

## Work log

- 2026-12-07 · started
- 2026-12-07 · step 1 · `apps/catalog/site_state.py`: `configured_site()` (raises `SiteNotBuilt`, an `Http404`, while `CATALOG_SITE` is missing), `not_built_page()` and `SiteNotBuiltMiddleware`, which answers any view that raises `SiteNotBuilt` with the page (404); the site overview (configured code only), Utilisation and its files, QR and cable labels, Exports and Grow now look the site up through `configured_site()` (their `get_object_or_404(Site, …)` replaced); new template `catalog/site_not_built.html` (admin form with `_reason_field`, viewer text) and two rules in `overview.css` · `apps/catalog/site_state.py`, `config/settings.py`, `apps/catalog/views.py`, `apps/catalog/export_views.py`, `apps/catalog/grow_views.py`, `templates/catalog/site_not_built.html`, `static/css/overview.css`, `tests/slices/test_s20_empty_installation.py`
- 2026-12-07 · step 2 · `views.site_build` (`POST /sites/<code>/build/`, administrators only, configured code only) calls `services.build_site` with the reason; `MissingChangeReason` re-shows the page (400) with "Every catalog change needs a reason."; `SiteExists` redirects with "DC01 already exists. Nothing was changed."; the "Built …" message carries a link to Import, so `includes/messages.html` now renders a message marked `html` (built with `format_html`) as HTML · `apps/catalog/views.py`, `apps/catalog/urls.py`, `templates/includes/messages.html`
- 2026-12-07 · step 3 · Home redirects to the overview or shows the page (200); `templates/core/home.html` removed; tests that used Home as a signed-in page now use `/racks/` or follow the redirect: S01-QA-06, -09, -11, -16, -17, -23 and S04-QA-01 as planned, and also S05-QA-01, S09-QA-01 (`/` in their navigation loops) and S19-QA-03 (the page after the new password), which the plan's list missed; same checks, no behaviour change · `apps/core/views.py`, `tests/slices/test_s01_accounts.py`, `test_s04_elevation.py`, `test_s05_overview.py`, `test_s09_utilisation.py`, `test_s19_default_account.py`
- 2026-12-07 · step 4 · the API's `_site()` raises `ApiError(404, "Site DC01 is not built yet.")` · `apps/api/views.py`
- 2026-12-07 · step 5 · runbook "Production build and import" step 2 (button or command); admin guide "### Empty installation" under "Grow the site"; PRD Data migration note (S20, 2026-12-07) · `docs/runbook.md`, `docs/admin-guide.md`, `docs/DC01 Port Mapping Catalog — Product Requirements Document.md`

- 2026-12-07 · dry run (`.git/s20-run1.log`): ruff check and format clean (154 files); `check` no issues; no migration changes; S20 points 7 passed; full suite 317 passed, 1 failed: S08-QA-01 also used Home (`/`) in its loop of pages that show the search field, like the tests switched in step 3; switched to `/racks/` (same checks), passes. The empty development stack `dccatalog-fresh` logged "Created the default administrator admin …"
- 2026-12-07 · step 6 · tried on the empty stack (port 38080), by Claude: `admin` / `admin` → new password → Home showed "DC01 isn't built yet" with the Build DC01 form (reason "Initial DC01 build"); Site (`/sites/DC01/`) and Utilisation answered 404 with the same page, no Django error page; **Build DC01** opened the overview "4 pods · 2 telecom rooms · 46 racks" with "Built DC01: 46 racks, 192 panels (98 fiber, 94 copper), 768 positions, 6,960 ports. Next: import the link list on Import."; Import of `data/corrected_links.csv` (55,982 bytes, same SHA-256 as the repository file): dry run 377 rows, 377 valid, 0 errors; commit "377 created · 0 unchanged"; Home then opened the DC01 overview with 377 active links; a second build showed "DC01 already exists. Nothing was changed." Fixed on the way: the message box lays out its parts side by side, so the link in the "Built …" message left a gap before the full stop ("Import ."); the message text is now one `<span>` (`templates/includes/messages.html`), as the S19 warning
- 2026-12-07 · after the dry run, checked locally: S20 points, S08, S11 and S13 tests pass with the two fixes; ruff clean
- 2026-12-07 · ready

## QA record

### QA run 2026-12-07 (plan v1) · PASSED

Log `.git/s20-ship.log` (full run, 16:04–16:33).

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits (S19 and the S20 lock already pushed) |
| G1 | gate | pass | only S20 files changed (plus the older tests the work log names); secrets check empty; nothing unpushed |
| G2 | gate | pass | ruff check: all checks passed; ruff format: 154 files already formatted |
| G3 | gate | pass | `check` and `check --deploy` with production settings: no issues (0 silenced) |
| G4 | gate | pass | no changes detected |
| G5 | gate | pass | 318 passed (26 min 21 s) |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed." |
| HTTPS | gate | pass | "HTTPS check passed." on the server stack; stack removed |
| Backup, restore | gate | pass | "Backup check passed.", "Restore check passed." |
| S20-QA-01 to S20-QA-06 | auto | pass | 7 passed |
| S20-QA-07 | manual | pass | checked by Claude (Abiy asked Claude to check manual points) on a new empty development stack (port 38080), which logged "Created the default administrator admin …": `admin` / `admin` → new password → Home showed "DC01 isn't built yet" with the Build DC01 form (reason "Initial DC01 build") in the Night theme; `/sites/DC01/` and `/utilisation/` answered 404 with the same page, no Django error page; **Build DC01** opened the overview "4 pods · 2 telecom rooms · 46 racks" with "Built DC01: 46 racks, 192 panels (98 fiber, 94 copper), 768 positions, 6,960 ports. Next: import the link list on Import." (one sentence, Import links to `/import/`); Import of `data/corrected_links.csv` (55,982 bytes, same SHA-256 as the repository file): dry run 377 rows, 377 valid, 0 errors; commit "377 created · 0 unchanged"; Home then opened the DC01 overview with 377 active links. Stack to be removed with `down -v` |
