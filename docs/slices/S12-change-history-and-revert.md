# S12 · Change history and revert

Status: shipped
Plan version: 2
Depends on: S11
Locked: 2026-11-25 by Abiy
Shipped: 2026-11-28 · tag slice/S12

## Goal

After this slice, anyone signed in can open the change log (WF-10). They can filter it by user, date, rack, link or action, and open any change to see the values before and after. Administrators can revert a change. The revert is itself logged, and it is refused with a plain message if it would break a rule or if something in the change has been changed again since.

Each save is one change in the log: a re-patch is one change touching two links, and an import is one change of 377 links. A wrong port override can now be ended.

## Sources

- SLICES.md: S12 entry. "Done when": every change type from S11 appears with before/after values, and a revert restores the previous state.
- PRD:
  - FR-13 History: a change log filterable by user, date, rack or link; any change can be opened to see before and after (Must).
  - Data model: a change record for every create, edit, decommission or revert, with user, timestamp, object, values before and after, and reason.
  - Rule 5: nothing is hard-deleted.
  - Administrator workflows: "Revert a change from the change log. The revert is itself logged."
  - Roles: viewers read everything and export; only administrators revert.
  - NFR Audit: every change logged and kept for the life of the system. NFR Performance: under 1 second.
  - Go-live acceptance:
    - "An administrator re-patches a link in under 2 minutes, and the log shows before and after" (S11 and S12).
    - "A viewer cannot change any data" (rechecked in S12).
- Wireframes:
  - WF-10 Change history, notes 1–4:
    1. Filter by user, date, rack, link or action.
    2. A reason is mandatory, so the Reason column is never empty.
    3. Selecting a row opens a drawer with before and after side by side.
    4. Revert is for administrators only; a revert is logged as a new change and refused if it would break a rule (for example, the old position is now used).
  - WF-10 also shows "Export CSV" on the log.
  - WF-02 note 4: the site overview shows the last few changes, with "Open history". S05 deferred this to S12 (S05 A6).
  - WF-06 note 6: the link page's history. S07 deferred "Full change log" to S12.
- Design: `design-system-decisions.md`.
  - Before and after are labelled in words, never by colour alone.
  - Blue focus ring; danger style for Revert.
- Data:
  - Loaded DC01 is built with the reason "Initial DC01 build" and imported with "Go-live import" (377 links), both by `abiy.admin`.
  - L0298 joins DC01-P03-NT01-FPP36-01 (end A) and DC01-P03-IT07-FPP41-01 (end B).
  - The 14 spare fiber positions include DC01-P03-NT01-FPP30-04 and DC01-P01-NT01-FPP30-04.
- Builds on:
  - S02: `CatalogHistory` (django-simple-history) on every catalog model, with the user and a required reason from `change_reason`; named database rules; `NeverDeleted` with the no-delete trigger.
  - S03: the import writes one history row per link with the reason "<reason> (import #n, row r)" (S03 deferred import history in the log, and reverting an import, to S12); `build_site`.
  - S07: link page history with before → after (`link_view._changes`).
  - S10: `CatalogSetting` (QR code address) with history.
  - S11: the editing services and forms, `rules.explain` for plain refusals, and the open question on removing a port override, decided here (A1).

## Scope

