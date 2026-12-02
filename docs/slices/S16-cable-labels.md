# S16 · Cable labels

Status: shipped
Plan version: 1
Depends on: S07, S10
Locked: 2026-12-02 by Abiy
Shipped: 2026-12-02 · tag slice/S16

## Goal

After this slice, anyone signed in can print cable labels: two per link, one for each cable end, each with the link ID and both full end labels, as the PRD prints them. They print for typed link IDs, for chosen racks, for a room or for the whole site, as an A4 label-sheet PDF, from the same print page as the rack QR labels.

## Sources

- SLICES.md: S16 entry (printable labels for both ends of each link: link ID plus both full end labels; WF-17, cable tab).
- PRD:
  - FR-14 (cable labels: printable labels for both ends of each link; Should).
  - Labeling convention: the link line printed on both cable ends is `DC01-P01-NT01-FPP42-03 / DC01-P01-IT02-FPP41-01`; link IDs never change; labels follow changes; printed labels always use the full form.
  - Administrator workflows: a re-patch creates a new link with a new ID; Add pod creates planned links that are marked installed later.
  - NFR Performance: any page under 1 second.
  - Open question carried by SLICES.md: label stock or label printer (S10, S16).
- Wireframes: WF-17 Rack QR label sheet (print):
  - the "Rack QR labels | Cable labels" tabs at the top of the print settings;
  - the cable label preview: `L0298` / `DC01-P03-NT01-FPP36-01 /` / `DC01-P03-IT07-FPP41-01`;
  - note 3: cable labels use the same page; link ID plus both full end labels, one label per cable end;
  - note 2: the label stock still needs choosing.
- Design: `design-system-decisions.md`.
  - Print theme for cable labels: paper #FFFFFF, ink #111827, brand #293896, fiber #C2410C, copper #15803D, rule #9CA3AF.
  - Never colour alone: media and status are written ("Fiber · MPO-24", "Planned").
  - JetBrains Mono for generated labels on screen; Courier in the PDF (built-in font, as S10).
- Data: `data/corrected_links.csv` (377 links, all OK; 189 fiber, 188 copper; longest end label 23 characters).
  - L0298: Fiber, MPO-24, `DC01-P03-NT01-FPP36-01` / `DC01-P03-IT07-FPP41-01`.
  - L0374: Copper, UTP-6, `DC01-TR01-CR01-CPP08-01` / `DC01-TR02-CR01-CPP08-01`.
  - Links per rack: DC01-P03-IT07 8 (L0298 … L0356); DC01-P03-NT01 51; NT01 and IT07 together 55 (4 links join them); DC01-TR01-CR01 29.
  - Links per room (either end in the room): P01–P04 99 each (P03: L0023 … L0372, 6 of them to TR01); TR01 29; TR02 29.
- Builds on:
  - S07: link page `/links/<ID>/` with the "Printed on both cable ends: A / B" line; S07-QA-09 kept "Cable labels" off the link page until S16.
  - S10: rack QR label page `/qr/labels/` and PDF, `labels_sheet.Layout` (placeholder stock in one place), the Print colours, `helvetica_width`, the built-in PDF writer `apps/core/pdf.py`, the selected-racks picker grouped by room.
  - S11: re-patch (new link ID), decommission, add link.
  - S14: Add pod with planned links (75 inside a pod), mark installed.
  - S07 amendment v2: DC01 loaded once per test run.

## Scope

**In**
- **Two labels per link**, one per cable end, in link ID order, End A then End B. Each label carries:
  - the link ID in bold, with a small boxed tag "End A" or "End B" on the same line;
  - the PRD link line in Courier on two lines: `DC01-P03-NT01-FPP36-01 /` then `DC01-P03-IT07-FPP41-01`, the same on both labels;
  - the media and trunk type written out: "Fiber · MPO-24" or "Copper · UTP-6";
  - "Planned" written after the media for a planned link.
  - No QR code and no logo.
- **Choosing the links** (query parameters, also used by the PDF):
  - **Links:** link IDs typed in (`scope=links&links=L0298, L0382`). Commas, spaces or new lines between them; case doesn't matter; repeated IDs print once. Refused with a plain message:
    - unknown ID: "Unknown link ID: L9999.";
    - malformed ID: "X12 is not a link ID (L followed by 4 digits).";
    - decommissioned link: "L0299 is decommissioned; its cable has no labels to print.";
    - planned link without the tick: "L0378 is planned; tick "Include planned links" to print it.";
    - nothing typed: "Enter at least one link ID."
  - **Racks:** every link with an end in the ticked racks (`scope=racks&rack=<id>…`), each link once. "Select at least one rack." if none.
  - **Room:** every link with an end in the room (`scope=room&room=<id>`), including links to other rooms.
  - **Site:** every link.
