"""Panel page data (FR-04; WF-05): 4 trunk positions, their links and far ends, and port grids.

`panel_page(panel)` reads everything in a fixed number of queries (positions, ports, live links,
far positions, port overrides), whatever the number of ports. Far-end ports follow the same
rules as `services.far_end_port`: n → n, one-to-one overrides, nothing beyond the trunk's ports.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db.models import Q

from . import labels
from .elevation import MEDIA_TAG, rack_short_label
from .models import TRUNK_PORTS, Link, Media, Panel, Port, PortOverride, TrunkPosition

CONNECTOR = {Media.FIBER: "LC duplex", Media.COPPER: "RJ45"}
STATUS_TEXT = {"in_use": "In use", "free": "Free", "faulty": "Faulty", "reserved": "Reserved"}


def far_port_number(number: int, link: Link, on_a: bool, pairs: list[tuple[int, int]]):
    """The far-end port number for port `number`, or None (same rules as far_end_port)."""
    mine = {a: b for a, b in pairs} if on_a else {b: a for a, b in pairs}
    taken = {b for _, b in pairs} if on_a else {a for a, _ in pairs}
    if number in mine:
        target = mine[number]
    elif number in taken:
        return None
    else:
        target = number
    if target > TRUNK_PORTS[link.trunk_type]:
        return None
    return target


@dataclass
class PortCell:
    port: Port
    short_label: str
    status: str
    far_number: int | None = None
    far_position: TrunkPosition | None = None
    selected: bool = False
    url: str = ""
    far_url: str = ""

    @property
    def number(self) -> str:
        return f"P{self.port.number:02d}"

    @property
    def status_text(self) -> str:
        return STATUS_TEXT[self.status]

    @property
    def css(self) -> str:
        return self.status.replace("_", "-")

    @property
    def far_short_label(self) -> str:
        if self.far_position is None or self.far_number is None:
            return ""
        return f"{labels.position_short_label(self.far_position)}-P{self.far_number:02d}"

    @property
    def far_label(self) -> str:
        if self.far_position is None or self.far_number is None:
            return ""
        return f"{labels.position_label(self.far_position)}-P{self.far_number:02d}"


@dataclass
class Block:
    position: TrunkPosition
    media: str
    link: Link | None = None
    far: TrunkPosition | None = None
    far_short: str = ""
    ports: list[PortCell] = field(default_factory=list)
    far_url: str = ""
    open_url: str = ""
    trace_url: str = ""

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


@dataclass
class PanelPage:
    panel: Panel
    blocks: list[Block] = field(default_factory=list)

    @property
    def code(self) -> str:
        return labels.panel_code(self.panel)

    @property
    def label(self) -> str:
        return labels.panel_label(self.panel)

    @property
    def connector(self) -> str:
        return CONNECTOR[self.panel.media]

    @property
    def trunk_tag(self) -> str:
        return MEDIA_TAG[self.panel.media]

    @property
    def port_total(self) -> int:
        return sum(len(block.ports) for block in self.blocks)

    @property
    def used(self) -> int:
        return sum(1 for block in self.blocks if block.link is not None)

    @property
    def cells(self) -> list[PortCell]:
        return [cell for block in self.blocks for cell in block.ports]

    def cell(self, short_label: str) -> PortCell | None:
        for cell in self.cells:
            if cell.short_label == short_label:
                return cell
        return None


def panel_page(panel: Panel) -> PanelPage:
    """Build the page data for `panel` (fetched with rack, room, site and template)."""
    page = PanelPage(panel=panel)
    rack = panel.rack

    positions = list(
        TrunkPosition.objects.filter(panel=panel)
        .select_related("panel__rack__room__site")
        .order_by("number")
    )
    by_endpoint = {p.endpoint_id: p for p in positions}
    ports_of: dict[int, list[Port]] = {p.pk: [] for p in positions}
    for port in Port.objects.filter(position__panel=panel).order_by("position_id", "number"):
        ports_of[port.position_id].append(port)

    # Select by the endpoint IDs already loaded: one table, no joins (see S04 step 1).
    endpoint_ids = list(by_endpoint)
    links = list(
        Link.objects.filter(status__in=Link.LIVE_STATUSES).filter(
            Q(end_a_id__in=endpoint_ids) | Q(end_b_id__in=endpoint_ids)
        )
    )
    link_at: dict[int, tuple[Link, bool, int]] = {}
    for link in links:
        if link.end_a_id in by_endpoint:
            link_at[link.end_a_id] = (link, True, link.end_b_id)
        if link.end_b_id in by_endpoint:
            link_at[link.end_b_id] = (link, False, link.end_a_id)

    far_positions = {
        p.endpoint_id: p
        for p in TrunkPosition.objects.filter(
            endpoint_id__in={far for _, _, far in link_at.values()}
        ).select_related("panel__rack__room__site")
    }
    pairs_of: dict[int, list[tuple[int, int]]] = {link.pk: [] for link in links}
    for override in PortOverride.objects.filter(link_id__in=list(pairs_of), active=True):
        pairs_of[override.link_id].append((override.a_port, override.b_port))

    for position in positions:
        block = Block(position=position, media=panel.media)
        found = link_at.get(position.endpoint_id)
        if found is not None:
            link, on_a, far_endpoint = found
            block.link = link
            block.far = far_positions.get(far_endpoint)
            if block.far is not None:
                block.far_short = (
                    f"{rack_short_label(block.far.panel.rack, rack)} · "
                    f"{labels.position_short_label(block.far)}"
                )
        position_short = labels.position_short_label(position)
        for port in ports_of[position.pk]:
            if port.condition != Port.Condition.OK:
                status = port.condition
            else:
                status = "in_use" if block.link is not None else "free"
            cell = PortCell(
                port=port, short_label=f"{position_short}-P{port.number:02d}", status=status
            )
            if block.link is not None and block.far is not None:
                cell.far_number = far_port_number(
                    port.number, block.link, found[1], pairs_of[block.link.pk]
                )
                if cell.far_number is not None:
                    cell.far_position = block.far
            block.ports.append(cell)
        page.blocks.append(block)
    return page
