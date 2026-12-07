# DC01 Port Mapping Catalog — Product Requirements Document

Nov 12, 2026 · @Abiy

## Overview

The Port Mapping Catalog is an on-premises web application that replaces the Excel rack elevation as the single source of truth for DC01's structured cabling: 377 trunk links across 4 pods and 2 telecom rooms. It stores every rack, panel, trunk position and port, draws rack elevations from that data, traces any link end to end, and lets the client's administrators change connectivity safely for the life of the site.

The current workbook cannot protect itself. A review of `Rack_Elivation_Revised.xlsx` found these problems:

- **Labels are typed by hand.** The same position label was reused for different links, and one panel carried a typo. Fiber links to the telecom rooms pointed at copper panels.
- **Each rack-to-rack link is recorded twice,** once in each rack's grid. The two copies had already drifted apart for the P4↔P2 links.
- **There is no port-level detail.** An MPO-24 trunk carries 12 duplex ports and a copper trunk carries 6, but the workbook stops at trunk level.
- **There is no history** of who changed what, or when.

The solution is a custom web application built on Django and PostgreSQL, hosted on the client's own server. Trunk positions are the main unit people see and edit; individual ports are generated automatically underneath them. Administrators edit, everyone else views. Every rack carries one QR code that opens its page on a phone, listing its panels and trunk positions, and a utilisation report shows used and spare capacity.

## Goals, non-goals and success metrics

Phase 1 succeeds when every panel-to-panel link in DC01 lives in the app with zero conflicts, and the client's IT team maintains it without a developer.

**Goals**

1. One source of truth for all panel-to-panel connectivity in DC01, with Excel kept only as an export.
2. Anyone can find where a trunk position or port goes, from a search or by scanning the rack's QR code.
3. Administrators can re-patch links and add racks, panels or whole pods from templates, with no developer involved.
4. Conflicting data cannot be saved: duplicate positions, mismatched media and hand-typed labels are all prevented.
5. The data model is ready for switch and server ports (phase 2) without rework.

**Non-goals for phase 1**

- Switch and server ports, and the patch cords between them and the panels (phase 2)
- Power, cooling, asset lifecycle and IP address management
- Automatic discovery from network equipment (LLDP or SNMP)
- An approval workflow; only administrators edit
- Active Directory sign-in or cloud hosting

**Success metrics** (proposed targets, to agree with the client)

| Metric | Target |
| --- | --- |
| Links imported and validated at go-live | 377 of 377, 0 conflicts |
| Edits made to the Excel workbook after go-live | None (export only) |
| Time from QR scan or search to the far end of a link | Under 30 seconds |
| Time for an administrator to record a re-patch | Under 2 minutes |
| Sampled trunks matching the field at the 3-month audit | At least 98% |

## Users and roles

There are two roles. Only administrators can change data; everyone else reads.

| Role | Who | Can do |
| --- | --- | --- |
| Viewer | IT staff, NOC operators, field technicians, approved contractors | View elevations, panels, links and ports; search; trace; scan QR codes; run reports; export |
| Administrator | Named members of the client's IT team (at least 2) | Everything a viewer does, plus create, edit and decommission links; add racks, panels and pods; manage templates; update port status; manage users; run imports; revert changes |

Accounts are local to the app; there is no Active Directory integration in phase 1.

- Administrators create accounts and reset passwords. Users must change a temporary password at first sign-in. *(Changed 2026-12-04, S19: a fresh installation with no users starts with the administrator `admin` / `admin`, which must set a new password at first sign-in.)*
- Passwords are at least 12 characters and stored hashed. An account locks for 15 minutes after 5 failed attempts.
- Sessions expire after 30 minutes without activity. Two-factor sign-in (an authenticator app) is recommended for administrators.
- Sign-in is built so LDAP or Active Directory can be added later without changing roles or data.

## Site topology and cabling standard

DC01 has 46 racks: 4 pods of 2 network racks (NT01, NT02) and 9 IT racks (IT01–IT09), plus a cross-connect rack (CR01) in each of the two telecom rooms (TR01, TR02). Every panel-to-panel link is a pre-terminated trunk.

- **IT racks are dual-homed.** Each IT rack receives 2 fiber and 2 copper trunks from NT01, and the same from NT02.
- **Network racks form a full fiber mesh.** Each of the 8 network racks has one MPO trunk to each of the other 7.
- **Both telecom rooms connect to every network rack,** and to each other.

