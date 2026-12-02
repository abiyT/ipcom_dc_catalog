# S07 · Link detail and trace

Status: shipped
Plan version: 3
Depends on: S06
Locked: 2026-11-17 by Abiy
Shipped: 2026-11-18 · tag slice/S07

## Goal

After this slice, anyone signed in can open any link by its permanent ID (for example `/links/L0298/`) and see both ends, the trunk details, the port mapping with overrides and port states, and the link's change history, as in WF-06. They can also trace from any trunk position or port to its far end (WF-07): a path of hops (port → trunk → port in phase 1), the same path as a table, and a placeholder hop where phase 2 patch cords will appear. Overridden ports are followed correctly and flagged. The rack, panel and link pages lead to these pages.

## Sources

- SLICES.md: S07 entry and its "Done when" (tracing every port of a sample of links returns the right far-end port, including an overridden port). No go-live acceptance criterion is mapped to S07.
- PRD: FR-05 (link detail: both ends, trunk type, cable ID, length, polarity, status, install date, notes and full change history), FR-06 (trace from any position or port to the far end; phase 2 extends it through patch cords), FR-13 (before and after for every change; the full filterable log is S12), FR-14 (the label text printed on both cable ends; printing is S16); Link entity fields; cabling standard (straight-through n → n, polarity handled by cassettes); open questions on cable IDs, lengths and polarity (not in the import); NFR Performance (under 1 second).
- Wireframes: WF-06 Link detail, notes 1–6; WF-07 Trace, notes 1–4.
- Design: `design-system-decisions.md` state encoding (faulty red with ×, reserved purple hatch, never colour alone; media colour along the trunk; blue for links and focus).
- Data: `data/corrected_links.csv`, for example L0298 DC01-P03-NT01-FPP36-01 ↔ DC01-P03-IT07-FPP41-01 (fiber, Excel cell Q67); L0307 DC01-P03-NT01-CPP09-01 ↔ DC01-P03-IT01-CPP39-01 (copper); L0306 NT01 ↔ NT02 partner (P03 FPP30-03); L0215 P04-NT01 ↔ P03-NT01 (pod mesh, FPP30-01); L0304 P03-NT01 FPP34-03 ↔ TR01-CR01 FPP11-01; L0374 TR01-CR01 ↔ TR02-CR01 (copper, CPP08-01).
- Builds on: S02 (Link with all trunk fields, PortOverride, Port condition, `far_end_port`, labels, CatalogHistory with user and required reason); S03 (`find_position`, `source_cell`, import reason in history); S04 (rack page highlights and link summary); S06 (panel page, port selection, `far_port_number`, "Open link" placeholder that this slice takes over, S06 A3).

## Scope

