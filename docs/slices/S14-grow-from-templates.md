# S14 · Grow from templates

Status: shipped
Plan version: 4
Depends on: S10, S11
Locked: 2026-11-28 by Abiy
Shipped: 2026-11-30 · tag slice/S14

## Goal

After this slice, administrators grow the site from templates with no developer involved (PRD goal 3):
- add a rack to a room, with a preview and a capacity check (WF-12);
- add a whole pod (2 network racks and 9 IT racks);
- add a panel to a rack, or move a panel to another U;
- manage rack and panel templates (WF-13).

New racks get their panels, positions, ports, labels and QR code at once. The template's standard links can be created as `planned`. Planned links are then marked installed, one link or a whole rack at a time. Adding a standard IT rack gives 2 panels, 8 positions and 72 ports with correct labels (a go-live criterion).

## Sources

- SLICES.md: S14 entry.
  - Add rack and add pod with a preview and capacity check (WF-12); manage rack and panel templates (WF-13).
  - Planned links are created as `planned`; the new rack gets its QR code.
  - "Done when": adding a standard IT rack creates 2 panels, 8 positions, 72 ports and correct labels (a go-live criterion).
  - Acceptance table: "A viewer cannot change any data" is rechecked in S14.
- PRD:
  - Goal 3: administrators add racks, panels or whole pods from templates, with no developer involved.
  - Roles: administrators add racks, panels and pods and manage templates.
  - Administrator workflows, "Grow the site from templates":
    - rack templates: Standard network rack (FPP at U42–30, CPP at U9–2), Standard IT rack (FPP41, CPP39), Telecom cross-connect (as TR01);
    - panel templates: Fiber 1U with 4 MPO-24 positions (48 ports), Copper 1U with 4 six-port positions (24 ports);
    - add a rack: choose a room, a rack code and a template; panels, positions and ports are created with their labels, plus the rack's QR code; a standard IT rack gets 8 positions and 72 ports;
    - add a pod: 2 network racks and 9 IT racks; the standard dual-homing links can be created as planned, then marked active once installed;
    - manage templates: create and edit; changing a template does not alter racks already built from it.
  - Site topology: the panel layout table (which positions go to IT racks, the partner rack, other pods and the telecom rooms).
  - Labeling: rack codes NT, IT or CR plus two digits; room codes P01–P04 and TR01–TR02; labels follow a panel move and the old ones stay in history.
  - Data model: Rack "template used", Panel "panel template"; rules 1–5; every change asks for a reason.
  - NFR Performance: any page under 1 second. NFR Security: role check on every write.
  - Go-live acceptance: "A standard IT rack from its template creates 2 panels, 8 positions and 72 ports" (S14) and "A viewer cannot change any data" (rechecked).
- Wireframes:
  - WF-12 Add rack or pod, notes 1–5:
    1. Two tabs: add a single rack, or a whole pod.
    2. The rack code is checked against the naming convention and must be unique in its room; the next free code is suggested.
    3. The capacity check comes before saving: with today's data, P03's network racks have no free positions for a 10th IT rack, shown up front, not as a failed save.
    4. The preview comes from the template: a standard IT rack gets 2 panels, 8 positions and 72 ports, plus its own QR code.
    5. Pod numbers come from the templates: 72 dual-homing links plus 3 partner links. Mesh and telecom-room links need spare positions that don't exist yet.
  - WF-12 pod figures: racks 2 network + 9 IT, panels 44, trunk positions 176, ports 1,608, links inside the pod (planned) 75.
  - WF-13 Templates, notes 1–3:
    1. The list on the left and the editor on the right; usage counts show how many racks were built from each template.
    2. A rack template is a list of panels at U positions, each with a panel template, plus the standard link pattern used when planning links.
    3. "Changing a template does not change the n racks already built from it" is said on the screen.
  - WF-13 list: Standard network rack "FPP42–30 · CPP09–02 · used by 8", Standard IT rack "FPP41 · CPP39 · used by 36", Telecom cross-connect "as TR01 · used by 2"; panel templates 48 and 24 ports. Editor rows: "U41 Fiber 1U · 4 × MPO-24 · 01–02 from NT01 · 03–04 from NT02 · Remove", "+ Add panel at U…", Duplicate, Save.
  - WF-02: "Add pod" (admin) on the site overview. WF-03: "Add rack" (admin) on the pod view. WF-04: "Add panel" (admin) on the rack elevation (S04, S05 deferred them to S14).
- Design: `design-system-decisions.md`. Night theme forms as in S11 (reason field, error summary); planned positions marked in words ("Planned"), never colour alone.
- Data: `data/corrected_links.csv` and loaded DC01.
  - 46 racks: 8 network (13 panels, 52 positions, 480 ports each), 36 IT (2 panels, 8 positions, 72 ports each), 2 cross-connect (8 panels, 32 positions, 264 ports each); 192 panels.
  - Every IT-facing pair on the network racks is used: NT01 FPP42–36 and CPP09–05 serve IT01–IT08 (01–02 and 03–04), FPP34-01/02 and CPP03-01/02 serve IT09. Copper is 100 % used; the 14 spare fiber positions are FPP30-04 on the 8 network racks and FPP13-02 to -04 on both CR01.
  - Partner links: NT01 FPP30-03 ↔ NT02 FPP30-03, NT01 CPP03-03/04 ↔ NT02 CPP03-03/04 in each pod (3 per pod).
  - In P01–P04 NT02 serves the IT racks in a rotated order (for example P01 NT02 FPP42-01 ↔ IT06). A new pod uses NT01's order on both network racks (A7).
  - P03-NT01 FPP30-03 carries L0306. The next new link is L0378.
