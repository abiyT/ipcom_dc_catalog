"""Exports (FR-12, WF-18): the link list in the import format, and the rack elevation grid.

- `link_rows`: every link of the site in link-number order, in the import format (the 11 columns
  of corrected_links.csv plus the four trunk-detail columns, S13 A2), full labels throughout.
  Exported as CSV (UTF-8 with a byte-order mark, CRLF) or XLSX; both re-import with no changes.
- `site_grid`: the whole site in the layout of the old workbook (Rack_Elivation_Revised.xlsx),
  worked out from the corrected list's source cells (S13 A3, A4): one sheet, U42 on row 2 down
  to U2 on row 42 (row = 44 - U) for P01 (left) and P02 (right), rows 61-101 (row = 103 - U)
  for P04 (left) and P03 (right); NT01 positions 01-04 in columns C-F and NT02 in J-M for the
  left pod, Q-T and X-AA for the right pod. Each cell reads "<position> -> <far end>" or
  "<position> -> spare".
- `rack_grid`: one rack in the same cell style: a row per U from the top, the panel code, then
  positions 01-04. Works for every rack.

Grids show live (planned and active) links only (S13 A6). The same data gives the same bytes.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass

from apps.core import xlsx

from .models import Link, Panel, Rack, Site, TrunkPosition

LINK_COLUMNS = [
    "link_id",
    "type",
    "media",
    "trunk_type",
    "usable_ports",
    "end_a",
    "end_b",
    "status",
    "source_cell",
    "original_excel_text",
    "note",
    "cable_id",
    "length_m",
    "polarity",
    "install_date",
]
MEDIA_TEXT = {"fiber": "Fiber", "copper": "Copper"}
TRUNK_TEXT = {"MPO-24": "MPO-24 (12 x LC duplex)", "UTP-6": "UTP trunk (6 x RJ45)"}
TRUNK_PORTS = {"MPO-24": "12", "UTP-6": "6"}
ROLE_CODES = {"network": "NT", "it": "IT", "cross_connect": "TR"}
TYPE_ORDER = {"NT": 0, "IT": 1, "TR": 2}
ARROW = " -> "
SPARE = "spare"


# ---------------------------------------------------------------- shared lookups


@dataclass
class SitePositions:
    """Every trunk position of a site with its label and rack, and the live link on each."""

    by_endpoint: dict[int, TrunkPosition]
    live: dict[int, Link]

    @classmethod
    def load(cls, site: Site, rack: Rack | None = None) -> SitePositions:
        positions = TrunkPosition.objects.select_related("panel__rack__room__site")
        if rack is not None:
            positions = positions.filter(panel__rack=rack)
        else:
            positions = positions.filter(panel__rack__room__site=site)
        by_endpoint = {p.endpoint_id: p for p in positions}
        live = {}
        links = Link.objects.filter(status__in=Link.LIVE_STATUSES)
        if rack is not None:
            links = links.filter(end_a__trunk_position__panel__rack=rack) | links.filter(
                end_b__trunk_position__panel__rack=rack
            )
        for link in links:
            live[link.end_a_id] = link
            live[link.end_b_id] = link
        return cls(by_endpoint, live)

    def far_label(self, position: TrunkPosition, far_labels: dict[int, str]) -> str:
        link = self.live.get(position.endpoint_id)
        if link is None:
            return SPARE
        far = link.end_b_id if link.end_a_id == position.endpoint_id else link.end_a_id
        return far_labels.get(far, "")


def _far_labels(links: dict[int, Link], known: dict[int, TrunkPosition]) -> dict[int, str]:
    """Labels of every link end (also ends outside the positions loaded)."""
    ends = set()
    for link in links.values():
        ends.update({link.end_a_id, link.end_b_id})
    labels = {eid: p.label for eid, p in known.items() if eid in ends}
    missing = ends - set(labels)
    if missing:
        for p in TrunkPosition.objects.filter(endpoint_id__in=missing).select_related(
            "panel__rack__room__site"
        ):
            labels[p.endpoint_id] = p.label
    return labels


def cell_text(position: TrunkPosition, far: str) -> str:
    return f"{position.label}{ARROW}{far}"


# ---------------------------------------------------------------- link list


def link_type(a: TrunkPosition, b: TrunkPosition) -> str:
    codes = sorted(
        (ROLE_CODES[a.panel.rack.role], ROLE_CODES[b.panel.rack.role]), key=TYPE_ORDER.get
    )
    return "-".join(codes)


def _text(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def link_rows(site: Site) -> list[list[str]]:
    """Header and one row per link of the site (any status), in link-number order."""
    positions = {
        p.endpoint_id: p
        for p in TrunkPosition.objects.filter(panel__rack__room__site=site).select_related(
            "panel__rack__room__site"
        )
    }
    rows = [list(LINK_COLUMNS)]
    links = Link.objects.filter(end_a__trunk_position__panel__rack__room__site=site).order_by(
        "number"
    )
    for link in links:
        a, b = positions[link.end_a_id], positions.get(link.end_b_id)
        if b is None:  # an end on another site: not possible with one site, kept safe
            b = TrunkPosition.objects.select_related("panel__rack__room__site").get(
                endpoint_id=link.end_b_id
            )
        rows.append(
            [
                link.link_id,
                link_type(a, b),
                MEDIA_TEXT.get(link.media, link.media),
                TRUNK_TEXT.get(link.trunk_type, link.trunk_type),
                TRUNK_PORTS.get(link.trunk_type, ""),
                a.label,
                b.label,
                link.status,
                link.source_cell,
                link.source_text,
                link.note,
                link.cable_id,
                _text(link.length_m),
                link.polarity,
                _text(link.install_date),
            ]
        )
    return rows


def link_csv(site: Site) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerows(link_rows(site))
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def link_xlsx(site: Site) -> bytes:
    return xlsx.workbook([("Links", link_rows(site))])


# ---------------------------------------------------------------- the old workbook's grid

# (room, rack) → (first row offset, first column index) in the old workbook: row = offset - U,
# columns are 0-based (C = 2). Taken from the 372 source cells of corrected_links.csv.
TOP, BOTTOM = 44, 103
GRID_BLOCKS = {
    ("P01", "NT01"): (TOP, 2),
    ("P01", "NT02"): (TOP, 9),
    ("P02", "NT01"): (TOP, 16),
    ("P02", "NT02"): (TOP, 23),
    ("P04", "NT01"): (BOTTOM, 2),
    ("P04", "NT02"): (BOTTOM, 9),
    ("P03", "NT01"): (BOTTOM, 16),
    ("P03", "NT02"): (BOTTOM, 23),
}
HEADER_ROWS = {TOP: 1, BOTTOM: 60}
GRID_WIDTH = 27  # A..AA
GRID_HEIGHT = BOTTOM - 1  # U1 of the bottom block is row 102


def site_grid(site: Site) -> list[list[str]]:
    """The whole site in the old workbook's layout (S13 A3)."""
    grid = [[""] * GRID_WIDTH for _ in range(GRID_HEIGHT)]
    racks = {
        (r.room.code, r.code): r
        for r in Rack.objects.filter(room__site=site, role=Rack.Role.NETWORK).select_related(
            "room__site"
        )
    }
    loaded = SitePositions.load(site)
    far = _far_labels(loaded.live, loaded.by_endpoint)
    panels_at: dict[tuple[int, int], str] = {}
    for position in sorted(loaded.by_endpoint.values(), key=lambda p: p.pk):
        rack = position.panel.rack
        key = (rack.room.code, rack.code)
        if key not in GRID_BLOCKS or rack.room.site_id != site.pk:
            continue
        offset, column = GRID_BLOCKS[key]
        u = position.panel.u_position
        row = offset - u
        grid[row - 1][column + position.number - 1] = cell_text(
            position, loaded.far_label(position, far)
        )
        panels_at[(offset, u)] = position.panel.code
    for (room, code), (offset, column) in GRID_BLOCKS.items():
        rack = racks.get((room, code))
        if rack is not None:
            grid[HEADER_ROWS[offset] - 1][column] = rack.label
        for u in range(1, rack.height_u + 1 if rack else 43):
            row = offset - u
            if 1 < row <= GRID_HEIGHT and row != HEADER_ROWS[offset]:
                grid[row - 1][0] = f"U{u}"
                grid[row - 1][1] = panels_at.get((offset, u), "")
    for header in HEADER_ROWS.values():
        grid[header - 1][0] = "U"
        grid[header - 1][1] = "Panel"
    return grid


