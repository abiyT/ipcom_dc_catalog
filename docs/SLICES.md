# DC01 Port Mapping Catalog — Slice list

Phase 1 is built in **18 vertical slices**. Each slice delivers something working end to end (data, screen and tests), is planned and locked before coding starts, and ships as **one commit on `main`**.

This file tracks status for the whole project. The `slice-workflow` plugin reads and updates it, so keep the table format.

- PRD: `DC01 Port Mapping Catalog — Product Requirements Document.md`
- Wireframes: `Wireframes/` (numbers referenced below as WF-nn)
- Design system: canvas "IPCOM DC Catalog Design System" and `design-system-decisions.md`
- Data: `corrected_links.csv` (377 links)

---

## How the workflow runs

```
todo ──plan-slice──▶ planned ──user approves──▶ locked ──work-slice──▶ in-progress ──▶ ready ──ship-slice──▶ shipped
                                                   ▲                                         │
                                                   └──────── plan-slice (amend, re-approve) ◀┘  (QA fails → back to in-progress)
```

| Status | Meaning |
| --- | --- |
| `todo` | Listed here, no plan yet |
| `planned` | A plan file exists in `slices/` and is waiting for your approval |
| `locked` | You approved the plan. Its scope, steps and QA points are frozen |
| `in-progress` | `work-slice` is building it |
| `ready` | All steps done and the automated QA passes locally; waiting for `ship-slice` |
| `shipped` | Full QA passed, committed to `main` as one commit, tagged `slice/Sxx`, pushed |
| `blocked` | Waiting on something outside the slice (a client answer, hardware); the reason is noted in the plan |

Rules:

1. **Plan first.** No code is written for a slice that isn't `locked`.
2. **Dependencies first.** A slice can be planned at any time, but work starts only when every slice it depends on is `shipped`.
3. **The lock is real.** After locking, scope changes go through `plan-slice` again (an amendment) and need your approval. `work-slice` notes anything out of scope and doesn't build it.
4. **QA points are pass/fail and traceable.** Each one is either an automated test or a manual check with exact steps, and points back to a PRD requirement or wireframe.
5. **Every ship reruns everything.** `ship-slice` runs the standard gates, the whole test suite (so earlier slices' QA becomes the regression suite), and this slice's manual checks.
6. **One slice = one commit on `main`.** No branches and no PRs. Each ship is a single commit plus a tag `slice/Sxx`, so any slice can be found or reverted with one command. Never force-push.

---

## Milestones and gates

| Milestone | Slices | Gate before moving on |
| --- | --- | --- |
| **M1 · Data in** | S00–S03 | All 377 links import with **0 validation errors** (the PRD build gate) |
| **M2 · Read-only catalog** | S04–S10 | A viewer can find any link from search or a rack QR scan in under 30 seconds |
| **M3 · Admin editing and growth** | S11–S14 | Re-patch in under 2 minutes, logged with before/after; standard IT rack from template gives 2 panels, 8 positions, 72 ports |
| **M4 · Go-live** | S15 (+ S16, S17 if time) | Every PRD go-live acceptance criterion passes; backup restore tested |

---

## Slice table

| ID | Slice | Delivers | Depends on | Status |
| --- | --- | --- | --- | --- |
| S00 | Project foundation | Repo, Django + PostgreSQL in Docker, base layout and design tokens | — | shipped |
| S01 | Accounts and roles | Sign-in, viewer/admin roles, lockout, password rules, user admin (WF-01, WF-15) | S00 | shipped |
| S02 | Data model and labels | Site → port model, generated labels, database rules, change history | S00 | shipped |
| S03 | Site build and import | DC01 built from templates, bulk import with dry run, 377 links loaded (WF-14) | S01, S02 | shipped |
| S04 | Rack elevation | FR-02, FR-03, FR-07 (WF-04) | S03 | shipped |
| S05 | Site overview and pod view | FR-01 (WF-02, WF-03) | S04 | shipped |
| S06 | Panel view and port grid | FR-04 (WF-05) | S04 | shipped |
| S07 | Link detail and trace | FR-05, FR-06 (WF-06, WF-07) | S06 | shipped |
| S08 | Search | FR-08 (WF-08) | S04 | shipped |
| S09 | Utilisation report | FR-09 (WF-09) | S06 | shipped |
| S10 | Rack QR pages and labels | FR-10, FR-11 (WF-16, WF-17) | S06, S07 | shipped |
| S11 | Connectivity editing | Add, re-patch, decommission, trunk details, port status, port override (WF-11) | S07 | shipped |
| S12 | Change history and revert | FR-13 (WF-10) | S11 | shipped |
| S13 | Exports | FR-12 (WF-18) | S04, S03 | shipped |
| S14 | Grow from templates | Add rack, add pod, manage templates (WF-12, WF-13) | S10, S11 | shipped |
| S15 | Go-live hardening | Admin 2FA, HTTPS, backups and restore test, performance, guides | S05, S08, S09, S12, S13, S14 | shipped |
| S16 | Cable labels *(Should)* | FR-14 | S07, S10 | shipped |
| S17 | Read-only API *(Should)* | FR-15 | S03 | shipped |
| S18 | Public QR view *(change request 2026-12-04)* | FR-10, FR-11 (WF-16, WF-17) | S10, S11 | shipped |
| S19 | Default account *(change request 2026-12-04)* | Users and roles | S01, S15 | shipped |
| S20 | Empty installation *(change request 2026-12-07)* | Data migration, Maintainability | S05, S09, S10, S13, S16, S17, S19 | shipped |

## Work order

Single developer, one slice at a time:

**S00 → S01 → S02 → S03** → **S04 → S06 → S07 → S08 → S05 → S09 → S10** → **S11 → S12 → S13 → S14** → **S15** → S16 → S17 → S18 → S19 → S20

- S01 and S02 only depend on S00, so they can swap places.
- Once S04 ships, S05, S06, S08 and S13 are all unblocked. The order above puts the screens a technician uses most first.
- S17 (API) can slot in any time after S03 if a client integration needs it early.

## Dependency graph

```mermaid
graph LR
  S00[S00 Foundation] --> S01[S01 Accounts]
  S00 --> S02[S02 Data model]
  S01 --> S03[S03 Build + import]
  S02 --> S03
  S03 --> S04[S04 Rack elevation]
  S04 --> S05[S05 Overview + pod]
  S04 --> S06[S06 Panel view]
  S04 --> S08[S08 Search]
  S06 --> S07[S07 Link + trace]
  S06 --> S09[S09 Utilisation]
  S06 --> S10[S10 Rack QR]
  S07 --> S10
  S07 --> S11[S11 Editing]
  S11 --> S12[S12 History + revert]
  S03 --> S13[S13 Exports]
  S04 --> S13
  S10 --> S14[S14 Grow from templates]
  S11 --> S14
  S05 --> S15[S15 Go-live]
  S08 --> S15
  S09 --> S15
  S12 --> S15
  S13 --> S15
  S14 --> S15
  S07 --> S16[S16 Cable labels]
  S10 --> S16
  S03 --> S17[S17 API]
  S10 --> S18[S18 Public QR view]
  S11 --> S18
  S01 --> S19[S19 Default account]
  S15 --> S19
```

---

## Slice details

Each entry is the starting point for `plan-slice`, which turns it into a locked plan in `slices/Sxx-name.md`.

### S00 · Project foundation
- Git repo on GitHub (single `main` branch), `.gitignore`, `.env.example` (no secrets in git).
- Django 5.2 LTS project on Python 3.12, PostgreSQL 17, settings read from environment variables.
- Docker Compose with `app`, `db` and `nginx`; a health page answers through nginx.
- Base template with the Night and Print themes as CSS variables; fonts (Inter, JetBrains Mono, Noto Sans Ethiopic) and HTMX served locally, no CDN.
- Tooling: `pytest-django`, `ruff`, and a `docs/QA.md` listing the standard gates.
- Move the PRD, this file, the wireframes and `corrected_links.csv` into the repo (`docs/`, `data/`).
- **Done when:** `docker compose up` serves the styled health page, and tests and lint pass.

### S01 · Accounts and roles
- Local accounts with two roles, viewer and administrator; every write checks the role.
- Sign-in page (WF-01): lockout for 15 minutes after 5 failed attempts, a temporary password that must be changed at first sign-in, passwords of at least 12 characters, a 30-minute idle timeout, and deep links kept through sign-in.
- User management for administrators (WF-15): create, change role, reset password, disable, unlock; warn before leaving fewer than 2 administrators.
- **Done when:** a viewer cannot reach any write view (tested), and the lockout and password rules are tested.

### S02 · Data model and labels
- Models: Site, Room, Rack, Panel, Trunk position, Port, Link, plus rack and panel templates. A link end is a generic endpoint, ready for phase 2 device ports.
- Labels generated from position, never typed; short and full forms; permanent link IDs (L0001…).
- Database rules: one active link per position, both ends the same media, the trunk type fits both panels, no link within one panel, nothing hard-deleted.
- Ports created with their position (12 fiber or 6 copper); port n maps to port n, with overrides allowed.
- Change history (`django-simple-history`), with a reason on every change.
- **Done when:** each rule has a test that tries to break it and is refused by the database.

### S03 · Site build and import
- Command that builds DC01 from templates: 4 pods (2 network + 9 IT racks each) and 2 telecom rooms, 46 racks in all.
- Bulk import (WF-14): upload, dry run listing every error by row, then commit all rows or none. Same import format as the S13 export.
- Load `corrected_links.csv`, keeping the source Excel cell on each link.
- **Done when (M1 gate):** 377 links, 0 errors; 14 spare fiber positions and 0 spare copper positions remain.

### S04 · Rack elevation
- Front view to U scale (WF-04): 4 position cards per panel, fiber/copper colours plus media tags, dashed spares, condensed empty U, short/full label toggle.
- Click a card to open its link; click a far-end label to jump to the far rack with that position highlighted (via URL).
- Rack connections panel grouped by far rack (FR-07); the rack's QR code shows in the side panel (generated in S10).
- **Done when:** all 46 elevations match `corrected_links.csv` (automated comparison).

### S05 · Site overview and pod view
- Site overview (WF-02): totals and per-room fiber/copper utilisation, plus recent changes once S12 exists.
- Pod view (WF-03): mini elevations to U scale, plus a list view.
- **Done when:** the totals show 377 links, 378/392 fiber and 376/376 copper positions used.

### S06 · Panel view and port grid
- Panel page (WF-05): 4 position blocks with link, far end, trunk details and a port grid (12 or 6) coloured by status, with shapes as well as colours.
- **Done when:** a fiber panel shows 48 ports and a copper panel 24, and status shapes are present (not colour alone).

### S07 · Link detail and trace
- Link page (WF-06): both ends, trunk details, port mapping, history.
- Trace (WF-07) from any position or port, showing the hops; phase 2 placeholder hop.
- **Done when:** tracing every port of a sample of links returns the right far-end port, including an overridden port.

### S08 · Search
- Full and partial label search across racks, panels, positions, ports, link IDs and cable IDs (PostgreSQL trigram); results grouped with counts (WF-08); opens the elevation with the hit highlighted.
- **Done when:** "P03-IT07" returns 1 rack, 2 panels and 8 positions, and any result loads in under 1 second.

### S09 · Utilisation report
- Positions used/spare and ports free/in use/faulty/reserved per panel, rack, room and site; spare-position list; Excel/CSV export of the report (WF-09).
- **Done when:** the report totals match the link list (a go-live criterion).

### S10 · Rack QR pages and labels
- One QR code per rack (46), encoding the rack's permanent ID.
- Phone rack page (WF-16): panels top to bottom, foldable rows on network racks, jump to U, position page; usable at 360 px wide; sign-in keeps the deep link.
- Rack QR label sheet PDF per room, site or selected racks (WF-17).
- **Done when:** scanning a printed label on a phone opens that rack after sign-in (manual QA on a real phone).

### S11 · Connectivity editing
- Administrator forms: add link, re-patch (WF-11), decommission, edit trunk details, set port status, override one port's mapping. Every form needs a reason.
- The spare-position picker only offers positions with the same media; rule violations show plain messages.
- **Done when:** a re-patch takes under 2 minutes, both racks' labels update, and occupied or mismatched saves are refused with a clear message.

### S12 · Change history and revert
- Change log (WF-10) filterable by user, date, rack and link; before/after drawer; revert for administrators (logged, and refused if it would break a rule).
- **Done when:** every change type from S11 appears with before/after values, and a revert restores the previous state.

### S13 · Exports
- Link list to Excel/CSV in the import format (it re-imports with no changes); rack elevation to Excel in the current grid layout; rack elevation to PDF (Print theme).
- **Done when:** export → import → export produces identical files (a go-live criterion).

### S14 · Grow from templates
- Add rack and add pod with a preview and capacity check (WF-12); manage rack and panel templates (WF-13). Planned links are created as `planned`; the new rack gets its QR code.
- **Done when:** adding a standard IT rack creates 2 panels, 8 positions, 72 ports and correct labels (a go-live criterion).

### S15 · Go-live hardening
- Optional authenticator-app sign-in for administrators; HTTPS in nginx with the client's certificate.
- Nightly `pg_dump` kept 30 days and copied off the VM; restore tested on a test VM.
- Performance check at 10 pods (synthetic data): every page under 1 second.
- Deployment and restore runbook, administrator guide, and the full go-live acceptance run.
- **Done when:** every acceptance criterion below is ticked.

### S16 · Cable labels *(Should)*
- Printable labels for both ends of each link: link ID plus both full end labels (WF-17, cable tab).

### S17 · Read-only API *(Should)*
- Read-only JSON for racks, panels, positions, ports and links, with the same sign-in and roles (WF-18).

### S18 · Public QR view *(change request 2026-12-04)*
- Anyone who scans a rack's QR label sees that rack's phone pages without signing in: what a signed-in viewer sees there, read-only, with a Sign in button for staff.
- Each QR carries an unguessable per-rack code, so a label opens only its own rack; every other page still needs sign-in.
- Done when: a signed-out phone scan opens the rack and its positions with nothing to edit; signing in from there returns to the same page with the usual controls.

### S19 · Default account *(change request 2026-12-04)*
- A fresh installation (no users yet) gets administrator `admin` with password `admin`, created at start-up; it must set a new password at first sign-in, and the sign-in page warns until it does.
- Done when: a fresh stack lets `admin` / `admin` sign in, forces a new password, and creates nothing on an installation that already has users.

### S20 · Empty installation *(change request 2026-12-07)*
- Until DC01 is built, Home and the pages that need the site show "DC01 isn't built yet" instead of a 404 error page; administrators get a **Build DC01** button (with a reason), then import the link list on Import. Once DC01 exists, Home opens the site overview.
- Done when: a fresh stack shows the page on Home, Site and Utilisation, builds DC01 from the button, imports the 377 links, and Home then opens the overview.

---

## PRD go-live acceptance → slice

| Acceptance criterion (PRD) | Proven in |
| --- | --- |
| All 377 links import with 0 validation errors and trace back to their source | S03 |
| Elevations of all 46 racks match the corrected link list | S04 |
| Saving onto an occupied position, or with mismatched media, is refused with a clear message | S02 (database), S11 (forms) |
| An administrator re-patches a link in under 2 minutes, and the log shows before and after | S11, S12 |
| A standard IT rack from its template creates 2 panels, 8 positions and 72 ports | S14 |
| Scanning a rack's QR code on a phone opens that rack's page after sign-in | S10 |
| Utilisation report totals match the link list | S09 |
| An Excel export re-imports with no changes | S13 |
| A nightly backup is restored successfully on a test VM | S15 |
| A viewer cannot change any data | S01, then rechecked in S11, S12 and S14 |

## Open questions that block slices

| Question (from the PRD) | Blocks |
| --- | --- |
| Server: Linux VM with Docker allowed? Where does the HTTPS certificate come from? | S00 (deployment shape), S15 |
| Label stock or label printer for QR labels | S10 (label layout), S16 |
| Are cable IDs, lengths and MPO polarity available from the installer? | S07 (shown as empty until then), S11 |
| Is TR02 identical to TR01? | S03 (build), confirm before the production import |
| Who are the administrators? | S01 (initial accounts), S15 |