- Builds on:
  - S02: `build_rack`, `build_panel`, `move_panel`, the template models (`PanelTemplate`, `RackTemplate`, `RackTemplateSlot`, seeded by migration 0003), the database rules, labels.
  - S04: the rack elevation (Planned positions shown in words).
  - S05: site overview and pod view.
  - S10: QR codes come from the rack's permanent ID, so a new rack has one at once; phone rack page `/r/<id>/`; label sheets.
  - S11: `add_link`/`create_link` with status planned, rule messages (`rules.explain`), reason field, admin buttons, `admin_required`.
  - S12: change sets (`change_reason` with an action), the change log, revert rules (structure-creating changes are refused).

## Scope

**In**
- **Standard link pattern on panels.**
  - Every template panel and every built panel has a role for each of its positions: none (—), From NT01, From NT02, To an IT rack, To the partner rack, or Other (planned by hand).
  - The text shown on screen is generated from the roles, for example "01–02 from NT01 · 03–04 from NT02".
  - Racks built from a template copy the roles onto their panels. Existing DC01 panels get them from their rack's template.
- **Link planner.**
  - **A new rack's uplinks:** each run of From NT01 positions on a panel takes a block of the same number of spare, consecutive To-an-IT-rack positions of the same media on one panel of NT01 in the same room, searched from the top U down. From NT02 works the same way.
  - **A new pod:** IT01–IT09 take the network racks' IT positions in order; partner positions on NT01 join the same U and position on NT02.
  - Links are planned only if all of them can be planned. Otherwise a capacity message says which network racks and media lack room.
- **Add rack** (`/grow/`, WF-12 "Add rack" tab):
  - room, rack code (the next free code suggested), template, "Create the standard links as planned", reason;
  - a preview (HTMX) with counts, the labels that will be created, the 1 QR code and the planned links or the capacity message;
  - checks: code format, matching role, unique in its room, room type;
  - the new rack opens with a message.
- **Add pod** (`/grow/pod/`, WF-12 "Add pod" tab):
  - pod code (next free suggested), "Create the standard links inside the pod as planned", reason;
  - a preview with racks, panels, positions, ports and planned links, and a note that mesh and telecom-room links are planned by hand;
  - it uses the Standard network rack and Standard IT rack templates as they are at that moment;
  - the new pod opens with a message.
- **Add and move panels** (rack elevation, admin):
  - "Add panel": a free U, a panel template, the role of each position, and a reason;
  - "Move" on each panel: to another free U, with a reason; labels follow, link IDs stay, the old labels stay in history.
- **Templates** (`/templates/`, WF-13):
  - list of rack templates (summary, "used by n") and panel templates (ports);
  - rack template editor: name, role, height, panels (U, panel template, roles per position, Remove), "+ Add panel at U…", Save with a reason; Duplicate; New template;
  - panel template editor: name, media, number of positions; New;
  - the note "Changing a template does not change the n racks already built from it."
- **Mark installed:**
  - "Mark installed" on a planned link (install date, optional and today by default; reason);
  - "Mark planned links installed (n)" on a rack with planned links, after a review of the list.
- **Change log:** actions Add rack, Add pod, Add panel, Move panel, Edit template and Mark installed, each with its subject.
  - Adding racks, pods, panels or templates can't be reverted (S12 rule, with a plain message for templates).
  - Moves, template edits and Mark installed can be reverted.
- **Ways in:**
  - "Add pod" on the site overview, "Add rack" on the pod view, "Add panel" and "Move" on the rack elevation, "Mark installed" on the link page and the rack elevation; all for administrators only;
  - admin tabs Users · Grow · Templates, with "Admin" marked current in the navigation.
- Viewers can open none of these pages and can change nothing.

**Out** (belongs elsewhere)
- Mesh and telecom-room links of a new pod (they need panels on other pods and on CR01) → added by hand with Add link (S11); the preview says so.
- New telecom rooms (TR03), new sites → not planned; Add rack works in existing rooms and Add pod makes pods only.
- Removing racks, panels, rooms or templates (nothing is deleted); retiring a template from the choices → later, if needed.
- Changing the roles of a panel already built → later, if needed (roles are chosen when a panel is added).
- The whole-site Excel grid keeps the old workbook's 4-pod layout (S13); a new pod's racks export through the single-rack grids and the PDFs, which work automatically.
- Printing the new rack's QR label → S10 (works automatically). Cable labels → S16.
- Two-factor sign-in, HTTPS, backups → S15.

## Data and migrations

Migration `0009_grow`:
- `Panel.roles`: an array of position roles (`""`, `nt01`, `nt02`, `it`, `partner`, `other`), one per position. A data step fills it for existing panels from their rack template's slot at the same U (192 panels on DC01). The values come from the PRD panel layout table:
  - network: FPP42, 40, 38, 36 and CPP09, 08, 06, 05 `it ×4`; FPP34 `it, it, other, other`; CPP03 `it, it, partner, partner`; FPP32 and CPP02 `other ×4`; FPP30 `other, other, partner, ""`;
  - IT: FPP41 and CPP39 `nt01, nt01, nt02, nt02`;
  - cross-connect: FPP13 `other, "", "", ""`; FPP11, FPP10, CPP08, 06, 05, 03, 02 `other ×4`.
