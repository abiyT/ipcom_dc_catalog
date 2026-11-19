# S05 · Site overview and pod view

Status: shipped
Plan version: 1
Depends on: S04
Locked: 2026-11-18 by Abiy
Shipped: 2026-11-19 · tag slice/S05
Shipped: —

## Goal

After this slice, anyone signed in can open the DC01 site overview (WF-02) and see the site totals taken from the link list: 377 links (189 fiber, 188 copper), fiber positions 378 of 392 used, copper positions 376 of 376 used (no copper spare, said plainly), and the ports those trunks carry at each end. One card per room shows its fiber and copper use and its racks. A room's card opens its pod view (WF-03): every rack drawn as a mini elevation to U scale, a sortable list view with utilisation columns, and a summary of the links touching the room grouped as in the cabling standard.

## Sources

- SLICES.md: S05 entry and its "Done when" (the totals show 377 links, 378/392 fiber and 376/376 copper positions used). No go-live acceptance criterion is mapped to S05 alone.
- PRD: FR-01 (site overview: pods and telecom rooms with rack counts and fiber/copper utilisation per room; click through to any rack), FR-07 (links grouped by far rack and media; used here as a per-room summary), cabling standard (IT racks dual-homed to NT01/NT02 with 2 fiber + 2 copper each, NT01–NT02 partner links, NT mesh to other pods, NT links to the telecom rooms), NFR Performance (under 1 second).
- Wireframes: WF-02 Site overview, notes 1–4 (totals from the link list; copper has no spare, shown plainly; one card per room, rack chips open the elevation, card title opens the pod view; recent changes from the change log); WF-03 Pod view, notes 1–3 (mini elevations to U scale by default and a sortable list; a rack that differs from its template stands out; link-group summary).
- Design: `design-system-decisions.md` (fiber orange / copper green with media written; spare dashed; never colour alone; blue for links and focus).
- Data: `data/corrected_links.csv`: 377 links, 189 fiber and 188 copper; positions used per room: P01–P04 fiber 90/92 and copper 84/84 each, TR01 and TR02 fiber 9/12 and copper 20/20 each; ports carried at each end 189 × 12 = 2,268 LC duplex and 188 × 6 = 1,128 RJ45. Links touching P03: IT ↔ NT 36 fiber / 36 copper, NT ↔ NT (partner) 1 / 2, NT ↔ other pods 12 / 0, NT ↔ telecom rooms 4 / 8 (99 links). Links touching TR01: CR ↔ pods 8 / 16, CR ↔ other telecom room 1 / 4 (29 links).
- Builds on: S02 (Site, Room, Rack, Panel, TrunkPosition, Link, labels), S04 (rack elevation, racks index, `ROLE_NAME`, `rack_short_label`; S04 A8 said S05 adds the site overview and pod view as entry points), S06/S07/S08 (panel, link and search pages; top-bar search), S07 amendment v2 (DC01 loaded once per test run).

## Scope

**In**
- Site overview page (`/sites/DC01/`): title "DC01 · Site overview", "4 pods · 2 telecom rooms · 46 racks"; totals: active links with fiber/copper split (and planned links, if any, shown separately), fiber positions used of total with spare count, copper positions used of total with spare count ("0 spare" said plainly, with "No copper spare positions on site"), ports carried at each end (LC duplex and RJ45); one card per room (pods, then telecom rooms) with rack count, fiber and copper positions used of total (number and a bar with the number written), rack chips opening each elevation, and the card title opening the room's pod view.
- "Site" item in the top navigation for everyone, before "Racks".
- Pod view (`/rooms/<id>/`, any room, pods and telecom rooms alike): crumbs, title "DC01-P03 · Pod", summary "2 network racks · 9 IT racks · fiber 90/92 · copper 84/84 positions used"; two views of the same racks:
  - Mini elevations (default): each rack drawn to U scale (one row per U) with its panels at their U positions as 4 small position cells (used solid in media colour, spare dashed), rack code, role and "F 27/28 · C 24/24"; each mini links to its elevation; the rack last opened by this user is marked "Last viewed" (text and outline).
  - List (`?view=list`): table with rack, role, panels, fiber used/total, copper used/total and spare positions, sortable by rack, role, fiber use or copper use (`&sort=`).
- Links touching the room (FR-07 summary): link groups with fiber and copper counts and a total: within the room by rack roles (for example IT racks ↔ NT racks, NT racks ↔ NT racks) and to other rooms by the far room's type (pods, telecom rooms).
- Ways in: the racks index room headings link to the pod views.

**Out** (belongs elsewhere)
- Recent changes on the overview → S12 (shown once the change log exists)
- "Export site (Excel)" → S13
- "Add pod" and "Add rack" → S14
- "Print rack QR labels" → S10
- Utilisation report with per-panel figures, port states and exports → S09
- Making the site overview the page after sign-in (the home page stays as it is; S01 tests rely on it) → not planned

