# S11 · Connectivity editing

Status: locked
Plan version: 1
Depends on: S07
Locked: 2026-11-25 by Abiy
Shipped: —

## Goal

After this slice, administrators record every connectivity change in the app, through forms that check the rules before saving and ask for a reason every time:
- add a link;
- re-patch a link to a new far end (WF-11);
- decommission a link;
- edit trunk details;
- set a port faulty, reserved or back to normal, with a note;
- override one port's mapping.

A re-patch takes under 2 minutes, and both racks' elevations show the new far end at once. A save onto an occupied position, or with mismatched media, is refused with a plain message. Viewers see no editing controls, and the app refuses any change they attempt.

## Sources

- SLICES.md: S11 entry and its "Done when" (a re-patch takes under 2 minutes, both racks' labels update, occupied or mismatched saves are refused with a clear message).
- PRD:
  - Administrator workflows: re-patch (open the position, Edit link, pick a new far end from spare positions of the same media, reason, save; the old link is decommissioned and a new one created; labels on both racks update); add a link between two spare positions; decommission; edit trunk details (cable ID, length, polarity, install date); set port status and note; override one port's mapping with a reason.
  - Data model rules 1–5 (one active link per position, same media, trunk type fits, not the same panel, overrides, nothing hard-deleted).
  - Go-live acceptance:
    - "Saving a link onto an occupied position, or with mismatched media, is refused with a clear message."
    - "An administrator re-patches a link in under 2 minutes, and the change log shows before and after."
    - "A viewer cannot change any data."
  - Success measure: a re-patch recorded in under 2 minutes.
  - NFR Performance: under 1 second.
- Wireframes:
  - WF-11 Re-patch link, notes 1–5:
    1. Three steps (new far end, reason, review), under 2 minutes.
    2. Only spare positions of the same media are offered.
    3. The reason is mandatory.
    4. The review shows exactly what happens.
    5. The database refuses anything that slips through, with a plain message.
  - WF-16 note 4: administrators set a port faulty at the rack, from the phone position page, with a mandatory reason.
- Design: `design-system-decisions.md`.
  - Blue primary buttons for actions.
  - Every state encoded with more than colour.
  - Controls 36 px on desktop and 48 px on touch.
- Data: `data/corrected_links.csv` and the loaded DC01.
  - L0298 joins DC01-P03-NT01-FPP36-01 (end A) and DC01-P03-IT07-FPP41-01 (end B), fiber MPO-24.
  - The 14 spare fiber positions: FPP30-04 on NT01 and NT02 of P01–P04, and FPP13-02 to -04 on TR01-CR01 and TR02-CR01. There are no spare copper positions.
  - DC01-P03-NT01-FPP30-03 carries L0306.
  - After the import, the next link ID is L0378.
- Builds on:
  - S01: the administrator role; `ViewerWriteGuardMiddleware` refuses every write from a non-administrator; `admin_required` for admin-only pages.
  - S02: `create_link`, `decommission_link`, `set_port_condition`, `add_port_override`, `find_position`, history with a required reason (`change_reason`), and database rules raising named constraints (`catalog_link_position_free`, `catalog_link_same_media`, `catalog_link_trunk_fits`, `catalog_link_same_panel`, `catalog_link_distinct_ends`, `catalog_override_*`).
  - S03: `imports.services.explain`, plain messages for rule refusals.
  - S04 to S07: rack elevation, panel page with port detail, link page, trace.
  - S10: phone position page, whose "Set port status" was deferred to S11.
  - S07 amendment v2: DC01 loaded once per test run.

## Scope

**In**
- **Plain rule messages** (`apps/catalog/rules.py`): one place that turns a database refusal into a sentence naming the positions and link involved, shared by every form. For example:
  - "DC01-P03-NT01-FPP30-03 already has an active link (L0306)."
  - "DC01-P01-NT01-CPP09-01 is a copper position; this is a fiber link."
  - "Both ends are on the same panel (DC01-P03-IT07-FPP41)."
- **Spare position picker:** lists spare positions of one media in rack order, with full labels and a text filter, leaving out positions on a given panel. It is used by the re-patch and add-link forms (WF-11 note 2).
- **Re-patch** (`/links/<id>/repatch/?keep=<position label>`), WF-11:
  - The form shows the position that stays; from the link page the administrator chooses which end stays.
  - Step 1, new far end: from the picker.
  - Step 2, reason.
  - Step 3, review: the old link with "Decommissioned. <old far end> becomes spare." and the new pair with "New link ID. Labels update on both racks."
  - Save decommissions the old link and creates the new one in one transaction. The new link copies the trunk type, cable ID, length, polarity, install date and note; port overrides are not copied.
  - Any refusal shows the plain message and saves nothing.
- **Add a link** (`/links/new/?a=<position label>`): end A from a spare position, end B from the picker (same media, not the same panel), status active or planned, optional trunk details, reason, save. The new link gets the next link ID.
- **Decommission** (`/links/<id>/decommission/`): review of both positions becoming spare, reason, save. The link stays in history and its page shows "Decommissioned".
- **Edit trunk details** (`/links/<id>/details/`):
  - Fields: cable ID, length in metres (0.1–9,999.9), MPO polarity method, install date (not in the future) and note.
  - Reason required. Only for planned and active links.
- **Set port status** (`/ports/<port label>/status/`):
  - Normal, faulty or reserved, with a note and a reason.
  - Reached from the panel page's port detail and from the phone position page (WF-16 note 4).
  - The phone version uses 48 px controls.
- **Override one port's mapping** (`/links/<id>/override/`): A port → B port within the trunk's range, with a reason. Refusals (port out of range, port already overridden) use plain messages. Existing overrides are listed.
- **Ways in, for administrators only:**
  - "Re-patch", "Decommission", "Edit details" and "Override a port" on the link page.
  - "Edit link" on the position cards and panel position blocks of a used position; "Add link" on a spare one.
  - "Set port status" in the port detail and on the phone position page.
  - Viewers see none of these.
- **Viewers refused:** every edit page returns 403 to viewers on GET and POST, and changes nothing.

**Out** (belongs elsewhere)
- Change log page, before/after view and revert → S12 (S11 writes the history rows S12 shows)
- Removing or changing an existing port override (overrides are never deleted; this needs a model change) → open question, not planned here
- Moving panels and adding racks, pods or templates → S14
- Bulk changes → S03 bulk import (already shipped)
- Planned links becoming active from a pod template → S14
- Cable labels for the new link → S16

## Data and migrations

None. The forms use the existing models and services; the database rules from S02 stay the final check. The 377 imported links change only when an administrator edits them; the tests roll their changes back.

## Steps

- [ ] **1. Plain rule messages and edit services.** `apps/catalog/rules.py`:
  - `explain(exc, *, link, a, b)` gives a plain sentence for each named rule refusal, plus a generic one for anything else.
  - Services `repatch_link(link, keep, new_far)` (decommission and create in one transaction, details copied), `edit_link_details(link, **fields)` (live links only) and `set_port_status(port, condition, note)`, each needing a reason.
  - Unit tests for each message.

  Files: `apps/catalog/rules.py`, `apps/catalog/services.py`. Done when: QA-02 passes at service level. QA: S11-QA-02
- [ ] **2. Spare position picker.** `spare_positions(media, *, exclude_panel=None, query="")`, in rack order with full labels, filtered by any part of the label, in a fixed number of queries; and the template partial that lists them as radio choices. Files: `apps/catalog/editing.py`, `templates/catalog/_spare_picker.html`. Done when: QA-03 passes. QA: S11-QA-03
- [ ] **3. Re-patch form.** `/links/<id>/repatch/`:
  - choice of the end that stays, the picker, the reason, and a review section built from the chosen position;
  - save with plain refusals;
  - a redirect to the new link's page with a message.

  Files: `apps/catalog/{views,urls,editing}.py`, `templates/catalog/link_repatch.html`, `static/css/editing.css`. Done when: QA-01, QA-04 and QA-05 pass. QA: S11-QA-01, S11-QA-04, S11-QA-05
- [ ] **4. Add link form.** `/links/new/?a=<label>`: end A, end B from the picker, status, optional details, reason, save, refusals. Files: `apps/catalog/{views,urls}.py`, `templates/catalog/link_add.html`. Done when: QA-06 passes. QA: S11-QA-06
- [ ] **5. Decommission form.** `/links/<id>/decommission/`: review, reason, save; only live links. Files: `apps/catalog/{views,urls}.py`, `templates/catalog/link_decommission.html`. Done when: QA-07 passes. QA: S11-QA-07
- [ ] **6. Edit trunk details form.** `/links/<id>/details/`: fields with validation, reason, save; the link page shows the new values. Files: `apps/catalog/{views,urls}.py`, `templates/catalog/link_details.html`. Done when: QA-08 passes. QA: S11-QA-08
- [ ] **7. Set port status (desktop and phone).** `/ports/<port label>/status/`: condition, note, reason; the phone version through the phone base template with 48 px controls; returns to where it was opened from. Files: `apps/catalog/{views,urls}.py`, `templates/catalog/port_status.html`, `static/css/editing.css`. Done when: QA-09 passes. QA: S11-QA-09
- [ ] **8. Port override form.** `/links/<id>/override/`: A port, B port, reason, the existing overrides; plain refusals; the link page's port mapping reflects it. Files: `apps/catalog/{views,urls}.py`, `templates/catalog/link_override.html`. Done when: QA-10 passes. QA: S11-QA-10
- [ ] **9. Ways in and viewers refused.**
  - Admin-only buttons on the link page, the position cards (elevation), the panel position blocks, the port detail and the phone position page.
  - Every edit URL returns 403 to viewers on GET and POST.

  Files: `templates/catalog/{link,_position_card,_position_block,_port_detail,phone_position}.html`. Done when: QA-11 passes. QA: S11-QA-11
- [ ] **10. Speed.** Query count and response time for the re-patch page (picker with all 14 spare fiber positions), the re-patch save, and the add-link page. Files: `tests/slices/test_s11_editing.py`. Done when: QA-12 passes. QA: S11-QA-12
- [ ] **11. Visual and timed check.**
  - Compare the re-patch form with WF-11 in the browser.
  - Time a re-patch from opening the position to saving.
  - Set a port faulty on the phone page at 360 px.

  Done when: QA-13 and QA-14 pass when tried locally. QA: S11-QA-13, S11-QA-14

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s11_editing.py` and run with `docker compose run --rm app pytest -k s11_qaNN`, on loaded DC01 (built and imported once per run, S07 amendment v2).

Forms post as `abiy.admin` unless stated. Every change inside a test is rolled back after it.

"History row" means the model's change history (django-simple-history) with the user and the reason; S12 builds the page that shows it.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S11-QA-01 | auto | Re-patch L0298 keeping the IT07 end | `pytest -k s11_qa01` | **Request:** POST `/links/L0298/repatch/?keep=DC01-P03-IT07-FPP41-01` with far end DC01-P03-NT01-FPP30-04, reason "Moved to spare FPP30-04", and confirm. **Links after:** L0298 is decommissioned; a new link L0378 (active, fiber, MPO-24, cable ID and other details copied) joins DC01-P03-IT07-FPP41-01 and DC01-P03-NT01-FPP30-04. **Elevations:** the NT01 elevation shows FPP30-04 → "IT07 · FPP41-01" and FPP36-01 as spare; the IT07 elevation shows FPP41-01 → "NT01 · FPP30-04". **Utilisation:** fiber positions used stay 378. **Response:** a redirect to `/links/L0378/` with "Re-patched: L0298 decommissioned, L0378 created". **History:** rows for both links, with the user `abiy.admin` and the reason. | SLICES S11 "Done when"; PRD re-patch workflow; go-live acceptance (re-patch, before/after) |
| S11-QA-02 | auto | Refusals with plain messages, nothing saved | `pytest -k s11_qa02` | Re-patch L0298 keeping the IT07 end, sent straight as POSTs that bypass the picker. Each returns 400 with its message, and L0298 stays active with no new link: **occupied:** far end DC01-P03-NT01-FPP30-03 gives "DC01-P03-NT01-FPP30-03 already has an active link (L0306)."; **mismatched media:** far end DC01-P01-NT01-CPP09-01 gives "DC01-P01-NT01-CPP09-01 is a copper position; this is a fiber link." (the media rule is checked before the occupied rule); **same panel:** DC01-P03-IT07-FPP41-02 gives "Both ends are on the same panel (DC01-P03-IT07-FPP41)."; **unknown label:** gives "No trunk position DC01-P03-NT01-FPP99-01."; **no reason:** gives "Give a reason for the change." The same messages come from `rules.explain` for each named database rule. | Go-live acceptance (occupied or mismatched refused with a clear message); WF-11 note 5 |
| S11-QA-03 | auto | Spare position picker | `pytest -k s11_qa03` | **Fiber:** the picker for the L0298 re-patch offers exactly the 14 spare fiber positions in rack order, from DC01-P01-NT01-FPP30-04 to DC01-TR02-CR01-FPP13-04, with no used and no copper position. **Filter:** "P03" shows 2 (DC01-P03-NT01-FPP30-04, DC01-P03-NT02-FPP30-04) and "TR02" shows 3. **Copper:** a copper link's picker says "No spare copper positions on site" and offers none. **Same panel:** a spare position on the kept end's panel is left out. | WF-11 note 2; PRD re-patch step 2 |
| S11-QA-04 | auto | Re-patch form steps and review | `pytest -k s11_qa04` | **Step 1:** GET `/links/L0298/repatch/` shows "Re-patch link L0298", both ends to choose as the one that stays, and "Cancel" back to the link page. **Review:** with keep DC01-P03-IT07-FPP41-01 and far end DC01-P03-NT01-FPP30-04 the review shows "Old" P03-IT07-FPP41-01 ↔ P03-NT01-FPP36-01 "Decommissioned. FPP36-01 becomes spare." and "New" P03-IT07-FPP41-01 ↔ P03-NT01-FPP30-04 "New link ID. Labels update on both racks."; nothing is saved before confirm. **Not allowed:** a decommissioned link's re-patch page returns 404. | WF-11 notes 1, 3, 4 |
| S11-QA-05 | auto | Re-patch keeping end A | `pytest -k s11_qa05` | Re-patching L0298 with keep DC01-P03-NT01-FPP36-01 and new far end DC01-P04-NT01-FPP30-04 creates L0378 joining DC01-P03-NT01-FPP36-01 and DC01-P04-NT01-FPP30-04, and DC01-P03-IT07-FPP41-01 becomes spare. A port override on L0298 (A-P07 → B-P08) is not copied to L0378. | PRD re-patch workflow; Assumption A2 |
| S11-QA-06 | auto | Add a link | `pytest -k s11_qa06` | **New link:** from spare DC01-P01-NT01-FPP30-04, POST `/links/new/` with end B DC01-P02-NT01-FPP30-04, status planned, cable ID "C-NEW-1" and reason "New uplink" creates L0378 (fiber, MPO-24, planned, cable C-NEW-1). Both positions then count as used in the utilisation report (fiber 380 / 392). **Refusals with plain messages, nothing created:** end A already used (DC01-P01-NT01-FPP30-03, L0027), end B the same position, or a missing reason. | PRD add a link; data model rules |
| S11-QA-07 | auto | Decommission | `pytest -k s11_qa07` | POST `/links/L0298/decommission/` with reason "Cable removed" sets L0298 to decommissioned. DC01-P03-NT01-FPP36-01 and DC01-P03-IT07-FPP41-01 become spare (both elevations, and the utilisation spare list grows to 16). The link page shows "Decommissioned" and no edit buttons, and its history row has the reason. Decommissioning again returns 404. No reason gives 400 with "Give a reason for the change." | PRD decommission; rule 5 |
| S11-QA-08 | auto | Edit trunk details | `pytest -k s11_qa08` | POST `/links/L0298/details/` with cable ID "C-0298", length "12.5", polarity "Method B", install date 2026-11-20, note "Re-terminated" and reason "Audit" saves all five. The link page shows them in place of "—". **Refused, nothing saved:** length "0" or "abc", an install date tomorrow, or no reason. A decommissioned link's details page returns 404. | PRD edit trunk details; S07 A4 |
| S11-QA-09 | auto | Set port status | `pytest -k s11_qa09` | POST `/ports/DC01-P03-IT07-FPP41-01-P07/status/` with condition faulty, note "Dirty connector" and reason "Inspection" makes P07 faulty with that note: the panel page port is "faulty ×" and the phone position page shows "faulty". Setting it back to normal makes it "in use" again. **Phone form:** the version opened from the phone page (`?from=phone`) uses the phone layout and returns to `/r/<IT07 id>/FPP41-01/`. **Errors:** an unknown port label returns 404; no reason gives 400. | PRD set port status; WF-16 note 4 |
| S11-QA-10 | auto | Override one port's mapping | `pytest -k s11_qa10` | POST `/links/L0298/override/` with A port 7, B port 8 and reason "Core 7 damaged" adds the override: the link page port mapping shows A-P07 → B-P08, and on IT07 FPP41-01, P08 traces to NT01 FPP36-01 P07. **Refused with plain messages:** B port 13 gives "Ports in this trunk are numbered 1 to 12.", A port 7 again gives "A-P07 already has an override on L0298.", and no reason is refused too. | PRD override one port; data model rule 4 |
| S11-QA-11 | auto | Ways in; viewers refused | `pytest -k s11_qa11` | **As `abiy.admin`:** the L0298 link page links to Re-patch, Decommission, Edit details and Override; the IT07 elevation card FPP41-01 links to "Edit link" (re-patch keeping FPP41-01); NT01 FPP30-04 (spare) links to "Add link"; the panel port detail and the phone position page link to "Set port status". **As `tech.viewer`:** none of these buttons appear. **Refused:** GET and POST on every edit URL (repatch, new, decommission, details, override, port status) return 403, and L0298, its details and P07 are unchanged. | Go-live acceptance (a viewer cannot change any data); PRD roles |
| S11-QA-12 | auto | Speed | `pytest -k s11_qa12` | The re-patch page for L0298 with the full picker, the re-patch save, the add-link page and the port status page each use at most 25 database queries and take under 1 second. | NFR Performance |
| S11-QA-13 | manual | Re-patch form matches WF-11 and takes under 2 minutes | 1. Sign in as an administrator. 2. Start a timer, open the P03-IT07 elevation from the search, and choose "Edit link" on FPP41-01. 3. Filter the picker to "P03", pick NT01-FPP30-04, enter a reason, review and save. 4. Stop the timer. 5. Open both racks' elevations. | The form looks like WF-11 (three parts, spare fiber positions only, reason required, review saying what happens). The save takes under 2 minutes from opening the position. Both elevations show the new far end at once, and FPP36-01 shows as spare. | SLICES S11 "Done when"; go-live acceptance; PRD success measure |
| S11-QA-14 | manual | Set a port faulty from the phone, and keyboard | 1. At 360 px wide, open the phone position page for P03-IT07 FPP41-01 as an administrator. 2. Choose "Set port status" for P07, set it faulty with a note and a reason, save. 3. Use Tab only through the re-patch form. | Phone form controls are at least 48 px with nothing cut off; after saving, P07 shows × and "faulty" on the phone page. Every control in the re-patch form is reachable with the blue focus ring, and error messages are announced in the form. | WF-16 note 4; design (touch 48 px, focus) |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1: Re-patch keeps one end and moves the other, as the PRD workflow describes (open a position, pick a new far end). Opened from a position, that position stays; opened from the link page, the administrator chooses which end stays.
- A2: The new link from a re-patch copies the old link's trunk type, cable ID, length, polarity, install date and note, because it is usually the same cable moved. Port overrides are not copied; they belong to the old link's ports. An administrator can change the details afterwards.
- A3: A re-patch is one transaction: decommission the old link, then create the new one with the next link ID. Both history rows carry the same reason and user.
- A4: "Set port status" sets the stored condition (normal, faulty, reserved) and the note. "In use" and "free" stay derived from the link, as in S02. "Normal" is shown as in use or free, depending on the position.
- A5: Forms are plain server-rendered pages. The picker filter is a GET field, so it works without script.
- A6: Only planned and active links can be re-patched, decommissioned, edited or overridden. A decommissioned link is history.
- A7: Install date can't be in the future. Length is 0.1 to 9,999.9 m, matching the database field (6 digits, 1 decimal).

## Open questions

- Removing or correcting a port override: overrides are never deleted (PRD rule 5), so a wrong override can't be undone in S11. Options: add an "ended" state to overrides (a model change), or let S12's revert end it. Doesn't block S11; to decide before S12.

## Risks

- **Re-patch half done** (old link decommissioned, new link refused). Mitigation: one transaction; QA-02 checks that L0298 stays active after every refusal.
- **Database refusals shown as raw errors.** Mitigation: `rules.explain` maps every named rule to a sentence; QA-02 and QA-10 check the wording.
- **Viewers changing data through a crafted request.** Mitigation: the S01 write guard plus `admin_required` on every edit view; QA-11 tries every URL as a viewer.
- **The picker growing at 10 pods.** Mitigation: one query over spare positions; QA-12 limits time.

## Approvals

- 2026-11-25 v1 approved and locked by Abiy
## Amendments

None yet.

## Out-of-plan findings

## Work log

## QA record
