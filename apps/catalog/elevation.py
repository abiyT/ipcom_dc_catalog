"""Front elevation of one rack (FR-02, FR-03, FR-07; WF-04).

`rack_elevation(rack)` reads everything a rack page shows in a fixed number of queries
(panels, positions, live links, far-end positions), whatever the number of cards. Labels are
computed here from where things sit; nothing on the page is typed or stored.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db.models import Q

from . import labels
from .models import Link, Media, Panel, Rack, TrunkPosition

MEDIA_TAG = {Media.FIBER: "MPO-24", Media.COPPER: "UTP-6"}
ROLE_NAME = {
    Rack.Role.NETWORK: "Network rack",
    Rack.Role.IT: "IT rack",
    Rack.Role.CROSS_CONNECT: "Cross-connect rack",
}
ROLE_ORDER = {Rack.Role.NETWORK: 0, Rack.Role.IT: 1, Rack.Role.CROSS_CONNECT: 2}


def rack_short_label(rack: Rack, seen_from: Rack) -> str:
    """'IT07' inside the same room, 'TR01-CR01' from another room, full label from another site."""
    if rack.room_id == seen_from.room_id:
        return rack.code
    if rack.room.site_id == seen_from.room.site_id:
        return f"{rack.room.code}-{rack.code}"
    return rack.label


@dataclass
class Card:
    position: TrunkPosition
    media: str
    link: Link | None = None
    far: TrunkPosition | None = None
    far_short: str = ""
    highlighted: bool = False
    # Filled in by the view: where the card and its far-end label lead.
    open_url: str = ""
    far_url: str = ""

    @property
    def number(self) -> str:
        return f"{self.position.number:02d}"

    @property
    def short_label(self) -> str:
        return labels.position_short_label(self.position)

    @property
    def label(self) -> str:
        return labels.position_label(self.position)

    @property
    def media_tag(self) -> str:
        return MEDIA_TAG[self.media]

    @property
    def state(self) -> str:
        if self.link is None:
            return "spare"
        return "planned" if self.link.status == Link.Status.PLANNED else "in_use"

    @property
    def far_label(self) -> str:
        return labels.position_label(self.far) if self.far is not None else ""

    @property
    def far_rack(self) -> Rack | None:
        return self.far.panel.rack if self.far is not None else None


@dataclass
class PanelRow:
    u: int
    panel: Panel
    cards: list[Card]

    kind = "panel"

    @property
    def code(self) -> str:
        return labels.panel_code(self.panel)

    @property
    def used(self) -> int:
        return sum(1 for card in self.cards if card.link is not None)


@dataclass
class EmptyRow:
    top: int
    bottom: int

    kind = "empty"

    @property
    def count(self) -> int:
        return self.top - self.bottom + 1


@dataclass
class Connection:
    rack: Rack
    short: str
    fiber: int = 0
    copper: int = 0


@dataclass
class Elevation:
    rack: Rack
    rows: list = field(default_factory=list)
    cards: list[Card] = field(default_factory=list)
    links: dict[int, Link] = field(default_factory=dict)
    connections: list[Connection] = field(default_factory=list)
    fiber_panels: int = 0
    copper_panels: int = 0

    @property
    def role_name(self) -> str:
        return ROLE_NAME.get(self.rack.role, self.rack.get_role_display())

    @property
    def positions_total(self) -> int:
        return len(self.cards)

    @property
    def positions_used(self) -> int:
        return sum(1 for card in self.cards if card.link is not None)

    @property
    def fiber_total(self) -> int:
        return sum(c.fiber for c in self.connections)

    @property
    def copper_total(self) -> int:
        return sum(c.copper for c in self.connections)

    @property
    def trunk_total(self) -> int:
        return self.fiber_total + self.copper_total

    def card(self, short_label: str) -> Card | None:
        for card in self.cards:
            if card.short_label == short_label:
                return card
        return None

    def cards_of(self, link: Link) -> list[Card]:
        return [card for card in self.cards if card.link is not None and card.link.pk == link.pk]


def _rows(rack: Rack, panel_rows: dict[int, PanelRow], condense: bool) -> list:
    """Every U from the top. Consecutive empty U become one row when condensing."""
    rows: list = []
    for u in range(rack.height_u, 0, -1):
        if u in panel_rows:
            rows.append(panel_rows[u])
        elif condense and rows and isinstance(rows[-1], EmptyRow):
            rows[-1].bottom = u
        else:
            rows.append(EmptyRow(top=u, bottom=u))
    return rows


def rack_elevation(
    rack: Rack, *, condense: bool = True, highlight: frozenset[str] = frozenset()
) -> Elevation:
    """Build the front elevation of `rack` (fetched with room and site)."""
    elevation = Elevation(rack=rack)

    positions = list(
        TrunkPosition.objects.filter(panel__rack=rack)
        .select_related("panel__rack__room__site")
        .order_by("-panel__u_position", "number")
    )
    own_endpoints = {p.endpoint_id: p for p in positions}

    # Select by the endpoint IDs already loaded: one table, no joins. A join through positions
    # and panels with OR can get a very slow plan when table statistics are stale.
    endpoint_ids = list(own_endpoints)
    links = list(
        Link.objects.filter(status__in=Link.LIVE_STATUSES)
        .filter(Q(end_a_id__in=endpoint_ids) | Q(end_b_id__in=endpoint_ids))
        .order_by("number")
    )
    link_at: dict[int, Link] = {}
    far_endpoint: dict[int, int] = {}
    for link in links:
        elevation.links[link.number] = link
        for own, far in ((link.end_a_id, link.end_b_id), (link.end_b_id, link.end_a_id)):
            if own in own_endpoints:
                link_at[own] = link
                far_endpoint[own] = far

    far_positions = {
        p.endpoint_id: p
        for p in TrunkPosition.objects.filter(
            endpoint_id__in=set(far_endpoint.values())
        ).select_related("panel__rack__room__site")
    }

    panel_rows: dict[int, PanelRow] = {}
    for position in positions:
        panel = position.panel
        row = panel_rows.get(panel.u_position)
        if row is None:
            row = panel_rows[panel.u_position] = PanelRow(u=panel.u_position, panel=panel, cards=[])
            if panel.media == Media.FIBER:
                elevation.fiber_panels += 1
            else:
                elevation.copper_panels += 1
        card = Card(position=position, media=panel.media, link=link_at.get(position.endpoint_id))
        far = far_positions.get(far_endpoint.get(position.endpoint_id))
        if card.link is not None and far is not None:
            card.far = far
            card.far_short = (
                f"{rack_short_label(far.panel.rack, rack)} · {labels.position_short_label(far)}"
            )
        card.highlighted = card.short_label in highlight
        row.cards.append(card)
        elevation.cards.append(card)

    elevation.rows = _rows(rack, panel_rows, condense)

    # Rack connections (FR-07): one entry per far rack, trunks counted once per link.
    by_rack: dict[int, Connection] = {}
    for link in links:
        own = link.end_a_id if link.end_a_id in own_endpoints else link.end_b_id
        far = far_positions.get(far_endpoint[own])
        if far is None:
            continue
        far_rack = far.panel.rack
        entry = by_rack.get(far_rack.pk)
        if entry is None:
            entry = by_rack[far_rack.pk] = Connection(
                rack=far_rack, short=rack_short_label(far_rack, rack)
            )
        if link.media == Media.FIBER:
            entry.fiber += 1
        else:
            entry.copper += 1
    elevation.connections = sorted(
        by_rack.values(),
        key=lambda c: (
            c.rack.room_id != rack.room_id,
            c.rack.room.site.code,
            c.rack.room.code,
            c.rack.code,
        ),
    )
    return elevation


def racks_by_room():
    """Every rack grouped by room (site, then room order), network racks first."""
    racks = Rack.objects.select_related("room__site").order_by(
        "room__site__code", "room__code", "code"
    )
    rooms: dict[int, dict] = {}
    for rack in racks:
        entry = rooms.setdefault(rack.room_id, {"room": rack.room, "racks": []})
        entry["racks"].append(rack)
    for entry in rooms.values():
        entry["racks"].sort(key=lambda r: (ROLE_ORDER.get(r.role, 9), r.code))
    return list(rooms.values())