- **Statuses:** active links print; "Include planned links" (`planned=1`) adds planned links. Decommissioned links never print. When a scope has no links to print: "No links to label in this selection." If it has planned links and the tick is off, the message adds: "Tick "Include planned links" to add the 75 planned links."
- **Start at label position** 1–24, to finish a part-used sheet.
- **Placeholder stock:** A4 portrait, 3 × 8 labels of 63.5 × 33.9 mm, left margin 7.2 mm, top margin 12.9 mm, columns 66.0 mm apart (a common A4 office-label sheet). It is one `Layout` in the code, changed in one place when the client chooses the stock.
- **Print page `/labels/cables/`** (WF-17, Cable labels tab), for every signed-in user:
  - tabs "Rack QR labels" and "Cable labels" at the top of both label pages (the current one marked);
  - print settings: Scope (Links, Racks, Room, Site), the link ID field, the racks grouped by room, the room list, "Include planned links", the stock line "A4 · 3 × 8 labels, 63.5 × 33.9 mm (placeholder until the stock is chosen)", "Start at label position", "Update preview" and "Download PDF";
  - a preview in the Print theme: title such as "Cable labels · DC01-P03-IT07 · 8 links · 16 labels", then the sheets with "Sheet n of m".
- **Label PDF `/labels/cables.pdf`** with the same parameters:
  - A4 pages of 24 labels, text and thin cut guides as vector, built-in fonts;
  - file name `DC01-cable-labels-<scope>-<YYYY-MM-DD>.pdf`: the link ID for one link (`L0298`), `links` for several, the rack label without the site for one rack (`P03-IT07`), `racks` for several, the room code (`P03`) or `site`;
  - a selection error returns 400 with the same message as the page.
- **Ways in:**
  - "Cable labels" on the link page of an active or planned link (`/labels/cables/?scope=links&links=L0298`); none on a decommissioned link;
  - "Cable labels" on the rack elevation, next to "Print QR label" (`?scope=racks&rack=<id>`);
  - the tab on the rack QR label page.
- **Docs:** a "Cable labels" section in `docs/admin-guide.md` (printing after a re-patch, part-used sheets, changing the stock).
- **Change to a shipped QA point:** S07-QA-09 checked that no one sees "Cable labels" on the link page until S16. It now checks that the link page has "Cable labels" for an active link, for administrators and viewers. Noted in the S07 plan; its test changes with this slice.

**Out** (belongs elsewhere)
- Choosing the final label stock or a label printer → client decision; the A4 3 × 8 layout is a placeholder in one place.
- A label-printer file (CSV for label software) or one label per page → not planned until the stock is chosen.
- QR codes or the logo on cable labels → not planned (FR-14 and WF-17 ask for the link ID and both end labels).
- Labels for patch cords and switch or server ports → phase 2.
- Logging prints in the change history → not planned; printing changes no data.
- "Print cable labels" buttons on the site overview and pod views → not planned; the tab covers rooms and the site.
- Read-only API → S17.

## Data and migrations

None. Labels are computed from the links and their current positions each time; nothing is stored. The 377 imported links are unchanged.

## Steps

- [x] **1. Cable label selection.** `apps/catalog/cable_labels.py`:
  - a `CableLabel` (link, end "A" or "B", link ID, both full end labels, media line, planned flag) and a `Selection` read from the query string: scope, link IDs, racks, room, planned, start, errors;
  - the links for each scope in link ID order, each once, active plus planned on request, never decommissioned;
  - the refusal messages listed under Scope;
  - two labels per link, End A then End B; sheets of 24 with the start position.

  Files: `apps/catalog/cable_labels.py`, `tests/slices/test_s16_cable_labels.py`. Done when: QA-01 to QA-06 pass. QA: S16-QA-01, S16-QA-02, S16-QA-03, S16-QA-04, S16-QA-05, S16-QA-06