## Data and migrations

None. The slice reads the catalog only; the 377 imported links are unchanged.

## Steps

- [x] **1. Site and room figures.** `apps/catalog/overview.py`: in a fixed number of queries, the site totals (live and active links by media, positions used and total by media, ports carried at each end), per-room figures (racks, positions used and total by media) and per-rack figures (panels, positions used and spare by media). Files: `apps/catalog/overview.py`. Done when: the figures behind QA-02, QA-03 and QA-06 are right at the service level. QA: S05-QA-02, S05-QA-03, S05-QA-06
- [x] **2. Site overview page.** `/sites/<code>/` with the title line, totals (with "0 spare" said plainly), room cards with bars written as numbers, rack chips and pod-view links; "Site" in the navigation. Files: `apps/catalog/{views,urls}.py`, `templates/catalog/site.html`, `templates/includes/nav.html`, `static/css/overview.css`. Done when: QA-01, QA-02 and QA-03 pass. QA: S05-QA-01, S05-QA-02, S05-QA-03
- [x] **3. Pod view: header and mini elevations.** `/rooms/<id>/` with crumbs, title and summary, and every rack as a mini elevation to U scale with panels at their U positions and used/spare cells; links to each elevation. Files: `apps/catalog/{views,urls,overview}.py`, `templates/catalog/room.html`, `templates/catalog/_mini_rack.html`, `static/css/overview.css`. Done when: QA-04 and QA-05 pass. QA: S05-QA-04, S05-QA-05
- [x] **4. Pod view: list view.** `?view=list` table with utilisation columns and sorting (`&sort=rack|role|fiber|copper`), keeping the view toggle. Files: `templates/catalog/room.html`, `apps/catalog/views.py`. Done when: QA-06 passes. QA: S05-QA-06
- [x] **5. Links touching the room.** Link groups for a room (within the room by rack roles, to other rooms by room type) with fiber, copper and totals. Files: `apps/catalog/overview.py`, `templates/catalog/room.html`. Done when: QA-07 passes. QA: S05-QA-07
- [x] **6. Last viewed rack and ways in.** The rack elevation remembers the last rack this user opened (session); the pod view marks it "Last viewed"; racks index room headings link to the pod views. Files: `apps/catalog/views.py`, `templates/catalog/racks.html`, `templates/catalog/_mini_rack.html`. Done when: QA-08 passes. QA: S05-QA-08
- [x] **7. Speed.** Query count and response time for the overview and both pod views. Files: `tests/slices/test_s05_overview.py`. Done when: QA-09 passes. QA: S05-QA-09
- [x] **8. Visual check.** Compare `/sites/DC01/` with WF-02 and the P03 pod view (both views) with WF-03 in the browser at 1280 px on the development database; keyboard and 768 px. Done when: QA-10 and QA-11 pass when tried locally. QA: S05-QA-10, S05-QA-11

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s05_overview.py` and run with `docker compose run --rm app pytest -k s05_qaNN`, on loaded DC01 (built and imported once per run, S07 amendment v2). Totals carry `data-stat`; room cards carry `data-room`; mini racks and list rows carry `data-rack`; link groups carry `data-group`, `data-fiber` and `data-copper`.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S05-QA-01 | auto | Overview page, navigation and access | `pytest -k s05_qa01` | `/sites/DC01/` as `tech.viewer` returns 200 with "DC01 · Site overview" and "4 pods · 2 telecom rooms · 46 racks"; the top bar has a "Site" link to `/sites/DC01/` before "Racks" on every signed-in page; `/sites/DC99/` returns 404; signed out redirects to sign-in with the URL kept | FR-01; WF-02 |
| S05-QA-02 | auto | Site totals | `pytest -k s05_qa02` | Active links "377" with "189 fiber · 188 copper"; fiber positions "378 / 392" with "14 spare"; copper positions "376 / 376" with "0 spare" and "No copper spare positions on site"; ports at each end "2,268" LC duplex and "1,128" RJ45; after decommissioning L0298: 376 links, "188 fiber", fiber "376 / 392", "16 spare", "2,256"; after setting L0299 to planned: active links one fewer, "1 planned", fiber positions used unchanged | SLICES S05 "Done when"; WF-02 notes 1, 2 |
| S05-QA-03 | auto | Room cards | `pytest -k s05_qa03` | 6 cards in order P01, P02, P03, P04, TR01, TR02; each pod card "Pod", "11 racks", "Fiber positions 90 / 92", "Copper positions 84 / 84"; TR01 and TR02 "Telecom room", "1 rack", "9 / 12", "20 / 20"; the P03 card has 11 rack chips NT01, NT02, IT01–IT09, each linking to that rack's elevation; the card title links to `/rooms/<P03 id>/`; each bar's number is written next to it | FR-01; WF-02 note 3 |
| S05-QA-04 | auto | Pod view header and access | `pytest -k s05_qa04` | `/rooms/<P03 id>/` returns 200 with crumbs DC01 / P03 (DC01 linking to the overview), "DC01-P03 · Pod" and "2 network racks · 9 IT racks · fiber 90/92 · copper 84/84 positions used"; `/rooms/<TR01 id>/` shows "DC01-TR01 · Telecom room" and "1 cross-connect rack · fiber 9/12 · copper 20/20 positions used"; an unknown room ID returns 404 | FR-01; WF-03 |
| S05-QA-05 | auto | Mini elevations to U scale | `pytest -k s05_qa05` | The P03 pod view shows 11 mini racks in order NT01, NT02, IT01–IT09, each with 42 U rows; NT01 has panels at U42, U40, U38, U36, U34, U32, U30, U9, U8, U6, U5, U3, U2 with 4 cells each and "F 27/28 · C 24/24", its FPP30-04 cell marked spare (class `cell-spare`, text "spare" for screen readers); IT07 has panels at U41 and U39 and "F 4/4 · C 4/4"; each mini links to its rack's elevation | WF-03 notes 1, 2 |
| S05-QA-06 | auto | List view and sorting | `pytest -k s05_qa06` | `?view=list` shows 11 rows with rack, role, panels, fiber used/total, copper used/total and spare; NT01 row "Network", "13", "27 / 28", "24 / 24", "1"; IT07 row "IT", "2", "4 / 4", "4 / 4", "0"; default order NT01, NT02, IT01 … IT09; `&sort=fiber` puts NT01 and NT02 (least used) first; `&sort=rack` gives IT01 … IT09, NT01, NT02; the view toggle links keep the other parameter | WF-03 note 1 |
| S05-QA-07 | auto | Links touching the room | `pytest -k s05_qa07` | P03: "IT racks ↔ network racks" 36 fiber / 36 copper, "Network racks ↔ network racks" 1 / 2, "Network racks ↔ other pods" 12 / 0, "Network racks ↔ telecom rooms" 4 / 8, total 99 links; TR01: "Cross-connect racks ↔ pods" 8 / 16, "Cross-connect racks ↔ other telecom rooms" 1 / 4, total 29 links; a decommissioned link is not counted | FR-07; WF-03 note 3; PRD cabling standard |
| S05-QA-08 | auto | Last viewed and ways in | `pytest -k s05_qa08` | After the viewer opens the P03-IT07 elevation, the P03 pod view marks IT07 with class `rack-last-viewed` and the text "Last viewed", and no other rack; a different user's pod view marks nothing; on `/racks/` each room heading links to its pod view | WF-03 legend; S04 A8 |
| S05-QA-09 | auto | Speed | `pytest -k s05_qa09` | `/sites/DC01/`, `/rooms/<P03 id>/`, `/rooms/<P03 id>/?view=list&sort=fiber` and `/rooms/<TR01 id>/` each use at most 20 database queries and take under 1 second | NFR Performance |
| S05-QA-10 | manual | Site overview matches WF-02 | 1. Sign in. 2. Select "Site". 3. Compare with WF-02. 4. Open a rack chip, then go back and open the P03 card title. | Title line, four totals with "0 spare" and "No copper spare positions on site" plain to see, six room cards with bars and numbers, rack chips open the right elevation, the card title opens the pod view | WF-02 |
| S05-QA-11 | manual | Pod view matches WF-03; keyboard and narrow window | 1. On the P03 pod view compare the mini elevations and the link-group table with WF-03. 2. Switch to List and sort by fiber. 3. Open IT07, come back, and look for "Last viewed". 4. Use Tab only. 5. Narrow the window to 768 px. | Minis to U scale with panels at their U positions and FPP30-04 dashed on NT01 and NT02; list with sortable columns; IT07 marked "Last viewed"; every rack and control reachable with a blue focus ring; at 768 px minis wrap and nothing overlaps or scrolls sideways | WF-03; design (focus) |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1: The site overview lives at `/sites/<site code>/` (`/sites/DC01/`) and the pod view at `/rooms/<permanent room ID>/`, like racks and panels. The home page after sign-in stays as it is; "Site" in the navigation opens the overview.
- A2: "Active links" counts links with status active; planned links are shown next to it ("1 planned") and, like active ones, occupy positions. Decommissioned links are not counted anywhere.
- A3: "Ports at each end" are the ports the live trunks carry at one end (12 per fiber trunk, 6 per copper trunk), as in WF-02; port states (faulty, reserved) belong to the utilisation report (S09).
- A4: Link groups are named by rack roles within the room and by the far room's type outside it; this reproduces WF-03's groups for a pod and gives the equivalent groups for a telecom room.
- A5: "Last viewed" is per user and kept in the session (the last rack elevation opened); it is a convenience, not stored in the catalog.
- A6: Recent changes (WF-02 note 4) wait for the change log (S12); the overview has no placeholder for them.

## Open questions

- None that block this slice.

## Risks

- Per-rack queries on the pod view (11 racks × 13 panels) → figures built in a fixed number of queries; QA-09 limits queries.
- Totals drifting from the link list → QA-02 and QA-03 use values computed from `corrected_links.csv` and recheck after a decommission.
- Colour carrying meaning in the minis and bars → used/spare cells differ by fill and dashed outline with screen-reader text; bars always have their numbers written.

## Approvals

- 2026-11-18: Abiy approved plan v1 and locked it.

## Amendments

None yet.

## Out-of-plan findings

## Work log

- 2026-11-18 · started
- 2026-11-18 · steps 1–7 built with tests (S05-QA-01 to QA-09). Run 1: all 9 S05 points pass; 127/128 overall, the one failure being S00-QA-08 because the new `CATALOG_SITE` setting was not in `.env.example`.
- 2026-11-18 · supporting changes inside the plan's files: `CATALOG_SITE` setting (default DC01) in `config/settings.py`, exposed by `apps/core/context_processors.app_info` for the "Site" nav link; `CATALOG_SITE=DC01` added to `.env.example`; `thousands` template filter in `apps/catalog/templatetags/catalog_extras.py` (django.contrib.humanize is not installed).
- 2026-11-18 · step 8 browser check at 1280 px on the development database: overview figures match WF-02 (377 links 189/188, fiber 378/392 with 14 spare, copper 376/376 with "No copper spare positions on site", ports 2,268 · 1,128); P03 pod view matches WF-03 (2 network + 9 IT racks, fiber 90/92, copper 84/84, minis NT F 27/28 · C 24/24 and IT F 4/4 · C 4/4, link groups 36/36, 1/2, 12/0, 4/8 = 99); list view sorts by fiber; IT07 marked "Last viewed" after opening it, in both views. Fixes from the check: minis widened to 132 px so the figures stay on one line; site totals laid out 4 / 2 / 1 columns (above 1000 px / to 480 px / below) so "2,268 · 1,128" no longer breaks. At 768 px: no overlaps, no sideways scroll on either page; Tab reaches every mini with the blue focus ring.
- 2026-11-18 · run 2 (`pytest -k "s00_qa08 or s05_qa"`): 10 passed, including S00-QA-08 after the `.env.example` fix. Status set to ready.

## QA record

### QA run 2026-11-19 (plan v1) · PASSED

The run was done in two parts. Part 1 (`.git/s05-ship.cmd`) passed G0–G4, G6 and the S05 points, but its full test suite was interrupted at 09:22 (Ctrl+C) with 64 tests passed and none failed, so the smoke test did not run. Part 2 (`.git/s05-ship2.cmd`) ran G5 and the smoke test on the same unchanged change set.

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits (S08 is on GitHub) |
| G1 | gate | pass | only S05 files changed (same list in both parts); secrets check empty; unpushed: plan(S05): lock v1 |
| G2 | gate | pass | ruff check and format clean (102 files) |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected; no migrations in this slice |
| G5 | gate | pass | part 2: 128 passed in 2 min 41 s. Part 1 was interrupted after 64 passed in 13 min, the S03 import tests taking about 1.5 min each there against 3–5 s in part 2 |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed."; overview.css served (4,285 bytes) with the 4-column totals and 132 px minis |
| S05-QA-01 to QA-09 | auto | pass | 9 passed in 7.8 s |
| S05-QA-10 | manual | pass | checked by Claude in the browser at 1280 px on the restarted app with the collected CSS: "Site" in the navigation opens "DC01 · Site overview" with "4 pods · 2 telecom rooms · 46 racks"; four totals 377 (189 fiber · 188 copper), 378 / 392 with 14 spare, 376 / 376 with "0 spare" and "No copper spare positions on site", 2,268 · 1,128; six cards P01–P04, TR01, TR02 with bars and numbers as WF-02; rack chips open the right elevation (TR01 CR01, P02 NT01); the P03 card title opens the pod view |
| S05-QA-11 | manual | pass | checked by Claude in the browser: 11 minis NT01, NT02, IT01–IT09, each 42 U rows, FPP30-04 dashed on NT01 and NT02; link groups 36/36, 1/2, 12/—, 4/8 as WF-03; List sorted by fiber marks "Fiber used" as current; after opening IT07 the pod view marks it "Last viewed" in both views; Tab alone reaches skip link, navigation, search, crumbs, view toggle and all 11 racks, each with the 2 px blue focus ring; at 768 px the minis wrap to 3 rows with no overlap and no sideways scrolling on the overview, minis or list |

No waivers.
