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
    CatalogSetting,
    Endpoint,
    Link,
    Panel,
    PanelTemplate,
    Port,
    PortOverride,
    Rack,
    RackTemplate,
    Room,
    Site,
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
    roles=None,
    reason: str | None = None,
    user=None,
) -> Panel:
    """Create a panel with its positions, their endpoints and their ports (PRD rule 4).

    `roles` gives each position its role in the standard cabling (S14), 01 first.
    """
    reason = _require_reason(reason)
    user = user or current_user()
    panel = Panel(
        rack=rack,
        u_position=u_position,
        media=template.media,
        position_count=template.position_count,
        ports_per_position=template.ports_per_position,
        template=template,
        roles=fit_roles(roles, template.position_count),
    )
    with change_reason(reason, user=user):
        panel.save()
        _create_positions(panel, template, reason=reason, user=user)
    return panel


def _create_positions(panel: Panel, template: PanelTemplate, *, reason: str, user) -> None:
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
        for slot in template.slots.filter(active=True).select_related("panel_template"):
            build_panel(
                rack,
                slot.u_position,
                slot.panel_template,
                roles=slot.roles,
                reason=reason,
                user=user,
            )
    return rack


def fit_roles(roles, count: int) -> list[str]:
    """Exactly one role per position: missing roles are none, extra ones are dropped."""
    return (list(roles or []) + [""] * count)[:count]


DEFAULT_PODS = 4
DEFAULT_IT_RACKS = 9
DEFAULT_TELECOM_ROOMS = 2


class SiteExists(Exception):
    """build_site refuses a site that already exists."""


@transaction.atomic
def build_site(
    code: str,
    *,
    name: str = "",
    pods: int = DEFAULT_PODS,
    it_racks: int = DEFAULT_IT_RACKS,
    telecom_rooms: int = DEFAULT_TELECOM_ROOMS,
    reason: str | None = None,
    user=None,
) -> dict:
    """Build a site from the standard templates (DC01: 4 pods, 2 telecom rooms, 46 racks).

    Each pod gets NT01, NT02 (Standard network rack) and IT01..ITnn (Standard IT rack);
    each telecom room gets CR01 (Telecom cross-connect). Returns the counts it built.
    """
    reason = _require_reason(reason)
    user = user or current_user()
    if Site.objects.filter(code=code).exists():
        raise SiteExists(f"{code} already exists. Nothing was changed.")
    network = RackTemplate.objects.get(code="NETWORK")
    it = RackTemplate.objects.get(code="IT")
    telecom = RackTemplate.objects.get(code="TELECOM")
    with change_reason(reason, user=user):
        site = Site.objects.create(code=code, name=name or code)
        for p in range(1, pods + 1):
            room = Room.objects.create(site=site, code=f"P{p:02d}", room_type="pod")
            for n in (1, 2):
                build_rack(room, f"NT{n:02d}", network, reason=reason, user=user)
            for n in range(1, it_racks + 1):
                build_rack(room, f"IT{n:02d}", it, reason=reason, user=user)
        for t in range(1, telecom_rooms + 1):
            room = Room.objects.create(site=site, code=f"TR{t:02d}", room_type="telecom")
            build_rack(room, "CR01", telecom, reason=reason, user=user)
    return site_counts(site)


def site_counts(site: Site) -> dict:
    racks = Rack.objects.filter(room__site=site)
    panels = Panel.objects.filter(rack__room__site=site)
    positions = TrunkPosition.objects.filter(panel__rack__room__site=site)
    ports = Port.objects.filter(position__panel__rack__room__site=site)
    return {
        "racks": racks.count(),
        "fiber_panels": panels.filter(media="fiber").count(),
        "copper_panels": panels.filter(media="copper").count(),
        "fiber_positions": positions.filter(panel__media="fiber").count(),
        "copper_positions": positions.filter(panel__media="copper").count(),
        "fiber_ports": ports.filter(position__panel__media="fiber").count(),
        "copper_ports": ports.filter(position__panel__media="copper").count(),
    }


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