def site_grid_xlsx(site: Site) -> bytes:
    return xlsx.workbook([(site.code, site_grid(site), {"bold_rows": set(HEADER_ROWS.values())})])


# ---------------------------------------------------------------- one rack


def rack_grid(rack: Rack) -> list[list[str]]:
    """One rack: a row per U from the top, the panel code, then positions 01-04."""
    loaded = SitePositions.load(rack.room.site, rack=rack)
    far = _far_labels(loaded.live, loaded.by_endpoint)
    by_u: dict[int, tuple[Panel, dict[int, TrunkPosition]]] = {}
    for position in loaded.by_endpoint.values():
        panel = position.panel
        by_u.setdefault(panel.u_position, (panel, {}))[1][position.number] = position
    width = max([4] + [max(found) for _, found in by_u.values()])
    rows = [["U", "Panel"] + [f"{n:02d}" for n in range(1, width + 1)]]
    for u in range(rack.height_u, 0, -1):
        if u not in by_u:
            rows.append([f"U{u}", ""] + [""] * width)
            continue
        panel, found = by_u[u]
        cells = [
            cell_text(found[n], loaded.far_label(found[n], far)) if n in found else ""
            for n in range(1, width + 1)
        ]
        rows.append([f"U{u}", panel.code] + cells)
    return rows


def rack_grid_xlsx(rack: Rack) -> bytes:
    return xlsx.workbook([(rack.label, rack_grid(rack))])
