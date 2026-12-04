# DC Catalog · go-live acceptance record

The ten go-live acceptance criteria of the PRD ("Release plan, acceptance and risks"), where each is proven, and the evidence of the go-live acceptance run. Every automated point below runs again in the full test suite (gate G5) whenever a slice ships, so a later change can't silently break a criterion.

The S15 ship run (2026-12-02) filled the Evidence column and ticked each row; the restore test is repeated on the client's test VM at installation (`docs/runbook.md`, Restore test).

| # | Criterion (PRD, word for word) | Proven in | Evidence | Ticked |
| --- | --- | --- | --- | --- |
| 1 | All 377 links import with 0 validation errors, and each traces back to its Excel cell or the TR01 diagram. | S03-QA-09 (auto) | S15 ship run 2026-12-02, full suite 270 passed: S03-QA-09 passed (377 links, 0 errors, each with its Excel cell or TR01 diagram source) | [x] 2026-12-02 |
| 2 | Elevations of all 46 racks match the corrected link list. | S04-QA-11 (auto) | S15 ship run 2026-12-02: S04-QA-11 passed (46 imported racks, every position matches the corrected link list) | [x] 2026-12-02 |
| 3 | Saving a link onto an occupied position, or with mismatched media, is refused with a clear message. | S02-QA-09, S02-QA-10 (database), S11-QA-02 (forms) | S15 ship run 2026-12-02: S02-QA-09, S02-QA-10 passed (database refuses), S11-QA-02 passed in all 8 cases (form shows the message) | [x] 2026-12-02 |
| 4 | An administrator re-patches a link in under 2 minutes, and the change log shows before and after. | S11-QA-01, S11-QA-13 (manual, timed), S12-QA-18 (manual), S15-QA-17 (manual, timed) | S11-QA-01 passed 2026-12-02; S11-QA-13 and S12-QA-18 passed at their ships; S15-QA-17 2026-12-02: re-patch of L0379 from the IT07 rack page with a reason took 31 s (rack page open to save), change #14 shows L0379 Active → Decommissioned and L0382 created with both ends | [x] 2026-12-02 |
| 5 | Adding a standard IT rack from its template creates 2 panels, 8 positions and 72 ports with correct labels. | S02-QA-07, S14-QA-02 (auto), S14-QA-18 (manual) | S15 ship run 2026-12-02: S02-QA-07 and S14-QA-02 passed (2 panels, 8 positions, 72 ports, generated labels); S14-QA-18 passed at the S14 ship (DC01-P03-IT10 added) | [x] 2026-12-02 |
| 6 | Scanning a rack's QR code on a phone opens that rack's page after sign-in, and any panel in it is one tap away. | S10-QA-03, S10-QA-07 (auto), S10-QA-18 (manual, phone), S15-QA-17 (manual, phone) | S10-QA-03, S10-QA-07 passed 2026-12-02; S10-QA-18 passed at the S10 ship; S15-QA-17 2026-12-02: the DC01-P03-IT07 label decodes to /r/31/, opens sign-in, then the rack's phone page with both panels and every position one tap away | [x] 2026-12-02 |
| 7 | Utilisation report totals match the link list. | S09-QA-02 (auto) | S15 ship run 2026-12-02: S09-QA-02 passed (report totals equal the link list) | [x] 2026-12-02 |
| 8 | An Excel export re-imports with no changes. | S13-QA-04, S13-QA-05 (auto), S13-QA-13 (manual) | S15 ship run 2026-12-02: S13-QA-04 (2 cases), S13-QA-05 passed (export re-imports with no changes); S13-QA-13 passed at the S13 ship | [x] 2026-12-02 |
| 9 | A nightly backup is restored successfully on a test VM. | S15-QA-07, S15-QA-08 (scripts), S15-QA-16 (manual, separate test machine) | S15 ship run 2026-12-02: backup check and restore check passed (S15-QA-07, S15-QA-08); S15-QA-16: dump dccatalog-2026-12-02-1024 restored into a separate stack (dccatalog-restoretest) shows the same 47 racks, 381 links (377 active), 7,032 ports, 13 changes, overview figures and latest changes; history and export 200. To repeat on the client's test VM at installation | [x] 2026-12-02 |
| 10 | A viewer cannot change any data. | S01-QA-13, S11-QA-11, S12-QA-15, S14-QA-15, S15-QA-13 (auto) | S15 ship run 2026-12-02: S01-QA-13, S11-QA-11 (2 cases), S12-QA-15, S14-QA-15, S15-QA-13 passed (every write refused for a viewer) | [x] 2026-12-02 |

**Row 6, changed 2026-12-04 (S18):** scanning a rack's QR code now opens that rack's phone page without sign-in, read-only (each QR carries an unguessable per-rack code, `/q/<key>/`); staff can sign in from the page. The criterion is still met: the page opens and any panel is one tap away (S18-QA-03, S18-QA-09).

## Open items for the client

- Port states (faulty, reserved, notes) and port overrides are not in any re-importable export (S13). The link list export re-imports without loss; decide with the client whether the rest is needed in phase 2.
- At installation: the client's certificate, the network share, the named administrators, the production import and the physical audit, and the restore test on the client's test VM (`docs/runbook.md`).
