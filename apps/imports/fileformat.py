"""The link import format: the 11 columns of data/corrected_links.csv (see docs/import-format.md).

This module reads a CSV file and checks every row on its own and against the rest of the
file. Checks that need the catalog's rules (occupied positions, media, trunk fit) are made by
the database when the rows are applied (services.py).
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field

from apps.catalog.models import Rack, TrunkPosition
from apps.catalog.services import POSITION_LABEL

COLUMNS = [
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
]

MEDIA = {"fiber": "fiber", "fibre": "fiber", "copper": "copper"}
TRUNK_TYPES = {
    "mpo-24": "MPO-24",
    "mpo-24 (12 x lc duplex)": "MPO-24",
    "utp-6": "UTP-6",
    "utp trunk (6 x rj45)": "UTP-6",
}
TRUNK_PORTS = {"MPO-24": 12, "UTP-6": 6}
STATUSES = {
    "ok": "active",
    "active": "active",
    "planned": "planned",
    "decommissioned": "decommissioned",
}
ROLE_CODES = {"network": "NT", "it": "IT", "cross_connect": "TR"}
TYPE_ORDER = {"NT": 0, "IT": 1, "TR": 2}
LINK_ID = re.compile(r"^L(\d{4,})$")


class FileError(Exception):
    """The file as a whole cannot be read (wrong encoding, missing columns, no rows)."""


@dataclass
class RowError:
    row: int
    label: str
    problem: str

    def as_dict(self) -> dict:
        return {"row": self.row, "label": self.label, "problem": self.problem}


@dataclass
class ImportRow:
    row: int
    values: dict
    number: int | None = None
    media: str = ""
    trunk_type: str = ""
    status: str = ""
    position_a: TrunkPosition | None = None
    position_b: TrunkPosition | None = None
    errors: list[RowError] = field(default_factory=list)

    @property
    def label(self) -> str:
        return self.values.get("link_id") or self.values.get("end_a") or ""

    def error(self, problem: str, label: str | None = None) -> None:
        self.errors.append(RowError(self.row, label if label is not None else self.label, problem))

    @property
    def link_fields(self) -> dict:
        """Fields stored on the link (type and usable ports follow from the data)."""
        return {
            "media": self.media,
            "trunk_type": self.trunk_type,
            "status": self.status,
            "source_cell": self.values["source_cell"],
            "source_text": self.values["original_excel_text"],
            "note": self.values["note"],
        }


# ---------------------------------------------------------------- reading


def decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FileError(
            "The file is not UTF-8. In Excel use Save As → CSV UTF-8 (comma delimited)."
        ) from exc


def read_rows(text: str) -> list[ImportRow]:
    """Parse CSV text into rows numbered as a spreadsheet shows them (header = row 1)."""
    text = text.lstrip("﻿")
    first_line = text.split("\n", 1)[0]
    if ";" in first_line and "," not in first_line:
        raise FileError("Use comma-separated CSV (Excel: CSV UTF-8).")
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader)
    except StopIteration as exc:
        raise FileError("No rows.") from exc
    header = [h.strip().lower() for h in header]
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        word = "column" if len(missing) == 1 else "columns"
        raise FileError(f"Missing {word}: {', '.join(missing)}")
    index = {name: header.index(name) for name in COLUMNS}

    rows = []
    for line_number, cells in enumerate(reader, start=2):
        if not any(cell.strip() for cell in cells):
            continue
        cells = cells + [""] * (len(header) - len(cells))
        values = {name: cells[i].strip() for name, i in index.items()}
        rows.append(ImportRow(row=line_number, values=values))
    if not rows:
        raise FileError("No rows.")
    return rows


# ---------------------------------------------------------------- checking


class PositionIndex:
    """Every trunk position by full label, plus panel media by rack and U for hints."""

    def __init__(self):
        positions = TrunkPosition.objects.select_related("panel__rack__room__site", "endpoint")
        self.positions = {p.label: p for p in positions}
        self.racks = {
            r.label: r for r in Rack.objects.select_related("room__site").prefetch_related("panels")
        }

    def find(self, label: str) -> tuple[TrunkPosition | None, str]:
        """The position, or None and the reason it was not found."""
        label = label.strip().upper()
        match = POSITION_LABEL.match(label)
        if not match:
            return None, f"Not a position label: {label or '(empty)'}"
        position = self.positions.get(label)
        if position is not None:
            return position, ""
        rack_label = f"{match['site']}-{match['room']}-{match['rack']}"
        rack = self.racks.get(rack_label)
        if rack is None:
            return None, f"Unknown rack {rack_label}"
        u = int(match["u"])
        code = f"{match['kind']}{match['u']}"
        at_u = [p for p in rack.panels.all() if p.u_position == u]
        if not at_u:
            return None, f"Unknown panel {code} (no panel at U{u} in {rack.code})"
        other = at_u[0]
        wanted = "fiber" if match["kind"] == "FPP" else "copper"
        if other.media != wanted:
            return None, f"Unknown panel {code} (U{u} is {other.media}: {other.code}?)"
        return None, f"Unknown position {label} ({other.code} has positions 01–04)"


def expected_type(a: TrunkPosition, b: TrunkPosition) -> str:
    codes = sorted(
        (ROLE_CODES[a.panel.rack.role], ROLE_CODES[b.panel.rack.role]), key=TYPE_ORDER.get
    )
    return "-".join(codes)


def check_rows(rows: list[ImportRow], index: PositionIndex | None = None) -> None:
    """Check every row on its own and against the other rows; errors go on each row."""
    index = index or PositionIndex()
    link_rows: dict[int, int] = {}
    position_rows: dict[str, int] = {}

    for row in rows:
        v = row.values

        link_id = v["link_id"].upper()
        if link_id:
            match = LINK_ID.match(link_id)
            if not match:
                row.error(f"Bad link ID {v['link_id']} (expected L followed by digits)", link_id)
            else:
                row.number = int(match[1])
                if row.number in link_rows:
                    row.error(f"Link ID also on row {link_rows[row.number]}", link_id)
                else:
                    link_rows[row.number] = row.row

        media = MEDIA.get(v["media"].lower())
        if media is None:
            row.error(f"Unknown media {v['media'] or '(empty)'} (fiber or copper)")
        row.media = media or ""

        trunk = TRUNK_TYPES.get(re.sub(r"\s+", " ", v["trunk_type"].lower().replace("×", "x")))
        if trunk is None:
            row.error(f"Unknown trunk type {v['trunk_type'] or '(empty)'} (MPO-24 or UTP-6)")
        row.trunk_type = trunk or ""

        if trunk:
            want = TRUNK_PORTS[trunk]
            if v["usable_ports"] != str(want):
                row.error(f"Usable ports must be {want} for {trunk}")

        status = STATUSES.get(v["status"].lower())
        if status is None:
            row.error(
                f"Unknown status {v['status'] or '(empty)'} (OK, active, planned, decommissioned)"
            )
        row.status = status or ""

        for side, column in (("a", "end_a"), ("b", "end_b")):
            position, problem = index.find(v[column])
            if position is None:
                row.error(problem, v[column])
                continue
            setattr(row, f"position_{side}", position)
            if position.label in position_rows:
                row.error(
                    f"Position already used by row {position_rows[position.label]}", position.label
                )
            else:
                position_rows[position.label] = row.row

        if row.position_a and row.position_b:
            want_type = expected_type(row.position_a, row.position_b)
            given = v["type"].upper()
            if given and sorted(given.split("-")) != sorted(want_type.split("-")):
                row.error(f"Type should be {want_type}", v["type"])
            elif not given:
                row.error(f"Type should be {want_type}", "(empty)")


def template_csv() -> str:
    return ",".join(COLUMNS) + "\r\n"