**Trunk standard**

| Media | Trunk | Usable ports per trunk | Trunk positions per 1U panel | Ports per panel |
| --- | --- | --- | --- | --- |
| Fiber | MPO-24 | 12 LC duplex | 4 | 48 |
| Copper | 6-port UTP trunk | 6 RJ45 | 4 | 24 |

**Panel layout**

Positions are numbered 01–04, left to right, seen from the front.

| Rack | U | Panel | Positions and far ends |
| --- | --- | --- | --- |
| Network | 42, 40, 38, 36 | FPP | Two IT racks per panel: 01–02 to the first, 03–04 to the second |
| Network | 34 | FPP | 01–02 to an IT rack; 03 to TR01; 04 to TR02 |
| Network | 32 | FPP | 01–04 to network racks in other pods |
| Network | 30 | FPP | 01–02 to network racks in another pod; 03 to the partner network rack; 04 spare |
| Network | 9, 8, 6, 5 | CPP | Two IT racks per panel: 01–02 to the first, 03–04 to the second |
| Network | 3 | CPP | 01–02 to an IT rack; 03–04 to the partner network rack |
| Network | 2 | CPP | 01–02 to TR01; 03–04 to TR02 |
| IT | 41 | FPP | 01–02 from NT01; 03–04 from NT02 |
| IT | 39 | CPP | 01–02 from NT01; 03–04 from NT02 |
| Telecom CR01 | 13 | FPP | 01 to the other telecom room; 02–04 spare |
| Telecom CR01 | 11 | FPP | P3-NT01, P3-NT02, P4-NT01, P4-NT02 |
| Telecom CR01 | 10 | FPP | P1-NT01, P1-NT02, P2-NT01, P2-NT02 |
| Telecom CR01 | 8 | CPP | 01–04 to the other telecom room |
| Telecom CR01 | 6, 5, 3, 2 | CPP | P4, P3, P2, P1 respectively: 01–02 from NT01, 03–04 from NT02 |

**Link inventory**

| Link type | Fiber trunks | Copper trunks | Total |
| --- | --- | --- | --- |
| Network ↔ IT | 144 | 144 | 288 |
| Network ↔ network | 28 | 8 | 36 |
| Network ↔ telecom room | 16 | 32 | 48 |
| Telecom room ↔ telecom room | 1 | 4 | 5 |
| Total | 189 | 188 | 377 |

That is 2,268 duplex fiber ports and 1,128 RJ45 ports at each end of the cabling.

## Data model

The model stores physical locations as a hierarchy and connectivity as links between trunk positions. Labels are computed from that structure, never typed.

&#91;embedded content: data model · 6 levels, links between trunk positions\]

People work with trunk positions. Ports are generated beneath them, links join two positions, and change records cover every object.

