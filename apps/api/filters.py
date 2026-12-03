"""Query-string filters for the API lists (S17).

Values are case-insensitive. Rack, panel and position filters take full labels
(`DC01-P03-NT01`, `DC01-P03-NT01-FPP36`, `DC01-P03-NT01-FPP36-01`); `label` matches part of an
object's full label (`P03-IT07`), worked out in the database because labels are never stored.
Unknown values are refused with a plain message (400).
"""

from __future__ import annotations

import re

from django.db.models import Case, CharField, Exists, OuterRef, Q, Value, When
from django.db.models.functions import Cast, Concat, LPad

from apps.catalog.models import Link, Media, Panel, Port, Rack, Room, Site, TrunkPosition

from .auth import ApiError

RACK_LABEL = re.compile(r"([A-Z0-9]+)-([A-Z0-9]+)-([A-Z]{2}[0-9]{2})")
PANEL_CODE = re.compile(r"(FPP|CPP)([0-9]{2})")
MEDIA_VALUES = (Media.FIBER, Media.COPPER)
ROLES = (Rack.Role.NETWORK, Rack.Role.IT, Rack.Role.CROSS_CONNECT)
POSITION_STATES = ("in_use", "planned", "spare")
PORT_STATUSES = ("in_use", "free", "faulty", "reserved")
LINK_STATUSES = ("active", "planned", "decommissioned", "all")


def _two(expression):
    return LPad(Cast(expression, CharField()), 2, Value("0"))


def rack_label_expr(prefix: str = ""):
    return Concat(
        f"{prefix}room__site__code",
        Value("-"),
        f"{prefix}room__code",
        Value("-"),
        f"{prefix}code",
        output_field=CharField(),
    )


def panel_label_expr(prefix: str = ""):
    return Concat(
        rack_label_expr(f"{prefix}rack__"),
        Value("-"),
        Case(
            When(**{f"{prefix}media": Media.FIBER}, then=Value("FPP")),
            default=Value("CPP"),
            output_field=CharField(),
        ),
        _two(f"{prefix}u_position"),
        output_field=CharField(),
    )


def position_label_expr(prefix: str = ""):
    return Concat(
        panel_label_expr(f"{prefix}panel__"),
        Value("-"),
        _two(f"{prefix}number"),
        output_field=CharField(),
    )


def port_label_expr():
    return Concat(
        position_label_expr("position__"), Value("-P"), _two("number"), output_field=CharField()
    )


def live_link_on(endpoint_ref: str, statuses) -> Exists:
    """A link with one of `statuses` on the endpoint `endpoint_ref` (an OuterRef path)."""
    return Exists(
        Link.objects.filter(
            Q(end_a_id=OuterRef(endpoint_ref)) | Q(end_b_id=OuterRef(endpoint_ref)),
            status__in=statuses,
        )
    )


# ---------------------------------------------------------------- values


def choice(params, name: str, allowed) -> str | None:
    value = params.get(name, "").strip().lower()
    if not value:
        return None
    if value not in allowed:
        names = list(allowed)
        listed = ", ".join(names[:-1]) + f" or {names[-1]}"
        raise ApiError(400, f"{name} must be {listed}.")
    return value


def room(params, site: Site) -> Room | None:
    value = params.get("room", "").strip().upper()
    if not value:
        return None
    found = Room.objects.filter(site=site, code=value).first()
    if found is None:
        raise ApiError(400, f"Unknown room: {value}.")
    return found


def find_rack(label: str, site: Site) -> Rack | None:
    match = RACK_LABEL.fullmatch(label.strip().upper())
    if not match or match.group(1) != site.code:
        return None
    return Rack.objects.filter(
        room__site=site, room__code=match.group(2), code=match.group(3)
    ).first()


def rack(params, site: Site) -> Rack | None:
    value = params.get("rack", "").strip()
    if not value:
        return None
    found = find_rack(value, site)
    if found is None:
        raise ApiError(400, f"Unknown rack: {value.upper()}.")
    return found


def find_panel(label: str, site: Site) -> Panel | None:
    label = label.strip().upper()
    head, _, code = label.rpartition("-")
    found_rack = find_rack(head, site) if head else None
    match = PANEL_CODE.fullmatch(code)
    if found_rack is None or not match:
        return None
    media = Media.FIBER if match.group(1) == "FPP" else Media.COPPER
    return Panel.objects.filter(
        rack=found_rack, media=media, u_position=int(match.group(2))
    ).first()


def panel(params, site: Site) -> Panel | None:
    value = params.get("panel", "").strip()
    if not value:
        return None
    found = find_panel(value, site)
    if found is None:
        raise ApiError(400, f"Unknown panel: {value.upper()}.")
    return found


def position(params, site: Site) -> TrunkPosition | None:
    value = params.get("position", "").strip()
    if not value:
        return None
    head, _, number = value.upper().rpartition("-")
    found_panel = find_panel(head, site) if head else None
    found = None
    if found_panel is not None and number.isdigit():
        found = TrunkPosition.objects.filter(panel=found_panel, number=int(number)).first()
    if found is None:
        raise ApiError(400, f"Unknown position: {value.upper()}.")
    return found


def text(params, name: str) -> str:
    return params.get(name, "").strip()


