"""Search racks, panels, trunk positions, ports and links by full or partial label (FR-08; WF-08).

Labels are computed in SQL from the same parts as `labels.py` and matched case-insensitively as
substrings, so "P03-IT07", "FPP41-01" and "DC01-P03-IT07-FPP41-01-P03" all work. Links also match
by link ID, cable ID or either end's label. Counts are exact; each group lists at most LIMIT rows.
When nothing matches, the closest rack, panel and position labels are found by trigram similarity.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from django.contrib.postgres.search import TrigramSimilarity
from django.db.models import Case, CharField, F, Q, Value, When
from django.db.models.functions import Cast, Concat, LPad

from . import labels
from .elevation import ROLE_NAME, rack_short_label
from .models import Link, Media, Panel, Port, Rack, TrunkPosition

LIMIT = 50
SUGGEST_LIMIT = 10
MIN_LENGTH = 2
SIMILARITY = 0.3
TYPES = ("racks", "panels", "positions", "links", "ports")
LINK_NUMBER = re.compile(r"^L0*(\d+)$")
STATUS_TEXT = {"in_use": "In use", "free": "Free", "faulty": "Faulty", "reserved": "Reserved"}


# ---------------------------------------------------------------- labels in SQL


def _two(field_name: str):
    return LPad(Cast(field_name, CharField()), 2, Value("0"))


def rack_label_sql(prefix: str = ""):
    return Concat(
        F(f"{prefix}room__site__code"),
        Value("-"),
        F(f"{prefix}room__code"),
        Value("-"),
        F(f"{prefix}code"),
        output_field=CharField(),
    )


def panel_label_sql(prefix: str = ""):
    return Concat(
        rack_label_sql(f"{prefix}rack__"),
        Value("-"),
        Case(
            When(**{f"{prefix}media": Media.FIBER}, then=Value("FPP")),
            default=Value("CPP"),
            output_field=CharField(),
        ),
        _two(f"{prefix}u_position"),
        output_field=CharField(),
    )


def position_label_sql(prefix: str = ""):
    return Concat(
        panel_label_sql(f"{prefix}panel__"),
        Value("-"),
        _two(f"{prefix}number"),
        output_field=CharField(),
    )


def port_label_sql():
    return Concat(
        position_label_sql("position__"), Value("-P"), _two("number"), output_field=CharField()
    )


def normalise(query: str) -> str:
    return " ".join(query.split()).upper()


def split_match(label: str, query: str) -> tuple[str, str, str]:
    """(before, match, after) for the first case-insensitive occurrence of query in label."""
    at = label.upper().find(query.upper()) if query else -1
    if at < 0:
        return label, "", ""
    return label[:at], label[at : at + len(query)], label[at + len(query) :]


# ---------------------------------------------------------------- querysets


def rack_matches(q: str):
    return (
        Rack.objects.annotate(search_label=rack_label_sql())
        .filter(search_label__icontains=q)
        .select_related("room__site")
    )


def panel_matches(q: str, media: str = ""):
    found = Panel.objects.annotate(search_label=panel_label_sql()).filter(search_label__icontains=q)
    if media:
        found = found.filter(media=media)
    return found.select_related("rack__room__site")


def position_matches(q: str, media: str = ""):
    found = TrunkPosition.objects.annotate(search_label=position_label_sql()).filter(
        search_label__icontains=q
    )
    if media:
        found = found.filter(panel__media=media)
    return found.select_related("panel__rack__room__site")


def port_matches(q: str, media: str = ""):
    found = Port.objects.annotate(search_label=port_label_sql()).filter(search_label__icontains=q)
    if media:
        found = found.filter(position__panel__media=media)
    return found.select_related("position__panel__rack__room__site")


def link_matches(q: str, media: str = ""):
    ends = position_matches(q).values("endpoint_id")
    condition = Q(end_a_id__in=ends) | Q(end_b_id__in=ends) | Q(cable_id__icontains=q)
    number = LINK_NUMBER.match(q)
    if number:
        condition |= Q(number=int(number[1]))
    found = Link.objects.filter(condition)
    if media:
        found = found.filter(media=media)
    return found


# ---------------------------------------------------------------- results


@dataclass
class Row:
    kind: str
    label: str
    query: str
    obj: object = None
    details: str = ""
    media: str = ""
    media_tag: str = ""
    status: str = ""
    far_short: str = ""
    far_label: str = ""
    link_id: str = ""
    far: object = None
    urls: dict = field(default_factory=dict)
    matched_positions: list[str] = field(default_factory=list)

    @property
    def parts(self) -> tuple[str, str, str]:
        return split_match(self.label, self.query)


@dataclass
class Results:
    query: str
    media: str = ""
    counts: dict[str, int] = field(default_factory=dict)
    groups: dict[str, list[Row]] = field(default_factory=dict)
    closest: list[tuple[str, str, object]] = field(default_factory=list)
    closest_links: list[dict] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(self.counts.values())


MEDIA_TAG = {Media.FIBER: "MPO-24", Media.COPPER: "UTP-6"}


def _ordered_positions(found):
    return found.order_by(
        "panel__rack__room__site__code",
        "panel__rack__room__code",
        "panel__rack__code",
        "-panel__u_position",
        "number",
    )


def search(query: str, media: str = "", types: tuple[str, ...] = TYPES) -> Results:
    """Counts for every type; rows (at most LIMIT each) for the types asked for."""
    q = normalise(query)
    media = media if media in (Media.FIBER, Media.COPPER) else ""
    results = Results(query=q, media=media)
    querysets = {
        "racks": rack_matches(q),
        "panels": panel_matches(q, media),
        "positions": position_matches(q, media),
        "links": link_matches(q, media),
        "ports": port_matches(q, media),
    }
    for kind in TYPES:
        results.counts[kind] = querysets[kind].count()

    wanted = [kind for kind in types if results.counts[kind]]
    if not wanted:
        if results.total == 0:
            results.closest = closest(q)
        return results

    racks = (
        list(querysets["racks"].order_by("room__site__code", "room__code", "code")[:LIMIT])
        if "racks" in wanted
        else []
    )
    panels = (
        list(
            querysets["panels"].order_by(
                "rack__room__site__code", "rack__room__code", "rack__code", "-u_position"
            )[:LIMIT]
        )
        if "panels" in wanted
        else []
    )
    positions = (
        list(_ordered_positions(querysets["positions"])[:LIMIT]) if "positions" in wanted else []
    )
    links = list(querysets["links"].order_by("number")[:LIMIT]) if "links" in wanted else []
    ports = (
        list(
            querysets["ports"].order_by(
                "position__panel__rack__room__site__code",
                "position__panel__rack__room__code",
                "position__panel__rack__code",
                "-position__panel__u_position",
                "position__number",
                "number",
            )[:LIMIT]
        )
        if "ports" in wanted
        else []
    )

    # Live links once: which endpoints are in use, and each end's link and far end.
    live = list(
        Link.objects.filter(status__in=Link.LIVE_STATUSES).only(
            "number", "end_a", "end_b", "media", "status"
        )
    )
    link_at: dict[int, tuple[Link, int]] = {}
    for link in live:
        link_at[link.end_a_id] = (link, link.end_b_id)
        link_at[link.end_b_id] = (link, link.end_a_id)

    # Positions of the listed racks and panels (for "n of m used" and highlights), one query.
    rack_ids = [r.pk for r in racks]
    panel_ids = [p.pk for p in panels]
    stats_positions = []
    if rack_ids or panel_ids:
        stats_positions = list(
            TrunkPosition.objects.filter(
                Q(panel__rack_id__in=rack_ids) | Q(panel_id__in=panel_ids)
            ).select_related("panel__rack__room__site")
        )

    # Positions for far ends and link ends, one query.
    endpoint_ids = {link_at[p.endpoint_id][1] for p in positions if p.endpoint_id in link_at}
    for link in links:
        endpoint_ids.update({link.end_a_id, link.end_b_id})
    by_endpoint = {}
    if endpoint_ids:
        by_endpoint = {
            p.endpoint_id: p
            for p in TrunkPosition.objects.filter(endpoint_id__in=endpoint_ids).select_related(
                "panel__rack__room__site"
            )
        }

    results.groups["racks"] = [_rack_row(r, q, stats_positions, link_at) for r in racks]
    results.groups["panels"] = [_panel_row(p, q, stats_positions, link_at) for p in panels]
    results.groups["positions"] = [_position_row(p, q, link_at, by_endpoint) for p in positions]
    results.groups["links"] = [_link_row(link, q, by_endpoint) for link in links]
    results.groups["ports"] = [_port_row(p, q, link_at) for p in ports]
    return results


def _rack_row(rack, q, stats_positions, link_at) -> Row:
    mine = [p for p in stats_positions if p.panel.rack_id == rack.pk]
    used = {m: 0 for m in (Media.FIBER, Media.COPPER)}
    total = {m: 0 for m in (Media.FIBER, Media.COPPER)}
    for p in mine:
        total[p.panel.media] += 1
        used[p.panel.media] += p.endpoint_id in link_at
    room = rack.room
    details = (
        f"{ROLE_NAME.get(rack.role, rack.get_role_display())} · {room.code} · "
        f"{room.get_room_type_display()} · {rack.height_u}U · "
        f"Fiber {used[Media.FIBER]}/{total[Media.FIBER]} · "
        f"Copper {used[Media.COPPER]}/{total[Media.COPPER]} positions"
    )
    ordered = sorted(mine, key=lambda p: (-p.panel.u_position, p.number))
    matched = [
        labels.position_short_label(p) for p in ordered if q in labels.position_label(p).upper()
    ]
    return Row("racks", labels.rack_label(rack), q, rack, details, matched_positions=matched)


def _panel_row(panel, q, stats_positions, link_at) -> Row:
    mine = [p for p in stats_positions if p.panel_id == panel.pk]
    used = sum(1 for p in mine if p.endpoint_id in link_at)
    details = f"U{panel.u_position} · {panel.get_media_display()} · {used}/{len(mine)} in use"
    return Row("panels", labels.panel_label(panel), q, panel, details, media=panel.media)


def _position_row(position, q, link_at, by_endpoint) -> Row:
    row = Row(
        "positions",
        labels.position_label(position),
        q,
        position,
        media=position.panel.media,
        media_tag=MEDIA_TAG[position.panel.media],
    )
    found = link_at.get(position.endpoint_id)
    if found is None:
        row.status = "Spare"
        return row
    link, far_endpoint = found
    row.link_id = link.link_id
    row.status = link.get_status_display()
    far = by_endpoint.get(far_endpoint)
    if far is not None:
        row.far_label = labels.position_label(far)
        row.far_short = (
            f"{rack_short_label(far.panel.rack, position.panel.rack)} · "
            f"{labels.position_short_label(far)}"
        )
        row.far = far
    return row


def _link_row(link, q, by_endpoint) -> Row:
    ends = [by_endpoint.get(link.end_a_id), by_endpoint.get(link.end_b_id)]
    details = " / ".join(labels.position_label(p) if p else "—" for p in ends)
    return Row(
        "links",
        link.link_id,
        q,
        link,
        details,
        media=link.media,
        media_tag=MEDIA_TAG[link.media],
        status=link.get_status_display(),
    )


def _port_row(port, q, link_at) -> Row:
    if port.condition != Port.Condition.OK:
        status = port.condition
    else:
        status = "in_use" if port.position.endpoint_id in link_at else "free"
    return Row(
        "ports",
        labels.port_label(port),
        q,
        port,
        media=port.position.panel.media,
        status=STATUS_TEXT[status],
    )


# ---------------------------------------------------------------- closest labels (trigram)


def closest(q: str) -> list[tuple[str, str, object]]:
    """Up to 10 (kind, label, object) with labels most like q, best first."""
    found: list[tuple[float, str, str, object]] = []
    for kind, queryset, expression in (
        ("rack", Rack.objects.select_related("room__site"), rack_label_sql()),
        ("panel", Panel.objects.select_related("rack__room__site"), panel_label_sql()),
        (
            "position",
            TrunkPosition.objects.select_related("panel__rack__room__site"),
            position_label_sql(),
        ),
    ):
        rows = (
            queryset.annotate(search_label=expression)
            .annotate(similarity=TrigramSimilarity("search_label", q))
            .filter(similarity__gte=SIMILARITY)
            .order_by("-similarity", "search_label")[:SUGGEST_LIMIT]
        )
        for obj in rows:
            found.append((obj.similarity, obj.search_label, kind, obj))
    found.sort(key=lambda item: (-item[0], item[1]))
    return [(kind, label, obj) for _, label, kind, obj in found[:SUGGEST_LIMIT]]


# ---------------------------------------------------------------- trace suggestions


def position_or_port_labels(query: str, limit: int = SUGGEST_LIMIT) -> list[str]:
    """Full labels of positions, then ports, matching query (for the trace "From" field)."""
    q = normalise(query)
    if len(q) < MIN_LENGTH:
        return []
    found = [labels.position_label(p) for p in _ordered_positions(position_matches(q))[:limit]]
    if len(found) < limit:
        ports = port_matches(q).order_by(
            "position__panel__rack__room__site__code",
            "position__panel__rack__room__code",
            "position__panel__rack__code",
            "-position__panel__u_position",
            "position__number",
            "number",
        )[: limit - len(found)]
        found += [labels.port_label(p) for p in ports]
    return found


def resolve(query: str, limit: int = 20) -> tuple[list[str], int]:
    """Positions matching query (or, if none, ports): up to `limit` full labels and the count."""
    q = normalise(query)
    positions = position_matches(q)
    count = positions.count()
    if count:
        return [labels.position_label(p) for p in _ordered_positions(positions)[:limit]], count
    ports = port_matches(q)
    count = ports.count()
    rows = ports.order_by(
        "position__panel__rack__room__site__code",
        "position__panel__rack__room__code",
        "position__panel__rack__code",
        "-position__panel__u_position",
        "position__number",
        "number",
    )[:limit]
    return [labels.port_label(p) for p in rows], count
