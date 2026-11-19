"""Utilisation report figures (FR-09; WF-09).

One report at four levels: site, room, rack and panel (WF-09 note 1). At each level the rows are
one level down (rooms, racks, panels, trunk positions), with a total row, and the spare positions
of the scope are listed (note 4).

A position is in use when a live link (planned or active) ends on it; decommissioned links count
nowhere. A port is faulty or reserved when an administrator set it so; otherwise it is in use on
a used position and free on a spare one, so the four port counts add up to the ports in scope.

Everything comes from a fixed number of queries: rooms, racks, the scope's trunk positions (as
plain values), the live links and the port counts per position and condition (aggregated in the
database).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db.models import Count

from .models import Link, Media, Panel, Port, Rack, Room, Site, TrunkPosition
from .overview import MEDIAS, ROLE_ORDER, Use

PREFIX = {Media.FIBER: "FPP", Media.COPPER: "CPP"}
LEVELS = ("site", "room", "rack", "panel")
CHILD = {"site": "room", "room": "rack", "rack": "panel", "panel": "position"}
EXPORT_HEADER = [
    "Label",
    "Fiber used",
    "Fiber total",
    "Fiber spare",
    "Copper used",
    "Copper total",
    "Copper spare",
    "Ports in use",
    "Ports free",
    "Ports faulty",
    "Ports reserved",
]


def floor_percent(use: Use) -> int:
    """Whole percent rounded down, so a level with any spare never shows 100% (A6)."""
    return use.used * 100 // use.total if use.total else 0


@dataclass
class Ports:
    in_use: int = 0
    free: int = 0
    faulty: int = 0
    reserved: int = 0

    @property
    def total(self) -> int:
        return self.in_use + self.free + self.faulty + self.reserved

    def add(self, other: Ports) -> None:
        self.in_use += other.in_use
        self.free += other.free
        self.faulty += other.faulty
        self.reserved += other.reserved


@dataclass
class Row:
    """One row of the report: a room, rack, panel or trunk position, or the total."""

    kind: str
    pk: int | None
    code: str
    label: str
    fiber: Use = field(default_factory=Use)
    copper: Use = field(default_factory=Use)
    ports: Ports = field(default_factory=Ports)
    media: str = ""
    link_number: int | None = None
    order: tuple = ()
    url: str = ""

    def use(self, media: str) -> Use:
        return self.fiber if media == Media.FIBER else self.copper

    @property
    def in_use(self) -> bool:
        """For a trunk position row: a live link ends on it."""
        return self.link_number is not None

    @property
    def link_id(self) -> str:
        return f"L{self.link_number:04d}" if self.link_number is not None else ""

    def add(self, other: Row) -> None:
        for media in MEDIAS:
            mine, theirs = self.use(media), other.use(media)
            mine.used += theirs.used
            mine.total += theirs.total
        self.ports.add(other.ports)


@dataclass
class Spare:
    label: str
    short_label: str
    media: str
    rack_pk: int
    url: str = ""


@dataclass
class Report:
    site: Site
    level: str
    room: Room | None = None
    rack: Rack | None = None
    panel: Panel | None = None
    media: str | None = None
    rows: list[Row] = field(default_factory=list)
    total: Row | None = None
    spare: list[Spare] = field(default_factory=list)

    @property
    def child(self) -> str:
        return CHILD[self.level]

    @property
    def medias(self) -> tuple[str, ...]:
        return (self.media,) if self.media else MEDIAS

    @property
    def scope_label(self) -> str:
        """Full label of the scope: DC01, DC01-P03, DC01-P03-NT01 or DC01-P03-NT01-FPP30."""
        return self.total.label if self.total else self.site.code

    @property
    def scope_code(self) -> str:
        """Scope as used in file names: site, P03, P03-NT01 or P03-NT01-FPP30."""
        if self.level == "site":
            return "site"
        return self.scope_label.split("-", 1)[1]

    def spare_count(self, media: str) -> int:
        return sum(1 for s in self.spare if s.media == media)

    # ------------------------------------------------------------ exports

    def export_rows(self) -> list[list]:
        """Header, one row per table row with full labels, and the total row (A4)."""
        rows = [list(EXPORT_HEADER)]
        for row in [*self.rows, self.total]:
            line: list = [row.label if row is not self.total else f"{row.label} total"]
            for media in MEDIAS:
                use = row.use(media)
                if media not in self.medias or not use.total:
                    line += ["", "", ""]
                else:
                    line += [use.used, use.total, use.spare]
            line += [row.ports.in_use, row.ports.free, row.ports.faulty, row.ports.reserved]
            rows.append(line)
        return rows

    def export_spare(self) -> list[list]:
        return [["Label", "Media"]] + [[s.label, s.media.capitalize()] for s in self.spare]


def _positions(site: Site, *, room=None, rack=None, panel=None, media=None):
    positions = TrunkPosition.objects.filter(panel__rack__room__site=site)
    if panel is not None:
        positions = positions.filter(panel=panel)
    elif rack is not None:
        positions = positions.filter(panel__rack=rack)
    elif room is not None:
        positions = positions.filter(panel__rack__room=room)
    if media:
        positions = positions.filter(panel__media=media)
    return positions


def report(
    site: Site,
    *,
    room: Room | None = None,
    rack: Rack | None = None,
    panel: Panel | None = None,
    media: str | None = None,
) -> Report:
    """The utilisation report for the most specific scope given, optionally for one media."""
    if panel is not None:
        level = "panel"
    elif rack is not None:
        level = "rack"
    elif room is not None:
        level = "room"
    else:
        level = "site"
    result = Report(site=site, level=level, room=room, rack=rack, panel=panel, media=media)

    rooms = {r.pk: r for r in Room.objects.filter(site=site)}
    racks = {r.pk: r for r in Rack.objects.filter(room__site=site)}
    positions_qs = _positions(site, room=room, rack=rack, panel=panel, media=media)
    positions = list(
        positions_qs.values(
            "pk",
            "endpoint_id",
            "number",
            "panel_id",
            "panel__media",
            "panel__u_position",
            "panel__rack_id",
        )
    )
    live = {}
    for link in Link.objects.filter(status__in=Link.LIVE_STATUSES).values(
        "number", "end_a_id", "end_b_id"
    ):
        live[link["end_a_id"]] = link["number"]
        live[link["end_b_id"]] = link["number"]
    counts: dict[int, dict[str, int]] = {}
    for c in (
        Port.objects.filter(position__in=positions_qs)
        .values("position_id", "condition")
        .annotate(n=Count("pk"))
    ):
        counts.setdefault(c["position_id"], {})[c["condition"]] = c["n"]

    total = Row(kind=level, pk=None, code="", label="")
    groups: dict[int, Row] = {}
    for p in positions:
        rack_obj = racks[p["panel__rack_id"]]
        room_obj = rooms[rack_obj.room_id]
        media_of = p["panel__media"]
        rack_label = f"{site.code}-{room_obj.code}-{rack_obj.code}"
        panel_code = f"{PREFIX[media_of]}{p['panel__u_position']:02d}"
        short = f"{panel_code}-{p['number']:02d}"
        label = f"{rack_label}-{short}"
        link_number = live.get(p["endpoint_id"])
        used = link_number is not None

        by_condition = counts.get(p["pk"], {})
        ok = by_condition.get(Port.Condition.OK, 0)
        ports = Ports(
            in_use=ok if used else 0,
            free=0 if used else ok,
            faulty=by_condition.get(Port.Condition.FAULTY, 0),
            reserved=by_condition.get(Port.Condition.RESERVED, 0),
        )
        position_row = Row(
            kind="position",
            pk=p["pk"],
            code=short,
            label=label,
            ports=ports,
            media=media_of,
            link_number=link_number,
        )
        use = position_row.use(media_of)
        use.total, use.used = 1, int(used)

        room_key = (room_obj.room_type != Room.RoomType.POD, room_obj.code)
        rack_key = (ROLE_ORDER.get(rack_obj.role, 9), rack_obj.code)
        panel_key = (-p["panel__u_position"], p["number"])
        if not used:
            result.spare.append(
                (
                    room_key + rack_key + panel_key,
                    Spare(label=label, short_label=short, media=media_of, rack_pk=rack_obj.pk),
                )
            )

        if level == "site":
            key, code, order = room_obj.pk, room_obj.code, room_key
            group_label = f"{site.code}-{room_obj.code}"
        elif level == "room":
            key, code, group_label, order = rack_obj.pk, rack_obj.code, rack_label, rack_key
        elif level == "rack":
            key, code, order = p["panel_id"], panel_code, panel_key[:1]
            group_label = f"{rack_label}-{panel_code}"
        else:
            key, code, group_label, order = p["pk"], short, label, panel_key[1:]
        kind = CHILD[level]

        if kind == "position":
            position_row.order = order
            groups[key] = position_row
        else:
            group = groups.get(key)
            if group is None:
                group = groups[key] = Row(
                    kind=kind, pk=key, code=code, label=group_label, media=media_of, order=order
                )
            elif group.media != media_of:
                group.media = ""
            group.add(position_row)
        total.add(position_row)

    result.rows = sorted(groups.values(), key=lambda r: r.order)
    result.spare = [spare for _, spare in sorted(result.spare, key=lambda pair: pair[0])]
    total.label = _scope_label(site, level, room=room, rack=rack, panel=panel, rooms=rooms)
    total.code = total.label.rsplit("-", 1)[-1] if level != "site" else "Site"
    result.total = total
    return result


def _scope_label(site, level, *, room, rack, panel, rooms) -> str:
    if level == "site":
        return site.code
    if level == "room":
        return f"{site.code}-{room.code}"
    rack = rack if level == "rack" else panel.rack
    rack_label = f"{site.code}-{rooms[rack.room_id].code}-{rack.code}"
    if level == "rack":
        return rack_label
    return f"{rack_label}-{PREFIX[panel.media]}{panel.u_position:02d}"