- [x] **2. Label stock layout.** Give `labels_sheet.Layout` separate left and top margins and gaps between labels (default 0, so the rack QR layout stays exactly as it is), and add the cable stock `CABLE_LAYOUT`: A4, 3 × 8, 63.5 × 33.9 mm, left 7.2 mm, top 12.9 mm, column pitch 66.0 mm. Files: `apps/catalog/labels_sheet.py`, tests. Done when: QA-07 passes and the S10 label tests still pass. QA: S16-QA-07
- [x] **3. Cable label PDF.** Draw each label in the Print theme:
  - the link ID in Helvetica-Bold with the boxed "End A/B" tag;
  - the two end-label lines in Courier-Bold, sized to fit the label (never below 7 pt);
  - the media line, with "Planned" for planned links;
  - a thin cut guide.

  Build `pdf_bytes` for the selection and the file name for each scope. Files: `apps/catalog/cable_labels.py`, tests. Done when: QA-08 passes. QA: S16-QA-08
- [x] **4. Print page and PDF download.**
  - Views `cable_labels` (`/labels/cables/`) and `cable_labels_pdf` (`/labels/cables.pdf`): signed in, `require_safe`, `never_cache`; the PDF answers 400 with the message on a selection error.
  - Template `catalog/cable_labels.html` with the settings and the preview, and CSS for the 3 × 8 preview.
  - The "Rack QR labels | Cable labels" tabs as a shared include on both label pages.

  Files: `apps/catalog/{views,urls}.py`, `templates/catalog/{cable_labels,qr_labels}.html`, `templates/includes/label_tabs.html`, `static/css/qr-labels.css`, tests. Done when: QA-09, QA-11 and QA-12 pass. QA: S16-QA-09, S16-QA-11, S16-QA-12
- [x] **5. Ways in.** Add "Cable labels" to the link page (active and planned links) and to the rack elevation buttons. Change the S07-QA-09 test as described under Scope and note the change in the S07 plan. Files: `templates/catalog/{link,rack}.html` (or the templates that hold those buttons), `tests/slices/test_s07_link_trace.py`, `docs/slices/S07-link-detail-and-trace.md`, tests. Done when: QA-10 passes and the S07 tests pass. QA: S16-QA-10
- [x] **6. Admin guide.** Add the "Cable labels" section to `docs/admin-guide.md`:
  - printing for one link after a re-patch or a new link, for a rack, a room or the site;
  - planned links;
  - part-used sheets;
  - where to change the stock once it is chosen.

  Files: `docs/admin-guide.md`. Done when: the section is there and names the page, the four scopes and the stock setting. QA: —
- [x] **7. Hands-on checks.** Look at the page against WF-17, and open the PDF in a viewer and print it. Done when: QA-13 and QA-14 pass when tried locally. QA: S16-QA-13, S16-QA-14

## QA points

