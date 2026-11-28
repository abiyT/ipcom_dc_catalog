# Link import format

The bulk import (Admin → Import, or `manage.py import_links`) reads a CSV file, or an Excel workbook (.xlsx), with the columns of `data/corrected_links.csv` and, optionally, four trunk-detail columns. The link list export (Exports → Link list, S13) writes exactly this format, as CSV or Excel, so an export can be imported again without changes.

## File

- CSV, comma-separated, UTF-8 with or without a byte-order mark; Windows (CRLF) or Unix line ends. In Excel: Save As → **CSV UTF-8 (comma delimited)**. A semicolon-separated file is refused.
- Or an Excel workbook (.xlsx): its first sheet is read the same way, cells as text (S13). The import keeps the sheet as CSV text, with the SHA-256 of the uploaded file. Any other file gives "This is not an Excel workbook (.xlsx) or a CSV file."
- The first row is the header with the 11 required columns, in any order, and optionally the 4 trunk-detail columns. Other columns are ignored. Download an empty template from the Import page (`/import/template.csv`); it has all 15 columns.
- Rows are numbered as a spreadsheet shows them: the header is row 1, the first link is row 2. Empty rows are skipped.
- Up to 10 MB.

## Columns

| Column | Required | Allowed values | Stored as |
| --- | --- | --- | --- |
| `link_id` | No | `L` followed by at least 4 digits (`L0001`, `L10000`). Blank: the next free number is given | the link's permanent number |
| `type` | Yes | `NT-IT`, `NT-NT`, `NT-TR`, `TR-TR` (either order). Must match the two racks: NT = network rack, IT = IT rack, TR = telecom-room cross-connect | checked only |
| `media` | Yes | `Fiber` or `Copper` (any case; `fibre` accepted) | link media |
| `trunk_type` | Yes | `MPO-24` or `MPO-24 (12 x LC duplex)`; `UTP-6` or `UTP trunk (6 x RJ45)` | `MPO-24` or `UTP-6` |
| `usable_ports` | Yes | `12` for MPO-24, `6` for UTP-6 | checked only |
| `end_a` | Yes | Full trunk position label, for example `DC01-P01-NT01-FPP42-01` | end A |
| `end_b` | Yes | Full trunk position label, for example `DC01-P01-IT01-FPP41-01` | end B |
| `status` | Yes | `OK` (= active, as in the corrected list), `active`, `planned`, `decommissioned` | link status |
| `source_cell` | No | Where the link came from: an Excel cell (`C2`) or `TR diagram` | `source_cell` |
| `original_excel_text` | No | The original text of that cell | `source_text` |
| `note` | No | Free text | `note` |
| `cable_id` | Optional column | Up to 50 characters | cable ID |
| `length_m` | Optional column | Metres, 0.1 to 9999.9, one decimal (`12.5`) | length |
| `polarity` | Optional column | Up to 30 characters, for example `Method B` | MPO polarity method |
| `install_date` | Optional column | A date such as `2026-11-20`, not in the future | install date |

When a trunk-detail column is in the file, its values are stored on new links and compared for existing ones; when it is not, existing links' details are left as they are and not compared. Errors: `Length must be 0.1 to 9999.9 m`, `Install date can't be in the future`, `Install date must be a date such as 2026-11-20`, `Cable ID is longer than 50 characters`, `MPO polarity is longer than 30 characters`.

## What an import does

1. **Upload runs a dry run.** Every row is checked and applied inside a transaction that is always undone, so the database rules (occupied position, media, trunk type, same panel) check every row. Nothing is saved.
2. **Every error is listed with its row**, for example:
   - `Unknown panel FPP03 (U3 is copper: CPP03?)`
   - `Position already used by row 87` (twice in the file) or `Position already used by L0001` (already in the catalog). Only planned and active rows count: a decommissioned link can share a position with the link that replaced it (rule 1), as in the link list export.
   - `Media mismatch: fiber trunk on a copper panel`
   - `Type should be NT-IT`, `Usable ports must be 12 for MPO-24`, `Bad link ID L12A`, `Link ID also on row 14`
3. **Commit is all or none.** It is possible only when the dry run has 0 errors, needs a reason, and checks every row again (the catalog may have changed since). If any row fails, nothing is saved.

Rules for link IDs that already exist in the catalog:

- A row identical to the existing link (both ends, media, trunk type, status, source, note, and the trunk details whose columns are in the file) is **unchanged** and writes no history.
- A row with the same link ID but any different value is an **error** naming the fields, for example `L0001 already exists with different values (end_b)`. Imports never re-patch, decommission or delete links; do that in the app, one link at a time, with its own reason.

Each created link gets one history row with the importing user and the reason `<commit reason> (import #<n>, row <r>)`. The link number sequence moves past the highest number imported, so the next new link continues from there (L0378 after the corrected list). Every import is kept as a record with its exact file, who ran it, when, and its result.
