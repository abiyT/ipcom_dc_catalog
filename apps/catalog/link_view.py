"""Link page data (FR-05, FR-13; WF-06): ends, trunk details, port mapping and history.

`link_page(link)` reads everything in a fixed number of queries. The port mapping follows the
same rules as `services.far_end_port` (see `panel_view.far_port_number`). History covers the
link, its port overrides and the ports at its two ends from the link's creation onward, each
entry with its reason, user and before → after values.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from decimal import Decimal

from . import labels
from .elevation import ROLE_NAME
from .models import TRUNK_PORTS, Link, Media, Port, PortOverride, TrunkPosition
from .panel_view import CONNECTOR, STATUS_TEXT, far_port_number

EMPTY = "—"

LINK_FIELDS = [
    ("status", "Status"),
    ("cable_id", "Cable ID"),
    ("length_m", "Length"),
    ("polarity", "MPO polarity"),
    ("install_date", "Install date"),
    ("note", "Note"),
    ("end_a_id", "End A"),
    ("end_b_id", "End B"),
    ("media", "Media"),
    ("trunk_type", "Trunk type"),
    ("source_cell", "Source cell"),
]
PORT_FIELDS = [("condition", "Condition"), ("note", "Note")]
OVERRIDE_FIELDS = [
    ("a_port", "End A port"),
    ("b_port", "End B port"),
    ("reason", "Reason"),
    ("active", "State"),
]


def show_date(value: datetime.date | None) -> str:
    return f"{value.day} {value:%b %Y}" if value else EMPTY


def show_length(value: Decimal | None) -> str:
    return f"{value.normalize():f} m" if value is not None else EMPTY


def user_name(user) -> str:
    if user is None:
        return "System"
    return getattr(user, "full_name", "") or user.get_username()


@dataclass
class End:
    side: str
    position: TrunkPosition

    @property
    def label(self) -> str:
        return labels.position_label(self.position)

    @property
    def short_label(self) -> str:
        return labels.position_short_label(self.position)

    @property
    def rack(self):
        return self.position.panel.rack

    @property
    def where(self) -> str:
        rack = self.rack
        return (
            f"{ROLE_NAME.get(rack.role, rack.get_role_display())} {rack.code} · "
            f"U{self.position.panel.u_position} · position {self.position.number:02d}"
        )


@dataclass
class MapRow:
    number: int
    far_number: int | None
    a_port: Port | None
    b_port: Port | None
    override: PortOverride | None = None

    @property
    def a_label(self) -> str:
        return f"P{self.number:02d}"

    @property
    def b_label(self) -> str:
        return f"P{self.far_number:02d}" if self.far_number is not None else ""

    @property
    def problems(self) -> list[tuple[str, str]]:
        """(condition, end) for each end whose port is faulty or reserved."""
        found = []
        for port, end in ((self.a_port, "end A"), (self.b_port, "end B")):
            if port is not None and port.condition != Port.Condition.OK:
                found.append((port.condition, end))
        return found

    @property
    def status(self) -> str:
        conditions = [condition for condition, _ in self.problems]
        if "faulty" in conditions:
            return "faulty"
        if "reserved" in conditions:
            return "reserved"
        return "in_use" if self.far_number is not None else "no_far_end"

    @property
    def status_text(self) -> str:
        if not self.problems:
            return "In use" if self.far_number is not None else "No far end"
        parts = []
        for condition, end in self.problems:
            text = STATUS_TEXT[condition] + (" ×" if condition == "faulty" else "")
            parts.append(f"{text} ({end})")
        return ", ".join(parts)


@dataclass
class Change:
    field: str
    before: str
    after: str


@dataclass
class HistoryEntry:
    date: datetime.datetime
    order: int
    title: str
    reason: str
    user: str
    kind: str
    changes: list[Change] = field(default_factory=list)


@dataclass
class LinkPage:
    link: Link
    end_a: End | None
    end_b: End | None
    rows: list[MapRow] = field(default_factory=list)
    history: list[HistoryEntry] = field(default_factory=list)

    @property
    def ends(self) -> list[End]:
        return [end for end in (self.end_a, self.end_b) if end is not None]

    @property
    def trunk_text(self) -> str:
        count = TRUNK_PORTS[self.link.trunk_type]
        return f"{self.link.trunk_type} · {count} {CONNECTOR[self.link.media]}"

    @property
    def media_text(self) -> str:
        return Media(self.link.media).label

    @property
    def length_text(self) -> str:
        return show_length(self.link.length_m)

    @property
    def install_date_text(self) -> str:
        return show_date(self.link.install_date)


def _show(field_name: str, value, endpoint_labels: dict[int, str]) -> str:
    if value is None or value == "":
        return EMPTY
    if field_name == "status":
        return Link.Status(value).label
    if field_name == "condition":
        return Port.Condition(value).label
    if field_name in ("end_a_id", "end_b_id"):
        return endpoint_labels.get(value, f"endpoint {value}")
    if field_name == "length_m":
        return show_length(value)
    if field_name == "install_date":
        return show_date(value)
    if field_name in ("a_port", "b_port"):
        return f"P{value:02d}"
    if field_name == "active":
        return "Active" if value else "Ended"
    if field_name == "media":
        return Media(value).label
    return str(value)


def _changes(previous, record, fields, endpoint_labels) -> list[Change]:
    found = []
    for name, title in fields:
        before, after = getattr(previous, name), getattr(record, name)
        if before != after:
            found.append(
                Change(
                    title,
                    _show(name, before, endpoint_labels),
                    _show(name, after, endpoint_labels),
                )
            )
    return found


def link_page(link: Link) -> LinkPage:
    """Build the page data for `link` (any status)."""
    endpoint_ids = {link.end_a_id, link.end_b_id}

    link_records = list(
        link.history.select_related("history_user").order_by("history_date", "history_id")
    )
    for record in link_records:
        endpoint_ids.update({record.end_a_id, record.end_b_id})

    positions = {
        p.endpoint_id: p
        for p in TrunkPosition.objects.filter(endpoint_id__in=endpoint_ids).select_related(
            "panel__rack__room__site"
        )
    }
    endpoint_labels = {eid: labels.position_label(p) for eid, p in positions.items()}
    end_a = End("A", positions[link.end_a_id]) if link.end_a_id in positions else None
    end_b = End("B", positions[link.end_b_id]) if link.end_b_id in positions else None
    page = LinkPage(link=link, end_a=end_a, end_b=end_b)

    end_positions = [end.position for end in page.ends]
    ports = list(Port.objects.filter(position__in=end_positions).order_by("position_id", "number"))
    ports_at = {(port.position_id, port.number): port for port in ports}
    overrides = list(PortOverride.objects.filter(link=link, active=True).order_by("a_port"))
    pairs = [(o.a_port, o.b_port) for o in overrides]
    override_by_a = {o.a_port: o for o in overrides}

    count = TRUNK_PORTS[link.trunk_type]
    for number in range(1, count + 1):
        far = far_port_number(number, link, True, pairs)
        row = MapRow(
            number=number,
            far_number=far,
            a_port=ports_at.get((end_a.position.pk, number)) if end_a else None,
            b_port=ports_at.get((end_b.position.pk, far)) if end_b and far else None,
            override=override_by_a.get(number),
        )
        page.rows.append(row)

    # ------------------------------------------------------------ history
    entries: list[HistoryEntry] = []
    created = link_records[0].history_date if link_records else None
    previous = None
    for record in link_records:
        if record.history_type == "+":
            entry = HistoryEntry(
                record.history_date,
                record.history_id,
                "Created",
                record.history_change_reason,
                user_name(record.history_user),
                "created",
            )
        else:
            changes = _changes(previous, record, LINK_FIELDS, endpoint_labels)
            previous = record
            if not changes:
                continue
            entry = HistoryEntry(
                record.history_date,
                record.history_id,
                "Link details",
                record.history_change_reason,
                user_name(record.history_user),
                "changed",
                changes,
            )
        entries.append(entry)
        previous = record

    override_records = (
        PortOverride.history.filter(link_id=link.pk)
        .select_related("history_user")
        .order_by("history_date", "history_id")
    )
    last_override: dict[int, object] = {}
    for record in override_records:
        before = last_override.get(record.id)
        last_override[record.id] = record
        changes = _changes(before, record, OVERRIDE_FIELDS, endpoint_labels) if before else []
        if before is not None and not changes:
            continue
        title = f"Port override A-P{record.a_port:02d} → B-P{record.b_port:02d}"
        entries.append(
            HistoryEntry(
                record.history_date,
                record.history_id,
                title,
                record.history_change_reason,
                user_name(record.history_user),
                "created" if before is None else "changed",
                changes,
            )
        )

    side_of = {end.position.pk: end.side for end in page.ends}
    port_records = (
        Port.history.filter(position_id__in=list(side_of))
        .select_related("history_user")
        .order_by("history_date", "history_id")
    )
    last_port: dict[int, object] = {}
    for record in port_records:
        before = last_port.get(record.id)
        last_port[record.id] = record
        if before is None or record.history_type != "~":
            continue
        if created is not None and record.history_date < created:
            continue
        changes = _changes(before, record, PORT_FIELDS, endpoint_labels)
        if not changes:
            continue
        entries.append(
            HistoryEntry(
                record.history_date,
                record.history_id,
                f"End {side_of[record.position_id]} port P{record.number:02d}",
                record.history_change_reason,
                user_name(record.history_user),
                "changed",
                changes,
            )
        )

    page.history = sorted(entries, key=lambda e: (e.date, e.order), reverse=True)
    return page