Run by ship-slice. Automated points name the exact test or command; manual points give exact steps and the expected result. Unless stated, automated points run on freshly loaded DC01 (377 active links).

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S16-QA-01 | auto | Two labels per link with the PRD text | `pytest -k s16_qa01` | **L0298** gives 2 labels in order: End A, then End B. Each has link ID "L0298", lines `DC01-P03-NT01-FPP36-01 /` and `DC01-P03-IT07-FPP41-01`, and media "Fiber · MPO-24"; they differ only in the tag "End A" / "End B". **L0374** gives `DC01-TR01-CR01-CPP08-01 /`, `DC01-TR02-CR01-CPP08-01` and "Copper · UTP-6". No label says "Planned". | FR-14; Labeling convention (link line); WF-17 note 3 |
| S16-QA-02 | auto | Links typed in | `pytest -k s16_qa02` | `links=l0298 L0001,L0298` gives 2 links (L0001, L0298) and 4 labels. Refused with these messages, and no labels: `L9999` "Unknown link ID: L9999."; `X12` "X12 is not a link ID (L followed by 4 digits)."; empty "Enter at least one link ID."; after decommissioning L0299, `L0299` "L0299 is decommissioned; its cable has no labels to print." | FR-14 |
| S16-QA-03 | auto | By rack | `pytest -k s16_qa03` | Rack DC01-P03-IT07: 8 links, 16 labels on 1 sheet; first label L0298 End A, last L0356 End B. Racks DC01-P03-NT01 and DC01-P03-IT07 together: 55 links (the 4 joining them once each), 110 labels, 5 sheets. No rack ticked: "Select at least one rack." | FR-14; WF-17 note 1 scopes |
| S16-QA-04 | auto | By room and site | `pytest -k s16_qa04` | Room P03: 99 links (first L0023, last L0372, including the 6 to TR01), 198 labels, 9 sheets. Room TR01: 29 links, 58 labels, 3 sheets. Site: 377 links, 754 labels, 32 sheets. | FR-14; WF-17 note 1 scopes |
| S16-QA-05 | auto | Planned and decommissioned links | `pytest -k s16_qa05` | Add pod P05 with its standard links as planned (75 links, L0378 … L0452). Room P05 without the tick: no labels, "No links to label in this selection. Tick "Include planned links" to add the 75 planned links." With `planned=1`: 75 links, 150 labels, each with "Planned" after the media. Site: 377 links without the tick, 452 with it. `links=L0378` without the tick: "L0378 is planned; tick "Include planned links" to print it." After marking DC01-P05-IT01's planned links installed, they print without the tick and without "Planned". Decommissioned links never appear in any scope. | FR-14; S14 planned links |
| S16-QA-06 | auto | Labels follow changes | `pytest -k s16_qa06` | Re-patch L0298, keeping the IT07 end, to spare DC01-P03-NT01-FPP30-04. Rack IT07 still prints 8 links: L0298 is gone, and new link L0378 prints `DC01-P03-NT01-FPP30-04 /` and `DC01-P03-IT07-FPP41-01` on both labels. `links=L0298` is refused as decommissioned. | Labeling convention (labels follow changes; link IDs never change) |
| S16-QA-07 | auto | Label stock layout | `pytest -k s16_qa07` | `CABLE_LAYOUT`: 24 per sheet, each label 63.5 × 33.9 mm. Slot 1's top-left corner is 7.2 mm from the left and 12.9 mm from the top of the A4 page; slot 2 starts 66.0 mm to the right; slot 24 ends at 202.7 mm from the left and 284.1 mm from the top. Start 5 leaves slots 1–4 empty on sheet 1. Start 25 or "x": "Start at a label position from 1 to 24 (left to right, top to bottom)." The rack QR `LAYOUT` boxes are unchanged (slot 0 and slot 11 equal their S10 values). | WF-17 note 2 (placeholder stock) |
| S16-QA-08 | auto | Label PDF | `pytest -k s16_qa08` | `/labels/cables.pdf?scope=racks&rack=<IT07 id>` is `application/pdf`, an attachment named `DC01-cable-labels-P03-IT07-<today>.pdf`. It has 1 page, whose text holds each of the 8 link IDs, "End A" and "End B" 8 times each, and the 16 full end labels. Site scope gives 32 pages. File names: one link `L0298`, two links `links`, two racks `racks`, room `P03`, site `site`. For every one of the 377 links, both end-label lines fit inside the label at 7 pt or more. A selection error (`scope=links&links=L9999`) answers 400 with "Unknown link ID: L9999." | FR-14; Labeling convention (printed labels use the full form) |
| S16-QA-09 | auto | Print page | `pytest -k s16_qa09` | `/labels/cables/?scope=racks&rack=<IT07 id>` shows the tabs "Rack QR labels" (to `/qr/labels/`) and "Cable labels" (marked current) and the settings: Scope (Links, Racks, Room, Site), link IDs, racks by room, room, "Include planned links", the stock line "A4 · 3 × 8 labels, 63.5 × 33.9 mm (placeholder until the stock is chosen)", start 1–24, "Update preview" and "Download PDF" (to `/labels/cables.pdf` with the same query). The preview title is "Cable labels · DC01-P03-IT07 · 8 links · 16 labels", with "Sheet 1 of 1" and 16 labels in the order of QA-03. `/qr/labels/` shows the same tabs with "Rack QR labels" current. With no parameters, the page shows room P01 (99 links). | WF-17 (tabs, settings, preview); FR-14 |
| S16-QA-10 | auto | Ways in | `pytest -k s16_qa10` | As an administrator and as a viewer, the L0298 link page has "Cable labels" linking to `/labels/cables/?scope=links&links=L0298`. After decommissioning L0299, its link page has no "Cable labels". The DC01-P03-IT07 rack page has "Cable labels" linking to `/labels/cables/?scope=racks&rack=<IT07 id>`. S07-QA-09, as changed by this slice, passes. | FR-14; WF-17 note 3 |
| S16-QA-11 | auto | Access | `pytest -k s16_qa11` | Signed out, `/labels/cables/` and `/labels/cables.pdf` redirect to sign-in with `next` kept. A viewer gets 200 on both. A POST to either, as a viewer or an administrator, is refused (403 for a viewer, 405 for an administrator). No rows change. | NFR Security; S01-QA-13 rule |
| S16-QA-12 | auto | Speed | `pytest -k s16_qa12` | On loaded DC01, the site-scope page (754 labels, 32 sheets) and the site-scope PDF each answer in under 1 second. | NFR Performance |
| S16-QA-13 | manual | Page matches WF-17 | 1. Sign in. 2. Open rack DC01-P03-IT07 and choose "Cable labels". 3. Compare with WF-17. 4. Switch to Room P03, then to Links with "L0298, L0374", and update the preview each time. | The tabs, settings and preview match WF-17's layout in the Night theme, with the preview on white. Each label reads like WF-17's preview, plus "End A"/"End B" and the media. Room P03 shows "99 links · 198 labels" on 9 sheets. Links shows 4 labels. | WF-17; FR-14 |
| S16-QA-14 | manual | Printed labels | 1. On the IT07 cable labels page, choose "Download PDF". 2. Open the file in a PDF viewer at 100 %. 3. Print it on plain A4 at actual size. 4. Hold it over an A4 3 × 8 label sheet (or measure). 5. Cut out the L0298 pair. | The file opens without errors; 16 labels on one page. The text is sharp and nothing is cut off or overlaps. The cut guides line up with a 3 × 8 sheet (63.5 × 33.9 mm labels). The two L0298 labels carry the same link line, "End A" and "End B", and "Fiber · MPO-24", readable at arm's length. | FR-14; WF-17 note 2 |

