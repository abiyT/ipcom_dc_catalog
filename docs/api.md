# DC Catalog · read-only API

For other systems and scripts: racks, panels, positions, ports and links as JSON (PRD FR-15). The API is **read-only**: nothing can be changed through it. Changes go through the app's forms, each with a reason.

Every answer is JSON. Labels are always the full form (`DC01-P03-NT01-FPP36-01-P07`); link IDs (`L0298`) never change.

## Sign-in and tokens

The API uses the same accounts and roles as the app.

- **In a browser:** sign in to the app as usual, then open `/api/` or any address below.
- **From a script:** an administrator issues an API token on Admin → Users → the user's menu → **API tokens** (`/users/`). The token (`dcc_` and 40 characters) is shown once; copy it then. Send it with every request:

  ```
  Authorization: Bearer dcc_…
  ```

  The token acts as its user. Give each system its own viewer account and token, so one can be revoked without affecting the others. A token in the address (`?token=`) is ignored. "Last used" on the token page shows when it was last used, to the minute.

- Revoking a token, or disabling its user, stops it at once.

## Paging

Lists come in pages of 100. Ask for up to 1,000 with `page_size`, and choose a page with `page`:

```
GET /api/ports/?status=free&page_size=50&page=2
```

Each list answer has:

| Field | Meaning |
| --- | --- |
| `count` | Number of matching objects |
| `page`, `pages`, `page_size` | This page, the number of pages, objects per page |
| `next`, `previous` | Addresses of the next and previous pages (keeping your filters), or null |
| `results` | The objects on this page |

Lists are in site order: pods before telecom rooms, then room, rack role (network, IT, cross-connect) and code, panels from the top U down, positions and ports in number order. Links are in link ID order.

## Errors

| Status | When | `detail` |
| --- | --- | --- |
| 400 | A filter or paging value is wrong | For example "media must be fiber or copper." or "Unknown rack: DC01-P09-NT01." |
| 401 | Not signed in and no token | "Sign in or send an API token." |
| 401 | Unknown or revoked token, or its user is disabled | "Invalid or revoked API token." |
| 403 | Signed in with a temporary password | "Set a new password before using the API." |
| 403 / 405 | Any write method (POST, PUT, PATCH, DELETE) | "The API is read-only." |
| 404 | No such object, page or address | For example "No link L9999." |

Filter values are not case-sensitive. Rack, panel and position filters take full labels; `label` matches part of a full label.

## Racks

`GET /api/racks/` and `GET /api/racks/<id>/`

Filters: `room` (`P03`), `role` (`network`, `it`, `cross_connect`), `label` (part of the label, for example `P03-IT07`).

Fields: `id`, `label`, `url`, `page_url`, `phone_url` (the rack's QR page), `site`, `room`, `room_type` (`pod` or `telecom`), `code`, `role`, `height_u`, `panels`, `positions`, `positions_in_use`.

## Panels

`GET /api/panels/` and `GET /api/panels/<id>/`

Filters: `rack` (full rack label, for example `/api/panels/?rack=DC01-P03-NT01`), `room`, `media` (`fiber` or `copper`), `label`.

Fields: `id`, `label`, `url`, `page_url`, `rack`, `rack_id`, `room`, `u`, `media`, `trunk_type` (`MPO-24` or `UTP-6`), `positions`, `ports_per_position`, `positions_in_use`.

## Positions

`GET /api/positions/` and `GET /api/positions/<id>/`

Filters: `rack`, `panel` (full panel label, `DC01-P03-NT01-FPP36`), `room`, `media`, `state` (`in_use`, `planned`, `spare`), `label` (for example `/api/positions/?label=P03-IT07`).

Fields: `id`, `label`, `url`, `page_url`, `rack`, `panel`, `number`, `media`, `state`, `link` (`link_id`, `status`, `url`, or null when spare), `far_end` (the full label at the other end, or null).

## Ports

`GET /api/ports/` and `GET /api/ports/<id>/`

Filters: `rack`, `panel`, `position` (full position label, `DC01-P03-IT07-FPP41-01`), `room`, `media`, `status` (`in_use`, `free`, `faulty`, `reserved`, for example `/api/ports/?status=faulty`), `label`.

Fields: `id`, `label`, `url`, `page_url`, `position`, `number`, `status`, `condition` (`ok`, `faulty`, `reserved`), `note`, `link`, `far_end_port` (the port at the other end, n → n unless a port override says otherwise; null when spare or when an override leaves it without a partner).

`status` is what the panel page shows: faulty or reserved when an administrator set it, otherwise in use when the position has a planned or active link, otherwise free.

## Links

`GET /api/links/` and `GET /api/links/<link ID>/` (for example `/api/links/L0298/`)

By default the list has **active and planned** links. Filters: `status` (`active`, `planned`, `decommissioned` or `all`), `media` (for example `/api/links/?media=fiber`), `rack` (either end), `room` (either end), `label` (part of either end's label).

Fields: `link_id`, `url`, `page_url`, `status`, `media`, `trunk_type`, `end_a` and `end_b` (each with `label` and `rack`), `cable_id`, `length_m` (text, for example "7.5", or null), `polarity`, `install_date` (`YYYY-MM-DD` or null), `note`, `source_cell` (the Excel cell it was imported from), `overrides` (active port overrides: `a_port`, `b_port`, `reason`).

## Examples

The index lists the five lists:

```
GET /api/
{"site": "DC01", "endpoints": {"racks": "/api/racks/", "panels": "/api/panels/", ...}}
```

`curl` (Linux or macOS), with the server's address:

```
curl -H "Authorization: Bearer dcc_…" "https://dccatalog.example/api/links/?media=fiber&page_size=500"
curl -H "Authorization: Bearer dcc_…" "https://dccatalog.example/api/ports/?status=faulty"
```

PowerShell (Windows):

```
$h = @{ Authorization = "Bearer dcc_…" }
Invoke-RestMethod "https://dccatalog.example/api/positions/?label=P03-IT07" -Headers $h
(Invoke-RestMethod "https://dccatalog.example/api/links/L0298/" -Headers $h).end_b.label
```

Reading every page of a list (PowerShell; `next` is a relative address):

```
$base = "https://dccatalog.example"
$url = "/api/ports/?page_size=1000"
$all = @()
while ($url) {
  $page = Invoke-RestMethod ($base + $url) -Headers $h
  $all += $page.results
  $url = $page.next
}
$all.Count
```