| Entity | Represents | Key fields |
| --- | --- | --- |
| Site | The data centre | Code (DC01), name |
| Room | A pod or a telecom room | Code (P01–P04, TR01–TR02), type (pod, telecom), site |
| Rack | A cabinet | Code (NT01, IT05, CR01), role (network, IT, cross-connect), room, height in U, template used |
| Panel | A patch panel at a U position | Rack, U position, media (fiber, copper), number of trunk positions, panel template |
| Trunk position | One MPO adapter or copper trunk slot on a panel (the Excel's "port group") | Panel, number (01–04), status (in use, spare) |
| Port | One usable port in a trunk position | Trunk position, number (01–12 fiber, 01–06 copper), status (free, in use, faulty, reserved), note |
| Link | The trunk cable between two trunk positions | Permanent link ID (L0001…), end A, end B, media, trunk type, cable ID, length (m), MPO polarity method, install date, status (planned, active, decommissioned), note |
| Change record | Every create, edit, decommission or revert | User, timestamp, object, values before and after, reason |
| Device port (phase 2) | A switch or server port | Device, port name; joined to a panel port by a patch cord |

**Rules the system enforces**

1. A trunk position holds at most one active link. Shared telecom-room panels work because each network rack uses its own position.
2. Both ends of a link must have the same media, and the trunk type must fit both panels.
3. A link cannot join two positions on the same panel.
4. Ports are created automatically with their trunk position. Inside a link, port n at end A maps to port n at end B. An administrator can override a single port's mapping (for example, a damaged core rerouted), with a reason.
5. Nothing is hard-deleted. A decommissioned link stays in history and its positions become spare.
6. A link end is a generic endpoint. In phase 2 an endpoint can also be a device port, so no data migration is needed.

## Labeling convention

Every label is generated from where the object sits, in the client's existing format, extended to the telecom rooms and to individual ports.

```
<Site>-<Room>-<Rack>-<Panel>-<Position>[-P<Port>]
```

| Level | Example |
| --- | --- |
| Rack | DC01-P01-NT01 |
| Panel | DC01-P01-NT01-FPP42 |
| Trunk position | DC01-P01-NT01-FPP42-03 |
| Port | DC01-P01-NT01-FPP42-03-P07 |
| Telecom room position | DC01-TR01-CR01-FPP10-02 |
| Link (printed on both cable ends) | DC01-P01-NT01-FPP42-03 / DC01-P01-IT02-FPP41-01 |

- **Panel code** is FPP (fiber) or CPP (copper) followed by the two-digit U position.
- **Position** is two digits, 01–04, numbered left to right as seen from the front.
- **Port** is P01–P12 for fiber or P01–P06 for copper.
- **Rack codes** are NT, IT or CR plus two digits. **Room codes** are P01–P04 and TR01–TR02.
- **Labels follow changes.** If a panel moves to another U or a rack is renamed, labels are recomputed and the old ones kept in history.
- **Link IDs never change.** Each link's permanent ID (L0001…) stays the same even when its labels do.
- **Short labels in context.** Inside a rack's own pages, the app may show the short form (FPP42-03); exports and printed labels always use the full form.

## Functional requirements

Every screen is generated from the same data, so a change made once shows everywhere. Priorities: Must is required for go-live; Should is in phase 1 if time allows.

| ID | Screen | Requirement | Priority |
| --- | --- | --- | --- |
| FR-01 | Site overview | Shows pods and telecom rooms with rack counts and fiber/copper utilisation per room; click through to any rack | Must |
| FR-02 | Rack elevation | Front view to U scale, as in the client's TR01 mock-up: each panel is a row of 4 trunk-position cards showing the far-end label; spare positions dashed; fiber orange, copper green; empty U condensed | Must |
| FR-03 | Rack elevation | Clicking a card opens that link; clicking a far-end label jumps to the far rack with that position highlighted | Must |
| FR-04 | Panel view | Shows the panel's 4 positions, each with its link details and a port grid (12 or 6) coloured by port status | Must |
| FR-05 | Link detail | Shows both ends, trunk type, cable ID, length, polarity, status, install date, notes and full change history | Must |
| FR-06 | Trace | From any position or port, shows the path to the far end; in phase 2 the path extends through patch cords to switch and server ports | Must |
| FR-07 | Rack connections | Lists everything a rack connects to, grouped by far rack and media (for example, IT05 → NT01: 2 fiber, 2 copper) | Should |
| FR-08 | Search | Finds racks, panels, positions, ports, link IDs and cable IDs by full or partial label (for example, "P03-IT07"); a result opens the elevation with the item highlighted | Must |
| FR-09 | Utilisation report | Positions in use vs spare and ports free / in use / faulty / reserved, per panel, rack, room and site; exportable | Must |
| FR-10 | QR pages | Each rack has one QR code (46 in total); scanning it on a phone opens a mobile rack page (after sign-in) that lists the rack's panels top to bottom, each with its trunk positions and far ends, and leads to any panel, position or port in two taps. Panels have no QR code of their own *(Changed 2026-12-04, S18: the scanned rack's phone pages open without sign-in, read-only, through an unguessable per-rack QR address; every other page still needs sign-in.)* | Must |
| FR-11 | QR labels | Prints a sheet of rack QR labels per room, for the whole site or for selected racks. Each QR encodes the rack's permanent ID, so it keeps working if the rack is renamed | Must |
| FR-12 | Exports | Link list to Excel/CSV in the import format; rack elevation to Excel in the current grid layout; rack elevation to PDF | Must |
| FR-13 | History | Change log filterable by user, date, rack or link; any change can be opened to see before and after | Must |
| FR-14 | Cable labels | Printable labels for both ends of each link | Should (phase 2 candidate) |
| FR-15 | API | Read-only JSON API for racks, panels, positions, ports and links, for future integrations | Should |