Standard gates (lint, Django checks, migrations check, full test suite) always run as well; they are not listed here.

## Assumptions

- A1 (agreed 2026-12-02): both labels of a link carry the PRD link line word for word, plus a small "End A" or "End B" tag so the installer knows which end each goes on.
- A2 (agreed 2026-12-02): the placeholder stock is A4 3 × 8 labels, 63.5 × 33.9 mm, until the client chooses the stock or a label printer. Changing it means editing one `Layout`.
- A3 (agreed 2026-12-02): links can be chosen by typed link IDs, by rack, by room and for the whole site.
- A4 (agreed 2026-12-02): active links print by default; "Include planned links" adds planned links, marked "Planned"; decommissioned links never print.
- A5: every signed-in user can print cable labels, as with rack QR labels. Printing changes no data and is not logged.
- A6: labels print in link ID order, End A then End B. Each label carries its link ID, so it doesn't matter that a pair can span two rows.

## Open questions

- Label stock or label printer for cable labels: the client still has to decide (as for the rack QR labels). Blocks: no (A2).

## Risks

- The chosen stock may be smaller than 63.5 × 33.9 mm, for example wrap-around cable labels. → The layout is one setting; end labels are at most 23 characters, and QA-08 checks they fit at 7 pt or more.
- 754 labels for the site could be slow to preview. → QA-12 times the site page and the PDF.
- Changing the shipped S07-QA-09. → The change is written in the S07 plan and covered by QA-10.

## Approvals

- 2026-12-02 v1 approved and locked by Abiy

## Amendments

None yet.

## Out-of-plan findings

## Work log

- 2026-12-02 · started
- 2026-12-02 · step 1 · `cable_labels.select` reads scope (links, racks, room, site), typed link IDs (commas, spaces, semicolons or new lines; case-insensitive; repeats once), racks, room, "Include planned links" and start; links in link ID order, each once, active plus planned on request, never decommissioned; the refusal messages of the plan; two `CableLabel`s per link (End A, End B) with the PRD link line on two lines and "Fiber · MPO-24" / "Copper · UTP-6" (+ " · Planned"); sheets of 24 · `apps/catalog/cable_labels.py`, `tests/slices/test_s16_cable_labels.py`
- 2026-12-02 · step 2 · `labels_sheet.Layout` takes an optional label size, left and top margins and gaps (defaults keep the rack QR boxes exactly as before); `CABLE_LAYOUT` A4 3 × 8, 63.5 × 33.9 mm, left 7.2, top 12.9, 2.5 mm between columns · `apps/catalog/labels_sheet.py`
- 2026-12-02 · step 3 · PDF labels in the Print theme: cut guide, link ID 12 pt bold with the boxed End A/B tag, the two end-label lines in Courier-Bold 10 pt (smaller only if needed, never below 7), the media line in the print fiber/copper colour (and written); `pdf_bytes`, `file_name` · `apps/catalog/cable_labels.py`
- 2026-12-02 · step 4 · `/labels/cables/` (settings and preview) and `/labels/cables.pdf` (400 with the message on a selection error); "Rack QR labels | Cable labels" tabs as `includes/label_tabs.html` on both label pages (reusing the admin tab style); preview sheet CSS for 3 × 8 · `apps/catalog/{views,urls}.py`, `templates/catalog/{cable_labels,qr_labels}.html`, `templates/includes/label_tabs.html`, `static/css/qr-labels.css`
- 2026-12-02 · step 5 · "Cable labels" on the link page (active and planned links) and on the rack elevation; S07-QA-09's test and its row in the S07 plan changed as the plan says · `templates/catalog/{link,rack_elevation}.html`, `tests/slices/test_s07_link_trace.py`, `docs/slices/S07-link-detail-and-trace.md`
- 2026-12-02 · step 6 · admin guide: "Cable labels" written as a subsection (`###`) of "QR labels", because the shipped S15-QA-11 fixes the guide's list of `##` sections; re-patch step 4 points to it · `docs/admin-guide.md`

