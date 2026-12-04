# S18 · Public QR view

Status: shipped
Plan version: 2
Depends on: S10, S11
Locked: 2026-12-04 by Abiy
Shipped: 2026-12-04 · tag slice/S18

## Goal

After this slice, anyone who scans a rack's QR label can see that rack's phone pages without signing in: the same panels, positions, far ends, link IDs, port status and notes that a signed-in viewer sees there, with nothing to edit. A **Sign in** button on those pages lets staff sign in and continue on the same page, with administrators' edit controls. Each QR code carries a random, unguessable code for its rack, so a label opens only its own rack; every other page of the app still needs sign-in.

## Sources

- Change requested by Abiy on 2026-12-04 after exploring the system: "allow anyone to scan and see the QR code; they only see what they scan and they can not make any change", "you can also add a login option". Agreed the same day:
  - signed out, a scan shows what a signed-in viewer sees on the phone pages, read-only, with a Sign in option;
  - each QR carries an unguessable per-rack code (no labels are printed yet).
- PRD:
  - FR-10 (QR pages: one QR per rack; a phone rack page listing panels top to bottom with positions and far ends; any panel, position or port in two taps). This slice changes its "(after sign-in)".
  - FR-11 (labels per room, site or selected racks; the QR survives a rename).
  - Users and roles (only administrators change data); NFR Hosting (internal network only), Security (role check on every write), Performance (under 1 second).
  - Go-live acceptance: "Scanning a rack's QR code on a phone opens that rack's page after sign-in, and any panel in it is one tap away" (still met: the page opens; signing in is no longer needed to view).
- Wireframes: WF-16 QR rack page (phone), notes 1–4 (note 2, sign-in on scan, now applies to signed-in addresses only); WF-17 label sheet (note 4: each QR encodes a permanent rack address).
- Data (loaded DC01):
  - DC01-P03-IT07: "IT rack · 2 panels · 8 of 8 positions in use"; FPP41-01 → far end DC01-P03-NT01-FPP36-01, L0298 active.
  - DC01-P03-NT01: "Network rack · 13 panels · 51 of 52 positions in use"; FPP30-04 spare.
  - 46 racks.