## Administrator workflows

Administrators make every change through forms that check the rules in the data model before saving. Every change asks for a reason and is written to the change log.

**Re-patch a link**

1. Open the trunk position (from the elevation, search or the rack's QR code) and choose Edit link.
2. Pick the new far end from a list that shows only spare positions of the same media.
3. Enter a reason and save.
4. The old link is decommissioned and the new one created; labels on both racks update; the change log records before and after.

**Other connectivity changes**

- **Add a link** between two spare positions.
- **Decommission a link.** Its positions become spare and the link stays in history.
- **Edit trunk details** such as cable ID, length, polarity and install date.
- **Set port status** (free, in use, faulty, reserved) and add a note.
- **Override one port's mapping** inside a trunk, with a reason.
- **Revert a change** from the change log. The revert is itself logged.

**Grow the site from templates**

- **Rack templates:** Standard network rack (FPP at U42–30, CPP at U9–2), Standard IT rack (FPP41, CPP39) and Telecom cross-connect (as TR01).
- **Panel templates:** Fiber 1U with 4 MPO-24 positions (48 ports) and Copper 1U with 4 six-port positions (24 ports).
- **Add a rack:** choose a room, a rack code and a template. Panels, positions and ports are created with their labels, plus the rack's QR code; a standard IT rack gets 8 positions and 72 ports.
- **Add a pod:** creates 2 network racks and 9 IT racks. The standard dual-homing links can be created as planned, then marked active once installed.
- **Manage templates:** administrators can create and edit templates. Changing a template does not alter racks already built from it.

**Bulk changes and users**

- **Bulk import:** upload a CSV in the import format. A dry run lists every error before anything is saved, then the administrator commits all rows or none.
- **Manage users:** create users, assign the viewer or administrator role, reset passwords, disable accounts.

## Data migration

The Excel workbook (408 link cells) and the TR01 rack diagram have been merged into one corrected link list, `corrected_links.csv`: 377 links, every trunk position used once, and the source Excel cell kept on each row for traceability.

1. The client confirms the issue list below.
2. The import script loads the corrected link list in a dry run, which must finish with 0 errors.
3. A physical audit samples at least 2 IT racks and both network racks per pod, plus both telecom racks. Mismatches are corrected in the list.
4. The production import runs and all links are marked active.
5. The Excel workbook is archived read-only. From then on, Excel is an export only.

*(Changed 2026-12-07, S20: the site is built from the standard templates before the import, with the server command or, on a new installation, with the **Build DC01** button that Home shows until DC01 exists.)*

**Issues found and resolutions**

| # | Issue | Where | Resolution | Status |
| --- | --- | --- | --- | --- |
| 1 | Position labels -01/-02 reused for two different IT racks on network panels | All network-rack panel rows | Positions numbered 01–04, left to right | Confirmed by client |
| 2 | NT01 and NT02 links both land on -01/-02 of the same IT-rack panel | All 36 IT racks | NT01 uses 01–02, NT02 uses 03–04 (same pattern as the telecom-room copper panels) | Confirmed by client |
| 3 | Each rack-to-rack link recorded in both racks' grids | Network rack U32, U30 and U3 | Merged into one link each (408 cells became 372 links) | Resolved |
| 4 | P4-NT02 says its U32 trunks land on P2 FPP32; P2's own rows say FPP30 | Cells L71, M71 vs R14, Y14 | Used P2 FPP30-02 (P2's own rows) | Confirm on site |
| 5 | Typo "FPP03" in a U34 row | Cell AA69 | Corrected to DC01-P03-NT02-FPP34-04 | Resolved |
| 6 | P1-NT02 and P4-NT01 fiber sent to TR "FPP02" and "FPP06", which are copper panels | Cells L10, M10, E69, F69 | Moved to FPP10-02 and FPP11-03, as in the TR01 diagram | Resolved |
| 7 | Telecom-room labels lack the DC01 prefix and position suffix | All telecom-room entries | Unified naming (Labeling convention) | Resolved |
| 8 | TR01 diagram labels FPP10 position 4 as TR02 | TR01 rack diagram | TR01-CR01-FPP10-04 | Confirmed by client |
| 9 | TR01 diagram reuses -01/-02 for copper positions 3–4 | TR01 CPP02, 03, 05, 06 | Positions 03–04 | Confirmed by client |
| 10 | Links between the telecom rooms missing from the Excel | TR FPP13, CPP08 | 5 links added from the TR01 diagram (total 377) | Resolved |
| 11 | TR02 rack layout not documented | TR02 | Assumed identical to TR01 apart from the room code | Client to confirm |