- 2026-12-02 · step 7 · tried locally on the development build. QA-13: rack IT07 → "Cable labels" opens the page with the tabs (Cable labels current), the settings and the stock line; the preview "Cable labels · DC01-P03-IT07 · 8 links · 16 labels" on one white sheet, pairs End A/End B, L0382 (re-patched this morning) in place of L0298; room P03 "99 links · 198 labels" on 9 sheets; Links "L0298, L0374" refused ("L0298 is decommissioned …", right for this data), "L0382, L0374" gives 4 labels. QA-14: the IT07 PDF (`DC01-cable-labels-P03-IT07-2026-12-02.pdf`, 1,996 bytes) opens in the browser's PDF viewer at 100 %, text sharp, nothing cut off or overlapping; rendered at 150 dpi, the cut lines are at 7.2–70.7, 73.2–136.7 and 139.2–202.7 mm across and every 33.9 mm down from 12.9 mm, as an A4 3 × 8 sheet. Printing on paper is for the ship run
- 2026-12-02 · dry run (`.git/s16-run1.log`): ruff check and format clean (138 files), `check` no issues, no migration changes, S16 points 12 passed, full suite 282 passed
- 2026-12-02 · ready

## QA record

### QA run 2026-12-02 (plan v1) · PASSED

Log `.git/s16-ship.log`.

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits |
| G1 | gate | pass | only S16 files changed (plus the S07 test and plan note the plan names); secrets check empty; unpushed: plan(S16) lock v1 |
| G2 | gate | pass | ruff check: all checks passed; ruff format: 138 files already formatted |
| G3 | gate | pass | `check` and `check --deploy` with production settings: "System check identified no issues (0 silenced)." |
| G4 | gate | pass | no changes detected |
| G5 | gate | pass | 282 passed in 16 min 57 s |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed." (static files changed) |
| HTTPS | gate | pass | "HTTPS check passed." on the server stack (manifest static files with the new CSS); stack removed with `down -v` |
| Backup, restore | gate | pass | "Backup check passed.", "Restore check passed." |
| S16-QA-01 to S16-QA-12 | auto | pass | 12 passed in 18 s; slowest QA-05 1.3 s, QA-08 0.9 s |
| S16-QA-13 | manual | pass | checked by Claude on the rebuilt development build (Abiy asked Claude to check): rack IT07 → "Cable labels" opens `/labels/cables/?scope=racks&rack=31` with the tabs (Cable labels current), Scope Links/Racks/Room/Site (Racks chosen), the stock line, and a white preview "Cable labels · DC01-P03-IT07 · 8 links · 16 labels" on 1 sheet, labels in End A/End B pairs reading like WF-17's preview plus the tag and media. Room P03: "99 links · 198 labels" on 9 sheets. Links "L0382, L0374" (L0298 was re-patched to L0382 on this data during the S15 ship): 4 labels, L0374 End A/B "Copper · UTP-6", L0382 End A/B "Fiber · MPO-24". On narrow windows the settings sit above the preview, as on the rack QR page |
| S16-QA-14 | manual | pass | checked by Claude (Abiy asked Claude to check), on screen and by measurement, not printed on paper: the IT07 PDF from the running app (`DC01-cable-labels-P03-IT07-2026-12-02.pdf`, 1 page) opens in the browser's PDF viewer at 100 % with sharp text and nothing cut off or overlapping; its 16 cut guides are 63.5 × 33.9 mm, in columns at 7.2, 73.2 and 139.2 mm and rows every 33.9 mm from 12.9 mm (a 3 × 8 A4 sheet); 8 "End A" and 8 "End B"; both L0382 labels carry `DC01-P03-NT01-FPP30-04 /` `DC01-P03-IT07-FPP41-01` and "Fiber · MPO-24"; end lines in Courier-Bold at the full 10 pt |
