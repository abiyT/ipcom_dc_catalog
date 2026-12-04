# S10 · Rack QR pages and labels

Status: shipped
Plan version: 2
Depends on: S06, S07
Locked: 2026-11-19 by Abiy
Shipped: 2026-11-25 · tag slice/S10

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
- **QR code address set by administrators (amendment v2):** an Admin page "QR code address" sets the address printed in every rack QR code, with a reason, kept in the change history. It offers "Use this browser's address" so an administrator on the server's own address sets it in one click.
  - Order of use: the administrator's setting, then `CATALOG_PUBLIC_URL` from `.env` (kept for server installs), then the address of the current page.
  - The current page's address includes the port; nginx passes it on.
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

The QR payload is computed from the rack's permanent ID; QR codes are never stored. The 377 imported links are unchanged.

Amendment v2: one new model, `CatalogSetting` (a single row) with `qr_base_url` (text, blank by default) and change history, in migration `0006_catalog_setting`. It holds only the QR code address. No existing data changes.

New dependency: `segno==1.6.6` in `requirements.txt`. It is pure Python with no dependencies of its own (QR encoder, ISO/IEC 18004). New setting `CATALOG_PUBLIC_URL`, added to `.env.example` with an empty default.

## Steps

- [x] **1. QR payload and codes.**
  - `CATALOG_PUBLIC_URL` setting (empty default), exposed where needed, and added to `.env.example`.
  - `segno==1.6.6` pinned in `requirements.txt`.
  - `apps/catalog/qr.py`:
    - the rack's QR URL from the setting or the request;
    - the QR matrix (error level M, quiet zone 4);
    - an inline SVG for screens;
    - the dark-module runs for the PDF.

  Files: `config/settings.py`, `.env.example`, `requirements.txt`, `apps/catalog/qr.py`. Done when: QA-01 and QA-02 pass. QA: S10-QA-01, S10-QA-02
- [x] **2. Phone rack page.** `/r/<id>/` with:
  - crumbs, full label, the role · panels · positions-in-use summary;
  - the media filter;
  - panels top to bottom with media written, and the 4 position rows with far end short form and link ID, or Spare;
  - each row a 48 px link to the position page;
  - a link to the full elevation.

  Builds on `rack_elevation`. Files: `apps/catalog/{views,urls}.py`, `apps/catalog/phone.py`, `templates/catalog/phone_rack.html`, `templates/phone_base.html` (or the base template with a phone class), `static/css/phone.css`. Done when: QA-03 and QA-05 pass. QA: S10-QA-03, S10-QA-05
- [x] **3. Folding and jump on network racks.**
  - Racks with more than 4 panels fold every panel into a `<details>` row with "n/4" in use.
  - `?open=<panel code>` opens that panel.
  - The "Jump to U or panel" control lists every panel ("U36 · FPP36"). It submits `?open=` without script, and with `static/js/phone-rack.js` opens and scrolls in place.

  Files: `templates/catalog/phone_rack.html`, `static/js/phone-rack.js`, `static/css/phone.css`. Done when: QA-04 passes. QA: S10-QA-04
- [x] **4. Phone position page.** `/r/<id>/<position short label>/` built on `panel_page`:
  - the position, media and trunk type;
  - far end and link with status;
  - ports with status (faulty ×, reserved hatch, written as text);
  - Trace;
  - the Spare state;
  - 404 for a position not in the rack.

  Files: `apps/catalog/{views,urls,phone}.py`, `templates/catalog/phone_position.html`, `static/css/phone.css`. Done when: QA-06 passes. QA: S10-QA-06
- [x] **5. Sign-in deep link.** When `next` is a phone rack or position page, the sign-in page names the rack ("Sign in to open rack DC01-P03-IT07"). After sign-in the user lands on that page. The sign-in page is usable at 360 px. Files: `apps/accounts/views.py` (sign-in context), `templates/accounts/sign_in.html`. Done when: QA-07 passes. QA: S10-QA-07
- [x] **6. Built-in PDF writer.** `apps/core/pdf.py`: documents with A4 pages, filled rectangles, lines, text in the standard fonts (Helvetica, Helvetica-Bold, Courier, Courier-Bold, WinAnsi encoding), URI link annotations, Flate-compressed content streams and a valid cross-reference table. Supporting unit tests read the file back (header, page count, page size, text, links). Files: `apps/core/pdf.py`, `tests/slices/test_s10_qr.py`. Done when: the PDF parts of QA-10 pass at unit level. QA: S10-QA-10
- [x] **7. Label sheet page.**
  - `/qr/labels/` with scope (Room with a room choice, Site, Selected racks with racks to tick by room), include logo, and start at position.
  - A Print-theme preview of the sheets with each label's QR (inline SVG) and text.
  - A warning when `CATALOG_PUBLIC_URL` is not set.
  - Defaults: Room scope, first room, logo on, start 1.

  Files: `apps/catalog/{views,urls}.py`, `apps/catalog/labels_sheet.py`, `templates/catalog/qr_labels.html`, `static/css/qr-labels.css`. Done when: QA-08 passes. QA: S10-QA-08
