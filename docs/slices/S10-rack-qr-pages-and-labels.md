# S10 · Rack QR pages and labels

Status: locked
Plan version: 1
Depends on: S06, S07
Locked: 2026-11-19 by Abiy
Shipped: —

## Goal

After this slice, every one of the 46 racks has a QR code that encodes the rack's permanent address. Scanning it on a phone opens a phone rack page, after sign-in if needed. The page lists the rack's panels top to bottom with their positions and far ends. Any position, with its far end, link and ports, is two taps away. Rack QR labels download as a PDF sheet for a room, the whole site or selected racks, ready to print and fix to the rack doors.

## Sources

- SLICES.md: S10 entry and its "Done when" (scanning a printed label on a phone opens that rack after sign-in; manual QA on a real phone).
- PRD: FR-10 (one QR per rack, 46 in total; the phone rack page lists panels top to bottom with positions and far ends; any panel, position or port in two taps; panels have no QR of their own), FR-11 (label sheets per room, whole site or selected racks; each QR encodes the rack's permanent ID so it survives a rename). Also:
  - go-live acceptance: "Scanning a rack's QR code on a phone opens that rack's page after sign-in, and any panel in it is one tap away";
  - success measure: QR scan or search to the far end in under 30 seconds;
  - NFR Devices: QR rack pages usable on a 360 px wide phone;
  - NFR Performance: under 1 second;
  - the viewer role may scan QR codes;
  - labeling convention: printed labels use full labels.
- Wireframes:
  - WF-16 QR rack page (phone), notes 1–4:
    1. One QR per rack; the page lists panels as they sit, each with 4 positions and far ends; large text, 48 px touch targets, works at 360 px.
    2. Scanning while signed out goes to sign-in, then straight back to the rack.
    3. Network racks fold panels into rows; "Jump to U or panel" and a media filter.
    4. Position page: far end, link and 12 ports.
  - WF-17 Rack QR label sheet (print), notes 1, 2 and 4:
    1. 46 labels; print by room, site or selected racks.
    2. Label stock still to be chosen; the 2 × 6 grid is a placeholder; labels scan from arm's length.
    4. Each QR encodes a permanent rack URL by ID; Print theme, white paper.
- Design: `design-system-decisions.md`.
  - QR codes: one per rack, on the front door.
  - Print theme tokens.
  - QR pages: body 16 px, touch controls 48 px.
  - Never colour alone: spare dashed, faulty red with ×, reserved purple hatch, media written.
  - JetBrains Mono for generated labels on screen.
- Data: `data/corrected_links.csv`.
  - DC01-P03-IT07: U41 FPP41 01 → NT01 FPP36-01 (L0298), 02 → NT01 FPP36-02 (L0299), 03 → NT02 FPP40-01 (L0335), 04 → NT02 FPP40-02 (L0336); U39 CPP39 01 → NT01 CPP05-01 (L0319), 02 → NT01 CPP05-02 (L0320), 03 → NT02 CPP08-01 (L0355), 04 → NT02 CPP08-02 (L0356).
  - DC01-P03-NT01: 13 panels, 51 of 52 positions in use; FPP36 01–04 → IT07 FPP41-01 (L0298), IT07 FPP41-02 (L0299), IT08 FPP41-01 (L0300), IT08 FPP41-02 (L0301); FPP30-04 spare.
  - Racks: 46 in all (11 per pod, 1 CR01 per telecom room). TR01-CR01 has 8 panels (3 fiber, 5 copper) and 29 links.
- Builds on:
  - S01: sign-in that keeps the deep link (`next`).
  - S02: models, labels, permanent IDs.
  - S04: `rack_elevation` with cards, far ends and `rack_short_label`; rack elevation page.
  - S05: site overview and pod view, which get "Print rack QR labels".
  - S06: `panel_page` with blocks, port cells and port states. S06 A7: the phone panel and position view from the rack QR code is S10.
  - S07: link page and trace (`trace_url`).
  - S09: built-in XLSX writer, which is the pattern for the PDF writer.
  - S07 amendment v2: DC01 loaded once per test run.

## Scope

**In**
- **QR payload:** each rack's QR encodes `<CATALOG_PUBLIC_URL>/r/<rack permanent ID>/`, for example `https://dccatalog.example/r/31/`.
  - The ID is the rack's database key, which never changes, so a renamed rack's QR keeps working (FR-11).
  - New setting `CATALOG_PUBLIC_URL`, the address phones use to reach the server. When it is empty, the address of the current request is used, and the label page warns that it must be set before labels are printed for the racks.
  - QR codes are generated with segno (error level M, quiet zone 4 modules), never stored.
- **Phone rack page `/r/<id>/`** (WF-16), for every signed-in user:
  - **Header:** crumbs "DC01 / P03", the full rack label, and a summary such as "IT rack · 2 panels · 8 of 8 positions in use".
  - **Media filter:** All · Fiber · Copper.
  - **Panels top to bottom.** Each panel shows its U and code, with the media written ("Fiber · MPO-24"), and its 4 positions.
  - **Position rows** show the number, the far end in short form (rack code within the room, room-rack outside it, for example "NT01 · FPP36-01" or "TR01-CR01 · FPP10-02") and the link ID, or "Spare". Each row is a 48 px tap target that opens the position page.
  - **Folding:** racks with more than 4 panels (network racks) fold each panel into a row with "4/4" in use, opened with a tap (`<details>`, no script needed). "Jump to U or panel" opens and scrolls to a chosen panel, and also works without script (`?open=FPP36`).
  - A link to the full rack elevation.
  - Body text 16 px; usable at 360 px wide.
- **Phone position page `/r/<id>/<position>/`** (for example `/r/31/FPP41-01/`):
  - crumbs back to the rack;
  - the position with its media and trunk type;
  - far end (full label) and link ID with status, linking to the link page;
  - the 12 fiber or 6 copper ports with their status, faulty with × and reserved hatched, each written as text;
  - "Trace" (S07).
  - A spare position says "Spare · No link on this position" and shows its free ports.
- **Sign-in deep link:** scanning while signed out goes to sign-in, which says "Sign in to open rack DC01-P03-IT07", then straight back to the phone page (WF-16 note 2).
- **Label sheet page `/qr/labels/`** (WF-17), for every signed-in user:
  - **Scope:** Room (choose a room), Site, or Selected racks (tick racks, grouped by room).
  - **Options:** include logo; start at label position 1–12, to reuse a part-used sheet.
  - **Preview:** a print preview in the Print theme.
  - **Each label:** the QR code, the logo slot, the full rack label in mono, role and room ("Network rack · Pod 3", "Cross-connect rack · Telecom room 1"), panels ("13 panels · 7 fiber, 6 copper") and "Scan to open this rack".
- **Label PDF `/qr/labels.pdf`** with the same parameters:
  - A4 portrait, 2 × 6 labels per sheet (placeholder stock, WF-17 note 2), as many sheets as needed.
  - QR drawn as vector squares, at least 35 mm wide; each label also carries a clickable link to its rack URL.
  - Built-in fonts; file name `DC01-rack-qr-labels-<scope>-<YYYY-MM-DD>.pdf`.
- **Built-in PDF writer** `apps/core/pdf.py` (standard library only): A4 pages, filled rectangles, lines, text in the standard Helvetica and Courier fonts, URI link areas, compressed content. S13 can reuse it.
- **Ways in:**
  - "Print rack QR labels" on the site overview (site scope) and on each pod view (room scope);
  - "Print QR label" on the rack elevation (selected: this rack);
  - "Phone view" on the rack elevation (opens `/r/<id>/`).

**Out** (belongs elsewhere)
- "Edit" and "Set port status" on the phone position page (WF-16 note 4) → S11
- Cable labels on the same print page (WF-17 note 3, FR-14) → S16
- QR codes on panels → not planned (panels have no QR of their own, FR-10)
- Choosing the final label stock and printer settings → client decision; the 2 × 6 A4 grid is a placeholder in one place in the code
- The official Awash Bank logo artwork → client to supply; the logo slot prints the "Awash Bank" wordmark text until then
- Rack elevation and other PDFs → S13
- Add rack (which also gets a QR code automatically, as all racks do) → S14

## Data and migrations

None. The QR payload is computed from the rack's permanent ID, and nothing is stored. The 377 imported links are unchanged.

New dependency: `segno==1.6.6` in `requirements.txt`. It is pure Python with no dependencies of its own (QR encoder, ISO/IEC 18004). New setting `CATALOG_PUBLIC_URL`, added to `.env.example` with an empty default.

## Steps

- [ ] **1. QR payload and codes.**
  - `CATALOG_PUBLIC_URL` setting (empty default), exposed where needed, and added to `.env.example`.
  - `segno==1.6.6` pinned in `requirements.txt`.
  - `apps/catalog/qr.py`:
    - the rack's QR URL from the setting or the request;
    - the QR matrix (error level M, quiet zone 4);
    - an inline SVG for screens;
    - the dark-module runs for the PDF.

  Files: `config/settings.py`, `.env.example`, `requirements.txt`, `apps/catalog/qr.py`. Done when: QA-01 and QA-02 pass. QA: S10-QA-01, S10-QA-02
- [ ] **2. Phone rack page.** `/r/<id>/` with:
  - crumbs, full label, the role · panels · positions-in-use summary;
  - the media filter;
  - panels top to bottom with media written, and the 4 position rows with far end short form and link ID, or Spare;
  - each row a 48 px link to the position page;
  - a link to the full elevation.

  Builds on `rack_elevation`. Files: `apps/catalog/{views,urls}.py`, `apps/catalog/phone.py`, `templates/catalog/phone_rack.html`, `templates/phone_base.html` (or the base template with a phone class), `static/css/phone.css`. Done when: QA-03 and QA-05 pass. QA: S10-QA-03, S10-QA-05
- [ ] **3. Folding and jump on network racks.**
  - Racks with more than 4 panels fold every panel into a `<details>` row with "n/4" in use.
  - `?open=<panel code>` opens that panel.
  - The "Jump to U or panel" control lists every panel ("U36 · FPP36"). It submits `?open=` without script, and with `static/js/phone-rack.js` opens and scrolls in place.

  Files: `templates/catalog/phone_rack.html`, `static/js/phone-rack.js`, `static/css/phone.css`. Done when: QA-04 passes. QA: S10-QA-04
- [ ] **4. Phone position page.** `/r/<id>/<position short label>/` built on `panel_page`:
  - the position, media and trunk type;
  - far end and link with status;
  - ports with status (faulty ×, reserved hatch, written as text);
  - Trace;
  - the Spare state;
  - 404 for a position not in the rack.

  Files: `apps/catalog/{views,urls,phone}.py`, `templates/catalog/phone_position.html`, `static/css/phone.css`. Done when: QA-06 passes. QA: S10-QA-06
- [ ] **5. Sign-in deep link.** When `next` is a phone rack or position page, the sign-in page names the rack ("Sign in to open rack DC01-P03-IT07"). After sign-in the user lands on that page. The sign-in page is usable at 360 px. Files: `apps/accounts/views.py` (sign-in context), `templates/accounts/sign_in.html`. Done when: QA-07 passes. QA: S10-QA-07
- [ ] **6. Built-in PDF writer.** `apps/core/pdf.py`: documents with A4 pages, filled rectangles, lines, text in the standard fonts (Helvetica, Helvetica-Bold, Courier, Courier-Bold, WinAnsi encoding), URI link annotations, Flate-compressed content streams and a valid cross-reference table. Supporting unit tests read the file back (header, page count, page size, text, links). Files: `apps/core/pdf.py`, `tests/slices/test_s10_qr.py`. Done when: the PDF parts of QA-10 pass at unit level. QA: S10-QA-10
- [ ] **7. Label sheet page.**
  - `/qr/labels/` with scope (Room with a room choice, Site, Selected racks with racks to tick by room), include logo, and start at position.
  - A Print-theme preview of the sheets with each label's QR (inline SVG) and text.
  - A warning when `CATALOG_PUBLIC_URL` is not set.
  - Defaults: Room scope, first room, logo on, start 1.

  Files: `apps/catalog/{views,urls}.py`, `apps/catalog/labels_sheet.py`, `templates/catalog/qr_labels.html`, `static/css/qr-labels.css`. Done when: QA-08 passes. QA: S10-QA-08
- [ ] **8. Label PDF.** `/qr/labels.pdf` with the same parameters:
  - A4, 2 × 6 grid (layout constants in one place), starting at the chosen position, as many pages as needed;
  - each label's QR as vector squares at least 35 mm wide, a URI link area, the logo slot (when chosen) and the label text in the Print theme colours;
  - file name with scope and date.

  Files: `apps/catalog/labels_sheet.py`, `apps/catalog/views.py`. Done when: QA-09 and QA-10 pass. QA: S10-QA-09, S10-QA-10
- [ ] **9. Ways in.**
  - "Print rack QR labels" on the site overview (`?scope=site`) and the pod view (`?scope=room&room=<id>`).
  - "Print QR label" (`?scope=selected&rack=<id>`) and "Phone view" (`/r/<id>/`) on the rack elevation.

  Files: `templates/catalog/{site,room,rack_elevation}.html`. Done when: QA-11 passes. QA: S10-QA-11
- [ ] **10. Speed.** Query count and response time for the phone pages, the label page and the site label PDF. Files: `tests/slices/test_s10_qr.py`. Done when: QA-12 passes. QA: S10-QA-12
- [ ] **11. Visual, print and phone checks.**
  - Compare the phone rack and position pages with WF-16 at 360 px, and the label page with WF-17 at 1280 px, in the browser on the development database.
  - Print the P03 sheet.
  - Scan a label with a real phone, with `CATALOG_PUBLIC_URL` set to the PC's network address.

  Done when: QA-13 to QA-15 pass when tried locally. QA: S10-QA-13, S10-QA-14, S10-QA-15

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s10_qr.py` and run with `docker compose run --rm app pytest -k s10_qaNN`, on loaded DC01 (built and imported once per run, S07 amendment v2).

The rendered pages carry these attributes for the tests:
- phone page panels: `data-panel` (short code) with `data-open`;
- position rows: `data-position` (short label), `data-far` and `data-link`;
- ports: `data-port`, with the status in `data-status`;
- labels in the sheet preview: `data-label` (full rack label) and `data-qr` (the encoded URL).

Changes made inside a test (rename, port status) are rolled back after it.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S10-QA-01 | auto | QR payload by permanent ID | `pytest -k s10_qa01` | With `CATALOG_PUBLIC_URL=https://dccatalog.example` (with or without a trailing slash), all 46 racks get a distinct URL `https://dccatalog.example/r/<rack id>/`. After renaming DC01-P03-IT07 to IT10 inside the test, its URL is unchanged and its printed label text becomes DC01-P03-IT10. With the setting empty, the URL uses the request's own address (`http://testserver/r/<id>/`). | FR-11; WF-17 note 4 |
| S10-QA-02 | auto | QR code content | `pytest -k s10_qa02` | The code for IT07's URL is a full QR code (not Micro), error level M, quiet zone 4; segno decodes nothing, so the test compares matrices. The PDF module runs cover exactly the dark modules of `segno.make_qr(url, error="m").matrix`, with no gaps or extras. The inline SVG has the same module count and a `<title>` with the rack label. | FR-10, FR-11 |
| S10-QA-03 | auto | Phone rack page for an IT rack | `pytest -k s10_qa03` | `/r/<IT07 id>/` as `tech.viewer` returns 200 with crumbs "DC01 / P03", "DC01-P03-IT07", "IT rack · 2 panels · 8 of 8 positions in use". Panels in order: U41 FPP41 "Fiber · MPO-24", then U39 CPP39 "Copper · UTP-6", both open. 8 rows: FPP41-01 "NT01 · FPP36-01" L0298, -02 "NT01 · FPP36-02" L0299, -03 "NT02 · FPP40-01" L0335, -04 "NT02 · FPP40-02" L0336; CPP39-01 "NT01 · CPP05-01" L0319, -02 L0320, -03 "NT02 · CPP08-01" L0355, -04 L0356. Each row links to `/r/<id>/<position>/`, and the page links to the full elevation `/racks/<id>/`. An unknown rack ID returns 404. | FR-10; WF-16 note 1 |
| S10-QA-04 | auto | Network rack folding and jump | `pytest -k s10_qa04` | `/r/<P03-NT01 id>/` shows "Network rack · 13 panels · 51 of 52 positions in use". 13 panel rows in order FPP42, FPP40, FPP38, FPP36, FPP34, FPP32, FPP30, CPP09, CPP08, CPP06, CPP05, CPP03, CPP02, all folded, each with "4/4" except FPP30 "3/4". The jump control lists the same 13 panels as "U42 · FPP42" … "U2 · CPP02". `?open=FPP36` opens FPP36 only, with rows "IT07 · FPP41-01" L0298, "IT07 · FPP41-02" L0299, "IT08 · FPP41-01" L0300, "IT08 · FPP41-02" L0301. With `?open=FPP30`, row 04 shows "Spare" with class `pos-spare`. Far ends outside the room carry the room: with `?open=FPP30`, rows 01 "P04-NT01 · FPP30-01" L0215, 02 "P04-NT02 · FPP30-01" L0262, 03 "NT02 · FPP30-03" L0306; with `?open=FPP34`, row 03 "TR01-CR01 · FPP11-01" L0304. | WF-16 note 3; design (spare dashed) |
| S10-QA-05 | auto | Media filter on the phone page | `pytest -k s10_qa05` | NT01 `?media=copper` shows 6 panels CPP09 … CPP02 and "24 of 24 copper positions in use"; `?media=fiber` shows 7 panels FPP42 … FPP30 and "27 of 28 fiber positions in use". The filter links keep `open`; an unknown value shows All. | WF-16 (media filter) |
| S10-QA-06 | auto | Phone position page | `pytest -k s10_qa06` | **Used position:** `/r/<IT07 id>/FPP41-01/` shows crumbs back to the rack, "FPP41-01" with "Fiber · MPO-24", far end "DC01-P03-NT01-FPP36-01", "L0298 · active" linking to `/links/L0298/`, 12 ports P01–P12 all "in use", and "Trace" linking to `/trace/?from=DC01-P03-IT07-FPP41-01`. After setting P07 faulty and P08 reserved in the test, P07 shows "×" and status "faulty", and P08 status "reserved". **Copper:** `/r/<IT07 id>/CPP39-01/` shows 6 ports and "Copper · UTP-6". **Spare:** `/r/<NT01 id>/FPP30-04/` shows "Spare", "No link on this position" and 12 "free" ports. **Errors:** `/r/<IT07 id>/FPP36-01/` (not in this rack) and `/r/<IT07 id>/XYZ/` return 404. | FR-10 (two taps to any position or port); WF-16 note 4 |
| S10-QA-07 | auto | Sign-in keeps the deep link | `pytest -k s10_qa07` | Signed out, `/r/<IT07 id>/` redirects to `/sign-in/?next=/r/<IT07 id>/`, and that sign-in page shows "Sign in to open rack DC01-P03-IT07". Posting the viewer's username and password redirects to `/r/<IT07 id>/`. The same works for `/r/<IT07 id>/FPP41-01/`. A plain `/sign-in/` does not name a rack. | Go-live acceptance (QR opens the rack after sign-in); WF-16 note 2 |
| S10-QA-08 | auto | Label sheet page | `pytest -k s10_qa08` | `/qr/labels/` as `tech.viewer` returns 200. **Default:** Room scope, room P01, 11 labels. **`?scope=room&room=<P03 id>`:** 11 labels in order DC01-P03-NT01, NT02, IT01 … IT09. NT01's label reads "Network rack · Pod 3", "13 panels · 7 fiber, 6 copper", "Scan to open this rack". IT07's reads "IT rack · Pod 3", "2 panels · 1 fiber, 1 copper". Each `data-qr` is its rack's URL. **`?scope=room&room=<TR01 id>`:** 1 label DC01-TR01-CR01, "Cross-connect rack · Telecom room 1", "8 panels · 3 fiber, 5 copper". **`?scope=site`:** 46 labels on 4 sheets of 12, 12, 12 and 10. **`?scope=selected&rack=<IT07>&rack=<NT01>`:** 2 labels in rack order. **`&start=5`:** the first sheet starts with 4 empty slots. **Errors:** start outside 1–12 is refused with a message; selected with no rack shows "Select at least one rack". **Warning:** with `CATALOG_PUBLIC_URL` empty, the page warns that QR codes point to this server's current address. | FR-11; WF-17 notes 1, 4 |
| S10-QA-09 | auto | Label PDF layout | `pytest -k s10_qa09` | `/qr/labels.pdf?scope=room&room=<P03 id>` returns `application/pdf` with file name `DC01-rack-qr-labels-P03-<today>.pdf`, starting `%PDF-1.4` and ending `%%EOF`. It has 1 A4 page (595 × 842 pt) with 11 link areas whose URIs are the 11 rack URLs in rack order. The page text contains each full rack label and "Scan to open this rack". Each QR is at least 35 mm (99 pt) wide, and no label box crosses another or the page edge. `logo=0` removes "Awash Bank" from the labels. | FR-11; WF-17 |
| S10-QA-10 | auto | Label PDF scopes and pages | `pytest -k s10_qa10` | `?scope=site` gives 4 pages with 12, 12, 12 and 10 links (46 racks, file name `…-site-…`). `?scope=room&room=<P03 id>&start=5` gives 2 pages, 8 then 3 labels, the first at slot 5. `?scope=selected&rack=<IT07>` gives 1 page with 1 label (file name `…-selected-…`). The PDF writer's own files read back with the right page count, page size, text and links (unit tests). | FR-11; WF-17 note 1 |
| S10-QA-11 | auto | Ways in | `pytest -k s10_qa11` | `/sites/DC01/` has "Print rack QR labels" linking to `/qr/labels/?scope=site`. The P03 pod view links to `/qr/labels/?scope=room&room=<P03 id>`. The P03-IT07 elevation has "Print QR label" (`/qr/labels/?scope=selected&rack=<id>`) and "Phone view" (`/r/<id>/`). | FR-10, FR-11 |
| S10-QA-12 | auto | Speed | `pytest -k s10_qa12` | `/r/<NT01 id>/?open=FPP36`, `/r/<IT07 id>/`, `/r/<IT07 id>/FPP41-01/`, `/qr/labels/?scope=site` and `/qr/labels.pdf?scope=site` each use at most 20 database queries and take under 1 second. | NFR Performance |
| S10-QA-13 | manual | Phone pages match WF-16 at 360 px | 1. In the browser at 360 px wide, sign in and open `/r/<IT07 id>/`. 2. Open `/r/<P03-NT01 id>/`, use "Jump to U or panel" to FPP36, then filter Copper. 3. Tap a position. 4. Use Tab only on both pages. | Layout as WF-16: large text, rows at least 48 px tall, nothing cut off or scrolling sideways, media written on each panel, spare dashed with the word "Spare"; the jump opens and shows FPP36; the position page shows far end, link and ports with faulty × visible; every control reachable with the blue focus ring | WF-16; NFR Devices; design (touch 48 px) |
| S10-QA-14 | manual | Label sheet matches WF-17 and prints well | 1. Open "Print rack QR labels" from the P03 pod view and compare with WF-17. 2. Download the PDF and print it on plain A4 at 100% (actual size). | The page and preview look like WF-17. The printed sheet has 11 labels in a 2 × 6 grid with nothing cut off; each QR is about 35 mm or larger with a clear white border; the rack label is readable at arm's length; text is black on white | WF-17 notes 1, 2, 4; design (Print theme) |
| S10-QA-15 | manual | Real phone scan opens the rack after sign-in | 1. In `.env`, set `CATALOG_PUBLIC_URL=http://<PC network address>:8080` and add that address to `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`, then restart (`docker compose up -d --force-recreate app`). 2. Print the P03 sheet. 3. On a phone on the same network, signed out, scan the DC01-P03-IT07 label. 4. Sign in. 5. Tap the FPP41-01 row. | The scan opens the sign-in page naming DC01-P03-IT07. After sign-in the phone shows the IT07 rack page. One tap on FPP41-01 shows its far end DC01-P03-NT01-FPP36-01, L0298 and the 12 ports. Scan to far end takes under 30 seconds. | SLICES S10 "Done when"; go-live acceptance; PRD success measure (30 s) |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here. The image build installs the new `segno` dependency.

## Assumptions

- A1: The QR URL path is `/r/<rack ID>/`, kept short so the QR stays small and easy to scan. It is the phone rack page itself, not a redirect. The rack ID is the database key, which never changes, even when a rack is renamed or moved. `CATALOG_PUBLIC_URL` must be set to the production address before labels are printed for the racks; until then the request's own address is used and the label page warns about it.
- A2: Racks with more than 4 panels (the network racks, 13 panels) fold their panels; IT and cross-connect racks show every panel open. On a folded rack, `?open=` opens one panel; the jump control uses it, so it works without script.
- A3: The phone rack page and position page are separate, simpler templates for phones, with 16 px body and 48 px rows. The desktop elevation and panel pages stay as they are. The phone pages can be opened on any device.
- A4: Every signed-in user can open the phone pages and print labels; both only read data.
- A5: Label stock is not chosen yet (WF-17 note 2). The PDF uses A4 portrait, 2 columns × 6 rows of about 95 × 46 mm with 10 mm margins, defined in one place so the real stock can be set later without other changes. "Start at label position" allows reusing a part-used sheet.
- A6: The official logo artwork is not available. When "Include logo" is ticked, the label's logo slot prints the "Awash Bank" wordmark in brand blue. The rack label prints in Courier Bold, a built-in PDF font, because the PDF uses only built-in fonts; JetBrains Mono stays on screen.
- A7: The PDF is written by a small built-in writer (standard library, the user's choice), and QR codes come from segno 1.6.6 (the user's choice).
- A8: Room and role words on labels: "Pod 3" for P03, "Telecom room 1" for TR01; "Network rack", "IT rack", "Cross-connect rack".

## Open questions

- Label stock and printer (WF-17 note 2): the client still has to choose them. Doesn't block: the layout is a placeholder in one place (A5).
- Production address for `CATALOG_PUBLIC_URL`: needed before printing labels for the racks (S15 sets up HTTPS and the server address). Doesn't block: QA-15 uses the PC's network address.

## Risks

- **A hand-written PDF that a viewer or printer rejects.**
  - Mitigation: the standard structure (header, objects, cross-reference table, trailer) and only built-in fonts.
  - QA-09 and QA-10 read the file back; QA-14 opens and prints it.
- **QR codes that phones can't read.**
  - Mitigation: a well-tested encoder (segno), error level M, a 4-module quiet zone, at least 35 mm printed, and short URLs (version 2–3 codes).
  - QA-02 checks the matrix; QA-15 scans a printed label with a real phone.
- **A wrong production address printed on 46 labels.**
  - Mitigation: the page warns while `CATALOG_PUBLIC_URL` is empty, and the label shows the rack label only, so only the QR depends on the address.
  - Because the QR holds the rack ID, a later address change still needs reprinting; this is noted for S15.
- **Phone pages too heavy for a network rack (13 panels × 4 positions with far ends).**
  - Mitigation: built on the existing elevation query set, and QA-12 limits queries and time.

## Approvals

- 2026-11-19 v1 approved and locked by Abiy (QR codes with segno 1.6.6 and the label PDF with a built-in writer, A7, confirmed; kept as one slice)
## Amendments

None yet.

## Out-of-plan findings

## Work log

## QA record
