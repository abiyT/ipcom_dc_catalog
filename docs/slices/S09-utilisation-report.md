# S09 · Utilisation report

Status: shipped
Plan version: 1
Depends on: S06
Locked: 2026-11-19 by Abiy
Shipped: 2026-11-19 · tag slice/S09

## Goal

After this slice, anyone signed in can open the utilisation report (WF-09) and see trunk positions in use against spare and ports in use, free, faulty and reserved, for the whole site and drilled down to a room, a rack and a panel. The site totals match the link list (378 of 392 fiber positions and 376 of 376 copper positions in use), and the report lists the 14 actual spare positions where new links can go. The report, with the same scope and media filter, downloads as Excel or CSV.

## Sources

- SLICES.md: S09 entry and its "Done when" (the report totals match the link list).
- PRD: FR-09 (positions in use vs spare and ports free / in use / faulty / reserved, per panel, rack, room and site; exportable), go-live acceptance "Utilisation report totals match the link list", data model (trunk position in use or spare; port status free, in use, faulty, reserved; faulty and reserved set by administrators), rule 5 (a decommissioned link's positions become spare), labeling convention (exports always use full labels), NFR Performance (under 1 second) and Portability (export to Excel/CSV).
- Wireframes: WF-09 Utilisation report, notes 1–5:
  1. One report at four levels, site, room, rack and panel; selecting a row drills down one level.
  2. Position counts come from the cabling standard and the 377-link list, so they match the go-live check.
  3. Port status counts appear once administrators set port status; they are unknown at import.
  4. List the actual spare positions, not only counts.
  5. Exports use the same filters as the screen.
- Design: `design-system-decisions.md` (fiber orange / copper green with the media written; spare dashed; never colour alone; blue for links and focus).
- Data: `data/corrected_links.csv`, 377 links (189 fiber, 188 copper), all status OK.
  - Positions in use: site fiber 378 / 392 (14 spare) and copper 376 / 376; each pod fiber 90 / 92 and copper 84 / 84; TR01 and TR02 fiber 9 / 12 and copper 20 / 20.
  - Ports, 12 per fiber position and 6 per copper position: site 6,960 ports, 6,792 in use and 168 free; each pod 1,584 in use and 24 free; TR01 and TR02 228 in use and 36 free each.
  - Spare positions: FPP30-04 on NT01 and NT02 of each pod (8) and FPP13-02 to -04 on CR01 of each telecom room (6).
  - P03-NT01: 13 panels, fiber 27 / 28 and copper 24 / 24; FPP30 positions 01 L0215, 02 L0262, 03 L0306, 04 spare. TR01-CR01-FPP13: 01 L0373, 02–04 spare.
- Builds on:
  - S02: Site, Room, Rack, Panel, TrunkPosition, Port with `condition`, Link with live statuses, labels.
  - S04: rack elevation with `?highlight=`.
  - S05: `Use`, role order and room order in `overview.py`; the `thousands` filter; the `CATALOG_SITE` setting; the "Site" navigation item.
  - S06: panel page; `set_port_condition`.
  - S07 amendment v2: DC01 loaded once per test run.

## Scope

**In**
- Report page `/utilisation/` for the catalog site (DC01), in the top navigation as "Utilisation" after "Racks", for every signed-in user.
  - Title "Utilisation" with crumbs "DC01 / Utilisation".
  - Summary cards:
    - Fiber positions: percent in use rounded down, with "378 used · 14 spare".
    - Copper positions: the same.
    - Faulty ports and Reserved ports: counts with "set by administrators".
  - A table with one row per room (pods, then telecom rooms) and a total row. Columns: fiber used / total and spare, copper used / total and spare, and ports in use, free, faulty and reserved.
  - A spare positions list ("Spare positions · 14 fiber, 0 copper", "Where new links can go today") with full labels. Each label opens its rack elevation with the position highlighted.
- Drill-down, one level per row (`?room=<id>`, `?rack=<id>`, `?panel=<id>`):
  - Room scope: one row per rack, in pod-view order.
  - Rack scope: one row per panel, top U first.
  - Panel scope: one row per trunk position, showing In use with its link ID (linking to the link page) or Spare, and its port counts.
  - Every scope has crumbs back up and a scope control (Site · Room · Rack · Panel) that marks the current level and links to the levels above.
  - At every scope the cards, total row and spare list cover that scope only.
- Media filter (All · Fiber · Copper, `&media=`): applies to the cards, rows, totals, port counts and spare list, and is kept when drilling down, going back up and exporting.
- Port status: a port is faulty or reserved when an administrator set it so; otherwise it is in use when its position has a live link (planned or active) and free when not. The four counts add up to the ports in scope.
- Exports of the report as shown (WF-09 note 5), with the same scope and media filter, full labels and the same figures:
  - CSV (`/utilisation/export.csv`): the table rows and the total row.
  - Excel (`/utilisation/export.xlsx`): sheet "Utilisation" with the same rows, numbers stored as numbers, and sheet "Spare positions" with the spare list.

**Out** (belongs elsewhere)
- Setting a port faulty or reserved, and editing port notes → S11 (port status editing; the report only reads it)
- Link list, rack elevation and site exports in the import format, and PDF → S13
- Planning a new link from the spare list (picking a spare position) → S11
- Utilisation history over time or trends → not planned
- Other sites (only DC01 exists; the report follows `CATALOG_SITE`) → not planned
- "History" in the navigation → S12

## Data and migrations

None. The report reads the catalog only; the 377 imported links are unchanged.

## Steps

- [x] **1. Utilisation figures.** `apps/catalog/utilisation.py`, building on S05's `Use`, `ROLE_ORDER` and room order.
  - Done in a fixed number of queries: the site's trunk positions with panel, rack, room, media and live link ID; and port counts per position by condition, aggregated in the database.
  - Builds figures for site, room, rack, panel and position: positions used / total / spare by media, and ports in use / free / faulty / reserved.
  - Filters by media and produces the scope's spare position labels.
  - Files: `apps/catalog/utilisation.py`.
  - Done when: the figures behind QA-02 to QA-06 are right at the service level.
  - QA: S09-QA-02, S09-QA-03, S09-QA-04, S09-QA-05, S09-QA-06
- [x] **2. Report page at site scope.** Page `/utilisation/` with:
  - crumbs, title, scope and media controls;
  - the four cards, with "0" and "set by administrators" when no port status is set;
  - the room table with its total row;
  - the spare list linking to elevations with `?highlight=`;
  - "Utilisation" in the navigation.

  Files: `apps/catalog/{views,urls}.py`, `templates/catalog/utilisation.html`, `templates/catalog/_utilisation_table.html`, `templates/includes/nav.html`, `static/css/utilisation.css`. Done when: QA-01 to QA-06 pass. QA: S09-QA-01, S09-QA-02, S09-QA-03, S09-QA-04, S09-QA-05, S09-QA-06
- [x] **3. Drill-down to room, rack and panel.**
  - `?room=`, `?rack=` and `?panel=` scopes with their own rows, cards, totals and spare list.
  - Crumbs and the scope control.
  - Every row links one level down; panel-scope rows show In use with the link ID linking to the link page, or Spare.
  - An unknown ID, or a room, rack or panel outside the catalog site, returns 404.

  Files: `apps/catalog/views.py`, `templates/catalog/utilisation.html`, `templates/catalog/_utilisation_table.html`. Done when: QA-07 and QA-08 pass. QA: S09-QA-07, S09-QA-08
- [x] **4. Media filter.**
  - `&media=fiber|copper` on every scope: cards, columns, totals, port counts and spare list cover that media only.
  - Drill-down links, crumbs and export links keep it.
  - An unknown value means All.

  Files: `apps/catalog/views.py`, templates. Done when: QA-09 passes. QA: S09-QA-09
- [x] **5. CSV export.** `/utilisation/export.csv` with the same query parameters:
  - UTF-8 with a byte-order mark;
  - a header row, one row per table row with full labels, and the total row;
  - file name `DC01-utilisation-<scope>-<media>-<YYYY-MM-DD>.csv`.

  Files: `apps/catalog/{views,urls,utilisation}.py`. Done when: QA-10 passes. QA: S09-QA-10
- [x] **6. Excel export.** `/utilisation/export.xlsx` with the same rows on sheet "Utilisation" and the spare list on sheet "Spare positions"; numbers stored as numbers; same file name pattern.
  - Written by a small built-in XLSX writer (standard library `zipfile`, no new dependency, A3), which S13 can reuse.
  - Files: `apps/core/xlsx.py`, `apps/catalog/views.py`.
  - Done when: QA-11 passes.
  - QA: S09-QA-11
- [x] **7. Speed.** Query count and response time for the four scopes and both exports. Files: `tests/slices/test_s09_utilisation.py`. Done when: QA-12 passes. QA: S09-QA-12
- [x] **8. Visual and file check.**
  - Compare the report at site, room, rack and panel scope with WF-09 in the browser at 1280 px on the development database.
  - Check keyboard use and the layout at 768 px.
  - Open both exports in Excel.

  Done when: QA-13 to QA-15 pass when tried locally. QA: S09-QA-13, S09-QA-14, S09-QA-15

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s09_utilisation.py` and run with `docker compose run --rm app pytest -k s09_qaNN`, on loaded DC01 (built and imported once per run, S07 amendment v2).

The rendered page carries these attributes for the tests:
- cards: `data-stat`;
- table rows: `data-row` with the full label, and `data-total` on the total row;
- figure cells: `data-col`;
- spare list items: `data-spare`.

Changes made inside a test (decommission, port status) are rolled back after it.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S09-QA-01 | auto | Page, navigation and access | `pytest -k s09_qa01` | `/utilisation/` as `tech.viewer` returns 200 with "Utilisation" and crumbs "DC01 / Utilisation". The top bar has a "Utilisation" link after "Racks" on every signed-in page, marked current on the report. Signed out, the page redirects to sign-in with the URL kept. | FR-09; WF-09 |
| S09-QA-02 | auto | Site totals match the link list | `pytest -k s09_qa02` | The test computes the expected figures from `data/corrected_links.csv` (2 positions per link, by media) and from the live links in the database. Both give fiber 378 used of 392 and copper 376 of 376. The page shows "Fiber positions" "96%" "378 used · 14 spare" and "Copper positions" "100%" "376 used · 0 spare". | Go-live acceptance; SLICES S09 "Done when"; WF-09 note 2 |
| S09-QA-03 | auto | Room table and total | `pytest -k s09_qa03` | 6 rows in order DC01-P01, P02, P03, P04, TR01, TR02. Each pod row: fiber "90 / 92", spare 2, copper "84 / 84", spare 0, ports in use 1,584, free 24, faulty 0, reserved 0. TR01 and TR02 rows: "9 / 12", 3, "20 / 20", 0, 228, 36, 0, 0. Total row: "378 / 392", 14, "376 / 376", 0, 6,792, 168, 0, 0. | FR-09; WF-09 |
| S09-QA-04 | auto | Spare positions list | `pytest -k s09_qa04` | Heading "Spare positions · 14 fiber, 0 copper". The 14 labels equal the positions of DC01 that no row of `corrected_links.csv` uses, computed by the test: FPP30-04 on NT01 and NT02 of P01–P04, and FPP13-02, -03 and -04 on TR01-CR01 and TR02-CR01. Each label links to its rack elevation with `?highlight=` that position. | WF-09 note 4; PRD rule 1 |
| S09-QA-05 | auto | Figures follow changes | `pytest -k s09_qa05` | After decommissioning L0298 (DC01-P03-NT01-FPP36-01 ↔ DC01-P03-IT07-FPP41-01): fiber "376 used · 16 spare"; P03 row "88 / 92", spare 4, ports in use 1,560, free 48; both positions in the spare list ("16 fiber"). After setting L0299 to planned: positions used unchanged (planned links occupy positions). | PRD rule 5; data model |
| S09-QA-06 | auto | Port status counts | `pytest -k s09_qa06` | Before any port status is set, the Faulty and Reserved cards show "0" with "set by administrators". After setting DC01-P03-NT01-FPP36-01-P06 faulty (a port of a used position) and DC01-P03-NT01-FPP30-04-P01 reserved (a port of a spare position): cards "1" and "1"; P03 row and total row in use 1,583 / 6,791, free 23 / 167, faulty 1, reserved 1. In use + free + faulty + reserved equals the ports in scope on every row. | FR-09; WF-09 note 3 |
| S09-QA-07 | auto | Drill down to room and rack | `pytest -k s09_qa07` | **Room:** the P03 row links to `?room=<P03 id>`, which shows crumbs "DC01 / Utilisation / P03", the scope control at Room, and 11 rows NT01, NT02, IT01–IT09. NT01: "27 / 28", 1, "24 / 24", 0, ports 468 in use, 12 free. IT07: "4 / 4", 0, "4 / 4", 0, 72, 0. Spare list: the 2 P03 positions. **Rack:** the NT01 row links to `?rack=<id>`, which shows 13 panel rows top U first: FPP42, FPP40, FPP38, FPP36, FPP34, FPP32, FPP30, CPP09, CPP08, CPP06, CPP05, CPP03, CPP02. FPP30: "3 / 4", 1, ports 36 in use, 12 free; copper columns "—". | FR-09; WF-09 note 1 |
| S09-QA-08 | auto | Drill down to panel; unknown scope | `pytest -k s09_qa08` | The FPP30 row links to `?panel=<id>`, which shows 4 position rows: 01 "In use" L0215, 02 "In use" L0262, 03 "In use" L0306, each link ID linking to its link page, with 12 in use and 0 free; 04 "Spare" with 0 in use and 12 free. TR01-CR01-FPP13: 01 "In use" L0373, 02–04 "Spare". Crumbs "DC01 / Utilisation / P03 / NT01 / FPP30", each level a link up. An unknown room, rack or panel ID returns 404. | FR-09; WF-09 note 1 |
| S09-QA-09 | auto | Media filter | `pytest -k s09_qa09` | **Fiber**: copper card and columns hidden; total row ports in use 4,536 and free 168; spare list 14. **Copper**: total "376 / 376", ports in use 2,256 and free 0; spare list says "No copper spare positions"; on the P03-NT01 rack scope, 6 rows CPP09 … CPP02. Drill-down links, crumbs and export links keep `media`. `media=xyz` shows All. | WF-09 (media filter), note 5 |
| S09-QA-10 | auto | CSV export | `pytest -k s09_qa10` | `/utilisation/export.csv` as `tech.viewer` returns `text/csv` with file name `DC01-utilisation-site-all-<today>.csv`, a byte-order mark, then a header row: Label, Fiber used, Fiber total, Fiber spare, Copper used, Copper total, Copper spare, Ports in use, Ports free, Ports faulty, Ports reserved. Then 6 rows DC01-P01 … DC01-TR02 and the row "DC01 total" with the same figures as QA-03. `?room=<P03 id>&media=fiber` gives 11 rows DC01-P03-NT01 … DC01-P03-IT09 with empty copper columns; `?panel=<FPP30 id>` gives 4 position rows with full labels. | FR-09 "exportable"; WF-09 note 5; PRD labeling (full labels in exports) |
| S09-QA-11 | auto | Excel export | `pytest -k s09_qa11` | `/utilisation/export.xlsx` returns the spreadsheet content type with file name `DC01-utilisation-site-all-<today>.xlsx`. The file is a valid XLSX package (content types, workbook, 2 worksheets) with sheets "Utilisation" and "Spare positions". Sheet "Utilisation" holds the same cells as the CSV, with figures as numeric cells. Sheet "Spare positions" holds a header (Label, Media) and the 14 spare positions. The same filters apply as in QA-10. | FR-09; WF-09 note 5; NFR Portability |
| S09-QA-12 | auto | Speed | `pytest -k s09_qa12` | `/utilisation/`, `?room=<P03 id>`, `?rack=<P03-NT01 id>`, `?panel=<FPP30 id>`, `?media=copper`, and both exports at site scope each use at most 20 database queries and take under 1 second. | NFR Performance |
| S09-QA-13 | manual | Report matches WF-09 | 1. Sign in. 2. Select "Utilisation". 3. Compare with WF-09. 4. Select P03, then NT01, then FPP30, then go back up with the crumbs. 5. Switch the media filter to Fiber, then Copper. | Four cards, the room table with its total row and the 14 spare positions as WF-09; each row drills down one level; panel scope shows each position as In use with its link or Spare; the media filter changes cards, table and spare list together; nothing shown by colour alone | WF-09 |
| S09-QA-14 | manual | Keyboard and narrow window | 1. On the report, use Tab only through the scope and media controls, export links, table rows and spare list. 2. Narrow the window to 768 px at site and rack scope. | Every control, row link and spare position is reachable with the blue focus ring and opens with Enter. At 768 px the cards wrap and nothing overlaps; the table may scroll inside its own box, but the page doesn't scroll sideways. | Design (focus); NFR Devices |
| S09-QA-15 | manual | Exports open in Excel | 1. On the report at site scope, select "Export Excel" and open the file in Excel. 2. Select "Export CSV" and open it in Excel. 3. Repeat at P03 scope with Fiber. | The .xlsx opens without a repair message, with sheets "Utilisation" and "Spare positions". Figures are numbers, so a SUM works. The CSV opens with labels intact and the same figures. Both match the screen. | FR-09; WF-09 note 5 |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1: The report lives at `/utilisation/` and covers the catalog site (`CATALOG_SITE`, DC01). The scope is a query parameter (`?room=`, `?rack=`, `?panel=` by permanent ID), so a report URL can be bookmarked and shared.
- A2: "In use" for a position and its ports means a live link (planned or active) ends on it, as in S05; decommissioned links count nowhere. A faulty or reserved port is counted as faulty or reserved, not as in use or free, so the four port counts add up to the ports in scope.
- A3: The Excel export is written with a small built-in XLSX writer (Python's standard library), not a new dependency such as openpyxl. The report is a plain table, the Docker build needs no new package, and S13 can reuse or replace the writer.
- A4: The CSV export holds the table rows and the total row. The spare positions list is on its own sheet in the Excel export, and on screen. CSV files are UTF-8 with a byte-order mark so Excel opens them with labels intact.
- A5: Viewers can see and export the report; exporting is reading. No change of any kind is made from this page.
- A6: Percentages are whole numbers rounded down, so a level with any spare position never shows 100%.

## Open questions

- None that block this slice.

## Risks

- **Counting 6,960 ports row by row would be slow, as would the 15,000 at 10 pods.** Mitigation: port counts are aggregated in the database per position and condition, and QA-12 limits queries and time.
- **Totals drifting from the link list.** Mitigation: QA-02 and QA-04 compute the expected figures and spare labels from `corrected_links.csv`, and QA-05 rechecks them after a decommission.
- **A hand-written XLSX that Excel rejects.** Mitigation: the minimal package parts with inline strings, a test that checks the package structure (QA-11), and opening the file in Excel (QA-15).
- **Colour carrying meaning.** Mitigation: media are written in headings and the filter, and spare is shown by the word "Spare" as well as the dashed style.

## Approvals

- 2026-11-19 v1 approved and locked by Abiy (Excel export with the built-in writer, A3, confirmed)

## Amendments

None yet.

## Out-of-plan findings

- 2026-11-19 · The shipped S05 plan header had a leftover `Shipped: —` line under the real `Shipped:` line (a slip in the S05 ship). Removed in this slice's working tree with the user told; documentation only, no S05 behaviour or QA point changes.

## Work log

- 2026-11-19 · started
- 2026-11-19 · step 1 · utilisation figures in a fixed number of queries (rooms, racks, scope positions as values, live links, port counts per position and condition aggregated in the database); rows for room, rack, panel and position; spare list in room / rack / U / number order; percent rounded down (A6) · `apps/catalog/utilisation.py`
- 2026-11-19 · step 2 · report page `/utilisation/` with crumbs, scope and media controls, four cards, room table with total row and the spare list linking to elevations with `?highlight=`; "Utilisation" in the navigation after "Racks" (Racks no longer marked current on the report) · `apps/catalog/{views,urls}.py`, `templates/catalog/utilisation.html`, `templates/catalog/_utilisation_table.html`, `templates/includes/nav.html`, `static/css/utilisation.css`; also `templates/catalog/_utilisation_cells.html`, a small partial for the media cells shared by rows and the total row
- 2026-11-19 · step 3 · `?room=`, `?rack=`, `?panel=` scopes; crumbs and scope control (levels above link up, levels below inactive); panel scope shows In use with the link ID linking to the link page, or Spare; unknown or non-numeric IDs return 404 · `apps/catalog/views.py`, templates
- 2026-11-19 · step 4 · media filter on cards, columns, totals, ports and spare list; kept by drill-down links, crumbs, scope control and export links; unknown value means All · `apps/catalog/views.py`, templates
- 2026-11-19 · step 5 · CSV export, UTF-8 with byte-order mark, header, full labels, total row "<scope> total"; the other media's columns empty under a media filter · `apps/catalog/{views,urls,utilisation}.py`
- 2026-11-19 · step 6 · Excel export with sheets "Utilisation" and "Spare positions", numbers as numeric cells, bold header row; built-in writer on the standard library (A3) · `apps/core/xlsx.py`, `apps/catalog/views.py`. Checked outside Django too: the writer's files and the app's site export open in openpyxl and in LibreOffice with both sheets and numeric figures
- 2026-11-19 · step 7 · speed test for the four scopes, the copper filter and both exports: at most 20 queries and under 1 second each · `tests/slices/test_s09_utilisation.py`
- 2026-11-19 · run 1 (`.git/s09-run.cmd`): ruff, Django check and migrations check clean; S09 points 11 of 12 passed. QA-09 failed on a test bug (the export links were looked up among non-link elements); the test was fixed. Full suite 139 of 140, the one failure being that same QA-09, which pytest had already loaded before the fix
- 2026-11-19 · step 8 · browser check at 1280 px on the development database against WF-09: cards 96% and 100%, room table with total, 14 spare positions; drill-down P03 → NT01 → FPP30 (01 L0215, 02 L0262, 03 L0306 In use, 04 Spare) and back up with the crumbs. Changes from the check to match WF-09: fiber and copper bars next to the used figures, zero spare shown as a warning (bold, danger colour, the number still written), compact dashed spare chips with "Where new links can go today" beside the heading. At 768 px: cards in two columns, no overlap, no sideways page scroll (the table scrolls inside its box, which is now keyboard-focusable). Tab reaches the skip link, navigation, crumbs, exports, scope and media controls, every row link and every spare position with the 2 px blue focus ring. Exports opening in Excel itself (QA-15) is left to the ship-time manual check
- 2026-11-19 · run 2 (`.git/s09-run2.cmd`): ruff clean; S09 points 12 of 12 passed. Status set to ready
## QA record

### QA run 2026-11-19 (plan v1) · PASSED

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits (S05 and the S09 plan lock are on GitHub) |
| G1 | gate | pass | only S09 files changed, plus the S05 plan header fix recorded under Out-of-plan findings; secrets check empty; no unpushed commits (plan(S09): lock v1 already pushed) |
| G2 | gate | pass | ruff check and format clean (105 files) |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected; no migrations in this slice |
| G5 | gate | pass | 140 passed in 27 min 12 s |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed."; utilisation.css served (2,616 bytes) with the bars and the spare chips |
| S09-QA-01 to QA-12 | auto | pass | 12 passed in 18 s |
| S09-QA-13 | manual | pass | checked by Claude in the browser at 1280 px on the restarted app with the collected CSS. "Utilisation" in the navigation opens the report with cards 96% (378 used · 14 spare) and 100% (376 used · 0 spare, shown as a warning). The room table and "Site total" row match WF-09, with bars, and the 14 spare positions show as dashed chips. P03 → NT01 → FPP30 drills down (11 racks, 13 panels, positions 01–03 In use with L0215, L0262, L0306 and 04 Spare); crumbs and the scope control lead back up. Fiber and Copper change cards, table and spare list together ("No copper spare positions."). The development database has 1 faulty and 1 reserved port on P03 from the S06 check, and the report shows them. |
| S09-QA-14 | manual | pass | checked by Claude in the browser: Tab alone reaches the skip link, navigation, crumbs, both exports, scope and media controls and every row link, each with the 2 px blue focus ring; Enter on the FPP30 row opens the panel scope. At 768 px on site and rack scope the cards wrap to two columns, nothing overlaps and the page does not scroll sideways (the table scrolls inside its own box). |
| S09-QA-15 | manual | pass | checked by Abiy in Excel: both exports at site scope and at P03 with Fiber; the .xlsx opens without a repair message with sheets "Utilisation" and "Spare positions" and numeric figures; the CSV shows the labels intact with the same figures as the screen |

No waivers.
