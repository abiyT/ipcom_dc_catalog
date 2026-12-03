"""JSON objects for the API (S17). Each list page is turned into dicts in bulk, with a fixed
number of queries whatever the page size (QA-12): no query per row.

Labels are always the full form; every object has its API `url` and its `page_url` in the app.
"""

from __future__ import annotations

from collections import defaultdict

from django.db.models import Count, Q

from apps.catalog.models import (
    MEDIA_TRUNK,
    Link,
    Panel,
    PortOverride,
    TrunkPosition,
)
from apps.catalog.panel_view import far_port_number

POSITION_CHAIN = "panel__rack__room__site"


# ---------------------------------------------------------------- shared lookups


def live_links_for(endpoint_ids) -> dict[int, Link]:
    """endpoint id → its planned or active link, for the given endpoints."""
    ids = set(endpoint_ids)
    if not ids:
        return {}
    found: dict[int, Link] = {}
    for link in Link.objects.filter(
        Q(end_a_id__in=ids) | Q(end_b_id__in=ids), status__in=Link.LIVE_STATUSES
    ):
        for endpoint_id in (link.end_a_id, link.end_b_id):
            if endpoint_id in ids:
                found[endpoint_id] = link
    return found


def positions_by_endpoint(endpoint_ids) -> dict[int, TrunkPosition]:
    ids = set(endpoint_ids)
    if not ids:
        return {}
    return {
        p.endpoint_id: p
        for p in TrunkPosition.objects.filter(endpoint_id__in=ids).select_related(POSITION_CHAIN)
    }


def overrides_for(links) -> dict[int, list[PortOverride]]:
    by_link: dict[int, list[PortOverride]] = defaultdict(list)
    ids = {link.pk for link in links}
    if ids:
        for override in PortOverride.objects.filter(link_id__in=ids, active=True).order_by(
            "a_port", "pk"
        ):
            by_link[override.link_id].append(override)
    return by_link


def in_use_endpoints(endpoint_ids) -> set[int]:
    return set(live_links_for(endpoint_ids))


def link_ref(link: Link | None) -> dict | None:
    if link is None:
        return None
    return {"link_id": link.link_id, "status": link.status, "url": f"/api/links/{link.link_id}/"}


def far_endpoint(link: Link, endpoint_id: int) -> int:
    return link.end_b_id if link.end_a_id == endpoint_id else link.end_a_id


def position_state(link: Link | None) -> str:
    if link is None:
        return "spare"
    return "planned" if link.status == Link.Status.PLANNED else "in_use"


# ---------------------------------------------------------------- racks and panels


def racks(objects) -> list[dict]:
    ids = [r.pk for r in objects]
    panels = dict(
        Panel.objects.filter(rack_id__in=ids)
        .values("rack_id")
        .annotate(n=Count("pk"))
        .values_list("rack_id", "n")
    )
    endpoints: dict[int, list[int]] = defaultdict(list)
    for rack_id, endpoint_id in TrunkPosition.objects.filter(panel__rack_id__in=ids).values_list(
        "panel__rack_id", "endpoint_id"
    ):
        endpoints[rack_id].append(endpoint_id)
    used = in_use_endpoints(e for values in endpoints.values() for e in values)
    return [
        {
            "id": rack.pk,
            "label": rack.label,
            "url": f"/api/racks/{rack.pk}/",
            "page_url": f"/racks/{rack.pk}/",
            "phone_url": f"/r/{rack.pk}/",
            "site": rack.room.site.code,
            "room": rack.room.code,
            "room_type": rack.room.room_type,
            "code": rack.code,
            "role": rack.role,
            "height_u": rack.height_u,
            "panels": panels.get(rack.pk, 0),
            "positions": len(endpoints[rack.pk]),
            "positions_in_use": sum(1 for e in endpoints[rack.pk] if e in used),
        }
        for rack in objects
    ]


