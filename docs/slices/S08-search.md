# S08 · Search

Status: shipped
Plan version: 1
Depends on: S04
Locked: 2026-11-18 by Abiy
Shipped: 2026-11-18 · tag slice/S08

## Goal

After this slice, anyone signed in can type a full or partial label, link ID or cable ID into a search field at the top of every page and get results grouped by type: racks, panels, trunk positions, links and ports, each with a count that also works as a filter, as in WF-08. Every result opens the right place: a position opens its rack elevation with that position highlighted, as do far-end labels. "P03-IT07" returns 1 rack, 2 panels, 8 positions, 8 links and 72 ports, and any search loads in under 1 second. When nothing matches, the closest labels are offered (PostgreSQL trigram similarity). The trace page's "From" field gets suggestions and accepts partial labels, as S07 left for this slice.

## Sources

- SLICES.md: S08 entry and its "Done when" ("P03-IT07" returns 1 rack, 2 panels and 8 positions; any result loads in under 1 second). No go-live acceptance criterion is mapped to S08 alone; it supports PRD goal 2 ("anyone can find where a trunk position or port goes, from a search or by scanning the rack's QR code") and the success measure "time from QR scan or search to the far end of a link: under 30 seconds".
- PRD: FR-08 (find racks, panels, positions, ports, link IDs and cable IDs by full or partial label; a result opens the elevation with the item highlighted), FR-03 (far-end jump), Viewer role (search), Labeling convention, NFR Performance (any page under 1 second at up to 10 pods, about 1,000 links and 15,000 ports).
- Wireframes: WF-08 Search results, notes 1–3 (grouped by type with counts as filters; positions expanded, links and ports collapsed; far-end label jumps; "Open in elevation" highlights the row); WF-04 note 1 ("Opened from search … highlighted", banner on the elevation); WF-07 note 1 (trace "From" typed with suggestions or taken from search).
- Design: `design-system-decisions.md` (media written as text next to colour; JetBrains Mono for labels; blue for links and focus; controls 36 px on desktop).
- Data: `data/corrected_links.csv`, for example P03-IT07: FPP41-01 L0298 ↔ NT01 FPP36-01, FPP41-02 L0299, FPP41-03 L0335 ↔ NT02 FPP40-01, FPP41-04 L0336, CPP39-01 L0319 ↔ NT01 CPP05-01, CPP39-02 L0320, CPP39-03 L0355 ↔ NT02 CPP08-01, CPP39-04 L0356; 8 links touch P03-IT07 (4 copper); "IT07" racks in 4 pods with 32 links; "FPP41-01" exists on all 36 IT racks; "FPP36-01" on all 8 network racks.
- Builds on: S02 (labels, models), S04 (rack elevation with `?highlight=` and notice, `rack_short_label`), S06 (panel page with `?port=`), S07 (link page, trace page and its "From" field, `trace.parse`; S07 A2 left suggestions and partial labels to S08), S07 amendment v2 (DC01 loaded once per test run).

## Scope