**In**
- Link page (`/links/L0298/`, by permanent link ID; decommissioned links too): title "Link L0298", "Fiber trunk · MPO-24 · Active"; End A and End B cards (full label, rack role and code, U, position number, "Open in elevation", "Panel"); the cable-end label line "Printed on both cable ends: A / B"; trunk details (media, trunk type with port count and connector, cable ID, length, polarity, install date, status, note, source "corrected_links.csv · Excel cell Q67"), "—" where not recorded.
- Port mapping table: one row per port (12 or 6): end A port → end B port and a status that names faulty ×, reserved and which end it is on; overridden rows flagged with their reason; a port whose partner is taken by an override shows "no far end".
- History on the link page: changes to the link, its port overrides and the ports at its two ends (since the link was created), newest first, each with date, user, reason and before → after values; creation shown as "Created" with its reason (the go-live import's reason for imported links).
- Trace page (`/trace/?from=<full label>`): a "From" field taking a full position or port label; path of hops (start, trunk with media, type, cable details and status, far end) plus the phase 2 placeholder hop "Switch / server port · not tracked in phase 1"; the same hops as a table (#, type, label, where, status), each row opening its object; overridden ports flagged; spare positions, unknown labels and malformed labels reported plainly; "Copy path" and "Print" buttons.
- Entry points: "Trace" on the link page; "Open link" on the panel page goes to the link page; "Trace" on each panel position block and "Trace this port" in the selected-port panel; "Open link page" in the rack page's link summary.
- Automated check: every port of every link traced at the service level against `far_end_port`, and every port of six sample links traced through the page, including an overridden port.

**Out** (belongs elsewhere)
- Editing trunk details, re-patch, decommission, port status and overrides from the link page ("Edit details", "Re-patch", "Decommission", "Override") → S11
- The full, filterable change log ("Full change log") and revert → S12
- Cable label printing ("Cable labels") → S16
- Typing suggestions in the trace "From" field and partial-label lookup → S08 (the field takes full labels until then)
- Opening the trace from a rack QR scan on a phone → S10
- Phase 2 patch cords to switch and server ports → phase 2 (placeholder hop only)
- Exports of the link list → S13

## Data and migrations

None. The slice reads the catalog and its history; the 377 imported links are unchanged.

## Steps

- [x] **1. Link page data.** `apps/catalog/link_view.py`: a link's ends (positions with rack, room, panel), trunk facts, port mapping rows (end A port, end B port or none, port states at both ends, override and reason) and history entries (link, its overrides, its end ports since the link was created) with before → after per changed field, all in a fixed number of queries. Mapping uses the same rules as `far_end_port` (`far_port_number` from S06). Files: `apps/catalog/link_view.py`. Done when: the data behind QA-02 to QA-05 is right. QA: S07-QA-02, S07-QA-03, S07-QA-04, S07-QA-05
- [x] **2. Link page, ends and trunk details.** `/links/<link ID>/` with title, status line, end cards, cable-end label line and trunk details; 404 for unknown or malformed IDs. Files: `apps/catalog/{views,urls}.py`, `templates/catalog/link.html`, `static/css/link.css`. Done when: QA-01, QA-02 and QA-03 pass. QA: S07-QA-01, S07-QA-02, S07-QA-03
- [x] **3. Port mapping and history sections.** Mapping table with port states as text and shape (faulty ×, reserved hatch) and flagged overrides; history list newest first with before → after and reason. Files: `templates/catalog/_port_mapping.html`, `templates/catalog/_link_history.html`, `static/css/link.css`. Done when: QA-04 and QA-05 pass. QA: S07-QA-04, S07-QA-05
- [x] **4. Trace service.** `apps/catalog/trace.py`: parse a full position or port label (reusing `find_position`), and build the hops: start, trunk, far end (position or port, following overrides), with flags for overridden and "no far end", and the phase 2 placeholder. Service test over all 6,960 ports against `far_end_port`. Files: `apps/catalog/trace.py`. Done when: QA-08's service part passes. QA: S07-QA-08
- [x] **5. Trace page.** `/trace/` with the "From" field (GET form), path diagram with media colour along the trunk, hops table with links to each object, messages for spare, unknown and malformed labels, and "Copy path" / "Print" (small script, page still usable without it). Files: `apps/catalog/{views,urls}.py`, `templates/catalog/trace.html`, `static/css/link.css`, `static/js/trace.js`. Done when: QA-06 and QA-07 pass. QA: S07-QA-06, S07-QA-07
- [x] **6. Entry points.** Link page "Trace"; panel page "Open link" → link page, "Trace" per position block, "Trace this port" in the selected-port panel; rack link summary "Open link page"; no S11 controls anywhere. Files: `templates/catalog/link.html`, `_position_block.html`, `_port_detail.html`, `_link_summary.html`. Done when: QA-09 passes. QA: S07-QA-09
- [x] **7. Sample traces and speed.** Page-level traces of every port of six sample links in both directions (one overridden), and query count and response time for the link and trace pages. Files: `tests/slices/test_s07_link_trace.py`. Done when: QA-08 and QA-10 pass. QA: S07-QA-08, S07-QA-10
- [x] **8. Visual check.** Compare L0298 with WF-06 and a port trace with WF-07 in the browser at 1280 px on the development database (L0298 end A P06 is faulty from S06's QA), try Copy path and Print, and check keyboard use. Done when: QA-11 and QA-12 pass when tried locally. QA: S07-QA-11, S07-QA-12
- [x] **9. Load DC01 once per test run (amendment v2).** A shared session fixture in `tests/conftest.py` builds DC01 and imports `corrected_links.csv` (reason "Go-live import", user `abiy.admin`) once, the first time a test asks for loaded DC01, commits it and runs `ANALYZE` on the catalog tables; `admin_user` returns that same user when it exists. Each test still runs in its own transaction that is rolled back. The S04, S06 and S07 test files use the shared fixture instead of their own per-test build; S00–S03 tests are unchanged and run first, on an empty catalog. Files: `tests/conftest.py`, `tests/slices/test_s04_elevation.py`, `tests/slices/test_s06_panel.py`, `tests/slices/test_s07_link_trace.py`. Done when: QA-13 passes and every S04, S06 and S07 QA point still passes. QA: S07-QA-13

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s07_link_trace.py` and run with `docker compose run --rm app pytest -k s07_qaNN`. "Loaded DC01" means `build_site DC01` plus a committed import of `data/corrected_links.csv` (reason "Go-live import") in the test database. Changes in tests go through the S02 services inside `change_reason`. Mapping rows carry `data-a-port`, `data-b-port` and `data-status`; hops carry `data-type` and `data-label`.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S07-QA-01 | auto | Link page and access | `pytest -k s07_qa01` | On loaded DC01, `/links/L0298/` as `tech.viewer` returns 200 with "Link L0298" and "Fiber trunk · MPO-24 · Active"; `/links/l0298/` gives the same page; `/links/L9999/` and `/links/X1/` return 404; after decommissioning L0299, `/links/L0299/` returns 200 with "Decommissioned"; signed out redirects to sign-in with the link URL kept | FR-05; WF-06 note 1 |
| S07-QA-02 | auto | Both ends | `pytest -k s07_qa02` | L0298 shows End A `DC01-P03-NT01-FPP36-01` with "Network rack NT01 · U36 · position 01" and End B `DC01-P03-IT07-FPP41-01` with "IT rack IT07 · U41 · position 01"; End A "Open in elevation" links to `/racks/<P03-NT01 id>/?highlight=FPP36-01#FPP36-01` and "Panel" to `/panels/<FPP36 id>/`; the page shows "Printed on both cable ends: DC01-P03-NT01-FPP36-01 / DC01-P03-IT07-FPP41-01"; L0374 shows "Cross-connect rack CR01 · U8 · position 01" for both ends | FR-05; FR-14 (label text); WF-06 notes 2 |
| S07-QA-03 | auto | Trunk details | `pytest -k s07_qa03` | L0298 shows Media "Fiber", Trunk type "MPO-24 · 12 LC duplex", Cable ID, Length, MPO polarity, Install date and Note "—", Status "Active", Source "corrected_links.csv · Excel cell Q67"; after setting cable ID "TRK-0298", length 7.5, polarity "Type B" and install date 2026-11-01, the page shows "TRK-0298", "7.5 m", "Type B" and "1 Nov 2026"; L0307 shows "Copper" and "UTP-6 · 6 RJ45" | FR-05; WF-06 note 3 |
| S07-QA-04 | auto | Port mapping | `pytest -k s07_qa04` | L0298 has 12 rows P01 → P01 … P12 → P12, all "In use"; after end A P07 is set faulty, row P07 says "Faulty × (end A)" with class `map-faulty`; after end B P03 is reserved, row P03 says "Reserved (end B)"; after `add_port_override(L0298, 7, 8, reason="Damaged core")`, row P07 shows P07 → P08 flagged "Overridden: Damaged core" and row P08 shows "P08 → no far end"; L0307 has 6 rows and no P07 | FR-05; WF-06 note 4; S02 mapping rules |
| S07-QA-05 | auto | History with before and after | `pytest -k s07_qa05` | Freshly imported L0298 shows one entry "Created" with reason "Go-live import" and the importing user; after (in order) setting cable ID "TRK-0298" (reason "Installer records"), setting end A P07 faulty with note "Dirty connector" (reason "Inspection") and adding the override (reason "Damaged core"), the history lists 4 entries newest first: the override "Port override A-P07 → B-P08", "End A port P07: condition OK → Faulty; note — → Dirty connector", "Cable ID: — → TRK-0298", "Created", each with its reason and user; decommissioning L0299 adds "Status: Active → Decommissioned" to L0299's history; changes to ports of other links do not appear | FR-05 (full change history); FR-13 (before/after); WF-06 note 6 |
| S07-QA-06 | auto | Trace from a position | `pytest -k s07_qa06` | `/trace/?from=DC01-P03-IT07-FPP41-01` shows hops Position `DC01-P03-IT07-FPP41-01` (IT07 · U41, In use) → Trunk L0298 (MPO-24, Active) → Position `DC01-P03-NT01-FPP36-01` (NT01 · U36, In use), then "Phase 2 · patch cord: switch / server port, not tracked in phase 1"; the hops table has 3 rows linking to the IT07 rack page with FPP41-01 highlighted, `/links/L0298/` and the NT01 rack page with FPP36-01 highlighted; `from=DC01-P03-NT01-FPP30-04` says "DC01-P03-NT01-FPP30-04 is spare: nothing to trace"; `from=DC01-P09-NT01-FPP42-01` says "No trunk position or port DC01-P09-NT01-FPP42-01"; `from=FPP36-01` says to use a full label such as DC01-P03-NT01-FPP36-01; an empty field shows the form only | FR-06; WF-07 notes 1, 2, 4 |
| S07-QA-07 | auto | Trace from a port, with an override | `pytest -k s07_qa07` | `/trace/?from=DC01-P03-IT07-FPP41-01-P08` shows Port `DC01-P03-IT07-FPP41-01-P08` → Trunk L0298 → Port `DC01-P03-NT01-FPP36-01-P08`, both "In use", port rows linking to the panel pages with that port selected; after `add_port_override(L0298, 7, 8)`, tracing `DC01-P03-NT01-FPP36-01-P07` ends at `DC01-P03-IT07-FPP41-01-P08` with the hop flagged "Overridden: Damaged core", tracing `DC01-P03-IT07-FPP41-01-P08` ends at `DC01-P03-NT01-FPP36-01-P07` (flagged), and tracing `DC01-P03-NT01-FPP36-01-P08` says "No far-end port: its partner is used by a port override"; a faulty start port shows "Faulty ×" on its hop | FR-06; WF-07 note 3; SLICES S07 "Done when" (overridden port) |
| S07-QA-08 | auto | Every port traces to the right far end | `pytest -k s07_qa08` | Service level: for all 6,960 ports on loaded DC01, with an override on L0298 (7 → 8), the trace's far-end port equals `far_end_port` (or both are none); page level: every port of L0298, L0307, L0215, L0304, L0306 and L0374, traced from end A and from end B (~~108~~ 120 traces; corrected in v3), ends at the port `far_end_port` gives, and the L0298 P07/P08 traces are flagged as overridden | SLICES S07 "Done when" |
| S07-QA-09 | auto | Ways in | `pytest -k s07_qa09` | The link page's "Trace" links to `/trace/?from=DC01-P03-NT01-FPP36-01`; on the FPP36 panel page, "Open link" for FPP36-01 links to `/links/L0298/`, its "Trace" to `/trace/?from=DC01-P03-NT01-FPP36-01`, and with `?port=FPP36-01-P07` "Trace this port" links to `/trace/?from=DC01-P03-NT01-FPP36-01-P07`; the rack page link summary for L0298 has "Open link page" to `/links/L0298/`; ~~as `abiy.admin` and as `tech.viewer`, the link page has no "Edit details", "Re-patch", "Decommission", "Override" or "Cable labels" controls~~ ~~as `tech.viewer`, the link page has no "Edit details", "Re-patch", "Decommission", "Override" or "Cable labels" controls; as `abiy.admin`, no "Cable labels" (S16)~~ as `tech.viewer`, the link page has no "Edit details", "Re-patch", "Decommission" or "Override" controls; as `tech.viewer` and as `abiy.admin`, "Cable labels" links to `/labels/cables/?scope=links&links=L0298`. Changed by S11 amendment v2 (2026-11-25): administrators get the S11 editing controls, checked by S11-QA-11. Changed by S16 (2026-12-02): cable labels are printed from the link page, checked by S16-QA-10 | WF-05/06/07 navigation; scope |
| S07-QA-10 | auto | Page speed | `pytest -k s07_qa10` | With the history from QA-05 in place, `/links/L0298/`, `/trace/?from=DC01-P03-IT07-FPP41-01-P08` and `/trace/?from=DC01-P03-IT07-FPP41-01` each use at most 20 database queries and take under 1 second | NFR Performance |
| S07-QA-11 | manual | Link page matches WF-06 | 1. Sign in. 2. Open P03-NT01 FPP36, then "Open link" for FPP36-01. 3. Compare with WF-06. | Title, status line, both end cards with working "Open in elevation" and "Panel", cable-end label line, trunk details with "—" for unrecorded values and source Q67, 12 mapping rows with P06 "Faulty × (end A)" (set in S06's QA), history with "Created" and the P06 change with their reasons | WF-06 |
| S07-QA-12 | manual | Trace matches WF-07; copy, print and keyboard | 1. From the FPP36 panel select P06, then "Trace this port". 2. Compare with WF-07. 3. Press "Copy path" and paste into a text editor. 4. Press "Print" and look at the preview. 5. Use Tab and Enter only to reach the "From" field, trace `DC01-P03-IT07-FPP41-01-P08`, and open each hop. | Path start port → trunk L0298 (media colour) → far port, with the phase 2 placeholder; the hops table matches; the pasted text lists the 3 hops with labels; the print preview shows the path and table without navigation; every control and hop link is reachable with a blue focus ring | WF-07; design (focus) |
| S07-QA-13 | auto | DC01 loaded once per test run | `docker compose run --rm app pytest -k "s04_qa or s06_qa or s07_qa" --durations=0` | All 31 tests pass in under 15 minutes; DC01 is built and imported once (one test setup takes the load, every other S04, S06 and S07 test setup takes under 5 seconds) | Amendment v2 (S04/S06 out-of-plan finding: slow test setup) |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1: Links are addressed by their permanent link ID in the URL (`/links/L0298/`, case-insensitive), the ID people read and write.
- A2: The trace "From" field takes full labels only until S08 adds partial-label search and suggestions; a short label gets a hint to use the full label.
- A3: The link page's history covers the link, its port overrides and the ports at its two ends from the link's creation onward. Changes to those ports before the link existed belong to the ports, not the link. The full log with filters is S12.
- A4: Cable ID, length, polarity and install date are not in the import, so they show "—" until an administrator records them (S11).
- A5: "Copy path" and "Print" use a small script; without it the path text is still selectable and the browser's own print works.
- A6: A position trace ends at the far position; a port trace ends at the far port. A decommissioned link is not traced (its positions are spare) but its link page stays available.

## Open questions

- None that block this slice. (The PRD's open questions on cable IDs, lengths and polarity are covered by A4.)

## Risks

- History before/after built one record at a time (a query per entry) → history rows for the link, its overrides and its end ports are fetched in a few queries and compared in order; QA-10 limits queries.
- Trace and mapping disagreeing with `far_end_port` → both use the shared `far_port_number`, and QA-08 compares all 6,960 ports with the S02 service.
- Slow test runs (S04/S06 out-of-plan finding: about 90 s fixture setup per test) → this slice adds 10 tests on loaded DC01; QA-08's service part checks all ports in one test instead of one test per link.

## Approvals

- 2026-11-17: Abiy approved plan v1 and locked it.
- 2026-11-18: Abiy approved amendment v2 (step 9, S07-QA-13).
- 2026-11-18: Abiy approved amendment v3 (S07-QA-08 count 108 → 120).

## Amendments

- v2 · 2026-11-18 · Reason: the S07 work run stalled for more than 3 hours in S07-QA-08 (tracing all 6,960 ports) because every S04, S06 and S07 test rebuilt DC01 and re-imported 377 links, leaving the test database bloated with dead rows and stale statistics (S04 and S06 out-of-plan findings). Added step 9 (load DC01 once per test run, shared fixture in tests/conftest.py; S04, S06 and S07 test files use it) and S07-QA-13 (S04 + S06 + S07 points in under 15 minutes, DC01 loaded once). No QA point removed or changed. Approved by Abiy 2026-11-18.
- v3 · 2026-11-18 · Reason: S07-QA-08 stated 108 page traces for the six sample links; the right count is 120 (four fiber links × 12 ports × 2 ends = 96, plus two copper links × 6 ports × 2 ends = 24). The run traced 120 ports and every one reached the right far-end port. Changed QA-08's expected count from 108 to 120 (test updated to match). No step or other QA point changed. Approved by Abiy 2026-11-18.

## Out-of-plan findings

## Work log

- 2026-11-17 · started
- 2026-11-17 · step 1 · link page data: ends, trunk facts, port mapping with port states and overrides (shared far_port_number), history of the link, its overrides and its end ports since creation with before → after; empty change records skipped · apps/catalog/link_view.py
- 2026-11-17 · step 2 · /links/<link ID>/ (case-insensitive), end cards with elevation and panel links, cable-end label line, trunk details with "—" for unrecorded values · apps/catalog/{views,urls}.py, templates/catalog/link.html, static/css/link.css
- 2026-11-17 · step 3 · port mapping table (faulty ×, reserved hatch, overridden flag, "no far end") and history list · templates/catalog/_port_mapping.html, _link_history.html
- 2026-11-17 · step 4 · trace service: full position or port label, hops start → trunk → far end following overrides, flags, phase 2 placeholder, plain messages for spare, unknown, malformed and short labels · apps/catalog/trace.py
- 2026-11-17 · step 5 · /trace/ page with From field, path, hops table, Copy path and Print · templates/catalog/trace.html, static/js/trace.js
- 2026-11-17 · step 6 · ways in: link page Trace; panel Open link → link page, Trace per block, Trace this port; rack link summary Open link page. S06 test QA-07 updated for the two behaviours S07 takes over (S06 A3): "Open link" now opens /links/L0298/ and "Trace" may appear · templates/catalog/_position_block.html, _port_detail.html, _link_summary.html, tests/slices/test_s06_panel.py
- 2026-11-17 · step 7 · tests S07-QA-01 to QA-10, including all 6,960 ports traced against far_end_port and 120 page traces of six sample links · tests/slices/test_s07_link_trace.py
- 2026-11-18 · first work run stalled for more than 3 hours in QA-08 (bloated test database, see amendment v2); amendment v2 approved
- 2026-11-18 · step 9 · DC01 loaded once per test run: session fixture in tests/conftest.py builds DC01, imports the corrected list, commits and runs ANALYZE; make_user reuses abiy.admin when it exists; S04, S06 and S07 test files use the shared `loaded` fixture · tests/conftest.py, tests/slices/test_s04_elevation.py, test_s06_panel.py, test_s07_link_trace.py
- 2026-11-18 · second run: 30 of 31 passed in 77 s; QA-08 counted 120 traces against a stated 108 (plan arithmetic); amendment v3 approved and the test's expected count set to 120
- 2026-11-18 · step 8 · browser check on the development database: L0298 link page (ends, label line, details, 12 mapping rows with P06 faulty end A, history with the S06 QA change and the import), trace of FPP36-01-P06 and CPP09-01-P04, Copy path (clipboard written, "Path copied"), Print (calls the browser print), keyboard: From field, Enter, Tab to hop links with focus ring, Enter opens the panel with the port selected. trace.js and link.css were loaded by hand for the check; they reach nginx when the app restarts (ship run)
- 2026-11-18 · dry run: ruff check and format, manage.py check, makemigrations --check, S07-QA-13 (S04 + S06 + S07: 31 passed in 80 s, load 5.8 s, other setups under 1 s), full suite 110 passed in 3 min. G6 image build and smoke are left to ship-slice
- 2026-11-18 · ready

## QA record

### QA run 2026-11-18 (plan v3) · PASSED

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits |
| G1 | gate | pass | only S07 files changed; secrets check empty; unpushed: plan(S07) lock v1, amend v2, amend v3 |
| G2 | gate | pass | ruff check and format clean (95 files) |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected |
| G5 | gate | pass | 110 passed in 6 min 42 s |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed."; css/link.css and js/trace.js served (200) |
| S07-QA-01 to QA-10 | auto | pass | run with S04 and S06 points: 31 passed in 79 s; QA-08: 6,960 ports and 120 page traces match far_end_port |
| S07-QA-13 | auto | pass | S04 + S06 + S07: 31 passed in 79 s (limit 15 min); DC01 loaded once (5.5 s setup), every other setup under 1 s |
| S07-QA-11 | manual | pass | checked by Claude in the browser at Abiy's request: Racks → P03 → NT01 → FPP36 → "Open link" gives L0298 with both end cards and working links, cable-end line, "—" details and source Q67, 12 mapping rows with only P06 "Faulty × (end A)", history with the P06 change and "Created" with reasons |
| S07-QA-12 | manual | pass | checked by Claude in the browser at Abiy's request: "Trace this port" from P06 gives start port (Faulty ×) → L0298 in fiber colour → IT07 FPP41-01-P06 → phase 2 placeholder, hops table matches; "Copy path" wrote the path to the clipboard ("Path copied"); "Print" calls the browser's print — the print dialog itself was not opened (it would block the automated browser); the print rules hide the top bar, breadcrumbs, buttons and From form; keyboard: From field, Trace button and every hop link reached with the blue focus ring, Enter traces and opens hops |

No waivers.