def panels(objects) -> list[dict]:
    ids = [p.pk for p in objects]
    endpoints: dict[int, list[int]] = defaultdict(list)
    for panel_id, endpoint_id in TrunkPosition.objects.filter(panel_id__in=ids).values_list(
        "panel_id", "endpoint_id"
    ):
        endpoints[panel_id].append(endpoint_id)
    used = in_use_endpoints(e for values in endpoints.values() for e in values)
    return [
        {
            "id": panel.pk,
            "label": panel.label,
            "url": f"/api/panels/{panel.pk}/",
            "page_url": f"/panels/{panel.pk}/",
            "rack": panel.rack.label,
            "rack_id": panel.rack_id,
            "room": panel.rack.room.code,
            "u": panel.u_position,
            "media": panel.media,
            "trunk_type": MEDIA_TRUNK[panel.media].value,
            "positions": panel.position_count,
            "ports_per_position": panel.ports_per_position,
            "positions_in_use": sum(1 for e in endpoints[panel.pk] if e in used),
        }
        for panel in objects
    ]


# ---------------------------------------------------------------- positions and ports


def positions(objects) -> list[dict]:
    links = live_links_for(p.endpoint_id for p in objects)
    far = positions_by_endpoint(
        far_endpoint(links[p.endpoint_id], p.endpoint_id) for p in objects if p.endpoint_id in links
    )
    out = []
    for position in objects:
        link = links.get(position.endpoint_id)
        far_position = far.get(far_endpoint(link, position.endpoint_id)) if link else None
        short = position.short_label
        out.append(
            {
                "id": position.pk,
                "label": position.label,
                "url": f"/api/positions/{position.pk}/",
                "page_url": f"/racks/{position.panel.rack_id}/?highlight={short}#{short}",
                "rack": position.panel.rack.label,
                "panel": position.panel.label,
                "number": position.number,
                "media": position.panel.media,
                "state": position_state(link),
                "link": link_ref(link),
                "far_end": far_position.label if far_position else None,
            }
        )
    return out


def ports(objects) -> list[dict]:
    endpoint_ids = {port.position.endpoint_id for port in objects}
    links = live_links_for(endpoint_ids)
    overrides = overrides_for(set(links.values()))
    far = positions_by_endpoint(
        far_endpoint(link, endpoint_id) for endpoint_id, link in links.items()
    )
    out = []
    for port in objects:
        position = port.position
        link = links.get(position.endpoint_id)
        far_label = None
        if link is not None:
            on_a = link.end_a_id == position.endpoint_id
            pairs = [(o.a_port, o.b_port) for o in overrides.get(link.pk, [])]
            number = far_port_number(port.number, link, on_a, pairs)
            far_position = far.get(far_endpoint(link, position.endpoint_id))
            if number is not None and far_position is not None:
                far_label = f"{far_position.label}-P{number:02d}"
        if port.condition != port.Condition.OK:
            status = port.condition
        else:
            status = "in_use" if link is not None else "free"
        out.append(
            {
                "id": port.pk,
                "label": port.label,
                "url": f"/api/ports/{port.pk}/",
                "page_url": f"/panels/{position.panel_id}/?port={port.short_label}",
                "position": position.label,
                "number": port.number,
                "status": status,
                "condition": port.condition,
                "note": port.note,
                "link": link_ref(link),
                "far_end_port": far_label,
            }
        )
    return out


# ---------------------------------------------------------------- links


def links(objects) -> list[dict]:
    ends = positions_by_endpoint(
        endpoint_id for link in objects for endpoint_id in (link.end_a_id, link.end_b_id)
    )
    overrides = overrides_for(objects)

    def end(endpoint_id: int) -> dict:
        position = ends.get(endpoint_id)
        if position is None:
            return {"label": f"Endpoint {endpoint_id}", "rack": None}
        return {"label": position.label, "rack": position.panel.rack.label}

    return [
        {
            "link_id": link.link_id,
            "url": f"/api/links/{link.link_id}/",
            "page_url": f"/links/{link.link_id}/",
            "status": link.status,
            "media": link.media,
            "trunk_type": link.trunk_type,
            "end_a": end(link.end_a_id),
            "end_b": end(link.end_b_id),
            "cable_id": link.cable_id,
            "length_m": None if link.length_m is None else str(link.length_m),
            "polarity": link.polarity,
            "install_date": link.install_date.isoformat() if link.install_date else None,
            "note": link.note,
            "source_cell": link.source_cell,
            "overrides": [
                {"a_port": o.a_port, "b_port": o.b_port, "reason": o.reason}
                for o in overrides.get(link.pk, [])
            ],
        }
        for link in objects
    ]