- `RackTemplateSlot.roles`: the same, seeded on the three standard templates.
- `RackTemplateSlot.active` (default true): a panel removed from a template is marked removed, never deleted. The unique constraint on template and U becomes conditional on `active`.
- `Change.Action` gains `add_rack`, `add_pod`, `add_panel`, `move_panel`, `edit_template` and `mark_installed`.
- The 377 imported links are unchanged. The data step writes no history rows (it describes the existing design and changes no labels).
- (v2) Migration `0010_template_history` (data only): the standard templates seeded in S02 (migration 0003) had no history, so a template edit could not be reverted. It records the 3 rack templates, their 23 panels and the 2 panel templates in history as one change "Edit template · Standard templates" with the reason "Standard templates from the PRD, seeded in S02; recorded in history by migration 0010". Nothing else changes.

## Steps

- [x] **1. Position roles.**
  - Migration 0009: the fields above, the backfill of existing panels and template slots, and the new change actions.
  - `build_rack` and `build_panel` copy roles.
  - A helper turns roles into text ("01–02 from NT01 · 03–04 from NT02").
  - `docs/data-model.md` is updated.
  - (v2) Migration `0010_template_history` records the seeded standard templates in history.
  - (v3) The change log, change drawer, revert page and site overview show "System" for a change with no user instead of failing (`templates/catalog/{history,_change_drawer,history_revert,site}.html`).
  - (v4) The shipped S12-QA-03 check leaves the "Standard templates" change of migration 0010 attached when it clears and regroups history (`tests/slices/test_s12_history.py`, `docs/slices/S12-change-history-and-revert.md`).

  Files: `apps/catalog/{models,services}.py`, `apps/catalog/migrations/0009_grow.py`, `apps/catalog/migrations/0010_template_history.py` (v2), `apps/catalog/growth.py`, `docs/data-model.md`. Done when: QA-01 and QA-19 pass. QA: S14-QA-01, S14-QA-19
- [x] **2. Growth services and the link planner.**
  - `apps/catalog/growth.py`:
    - `suggest_rack_code`, `suggest_pod_code`;
    - `rack_preview` and `pod_preview` (counts, labels, planned links or the capacity message);
    - `add_rack`, `add_pod`, `add_panel`, `move_rack_panel` and `mark_installed`, each inside one change with its action and subject.
  - `change_reason` takes an optional subject.
  - Planned links use S11's `add_link` rule checks.

  Files: `apps/catalog/{growth,history,changes,services}.py`. Done when: the planner cases in QA-04 to QA-06 pass at the service level. QA: S14-QA-04, S14-QA-05, S14-QA-06
- [x] **3. Add rack page.** `/grow/` with the WF-12 "Add rack" tab: form, suggested code, the HTMX preview `/grow/preview/`, checks with plain messages, create, then redirect to the new rack with a message. Files: `apps/catalog/{grow_views,urls}.py`, `templates/catalog/grow.html`, `_grow_preview.html`, `static/css/grow.css`. Done when: QA-02 to QA-05 pass. QA: S14-QA-02, S14-QA-03, S14-QA-04, S14-QA-05
- [x] **4. Add pod page.** `/grow/pod/` with the "Add pod" tab: suggested code, preview figures, the note about mesh and telecom links, create, redirect to the new pod. Files: `apps/catalog/grow_views.py`, `templates/catalog/grow.html`. Done when: QA-06 passes. QA: S14-QA-06
- [x] **5. Add and move panels.** "Add panel" (`/racks/<id>/panels/new/`) and "Move" (`/panels/<id>/move/`) on the rack elevation: free U choices, panel template, roles, reason, checks. Files: `apps/catalog/grow_views.py`, `templates/catalog/{panel_add,panel_move,rack_elevation}.html`. Done when: QA-07 and QA-08 pass. QA: S14-QA-07, S14-QA-08
- [x] **6. Templates list and rack template editor.**
  - `/templates/` with both lists and usage counts.
  - `/templates/racks/<id>/` editor: name, role, height, panel rows with roles, add and remove a panel, Save with a reason.
  - `/templates/racks/new/` and `/templates/racks/<id>/duplicate/`.
  - Checks: name required and unique, U inside the height, one panel per U.

  Files: `apps/catalog/{template_views,urls}.py`, `templates/catalog/{templates,rack_template}.html`, `static/css/grow.css`. Done when: QA-09 and QA-10 pass. QA: S14-QA-09, S14-QA-10