**In**
- **Change sets.**
  - Every save, however many rows it touches, is one change with a number (#n), user, time, reason, action and object.
  - The action and object are worked out from the rows the change wrote:
    - Build site · DC01
    - Import · 377 links
    - Add link · L0378
    - Re-patch · L0298 → L0378
    - Decommission · L0298
    - Edit trunk details · L0298
    - Set port status · DC01-P03-IT07-FPP41-01-P07
    - Override a port · L0298 A-P07 → B-P08
    - End override · L0298 A-P07 → B-P08
    - QR code address
    - Revert · #12 Re-patch L0298 → L0378
    - Other (anything else)
  - Each change records the racks and links it touched, for the filters. A port status change counts for the link live on that port's position, as on the link page.
  - An import is one change, whatever the per-row reasons.
  - Existing history rows (on databases made before S12) are grouped into changes by a data migration.
- **Ending a port override** (decides the S11 open question).
  - Overrides get an active or ended state.
  - The override page lists each active override with "End", which asks for a reason.
  - Ended overrides stay in history, but port mapping, panel pages, trace and far-end lookups ignore them.
  - Only active overrides must be unique per port.
- **Change log page** `/history/`, for every signed-in user:
  - newest first, 50 per page;
  - columns When, Who, Action, Object, Reason;
  - filters by user, date (last 7, 30 (default) or 90 days, all, or from–to), rack, link ID and action, combinable and kept in the address;
  - "History" in the main navigation.
- **Drawer** (`?change=n`, opens beside the list):
  - the change's user, time and reason, and its objects with each field's before and after side by side;
  - created objects show their values and "Created";
  - racks touched;
  - big changes list the first 50 objects, then "and n more";
  - "Open link" for a change on one link; "Reverted by #m" or "Reverts #k" where it applies;
  - "Revert this change" for administrators.
- **Revert** (administrators), from `/history/<n>/revert/`:
  - a review of what will happen (objects and the values they go back to), a reason, then save;
  - one transaction, logged as a new change "Revert";
  - edited fields go back to their values before the change;
  - a link the change created is decommissioned, and an override it created is ended;
  - a change that created racks, panels, positions or ports (the site build, S14 growth) can't be reverted, with a plain message;
  - refused with a plain message, changing nothing, when:
    - anything in the change has been changed again since (newest first, A2);
    - the result would break a rule, for example the old position now used by another link;
    - the change was already reverted.
  - An import can be reverted under the same rules (A3).
- **Export CSV** of the filtered log (WF-10).
- **Ways in:**
  - "History" in the navigation.
  - "Full change log" on the link page, opening `/history/?link=<id>` in place of S07's placeholder line.
  - "Recent changes" on the site overview (WF-02 note 4): the 5 newest, with "Open history".

**Out** (belongs elsewhere)
- Full data export to Excel/CSV and re-import → S13 (S12 exports only the change log).
- Add rack, add pod and templates; their changes appear in this log under "Other" until S14 names them → S14.
- User account events (create user, roles, password resets) stay in S01's account log on the Users page → not in the catalog change log.
- Retention and backup of the history → S15.

## Data and migrations

- `0007_change_sets`:
  - New model `Change` (`catalog_change`), never deleted (no-delete trigger like the other catalog tables):
    - number = pk, shown as #n;
    - `user`, `created_at`, `reason` (required, database check that it isn't blank), `action`, `subject`;
    - `reverts` (the change it reverts, nullable) and `reverted_by` (the revert of it, nullable);
    - `racks` and `links` (many-to-many, for the filters).
  - Every historical table gets a nullable `history_change` column pointing to its change.
  - `PortOverride.active` (true by default, also on its historical table).
  - The two override uniqueness rules (`catalog_override_unique_a`, `catalog_override_unique_b`) apply to active overrides only.
- `0008_group_history`: a data migration that groups history rows without a change into changes:
  - import rows by their import number;
  - other rows by the same user and reason, written within 60 seconds of each other;
  - action and object worked out the same way as for new changes.
- Effect on the 377 imported links: none. The links are unchanged; their history rows gain a change (the import).
- `docs/data-model.md`: rows for `Change` and `PortOverride.active`.

## Steps

- [x] **1. Change sets.**
  - `Change` model and migration `0007`, plus the `history_change` column on every historical table (through `CatalogHistory`).
  - A change scope opened by the outermost `change_reason`; nested `change_reason` calls join it.
  - The change row is created at the first history row written in the scope and linked to each row.
  - When the scope closes: action, object, racks and links are worked out from the rows (`apps/catalog/changes.py`, a few queries per change).
  - The import opens one scope for its whole commit, and the S11 forms need no change.
  - `docs/data-model.md` rows.

  Files: `apps/catalog/{history,models,changes}.py`, migration, `apps/imports/services.py`, `docs/data-model.md`. Done when: QA-01 and QA-02 pass. QA: S12-QA-01, S12-QA-02
- [x] **2. Group existing history.** Data migration `0008` using a grouping function that can also be run in a test. Files: `apps/catalog/changes.py`, migration. Done when: QA-03 passes. QA: S12-QA-03
- [x] **3. End a port override.**
  - `PortOverride.active` and the active-only uniqueness rules.
  - Mapping, panel page, trace and `far_end_port` read active overrides only.
  - `end_port_override` service; "End" per active override on the override page, with a reason (`/links/<id>/overrides/<override id>/end/`).
  - Ended overrides listed as ended.

  Files: `apps/catalog/{models,services,editing,link_view,panel_view,trace}.py`, `templates/catalog/link_override.html`. Done when: QA-04 passes. QA: S12-QA-04
- [x] **4. Before and after.** For a change, each object it touched with its fields before and after (in words, labels for ends and positions), created objects with their values, the racks touched, and the first 50 objects for big changes. Files: `apps/catalog/changes.py`. Done when: QA-05 passes at service level. QA: S12-QA-05
- [x] **5. Change log page.** `/history/` with the columns, filters (user, period or from–to, rack, link ID, action), pagination and "History" in the navigation. Files: `apps/catalog/{views,urls,changes}.py`, `templates/catalog/history.html`, `static/css/history.css`, `templates/includes/nav.html`. Done when: QA-06 and QA-07 pass. QA: S12-QA-06, S12-QA-07
- [x] **6. Drawer.**
  - `?change=n` opens the drawer beside the list, keeping the filters.
  - The drawer shows before/after side by side, "Open link", "Reverts #k" / "Reverted by #m", and the "Revert this change" link for administrators.
  - Without script it is a section of the same page; with HTMX it opens in place.

  Files: `templates/catalog/_change_drawer.html`, `apps/catalog/views.py`. Done when: QA-05 passes on the page. QA: S12-QA-05
- [x] **7. Revert engine.**
  - Plan a revert: the objects and the values they go back to.
  - Refuse it if anything in the change has a later change, if it was reverted already, or if it created racks, panels, positions or ports.
  - Apply the change's rows newest first in one transaction (links it created are decommissioned, overrides it created are ended), as a change "Revert" linked both ways.
  - Database refusals become plain sentences through `rules.explain`.

  Files: `apps/catalog/revert.py`, `apps/catalog/services.py`. Done when: QA-08 to QA-12 pass at service level. QA: S12-QA-08, S12-QA-09, S12-QA-10, S12-QA-11, S12-QA-12
- [x] **8. Revert page.** `/history/<n>/revert/`: review, reason, "Revert change #n", plain 400 refusals, then a redirect to the log with the new change open and a message; administrators only. Files: `apps/catalog/{views,urls}.py`, `templates/catalog/history_revert.html`. Done when: QA-08 to QA-12 pass through the page. QA: S12-QA-08, S12-QA-09, S12-QA-10, S12-QA-11, S12-QA-12
- [x] **9. Export and ways in.**
  - `/history/export.csv` with the same filters.
  - "Full change log" on the link page.
  - "Recent changes" card on the site overview.

  Files: `apps/catalog/views.py`, `templates/catalog/{_link_history,site}.html`, `static/css/overview.css`. Done when: QA-13 and QA-14 pass. QA: S12-QA-13, S12-QA-14
- [x] **10. Viewers and speed.**
  - Viewers see the log and drawer but no Revert or End buttons, and the revert and end URLs refuse them.
  - Query counts and times for the log, the drawer and the revert review.

  - (v2) The shipped S06-QA-07 check is narrowed to the panel's own content, because "History" is now in the site navigation on every page.

  Files: `tests/slices/test_s12_history.py`, `tests/slices/test_s06_panel.py`, `docs/slices/S06-panel-view.md`. Done when: QA-15, QA-16 and the amended S06-QA-07 pass. QA: S12-QA-15, S12-QA-16
- [x] **11. Visual and acceptance check.** Compare the log and drawer with WF-10 in the browser. Re-patch a link, then find it in the log with before and after, and revert it. Done when: QA-17 and QA-18 pass when tried locally. QA: S12-QA-17, S12-QA-18

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s12_history.py` and run with `docker compose run --rm app pytest -k s12_qaNN`, on loaded DC01 (built and imported once per run). Changes inside a test are rolled back after it.

Forms post as `abiy.admin` unless stated. Change numbers and new link IDs come from database sequences, which are not rolled back with a test. Tests read them before acting; on a fresh run the first new link is L0378. "#a", "#b" below mean the numbers the test's own changes get.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S12-QA-01 | auto | Each save is one change, with action and object | `pytest -k s12_qa01` | **Loaded DC01:** two changes: "Build site" · "DC01" · reason "Initial DC01 build", and "Import" · "377 links" · reason "Go-live import (import #n)", both by `abiy.admin`. Every catalog history row belongs to a change. **Through the S11 forms, each save writes exactly one change** with the user, the reason given and: re-patch L0298 keeping the IT07 end to DC01-P03-NT01-FPP30-04 → "Re-patch" · "L0298 → L0378"; add link DC01-P01-NT01-FPP30-04 ↔ DC01-P02-NT01-FPP30-04 → "Add link" · new link ID; decommission → "Decommission" · "L0298"; trunk details → "Edit trunk details" · "L0298"; P07 faulty → "Set port status" · "DC01-P03-IT07-FPP41-01-P07"; override 7 → 8 → "Override a port" · "L0298 A-P07 → B-P08"; ending it → "End override" · same object; QR code address → "QR code address". A refused save writes no change. | FR-13; PRD change record; SLICES S12 "Done when" |
| S12-QA-02 | auto | Racks and links touched | `pytest -k s12_qa02` | The re-patch change touches racks DC01-P03-NT01 and DC01-P03-IT07 and links L0298 and L0378. The P07 status change touches rack DC01-P03-IT07 and link L0298. The add-link change touches DC01-P01-NT01, DC01-P02-NT01 and the new link only. The import touches all 46 racks (every rack holds a link end) and all 377 links. | FR-13 (filter by rack or link) |
| S12-QA-03 | auto | Existing history grouped | `pytest -k s12_qa03` | With the change cleared from every history row of loaded DC01 plus one re-patch and one trunk-details edit (as on a database made before S12), the grouping gives back: one "Build site" change, one "Import" change of 377 link rows, one "Re-patch" and one "Edit trunk details", with the same users, reasons and objects as QA-01. No history row is left without a change. Changed by S14 amendment v4 (2026-11-30): the "Standard templates" change of S14's migration 0010 stays attached while the other rows are cleared and regrouped. | PRD Audit (every change kept); data migration |
| S12-QA-04 | auto | End a port override | `pytest -k s12_qa04` | With the override L0298 A-P07 → B-P08 ("Core 7 damaged"), POST to its End URL with reason "Core 7 repaired": the override is ended (still in history). The link page mapping shows P07 → P07 with no "Overridden" flag. `far_end_port` of DC01-P03-IT07-FPP41-01-P08 is DC01-P03-NT01-FPP36-01-P08 again. The override page lists it as ended, with no End button. A new override A-P07 → B-P09 can then be added. End without a reason gives 400 "Give a reason for the change." | PRD override one port; S11 open question |
| S12-QA-05 | auto | Drawer: before and after | `pytest -k s12_qa05` | `/history/?change=<re-patch>` shows "Re-patch", user, time, reason "Moved to spare FPP30-04". **L0298:** Status, before Active, after Decommissioned. **L0378:** Created, with End A DC01-P03-NT01-FPP30-04, End B DC01-P03-IT07-FPP41-01, Status Active. Racks DC01-P03-IT07 and DC01-P03-NT01; "Open link" to `/links/L0378/`. The details change shows Cable ID "—" → "C-0298" and Length "—" → "12.5 m". The P07 change shows Condition Normal → Faulty and Note "—" → "Dirty connector". The import's drawer lists 50 links "Created" and "and 327 more". | FR-13; WF-10 notes 2, 3 |
| S12-QA-06 | auto | Change log page | `pytest -k s12_qa06` | As `tech.viewer`, `/history/` returns 200 with "Change history", columns When, Who, Action, Object, Reason, newest first. After a re-patch then a trunk-details edit, the first two rows are "Edit trunk details · L0298" then "Re-patch · L0298 → L0378", each with its reason. No row has an empty reason. With 60 changes in range, page 1 shows 50 rows and page 2 shows the rest. "History" in the navigation is marked current. | FR-13; WF-10 notes 1, 2 |
| S12-QA-07 | auto | Filters | `pytest -k s12_qa07` | With the re-patch and P07 status by `abiy.admin`, and the add link by `second.admin`: **user** `second.admin` shows only the add link; **rack** DC01-P03-IT07 shows the re-patch, the P07 status, the import and the site build, not the add link; **link** L0298 shows the re-patch, the P07 status and the import; **action** "Re-patch" shows only the re-patch; **dates** from tomorrow show none, and "last 30 days" (default) shows all; user plus action combine. Filters stay in the address and in the page links. An unknown rack or link shows "No changes match" rather than an error. | FR-13; WF-10 note 1 |
| S12-QA-08 | auto | Revert trunk details | `pytest -k s12_qa08` | After the details change (C-0298, 12.5, Method B, 2026-11-20, Re-terminated, reason "Audit"), GET `/history/<n>/revert/` lists L0298 with the values it goes back to. POST with reason "Entered on the wrong link" restores all five details to their earlier values (cable ID empty, length none), and redirects to `/history/?change=<m>` with "Reverted change #n". Change #m is "Revert" · "#n Edit trunk details L0298" with that reason. The drawer of #n shows "Reverted by #m", and #m shows "Reverts #n". No reason gives 400 "Give a reason for the change." | PRD revert workflow; WF-10 note 4; SLICES "Done when" |
| S12-QA-09 | auto | Revert a re-patch | `pytest -k s12_qa09` | Reverting the re-patch L0298 → L0378 decommissions L0378 and makes L0298 active again. DC01-P03-NT01-FPP30-04 is spare again, and the NT01 elevation shows FPP36-01 → "IT07 · FPP41-01". Fiber positions used stay 378, with 14 spare. Reverting the revert re-patches again (L0378 active, L0298 decommissioned). | PRD revert; go-live acceptance (re-patch, log before/after) |
| S12-QA-10 | auto | Newest first | `pytest -k s12_qa10` | After the re-patch (#a) and a trunk-details edit on L0378 (#b), reverting #a returns 400 "L0378 has changed since (change #b). Revert that first.", and nothing changes. Reverting #b and then #a succeeds. Reverting #b again returns 400 "Change #b was already reverted (#c)." | A2; WF-10 note 4 |
| S12-QA-11 | auto | Refused when a rule would break | `pytest -k s12_qa11` | After the re-patch (#a), which freed DC01-P03-NT01-FPP36-01, an add link DC01-P03-NT01-FPP36-01 ↔ DC01-P01-NT01-FPP30-04 makes link L-new. Reverting #a returns 400 "DC01-P03-NT01-FPP36-01 already has an active link (L-new)." L0378 stays active, L0298 stays decommissioned, and no change is written. | WF-10 note 4; PRD rules 1–3 |
| S12-QA-12 | auto | Import and site build | `pytest -k s12_qa12` | **Import:** its revert page says "377 links will be decommissioned"; with reason "Test revert" all 377 links are decommissioned (fiber used 0) and one "Revert" change is written; reverting that revert brings all 377 back as active. **Import, after a change:** with L0298's details edited first, the import revert is refused: "L0298 has changed since (change #n). Revert that first." **Site build:** refused: "A site build can't be reverted: racks, panels and positions are never removed." | A3; S03 "reverting an import → S12"; PRD rule 5 |
| S12-QA-13 | auto | Export CSV | `pytest -k s12_qa13` | `/history/export.csv?link=L0298` after the re-patch and details edit: `text/csv`, file name `DC01-history-<date>.csv`. Header `Change,When,Who,Action,Object,Reason,Reverted by`. Rows match the filtered page (details edit, re-patch, import), with an ISO time and the user's full name. A viewer gets the same file. | WF-10 (Export CSV); PRD roles (viewers export) |
| S12-QA-14 | auto | Ways in | `pytest -k s12_qa14` | "History" in the navigation for viewers and administrators. The L0298 link page has "Full change log" to `/history/?link=L0298`, and the S07 placeholder line is gone. The site overview has "Recent changes" with the 5 newest changes (When, Who, Change, Object) and "Open history" to `/history/`. | WF-02 note 4; WF-06 note 6; S05 A6 |
| S12-QA-15 | auto | Viewers can't revert or end | `pytest -k s12_qa15` | As `tech.viewer`: the log and drawer show no "Revert this change" link, and the override page is refused (S11). GET and POST on `/history/<n>/revert/` and POST on the override End URL return 403. No change is written, and L0298, its details and its override are unchanged. | Go-live acceptance (a viewer cannot change any data); PRD roles |
| S12-QA-16 | auto | Speed | `pytest -k s12_qa16` | Each of these uses at most 25 database queries and takes under 1 second: `/history/` (first page, loaded DC01 plus 60 changes); the drawer of the import change; the drawer of a re-patch; the revert review of the re-patch; the re-patch revert save; `/history/export.csv`. | NFR Performance |
| S12-QA-17 | manual | Log and drawer match WF-10 | 1. Sign in as an administrator at 1280 px wide. 2. Open History. 3. Filter Rack DC01-P03-IT07 and Action Re-patch. 4. Open the newest re-patch. 5. Use Tab only through the filters, the rows and the drawer. | The layout matches WF-10: filter bar, columns When, Who, Action, Object, Reason, and a drawer with before and after side by side (labelled in words, not colour only). "Revert this change" is marked Admin. Every control is reachable with the blue focus ring, and the drawer can be closed. | WF-10 notes 1–4; design (focus, not colour alone) |
| S12-QA-18 | manual | Re-patch shows in the log, and revert restores it | 1. As an administrator, re-patch a link from an elevation (S11 form) and note the time. 2. Open History; the re-patch is the first row. 3. Open it, then "Revert this change" with a reason. 4. Open both racks' elevations. | The log row shows the re-patch with the reason. The drawer shows the old link Active → Decommissioned and the new link Created with its ends. After the revert, both elevations show the original far ends again, and the log's first row is "Revert". | Go-live acceptance (re-patch in under 2 minutes, log shows before and after); SLICES "Done when" |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1 (agreed 2026-11-25): port overrides get an active or ended state. An administrator ends a wrong override with a reason, and a revert of "Override a port" ends it. Ended overrides stay in history and no longer affect mapping or trace. This settles the S11 open question.
- A2 (agreed 2026-11-25): changes are reverted newest first. A revert is refused if any object in the change has been changed again since, naming the later change. It is also refused if it would break a rule, or if the change was already reverted. A revert can itself be reverted.
- A3 (agreed 2026-11-25): an import can be reverted under the same rules. Its links are decommissioned, never deleted, and the review states how many. A change that created racks, panels, positions or ports (the site build, S14 growth) can't be reverted.
- A4: one change per save. The outermost `change_reason` (or the whole import commit) is one change. The change's reason is the reason given; the import's per-row reasons stay on the history rows.
- A5: action and object are worked out from the rows a change wrote, so S11's forms and earlier services need no new arguments. A change that fits no known pattern is "Other" with the model and object of its first row.
- A6: a port status change counts for the rack of the port and the link live on its position, matching the link page history (S07 A3).
- A7: everyone signed in sees the log, the drawer and the CSV (viewers read and export, per the PRD roles). Only administrators see and use Revert and End override.
- A8: the default period is the last 30 days, as in WF-10.

## Open questions

- None blocking.

## Risks

- **Revert leaves a half-restored state.** Mitigation: one transaction, applied newest row first, with database rules as the final check; QA-10 and QA-11 check that a refused revert writes nothing.
- **Grouping old history wrongly** (the 60-second window). Mitigation: import rows are grouped by import number, not by time; QA-03 rebuilds the groups of known changes. The production database is loaded after S12, so its history is grouped live.
- **The log slowing down as history grows** (the site build alone writes thousands of rows). Mitigation: the list reads only the change table with indexes on time, user and action; the drawer lists 50 objects at most; QA-16 limits queries and time.
- **Ended overrides still read somewhere.** Mitigation: every place that reads overrides (mapping, panel page, trace, `far_end_port`, editing) filters on active, and QA-04 checks mapping and far end.

## Approvals

- 2026-11-25 v1 approved and locked by Abiy (overrides get an ended state; revert newest first; imports revertible, site build not)
- 2026-11-26 v2 amendment approved by Abiy (shipped S06-QA-07 narrowed to the panel content; step 10 also updates the S06 test)

## Amendments

### v2 · 2026-11-26 · S06-QA-07 narrowed to the panel content (approved)

- **Reason:** the full suite failed on shipped S06-QA-07, which checks that the panel page's text contains no "Edit link", "Set port status" or "History", to guard S06's scope. S12 adds "History" to the main navigation on every page (WF-10), so the word now appears in the top bar of the panel page.
- **Change:** S06-QA-07 keeps its checks but reads only the panel's own content (`<main>`), not the site navigation. "History" in the navigation is checked by S12-QA-14. The old S06 wording is struck through in the S06 plan, not deleted.
- **Steps:** step 10 also updates `tests/slices/test_s06_panel.py` and the S06 plan row. No step added.
- **QA points:** S12 QA points unchanged. S06-QA-07 amended as above.
- **Data:** none. **Effect on work done:** none.

## Out-of-plan findings

- 2026-11-26 · Shipped S06-QA-07 refuses the word "History" anywhere on the panel page, including the new navigation item (see amendment v2, approved).

## Work log

- 2026-11-26 · started
- 2026-11-26 · step 1 · `Change` model (#n, user, time, reason with database check, action, object, `reverts`, racks and links) and migration `0007_change_sets` (generated by Django, plus the no-delete trigger on the change tables); every historical table gets `history_change`, whose column default reads the PostgreSQL setting `catalog.change`, so bulk history rows (the site build) get it too. `change_reason`: the outermost block is one change, created at its first catalog save in the same statement that gives its number to PostgreSQL; nested blocks join it; it runs in the caller's transaction when there is one (its own otherwise), so errors behave as before S12. When it closes, the rows are read once with their racks joined in (`apps/catalog/changes.py`), the action and object are worked out, and one statement writes them, the racks and links, and clears the setting. The import opens one change for its whole commit (`action="import"`); `build_rack` and `build_panel` now keep their bulk rows inside their change · `apps/catalog/{history,models,changes,services}.py`, `apps/imports/services.py`, `docs/data-model.md`
- 2026-11-26 · step 2 · `group_history` and migration `0008_group_history`: import rows by import number, other rows by user and reason within 60 seconds; on the development database it made 7 changes (build site, import rehearsal, S06 port states, and the S11 re-patches and port statuses) · `apps/catalog/changes.py`, migration
- 2026-11-26 · step 3 · `PortOverride.active`, the two uniqueness rules for active overrides only; mapping, panel page, trace, `far_end_port` and the link page read active overrides only; `end_port_override` and "End" with a reason per active override on the override page (`/links/<id>/overrides/<pk>/end/`); ended overrides struck through and labelled "Ended"; the link page history shows State Active → Ended · `apps/catalog/{models,services,editing,link_view,panel_view,trace,urls}.py`, `templates/catalog/link_override.html`, `static/css/editing.css`
- 2026-11-26 · step 4 · `change_detail`: each object with its fields before and after in words (statuses, conditions, lengths, dates, end labels), created objects with their values, the racks touched, the first 50 objects and "and n more"; "Open link" goes to the link the change created, or the one link it changed · `apps/catalog/changes.py`
- 2026-11-26 · step 5 · `/history/`: columns When, Who, Action, Object, Reason, newest first, 50 per page; filters user, period (7, 30 (default), 90 days, all), from–to, rack, link ID, action, kept in the address and the page links; unknown rack or link shows "No changes match"; "History" in the navigation. Small addition: a link's full change log (`?link=` without dates) covers all dates, so "Full change log" on the link page shows the link's whole history · `apps/catalog/history_views.py`, `templates/catalog/history.html`, `static/css/history.css`, `templates/includes/nav.html`
- 2026-11-26 · step 6 · drawer `?change=n` beside the list (works without script): user, time, reason, objects with Before/After columns, racks, "Open link", "Reverts #k" / "Reverted by #m", "Revert this change" (Admin) · `templates/catalog/_change_drawer.html`
- 2026-11-26 · step 7 · revert engine: refuses an already reverted change, a change that created racks, panels, positions or ports ("A site build can't be reverted: …"), and newest first: an object whose values differ from what the change left names the later change (a later change that was itself reverted leaves the values equal, so it doesn't block); applies newest row first in one savepoint as change "Revert"; links it created are decommissioned and overrides ended; database refusals through `rules.explain` · `apps/catalog/revert.py`
- 2026-11-26 · step 8 · `/history/<n>/revert/`: what happens (summary such as "377 links will be decommissioned", objects with Now / After the revert), reason, "Revert change #n", plain 400 refusals, redirect to the new change with "Reverted change #n." · `apps/catalog/history_views.py`, `templates/catalog/history_revert.html`
- 2026-11-26 · step 9 · `/history/export.csv` with the same filters (UTF-8 with BOM, `DC01-history-<date>.csv`); "Full change log" on the link page in place of the S07 line; "Recent changes" card (5 newest, "Open history") on the site overview · `apps/catalog/{history_views,views}.py`, `templates/catalog/{_link_history,site}.html`
- 2026-11-26 · step 10 · tests for QA-01 to QA-16 · `tests/slices/test_s12_history.py`. Interpretations: change numbers and link IDs are read from the sequences; QA-06 edits L0298's details before the re-patch (a decommissioned link can't be edited, S11 A6), so the first two rows are "Re-patch" then "Edit trunk details · L0298"; QA-13's rows are the re-patch, the details edit and the import. Runs: run 2, 27 of 28 (revert save 32 queries); run 3, the full suite showed S11-QA-12 (a re-patch save went from 22 to 32 queries with change sets), S12-QA-16 and S06-QA-07 (amendment v2); change sets were reworked to cost about 3 queries per save (row created at the first save, one closing statement, the caller's transaction reused). Run 4: S06-QA-07, S11 and S12 points 65 of 65; full suite 217 of 218, the failure being S03-QA-15 (a fresh viewer session redirected to sign-in), which passed in run 5 with all 18 S03 points on their own; the run took 3 minutes longer than usual, which fits the PC sleeping while that test built DC01 (sessions last 30 minutes). Lint fixed (import order in the S06 test)
- 2026-11-28 · step 11 · browser check as `demo.admin` at 1280 px: the log and drawer match WF-10 (filter bar; When, Who, Action, Object, Reason; drawer with Before/After columns, Created tag, racks, "Open link" and "Revert this change ADMIN"); Tab reaches skip link, top bar, Export CSV, every filter, Filter, Clear, each row, Close, the object links, Open link and Revert, each with the focus ring. Acceptance: re-patched L0379 from the IT07 elevation to DC01-P04-NT02-FPP30-04 in 23.5 s; it was the first log row (#8) with L0379 Active → Decommissioned and L0380 Created with its ends; reverted it with a reason: "Reverted change #8.", change #9 "Revert · #8 Re-patch L0379 → L0380", IT07 FPP41-01 shows "P04-NT01 · FPP30-04" again and P04-NT02 FPP30-04 is Spare. Site overview shows Recent changes with the 5 newest
- 2026-11-28 · ready

## QA record

### QA run 2026-11-28 (plan v2) · PASSED

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | origin/main has no new commits (S11 and the S12 lock are on GitHub) |
| G1 | gate | pass | only S12 files changed (plus the S06 test and plan row, amendment v2); secrets check empty; unpushed: plan(S12): amend v2 |
| G2 | gate | pass | ruff check and format clean (120 files) |
| G3 | gate | pass | no issues |
| G4 | gate | pass | no changes detected; migrations 0007_change_sets and 0008_group_history applied |
| G5 | gate | pass | 218 passed in 35 min 25 s |
| G6 | gate | pass | dev and prod images built |
| Smoke | gate | pass | "Smoke check passed."; history.css and the override styles in editing.css served |
| S12-QA-01 to QA-16 | auto | pass | 28 passed in 27 s |
| S12-QA-17 | manual | pass | checked by Claude on the shipped build as `demo.admin` at 1280 px (Abiy asked Claude to check): filtered Rack DC01-P03-IT07 and Action Re-patch (3 changes); the layout matches WF-10: filter bar, When/Who/Action/Object/Reason, drawer with Before/After columns labelled in words, "Created" and "Reverted" tags, racks, "Open link"; "Revert this change ADMIN" on change #6 and none on the already reverted #8; Enter on a row opens the drawer; Tab reaches the rows, Close, "Reverted by #9", the object links and Open link with the focus ring; Close shuts the drawer and keeps the filters. |
| S12-QA-18 | manual | pass | checked by Claude (Abiy asked Claude to check): "Edit link" on IT07 FPP41-01 (L0379) → DC01-P04-NT02-FPP30-04 → review → save gave L0381; History's first row was #10 "Re-patch · L0379 → L0381" with the reason; its drawer showed L0379 Status Active → Decommissioned and L0381 Created with End A DC01-P04-NT02-FPP30-04 and End B DC01-P03-IT07-FPP41-01; "Revert this change" with a reason gave "Reverted change #10." and first row #11 "Revert · #10 Re-patch L0379 → L0381"; IT07 FPP41-01 shows "P04-NT01 · FPP30-04" (L0379) again. |

No waivers. The development database now has changes #10 and #11 from this check (L0381 decommissioned, L0379 active).