**In**
- Search field in the top bar on every signed-in page ("Search label, link or cable ID"), a GET form to `/search/?q=`.
- Search page `/search/?q=…`: case-insensitive substring match on full labels of racks, panels, trunk positions and ports; links by link ID (`L0298`, also `l298`), cable ID, or either end's label; queries under 2 characters get a hint instead of results.
- Results grouped by type with counts: All, Racks, Panels, Positions, Links, Ports; each count is a filter (`&type=`); a media filter All / Fiber / Copper (`&media=`, applies to panels, positions, links and ports). Positions are listed expanded; links and ports start collapsed ("Show"); racks and panels are listed.
- Each group shows at most 50 rows with "Showing 50 of 768 — narrow the search or pick a type"; counts are always exact.
- Result rows as in WF-08: rack (label, role, room, height, fiber and copper positions used) with "Open elevation" (the rack's matching positions highlighted); panel (label, U, media, n of 4 in use) with "Open panel"; position (label with the query marked, media tag, far end as a jump, link ID to the link page, "Open in elevation"); link (ID, media, both ends) to the link page; port (label, status) to its panel with the port selected.
- No matches: "No matches for …" plus up to 10 closest rack, panel and position labels by PostgreSQL trigram similarity.
- Elevation opened from search: the S04 notice also says "Opened from search "P03-IT07"" with "Back to results".
- Trace "From" field: suggestions while typing (up to 10 position and port labels from `/search/suggest/?q=`); a partial label that matches exactly one position or port is traced; several matches show a list of up to 20 to trace from.

**Out** (belongs elsewhere)
- Search on the phone rack page and from a QR scan → S10
- Searching the change history → S12
- Searching users, templates or import batches → not planned
- Exporting search results → S13
- Search inside the site overview or pod view → S05

## Data and migrations

- `apps/catalog/migrations/0005_trigram.py`: enables the PostgreSQL `pg_trgm` extension (`TrigramExtension`). No model or field changes; labels stay computed, never stored. No effect on the 377 imported links.

## Steps

- [x] **1. Search service.** `apps/catalog/search.py`: normalise the query; build full labels in SQL (annotations over site, room, rack, panel, position, port) and match them case-insensitively as substrings; links by link ID, cable ID or end labels; media filter; exact counts per type and up to 50 rows per type in a fixed number of queries. Files: `apps/catalog/search.py`. Done when: QA-02 and QA-05 pass at the service level. QA: S08-QA-02, S08-QA-05
- [x] **2. Trigram closest matches.** Migration enabling `pg_trgm`; when nothing matches, up to 10 rack, panel and position labels ordered by trigram similarity above a threshold. Files: `apps/catalog/migrations/0005_trigram.py`, `apps/catalog/search.py`. Done when: QA-06 passes. QA: S08-QA-06
- [x] **3. Search page.** `/search/` with the query box, type tabs with counts, media filter, grouped results as WF-08 (positions expanded, links and ports collapsed with `<details>`), caps with "Showing 50 of …", hint for short queries. Files: `apps/catalog/{views,urls}.py`, `templates/catalog/search.html`, `static/css/search.css`. Done when: QA-01 (page part), QA-03 and QA-04 pass. QA: S08-QA-01, S08-QA-03, S08-QA-04
- [x] **4. Search field in the top bar.** A search form in the top bar of every signed-in page, keeping the query on the results page. Files: `templates/base.html` or `templates/includes/nav.html`, `static/css/base.css`. Done when: QA-01 passes. QA: S08-QA-01
- [x] **5. Opening results.** Rack results open the elevation with the rack's matching positions highlighted; position results and far ends open the elevation with that position highlighted; the elevation notice says "Opened from search" with "Back to results" when `search=` is given. Files: `apps/catalog/views.py` (rack view), `templates/catalog/rack_elevation.html`, `templates/catalog/search.html`. Done when: QA-07 passes. QA: S08-QA-07
- [x] **6. Trace "From" suggestions and partial labels.** `/search/suggest/?q=` returns up to 10 position and port labels as JSON; the "From" field gets a datalist filled as you type (small script, the field still works without it); the trace accepts a partial label with exactly one match and lists up to 20 matches otherwise. S07's QA-06 test expectation for a short label ("use a full label") changes to the match list, as S07 A2 planned. Files: `apps/catalog/{views,urls,trace}.py`, `templates/catalog/trace.html`, `static/js/trace.js`, `tests/slices/test_s07_link_trace.py`. Done when: QA-08 passes and S07's tests pass. QA: S08-QA-08
- [x] **7. Speed.** Query count and response time for the heaviest searches. Files: `tests/slices/test_s08_search.py`. Done when: QA-09 passes. QA: S08-QA-09
- [x] **8. Visual check.** Compare `/search/?q=P03-IT07` with WF-08 in the browser at 1280 px on the development database, open each kind of result, try the top-bar field and the trace suggestions with the keyboard. Done when: QA-10 and QA-11 pass when tried locally. QA: S08-QA-10, S08-QA-11

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s08_search.py` and run with `docker compose run --rm app pytest -k s08_qaNN`, on loaded DC01 (built and imported once per run, S07 amendment v2). Result rows carry `data-type` and `data-label`; group tabs carry `data-type` and `data-count`.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S08-QA-01 | auto | Search field, page and access | `pytest -k s08_qa01` | The home page, a rack page and a panel page as `tech.viewer` each have a top-bar form with action `/search/` and a field named `q` labelled "Search label, link or cable ID"; `/search/?q=P03-IT07` returns 200 and the field keeps "P03-IT07"; `/search/` shows a hint and no results; `/search/?q=P` says "Type at least 2 characters"; signed out, `/search/?q=P03-IT07` redirects to sign-in with the query kept in `next` | FR-08; WF-08 header |
| S08-QA-02 | auto | "P03-IT07" counts | `pytest -k s08_qa02` | `/search/?q=P03-IT07` shows tabs All 91, Racks 1, Panels 2, Positions 8, Links 8, Ports 72; `p03-it07` gives the same counts | SLICES S08 "Done when"; WF-08 |
| S08-QA-03 | auto | Result rows | `pytest -k s08_qa03` | For "P03-IT07": the rack row `DC01-P03-IT07` says "IT rack", "P03", "42U" and "Fiber 4/4 · Copper 4/4"; panel rows `DC01-P03-IT07-FPP41` ("U41 · Fiber · 4/4 in use") and `DC01-P03-IT07-CPP39` with "Open panel" to their panel pages; 8 position rows FPP41-01 … CPP39-04 in elevation order with media "MPO-24" or "UTP-6", far ends "NT01 · FPP36-01", "NT01 · FPP36-02", "NT02 · FPP40-01", "NT02 · FPP40-02", "NT01 · CPP05-01", "NT01 · CPP05-02", "NT02 · CPP08-01", "NT02 · CPP08-02" and links L0298, L0299, L0335, L0336, L0319, L0320, L0355, L0356 (each to `/links/<ID>/`); the matched text "P03-IT07" is marked in each position label | WF-08 notes 2, 3 |
| S08-QA-04 | auto | Type and media filters, collapsed groups | `pytest -k s08_qa04` | `&type=positions` lists only the 8 positions (tabs keep their counts); `&media=copper` gives Racks 1, Panels 1, Positions 4, Links 4, Ports 24, All 34; on the plain page the positions group is open and the links and ports groups are `<details>` elements that start closed | WF-08 note 1, 2 |
| S08-QA-05 | auto | Other queries | `pytest -k s08_qa05` | "L0298" and "l298" give 1 link (L0298) and nothing else; "IT07" gives Racks 4 and Links 32; "FPP41-01" gives Positions 36; "P03-IT07-FPP41-01" gives Positions 1, Ports 12 and Links 1; after setting L0298's cable ID to "TRK-0298", "trk-0298" gives Links 1; "DC01" gives Racks 46, Panels 192, Positions 768, Links 377, Ports 6,960, lists at most 50 rows per group and says "Showing 50 of 768" for positions | FR-08 (link IDs, cable IDs, partial labels) |
| S08-QA-06 | auto | No matches and closest labels | `pytest -k s08_qa06` | "P03-IT7" says "No matches for P03-IT7" and lists closest labels including `DC01-P03-IT07` (at most 10, by trigram similarity, each linking to its page); "ZZZ-999" says "No matches for ZZZ-999" with no closest labels | SLICES S08 (PostgreSQL trigram) |
| S08-QA-07 | auto | Opening results | `pytest -k s08_qa07` | The position row FPP41-01's "Open in elevation" links to `/racks/<P03-IT07 id>/?highlight=FPP41-01&search=P03-IT07#FPP41-01`; its far end links to `/racks/<P03-NT01 id>/?highlight=FPP36-01#FPP36-01`; the rack row's "Open elevation" highlights all 8 matching positions; that elevation shows "Opened from search "P03-IT07"" with "Back to results" to `/search/?q=P03-IT07`; a port row for FPP41-01-P01 links to `/panels/<FPP41 id>/?port=FPP41-01-P01#FPP41-01-P01` | FR-08 ("opens the elevation with the item highlighted"); WF-04 note 1 |
| S08-QA-08 | auto | Trace suggestions and partial labels | `pytest -k s08_qa08` | `/search/suggest/?q=P03-IT07-FPP41` returns JSON with at most 10 labels, starting with `DC01-P03-IT07-FPP41-01` … `-04`; the trace "From" field has a datalist; `/trace/?from=P03-IT07-FPP41-01` traces `DC01-P03-IT07-FPP41-01` to `DC01-P03-NT01-FPP36-01` and says "Matched DC01-P03-IT07-FPP41-01"; `/trace/?from=FPP36-01` says "8 matches for FPP36-01" and lists 8 positions, each linking to its trace; `/trace/?from=ZZZ-999` says "No trunk position or port matches ZZZ-999"; full labels still trace exactly as in S07 | WF-07 note 1; S07 A2 |
| S08-QA-09 | auto | Speed | `pytest -k s08_qa09` | `/search/?q=P03-IT07`, `/search/?q=DC01`, `/search/?q=DC01&type=ports`, `/search/?q=L0298` and `/search/?q=P03-IT7` each use at most 20 database queries and take under 1 second | SLICES S08 "Done when"; NFR Performance |
| S08-QA-10 | manual | Results match WF-08 | 1. Sign in. 2. Type P03-IT07 in the top-bar field and press Enter. 3. Compare with WF-08. 4. Try the type tabs and media filter, open "Links" and "Ports". 5. Open the rack, a panel, a position ("Open in elevation"), a far end and a link. | Tabs with counts 91 / 1 / 2 / 8 / 8 / 72; rack, panel and 8 position rows as WF-08 with the query marked in each label; links and ports collapsed until opened; every result opens the right page, the elevation with the right positions highlighted and "Back to results" | WF-08 |
| S08-QA-11 | manual | Keyboard, suggestions and narrow window | 1. Use Tab to reach the top-bar search field, type IT07, press Enter, and Tab through results. 2. On the trace page type P03-IT07-FPP4 slowly in "From", choose a suggestion and press Enter. 3. Narrow the window to 768 px on the results page. | The field and every result link are reachable with a blue focus ring; suggestions appear and fill the field; the trace runs; at 768 px groups stack without overlap or sideways scrolling | Design (focus); NFR Devices |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1: Matching is a case-insensitive substring match on the full computed label (so short labels such as "FPP41-01" and partial ones such as "P03-IT07" match), computed in SQL at query time. Labels are not stored for search (PRD: labels are generated, never typed or stored); at 15,000 ports this stays well under 1 second.
- A2: Trigram similarity is used for "closest labels" when nothing matches, over racks, panels and positions. Ports and links are left out of the suggestions to keep them short.
- A3: The media filter applies to panels, positions, links and ports; racks hold both media and are always shown.
- A4: Each group lists at most 50 rows; counts are exact. Narrowing by type or a longer query shows the rest.
- A5: A link matches by its link ID (`L0298`, `l298`, `298` with an L), its cable ID, or either end's label.
- A6: Trace suggestions and partial labels use the same search service; a partial label is traced only when exactly one position or port matches it.

## Open questions

- None that block this slice.

## Risks

- Substring search over joined labels getting slow → counts and lists run in a fixed number of queries with limits; QA-09 checks the heaviest queries (all of DC01, all ports).
- `pg_trgm` not available on the server → it ships with the official PostgreSQL image (contrib); the migration fails loudly at deploy if it is missing.
- Changing S07's short-label behaviour → planned in S07 A2; S07's QA-06 test is updated in step 6 and stays in the regression suite.

## Approvals

- 2026-11-18: Abiy approved plan v1 and locked it.

## Amendments

None yet.

## Out-of-plan findings

## Work log

- 2026-11-18 · started
- 2026-11-18 · step 1 · search service: full labels built in SQL (Concat over site, room, rack, panel, position, port), case-insensitive substring match; links by link ID, cable ID or end labels; media filter; exact counts and up to 50 rows per type in a fixed number of queries · apps/catalog/search.py
- 2026-11-18 · step 2 · migration enabling pg_trgm; closest rack, panel and position labels by trigram similarity (≥ 0.3, top 10) when nothing matches · apps/catalog/migrations/0005_trigram.py, apps/catalog/search.py
- 2026-11-18 · step 3 · /search/ with type tabs and counts, media filter, rack/panel/position rows with the query marked, links and ports in collapsed <details>, "Showing 50 of …", hints for empty and short queries · apps/catalog/{views,urls}.py, templates/catalog/search.html, static/css/search.css
- 2026-11-18 · step 4 · search field in the top bar of every signed-in page; "Racks" no longer marked current on the search page · templates/base.html, templates/includes/search_form.html, templates/includes/nav.html, static/css/base.css
- 2026-11-18 · step 5 · results open the elevation with matching positions highlighted; "Opened from search … Back to results" banner on the elevation (search= parameter) · apps/catalog/views.py, templates/catalog/rack_elevation.html
- 2026-11-18 · step 6 · /search/suggest/ JSON (positions, then ports, up to 10); datalist on the trace "From" field filled by trace.js; partial labels traced when exactly one position matches, a list of up to 20 otherwise, "No trunk position or port matches …" for none (NotFullLabel in trace.py). S07 QA-06's short-label expectation updated to the match list, as S07 A2 planned · apps/catalog/{views,urls,trace,search}.py, templates/catalog/trace.html, static/js/trace.js, tests/slices/test_s07_link_trace.py
- 2026-11-18 · step 7 · tests S08-QA-01 to QA-09 · tests/slices/test_s08_search.py. First run: QA-04 counted the account menu <details> in the top bar as a result group; the test now looks only at groups with data-group (a test fix, the page was right)
- 2026-11-18 · step 8 · browser check on the development database: keyboard to the top-bar field, "P03-IT07" gives 91 / 1 / 2 / 8 / 8 / 72 as WF-08 with the query marked; Links group expands; the rack result opens IT07 with 8 positions highlighted, the banner and "Back to results"; trace "From" suggestions fill as you type (4 positions, then ports); Enter on a partial label lists its 4 matches; 768 px: no sideways scrolling, no overlap of visible rows. Fixed the top-bar "Search" button wrapping (no-wrap). The browser's own suggestion dropdown cannot be opened in the automated browser; choosing a suggestion with the keyboard is left to manual QA-11. search.css, the top-bar styles and the new trace.js were loaded by hand; they reach nginx when the app restarts (ship run)
- 2026-11-18 · dry run: trigram migration applied to the development database; ruff check and format, manage.py check, makemigrations --check, S08 + S07 points and the full suite (118 passed plus QA-04, fixed and re-run: S08 9 passed)
- 2026-11-18 · ready

## QA record

### QA run 2026-11-18 (plan v1) · PASSED

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits (S07 is on GitHub) |
| G1 | gate | pass | only S08 files changed; secrets check empty; unpushed: plan(S08): lock v1 |
| G2 | gate | pass | ruff check and format clean (98 files) |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected; 0005_trigram applied |
| G5 | gate | pass | 119 passed in 27 min 31 s (slower than the 3–7 min of earlier runs; noted, not investigated) |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed."; search.css served, base.css has the top-bar search styles, trace.js has the suggestions |
| S08-QA-01 to QA-09 | auto | pass | 9 passed in 22 s |
| S08-QA-10 | manual | pass | checked by Claude in the browser at Abiy's request: top-bar search "P03-IT07" gives All 91, Racks 1, Panels 2, Positions 8, Links 8, Ports 72 as WF-08 with the query marked; Positions tab lists only 8 positions; Copper gives 34 / 1 / 1 / 4 / 4 / 24; Links (8) and Ports (50 of 72, "Showing 50 of 72") open on click; rack, panel, position, far end and link open the right pages, the elevation with the right positions highlighted, "Opened from search" and a working "Back to results" |
| S08-QA-11 | manual | pass | checked by Claude in the browser at Abiy's request: Tab reaches the top-bar field, type tabs, media filter and result links with the blue focus ring; "IT07" gives 364 results; trace "From" suggestions fill as you type (4 positions, then ports) and a chosen suggestion traces (FPP41-02 → L0299 → NT01 FPP36-02); 768 px: no sideways scrolling, no overlap of visible elements with all groups open. Limitation: the browser's own suggestion dropdown cannot be opened in the automated browser, so the suggestion was put in the field directly instead of picked with the arrow keys |

No waivers.
