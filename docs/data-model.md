# Data model

The catalog stores DC01's structured cabling as a hierarchy of physical locations and as links between trunk positions. It lives in the Django app `apps/catalog`. Labels are computed from the hierarchy and never stored. PostgreSQL enforces the connectivity rules itself, so no screen, import or script can save a conflict.

Source: PRD sections "Data model" and "Labeling convention"; built in slice S02.

## Entities

```
Site ─< Room ─< Rack ─< Panel ─< TrunkPosition ─< Port
                                      │ 1:1
                                   Endpoint >─ Link (end A, end B) ─< PortOverride
RackTemplate ─< RackTemplateSlot >─ PanelTemplate
```

| Model | Represents | Key fields and rules |
| --- | --- | --- |
| `Site` | The data centre | `code` DC + 2 digits (DC01), unique |
| `Room` | A pod or a telecom room | `code` P + 2 digits for pods, TR + 2 digits for telecom rooms; unique within the site |
| `Rack` | A cabinet | `code` NT, IT or CR + 2 digits, matching `role` (network, it, cross_connect); unique within the room; `height_u` (42); `template` it was built from |
| `Panel` | A 1U patch panel | `u_position` (unique in the rack, inside the rack's height); `media` fiber or copper; `position_count` 4; `ports_per_position` 12 (fiber) or 6 (copper); `roles` (S14): one position role per position, copied from the template or chosen when the panel is added |
| `TrunkPosition` | One MPO adapter or copper trunk slot | `number` 1–4, left to right from the front; exactly one `Endpoint` |
| `Port` | One usable port of a position | `number` 1–12 (fiber) or 1–6 (copper); `condition` ok, faulty or reserved; `note` |
| `Endpoint` | One end of a link | `kind` trunk_position today; device_port in phase 2, so links never need migrating (PRD rule 6) |
| `Link` | The trunk cable between two endpoints | `number` = permanent ID shown as L0001; `end_a`, `end_b`; `media`; `trunk_type` MPO-24 or UTP-6; `cable_id`; `length_m`; `polarity`; `install_date`; `status` planned, active or decommissioned; `note`; `source_cell` and `source_text` (the Excel cell or "TR diagram" and the original text it came from, S03) |
| `PortOverride` | Port n at end A connected to port m at end B | one-to-one per link and side among active overrides; `reason` required; `active` (S12): an ended override stays in history but no longer changes the mapping |
| `PanelTemplate` | Fiber 1U (4 × MPO-24, 48 ports), Copper 1U (4 × UTP-6, 24 ports) | `media`, `position_count` 1–4, `ports_per_position` and `trunk_type` follow the media; media and positions are fixed once a rack template uses it (S14) |
| `RackTemplate` | Standard network rack, Standard IT rack, Telecom cross-connect | `name` (unique), `role`, `height_u`; `code` NETWORK, IT and TELECOM for the standard ones (Add pod uses NETWORK and IT), RT0004… for templates made in the app |
| `RackTemplateSlot` | A panel template at a U position in a rack template | network: fiber U42, 40, 38, 36, 34, 32, 30 and copper U9, 8, 6, 5, 3, 2; IT: FPP41, CPP39; telecom: FPP13, 11, 10 and CPP8, 6, 5, 3, 2. `roles` (S14) as on panels; `active` (S14): a panel removed from a template stays in history, and only active panels are unique per U (`catalog_templateslot_unique_u`) |
| `Change` | One change in the change log, #n (S12) | `user`, `created_at`, `reason` (required, database check `catalog_change_reason`), `action` (build site, import, add link, re-patch, decommission, edit trunk details, set port status, override a port, end override, QR code address, add rack, add pod, add panel, move panel, edit template, mark installed (S14), revert, other), `subject` (the object, for example "L0298 → L0378"), `reverts` (the change a revert undoes; one revert per change), `racks` and `links` it touched (for the log's filters); never deleted |
| `CatalogSetting` | Settings an administrator changes in the app (S10 amendment v2) | one row (id 1, database check `catalog_setting_single_row`); `qr_base_url`, the address printed in every rack QR code (`http(s)://host[:port]`, blank = `CATALOG_PUBLIC_URL`, then the page's own address); changed only with a reason, kept in history, never deleted |

Every catalog model has a `Historical…` twin table (django-simple-history) holding each version of each row.

### Position roles (S14)

Each panel and each template panel says what its positions are for in the standard cabling, one role per position (`PositionRole`): none (—), `nt01` From NT01, `nt02` From NT02 (an IT rack's uplinks), `it` To an IT rack (a network rack's downlinks), `partner` To the partner rack, `other` (planned by hand). Migration `0009_grow` gave the standard templates and every existing panel their roles from the PRD panel layout table: network FPP42–36 and CPP09–05 `it` ×4, FPP34 `it, it, other, other`, CPP03 `it, it, partner, partner`, FPP32 and CPP02 `other` ×4, FPP30 `other, other, partner, —`; IT FPP41 and CPP39 `nt01, nt01, nt02, nt02`; cross-connect FPP13 `other, —, —, —`, the rest `other` ×4.

The link planner (`apps.catalog.growth`) uses them: a new rack's run of From NT01 (NT02) positions on a panel takes a block of the same number of spare, consecutive "To an IT rack" positions of the same media on one panel of NT01 (NT02) in the same room, top U first; in a new pod IT01–IT09 take the blocks in order and partner positions on NT01 join the same U and position on NT02. A rack's or pod's links are planned all or none, as `planned` links with end A on the network rack.

### Derived values (not stored)

- **Position status:** `in_use` when the position has a planned or active link, otherwise `spare`.
- **Port status:** `faulty` or `reserved` when an administrator set that condition; otherwise `in_use` when its position has a planned or active link, otherwise `free`.
- **Port mapping:** inside a link, port n at end A connects to port n at end B. A `PortOverride` (A port → B port) replaces that for its two ports; a port whose partner number is taken by an override has no far end until another override gives it one (`services.far_end_port`).

## Labels

`labels.py` builds every label from where the object sits:

```
<Site>-<Room>-<Rack>-<Panel>-<Position>[-P<Port>]        DC01-P01-NT01-FPP42-03-P07
```

| Level | Full | Short (inside the rack's pages) |
| --- | --- | --- |
| Rack | DC01-P01-NT01 | NT01 |
| Panel | DC01-P01-NT01-FPP42 | FPP42 |
| Trunk position | DC01-P01-NT01-FPP42-03 | FPP42-03 |
| Port | DC01-P01-NT01-FPP42-03-P07 | FPP42-03-P07 |
| Link (both cable ends) | DC01-P01-NT01-FPP42-03 / DC01-P01-IT02-FPP41-01 | |

The panel code is FPP (fiber) or CPP (copper) plus the two-digit U. When a panel moves or a rack is renamed, labels change at once and the old values stay in history. A link's ID (L + at least 4 digits, from the sequence `catalog_link_number_seq`) never changes and is never reused.

## Database rules

The connectivity rules are PostgreSQL triggers and constraints (migrations `0001_initial` and `0002_database_rules`). A refusal is a check violation (SQLSTATE 23514, Django `IntegrityError`) whose constraint name is the rule name below.

| Rule name | Refuses | PRD |
| --- | --- | --- |
| `catalog_link_position_free` | A second planned or active link on a position (both endpoints are locked first, so two saves at once cannot both pass) | Rule 1 |
| `catalog_link_same_media` | Ends on panels of different media, or a link whose media differs from its panels | Rule 2 |
| `catalog_link_trunk_fits` | A trunk type whose media or port count does not fit both panels | Rule 2 |
| `catalog_link_same_panel` | Both ends on the same panel | Rule 3 |
| `catalog_link_distinct_ends` | The same endpoint at both ends | Rule 3 |
| `catalog_link_ends_fixed` | Changing a link's ends (a re-patch decommissions the link and creates a new one) | Administrator workflows |
| `catalog_link_number_fixed` | Changing a link's permanent ID | Labeling convention |
| `catalog_panel_u_in_rack` | A panel outside its rack's height | Panel layout |
| `catalog_override_port_range` | An override port outside the trunk's ports (1–12 fiber, 1–6 copper) | Rule 4 |
| `catalog_override_reason` | An override without a reason | Rule 4 |
| `catalog_no_hard_delete` | `DELETE` on any catalog or history table | Rule 5 |
| `…_reason_not_empty` | A history row with an empty reason (one constraint per historical table, for example `catalog_historicallink_reason_not_empty`) | Change records |

Codes and numbers are check and unique constraints: `catalog_site_code_format`, `catalog_room_code_format`, `catalog_room_unique_code`, `catalog_rack_code_format`, `catalog_rack_unique_code`, `catalog_rack_height_range`, `catalog_panel_unique_u`, `catalog_panel_position_count_range`, `catalog_panel_ports_fit_media`, `catalog_position_unique`, `catalog_position_number_range`, `catalog_port_unique`, `catalog_port_number_range`, `catalog_link_number_min`, `catalog_override_unique_a`, `catalog_override_unique_b`, `catalog_paneltemplate_fits_media`, `catalog_templateslot_unique_u`.

## History and reasons

Every change to a catalog row writes a history row with the user, the time, the full row values (so before and after can be compared) and a reason.

- Code changes the catalog inside `apps.catalog.history.change_reason("why", user=...)`. Saving a catalog model outside it raises `MissingChangeReason` before anything reaches the database.
- The history user comes from the signed-in request (`HistoryRequestMiddleware`) or from `change_reason(..., user=...)` for commands and imports.
- The database refuses an empty reason (`…_reason_not_empty`), and history rows can never be deleted (`catalog_no_hard_delete`).
- **Change sets (S12).** The outermost `change_reason` is one `Change`: it runs in a transaction, creates the change row and passes its number to PostgreSQL (`set_config('catalog.change', …)`). Every history row written inside it, bulk ones included, records it in its `history_change` column, whose default reads that setting. Nested `change_reason` calls join the open change and set only their own rows' reason; the import is one change whose rows keep "<reason> (import #n, row r)". When the change closes, its action, object, racks and links are worked out from its rows (`apps.catalog.changes`). A change that wrote nothing is rolled back. History written before S12 was grouped into changes by migration `0008_group_history`. The standard templates seeded in S02 had no history; migration `0010_template_history` recorded them as created, in one change "Edit template · Standard templates" with no user (shown as "System"), so later template edits can be reverted.
- **Revert (S12).** `apps.catalog.revert` puts back what one change did, newest row first, in one transaction, as a new change "Revert" (`reverts`). Edited fields go back to their earlier values; a link the change created is decommissioned and an override it created is ended. It is refused if the change was already reverted, if it created racks, panels, positions or ports, if anything in it has changed since (revert the newest change first), or if a database rule refuses the result.

## Building structure

`apps.catalog.services`:

- `build_panel(rack, u, panel_template)` creates the panel, its 4 positions with their endpoints, and their ports (12 or 6 each).
- `build_rack(room, code, rack_template)` creates the rack and every panel its template lists: a standard IT rack gets 2 panels, 8 positions and 72 ports; a network rack 13 panels, 52 positions and 480 ports; a telecom cross-connect 8 panels, 32 positions and 264 ports.
- `create_link`, `decommission_link`, `set_port_condition`, `add_port_override`, `move_panel`, `far_end_port`, `find_position(label)`.

`apps.catalog.growth` (S14), each one change in the change log with its action: `add_rack` (with the standard links as planned if asked), `add_pod` (NT01, NT02 and IT01–IT09 from the standard templates, with 72 dual-homing and 3 partner links as planned), `add_panel`, `move_panel`, `mark_installed`, `save_rack_template`, `duplicate_rack_template`, `save_panel_template`; previews and capacity messages for the Grow page. Changing a template never changes racks already built from it.