# ---------------------------------------------------------------- per list


def racks(params, site: Site):
    queryset = Rack.objects.filter(room__site=site)
    found_room = room(params, site)
    if found_room is not None:
        queryset = queryset.filter(room=found_room)
    role = choice(params, "role", ROLES)
    if role:
        queryset = queryset.filter(role=role)
    label = text(params, "label")
    if label:
        queryset = queryset.annotate(full_label=rack_label_expr()).filter(
            full_label__icontains=label
        )
    return queryset


def panels(params, site: Site):
    queryset = Panel.objects.filter(rack__room__site=site)
    found_rack = rack(params, site)
    if found_rack is not None:
        queryset = queryset.filter(rack=found_rack)
    found_room = room(params, site)
    if found_room is not None:
        queryset = queryset.filter(rack__room=found_room)
    media = choice(params, "media", MEDIA_VALUES)
    if media:
        queryset = queryset.filter(media=media)
    label = text(params, "label")
    if label:
        queryset = queryset.annotate(full_label=panel_label_expr()).filter(
            full_label__icontains=label
        )
    return queryset


def positions(params, site: Site):
    queryset = TrunkPosition.objects.filter(panel__rack__room__site=site)
    found_rack = rack(params, site)
    if found_rack is not None:
        queryset = queryset.filter(panel__rack=found_rack)
    found_panel = panel(params, site)
    if found_panel is not None:
        queryset = queryset.filter(panel=found_panel)
    found_room = room(params, site)
    if found_room is not None:
        queryset = queryset.filter(panel__rack__room=found_room)
    media = choice(params, "media", MEDIA_VALUES)
    if media:
        queryset = queryset.filter(panel__media=media)
    state = choice(params, "state", POSITION_STATES)
    if state == "in_use":
        queryset = queryset.filter(live_link_on("endpoint_id", [Link.Status.ACTIVE]))
    elif state == "planned":
        queryset = queryset.filter(live_link_on("endpoint_id", [Link.Status.PLANNED])).exclude(
            live_link_on("endpoint_id", [Link.Status.ACTIVE])
        )
    elif state == "spare":
        queryset = queryset.exclude(live_link_on("endpoint_id", Link.LIVE_STATUSES))
    label = text(params, "label")
    if label:
        queryset = queryset.annotate(full_label=position_label_expr()).filter(
            full_label__icontains=label
        )
    return queryset


def ports(params, site: Site):
    queryset = Port.objects.filter(position__panel__rack__room__site=site)
    found_rack = rack(params, site)
    if found_rack is not None:
        queryset = queryset.filter(position__panel__rack=found_rack)
    found_panel = panel(params, site)
    if found_panel is not None:
        queryset = queryset.filter(position__panel=found_panel)
    found_position = position(params, site)
    if found_position is not None:
        queryset = queryset.filter(position=found_position)
    found_room = room(params, site)
    if found_room is not None:
        queryset = queryset.filter(position__panel__rack__room=found_room)
    media = choice(params, "media", MEDIA_VALUES)
    if media:
        queryset = queryset.filter(position__panel__media=media)
    status = choice(params, "status", PORT_STATUSES)
    if status in (Port.Condition.FAULTY, Port.Condition.RESERVED):
        queryset = queryset.filter(condition=status)
    elif status == "in_use":
        queryset = queryset.filter(
            live_link_on("position__endpoint_id", Link.LIVE_STATUSES), condition=Port.Condition.OK
        )
    elif status == "free":
        queryset = queryset.filter(condition=Port.Condition.OK).exclude(
            live_link_on("position__endpoint_id", Link.LIVE_STATUSES)
        )
    label = text(params, "label")
    if label:
        queryset = queryset.annotate(full_label=port_label_expr()).filter(
            full_label__icontains=label
        )
    return queryset


def links(params, site: Site):
    """Active and planned links unless `status` says otherwise (S17 A3)."""
    on_site = TrunkPosition.objects.filter(panel__rack__room__site=site).values("endpoint_id")
    queryset = Link.objects.filter(Q(end_a_id__in=on_site) | Q(end_b_id__in=on_site))
    status = choice(params, "status", LINK_STATUSES)
    if status is None:
        queryset = queryset.filter(status__in=Link.LIVE_STATUSES)
    elif status != "all":
        queryset = queryset.filter(status=status)
    media = choice(params, "media", MEDIA_VALUES)
    if media:
        queryset = queryset.filter(media=media)
    found_rack = rack(params, site)
    if found_rack is not None:
        ends = TrunkPosition.objects.filter(panel__rack=found_rack).values("endpoint_id")
        queryset = queryset.filter(Q(end_a_id__in=ends) | Q(end_b_id__in=ends))
    found_room = room(params, site)
    if found_room is not None:
        ends = TrunkPosition.objects.filter(panel__rack__room=found_room).values("endpoint_id")
        queryset = queryset.filter(Q(end_a_id__in=ends) | Q(end_b_id__in=ends))
    label = text(params, "label")
    if label:
        ends = (
            TrunkPosition.objects.annotate(full_label=position_label_expr())
            .filter(full_label__icontains=label)
            .values("endpoint_id")
        )
        queryset = queryset.filter(Q(end_a_id__in=ends) | Q(end_b_id__in=ends))
    return queryset
