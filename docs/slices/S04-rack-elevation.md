# S04 · Rack elevation

Status: shipped
Plan version: 1
Depends on: S03
Locked: 2026-11-14 by Abiy
Shipped: 2026-11-14 · tag slice/S04

## Goal

After this slice, anyone signed in can open any of DC01's 46 racks and see its front elevation to U scale, as in WF-04. Each panel is a row of 4 trunk-position cards showing the far end, coloured and labelled by media; spare positions are dashed and empty U are condensed. From a card you open its link; from a far-end label you jump to the far rack with that position highlighted. A side panel lists the rack's facts and everything it connects to, grouped by far rack. All 46 elevations are checked automatically against `corrected_links.csv`.

## Sources

- SLICES.md: S04 entry and its "Done when" (all 46 elevations match `corrected_links.csv`, automated); acceptance table row "Elevations of all 46 racks match the corrected link list" → S04.
- PRD: FR-02 (front view to U scale, rows of 4 trunk-position cards with far-end labels, spares dashed, fiber orange and copper green, empty U condensed), FR-03 (click a card to open its link; click a far-end label to jump to the far rack with that position highlighted), FR-07 (rack connections grouped by far rack and media, a Should); Labeling convention (short labels inside a rack's own pages, full labels in exports); NFR Performance (any page under 1 second), Devices (current browsers).
- Wireframes: WF-04 Rack elevation, notes 1–8.
- Design: `design-system-decisions.md`: fiber orange and copper green only as media colours, with the media written on each card (MPO-24 / UTP-6); spare dashed outline; planned media-coloured dashed outline; highlighted blue ring; decommissioned not shown on the elevation; never colour alone; blue for links and focus.
- Data: `data/corrected_links.csv`, for example P03-NT01: 51 of 52 positions used, FPP30-04 the only spare, 18 far racks (IT01–IT09 2 fiber + 2 copper each, NT02 1 + 2, P01/P02/P04 network racks 1 fiber each, TR01-CR01 and TR02-CR01 1 + 2); FPP36-01 and FPP36-02 are L0298 and L0299 to P03-IT07; TR01-CR01: 29 of 32 used, 9 far racks.
- Builds on: S01 (sign-in required, base layout, nav include, styles for tables and badges); S02 (Rack, Panel, TrunkPosition, Link, labels and short labels, `live_link`, `docs/data-model.md`); S03 (`build_site`, the import service and the corrected list, used to load test data; the development database already holds DC01 with the 377 links).

## Scope

**In**
- Racks index (`/racks/`): each room with its racks as chips, each opening the elevation (until the site overview and pod view arrive in S05); a "Racks" item in the top navigation for everyone.
- Rack elevation page (`/racks/<id>/`, by the rack's permanent ID): header with the full rack label, role, height, template and "front view"; every U from top to bottom at a fixed U height; each panel row shows its code, media and used count and 4 position cards; consecutive empty U condensed into one line, with a toggle to show every U.
- Position card: number 01–04, media tag (MPO-24 or UTP-6), far-end label (short when the far rack is in the same room, room and rack otherwise), link ID; fiber and copper colours with text; spare dashed with "Spare"; planned media-coloured dashed with "Planned"; highlighted blue ring and the text "Highlighted".
- Short and full labels: short by default, a toggle shows full labels (own position and far end).
- Highlighting from the URL (`?highlight=FPP36-01,FPP36-02`): a notice "2 positions highlighted · Clear", and the page opens at the first highlighted position (fragment).
- Far-end labels link to the far rack with that position highlighted.
- Card → link summary in the side panel (`?link=L0298`): link ID, both ends as full labels (each a jump), media, trunk type, status and source cell.
- Side panel: rack facts (room, role, height, panels by media, positions used of total) and rack connections (FR-07): every far rack with its fiber and copper trunk counts, and the totals.
- Automated comparison of all 46 elevations with `corrected_links.csv`.

**Out** (belongs elsewhere)
- Site overview and pod view with mini elevations → S05 (the racks index here is a plain list)
- Panel view (panel codes become links to it) → S06
- Full link page with trunk details, port mapping and history; trace → S07 (the link summary here is the small side-panel version)
- Search, which lands on this page with `?highlight=` → S08
- The rack's QR code in the side panel and the QR label → S10
- "+ Add link", "Add panel" and any editing → S11, S14
- Export Excel / Export PDF / Print buttons → S13 (and S10 for the QR label)
- The phone rack page → S10 (this page is the desktop view; it must not break at narrow widths but is not designed for phones)

## Data and migrations

None. The slice reads the catalog only. Tests build DC01 and import the corrected list (S03 services); the development database already holds them.

## Steps

- [x] **1. Elevation data.** `apps/catalog/elevation.py`: build a rack's elevation in a fixed number of queries (rack, panels, positions with endpoints, live links touching the rack with their far ends): rows for every U from the top, panel rows with 4 positions each, far end, link, media, status (in use, spare, planned); condensed empty-U runs; rack facts; rack connections grouped by far rack and media. Files: `apps/catalog/elevation.py`. Done when: QA-03, QA-04, QA-05 and QA-10 pass at the data level. QA: S04-QA-03, S04-QA-04, S04-QA-05, S04-QA-10
- [x] **2. Racks index and navigation.** `/racks/` lists rooms in order (P01–P04, TR01–TR02) with their racks; "Racks" in the top navigation for viewers and administrators. Files: `apps/catalog/{views,urls}.py`, `templates/catalog/racks.html`, `templates/includes/nav.html`, `config/urls.py`. Done when: QA-01 passes. QA: S04-QA-01
- [x] **3. Elevation page.** `/racks/<id>/`: header, U rows to scale, panel rows and cards per WF-04, condensed empty U with the expand toggle (`?empty=all`), media legend; styles in `static/css/elevation.css` from the design tokens (fiber orange, copper green, spare dashed, planned dashed media colour, highlight blue ring, text on every state). Files: `templates/catalog/rack_elevation.html`, `templates/catalog/_position_card.html`, `static/css/elevation.css`. Done when: QA-02, QA-03 and QA-04 pass. QA: S04-QA-02, S04-QA-03, S04-QA-04
- [x] **4. Short and full labels.** Short labels by default; `?labels=full` shows full labels for the own position and far end; toggle links keep the other parameters. Files: templates, `apps/catalog/views.py`. Done when: QA-06 passes. QA: S04-QA-06
- [x] **5. Highlighting and far-end jumps.** `?highlight=` with short position labels: highlighted cards, the notice with count and Clear, and the fragment to the first one; unknown labels are ignored and reported; every far-end label links to `/racks/<far id>/?highlight=<far short label>#<far short label>`. Files: `apps/catalog/{views,elevation}.py`, templates. Done when: QA-07 and QA-08 pass. QA: S04-QA-07, S04-QA-08
- [x] **6. Link summary in the side panel.** `?link=L0298` shows the link's ID, both ends (full labels, each a jump), media, trunk type, status and source cell; a card's position area links to it; an unknown or unrelated link shows "Link not found on this rack". Files: views, `templates/catalog/_link_summary.html`. Done when: QA-09 passes. QA: S04-QA-09
- [x] **7. Rack facts and connections (FR-07).** Side panel with room and type, role, height, panels by media, positions used of total, and the connections table (far rack, fiber, copper) with totals; far racks link to their elevation. Files: templates, `apps/catalog/elevation.py`. Done when: QA-10 passes. QA: S04-QA-10
- [x] **8. All 46 elevations match the corrected list.** Test that builds DC01, imports `corrected_links.csv`, renders every rack page and compares every position card (its own label, far end and link ID, or spare) with the list; query count and response time per page measured. Files: `tests/slices/test_s04_elevation.py`. Done when: QA-11 and QA-12 pass. QA: S04-QA-11, S04-QA-12
- [x] **9. Visual check.** Compare P03-NT01, P03-IT07 and TR01-CR01 with WF-04 in the browser at 1280 px, using the development database, and check keyboard use. Done when: QA-13 and QA-14 pass when tried locally. QA: S04-QA-13, S04-QA-14

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s04_elevation.py` and run with `docker compose run --rm app pytest -k s04_qaNN`. "Loaded DC01" means `build_site DC01` plus a committed import of `data/corrected_links.csv` in the test database. Cards carry `data-position`, `data-far` and `data-link` attributes so tests read what the page shows.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S04-QA-01 | auto | Racks index | `pytest -k s04_qa01` | On loaded DC01, `/racks/` as `tech.viewer` returns 200 and lists P01–P04 with NT01, NT02, IT01–IT09 each and TR01, TR02 with CR01: 46 rack links, each to `/racks/<id>/`; the top bar has a "Racks" link for viewers and administrators; signed out, `/racks/` redirects to sign-in | FR-01 (reach any rack), until S05 |
| S04-QA-02 | auto | Elevation header and access | `pytest -k s04_qa02` | `/racks/<P03-NT01 id>/` as a viewer returns 200 with `DC01-P03-NT01`, "Network rack", "42U", "Standard network rack" and "front view"; an unknown ID returns 404; signed out redirects to sign-in with the rack URL kept | FR-02; WF-04 header |
| S04-QA-03 | auto | U scale and panel rows | `pytest -k s04_qa03` | P03-NT01 shows panel rows FPP42, FPP40, FPP38, FPP36, FPP34, FPP32, FPP30, CPP09, CPP08, CPP06, CPP05, CPP03, CPP02 from top to bottom, each with exactly 4 cards numbered 01–04 left to right; FPP30 shows "Fiber · 3/4" and FPP42 "Fiber · 4/4"; P03-IT07 shows FPP41 and CPP39 rows | FR-02; WF-04 notes 3 |
| S04-QA-04 | auto | Condensed empty U | `pytest -k s04_qa04` | P03-NT01 shows one line "U29–U10 · 20U empty" and single empty lines such as "U41 · empty"; with `?empty=all` every U from U42 to U1 has its own row (42 rows) | FR-02 (empty U condensed); WF-04 note 2 |
| S04-QA-05 | auto | Card states are not colour alone | `pytest -k s04_qa05` | On P03-NT01, FPP42-01 has class `card-fiber` and the text "MPO-24", CPP09-01 has `card-copper` and "UTP-6", FPP30-04 has `card-spare` and the text "Spare" and no link; after setting one link to planned, its card has `card-planned` and the text "Planned"; a decommissioned link does not appear and its positions show as spare | FR-02; design state encoding |
| S04-QA-06 | auto | Short and full labels | `pytest -k s04_qa06` | By default the FPP36-01 card on P03-NT01 shows far end "IT07 · FPP41-01" (same room) and FPP34-03 shows "TR01-CR01 · FPP11-01" (other room); with `?labels=full` they show `DC01-P03-IT07-FPP41-01` and `DC01-TR01-CR01-FPP11-01`, and the card's own label `DC01-P03-NT01-FPP36-01`; the toggle links keep `highlight` | Labeling convention (short in context); WF-04 note 2 |
| S04-QA-07 | auto | Highlight from the URL | `pytest -k s04_qa07` | `/racks/<P03-NT01>/?highlight=FPP36-01,FPP36-02` marks exactly those 2 cards `card-highlighted` with the text "Highlighted" and shows "2 positions highlighted" with a Clear link to the plain rack URL; `?highlight=FPP99-09` highlights nothing and shows "FPP99-09 is not on this rack" | WF-04 note 1; S08 landing |
| S04-QA-08 | auto | Far-end jumps (FR-03) | `pytest -k s04_qa08` | The FPP36-01 card's far-end link on P03-NT01 is `/racks/<P03-IT07 id>/?highlight=FPP41-01#FPP41-01`; following it highlights FPP41-01 on P03-IT07, whose far end links back to `/racks/<P03-NT01 id>/?highlight=FPP36-01#FPP36-01`; every far-end link on every rack points to the rack that holds that position | FR-03; WF-04 note 5 |
| S04-QA-09 | auto | Card opens its link | `pytest -k s04_qa09` | The FPP36-01 card on P03-NT01 links to `?link=L0298`; that page shows a side panel with "L0298", `DC01-P03-NT01-FPP36-01`, `DC01-P03-IT07-FPP41-01`, "Fiber", "MPO-24", "Active" and source cell from the list; `?link=L0001` on P03-NT01 shows "Link not found on this rack"; spare cards have no link | FR-03 ("clicking a card opens that link"); WF-04 note 3 |
| S04-QA-10 | auto | Rack facts and connections (FR-07) | `pytest -k s04_qa10` | P03-NT01 side panel: "P03 · Pod", "Network", "42U", "7 fiber · 6 copper", "51 of 52 used"; connections table has 18 far racks with IT01–IT09 2 fiber and 2 copper each, NT02 1 and 2, P01-NT01, P01-NT02, P02-NT01, P02-NT02, P04-NT01, P04-NT02 1 fiber and no copper, TR01-CR01 and TR02-CR01 1 and 2, totals 27 fiber, 24 copper, 51 trunks; TR01-CR01 shows "29 of 32 used" and 9 far racks | FR-07; WF-04 notes 7 |
| S04-QA-11 | auto | All 46 elevations match the corrected list | `pytest -k s04_qa11` | On loaded DC01, for each of the 46 racks the page's cards equal the list: every one of the 768 positions appears once, the 754 used positions show the far-end label and link ID from `corrected_links.csv` (both directions), the 14 others are spare | PRD acceptance "Elevations of all 46 racks match the corrected link list"; SLICES S04 "Done when" |
| S04-QA-12 | auto | Page speed | `pytest -k s04_qa12` | Rendering the P03-NT01 page uses at most 15 database queries, the same number for any rack (no per-card queries), and takes under 1 second in the test run | NFR Performance |
| S04-QA-13 | manual | Elevation matches WF-04 | 1. Sign in. 2. Racks → P03 → NT01. 3. Compare with WF-04. 4. Open `/racks/<P03-NT01>/?highlight=FPP36-01,FPP36-02`. 5. Click the far end of FPP36-01. | Panel rows at U scale with 4 cards each; fiber orange and copper green with media text; FPP30-04 dashed "Spare"; empty U condensed ("U29–U10 · 20U empty") and expandable; FPP36-01/02 with a blue ring and the notice; the jump opens P03-IT07 with FPP41-01 highlighted and in view; side panel facts and connections as WF-04 | WF-04 |
| S04-QA-14 | manual | Keyboard and narrow window | 1. On P03-NT01 use Tab only. 2. Narrow the window to 1024 px, then 768 px. | Every card link and far-end link is reachable with Tab and shows a blue focus ring; Enter opens the link summary or jumps; the toggles are reachable; at 1024 px the side panel moves below or beside without overlapping; at 768 px nothing overlaps and the page scrolls instead of clipping | Design (focus); NFR Devices |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1: The elevation is built in HTML and CSS (each U a fixed-height row, cards as elements), not as an SVG image. The PRD says elevations are "drawn as SVG"; HTML gives keyboard focus, real links and text that tests and screen readers can read, at the same U scale. The print and PDF form (S13) can still be drawn differently.
- A2: A card's click opens a small link summary in the side panel (`?link=`). The full link page with trunk details, port mapping and history is S07, which the summary will link to then.
- A3: Panel codes are plain text until the panel view exists (S06), which makes them links.
- A4: Highlights use short position labels in the URL (`?highlight=FPP36-01`), so search (S08) and people can write them; unknown labels are reported, not an error.
- A5: Short far-end labels show just the rack and position when the far rack is in the same room ("IT07 · FPP41-01"), and room and rack otherwise ("TR01-CR01 · FPP11-01"), as in WF-04.
- A6: Racks are addressed by their permanent database ID (`/racks/<id>/`), the same ID the QR codes will use (S02 A8, S10).
- A7: The page works without JavaScript: toggles and highlights are links with query parameters, and jumping uses the URL fragment.
- A8: The "Racks" index is a plain list by room; S05 replaces the entry point with the site overview and pod view, and may keep or retire this list.

## Open questions

- None that block this slice.

## Risks

- Too many queries on network racks (52 positions, 51 links) → elevation data built in a fixed number of queries; QA-12 fails if a query per card appears.
- The comparison test passes because it checks the same code that builds the page → it parses the rendered HTML and compares with the CSV file directly, not with the database.
- Colour carries meaning → every state also has text and a line style (QA-05).

## Approvals

- 2026-11-14: Abiy approved plan v1 and locked it.

## Amendments

None yet.

## Out-of-plan findings

- 2026-11-14 · A new stylesheet only reaches nginx after the app container restarts (collectstatic runs in the entrypoint). Not a defect; the ship smoke check rebuilds and restarts the stack. No change needed.

- 2026-11-14 · Test runs are intermittently 15–20× slower than usual (fixture setup 85 s instead of 5 s, in S03 and S04 tests alike): the full suite took 3 min once and 67 min another time on the same code. Building DC01 and importing 377 links runs the S02 database rules for every insert, and their plans depend on table statistics that change during a run. Affects shipped S02/S03 code and the test setup; not fixed here. Suggest a follow-up (for example ANALYZE after loading test data, and checking the rule queries' plans).

## Work log

- 2026-11-14 · started
- 2026-11-14 · step 1 · elevation data in a fixed number of queries: U rows, condensed empty runs, cards with far ends and states, rack facts, connections by far rack · apps/catalog/elevation.py
- 2026-11-14 · step 2 · /racks/ index by room (network racks first) and "Racks" in the top navigation · apps/catalog/{views,urls}.py, config/urls.py, templates/catalog/racks.html, templates/includes/nav.html
- 2026-11-14 · step 3 · elevation page per WF-04 with legend and styles from the design tokens · templates/catalog/rack_elevation.html, _position_card.html, static/css/elevation.css
- 2026-11-14 · step 4 · short/full label toggle (?labels=full) keeping the other parameters · apps/catalog/views.py
- 2026-11-14 · step 5 · ?highlight= with notice, Clear and unknown labels reported; far-end jumps with highlight and fragment · apps/catalog/views.py
- 2026-11-14 · step 6 · link summary in the side panel (?link=), "Link not found on this rack" otherwise · templates/catalog/_link_summary.html
- 2026-11-14 · step 7 · rack facts and connections table with totals · templates/catalog/rack_elevation.html
- 2026-11-14 · step 8 · tests for S04-QA-01 to QA-12; QA-11 compares all 768 positions of the 46 rendered pages with corrected_links.csv and reports differences compactly · tests/slices/test_s04_elevation.py
- 2026-11-14 · step 9 · browser check at 1280, 1024 and 768 px on the development database (P03-NT01 with FPP36-01/02 highlighted, jump to P03-IT07, link summary L0298, TR01-CR01 full labels, Tab focus): matches WF-04, no overlap or horizontal scroll
- 2026-11-14 · dry run: ruff check and format, manage.py check, makemigrations --check, S04 QA-01 to QA-12 and the full suite (91 passed) in Docker. G6 image build and the smoke check are left to ship-slice (no Dockerfile or requirements change)
- 2026-11-14 · ready
- 2026-11-14 · resumed after the failed QA run (S04-QA-12 at 22 s inside G5)
- 2026-11-14 · step 1 (fix) · live links are now selected by the rack's endpoint IDs (one table, no joins) instead of an OR over two join chains; reproduced locally: on bloated tables with zero-row statistics the old query took 137 ms, the new one under 1 ms · apps/catalog/elevation.py
- 2026-11-14 · dry run: ruff check and format clean; S04-QA-01 to QA-12 passed (12 in 9 min, with the slow database state: fixture setup about 87 s each, pages still under 1 s); full suite 91 passed in 3 min. G3, G4, G6 and smoke passed in the ship run on the same code apart from this query
- 2026-11-14 · ready

## QA record

### QA run 2026-11-14 (plan v1) · FAILED

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits |
| G1 | gate | pass | only S04 files changed; secrets check empty; unpushed: plan(S04): lock v1 |
| G2 | gate | pass | ruff check and format clean |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected |
| G5 | gate | fail | 90 passed, 1 failed (S04-QA-12) in 67 min; a first G5 attempt stalled and was interrupted |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed."; elevation.css served (200, 7524 bytes) |
| S04-QA-01 to QA-11 | auto | pass | dedicated run 12 passed in 55 s; also passed inside G5 |
| S04-QA-12 | auto | fail | inside G5: DC01-P03-NT01 page took 22.17 s (limit 1 s); passed in the dedicated run |
| S04-QA-13, QA-14 | manual | not run | automated checks did not all pass |

What failed: the rack page took 22 s when the database was in a slow state; QA-08 and QA-11 also took about 1,000 s each in that run (46 pages each). The page's link query joins Link to positions and panels twice with OR, and with poor table statistics PostgreSQL can choose a nested-loop plan for it. Fix within step 1: select the rack's live links by the endpoint IDs already loaded (one table, no joins), then re-run QA-12 and the full suite.

### QA run 2026-11-14 (plan v1) · PASSED

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits |
| G1 | gate | pass | only S04 files changed; secrets check empty; unpushed: plan(S04): lock v1 |
| G2 | gate | pass | ruff check and format clean (90 files) |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected |
| G5 | gate | pass | 91 passed in 22 min (fixture setup slow again, about 85 s per test; see out-of-plan findings) |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed."; elevation.css served (200, 7524 bytes) |
| S04-QA-01 to QA-12 | auto | pass | 12 passed in 9.5 min; QA-12 pages under 1 s with the slow database state; QA-11: all 768 positions on the 46 pages match corrected_links.csv |
| S04-QA-13 | manual | pass | confirmed by Abiy: P03-NT01 matches WF-04, highlight and jump to P03-IT07 |
| S04-QA-14 | manual | pass | confirmed by Abiy: keyboard, 1024 px and 768 px |

No waivers.
