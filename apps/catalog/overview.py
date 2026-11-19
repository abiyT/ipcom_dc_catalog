"""Site overview and pod view figures (FR-01, FR-07; WF-02, WF-03).

Everything comes from a fixed number of queries: rooms, racks, the site's trunk positions (as
plain values) and the live links. A position is used when a live link (planned or active) ends
on it; decommissioned links count nowhere.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import TRUNK_PORTS, Link, Media, Rack, Room, Site, TrunkPosition

MEDIAS = (Media.FIBER, Media.COPPER)
CONNECTOR = {Media.FIBER: "LC duplex", Media.COPPER: "RJ45"}
TRUNK_OF = {Media.FIBER: "MPO-24", Media.COPPER: "UTP-6"}
ROLE_ORDER = {Rack.Role.NETWORK: 0, Rack.Role.IT: 1, Rack.Role.CROSS_CONNECT: 2}
ROLE_PLURAL = {
    Rack.Role.NETWORK: ("network rack", "network racks"),
    Rack.Role.IT: ("IT rack", "IT racks"),
    Rack.Role.CROSS_CONNECT: ("cross-connect rack", "cross-connect racks"),
}
ROOM_PLURAL = {Room.RoomType.POD: "pods", Room.RoomType.TELECOM: "telecom rooms"}


@dataclass
class Use:
    used: int = 0
    total: int = 0

    @property
    def spare(self) -> int:
        return self.total - self.used

    @property
    def percent(self) -> int:
        return round(100 * self.used / self.total) if self.total else 0

    @property
    def ratio(self) -> float:
        return self.used / self.total if self.total else 1.0


@dataclass
class PanelRow:
    u: int
    media: str
    code: str
    cells: list[tuple[int, bool]] = field(default_factory=list)


@dataclass
class RackFigures:
    rack: Rack
    fiber: Use = field(default_factory=Use)
    copper: Use = field(default_factory=Use)
    panels: dict[int, PanelRow] = field(default_factory=dict)
    last_viewed: bool = False

    @property
    def spare(self) -> int:
        return self.fiber.spare + self.copper.spare

    @property
    def panel_count(self) -> int:
        return len(self.panels)

    @property
    def rows(self) -> list[tuple[int, PanelRow | None]]:
        """Every U from the top with its panel, or None when the U is empty."""
        by_u = {row.u: row for row in self.panels.values()}
        return [(u, by_u.get(u)) for u in range(self.rack.height_u, 0, -1)]

    @property
    def role_name(self) -> str:
        return ROLE_PLURAL.get(self.rack.role, (self.rack.get_role_display(),) * 2)[0]


@dataclass
class RoomFigures:
    room: Room
    racks: list[RackFigures] = field(default_factory=list)
    fiber: Use = field(default_factory=Use)
    copper: Use = field(default_factory=Use)

    @property
    def label(self) -> str:
        return f"{self.room.site.code}-{self.room.code}"

    @property
    def role_summary(self) -> str:
        counts: dict[str, int] = {}
        for figures in self.racks:
            counts[figures.rack.role] = counts.get(figures.rack.role, 0) + 1
        parts = []
        for role in sorted(counts, key=lambda r: ROLE_ORDER.get(r, 9)):
            singular, plural = ROLE_PLURAL.get(role, (role, role))
            parts.append(f"{counts[role]} {singular if counts[role] == 1 else plural}")
        return " · ".join(parts)


@dataclass
class LinkGroup:
    name: str
    fiber: int = 0
    copper: int = 0

    @property
    def total(self) -> int:
        return self.fiber + self.copper


@dataclass
class SiteFigures:
    site: Site
    rooms: list[RoomFigures] = field(default_factory=list)
    active: dict[str, int] = field(default_factory=dict)
    planned: int = 0
    fiber: Use = field(default_factory=Use)
    copper: Use = field(default_factory=Use)
    live: dict[str, int] = field(default_factory=dict)

    @property
    def active_total(self) -> int:
        return sum(self.active.values())

    @property
    def pods(self) -> int:
        return sum(1 for r in self.rooms if r.room.room_type == Room.RoomType.POD)

    @property
    def telecom_rooms(self) -> int:
        return sum(1 for r in self.rooms if r.room.room_type == Room.RoomType.TELECOM)

    @property
    def rack_total(self) -> int:
        return sum(len(r.racks) for r in self.rooms)

    def ports(self, media: str) -> int:
        """Ports the live trunks of this media carry at each end."""
        return self.live.get(media, 0) * TRUNK_PORTS[TRUNK_OF[media]]

    @property
    def fiber_ports(self) -> int:
        return self.ports(Media.FIBER)

    @property
    def copper_ports(self) -> int:
        return self.ports(Media.COPPER)

    def room(self, room_id: int) -> RoomFigures | None:
        return next((r for r in self.rooms if r.room.pk == room_id), None)


def _positions(site: Site) -> list[dict]:
    return list(
        TrunkPosition.objects.filter(panel__rack__room__site=site).values(
            "endpoint_id",
            "number",
            "panel_id",
            "panel__media",
            "panel__u_position",
            "panel__rack_id",
        )
    )


def _live_links() -> list[dict]:
    return list(
        Link.objects.filter(status__in=Link.LIVE_STATUSES).values(
            "end_a_id", "end_b_id", "media", "status"
        )
    )


def site_figures(site: Site, last_rack_id: int | None = None) -> tuple[SiteFigures, list[dict]]:
    """Figures for the site, its rooms and racks; also returns the live links (for groups)."""
    figures = SiteFigures(site=site)
    rooms = {room.pk: RoomFigures(room=room) for room in Room.objects.filter(site=site)}
    for room in rooms.values():
        room.room.site = site
    racks: dict[int, RackFigures] = {}
    for rack in Rack.objects.filter(room__site=site):
        rack.room = rooms[rack.room_id].room
        racks[rack.pk] = RackFigures(rack=rack, last_viewed=rack.pk == last_rack_id)
        rooms[rack.room_id].racks.append(racks[rack.pk])
    for room in rooms.values():
        room.racks.sort(key=lambda f: (ROLE_ORDER.get(f.rack.role, 9), f.rack.code))

    positions = _positions(site)
    site_endpoints = {p["endpoint_id"] for p in positions}
    links = [
        link
        for link in _live_links()
        if link["end_a_id"] in site_endpoints or link["end_b_id"] in site_endpoints
    ]
    used = set()
    for link in links:
        used.update((link["end_a_id"], link["end_b_id"]))
        media = link["media"]
        figures.live[media] = figures.live.get(media, 0) + 1
        if link["status"] == Link.Status.ACTIVE:
            figures.active[media] = figures.active.get(media, 0) + 1
        else:
            figures.planned += 1
    for media in MEDIAS:
        figures.active.setdefault(media, 0)

    for p in sorted(positions, key=lambda p: (-p["panel__u_position"], p["number"])):
        rack = racks[p["panel__rack_id"]]
        room = rooms[rack.rack.room_id]
        media = p["panel__media"]
        is_used = p["endpoint_id"] in used
        for use in (getattr(rack, media), getattr(room, media), getattr(figures, media)):
            use.total += 1
            use.used += is_used
        row = rack.panels.get(p["panel_id"])
        if row is None:
            prefix = "FPP" if media == Media.FIBER else "CPP"
            u = p["panel__u_position"]
            row = rack.panels[p["panel_id"]] = PanelRow(u=u, media=media, code=f"{prefix}{u:02d}")
        row.cells.append((p["number"], is_used))

    figures.rooms = sorted(rooms.values(), key=lambda r: r.room.code)
    return figures, links


def link_groups(room: Room, site: Site) -> list[LinkGroup]:
    """Live links touching `room`, grouped by rack roles within it and by far room type outside."""
    positions = TrunkPosition.objects.filter(panel__rack__room__site=site).values(
        "endpoint_id", "panel__rack__role", "panel__rack__room_id", "panel__rack__room__room_type"
    )
    where = {
        p["endpoint_id"]: (
            p["panel__rack__role"],
            p["panel__rack__room_id"],
            p["panel__rack__room__room_type"],
        )
        for p in positions
    }
    groups: dict[tuple[int, str], LinkGroup] = {}
    for link in _live_links():
        a, b = where.get(link["end_a_id"]), where.get(link["end_b_id"])
        if a is None or b is None or room.pk not in (a[1], b[1]):
            continue
        if a[1] == b[1]:
            names = sorted(ROLE_PLURAL.get(end[0], (end[0],) * 2)[1] for end in (a, b))
            name = f"{names[0]} ↔ {names[1]}"
            order = 0
        else:
            mine, other = (a, b) if a[1] == room.pk else (b, a)
            far = ROOM_PLURAL.get(other[2], other[2])
            if other[2] == room.room_type:
                far = f"other {far}"
            name = f"{ROLE_PLURAL.get(mine[0], (mine[0],) * 2)[1]} ↔ {far}"
            order = 1
        name = name[0].upper() + name[1:]
        group = groups.setdefault((order, name), LinkGroup(name=name))
        if link["media"] == Media.FIBER:
            group.fiber += 1
        else:
            group.copper += 1
    return [groups[key] for key in sorted(groups, key=lambda k: (k[0], k[1].lower()))]