- [x] **7. Panel templates.** `/templates/panels/new/` and `/templates/panels/<id>/`: name, media (sets ports per position and trunk type), positions 1–4. Media and positions are fixed once a rack template uses the panel template. Files: `apps/catalog/template_views.py`, `templates/catalog/panel_template.html`. Done when: QA-11 passes. QA: S14-QA-11
- [x] **8. Mark installed.** "Mark installed" on a planned link (`/links/<id>/install/`) and "Mark planned links installed (n)" for a rack (`/racks/<id>/install/`, with a review of the links); status active and the install date, in one change. Files: `apps/catalog/{grow_views,urls}.py`, `templates/catalog/{link_install,rack_install,link,rack_elevation}.html`. Done when: QA-12 passes. QA: S14-QA-12
- [x] **9. Change log and revert.** The new actions appear with their subjects, can be filtered and open in the drawer. Revert refuses adding structure and templates with plain messages and puts back moves, template edits and Mark installed. Files: `apps/catalog/{changes,revert}.py`, `templates/catalog/history.html`. Done when: QA-13 passes. QA: S14-QA-13
- [x] **10. Ways in, viewers and speed.** Buttons on the site overview, pod view, rack elevation and link page; admin tabs; navigation. Viewer refusal on every new URL; query counts and times. Files: `templates/catalog/{site,room,rack_elevation,link}.html`, `templates/includes/{nav,admin_tabs}.html`, `templates/accounts/users.html`. Done when: QA-14 to QA-16 pass. QA: S14-QA-14, S14-QA-15, S14-QA-16
- [x] **11. Visual check.** Grow and Templates screens against WF-12 and WF-13, and the new rack's QR code on a phone. Done when: QA-17 and QA-18 pass when tried locally. QA: S14-QA-17, S14-QA-18

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s14_grow.py` and run with `docker compose run --rm app pytest -k s14_qaNN`, on loaded DC01 (built and imported once per run). Changes inside a test are rolled back after it.

Writes run as `abiy.admin` with a reason unless stated. Link IDs come from the sequence; on a fresh run the first new link is L0378.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S14-QA-01 | auto | Position roles | `pytest -k s14_qa01` | **Templates:** the Standard IT rack's U41 and U39 slots have roles `nt01, nt01, nt02, nt02`, shown as "01–02 from NT01 · 03–04 from NT02"; the Standard network rack's FPP30 slot has `other, other, partner, ""`, shown as "01–02 other · 03 to the partner rack · 04 —". **Built panels:** DC01-P03-NT01 FPP42 `it ×4`, FPP34 `it, it, other, other`, CPP03 `it, it, partner, partner`, CPP02 `other ×4`; DC01-P03-IT07 FPP41 `nt01, nt01, nt02, nt02`; DC01-TR01-CR01 FPP13 `other, "", "", ""`. All 192 panels have one role per position. **Backfill:** the migration's data function fills a panel whose roles are empty from its rack template's slot at the same U. The 377 links are unchanged. | WF-13 note 2; PRD panel layout |
| S14-QA-02 | auto | A standard IT rack from its template | `pytest -k s14_qa02` | POST `/grow/` with room P03, code IT10, template Standard IT rack, links off, reason "New rack IT10": redirect to the new rack's elevation with "Created DC01-P03-IT10: 2 panels, 8 positions, 72 ports." **Structure:** DC01-P03-IT10 (role IT, 42U, template Standard IT rack) with panels FPP41 and CPP39, positions DC01-P03-IT10-FPP41-01 to -04 and -CPP39-01 to -04 (all spare), 72 ports (48 fiber, 24 copper, all free); first port DC01-P03-IT10-FPP41-01-P01, last DC01-P03-IT10-CPP39-04-P06; FPP41 roles `nt01, nt01, nt02, nt02`. **QR code:** `/r/<IT10 id>/` returns 200 for `tech.viewer`; the P03 QR label sheet lists 12 racks; the site has 47 racks. | Go-live acceptance (standard IT rack: 2 panels, 8 positions, 72 ports, correct labels); SLICES "Done when"; WF-12 note 4; FR-10 |
| S14-QA-03 | auto | Rack code and room checks | `pytest -k s14_qa03` | **Suggestions:** GET `/grow/?room=<P03 id>&template=<Standard IT rack>` suggests IT10; Standard network rack in P03 suggests NT03; Telecom cross-connect in TR01 suggests CR02. **Refusals** (each 400 with the message, nothing created, still 46 racks): code IT07 in P03 → "DC01-P03-IT07 already exists."; IT1 → "Rack code must be NT, IT or CR plus two digits."; NT10 with Standard IT rack → "An IT rack's code starts with IT."; Standard IT rack in TR01 → "IT racks go in a pod; TR01 is a telecom room."; Telecom cross-connect in P03 → "Cross-connect racks go in a telecom room; P03 is a pod."; no reason → "Give a reason for the change." | WF-12 note 2; PRD labeling (rack codes) |
| S14-QA-04 | auto | Capacity check up front | `pytest -k s14_qa04` | The preview `/grow/preview/` for P03, IT10, Standard IT rack, links on, lists no links and shows "Can't plan all links: NT01 and NT02 in P03 have no spare IT positions for fiber or copper. Add panels to the network racks first, or create the rack without links." POST with links on returns 400 with the same message and creates nothing; the same POST with links off succeeds (QA-02). The Standard network rack shows "No standard links to plan for this template: add its links by hand." in place of the links option. | WF-12 note 3 |
| S14-QA-05 | auto | Planned uplinks for a new rack | `pytest -k s14_qa05` | After adding to both DC01-P03-NT01 and DC01-P03-NT02 a Fiber 1U panel at U28 and a Copper 1U panel at U7, all positions "To an IT rack", the preview for IT10 with links lists 8 planned links, and creating it makes L0378–L0385, all `planned`, end A on the network rack: L0378 DC01-P03-NT01-FPP28-01 ↔ DC01-P03-IT10-FPP41-01, L0379 NT01-FPP28-02 ↔ IT10-FPP41-02, L0380 NT02-FPP28-01 ↔ IT10-FPP41-03, L0381 NT02-FPP28-02 ↔ IT10-FPP41-04, then L0382–L0385 the same on CPP07 ↔ CPP39 (copper, UTP-6). The IT10 elevation shows its 8 positions as "Planned". The change log has one change "Add rack · DC01-P03-IT10" listing the 8 links. With only NT01 given panels, the message names "NT02 in P03" and nothing is planned. | WF-12 note 4; PRD add a rack; SLICES "planned links are created as planned" |
| S14-QA-06 | auto | Add a pod | `pytest -k s14_qa06` | **Preview:** GET `/grow/pod/` suggests P05 and shows racks "2 network + 9 IT", panels 44, trunk positions 176, ports 1,608, links inside the pod (planned) 75, and "Mesh and telecom-room links need spare positions there; add them by hand." **Create:** POST code P05, links on, reason → redirect to the pod view of DC01-P05 with "Created DC01-P05: 11 racks, 44 panels, 176 positions, 1,608 ports, 75 planned links." P05 has NT01, NT02 and IT01–IT09; links L0378–L0452 are planned, among them P05-NT01-FPP42-01 ↔ P05-IT01-FPP41-01, P05-NT02-FPP42-01 ↔ P05-IT01-FPP41-03, P05-NT01-FPP34-01 ↔ P05-IT09-FPP41-01, P05-NT01-CPP09-01 ↔ P05-IT01-CPP39-01, P05-NT01-FPP30-03 ↔ P05-NT02-FPP30-03 and P05-NT01-CPP03-04 ↔ P05-NT02-CPP03-04; 72 are NT-IT and 3 NT-NT. The site has 5 pods and 57 racks; the change log has one change "Add pod · DC01-P05". Adding IT10 to P05 with links then gives the capacity message. **Refusals** (400, nothing created): P03 → "DC01-P03 already exists."; P5 → "Pod code must be P plus two digits." | PRD add a pod; WF-12 notes 1 and 5 |
| S14-QA-07 | auto | Add a panel | `pytest -k s14_qa07` | On DC01-P03-NT01, POST `/racks/<id>/panels/new/` with U28, Fiber 1U, roles "To an IT rack" ×4, reason: panel DC01-P03-NT01-FPP28 with positions -01 to -04 (spare) and 48 ports; the elevation shows FPP28 at U28; change "Add panel · DC01-P03-NT01-FPP28". The U choices list only free U (no 30, 32, 34 …). **Refusals** (400, nothing created): U30 → "U30 already has a panel (FPP30)."; U43 → "U43 is outside this 42U rack."; no reason → "Give a reason for the change." | PRD admin role (add panels); WF-04 "Add panel"; WF-12 note 3 |
| S14-QA-08 | auto | Move a panel | `pytest -k s14_qa08` | POST `/panels/<DC01-P03-NT01-FPP30 id>/move/` with U28 and a reason: the panel is FPP28 with the same positions and ports; L0306 keeps its ID and its end reads DC01-P03-NT01-FPP28-03; its history still shows DC01-P03-NT01-FPP30-03; change "Move panel · DC01-P03-NT01-FPP30 → FPP28". Reverting that change puts the panel back at U30 (FPP30-03 again). **Refusal:** moving to U32 → "U32 already has a panel (FPP32)." and nothing moves. | PRD labeling (labels follow a move, old ones kept in history); S11 out-of-scope note |
| S14-QA-09 | auto | Templates list and editor | `pytest -k s14_qa09` | `/templates/` (admin, 200) lists rack templates "Standard network rack · FPP42–30 · CPP09–02 · used by 8", "Standard IT rack · FPP41 · CPP39 · used by 36", "Telecom cross-connect (as TR01) · FPP13–10 · CPP08–02 · used by 2", and panel templates "48 ports" and "24 ports". The Standard IT rack editor shows name, role IT, height 42, rows U41 Fiber 1U and U39 Copper 1U, each with roles "From NT01, From NT01, From NT02, From NT02" and the text "01–02 from NT01 · 03–04 from NT02", "+ Add panel at U…", Duplicate, Save, and "Changing a template does not change the 36 racks already built from it." | WF-13 notes 1–3 |
| S14-QA-10 | auto | Edit, duplicate and create rack templates | `pytest -k s14_qa10` | **Edit:** adding a Copper 1U panel at U37 (roles none) to the Standard IT rack with a reason: the template has 3 panels; DC01-P01-IT01 still has 2 panels and 72 ports; a new IT10 in P03 then gets 3 panels, 12 positions and 96 ports. Removing U37 again marks the slot removed (kept in history) and the next new rack gets 2 panels. **Duplicate:** "Standard IT rack (copy)" with the same 2 panels and roles, used by 0. **New:** "Edge rack", role IT, height 42, no panels yet. **Refusals** (400, nothing saved): a panel at U43 → "U43 is outside a 42U rack."; two panels at U41 → "Two panels at U41."; empty name → "Give the template a name."; name "Standard IT rack" for a new template → "A rack template named Standard IT rack already exists." | PRD manage templates ("does not alter racks already built"); WF-13 |
| S14-QA-11 | auto | Panel templates | `pytest -k s14_qa11` | **New:** "Fiber 1U · 2 × MPO-24", fiber, 2 positions → 24 ports, trunk MPO-24; a rack template panel using it has 2 roles; a rack built with it gets 2 positions. **Edit:** renaming the Fiber 1U panel template works; changing its media or positions → "Fiber 1U is used by rack templates; make a new panel template to change media or positions." and nothing changes. Built panels keep their media and positions. | PRD panel templates; manage templates |
| S14-QA-12 | auto | Mark installed | `pytest -k s14_qa12` | **One link:** on a planned link (L0378, from a planned Add link), POST `/links/L0378/install/` with install date 2026-11-28 and a reason → active, install date 2026-11-28, "L0378 marked installed."; change "Mark installed · L0378". Active L0001 → 404 and nothing changes. **A rack:** after Add pod P05, the DC01-P05-IT01 elevation has "Mark planned links installed (8)"; its review lists the 8 links, and POST makes all 8 active in one change "Mark installed · 8 links". Reverting that change puts them back to planned. | PRD add a pod ("then marked active once installed"); S11 out-of-scope note |
| S14-QA-13 | auto | Change log and revert | `pytest -k s14_qa13` | The change log filtered by action lists "Add rack", "Add pod", "Add panel", "Move panel", "Edit template" and "Mark installed" with their subjects (for example "Add rack · DC01-P03-IT10"). Revert refusals with no change: Add rack → "Change #n created racks, panels or positions, which are never removed, so it can't be reverted."; the same for Add pod and Add panel; a new template → "Change #n created a template, which is never removed, so it can't be reverted." A template edit (rename) reverts to the old name. | FR-13; S12 revert rules |
| S14-QA-14 | auto | Ways in | `pytest -k s14_qa14` | As `abiy.admin`: the site overview has "Add pod" → `/grow/pod/`; the P03 pod view has "Add rack" → `/grow/?room=<P03 id>`; the DC01-P03-NT01 elevation has "Add panel" and a "Move" for each of its 13 panels; a planned link's page has "Mark installed", an active link's page has not; admin pages show tabs Users, Grow and Templates, and "Admin" is marked current on `/grow/` and `/templates/`. As `tech.viewer` none of these buttons or tabs appear. | WF-02, WF-03, WF-04; WF-12, WF-13 |
| S14-QA-15 | auto | Viewers change nothing | `pytest -k s14_qa15` | As `tech.viewer`, GET and POST on every new URL (`/grow/`, `/grow/preview/`, `/grow/pod/`, `/racks/<id>/panels/new/`, `/panels/<id>/move/`, `/templates/` and its editors, `/links/<id>/install/`, `/racks/<id>/install/`) return 403. Afterwards: still 46 racks, 192 panels, the same template rows and no new change in the change log. | Go-live acceptance (a viewer cannot change any data); NFR Security |
| S14-QA-16 | auto | Speed | `pytest -k s14_qa16` | Each of these uses at most 30 database queries and takes under 1 second: `/grow/`, the rack preview, `/grow/pod/`, `/templates/` and the Standard IT rack editor. Adding IT10 takes under 2 seconds; adding pod P05 with 75 planned links under 10 seconds; marking a rack's 8 planned links installed under 2 seconds. | NFR Performance |
| S14-QA-17 | manual | Grow and Templates screens | 1. Sign in as an administrator at 1280 px. 2. Open Admin → Grow, choose P03 and Standard IT rack, tick the links option. 3. Switch to Add pod. 4. Open Admin → Templates and the Standard IT rack. 5. Tab through each form. | Grow matches WF-12: two tabs; the suggested code; the preview updates when the room or template changes (2 panels · 8 positions · 72 ports · 1 rack QR code, the labels list); the capacity message shows before saving. Add pod shows the five figures and the note. Templates matches WF-13: list on the left with usage counts, editor on the right, roles readable as text, the "does not change" note. Night theme, focus visible, nothing told by colour alone. | WF-12 notes 1–5; WF-13 notes 1–3; design |
| S14-QA-18 | manual | A new rack works end to end | 1. On the development build, add rack IT10 to a pod without links (reason "S14 check"). 2. Open its elevation, the Exports PDF and the P03 QR label sheet. 3. Scan IT10's QR code with a phone. | The elevation shows FPP41 and CPP39 with 4 spare positions each; the PDF has the rack; the QR sheet includes IT10; the scan opens IT10's phone page after sign-in. | Go-live acceptance (standard IT rack); FR-10; SLICES "the new rack gets its QR code" |
| S14-QA-19 | auto | (v2) History of the seeded templates | `pytest -k s14_qa19` | One change "Edit template · Standard templates", with the reason "Standard templates from the PRD, seeded in S02; recorded in history by migration 0010", holds one created history row for each of the 3 rack templates, their 23 panels (13 network, 2 IT, 8 telecom) and the 2 panel templates, with their current values (Standard IT rack U41 roles `nt01, nt01, nt02, nt02`). Reverting that change is refused with "Change #n created a template, which is never removed, so it can't be reverted." A later rename of the Standard IT rack reverts to "Standard IT rack" (QA-13). (v3) The change has no user: the change log with period all, its drawer, its revert page and, while it is among the latest changes, the site overview's recent changes return 200 and show "System" as the user. | PRD audit (every change logged); FR-13; S12 revert |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1: Position roles are none, From NT01, From NT02, To an IT rack, To the partner rack and Other. The planner:
  - joins a new rack's From NT01 (NT02) positions to a block of the same number of spare, consecutive "To an IT rack" positions of the same media on one panel of NT01 (NT02) in the same room, searching panels from the top U down;
  - joins partner positions to the same U and position number on the other network rack of the pod;
  - plans all of a rack's or pod's links or none;
  - leaves Other and none to be added by hand.
- A2: Add pod always builds NT01, NT02 (Standard network rack) and IT01–IT09 (Standard IT rack) from those templates as they are at that moment.
- A3: Network and IT racks go in pods; cross-connect racks in telecom rooms.
- A4: Nothing is deleted. A panel removed from a template is marked removed and kept in history; templates are never deleted.
- A5: A panel template's media and number of positions are fixed once a rack template uses it; its name can always change.
- A6: Adding racks, pods, panels or templates can't be reverted (S12 rule). Moves, template edits and Mark installed can.
- A7: In a new pod, NT02 serves IT01–IT09 in the same order as NT01 (IT01 on FPP42-01/02). The rotated NT02 orders of P01–P04 stay as imported.
- A8: Planned links reserve their positions (S02 A1) and show as "Planned" on every page and export.
- A9: Roles are chosen when a panel is added; changing a built panel's roles is not in this slice.

## Open questions

- Should Add pod also plan mesh and telecom-room links when spare positions exist on the other pods and on CR01? — blocks: no (today none exist; they are added by hand).

## Risks

- **Add pod is slow** (11 racks, 1,608 ports and their history in one change). Mitigation: bulk creates as in S03, one change, and a time limit in QA-16.
- **The planner picks surprising positions.** Mitigation: the preview lists every planned link before saving; QA-05 and QA-06 fix exact positions.
- **The manual checks leave a new rack in the development database for good** (nothing is deleted). Mitigation: expected; use a pod and code that won't clash with later checks, and note it in the QA record.
- **Template edits break the standard build** (for example removing U41 from the Standard IT rack). Mitigation: the preview shows exactly what a template builds, and template edits can be reverted.

## Approvals

- 2026-11-28 v1 approved and locked by Abiy
- 2026-11-28 v2 approved by Abiy
- 2026-11-28 v3 approved by Abiy
- 2026-11-30 v4 approved by Abiy

## Amendments

- v2 · 2026-11-28 · The standard templates seeded in S02 (migration 0003) have no history rows, so reverting a template edit found nothing to go back to and S14-QA-13 failed ("Change #n has nothing left to put back"). Migration `0010_template_history` records them in history as one change. A new migration, because 0009 is already applied on the development database. · Step 1 changed (0010 added; done when QA-01 and QA-19 pass) · QA added: S14-QA-19. Data and migrations: 0010 added.
- v3 · 2026-11-28 · The "Standard templates" change of v2 has no user, and the S12 pages that show a change's user fail on such a change (error 500): `default:c.user.username` raises when there is no user. Fixed in `templates/catalog/{history,_change_drawer,history_revert,site}.html` with a safe fallback to "System". · Step 1 changed (the template fix) · QA changed: S14-QA-19 also checks those pages.
- v4 · 2026-11-30 · The shipped S12-QA-03 check clears the change from every history row and expects exactly 4 regrouped changes; since v2 the seeded templates have history too and come back as a fifth. The check now leaves the "Standard templates" change (migration 0010) attached; its expectations are otherwise unchanged. · Step 1 changed · QA changed: S12-QA-03 (in the S12 plan, noted there).

## Out-of-plan findings

- 2026-11-28 · The standard rack and panel templates seeded by migration 0003 (S02) have no history rows, so an edit to them could not be reverted (S14-QA-13). Resolved by amendment v2.
- 2026-11-28 · S12 bug: the change log, drawer, revert page and site overview fail on a change with no user (`default:c.user.username` in a filter argument raises). Blocks S14 (v2's change has no user). Fixed by amendment v3.

## Work log

- 2026-11-28 · started
- 2026-11-28 · step 1 · `PositionRole`, `Panel.roles`, `RackTemplateSlot.roles` and `.active` (conditional unique per U), six new change actions; migration 0009 generated by Django, then the data step `fill_roles` (standard template roles from the PRD table, existing panels from their template, existing history rows given the same roles so a later revert never blanks them); `build_rack`/`build_panel` copy roles (`fit_roles`); roles text helper; `docs/data-model.md` · `apps/catalog/{models,services}.py`, `migrations/0009_grow.py`, `growth.py`
- 2026-11-28 · step 2 · `growth.py`: planner (`plan_rack`, `plan_pod`, blocks of spare "To an IT rack" positions, partner links), `capacity_message`, suggestions, previews, `add_rack`, `add_pod`, `add_panel`, `move_panel`, `mark_installed`, template services; `change_reason` takes a subject and named actions skip reading rows to name the change · `apps/catalog/{growth,history,changes}.py`
- 2026-11-28 · step 3 · `/grow/` Add rack with the HTMX preview `/grow/preview/` (room and template changes reload the form with the next free code; code and links refresh the preview), checks and messages; the default template follows the room type (small helper) · `apps/catalog/grow_views.py`, `templates/catalog/{grow,_grow_preview}.html`, `static/css/grow.css`
- 2026-11-28 · step 4 · `/grow/pod/` Add pod tab with the five figures and the note · same files
- 2026-11-28 · step 5 · Add panel `/racks/<id>/panels/new/` and Move `/panels/<id>/move/`; "Add panel" and per-panel "Move" on the elevation · `grow_views.py`, `templates/catalog/{panel_add,panel_move,rack_elevation}.html`
- 2026-11-28 · step 6 · `/templates/` list and rack template editor, new and duplicate; usage counts; the "does not change" note · `apps/catalog/template_views.py`, `templates/catalog/templates.html`
- 2026-11-28 · step 7 · panel template editor and new; media and positions fixed once used · same files
- 2026-11-28 · step 8 · Mark installed for a link and for a rack (review list) · `grow_views.py`, `templates/catalog/{link_install,rack_install,link}.html`
- 2026-11-28 · step 9 · drawer fields and titles for templates and panel roles; revert refuses new templates and template panels with plain messages · `apps/catalog/{changes,revert}.py`
- 2026-11-28 · step 10 · buttons on the site overview, pod view, rack elevation and link page; admin tabs (`includes/admin_tabs.html`, also on Users); "Admin" current in the navigation on /grow/ and /templates/ · `templates/...`, `static/css/{base,elevation}.css`. Tests: `tests/slices/test_s14_grow.py` (changes made by the tests carry `abiy.admin`, as every change in the app does). Full suite run 3: 256 passed, 1 test fixed (QA-13 looked at the newest "Edit template" row, which was the later "Edge rack")
- 2026-11-28 · step 11 · QA-17 tried locally at 1280 px without saving anything: Grow (P03 suggests IT10; preview "2 panels · 8 positions · 72 ports · 1 rack QR code" and labels; capacity message up front), Add pod figures (P05; 44, 176, 1,608, 75), Templates (counts 8/36/2; roles text), elevation "Add panel" and "Move". Fixed wrapping of position numbers and "Remove" in the template editor (CSS). QA-18 adds a rack for good (nothing is deleted), so it is left to ship time on the development build
- 2026-11-28 · step 1 (v2, v3) · migration `0010_template_history` records the seeded templates as one change "Edit template · Standard templates" (no user); the change log, drawer, revert page and site overview show "System" for a change with no user (`firstof`) · `apps/catalog/migrations/0010_template_history.py`, `templates/catalog/{history,_change_drawer,history_revert,site}.html`, `docs/data-model.md`
- 2026-11-30 · step 1 (v4) · S12-QA-03 leaves the 0010 change attached · `tests/slices/test_s12_history.py`. Full suite run 5: 257 passed, 1 failed (S12-QA-03, fixed by v4); run 6: S12 and S14 points 49 passed; ruff clean; no migration changes
- 2026-11-30 · ready
- 2026-11-30 · QA-17 fix after the failed ship run: the template editor's U field is wide enough for two digits (`.slot-u` 6.5em; also on the new-panel U field) · `static/css/grow.css`, `templates/catalog/templates.html`. Run 7: ruff clean, S14 points 21 passed; checked at 1280 px: U41 and U39 shown in full
- 2026-11-30 · ready

## QA record

### QA run 2026-11-30 (plan v4) · FAILED

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits |
| G1 | gate | pass | only S14 files changed (plus the S12 test and plan note, amendment v4); secrets check empty; unpushed: plan(S14) lock v1, amend v2, v3, v4 |
| G2 | gate | pass | ruff check and format clean (130 files) |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected; migrations 0009_grow and 0010_template_history applied |
| G5 | gate | pass | 258 passed in 38 min 30 s |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed."; grow.css and the admin tabs in base.css served |
| S14-QA-01 to QA-16, QA-19 | auto | pass | 21 passed in 33 s |
| S14-QA-17 | manual | **fail** | checked by Claude as `demo.admin` at 1280 px (Abiy asked Claude to check). Grow matches WF-12: two tabs; choosing P03 suggests IT10; the preview shows "2 panels · 8 positions · 72 ports · 1 rack QR code" and the labels; ticking the links option shows the capacity message before saving; focus ring visible. Add pod shows P05 and the five figures (2 network + 9 IT, 44, 176, 1,608, 75) and the note. Templates: list with usage counts 8/36/2 and the "does not change the 36 racks" note, roles readable as text. **Failure:** in the rack template editor the U field is too narrow (47 px including padding and the number arrows), so U41 and U39 show as "4" and "3", which reads as a different U. |
| S14-QA-18 | manual | not run | it adds a rack to the development database for good; left for the next ship run after the QA-17 fix |

Next: work-slice S14 to widen the U field in the template editor, then ship again.

### QA run 2026-11-30, second run (plan v4) · PASSED

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits |
| G1 | gate | pass | only S14 files changed (plus the S12 test and plan note, amendment v4); secrets check empty; unpushed: plan(S14) lock v1, amend v2, v3, v4 |
| G2 | gate | pass | ruff check and format clean (130 files) |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected; migrations 0009_grow and 0010_template_history applied |
| G5 | gate | pass | 258 passed in 11 min 41 s |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed."; grow.css (with the U field fix) and the admin tabs in base.css served |
| S14-QA-01 to QA-16, QA-19 | auto | pass | 21 passed in 13 s |
| S14-QA-17 | manual | pass | checked by Claude as `demo.admin` at 1280 px (Abiy asked Claude to check). Everything noted in the first run still holds (Grow per WF-12 with the suggested IT10, preview and capacity message before saving; Add pod figures and note; Templates list with counts 8/36/2, roles as text, the "does not change the 36 racks" note; focus ring visible). The failure of the first run is fixed: the U fields are 91 px wide and show U41 and U39 in full. |
| S14-QA-18 | manual | pass | checked by Claude (Abiy asked Claude to check). From the P03 pod view, "Add rack" opened Grow with P03, IT10 and Standard IT rack; with links off and reason "S14 check", "Create rack" opened DC01-P03-IT10 (rack 47) with "Created DC01-P03-IT10: 2 panels, 8 positions, 72 ports." Its elevation shows FPP41 and CPP39 with 4 spare positions each. Export PDF (`DC01-P03-IT10-elevation-2026-11-30.pdf`) passes qpdf, is 1 A4 page and shows FPP41 and CPP39 with 8 spare positions. The P03 QR label sheet lists 12 racks including DC01-P03-IT10. No phone was at hand: IT10's QR code from the sheet was decoded with OpenCV as `http://localhost:8080/r/47/`; signed out, that address goes to the sign-in page with `next=/r/47/`, and signed in it opens the phone page "DC01-P03-IT10 · Phone" with FPP41 and CPP39 and their spare positions. |

No waivers. The development database now has DC01-P03-IT10 (rack 47) from this check.
