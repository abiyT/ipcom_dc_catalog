"""Catalog operations. Every change must run inside `history.change_reason(...)`.

The database enforces the connectivity rules; these functions build structure in the right
order and keep history (who, when, reason) for every row they create or change.
"""

from __future__ import annotations

import re

from django.db import transaction
from django.db.models import Q
from simple_history.utils import bulk_create_with_history

from .history import MissingChangeReason, change_reason, current_reason, current_user
from .models import (
    MEDIA_TRUNK,
    TRUNK_PORTS,
    Endpoint,
    Link,
    Panel,
    PanelTemplate,
    Port,
    PortOverride,
    Rack,
    RackTemplate,
    Room,
    TrunkPosition,
)


def _require_reason(reason: str | None = None) -> str:
    reason = (reason or current_reason() or "").strip()
    if not reason:
        raise MissingChangeReason("Every catalog change needs a reason.")
    return reason


# ---------------------------------------------------------------- building structure


@transaction.atomic
def build_panel(
    rack: Rack,
    u_position: int,
    template: PanelTemplate,
    *,
    reason: str | None = None,
    user=None,
) -> Panel:
    """Create a panel with its positions, their endpoints and their ports (PRD rule 4)."""
    reason = _require_reason(reason)
    user = user or current_user()
    panel = Panel(
        rack=rack,
        u_position=u_position,
        media=template.media,
        position_count=template.position_count,
        ports_per_position=template.ports_per_position,
        template=template,
    )
    with change_reason(reason, user=user):
        panel.save()

    endpoints = bulk_create_with_history(
        [Endpoint(kind=Endpoint.Kind.TRUNK_POSITION) for _ in range(template.position_count)],
        Endpoint,
        default_user=user,
        default_change_reason=reason,
    )
    positions = bulk_create_with_history(
        [
            TrunkPosition(panel=panel, number=n, endpoint=endpoint)
            for n, endpoint in enumerate(endpoints, start=1)
        ],
        TrunkPosition,
        default_user=user,
        default_change_reason=reason,
    )
    bulk_create_with_history(
        [
            Port(position=position, number=n)
            for position in positions
            for n in range(1, template.ports_per_position + 1)
        ],
        Port,
        default_user=user,
        default_change_reason=reason,
    )
    return panel


@transaction.atomic
def build_rack(
    room: Room, code: str, template: RackTemplate, *, reason: str | None = None, user=None
) -> Rack:
    """Create a rack and every panel its template lists."""
    reason = _require_reason(reason)
    user = user or current_user()
    rack = Rack(
        room=room, code=code, role=template.role, height_u=template.height_u, template=template
    )
    with change_reason(reason, user=user):
        rack.save()
    for slot in template.slots.select_related("panel_template").order_by("-u_position"):
        build_panel(rack, slot.u_position, slot.panel_template, reason=reason, user=user)
    return rack


def move_panel(panel: Panel, u_position: int) -> Panel:
    """Move a panel to another U. Labels follow; the old U stays in history."""
    _require_reason()
    panel.u_position = u_position
    panel.save(update_fields=["u_position"])
    return panel


# ---------------------------------------------------------------- finding things

POSITION_LABEL = re.compile(
    r"^(?P<site>DC\d{2})-(?P<room>(?:P|TR)\d{2})-(?P<rack>(?:NT|IT|CR)\d{2})-"
    r"(?P<kind>FPP|CPP)(?P<u>\d{2})-(?P<number>\d{2})$"
)


def find_position(label: str) -> TrunkPosition:
    """The trunk position with this full label, e.g. DC01-P01-NT01-FPP42-03."""
    match = POSITION_LABEL.match(label.strip().upper())
    if not match:
        raise ValueError(f"Not a trunk position label: {label}")
    return TrunkPosition.objects.select_related("panel__rack__room__site", "endpoint").get(
        panel__rack__room__site__code=match["site"],
        panel__rack__room__code=match["room"],
        panel__rack__code=match["rack"],
        panel__media="fiber" if match["kind"] == "FPP" else "copper",
        panel__u_position=int(match["u"]),
        number=int(match["number"]),
    )


# ---------------------------------------------------------------- links


def _endpoint(end) -> Endpoint:
    return end.endpoint if isinstance(end, TrunkPosition) else end


def create_link(
    end_a,
    end_b,
    *,
    media: str | None = None,
    trunk_type: str | None = None,
    status: str = Link.Status.ACTIVE,
    number: int | None = None,
    **details,
) -> Link:
    """Create a link between two positions. The database refuses any rule violation."""
    _require_reason()
    if media is None and isinstance(end_a, TrunkPosition):
        media = end_a.panel.media
    if trunk_type is None and media is not None:
        trunk_type = MEDIA_TRUNK[media]
    link = Link(
        end_a=_endpoint(end_a),
        end_b=_endpoint(end_b),
        media=media,
        trunk_type=trunk_type,
        status=status,
        number=number,
        **details,
    )
    link.save()
    return link


def decommission_link(link: Link) -> Link:
    """The link stays in history; its positions become spare at once (PRD rule 5)."""
    _require_reason()
    link.status = Link.Status.DECOMMISSIONED
    link.save(update_fields=["status"])
    return link


def set_port_condition(port: Port, condition: str, note: str | None = None) -> Port:
    _require_reason()
    port.condition = condition
    fields = ["condition"]
    if note is not None:
        port.note = note
        fields.append("note")
    port.save(update_fields=fields)
    return port


def add_port_override(link: Link, a_port: int, b_port: int, *, reason: str) -> PortOverride:
    """Port a_port at end A connects to b_port at end B (for example, a damaged core)."""
    _require_reason()
    return PortOverride.objects.create(link=link, a_port=a_port, b_port=b_port, reason=reason)


def far_end_port(port: Port) -> Port | None:
    """The port at the other end of the position's live link, n → n unless overridden.

    Overrides are one-to-one pairs. A port whose partner number is taken by an override has
    no far end (None) until an override gives it one.
    """
    position = port.position
    link = position.live_link
    if link is None:
        return None
    on_a = link.end_a_id == position.endpoint_id
    pairs = list(link.port_overrides.values_list("a_port", "b_port"))
    mine = {a: b for a, b in pairs} if on_a else {b: a for a, b in pairs}
    taken = {b for _, b in pairs} if on_a else {a for a, _ in pairs}
    if port.number in mine:
        target = mine[port.number]
    elif port.number in taken:
        return None
    else:
        target = port.number
    if target > TRUNK_PORTS[link.trunk_type]:
        return None
    far_endpoint_id = link.end_b_id if on_a else link.end_a_id
    return (
        Port.objects.select_related("position__panel__rack__room__site")
        .filter(position__endpoint_id=far_endpoint_id, number=target)
        .first()
    )


def links_on(position: TrunkPosition):
    """Every link that ever used this position, newest first."""
    return Link.objects.filter(
        Q(end_a_id=position.endpoint_id) | Q(end_b_id=position.endpoint_id)
    ).order_by("-number")