## Architecture and non-functional requirements

The app is a standard Django and PostgreSQL stack in Docker on a client server. A small team can maintain it without specialist skills.

&#91;embedded content: deployment · 3 containers on one VM, backups off the VM\]

Requests pass through nginx to the Django app, which holds all the business rules; the database is backed up nightly to storage off the VM.

- **Application:** Django (Python, long-term-support release), server-rendered pages with HTMX for interactive parts. Rack elevations are drawn as SVG.
- **Database:** PostgreSQL. Uniqueness and media rules are enforced in the database as well as the forms.
- **Audit:** model history tracking records every change with user, time, before and after.
- **Deployment:** Docker Compose with three containers: app, database, and an nginx reverse proxy for HTTPS.
- **Server (suggested):** one virtual machine with 2 vCPU, 4 GB RAM and 40 GB disk.

| Area | Requirement |
| --- | --- |
| Hosting | Client VM, internal network only; no internet exposure |
| Security | HTTPS with the client's certificate; hashed passwords; account lockout; role check on every write; optional two-factor sign-in for administrators |
| Audit | Every change logged and kept for the life of the system |
| Backup | Nightly database dump kept 30 days and copied off the VM; a restore is tested before go-live |
| Performance | Any page loads in under 1 second at up to 10 pods (about 1,000 links and 15,000 ports) |
| Availability | Business-hours service with automatic container restart; the network does not depend on it |
| Devices | Current Chrome, Edge, Firefox and Safari; panel pages and QR rack pages usable on a 360 px wide phone |
| Portability | Full export to Excel/CSV at any time, re-importable without loss |
| Maintainability | Documented data model, administrator guide, and deployment and restore runbook handed over at go-live |

## Release plan, acceptance and risks

The project ships in four steps, each closed by a gate the client signs off. No dates are set yet.

&#91;embedded content: roadmap · 4 phase 1 steps, 3 gates, then phase 2\]

The build gate is the import itself: all 377 links must load with no validation errors before testing starts.

**Acceptance criteria for go-live**

- [ ] All 377 links import with 0 validation errors, and each traces back to its Excel cell or the TR01 diagram.
- [ ] Elevations of all 46 racks match the corrected link list.
- [ ] Saving a link onto an occupied position, or with mismatched media, is refused with a clear message.
- [ ] An administrator re-patches a link in under 2 minutes, and the change log shows before and after.
- [ ] Adding a standard IT rack from its template creates 2 panels, 8 positions and 72 ports with correct labels.
- [ ] Scanning a rack's QR code on a phone opens that rack's page after sign-in, and any panel in it is one tap away.
  - *Changed 2026-12-04 (S18): sign-in is no longer needed to view the scanned rack; staff can sign in from the page.*
- [ ] Utilisation report totals match the link list.
- [ ] An Excel export re-imports with no changes.
- [ ] A nightly backup is restored successfully on a test VM.
- [ ] A viewer cannot change any data.

**Assumptions**

- TR02's rack layout mirrors TR01's, apart from the room code.
- All trunks are straight-through, port n to port n; MPO polarity is handled by the cassettes.
- Every panel is 1U with 4 trunk positions.
- Only DC01 is in scope, but the model supports more sites.

**Open questions**

- Is TR02 identical to TR01?
- Which MPO polarity method (Type A, B or C) and cassette type are installed?
- Are trunk cable IDs and lengths available from the installer's records?
- Who are the administrators, and roughly how many viewers will there be?
- Which server will host the app, and where does its HTTPS certificate come from?

**Risks**

| Risk | Effect | Mitigation |
| --- | --- | --- |
| The field differs from the documents | Wrong data on day one | Physical sample audit before go-live; fix the list first |
| Physical changes are made without updating the app | Data drifts from reality | QR code on every rack makes updating quick; required change reason; audit every 6 months |
| Only one person knows the system | Knowledge loss | At least 2 administrators; administrator guide and runbook |
| A custom app needs ongoing upkeep | No developer after handover | Mainstream stack, Docker deployment, documented code and data model |