- Builds on:
  - S10: phone pages `/r/<id>/` and `/r/<id>/<position>/` (`phone_rack`, `phone_position`, `phone_base.html`), `qr.rack_url`, `qr.code`, label sheets and PDF, QR code address setting.
  - S11: administrator controls on the phone position page (Edit link, Add link, set port status), shown only to administrators.
  - S01: sign-in for every page unless marked `@login_not_required`; the write guard (viewers' and signed-out writes refused); sign-in with `next`.
  - S14: Add rack and Add pod create racks (they must get a key too).
  - S15 (DC02 for speed); S17 (the API's `phone_url` stays `/r/<id>/`).

## Scope

**In**
- **A QR key per rack.** New field `Rack.qr_key`: 12 random URL-safe characters from `secrets`, unique, never shown in lists.
  - Every existing rack gets one in the migration; racks created later (site build, import, Add rack, Add pod) get one when created.
  - It never changes when a rack is renamed or a panel moves.
- **QR codes use the key.** Each rack's QR code, label preview, label PDF link and "Print QR label" sheet encode `<QR code address>/q/<key>/`, for example `http://192.168.1.20:8080/q/k7Hq2xPz_a9B/`, in place of `/r/<id>/`. The QR code address setting (S10 amendment v2) is unchanged.
- **Public phone pages.**
  - `/q/<key>/` and `/q/<key>/<position>/` (for example `/q/<key>/FPP41-01/`) open without sign-in, read-only (GET only).
  - They show exactly what `/r/<id>/` and `/r/<id>/<position>/` show a signed-in viewer: panels top to bottom, folding and "Jump to U or panel", the media filter, positions with far ends and link IDs, and on a position page its far end, link, the 12 or 6 ports with status and notes.
  - Positions and filters inside the scanned rack stay on `/q/<key>/…`.
  - **Port notes (amendment v2):** the phone position page lists each of its ports that has a note under the port grid, with the port and its status, for example "P07 · Faulty · Dirty connector". This is the same for signed-in and scanning users, on `/r/` and `/q/`.
- **Signed out:**
  - the top bar has a **Sign in** button (`/sign-in/?next=/q/<key>/…`), and no account menu;
  - there are no edit controls;
  - anything outside the scanned rack needs sign-in: the full elevation, the room crumbs, search, the link page, trace, and far-end racks. These links lead to sign-in, then back to the page asked for.
  - The page sends `X-Robots-Tag: noindex, nofollow` and `Referrer-Policy: no-referrer`, and creates no session.
- **Signed in:** the same `/q/` pages show the account menu, and for administrators the S11 edit controls, exactly as on `/r/`.
- **Only what they scan:**
  - an unknown or malformed key, or a position not in that rack, answers the plain "Not found" page (404), the same for every case;
  - `/r/<id>/` and every other page still need sign-in;
  - writes to `/q/` are refused (403 signed out or for a viewer, 405 for an administrator) and change nothing.
- **Docs:**
  - a dated note on PRD FR-10 and on the go-live criterion ("changed 2026-12-04, S18: no sign-in needed to view the scanned rack"), and on `docs/acceptance.md` row 6;
  - "QR labels" in the admin guide: anyone with a label can view that rack; labels carry an unguessable code;
  - WF-16 note 2 now applies to `/r/` only.
- **Changes to shipped QA points** (S10 tests and S10 plan notes; the QR payload is now `/q/<key>/`): S10-QA-01, S10-QA-02, S10-QA-08, S10-QA-09, S10-QA-10 and S10-QA-16 change their expected address from `/r/<id>/` to `/q/<key>/`. S10-QA-07 (signing in keeps the deep link for `/r/<id>/`) is unchanged.

**Out** (not planned)
- Issuing a new key for a rack (for a lost or leaked label). Labels can be reprinted; the key stays.
- Public link pages, trace, elevation, search or the API. These still need sign-in; the API's `phone_url` stays `/r/<id>/`.
- Rate limiting or logging of anonymous views.
- Removing racks added by mistake. DC01-P03-IT10 on the development database is cleaned by a one-off script outside the app (2026-12-04).

## Data and migrations

- `Rack.qr_key` (CharField, 12 characters, unique, default a new random key), also on the historical rack table.
- The migration adds the field as nullable, gives each existing rack its own key in a data step, then makes it unique and required. Data steps write no history rows and no change-log entry.
- No other data changes; the 377 imported links are unchanged.

## Steps

- [x] **1. QR key per rack.**
  - `Rack.qr_key` with its default, and the three-part migration (add, fill, make unique).
  - Checks that site build, import, Add rack and Add pod give new racks keys, and that a rename keeps it.

  Files: `apps/catalog/models.py`, `apps/catalog/migrations/00xx_rack_qr_key.py`, `tests/slices/test_s18_public_qr.py`. Done when: QA-01 passes. QA: S18-QA-01
- [x] **2. QR codes carry the key.**
  - `qr.rack_url(rack, …)` builds `<address>/q/<key>/`; the label page, label PDF, "Print QR label" and the S14 new-rack QR use it.
  - The S10 tests and S10 plan rows listed under Scope change to the new address.

  Files: `apps/catalog/{qr,labels_sheet,views,grow_views}.py`, `tests/slices/test_s10_qr.py`, `docs/slices/S10-rack-qr-pages-and-labels.md`, tests. Done when: QA-02 passes and the S10 tests pass. QA: S18-QA-02
- [x] **3. Public phone pages.**
  - Routes `/q/<key>/` and `/q/<key>/<position>/` (`@login_not_required`, `require_safe`, `never_cache`), sharing the S10 rendering with `/r/` and keeping the rack's own links on `/q/`.
  - The signed-out top bar with **Sign in**; the headers; no session for signed-out visitors.
  - Amendment v2: the port notes list on the phone position page (`templates/catalog/phone_position.html`, `static/css/phone.css`).

  Files: `apps/catalog/{views,urls,phone}.py`, `templates/catalog/{phone_base,phone_rack,phone_position,_phone_positions}.html`, tests. Done when: QA-03, QA-04 and QA-06 pass. QA: S18-QA-03, S18-QA-04, S18-QA-06
- [x] **4. Only what they scan.** Uniform 404 for unknown or malformed keys and for positions outside the rack. Links outside the rack go through sign-in. Writes refused. `/r/` unchanged. Files: `apps/catalog/views.py`, tests. Done when: QA-05 passes. QA: S18-QA-05
- [x] **5. Docs and speed.**
  - The PRD notes, the acceptance note, the admin guide and the WF-16 note.
  - `/q/` pages timed at DC02 size.

  Files: `docs/DC01 Port Mapping Catalog — Product Requirements Document.md`, `docs/acceptance.md`, `docs/admin-guide.md`, tests. Done when: QA-07 and QA-08 pass, and S15-QA-11 still passes. QA: S18-QA-07, S18-QA-08
- [x] **6. Hands-on checks.** A real phone scan while signed out, and the page against WF-16. Done when: QA-09 and QA-10 pass when tried locally. QA: S18-QA-09, S18-QA-10

## QA points

Run by ship-slice. Automated points name the exact test or command; manual points give exact steps and the expected result. Unless stated, automated points run on freshly loaded DC01.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S18-QA-01 | auto | A QR key per rack | `pytest -k s18_qa01` | All 46 racks have a `qr_key` of 12 characters from `[A-Za-z0-9_-]`, all different. Add rack DC01-P03-IT10 and add pod P05: the new rack and the 11 new racks get keys of the same form, all different. Renaming IT07's code (as S10-QA-01 does) keeps its key. The migration fills keys for existing racks and writes no history rows and no change. | FR-11 (permanent); change request 2026-12-04 |
| S18-QA-02 | auto | QR codes carry the key | `pytest -k s18_qa02` | With the QR code address `https://dccatalog.example`, `qr.rack_url(IT07)` is `https://dccatalog.example/q/<IT07 key>/`. The P03 label page's `data-qr` values and the P03 label PDF's link areas are the 11 racks' `/q/<key>/` addresses, in label order. No label or PDF in any scope contains `/r/`. The S10 tests pass with their changed addresses. | FR-10, FR-11; WF-17 note 4 |
| S18-QA-03 | auto | Public rack page, signed out | `pytest -k s18_qa03` | Signed out (new client, no cookies), `/q/<IT07 key>/` answers 200. It shows "DC01-P03-IT07", "IT rack · 2 panels · 8 of 8 positions in use", the same 8 position rows (short labels, far ends, link IDs) as `/r/<IT07 id>/` for `tech.viewer`, and position links `/q/<key>/FPP41-01/` …. NT01 at `/q/<NT01 key>/?open=FPP36&media=fiber` shows the folded panels, FPP36 open and the fiber filter, as on `/r/`. The top bar has "Sign in" linking to `/sign-in/?next=/q/<IT07 key>/`, and no account menu. The answer sets no `sessionid` cookie and has `X-Robots-Tag: noindex, nofollow` and `Referrer-Policy: no-referrer`. | Change request; FR-10; WF-16 notes 1, 3 |
| S18-QA-04 | auto | Public position page, signed out | `pytest -k s18_qa04` | First, as `abiy.admin`, set DC01-P03-IT07-FPP41-01-P07 faulty with note "Dirty connector". Signed out, `/q/<IT07 key>/FPP41-01/` shows "FPP41-01", "Fiber · MPO-24", far end DC01-P03-NT01-FPP36-01, "L0298 · active", 12 ports with P07 "faulty" and its note, as `tech.viewer` sees on `/r/<id>/FPP41-01/`. It has no "Edit link", "Add link" or port-status links, and no "Tap a port to set its status". `/q/<NT01 key>/FPP30-04/` shows "Spare · No link on this position". Amendment v2: under the ports, both pages list "P07 · Faulty · Dirty connector"; ports without a note are not listed. | Change request (same as signed-in, no edit); WF-16 note 4 |
| S18-QA-05 | auto | Only what they scan | `pytest -k s18_qa05` | Signed out: `/q/AAAAAAAAAAAA/`, `/q/<IT07 key minus 1 character>/`, `/q/<IT07 key>/FPP36-01/` (not in IT07) and `/q/<IT07 key>/XYZ/` all answer 404 with the same page text. `/r/<IT07 id>/`, `/links/L0298/`, `/trace/?from=DC01-P03-IT07-FPP41-01`, `/racks/<IT07 id>/` and `/search/?q=IT07` redirect to sign-in. From `/q/<IT07 key>/FPP41-01/`, the "L0298" link and "Trace" lead to sign-in with `next` back to the target. POST, PUT and DELETE to `/q/<IT07 key>/` and `/q/<IT07 key>/FPP41-01/` answer 403 signed out and for `tech.viewer`, and 405 for `abiy.admin`. Link, port and change counts are unchanged. | Change request (only what they scan; no change); NFR Security |
| S18-QA-06 | auto | Signed in on the public address | `pytest -k s18_qa06` | As `tech.viewer`, `/q/<IT07 key>/FPP41-01/` shows the account menu, no "Sign in" button and no edit controls. As `abiy.admin`, it shows "Edit link", and P01 … P12 as port-status links, the same as `/r/<IT07 id>/FPP41-01/`. Signing in from `/sign-in/?next=/q/<IT07 key>/FPP41-01/` returns to that page. | Change request (login option); S11 |
| S18-QA-07 | auto | Docs | `pytest -k s18_qa07` | The PRD's FR-10 row and go-live criterion carry "S18" with the date 2026-12-04. `docs/acceptance.md` row 6 has the S18 note. The admin guide's "QR labels" section mentions viewing without sign-in and `/q/`. S15-QA-11 passes. | NFR Maintainability |
| S18-QA-08 | auto | Speed | `pytest -k s18_qa08` | With DC02 built, signed out: `/q/<DC02-P10-NT01 key>/?open=FPP42`, `/q/<key>/FPP42-01/` and `/q/<DC01-P03-IT07 key>/` each answer in under 1 second with at most 20 database queries. | NFR Performance |
| S18-QA-09 | manual | Real phone scan, signed out | 1. Set the QR code address to the PC's Wi-Fi address (Admin → QR code address → "Use this browser's address"), as in S10-QA-18. 2. Open the P03 label sheet and show or print the DC01-P03-IT07 label. 3. On a phone that is not signed in (or in a private tab), scan it. 4. Tap FPP41-01. 5. Tap "Sign in" and sign in as an administrator. | Step 3 opens the IT07 rack page at once, with no sign-in. Step 4 shows the position with far end, L0298 and 12 ports, and nothing to edit. Step 5 returns to the same position page, now with "Edit link" and tappable ports. | Change request; FR-10 |
| S18-QA-10 | manual | Public page matches WF-16 | 1. In the browser at 360 px wide, signed out, open IT07's and P03-NT01's `/q/` addresses. 2. Use "Jump to U or panel", the media filter and a position. 3. Compare with WF-16. | As WF-16 at 360 px: 16 px text, 48 px rows, no sideways scroll. "Sign in" is plain and reachable in the top bar. Nothing invites editing. | WF-16; design system (touch 48 px) |

Standard gates (lint, Django checks, migrations check, full test suite) always run as well; they are not listed here.

## Assumptions

- A1 (agreed 2026-12-04): signed out, a scanned rack shows the same phone pages as a signed-in viewer sees (port notes included), read-only, with a Sign in button.
- A2 (agreed 2026-12-04): each QR carries an unguessable 12-character key per rack, so a label opens only its own rack; `/r/<id>/` stays for signed-in use ("Phone view" and links inside the app).
- A3: links that leave the scanned rack (other racks, link page, trace, elevation, search) need sign-in, then continue to where the person was going.
- A4: the key is never re-issued in this slice; the labels aren't printed yet, so the first printed labels already carry it.
- A5: the server stays on the bank's internal network (PRD NFR Hosting); the public pages are reachable only there.

## Open questions

- None that block. (If a label is lost or leaked later, re-issuing a rack's key can be a later slice.)

## Risks

- Anyone with a label (or a photo of it) can read that rack's port mapping without an account. → Agreed in the change request; limited to that one rack, on the internal network, read-only.
- Changing the QR address breaks test expectations from S10. → The S10 tests change with this slice and their rows say so; QA-02 checks every label scope.

## Approvals

- 2026-12-04 v1 approved and locked by Abiy
- 2026-12-04 v2 amendment approved by Abiy (show port notes on phone pages)

## Amendments

- v2 · 2026-12-04 · Found while building step 3: the phone position page has never shown port notes, even to signed-in staff (only the desktop panel page does), so S18-QA-04's "and its note" could not be met by "the same as a signed-in viewer sees". Abiy chose to show notes on phone pages. · Scope: port notes on the phone position page, for everyone. · Step 3 changed (adds the notes list). · QA changed: S18-QA-04 (the note line on both `/q/` and `/r/`).

## Out-of-plan findings

## Work log

- 2026-12-04 · started
- 2026-12-04 · step 1 · `Rack.qr_key` (12 URL-safe characters from `secrets.token_urlsafe(9)`, unique, default for every new rack) and migration `0011_rack_qr_key` in three parts (add empty, fill each rack and its history rows with its own key, make required and unique); no history rows or changes written by the data step · `apps/catalog/models.py`, `apps/catalog/migrations/0011_rack_qr_key.py`, `tests/slices/test_s18_public_qr.py`
- 2026-12-04 · step 2 · `qr.rack_url(rack)` builds `<QR code address>/q/<key>/`; the label sheet, label PDF and "Print QR label" use it. S10 tests changed to `/q/<key>/` for S10-QA-01, 02, 08, 09, 10 and 16, with a note in the S10 test module and below the S10 QA table · `apps/catalog/{qr,labels_sheet}.py`, `tests/slices/test_s10_qr.py`, `docs/slices/S10-rack-qr-pages-and-labels.md`
- 2026-12-04 · step 3 · `/q/<key>/` and `/q/<key>/<position>/` (`public_rack`, `public_position`: `@login_not_required`, `require_safe`, `never_cache`, `X-Robots-Tag: noindex, nofollow`, `Referrer-Policy: no-referrer`) sharing the S10 rendering with `/r/` (`_render_phone_rack`, `_render_phone_position`); the scanned rack's own links stay on `/q/`, the far end's rack, link page and trace go through sign-in; signed out, the phone top bar shows **Sign in** (`/sign-in/?next=…`, 48 px); amendment v2: "P07 · Faulty · Dirty connector"-style port notes under the port grid on every phone position page · `apps/catalog/{views,urls}.py`, `templates/catalog/{phone_base,phone_position}.html`, `static/css/phone.css`
- 2026-12-04 · step 4 · unknown or malformed keys and positions outside the rack give the same 404 page; `/r/` and every other page still redirect to sign-in; writes to `/q/` refused (403 signed out and for viewers by the S01 write guard, 405 for administrators by `require_safe`) · tests
- 2026-12-04 · step 5 · dated S18 notes on the PRD's FR-10 row and go-live criterion, `docs/acceptance.md` (row 6 note), the admin guide's QR labels section and WF-16 note 2; `/q/` pages at DC02 size each under 1 second and at most 20 queries · `docs/DC01 Port Mapping Catalog — Product Requirements Document.md`, `docs/acceptance.md`, `docs/admin-guide.md`, `docs/Wireframes/16-qr-rack-mobile.html`, tests

- 2026-12-04 · dry run 1 (`.git/s18-run1.log`): `0011_rack_qr_key` applied, S18 points 8 passed, but two things failed and were fixed: ruff reported `Claude outputs/remove_it10.py` (the one-off IT10 cleanup script, never part of the app; moved into `.git/`), and S15-QA-12 (the go-live criteria must match `docs/acceptance.md` word for word) failed because the S18 note was on the same line as criterion 6; the note is now the line under the criterion and S18-QA-07 checks it there
- 2026-12-04 · dry run 2 (`.git/s18-run1.log`): ruff check and format clean (150 files); `check` no issues; no migration changes; S18 points 8 passed; full suite 302 passed
- 2026-12-04 · step 6 · tried locally on the development build. QA-09 (no phone here): the DC01-P03-IT07 label on the P03 sheet (now 11 labels, IT10 gone) decodes from the screen to `http://localhost:8080/q/p--bun5Rpjin/`; opened signed out at 360 × 780 it shows the IT07 page at once with **Sign in** (48 px, `next` back to the page) and no account menu; FPP41-01 shows far end DC01-P03-NT01-FPP30-04, L0382 · active, Trace, 12 ports with P07 and P08 faulty and their notes "P07 · Faulty · Dirty connector", "P08 · Faulty · Scratched ferrule", and nothing to edit; Sign in as demo.admin returned to `/q/p--bun5Rpjin/FPP41-01/` with Edit link, 12 port-status links and the account menu. QA-10: signed out at 360 px, NT01's `/q/` page folds its 13 panels, Jump to FPP36 opens it, Copper shows 6 panels "24 of 24 copper positions in use", no sideways scroll, rows of 56 px, page text 16 px. Fixed on the way: a gap under the port notes before the legend (`static/css/phone.css`). The real phone scan is for the ship run
- 2026-12-04 · ready

## QA record

### QA run 2026-12-04 (plan v2) · PASSED

Logs `.git/s18-ship.log` (full run) and `.git/s18-ship2.log` (re-run after rebasing). The first run found origin/main 2 commits ahead ("Sign-in page redesign" and "Sign-in: drop the 'go straight to the page you opened' note", pushed by est-lul on 2026-12-04, touching only the sign-in page, its CSS and JS and `base.html`, none of S18's files). S18's plan commits were rebased onto them without conflicts, and the gates that check code were run again on the combined code.

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G0 | gate | pass | re-run: origin/main has no new commits after the rebase |
| G1 | gate | pass | only S18 files changed (plus the S10 tests and notes the plan names); secrets check empty; unpushed: plan(S18) lock v1, amend v2 |
| G2 | gate | pass | ruff check: all checks passed; ruff format: 150 files already formatted (both runs) |
| G3 | gate | pass | `check`: no issues (both runs); `check --deploy` with production settings: no issues (first run) |
| G4 | gate | pass | no changes detected (`catalog/0011_rack_qr_key` in the change set) |
| G5 | gate | pass | 302 passed on S18 alone (35 min) and 302 passed on S18 with the two sign-in commits (34 min 31 s) |
| G6 | gate | pass | dev and prod images built (first run) |
| Smoke | gate | pass | "Smoke check passed." (both runs) |
| HTTPS | gate | pass | "HTTPS check passed." on the server stack (first run); stack removed |
| Backup, restore | gate | pass | "Backup check passed.", "Restore check passed." (first run) |
| S18-QA-01 to S18-QA-08 | auto | pass | 8 passed in both runs |
| S18-QA-09 | manual | pass | checked by Claude on the rebuilt development build (Abiy asked Claude to check), without a phone: the DC01-P03-IT07 label on the P03 sheet (11 labels) decodes from the screen to `http://localhost:8080/q/p--bun5Rpjin/`; opened signed out at 360 × 780 the IT07 page shows at once ("IT rack · 2 panels · 8 of 8 positions in use", 8 rows of 56 px) with **Sign in** (48 px) and no account menu or edit controls; FPP41-01 shows far end DC01-P03-NT01-FPP30-04, L0382 · active, Trace, 12 ports with P07 and P08 faulty and the notes "P07 · Faulty · Dirty connector" and "P08 · Faulty · Scratched ferrule"; Sign in (the new sign-in page) as demo.admin returned to `/q/p--bun5Rpjin/FPP41-01/` with Edit link, 12 port-status links and the account menu |
| S18-QA-10 | manual | pass | checked by Claude: signed out at 360 px, NT01's `/q/xKBKCbqIhwq-/` folds its 13 panels, `?open=FPP36` opens FPP36, Copper shows 6 panels "24 of 24 copper positions in use", page text 16 px, no sideways scroll, Sign in in the top bar, nothing to edit; port notes now have a gap above the legend |