- [x] **8. Label PDF.** `/qr/labels.pdf` with the same parameters:
  - A4, 2 × 6 grid (layout constants in one place), starting at the chosen position, as many pages as needed;
  - each label's QR as vector squares at least 35 mm wide, a URI link area, the logo slot (when chosen) and the label text in the Print theme colours;
  - file name with scope and date.

  Files: `apps/catalog/labels_sheet.py`, `apps/catalog/views.py`. Done when: QA-09 and QA-10 pass. QA: S10-QA-09, S10-QA-10
- [x] **9. Ways in.**
  - "Print rack QR labels" on the site overview (`?scope=site`) and the pod view (`?scope=room&room=<id>`).
  - "Print QR label" (`?scope=selected&rack=<id>`) and "Phone view" (`/r/<id>/`) on the rack elevation.

  Files: `templates/catalog/{site,room,rack_elevation}.html`. Done when: QA-11 passes. QA: S10-QA-11
- [x] **10. Speed.** Query count and response time for the phone pages, the label page and the site label PDF. Files: `tests/slices/test_s10_qr.py`. Done when: QA-12 passes. QA: S10-QA-12
- [x] **11. Visual, print and phone checks.**
  - Compare the phone rack and position pages with WF-16 at 360 px, and the label page with WF-17 at 1280 px, in the browser on the development database.
  - Print the P03 sheet.
  - Scan a label with a real phone, with `CATALOG_PUBLIC_URL` set to the PC's network address.

  Done when: QA-13 to QA-15 pass when tried locally. QA: S10-QA-13, S10-QA-14, S10-QA-15
- [x] **12. QR address setting (amendment v2).**
  - `CatalogSetting` model (one row) with `qr_base_url` and history, migration `0006_catalog_setting`.
  - Service `set_qr_address(value, reason)`: administrators only, reason required. It accepts `http://` or `https://` with a host and an optional port, no path, query or fragment; a trailing `/` is removed; an empty value clears the setting.
  - `qr.public_base` uses the setting first, then `CATALOG_PUBLIC_URL`, then the request.

  Files: `apps/catalog/models.py`, `apps/catalog/migrations/0006_catalog_setting.py`, `apps/catalog/services.py`, `apps/catalog/qr.py`. Done when: QA-16 passes. QA: S10-QA-16
