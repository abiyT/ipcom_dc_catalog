# S13 · Exports

Status: shipped
Plan version: 2
Depends on: S04, S03
Locked: 2026-11-28 by Abiy
Shipped: 2026-11-28 · tag slice/S13

## Goal

After this slice, anyone signed in can download DC01 at any time (FR-12, WF-18):
- the link list as Excel or CSV in the import format, which re-imports with no changes;
- the rack elevation as an Excel grid in the layout of the old workbook (`Rack_Elivation_Revised.xlsx`): the whole site, or any single rack;
- the rack elevation as a PDF drawing (Print theme), for one rack or a whole room.

An export, imported again, changes nothing, and exporting again gives an identical file. The import now also reads the `.xlsx` link list and the trunk-detail columns, so the exported data goes back in without loss.

## Sources

- SLICES.md: S13 entry.
  - Link list to Excel/CSV in the import format (it re-imports with no changes).
  - Rack elevation to Excel in the current grid layout.
  - Rack elevation to PDF (Print theme).
  - "Done when": export → import → export produces identical files (a go-live criterion).
- PRD:
  - FR-12 Exports (Must): link list to Excel/CSV in the import format; rack elevation to Excel in the current grid layout; rack elevation to PDF.
  - Goals and success measures: Excel kept only as an export; no edits to the workbook after go-live.
  - Roles: viewers export.
  - Labeling: exports and printed labels always use the full form.
  - NFR Portability: full export to Excel/CSV at any time, re-importable without loss. NFR Performance: under 1 second.
  - Go-live acceptance: "An Excel export re-imports with no changes" (S13).
  - The old workbook had 408 link cells (PRD migration section).
- Wireframes:
  - WF-18 Exports, notes 1–2:
    1. The link list uses the import format, so an export re-imports with no changes.
    2. The Excel grid export recreates the layout people know from `Rack_Elivation_Revised.xlsx`.
  - WF-18 cards: Link list (Excel · CSV), Rack elevation · grid (Excel), Rack elevation · drawing (PDF, rack or room), Utilisation (S09), Change history (S12), Read-only API (S17).
  - WF-04: "Export Excel" and "Export PDF" on the rack elevation (S04 deferred them to S13).
  - WF-02: "Export site (Excel)" on the site overview (S05 deferred it to S13).
- Design: `design-system-decisions.md`.
  - Print theme for paper: black on white; fiber and copper shown by outline colour and the written media.
  - Spare dashed; never colour alone.
