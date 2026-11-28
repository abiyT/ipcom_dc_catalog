# S06 · Panel view and port grid

Status: shipped
Plan version: 1
Depends on: S04
Locked: 2026-11-16 by Abiy
Shipped: 2026-11-17 · tag slice/S06

## Goal

After this slice, anyone signed in can open any of DC01's 192 panels and see it as in WF-05: its 4 trunk positions, each with its link, far end and trunk details, and a port grid of 12 (fiber) or 6 (copper) ports showing each port's status by shape as well as colour. Selecting a port shows its full label, status, note and far-end port, with a jump to the far panel. Panel codes on the rack elevation open the panel page.

## Sources

- SLICES.md: S06 entry and its "Done when" (a fiber panel shows 48 ports and a copper panel 24; status shapes present, not colour alone). No go-live acceptance criterion is mapped to S06.
- PRD: FR-04 (panel view: 4 positions, each with link details and a port grid of 12 or 6 coloured by port status); Port entity (number 01–12 fiber, 01–06 copper; status free, in use, faulty, reserved; note); panel layout table (fiber 4 × MPO-24 = 48 LC duplex, copper 4 × UTP-6 = 24 RJ45); Labeling convention (short labels inside a rack's own pages); NFR Performance (under 1 second).
- Wireframes: WF-05 Panel view, notes 1–3 (no panel QR; one block per position; port grid with shapes: faulty ×, reserved hatched; selecting a port shows its note and far-end port).
- Design: `design-system-decisions.md` state encoding: in use solid, faulty red with ×, reserved purple hatch, spare dashed, planned media-coloured dashed, highlighted blue ring; media written on the card; never colour alone.
- Data: `data/corrected_links.csv`, for example P03-NT01 FPP36: L0298–L0301 to IT07 FPP41-01/02 and IT08 FPP41-01/02; P03-NT01 FPP30: 3 of 4 in use, FPP30-04 spare; DC01: 192 panels (98 fiber, 94 copper), 768 positions, 6,960 ports.
- Builds on: S02 (Panel, TrunkPosition, Port with `condition` and derived `status`, PortOverride, labels, `far_end_port`, `set_port_condition`, `add_port_override`); S03 (`build_site`, import, the corrected list); S04 (elevation page and its helpers: `rack_short_label`, media tags, far-end jumps with `?highlight=`, link summary `?link=`; S04 A3 left panel codes as plain text until this slice).

## Scope

**In**
- Panel page (`/panels/<id>/`, by the panel's permanent ID): crumbs (site / room / rack / panel), full panel label, U position, media, positions × trunk type, port count and connector ("48 LC duplex ports" / "24 RJ45 ports"), panel template name, and the rack whose QR code covers it; "View in elevation" (rack page with the panel's 4 positions highlighted).
- One block per trunk position (01–04): short label, trunk type, link status (Active, Planned) or "Spare", link ID, far end (short label, a jump to the far rack with that position highlighted), cable ID, length and polarity ("—" when not recorded), "Open link" (the rack page's link summary until S07), and "4 of 4 in use" in the header.
- Port grid: 12 or 6 ports per position, P01–P12 / P01–P06, each showing its status as a shape and text: in use (solid), free (hollow outline), faulty (red with ×), reserved (purple hatch); a legend.
- Port selection (`?port=FPP36-01-P06`): the port's full label, status, note, and far-end port (n → n, or as overridden), with a link to the far panel with that port selected; spare positions say there is no far end; unknown ports are reported.
- Panel codes on the rack elevation (S04) become links to the panel page.
- Automated check of all 192 panel pages against `corrected_links.csv` and the port counts.

**Out** (belongs elsewhere)
- Link page, port mapping table and trace ("Open link" and "Trace" become real in S07; Trace is not shown before then) → S07
- "Edit link", "Set port status" and any editing of ports, notes or overrides → S11 (tests set states through the S02 services)
- "History" for the panel → S12
- Phone panel and position pages from the rack QR code → S10
- Utilisation figures beyond the panel's own "n of 4 in use" → S09
- Search landing on a panel or port → S08
- Exports → S13

## Data and migrations

None. The slice reads the catalog only; the 377 imported links are unchanged.

## Steps

- [x] **1. Panel data.** `apps/catalog/panel_view.py`: build a panel page's data in a fixed number of queries (panel with rack, room, site and template; positions with ports; live links on the panel's endpoints; far positions; overrides of those links): positions with link, far end and state; ports with status; panel facts. Far-end ports for a selected port follow the same rules as `far_end_port` (n → n, one-to-one overrides, none beyond the trunk's port count). Files: `apps/catalog/panel_view.py`. Done when: the data behind QA-02, QA-03, QA-04 and QA-06 is right and agrees with `far_end_port` for every port of a sample panel. QA: S06-QA-02, S06-QA-03, S06-QA-04, S06-QA-06
- [x] **2. Panel page and header.** `/panels/<id>/` with crumbs, header facts and "View in elevation"; 404 for unknown IDs. Files: `apps/catalog/{views,urls}.py`, `templates/catalog/panel.html`. Done when: QA-01 passes. QA: S06-QA-01
- [x] **3. Position blocks.** One block per position with link, status, far end jump, trunk details and "Open link"; spare blocks dashed with "Spare". Files: `templates/catalog/panel.html`, `templates/catalog/_position_block.html`, `static/css/panel.css`. Done when: QA-02 and QA-03 pass. QA: S06-QA-02, S06-QA-03
- [x] **4. Port grid and legend.** 12 or 6 ports per position, states by shape and text (solid, hollow, × with red, purple hatch), legend; styles from the design tokens. Files: `templates/catalog/_port_grid.html`, `static/css/panel.css`. Done when: QA-04 and QA-05 pass. QA: S06-QA-04, S06-QA-05
- [x] **5. Port selection.** `?port=` selects a port: detail panel with full label, status, note and far-end port with a link to the far panel; the selected port is marked; unknown ports reported. Files: `apps/catalog/views.py`, `templates/catalog/_port_detail.html`. Done when: QA-06 passes. QA: S06-QA-06
- [x] **6. Links in and out.** Panel codes on the rack elevation link to the panel page; "View in elevation" and "Open link" lead to the rack page with the right highlight or link summary. Files: `templates/catalog/rack_elevation.html`, `templates/catalog/panel.html`. Done when: QA-07 passes. QA: S06-QA-07
- [x] **7. All 192 panels and speed.** Test that builds DC01, imports `corrected_links.csv`, opens every panel page from the rack pages and compares every position block and port count with the list; query count and response time measured. Files: `tests/slices/test_s06_panel.py`. Done when: QA-08 and QA-09 pass. QA: S06-QA-08, S06-QA-09
- [x] **8. Visual check.** Compare P03-NT01 FPP36 and CPP09 and P03-IT07 FPP41 with WF-05 in the browser at 1280 px, with one faulty and one reserved port set on the development database, and check keyboard use. Done when: QA-10 and QA-11 pass when tried locally. QA: S06-QA-10, S06-QA-11

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s06_panel.py` and run with `docker compose run --rm app pytest -k s06_qaNN`. "Loaded DC01" means `build_site DC01` plus a committed import of `data/corrected_links.csv` in the test database. Blocks carry `data-position`, `data-far` and `data-link`; port cells carry `data-port` and `data-status`, so tests read what the page shows.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S06-QA-01 | auto | Panel header and access | `pytest -k s06_qa01` | On loaded DC01, `/panels/<P03-NT01 FPP36 id>/` as `tech.viewer` returns 200 with `DC01-P03-NT01-FPP36`, "U36", "Fiber", "4 × MPO-24", "48 LC duplex ports", "Fiber 1U, 4 × MPO-24 (48 ports)" and "rack QR: DC01-P03-NT01"; the crumbs link to the rack page of P03-NT01; CPP09 shows "Copper", "4 × UTP-6" and "24 RJ45 ports"; an unknown ID returns 404; signed out redirects to sign-in with the panel URL kept | FR-04; WF-05 header |
| S06-QA-02 | auto | Position blocks | `pytest -k s06_qa02` | FPP36 on P03-NT01 shows 4 blocks FPP36-01 to FPP36-04 in order with links L0298, L0299, L0300, L0301, "Active" and "MPO-24", far ends "IT07 · FPP41-01", "IT07 · FPP41-02", "IT08 · FPP41-01", "IT08 · FPP41-02"; the FPP36-01 far end links to `/racks/<P03-IT07 id>/?highlight=FPP41-01#FPP41-01`; cable, length and polarity show "—" (not in the import); the header says "4 of 4 in use"; FPP34-03 shows far end "TR01-CR01 · FPP11-01" | FR-04; WF-05 note 2 |
| S06-QA-03 | auto | Spare and planned positions | `pytest -k s06_qa03` | FPP30 on P03-NT01 says "3 of 4 in use"; the FPP30-04 block has class `block-spare`, the text "Spare", no link ID, no far end and no "Open link"; after setting L0215 (FPP30-01) to planned, its block shows "Planned" with class `block-planned`; after decommissioning L0262 (FPP30-02), that block shows "Spare" and "2 of 4 in use" | FR-04; design state encoding |
| S06-QA-04 | auto | Port counts | `pytest -k s06_qa04` | FPP36 shows 48 port cells, 12 per position numbered P01–P12; CPP09 on P03-NT01 shows 24, 6 per position numbered P01–P06 and no P07; P03-IT07 FPP41 shows 48 and CPP39 shows 24 | SLICES S06 "Done when"; PRD panel layout |
| S06-QA-05 | auto | Port states by shape, not colour alone | `pytest -k s06_qa05` | With no changes, every port of FPP36 has `data-status="in_use"` and class `port-in-use`, and every port of FPP30-04 `free` and `port-free`; after `set_port_condition` makes FPP36-01-P06 faulty (note "Dirty connector") and FPP36-02-P03 reserved, P06 has `port-faulty` and shows "×", P03 has `port-reserved` (hatched), and every cell's accessible name includes its status ("P06, faulty"); the legend lists In use, Free, Faulty ×, Reserved; after decommissioning L0299 the ports of FPP36-02 are free except P03, which stays reserved | SLICES S06 "Done when" (shapes); design state encoding; PRD Port statuses |
| S06-QA-06 | auto | Port selection and far-end port | `pytest -k s06_qa06` | `?port=FPP36-01-P07` on P03-NT01 FPP36 marks that cell `port-selected` and shows `DC01-P03-NT01-FPP36-01-P07`, "In use" and far-end port `DC01-P03-IT07-FPP41-01-P07`, linking to `/panels/<P03-IT07 FPP41 id>/?port=FPP41-01-P07#FPP41-01-P07`; a faulty port shows its note "Dirty connector"; after `add_port_override(L0298, 7, 8)`, P07's far end is `…-FPP41-01-P08` and P08 shows no far end; CPP09-01-P04 on P03-NT01 has far end `DC01-P03-IT01-CPP39-01-P04`; FPP30-04-P01 says "No far end: spare position"; `?port=FPP36-09-P01` shows "FPP36-09-P01 is not on this panel"; for every port of FPP36 and CPP09 the page's far end equals `far_end_port` | FR-04; WF-05 note 3; S02 port mapping rules |
| S06-QA-07 | auto | Links between elevation and panel | `pytest -k s06_qa07` | On the P03-NT01 rack page, the FPP36 row's panel code links to `/panels/<FPP36 id>/` (every panel row on every rack links to its own panel); the panel's "View in elevation" links to `/racks/<P03-NT01 id>/?highlight=FPP36-01,FPP36-02,FPP36-03,FPP36-04#FPP36-01`; the FPP36-01 "Open link" links to `/racks/<P03-NT01 id>/?link=L0298#FPP36-01`; ~~no "Trace", "Edit link", "Set port status" or "History" controls appear~~ no "Edit link", "Set port status" or "History" controls appear in the panel's own content (`<main>`). Changed by S12 amendment v2 (2026-11-26): "History" is in the site navigation on every page (WF-10, checked by S12-QA-14) | WF-04 note 3 (panel codes open the panel view); scope |
| S06-QA-08 | auto | All 192 panels match the list | `pytest -k s06_qa08` | On loaded DC01, opening every panel from the rack pages gives 192 pages and 768 position blocks; every used position shows the link ID and far end (full label in `data-far`) from `corrected_links.csv`, the 14 others are spare; fiber pages have 48 port cells and copper pages 24, 6,960 in total | FR-04; SLICES S06 "Done when" |
| S06-QA-09 | auto | Page speed | `pytest -k s06_qa09` | Rendering the FPP36 page, the CPP09 page and the FPP36 page with `?port=FPP36-01-P07` each uses at most 15 database queries, the same number for the two panels without a port selected, and takes under 1 second | NFR Performance |
| S06-QA-10 | manual | Panel matches WF-05 | 1. On the development database, set FPP36-01-P06 on P03-NT01 faulty and FPP36-02-P03 reserved (command given at ship time). 2. Racks → P03 → NT01 → select the FPP36 panel code. 3. Compare with WF-05. 4. Select P06 of FPP36-01, then its far-end port. 5. Open CPP09. | Header facts as WF-05; 4 blocks with links, far ends and "—" trunk details; 12-port grids; P06 red with ×, P03 hatched purple, in-use ports solid, legend; selecting P06 shows its note and far-end port IT07 · FPP41-01-P06; the far-end link opens P03-IT07 FPP41 with P06 selected; CPP09 shows 6-port grids | WF-05 |
| S06-QA-11 | manual | Keyboard and narrow window | 1. On the FPP36 panel page use Tab and Enter only. 2. Narrow the window to 1024 px, then 768 px. | Every port, far-end link, "Open link" and "View in elevation" is reachable with Tab and shows a blue focus ring; Enter on a port selects it; at 1024 px and 768 px blocks stack or wrap without overlap and the port grid stays readable | Design (focus); NFR Devices |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1: Panels are addressed by their permanent database ID (`/panels/<id>/`), like racks (S04 A6).
- A2: Port selection is a link with `?port=<short port label>` and a fragment, rendered on the server; the page works without JavaScript (as S04 A7).
- A3: "Open link" goes to the rack page's link summary (`?link=`) until the link page exists (S07), which then takes over the button. "Trace" is not shown before S07.
- A4: Cable ID, length and polarity are not in `corrected_links.csv` (open questions in the PRD), so they show "—" until an administrator records them (S11).
- A5: Ports of a planned link count as in use, as in S02's derived status; the block shows "Planned" with the planned style. Decommissioned links are not shown; their ports are free unless marked faulty or reserved.
- A6: The far-end port shown here uses the same rules as S02's `far_end_port`; the page computes it for all ports at once instead of one query per port, and QA-06 checks both agree.
- A7: The panel page is the desktop view. It must not break at narrow widths, but the phone panel page from the rack QR code is S10.

## Open questions

- None that block this slice.

## Risks

- Per-port queries (4 positions × 12 ports) → panel data built in a fixed number of queries; QA-09 fails if a query per port appears.
- The same slow-plan issue S04 hit (an OR across join chains on bloated test tables) → links are selected by endpoint IDs already loaded, as S04 does now.
- Status shown by colour alone → each state has a shape (solid, hollow, ×, hatch) and text in the accessible name (QA-05).
- The all-panels check is long when the test database is slow (S04 out-of-plan finding) → it opens pages only; the slow part is the shared fixture setup.

## Approvals

- 2026-11-16: Abiy approved plan v1 and locked it.

## Amendments

None yet.

## Out-of-plan findings

- 2026-11-16 · The slow test setup recorded in S04 (building DC01 and importing 377 links, about 90 s per test instead of 5) hit every run today: the full suite took 42 min and the S04 + S06 points 25 min. Each new slice that tests on loaded DC01 adds about 1.5 min per test. Not fixed here (shared S02/S03 setup); worth a small follow-up slice or amendment before S07, for example loading DC01 once per test session and refreshing table statistics after loading.

## Work log

- 2026-11-16 · started
- 2026-11-16 · step 1 · panel page data in a fixed number of queries: positions, ports with status, live links by endpoint IDs, far positions, overrides; far-end port numbers with the same rules as far_end_port · apps/catalog/panel_view.py
- 2026-11-16 · step 2 · /panels/<id>/ with crumbs, header facts and "View in elevation"; 404 for unknown IDs · apps/catalog/{views,urls}.py, templates/catalog/panel.html
- 2026-11-16 · step 3 · position blocks with link, Active/Planned/Spare, far-end jump, "—" trunk details and "Open link" · templates/catalog/_position_block.html, static/css/panel.css
- 2026-11-16 · step 4 · port grids (12 or 6) with solid / hollow / × / hatch states, status in each port's accessible name, legend · templates/catalog/_port_grid.html, static/css/panel.css
- 2026-11-16 · step 5 · ?port= selection with label, status, note and far-end port linking to the far panel; unknown ports reported · templates/catalog/_port_detail.html
- 2026-11-16 · step 6 · panel codes on the rack elevation link to the panel page; help text on the elevation mentions it · templates/catalog/rack_elevation.html
- 2026-11-16 · step 7 · tests for S06-QA-01 to QA-09; QA-08 opens all 192 panels from the rack pages and compares 768 blocks and 6,960 ports with corrected_links.csv · tests/slices/test_s06_panel.py
- 2026-11-16 · step 8 · browser check on the development database: FPP36 with P07 selected, faulty and reserved looks (previewed in the browser only, no data changed), FPP30 spare, CPP09 and P03-IT07 FPP41; 1280 and 768 px without overlap or sideways scrolling
- 2026-11-16 · dry run: ruff check and format, manage.py check, makemigrations --check, S06 and S04 QA points (21 passed), full suite 100 passed. G6 image build and smoke are left to ship-slice (no Dockerfile or requirements change)
- 2026-11-16 · ready

## QA record

### QA run 2026-11-17 (plan v1) · PASSED

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits |
| G1 | gate | pass | only S06 files changed; secrets check empty; unpushed: plan(S06): lock v1 |
| G2 | gate | pass | ruff check and format clean (92 files) |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected |
| G5 | gate | pass | 100 passed in 52 min (slow fixture setup; see out-of-plan findings) |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed."; panel.css served (200, 3882 bytes) |
| S06-QA-01 to QA-09 | auto | pass | 9 passed in 3 min; QA-08: 192 panels, 768 blocks and 6,960 ports match corrected_links.csv |
| S06-QA-10 | manual | pass | checked by Claude in the browser at Abiy's request, after Abiy ran .git/s06-qa-prep.cmd (FPP36-01-P06 faulty, FPP36-02-P03 reserved on the development database): header, blocks, 12- and 6-port grids, red × and purple hatch, note and far-end port, jump to P03-IT07 FPP41 with P06 selected |
| S06-QA-11 | manual | pass | checked by Claude in the browser at Abiy's request: Tab reaches "View in elevation", far ends and every port with the blue focus ring, Enter selects a port; 1024 px two columns, 768 px one column, no overlap, clipping or sideways scrolling |

No waivers.