- [x] **13. Admin page "QR code address" (amendment v2).** `/qr/address/`, for administrators only (viewers get 403 on GET and POST). It shows:
  - the address in use and where it comes from (administrator setting, `.env`, or this page's address);
  - a form with the address and a reason;
  - "Use this browser's address", which fills in the detected address, port included;
  - "Clear", to fall back.

  Links: from the Admin users page and, for administrators, from the label page; the label page's warning links to it.

  Files: `apps/catalog/{views,urls}.py`, `templates/catalog/qr_address.html`, `templates/catalog/qr_labels.html`, `templates/accounts/users.html`. Done when: QA-17 passes. QA: S10-QA-17
- [x] **14. Detect the address with its port (amendment v2).**
  - nginx passes the browser's host with the port (`proxy_set_header Host $http_host;`), so the detected address is `http://192.168.1.20:8080`, not `http://192.168.1.20`, and Django's CSRF origin check matches it.
  - The development override (`compose.override.yaml`, never used on the server) accepts any host (`DJANGO_ALLOWED_HOSTS: "*"`), so a phone can open the PC's current IP without editing `.env`. The server keeps an explicit host list (S15).

  Files: `docker/nginx/default.conf`, `compose.override.yaml`. Done when: QA-17 passes and QA-18 passes when tried locally. QA: S10-QA-17, S10-QA-18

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
| ~~S10-QA-15~~ | ~~manual~~ | ~~Real phone scan opens the rack after sign-in~~ | ~~1. In `.env`, set `CATALOG_PUBLIC_URL=http://<PC network address>:8080` and add that address to `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`, then restart (`docker compose up -d --force-recreate app`). 2. Print the P03 sheet. 3. On a phone on the same network, signed out, scan the DC01-P03-IT07 label. 4. Sign in. 5. Tap the FPP41-01 row.~~ | Replaced by S10-QA-18 (amendment v2): the QR address now comes from the administrator's setting, not `.env`. | SLICES S10 "Done when"; go-live acceptance; PRD success measure (30 s) |
| S10-QA-16 | auto | QR address setting: order, checks and history | `pytest -k s10_qa16` | **Setting it:** as `abiy.admin`, POST `/qr/address/` with `http://192.168.1.20:8080/` and reason "Phone test". The stored value is `http://192.168.1.20:8080`; label `data-qr` and PDF links become `http://192.168.1.20:8080/r/<id>/`; the label page shows no warning. **Order of use:** the setting wins over `CATALOG_PUBLIC_URL=https://dccatalog.example`; clearing it (empty value, with a reason) falls back to that, and with both empty to `http://testserver`. **Refused, nothing saved:** `192.168.1.20` (no scheme), `ftp://x`, `http://x/path`, `http://x?y=1`, and a missing reason. **History:** the change log holds the old and new values with the user and the reason. | Amendment v2; PRD (reason on every change, audit) |
| S10-QA-17 | auto | Admin only; address detection | `pytest -k s10_qa17` | **Access:** `tech.viewer` gets 403 on GET and POST `/qr/address/`, and the setting stays unchanged. **Detection:** `abiy.admin` GET with host `192.168.1.20:8080` shows "Use this browser's address" with `http://192.168.1.20:8080`. **Links:** for an administrator the label page links to `/qr/address/`; the Admin users page links to it. **Configuration:** `docker/nginx/default.conf` has `proxy_set_header Host $http_host;`; `compose.override.yaml` sets `DJANGO_ALLOWED_HOSTS` to `*` for the app, and `compose.yaml` does not. | Amendment v2 |
| S10-QA-18 | manual | Real phone scan opens the rack after sign-in, with the address set in the app | 1. On the PC, run `ipconfig` and open `http://<PC Wi-Fi address>:8080` in the browser; sign in as an administrator. 2. Admin → "QR code address" → "Use this browser's address", give a reason, Save. 3. Print the DC01-P03-IT07 label ("Print QR label" on its elevation). 4. On a phone on the same Wi-Fi, signed out, scan it. 5. Sign in. 6. Tap the FPP41-01 row. | No `.env` edits are needed. The scan opens the sign-in page naming DC01-P03-IT07; after sign-in the phone shows the IT07 rack page; one tap on FPP41-01 shows far end DC01-P03-NT01-FPP36-01, L0298 and the 12 ports; scan to far end takes under 30 seconds. If the phone can't reach the PC, allow port 8080 in Windows Firewall for private networks. | SLICES S10 "Done when"; go-live acceptance; PRD success measure (30 s) |

**Changed by S18 (2026-12-04):** the QR code of each rack now encodes its public address `<QR code address>/q/<rack QR key>/` (a random 12-character key per rack) instead of `/r/<rack id>/`, so anyone who scans a label sees that rack without signing in, and only that rack. S10-QA-01, S10-QA-02, S10-QA-08, S10-QA-09, S10-QA-10 and S10-QA-16 expect `/q/<key>/` where they said `/r/<id>/`; their tests changed with S18 and S18-QA-02 checks every label scope. The `/r/<id>/` pages and S10-QA-07 (signing in keeps the deep link) are unchanged.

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
- A9 (amendment v2): The QR code address is an administrator setting in the app, stored in the database with a reason and history. It takes precedence over `CATALOG_PUBLIC_URL`, which stays as the server-install default, and then the page's own address. Changing it doesn't change printed labels: labels printed with an old address must be reprinted. That is why production should use a fixed name (S15).
- A10 (amendment v2): In development only (`compose.override.yaml`), the app accepts any host name, so the PC's changing Wi-Fi address works without `.env` edits. The server keeps an explicit `DJANGO_ALLOWED_HOSTS` list.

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
- 2026-11-20 v2 amendment approved by Abiy (QR code address set by administrators in the app; steps 12–14; QA-16, QA-17, QA-18; QA-15 replaced)

## Amendments

### v2 · 2026-11-20 · QR code address set by administrators (approved)

- **Reason:** QA-15 failed at ship time. The phone couldn't open the printed QR because `.env` had no `CATALOG_PUBLIC_URL`, so the code held `http://localhost/r/31/`; nginx also drops the `:8080` port. Abiy asked for administrators to set the QR address in the app, with the app able to detect the current address, instead of editing `.env` whenever the PC's IP changes.
- **Steps added:** 12 (setting, migration, service, order of use), 13 (admin page with "Use this browser's address"), 14 (nginx passes the host with its port; development accepts any host).
- **QA points:** added S10-QA-16 and S10-QA-17 (automated) and S10-QA-18 (manual). S10-QA-15 is struck through, replaced by S10-QA-18. QA-01 to QA-14 are unchanged; QA-01 and QA-08 still hold, because `CATALOG_PUBLIC_URL` remains the fallback.
- **Data:** new model `CatalogSetting` and migration `0006_catalog_setting`. No change to existing data or the 377 links.
- **Effect on work done:** steps 1–11 stay done. The slice goes from 11 to 14 steps, about half a day more.

## Out-of-plan findings

- 2026-11-19 · With `CATALOG_PUBLIC_URL` empty, the fallback address in QR codes is `http://localhost` without `:8080` on the development setup, because nginx passes the Host header to the app without the port. The label page's warning shows exactly that address, and QA-15 sets `CATALOG_PUBLIC_URL`. For S15 (server setup): pass the port (`proxy_set_header Host $http_host`, or `X-Forwarded-Host`) and set `CATALOG_PUBLIC_URL` to the production address before labels are printed for the racks.
- 2026-11-19 · The Docker build on this network is slow and drops downloads from PyPI (two timeouts while fetching ruff for the dev image; installing git took 27 minutes). The S10 work run retries the build up to three times. The new segno layer is now cached.

## Work log

- 2026-11-19 · started
- 2026-11-19 · step 1 · `CATALOG_PUBLIC_URL` setting (empty default) and `.env.example` entry; `segno==1.6.6` in `requirements.txt`; QR URL `/r/<rack id>/` from the setting or the request, QR code (error level M, no boost, quiet zone 4) as dark-module runs, inline SVG · `config/settings.py`, `.env.example`, `requirements.txt`, `apps/catalog/qr.py`
- 2026-11-19 · step 2 · phone rack page `/r/<id>/`: crumbs, full label, role · panels · positions-in-use summary, media filter, panels top to bottom with media written and position rows (far end short form, link ID or Spare) as 48 px links to the position page, link to the full elevation; separate phone base template with a compact top bar · `apps/catalog/{views,urls,phone}.py`, `templates/catalog/phone_base.html`, `phone_rack.html`, `_phone_positions.html` (partial for the rows), `static/css/phone.css`
- 2026-11-19 · step 3 · racks with more than 4 panels fold each panel into a `<details>` row with "n/4"; `?open=` opens one; "Jump to U or panel" submits `?open=` without script and opens and scrolls in place with script (address updated) · `templates/catalog/phone_rack.html`, `static/js/phone-rack.js`
- 2026-11-19 · step 4 · phone position page `/r/<id>/<position>/` on `panel_page`: position, media and trunk type, far end (linking to the far rack's phone page with that panel open), link with status, ports with status (faulty ×, reserved hatch, status in text), Trace, Spare state, 404 for a position not in the rack · `apps/catalog/{views,phone}.py`, `templates/catalog/phone_position.html`
- 2026-11-19 · step 5 · sign-in names the rack when `next` is a phone rack or position page ("Sign in to open rack DC01-P03-IT07") · `apps/accounts/views.py`, `templates/accounts/sign_in.html`, `static/css/base.css`
- 2026-11-19 · step 6 · built-in PDF writer: A4 pages, filled and stroked rectangles, lines, text in the standard Helvetica and Courier fonts (WinAnsi), URI link annotations, Flate-compressed content, cross-reference table; checked with qpdf (no syntax errors) and poppler (pages, text) · `apps/core/pdf.py`
- 2026-11-19 · step 7 · label sheet page `/qr/labels/`: scope Room / Site / Selected racks (racks to tick by room), include logo, start at position 1–12, Print-theme preview with inline SVG codes, warning while `CATALOG_PUBLIC_URL` is empty, errors for a bad start or no rack selected · `apps/catalog/{views,urls,labels_sheet}.py`, `templates/catalog/qr_labels.html`, `static/css/qr-labels.css`
- 2026-11-19 · step 8 · label PDF `/qr/labels.pdf`: A4 2 × 6 grid (layout in one `Layout` class), labels from the chosen start, QR as vector squares 36 mm wide with a link area, logo slot, label text centred beside the code (role and room wrap to two lines when too wide), cut guides; file name with scope and date · `apps/catalog/labels_sheet.py`, `apps/catalog/views.py`
- 2026-11-19 · step 9 · "Print rack QR labels" on the site overview and the pod view; "Phone view" and "Print QR label" on the rack elevation; `.page-actions` style · `templates/catalog/{site,room,rack_elevation}.html`, `static/css/base.css`
- 2026-11-19 · step 10 · speed test for the phone pages, the site label page and the site label PDF · `tests/slices/test_s10_qr.py`
- 2026-11-19 · run 1: the image build timed out on PyPI, so nothing ran on segno. Run 2 (build retried, third attempt succeeded): ruff, Django check and migrations check clean; S10 points 11 of 12; full suite 151 of 152, the one failure being S10-QA-06: the position page's heading was empty because the template variable was named `block`, which inside `{% block %}` means the template block itself. Renamed to `pos`.
- 2026-11-19 · step 11 · browser check on the development database:
  - Signed out, `/r/31/FPP41-01/` shows "Sign in to open rack DC01-P03-IT07" and returns to the page after sign-in.
  - At 360 px the IT07 and NT01 rack pages and the position page have no sideways scroll and rows of at least 48 px; NT01 folds 13 panels with 4/4 and 3/4; the jump opens FPP36 (IT07/IT08 far ends) and scrolls to it.
  - The label page for P03 matches WF-17 (settings beside the Print-theme preview, 11 labels, the public-address warning), and the PDF downloads as `DC01-rack-qr-labels-P03-<date>.pdf`.
  - IT07's code rebuilt from the page decodes with OpenCV to `http://localhost/r/31/`.
  - Fixes from the check: phone media filter and port legend styles moved into `phone.css` (they were in a stylesheet the phone pages don't load); "Racks" no longer marked current on the label page.
  - Left for the ship-time manual checks: printing the sheet (QA-14) and the real phone scan (QA-15).
- 2026-11-19 · run 3 (`.git/s10-run3.cmd`): app restarted; ruff and Django check clean; 37 passed (S10-QA-01 to QA-12 plus the S01, S05-QA-01 and S09-QA-01 navigation and sign-in tests). Status set to ready- 2026-11-20 · amendment v2 approved (QR code address set by administrators); status back to in-progress after the failed ship run (QA-15)
- 2026-11-20 · step 12 · `CatalogSetting` (one row, `qr_base_url`, history; database check `catalog_setting_single_row`), migration `0006_catalog_setting` written by hand from the shape of 0001 and checked by `makemigrations --check`, with the no-delete triggers and the reason-not-empty check of 0002 added for its two tables; `services.set_qr_address` (reason required; `http(s)://host[:port]`, no path, query or fragment; trailing `/` removed; empty clears); `qr.configured_base` reads the setting, then `CATALOG_PUBLIC_URL`, then the page's address, once per page for the label sheet · `apps/catalog/{models,services,qr,labels_sheet}.py`, `apps/catalog/migrations/0006_catalog_setting.py`; `docs/data-model.md` row for `CatalogSetting` (S02-QA-23 requires every model documented)
- 2026-11-20 · step 13 · admin page `/qr/address/` (administrators only): address in use and its source, form with reason, "Use this browser's address (…)" saving the detected address, "Clear"; links from the Admin users page and the label page; the label page warning links to it · `apps/catalog/{views,urls}.py`, `templates/catalog/qr_address.html`, `templates/catalog/qr_labels.html`, `templates/accounts/users.html`, `static/css/qr-labels.css`
- 2026-11-20 · step 14 · nginx passes `Host $http_host` (port kept); `compose.override.yaml` sets `DJANGO_ALLOWED_HOSTS: "*"` for development only · `docker/nginx/default.conf`, `compose.override.yaml`. Resolves the out-of-plan finding about the missing port.
- 2026-11-20 · run 4 (`.git/s10-run4.cmd`): app and nginx recreated, migration 0006 applied; ruff, Django check and `makemigrations --check` clean ("No changes detected"); S10 points 14 of 14; full suite 153 of 154 (29 min), the one failure S02-QA-23 because `CatalogSetting` was not yet in `docs/data-model.md`; smoke passed. Row added.
- 2026-11-20 · run 5 (`.git/s10-run5.cmd`): ruff clean; S02-QA-23 and S10-QA-01 to QA-17 passed (15). Status set to ready

## QA record

### QA run 2026-11-19 (plan v1) · FAILED (QA-15)

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits (S09 is on GitHub) |
| G1 | gate | pass | only S10 files changed; secrets check empty; unpushed: plan(S10): lock v1 |
| G2 | gate | pass | ruff check and format clean (110 files) |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected; no migrations in this slice |
| G5 | gate | pass | 152 passed in 3 min 5 s |
| G6 | gate | pass | dev and prod images built (from cache) |
| Smoke | gate | pass | "Smoke check passed."; phone.css, qr-labels.css and phone-rack.js served; segno 1.6.6 in the image |
| S10-QA-01 to QA-12 | auto | pass | 12 passed in 10 s |
| S10-QA-13 | manual | partly checked | checked by Claude at 360 px: sign-in names the rack and returns to it; the IT07 and NT01 rack pages and the FPP36-01 position page have no sideways scroll, 16 px text, rows of at least 48 px and a 48 px media filter; the jump opens FPP36; P06 shows faulty (red, ×, "faulty") and FPP36-02-P03 reserved; Tab reaches every control on the position page with the 2 px blue ring. The Tab check on the NT01 rack page could not be done because the desktop window was minimized. |
| S10-QA-14 | manual | pass | checked by Abiy: P03 sheet printed on A4 at 100%, 11 labels in a 2 × 6 grid, nothing cut off, QR codes about 36 mm, labels readable |
| S10-QA-15 | manual | **fail** | checked by Abiy: the phone could not connect. `.env` had no `CATALOG_PUBLIC_URL`, so the printed QR encoded `http://localhost/r/31/` (and nginx drops the port, see Out-of-plan findings). Abiy asked for the QR address to be set by an administrator in the app instead of in `.env`: plan amendment v2. |

Nothing committed or pushed. Status back to in-progress.

### QA run 2026-11-25 (plan v2) · PASSED

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits (S09 is on GitHub) |
| G1 | gate | pass | only S10 files changed; secrets check empty; unpushed: plan(S10): lock v1, plan(S10): amend v2 |
| G2 | gate | pass | ruff check and format clean (111 files) |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected; migration 0006_catalog_setting applied |
| G5 | gate | pass | 154 passed in 23 min 26 s |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed." through nginx with `Host $http_host`; phone.css, qr-labels.css, phone-rack.js served; segno 1.6.6 |
| S10-QA-01 to QA-14, QA-16, QA-17 | auto | pass | 14 passed in 20 s |
| S10-QA-13 | manual | pass | checked by Claude at 360 px: signed out, `/r/23/` shows "Sign in to open rack DC01-P03-NT01". NT01 page as WF-16: "Network rack · 13 panels · 51 of 52 positions in use", 13 folded panels with 4/4 and 3/4, 16 px text, panel rows and the media filter 48 px, no sideways scroll; FPP30-04 "Spare" with a dashed outline. Tab reaches skip link, search, account, crumbs, media filter, jump and Go, then every panel with the focus ring (1.6 px on the scaled pane, 2 px in CSS); Enter on FPP36 opens it with IT07 and IT08 far ends. Position page and faulty and reserved ports were checked on 19 Nov and are unchanged. |
| S10-QA-14 | manual | pass | checked by Abiy: P03 sheet printed on A4 at 100%, as on 19 Nov |
| S10-QA-18 | manual | pass | checked by Abiy on a real phone: the QR code address was set in the app with "Use this browser's address" (no `.env` edits); the printed DC01-P03-IT07 label opened the sign-in page naming the rack, then the IT07 rack page after sign-in; one tap on FPP41-01 showed the far end DC01-P03-NT01-FPP36-01, L0298 and the 12 ports. |

S10-QA-15 was replaced by S10-QA-18 in amendment v2 (struck through, not waived). No waivers.