- Data: `data/corrected_links.csv`.
  - 377 links: 189 fiber, 188 copper; types NT-IT 288, NT-TR 48, NT-NT 36, TR-TR 5.
  - The file has no byte-order mark and CRLF line ends.
  - 372 links have an Excel source cell; 5 came from the TR diagram.
  - Source cells give the old grid:
    - one sheet, with the U42 panel on row 2 down to U2 on row 42 (row = 44 − U) for the top pods, P01 left and P02 right;
    - rows 61–101 (row = 103 − U) for P04 left and P03 right;
    - NT01 positions 01–04 in columns C–F and NT02 in J–M for the left pod, Q–T and X–AA for the right pod;
    - each cell reads "<end A> -> <end B>", for example C2 = L0001 "DC01-P01-NT01-FPP42-01 -> DC01-P01-IT01-FPP41-01".
  - The 8 network racks hold 416 positions: 408 used (the old workbook's 408 link cells) and 8 spare (FPP30-04).
- Builds on:
  - S03: the import format (`docs/import-format.md`), `fileformat.read_rows` / `check_rows`, import services (dry run, all-or-none commit, unchanged rows), the Import page and `/import/template.csv`.
  - S04: rack elevation data and page.
  - S05: site overview.
  - S09: the built-in XLSX writer (`apps/core/xlsx.py`) and the utilisation exports.
  - S10: the built-in PDF writer (`apps/core/pdf.py`).
  - S11: trunk details (cable ID, length, polarity, install date) and their checks (`editing.parse_details`).
  - S12: the change log CSV.

## Scope

**In**
- **Link list format with trunk details:**
  - Four optional columns `cable_id`, `length_m`, `polarity` and `install_date` in the import format, checked as in S11.
  - They are compared for existing links, so a changed cable ID is reported, not silently ignored.
  - The template and `docs/import-format.md` are updated.
  - Files with only the 11 columns still import.
  - Only planned and active rows count toward "position already used" within a file (rule 1), so decommissioned links can sit next to the link that replaced them.
- **Link list export** (`/exports/links.csv`, `/exports/links.xlsx`):
  - every link of the site in link-number order, with full labels;
  - `type` and `usable_ports` worked out from the racks and trunk;
  - status written as `active`, `planned` or `decommissioned`;
  - CSV in UTF-8 with a byte-order mark;
  - deterministic files, so the same data gives the same bytes.
- **Import reads `.xlsx`:** a built-in reader takes the first sheet of an `.xlsx` upload (inline and shared strings, numbers), and it then follows the same rows, checks and commit as CSV. The batch keeps the file's SHA-256 and the sheet as CSV text.
- **Rack elevation · grid** (Excel):
  - **Whole site, in the old workbook's layout** (`/exports/grid.xlsx`):
    - rack headers on rows 1 and 60, U and panel in columns A–B;
    - one cell per network-rack position holding "<position> -> <far end>", or "<position> -> spare";
    - planned and decommissioned are not shown, only live links.
  - **Any single rack** (`/exports/racks/<id>/grid.xlsx`), IT and telecom racks included: one row per U from the top, the panel code, then positions 01–04 in the same cell style.
- **Rack elevation · drawing** (PDF, Print theme):
  - one A4 page per rack, front view to U scale;
  - each panel with its code, media written, and 4 position boxes showing the position, link ID and full far-end label, "Spare" (dashed) or "Planned";
  - title, room, role and the generation date;
  - one rack (`/exports/racks/<id>/elevation.pdf`) or every rack of a room (`/exports/rooms/<id>/elevation.pdf`).
- **Exports page** `/exports/` (WF-18): cards for the link list, the grid (whole site or a rack), the drawing (a rack or a room), utilisation (S09's exports) and change history (S12's CSV).
- **Ways in:**
  - "Exports" in the main navigation;
  - "Export Excel" (rack grid) and "Export PDF" on the rack elevation (WF-04);
  - "Export site (Excel)" (site grid) on the site overview (WF-02).
- Everyone signed in can export.

**Out** (belongs elsewhere)
- Port states (faulty, reserved, notes) and port overrides in an export and import (not in the link list format) → a later slice if needed; noted under Open questions.
- Link history in the link list (it stays in the change log, S12).
- Read-only API (WF-18's API card) → S17.
- Cable label printing → S16.
- Exports of new racks and pods added from templates work automatically, but adding them is S14.

## Data and migrations

- None. No model changes.
- The import format gains four optional columns (documented in `docs/import-format.md`). The 377 imported links are unchanged.

## Steps

- [x] **1. Trunk details in the import format.**
  - Optional columns `cable_id`, `length_m`, `polarity`, `install_date`, read and checked like the S11 forms, stored on created links and compared for existing ones.
  - Position duplicates within a file count only planned and active rows.
  - The template has 15 columns; `docs/import-format.md` is updated.

  - (v2) The shipped S03-QA-17 check of the template header is narrowed to its first 11 columns.

  Files: `apps/imports/{fileformat,services,views}.py`, `docs/import-format.md`, `tests/slices/test_s03_import.py`, `docs/slices/S03-site-build-and-import.md`. Done when: QA-01, QA-02 and the amended S03-QA-17 pass. QA: S13-QA-01, S13-QA-02
- [x] **2. Link list export.** `apps/catalog/exports.py`: rows in the import format; CSV and XLSX downloads named `DC01-links-<date>.csv` / `.xlsx`; the XLSX writer gets fixed zip timestamps so output is deterministic. Files: `apps/catalog/{exports,views,urls}.py`, `apps/core/xlsx.py`. Done when: QA-03 passes. QA: S13-QA-03
- [x] **3. Import reads `.xlsx`.**
  - `apps/core/xlsx.py` gains `read_sheet(data)` (standard library: zip and XML).
  - The import recognises an `.xlsx` upload (by its zip signature), turns its first sheet into rows, and stores the sheet as CSV text with the file's SHA-256.
  - A broken or unknown file gives a plain error.
  - The upload page accepts `.csv` and `.xlsx`.

  Files: `apps/core/xlsx.py`, `apps/imports/{services,fileformat,views}.py`, `templates/imports/upload.html`. Done when: QA-04 passes. QA: S13-QA-04
- [x] **4. Round trip.** Export → commit import → export, for CSV and for XLSX, after re-patching, decommissioning, adding a planned link and recording trunk details; the second file must be identical to the first. Files: `tests/slices/test_s13_exports.py`. Done when: QA-05 passes. QA: S13-QA-05
- [x] **5. Site grid in the old layout.** Row and column mapping from the source cells (top block row = 44 − U, bottom block row = 103 − U; pod and rack column offsets), headers, U and panel columns, cell text and column widths; file `DC01-grid-<date>.xlsx`. Files: `apps/catalog/exports.py`, `apps/core/xlsx.py` (column widths, if needed). Done when: QA-06 passes. QA: S13-QA-06
- [x] **6. Single-rack grid.** Any rack, U rows from the top, panel code, positions 01–04; file `DC01-P03-IT07-grid-<date>.xlsx`. Files: `apps/catalog/exports.py`, views, URLs. Done when: QA-07 passes. QA: S13-QA-07
- [x] **7. Rack elevation PDF.** A4 page per rack in the Print theme with the built-in PDF writer: frame, U scale, panels, position boxes with link ID and far end, spare dashed, planned marked, legend in words; rack and room downloads. Files: `apps/catalog/elevation_pdf.py`, views, URLs. Done when: QA-08 passes. QA: S13-QA-08
- [x] **8. Exports page and ways in.**
  - `/exports/` with the WF-18 cards (rack and room choices, links to the S09 and S12 exports).
  - "Exports" in the navigation.
  - "Export Excel" and "Export PDF" on the rack elevation; "Export site (Excel)" on the site overview.

  Files: `templates/catalog/exports.html`, `static/css/exports.css`, `templates/includes/nav.html`, `templates/catalog/{rack_elevation,site}.html`. Done when: QA-09 passes. QA: S13-QA-09
- [x] **9. Viewers and speed.** Viewers download every export; query counts and times for each export. Files: `tests/slices/test_s13_exports.py`. Done when: QA-10 and QA-11 pass. QA: S13-QA-10, S13-QA-11
- [x] **10. Visual check.** Open the grids in a spreadsheet program and view the PDF at A4; re-import the Excel export through the Import page. Done when: QA-12 and QA-13 pass when tried locally. QA: S13-QA-12, S13-QA-13

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s13_exports.py` and run with `docker compose run --rm app pytest -k s13_qaNN`, on loaded DC01 (built and imported once per run). Changes inside a test are rolled back after it.

Downloads run as `tech.viewer` unless stated; imports run as `abiy.admin`. "Today" is the local date of the run. Link IDs come from the sequence; on a fresh run the first new link is L0378.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S13-QA-01 | auto | Trunk details in the import | `pytest -k s13_qa01` | **New link:** a file with the 11 columns plus `cable_id` "TRK-0001", `length_m` "12.5", `polarity` "Method B", `install_date` "2026-11-20" (on a new row between two spare positions, DC01-P01-NT01-FPP30-04 and DC01-P02-NT01-FPP30-04) commits a link with those four values. **Refused** (each with its row): length "0" → "Length must be 0.1 to 9999.9 m"; length "abc" → same message; an install date after today → "Install date can't be in the future"; a 51-character cable ID → "Cable ID is longer than 50 characters". **Existing link:** an existing link with a different cable ID → "L0001 already exists with different values (cable_id)". **Compatibility:** the template `/import/template.csv` has the 15 columns; `data/corrected_links.csv` (11 columns) still dry-runs 377 valid, 0 errors on built DC01. | FR-12; NFR Portability; S11 checks |
| S13-QA-02 | auto | Decommissioned rows don't block a position | `pytest -k s13_qa02` | A dry run of rows L0298 (decommissioned, DC01-P03-NT01-FPP36-01 ↔ DC01-P03-IT07-FPP41-01) and a new active link DC01-P03-NT01-FPP30-04 ↔ DC01-P03-IT07-FPP41-01, after L0298 has been re-patched in the catalog, has no "Position already used" error for DC01-P03-IT07-FPP41-01. Two active rows on DC01-P01-NT01-FPP30-04 still give "Position already used by row 2". | PRD rule 1; round trip |
| S13-QA-03 | auto | Link list export | `pytest -k s13_qa03` | **CSV on loaded DC01:** `/exports/links.csv` is `text/csv`, named `DC01-links-<today>.csv`, UTF-8 with a byte-order mark and CRLF line ends. Its header is the 11 columns of `corrected_links.csv`, then `cable_id,length_m,polarity,install_date`. It has 377 rows, equal to `data/corrected_links.csv` row for row, except that `status` reads `active` for `OK` and the four new columns are empty. **XLSX:** `/exports/links.xlsx`, named `DC01-links-<today>.xlsx`, has a first sheet "Links" with the same 378 rows, all as text. **After changes:** re-patching L0298 (keeping the IT07 end) and recording cable ID "C-0298" on the new link gives row L0298 `decommissioned` and row L0378 `NT-IT`, `active`, ends DC01-P03-NT01-FPP30-04 / DC01-P03-IT07-FPP41-01, `cable_id` C-0298. Two downloads in a row are byte-identical. | FR-12; WF-18 note 1; labels full form |
| S13-QA-04 | auto | Import reads `.xlsx` | `pytest -k s13_qa04` | Uploading `/exports/links.xlsx` of loaded DC01 on the Import page gives a dry run of 377 rows, 377 valid, 0 errors. The batch keeps file name `DC01-links-<today>.xlsx`, the SHA-256 of the uploaded bytes, and the sheet as CSV text. Committing it gives 0 created and 377 unchanged. An `.xlsx` without the `end_b` column → "Missing column: end_b". A file of random bytes named `links.xlsx` → "This is not an Excel workbook (.xlsx) or a CSV file." | Go-live acceptance (an Excel export re-imports with no changes) |
| S13-QA-05 | auto | Export → import → export is identical | `pytest -k s13_qa05` | After re-patching L0298, decommissioning L0299, adding a planned link DC01-P01-NT01-FPP30-04 ↔ DC01-P02-NT01-FPP30-04 and recording trunk details on L0001 (TRK-0001, 12.5, Method B, 2026-11-20): for CSV and for XLSX, export → commit the export as an import (0 created, every row unchanged, 0 errors, no new change in the change log) → export again gives byte-identical files. | SLICES "Done when"; go-live acceptance; NFR Portability |
| S13-QA-06 | auto | Site grid in the old layout | `pytest -k s13_qa06` | `/exports/grid.xlsx` is named `DC01-grid-<today>.xlsx`, with one sheet "DC01". For each of the 372 links with an Excel source cell, that cell reads "<end_a> -> <end_b>", for example C2 = "DC01-P01-NT01-FPP42-01 -> DC01-P01-IT01-FPP41-01". The 8 spare network positions read "<position> -> spare", for example F14 = "DC01-P01-NT01-FPP30-04 -> spare". The 416 network position cells hold 408 links and 8 spares. Rack headers: C1 "DC01-P01-NT01", J1 "DC01-P01-NT02", Q1 "DC01-P02-NT01", X1 "DC01-P02-NT02", C60 "DC01-P04-NT01", Q60 "DC01-P03-NT01". A2 "U42" and B2 "FPP42". After the re-patch of L0298, the cell of DC01-P03-NT01-FPP36-01 reads "-> spare" and DC01-P03-NT01-FPP30-04 "-> DC01-P03-IT07-FPP41-01". | FR-12; WF-18 note 2; PRD 408 link cells |
| S13-QA-07 | auto | Single-rack grid | `pytest -k s13_qa07` | `/exports/racks/<DC01-P03-IT07 id>/grid.xlsx` is named `DC01-P03-IT07-grid-<today>.xlsx`, with one sheet "DC01-P03-IT07". Header row: U, Panel, 01, 02, 03, 04. One row per U from 42 down to 1. U41 row: "FPP41", then "DC01-P03-IT07-FPP41-01 -> DC01-P03-NT01-FPP36-01" (L0298), and so on to -04. U39 row: "CPP39" with 4 copper positions. Empty U rows have only the U. The TR01-CR01 sheet has the FPP13 row with -02 to -04 "-> spare". | FR-12 (rack elevation to Excel) |
| S13-QA-08 | auto | Rack elevation PDF | `pytest -k s13_qa08` | `/exports/racks/<P03-IT07 id>/elevation.pdf` is `application/pdf`, named `DC01-P03-IT07-elevation-<today>.pdf`, 1 A4 page. Its text includes "DC01-P03-IT07", "IT rack", "FPP41", "Fiber", "L0298", "DC01-P03-NT01-FPP36-01", "CPP39" and "Copper". The P03-NT01 PDF shows FPP30-04 as "Spare". After adding a planned link, its positions read "Planned". `/exports/rooms/<P03 id>/elevation.pdf` has 11 pages, NT01 first. The file passes a PDF syntax check (qpdf, as in S10). | FR-12 (rack elevation to PDF); design (Print theme, not colour alone) |
| S13-QA-09 | auto | Exports page and ways in | `pytest -k s13_qa09` | `/exports/` (viewer, 200) has "Exports" and cards Link list (Excel, CSV links), Rack elevation · grid (Whole site plus every rack, 46 choices), Rack elevation · drawing (46 racks and 6 rooms), Utilisation (links to `/utilisation/export.xlsx` and `.csv`) and Change history (link to `/history/export.csv`). "Exports" is in the navigation, marked current on that page. The P03-IT07 elevation has "Export Excel" → its grid and "Export PDF" → its PDF. The site overview has "Export site (Excel)" → `/exports/grid.xlsx`. | WF-18; WF-04; WF-02 |
| S13-QA-10 | auto | Everyone can export, nobody changes anything | `pytest -k s13_qa10` | As `tech.viewer`, every export URL above returns 200, ~~and POST returns 405 on each~~ and POST is refused with 403 (the S01 write guard); as `abiy.admin`, POST returns 405 (v2). An unknown rack or room id returns 404. Downloading changes nothing: no new change in the change log and no new import batch. | PRD roles (viewers export); go-live (a viewer cannot change data) |
| S13-QA-11 | auto | Speed | `pytest -k s13_qa11` | Each of these uses at most 20 database queries: the link list CSV and XLSX, the site grid, the P03-IT07 grid and PDF, and the exports page. Each takes under 1 second, except the P03 room PDF (11 racks), which takes under 2 seconds. | NFR Performance |
| S13-QA-12 | manual | Grids look like the old workbook | 1. Download "Export site (Excel)" and open it in Excel (or LibreOffice). 2. If `Rack_Elivation_Revised.xlsx` is at hand, open it next to it. 3. Download the Excel grid of DC01-P03-IT07. | The site grid has the old layout: the same cells hold the same positions (C2, D2 … X101), rack names on top, U and panel at the left, text readable without widening columns. The rack grid shows U42 to U1 with FPP41 and CPP39 rows. Neither file shows a repair or warning message when opened. | WF-18 note 2; FR-12 |
| S13-QA-13 | manual | PDF on paper and Excel re-import in the app | 1. Download "Export PDF" for DC01-P03-NT01 and view or print it at A4, 100%. 2. On Admin → Import, upload the downloaded link list `.xlsx`. | The PDF fits one A4 page, is readable in black and white (media written, spare dashed and labelled), and shows every panel with its far ends. The upload's dry run shows all rows valid, 0 errors, and the commit reports 0 created and every row unchanged. | Go-live acceptance (an Excel export re-imports with no changes); design (Print theme) |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1 (agreed 2026-11-28): the import also reads `.xlsx` (the first sheet), with a small built-in reader and no new library. The batch stores the sheet as CSV text plus the SHA-256 of the uploaded file.
- A2 (agreed 2026-11-28): the link list gains four optional columns, `cable_id`, `length_m`, `polarity` and `install_date`. Port states and overrides stay out of the link list.
- A3 (agreed 2026-11-28): the grid export has two forms. The whole-site workbook puts every network-rack position back in its original cell, worked out from the source cells. The single-rack sheet works for any rack in the same style.
- A4: the old workbook isn't in the repository. Its layout is taken from the 372 source cells: the U and panel columns at A–B and the header rows 1 and 60 are this slice's best reading, to be confirmed against the workbook in QA-12.
- A5: the export writes `active` rather than the old `OK` (both import as active), and full trunk type names (`MPO-24 (12 x LC duplex)`, `UTP trunk (6 x RJ45)`) as in the corrected list.
- A6: the grid shows live (planned and active) links only; decommissioned links are in the link list.
- A7: "Exports" goes in the main navigation for everyone. WF-18 shows the page, and the navigation is where people look for it.
- A8: an export always covers the site DC01 (the only site); the site choice on WF-18 shows DC01 alone.

## Open questions

- Port states (faulty, reserved, notes) and port overrides are not in any export that re-imports. Full portability (NFR) of those would need another format and its import. Not blocking: decide before go-live (S15) whether that is needed.

## Risks

- **The grid layout differs from the real workbook in details** (U column, headers, merged cells). Mitigation: cell positions come from the 372 source cells and are checked by QA-06; QA-12 compares with the workbook if it is available; layout details stay in one table in `exports.py`.
- **XLSX files from Excel differ from ours** (shared strings, number formats, dates). Mitigation: the reader handles shared and inline strings and numbers. QA-04 and QA-13 import a real export, and QA-13 also covers one saved by Excel.
- **Non-deterministic files** (zip timestamps) breaking "identical files". Mitigation: fixed zip timestamps and stable row order; QA-03 and QA-05 compare bytes.
- **PDF too dense for a 42U rack on A4.** Mitigation: U scale fits 42U on one A4 page; long labels are drawn at a smaller size; QA-13 checks it on paper.

## Approvals

- 2026-11-28 v2 amendment approved by Abiy (shipped S03-QA-17 narrowed to the first 11 template columns; S13-QA-10's POST expectation corrected)
- 2026-11-28 v1 approved and locked by Abiy (import reads .xlsx; trunk-detail columns in the link list; site grid in the old layout plus any single rack)

## Amendments

### v2 · 2026-11-28 · S03-QA-17 narrowed; S13-QA-10 corrected (approved)

- **Reason:**
  - Shipped S03-QA-17 checks that `/import/template.csv` has exactly the 11 original columns. This slice adds the four trunk-detail columns to the template (S13-QA-01), so that check would fail.
  - S13-QA-10 expected viewers' POSTs to return 405. The S01 write guard refuses every viewer write with 403 before the view runs.
- **Change:**
  - S03-QA-17 checks that the template starts with the 11 columns, in order. The old wording is struck through in the S03 plan, not deleted.
  - S13-QA-10: viewers' POSTs are refused with 403, and administrators' POSTs get 405. The old wording is struck through.
- **Steps:** step 1 also updates `tests/slices/test_s03_import.py` and the S03 plan row. No step added.
- **Data:** none. **Effect on work done:** none.

## Out-of-plan findings

- 2026-11-28 · Shipped S03-QA-17 requires the template header to be exactly the 11 columns (see amendment v2, approved).

## Work log

- 2026-11-28 · started
- 2026-11-28 · step 1 · import format: optional columns `cable_id`, `length_m`, `polarity`, `install_date`, checked (plain messages as in QA-01), stored on new links and compared for existing ones only when the column is in the file; position duplicates in a file count only planned and active rows; template with 15 columns; upload form accepts .csv and .xlsx; `docs/import-format.md` updated; S03-QA-17 narrowed (amendment v2) · `apps/imports/{fileformat,services,forms}.py`, `templates/imports/upload.html`, `docs/import-format.md`, `tests/slices/test_s03_import.py`
- 2026-11-28 · step 2 · `apps/catalog/exports.py` link list: header of 15 columns, rows in link-number order with type worked out from the rack roles, full trunk names, `active`/`planned`/`decommissioned`, full labels; CSV with byte-order mark and CRLF, XLSX sheet "Links"; the XLSX writer now uses fixed zip timestamps (same data, same bytes) and can bold chosen rows · `apps/catalog/{exports,export_views,urls}.py`, `apps/core/xlsx.py`
- 2026-11-28 · step 3 · `xlsx.read_sheet` (standard library: shared and inline strings, numbers shown plainly, booleans, formula results); the import recognises a workbook by its zip signature, keeps the sheet as CSV text and the SHA-256 of the file; an .xlsx that isn't a workbook gives "This is not an Excel workbook (.xlsx) or a CSV file." Checked locally that LibreOffice opens our workbooks and that the reader reads a LibreOffice-saved one · `apps/core/xlsx.py`, `apps/imports/fileformat.py`
- 2026-11-28 · step 4 · round trip test for CSV and XLSX after a re-patch, a decommission, a planned link and trunk details: 0 created, 379 unchanged, no change in the change log, identical second export · `tests/slices/test_s13_exports.py`
- 2026-11-28 · step 5 · site grid in the old layout (`GRID_BLOCKS`: top rows = 44 − U, bottom rows = 103 − U, NT01/NT02 column offsets per pod; headers on rows 1 and 60; U and panel in A–B); checked that the mapping holds for all 372 source cells · `apps/catalog/exports.py`
- 2026-11-28 · step 6 · single-rack grid for any rack (U rows from the top, panel, positions 01–04) · `apps/catalog/exports.py`
- 2026-11-28 · step 7 · rack elevation PDF in the Print theme: one A4 page per rack, all U drawn, panel code and media in words, position boxes with link ID (and "Planned") and full far end, spare dashed with "Spare", legend in words; room PDF with network racks first; the PDF writer gained dashed strokes · `apps/catalog/elevation_pdf.py`, `apps/core/pdf.py`
- 2026-11-28 · step 8 · Exports page (WF-18 cards: link list, grid with "Whole site" and 46 racks, drawing with 6 rooms and 46 racks, utilisation, change history; choices work without script through `/exports/choose/`); "Exports" in the navigation; "Export Excel" and "Export PDF" on the rack elevation; "Export site (Excel)" on the site overview · `apps/catalog/export_views.py`, `templates/catalog/exports.html`, `static/css/exports.css`, `templates/includes/nav.html`, `templates/catalog/{rack_elevation,site}.html`
- 2026-11-28 · step 9 · tests for QA-01 to QA-11 (19 tests). QA-10 as amended in v2: viewers' POSTs 403 (S01 guard), administrators' 405 · `tests/slices/test_s13_exports.py`
- 2026-11-28 · runs: run 1, lint, Django check and migrations check clean, S13 + S09 + S03-QA-17/18 points 33 of 33; run 2, full suite 237 of 237 (13 min); run 3, after a small PDF spacing change, lint clean and S13 points 19 of 19
- 2026-11-28 · step 10 · browser check as `demo.admin`: Exports page matches WF-18; downloaded the DC01-P03-NT01 PDF: qpdf finds no syntax errors, rendered at A4 it shows U42–U1, FPP42–FPP30 "Fiber" and CPP09–CPP02 "Copper", link IDs and full far ends, FPP36-01 and FPP30-04 dashed "Spare", legend in words; the link ID and far-end lines in each box were a little close, so they got more room. Downloaded the site grid: LibreOffice opens it without a repair message; rack names on rows 1 and 60, U and panel in A–B, C2 "DC01-P01-NT01-FPP42-01 -> …". QA-12 (compare with the old workbook in Excel) and QA-13 (PDF on paper, .xlsx re-import on the Import page) are for the ship check
- 2026-11-28 · ready

## QA record

### QA run 2026-11-28 (plan v2) · PASSED

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits (S12 and the S13 lock are on GitHub) |
| G1 | gate | pass | only S13 files changed (plus the S03 test, amendment v2); secrets check empty; unpushed: plan(S13): amend v2 |
| G2 | gate | pass | ruff check and format clean (124 files) |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected; no new migrations (up to 0008) |
| G5 | gate | pass | 237 passed in 15 min 27 s |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed."; exports.css served |
| S13-QA-01 to QA-11 | auto | pass | 19 passed in 12 s |
| S13-QA-12 | manual | pass | checked by Claude on the shipped build as `demo.admin` (Abiy asked Claude to check); Excel is not available, so LibreOffice stood in, and `Rack_Elivation_Revised.xlsx` was not at hand for a side-by-side view. "Export site (Excel)" opened without a repair or warning message: rack names on rows 1 and 60, U and panel at the left (A2 "U42", B2 "FPP42"), C2 "DC01-P01-NT01-FPP42-01 -> DC01-P01-IT01-FPP41-01"; all 372 source cells were compared with `corrected_links.csv` by script, 0 mismatches. The DC01-P03-IT07 grid opened without a message: header U, Panel, 01…; rows U42 to U1; U41 "FPP41" with "DC01-P03-IT07-FPP41-01 -> DC01-P04-NT01-FPP30-04" (L0379 after the S12 checks) and U39 "CPP39" with "DC01-P03-IT07-CPP39-01 -> DC01-P03-NT01-CPP05-01"; text readable at default column widths. |
| S13-QA-13 | manual | pass | checked by Claude (Abiy asked Claude to check): the DC01-P03-NT01 PDF passed qpdf, is 1 A4 page (595.28 × 841.89 pt) and was rendered in greyscale at 300 dpi: every panel with its type and its positions as "01 · L0294" plus the far end, spare positions dashed and labelled "01 · Spare" (FPP36-01), all readable in black and white. On Admin → Import, uploading `DC01-links-2026-11-28.xlsx` from `/exports/links.xlsx` gave import #3 with 381 rows · 381 valid · 0 errors; the commit reported "0 created · 381 unchanged". |

No waivers. The development database has import #3 from this check, which changed no link.