def end_port_override(override: PortOverride) -> PortOverride:
    """End an override: it stays in history but no longer changes the mapping (S12 A1)."""
    _require_reason()
    override.active = False
    override.save(update_fields=["active"])
    return override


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
    pairs = list(link.port_overrides.filter(active=True).values_list("a_port", "b_port"))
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


# ---------------------------------------------------------------- app settings (S10 amendment v2)

QR_ADDRESS = re.compile(
    r"^https?://(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)*|\[[0-9a-f:]+\])(?::\d{1,5})?$"
)
QR_ADDRESS_HELP = (
    "Enter an address such as http://192.168.1.20:8080 or https://dccatalog.example: "
    "http:// or https://, then the server name or IP address, and a port if needed. "
    "No path after it."
)


def normalise_qr_address(value: str) -> str:
    """'' (clear), or `http(s)://host[:port]` in lower case without a trailing slash."""
    address = (value or "").strip().rstrip("/").lower()
    if address and not QR_ADDRESS.match(address):
        raise ValueError(QR_ADDRESS_HELP)
    return address


@transaction.atomic
def set_qr_address(value: str) -> CatalogSetting:
    """Set (or clear, with '') the address printed in every rack QR code. Needs a reason."""
    _require_reason()
    address = normalise_qr_address(value)
    setting = CatalogSetting.objects.select_for_update().filter(pk=1).first()
    if setting is None:
        return CatalogSetting.objects.create(pk=1, qr_base_url=address)
    if setting.qr_base_url != address:
        setting.qr_base_url = address
        setting.save(update_fields=["qr_base_url"])
    return setting


# ---------------------------------------------------------------- connectivity editing (S11)

LINK_DETAILS = ("cable_id", "length_m", "polarity", "install_date", "note")


def _require_live(link: Link) -> None:
    if link.status not in Link.LIVE_STATUSES:
        raise ValueError(f"{link.link_id} is decommissioned; only planned and active links change.")


@transaction.atomic
def repatch_link(link: Link, keep: TrunkPosition, new_far: TrunkPosition) -> Link:
    """Keep one end, move the other: decommission `link`, create the new link (S11 A1–A3).

    The new link keeps the old one's media, trunk type, status and trunk details; port
    overrides stay with the old link. The kept end stays on its side (A or B).
    """
    from . import rules

    _require_reason()
    _require_live(link)
    if keep.endpoint_id not in (link.end_a_id, link.end_b_id):
        raise rules.RuleError(f"{keep.label} is not an end of {link.link_id}.")
    rules.check_new_link(keep, new_far, link.media, link.trunk_type, ignore=link)
    keep_is_a = link.end_a_id == keep.endpoint_id
    details = {name: getattr(link, name) for name in LINK_DETAILS}
    status = link.status  # read before the old link is decommissioned
    decommission_link(link)
    end_a, end_b = (keep, new_far) if keep_is_a else (new_far, keep)
    return create_link(
        end_a, end_b, media=link.media, trunk_type=link.trunk_type, status=status, **details
    )


def add_link(a: TrunkPosition, b: TrunkPosition, *, status: str, **details) -> Link:
    """A new link between two spare positions of the same media, after the rule checks."""
    from . import rules

    _require_reason()
    media = a.panel.media
    rules.check_new_link(a, b, media, MEDIA_TRUNK[media])
    return create_link(a, b, media=media, status=status, **details)


def edit_link_details(link: Link, **details) -> Link:
    """Change cable ID, length, polarity, install date or note of a live link."""
    _require_reason()
    _require_live(link)
    unknown = set(details) - set(LINK_DETAILS)
    if unknown:
        raise ValueError(f"Not a trunk detail: {', '.join(sorted(unknown))}")
    changed = [name for name, value in details.items() if getattr(link, name) != value]
    for name in changed:
        setattr(link, name, details[name])
    if changed:
        link.save(update_fields=changed)
    return link
