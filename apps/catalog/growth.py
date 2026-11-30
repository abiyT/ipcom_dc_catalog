"""Grow the site from templates (S14; PRD "Grow the site from templates"; WF-12, WF-13).

Position roles say what each position is for in the standard cabling: From NT01 / From NT02
(an IT rack's uplinks), To an IT rack (a network rack's downlinks), To the partner rack, Other
(planned by hand) or none. Templates and built panels both carry them.

The link planner (S14 A1):
- a new rack's run of From NT01 (NT02) positions on one panel takes a block of the same number
  of spare, consecutive "To an IT rack" positions of the same media on one panel of NT01 (NT02)
  in the same room, searching panels from the top U down;
- in a new pod, IT01–IT09 take the network racks' blocks in order, and partner positions on
  NT01 join the same U and position on NT02;
- a rack's or pod's links are planned all or none.

Every change runs in one `change_reason` with its action and subject, so it is one change in
the change log.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field

from django.db import transaction
from django.db.models import Count, Max, Q
from django.utils import timezone

from . import rules
from . import services as catalog
from .history import change_reason
from .models import (
    MEDIA_TRUNK,
    TRUNK_PORTS,
    Link,
    Media,
    Panel,
    PanelTemplate,
    PositionRole,
    Rack,
    RackTemplate,
    RackTemplateSlot,
    Room,
    Site,
    TrunkPosition,
)

ROLE_VALUES = [value for value, _ in PositionRole.choices]
ROLE_LABELS = dict(PositionRole.choices)
UPLINK_RACK = {PositionRole.NT01: "NT01", PositionRole.NT02: "NT02"}
PREFIX = {Rack.Role.NETWORK: "NT", Rack.Role.IT: "IT", Rack.Role.CROSS_CONNECT: "CR"}
ROLE_NAME = {
    Rack.Role.NETWORK: ("A network rack", "Network racks"),
    Rack.Role.IT: ("An IT rack", "IT racks"),
    Rack.Role.CROSS_CONNECT: ("A cross-connect rack", "Cross-connect racks"),
}
RACK_CODE = re.compile(r"^(NT|IT|CR)\d{2}$")
POD_CODE = re.compile(r"^P\d{2}$")
POD_IT_RACKS = 9
STANDARD_NETWORK = "NETWORK"
STANDARD_IT = "IT"


class GrowError(ValueError):
    """A growth change the checks refuse; the message is meant for the administrator."""


# ---------------------------------------------------------------- roles as text


def _run_text(first: int, last: int, role: str, size: int) -> str:
    where = f"{first:02d}" if first == last else f"{first:02d}–{last:02d}"
    if role == PositionRole.NT01:
        what = "from NT01"
    elif role == PositionRole.NT02:
        what = "from NT02"
    elif role == PositionRole.IT:
        what = "to IT racks" if size > 2 else "to an IT rack"
    elif role == PositionRole.PARTNER:
        what = "to the partner rack"
    elif role == PositionRole.OTHER:
        what = "other"
    else:
        what = "—"
    return f"{where} {what}"


def runs(roles) -> list[tuple[int, int, str]]:
    """Consecutive positions with the same role: (first, last, role), numbered from 1."""
    found: list[tuple[int, int, str]] = []
    for number, role in enumerate(roles or [], start=1):
        if found and found[-1][2] == role and found[-1][1] == number - 1:
            found[-1] = (found[-1][0], number, role)
        else:
            found.append((number, number, role))
    return found


def roles_text(roles) -> str:
    """For example "01–02 from NT01 · 03–04 from NT02" (WF-13)."""
    if not roles or not any(roles):
        return "No standard links"
    return " · ".join(
        _run_text(first, last, role, last - first + 1) for first, last, role in runs(roles)
    )


def check_roles(values, count: int, errors: list[str]) -> list[str]:
    roles = catalog.fit_roles(values, count)
    for role in roles:
        if role not in ROLE_VALUES:
            errors.append(f"Unknown position role {role!r}.")
            return [""] * count
    return roles


# ---------------------------------------------------------------- the link planner


@dataclass
class PanelSpec:
    """A panel as the planner sees it: built, or still a template slot."""

    rack_code: str
    u: int
    media: str
    roles: list[str]
    used: set[int] = field(default_factory=set)

    @property
    def code(self) -> str:
        return f"{'FPP' if self.media == Media.FIBER else 'CPP'}{self.u:02d}"


@dataclass
class PlannedLink:
    a: str  # full label, network side (end A)
    b: str  # full label, the new rack
    media: str

    @property
    def trunk(self) -> str:
        return MEDIA_TRUNK[self.media]


@dataclass
class Plan:
    links: list[PlannedLink] = field(default_factory=list)
    lacking: list[tuple[str, str]] = field(default_factory=list)  # (rack code, media)
    missing_racks: list[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not self.lacking and not self.missing_racks


def _specs_from_template(code: str, template: RackTemplate) -> list[PanelSpec]:
    return [
        PanelSpec(
            code,
            slot.u_position,
            slot.panel_template.media,
            catalog.fit_roles(slot.roles, slot.panel_template.position_count),
        )
        for slot in template.slots.filter(active=True).select_related("panel_template")
    ]


def _room_layout(room: Room, codes) -> dict[str, list[PanelSpec]]:
    """The panels of these racks in the room, top U first, with their used positions."""
    layout: dict[str, list[PanelSpec]] = {}
    panels = (
        Panel.objects.filter(rack__room=room, rack__code__in=codes)
        .select_related("rack")
        .order_by("rack__code", "-u_position")
    )
    by_id = {}
    for panel in panels:
        spec = PanelSpec(
            panel.rack.code,
            panel.u_position,
            panel.media,
            catalog.fit_roles(panel.roles, panel.position_count),
        )
        layout.setdefault(panel.rack.code, []).append(spec)
        by_id[panel.pk] = spec
    live = Link.objects.filter(status__in=Link.LIVE_STATUSES)
    for panel_id, number in (
        TrunkPosition.objects.filter(panel_id__in=by_id)
        .filter(
            Q(endpoint_id__in=live.values("end_a_id")) | Q(endpoint_id__in=live.values("end_b_id"))
        )
        .values_list("panel_id", "number")
    ):
        by_id[panel_id].used.add(number)
    return layout


def _take_block(panels: list[PanelSpec], media: str, size: int) -> tuple[PanelSpec, int] | None:
    """The first `size` spare, consecutive "To an IT rack" positions of `media` on one panel."""
    for spec in panels:
        if spec.media != media:
            continue
        for start in range(1, len(spec.roles) - size + 2):
            block = range(start, start + size)
            if all(spec.roles[n - 1] == PositionRole.IT and n not in spec.used for n in block):
                spec.used.update(block)
                return spec, start
    return None


def _plan_uplinks(
    plan: Plan,
    layout: dict[str, list[PanelSpec]],
    room_label: str,
    code: str,
    specs: list[PanelSpec],
) -> None:
    for spec in specs:
        for first, last, role in runs(spec.roles):
            far_code = UPLINK_RACK.get(role)
            if far_code is None:
                continue
            if far_code not in layout:
                if far_code not in plan.missing_racks:
                    plan.missing_racks.append(far_code)
                continue
            found = _take_block(layout[far_code], spec.media, last - first + 1)
            if found is None:
                if (far_code, spec.media) not in plan.lacking:
                    plan.lacking.append((far_code, spec.media))
                continue
            far, start = found
            for offset, number in enumerate(range(first, last + 1)):
                plan.links.append(
                    PlannedLink(
                        f"{room_label}-{far_code}-{far.code}-{start + offset:02d}",
                        f"{room_label}-{code}-{spec.code}-{number:02d}",
                        spec.media,
                    )
                )


def plan_rack(room: Room, code: str, template: RackTemplate) -> Plan:
    """The standard links of a new rack `code` built from `template` in `room`."""
    plan = Plan()
    specs = _specs_from_template(code, template)
    wanted = {UPLINK_RACK[r] for s in specs for r in s.roles if r in UPLINK_RACK}
    if not wanted:
        return plan
    layout = _room_layout(room, sorted(wanted))
    _plan_uplinks(plan, layout, f"{room.site.code}-{room.code}", code, specs)
    return plan


def plan_pod(site: Site, code: str, network: RackTemplate, it: RackTemplate) -> Plan:
    """The standard links inside a new pod: dual-homing (IT01–IT09) and partner links."""
    plan = Plan()
    room_label = f"{site.code}-{code}"
    network_specs = _specs_from_template("NT01", network)
    layout = {
        name: [PanelSpec(name, s.u, s.media, list(s.roles)) for s in network_specs]
        for name in ("NT01", "NT02")
    }
    it_specs = _specs_from_template("IT", it)
    for n in range(1, POD_IT_RACKS + 1):
        rack_code = f"IT{n:02d}"
        specs = [PanelSpec(rack_code, s.u, s.media, list(s.roles)) for s in it_specs]
        _plan_uplinks(plan, layout, room_label, rack_code, specs)
    partner = {(s.u, s.media): s for s in layout["NT02"]}
    for spec in layout["NT01"]:
        other = partner.get((spec.u, spec.media))
        for number, role in enumerate(spec.roles, start=1):
            if role != PositionRole.PARTNER or other is None:
                continue
            if number > len(other.roles) or other.roles[number - 1] != PositionRole.PARTNER:
                continue
            plan.links.append(
                PlannedLink(
                    f"{room_label}-NT01-{spec.code}-{number:02d}",
                    f"{room_label}-NT02-{other.code}-{number:02d}",
                    spec.media,
                )
            )
    return plan


def _and(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"


def capacity_message(plan: Plan, room: Room | str) -> str:
    """Why the links can't all be planned (WF-12 note 3), or ''."""
    room_code = room if isinstance(room, str) else room.code
    if plan.missing_racks:
        racks = sorted(plan.missing_racks)
        return (
            f"Can't plan all links: {room_code} has no {_and(racks)}. "
            "Add the network racks first, or create the rack without links."
        )
    if plan.lacking:
        racks = sorted({code for code, _ in plan.lacking})
        media = [m for m in (Media.FIBER, Media.COPPER) if any(x == m for _, x in plan.lacking)]
        verb = "has" if len(racks) == 1 else "have"
        return (
            f"Can't plan all links: {_and(racks)} in {room_code} {verb} no spare IT positions "
            f"for {' or '.join(media)}. Add panels to the network racks first, or create the "
            "rack without links."
        )
    return ""


def has_uplinks(template: RackTemplate) -> bool:
    return any(
        role in UPLINK_RACK
        for roles in template.slots.filter(active=True).values_list("roles", flat=True)
        for role in roles
    )


NO_LINKS_TO_PLAN = "No standard links to plan for this template: add its links by hand."


# ---------------------------------------------------------------- counts and suggestions


@dataclass
class Counts:
    racks: int = 0
    panels: int = 0
    positions: int = 0
    ports: int = 0

    def add_template(self, template: RackTemplate, times: int = 1) -> None:
        for slot in template.slots.filter(active=True).select_related("panel_template"):
            pt = slot.panel_template
            self.panels += times
            self.positions += pt.position_count * times
            self.ports += pt.position_count * pt.ports_per_position * times
        self.racks += times


def _code_number(code: str) -> int:
    digits = code[2:] if not code.startswith("P") else code[1:]
    return int(digits) if digits.isdigit() else 0


def suggest_rack_code(room: Room | None, template: RackTemplate | None) -> str:
    """The next free code of the template's role in the room: IT10 in P03 (WF-12 note 2)."""
    if room is None or template is None:
        return ""
    prefix = PREFIX[template.role]
    codes = Rack.objects.filter(room=room, code__startswith=prefix).values_list("code", flat=True)
    highest = max((_code_number(c) for c in codes), default=0)
    return f"{prefix}{highest + 1:02d}" if highest < 99 else ""


def suggest_pod_code(site: Site) -> str:
    codes = Room.objects.filter(site=site, room_type=Room.RoomType.POD).values_list(
        "code", flat=True
    )
    highest = max((_code_number(c) for c in codes), default=0)
    return f"P{highest + 1:02d}" if highest < 99 else ""


# ---------------------------------------------------------------- add a rack


def check_rack(room: Room, code: str, template: RackTemplate) -> list[str]:
    """Plain messages for a rack code the naming convention or the room refuses."""
    if not RACK_CODE.match(code):
        return ["Rack code must be NT, IT or CR plus two digits."]
    prefix = PREFIX[template.role]
    if not code.startswith(prefix):
        return [f"{ROLE_NAME[template.role][0]}'s code starts with {prefix}."]
    if template.role == Rack.Role.CROSS_CONNECT and room.room_type != Room.RoomType.TELECOM:
        return [f"Cross-connect racks go in a telecom room; {room.code} is a pod."]
    if template.role != Rack.Role.CROSS_CONNECT and room.room_type != Room.RoomType.POD:
        return [f"{ROLE_NAME[template.role][1]} go in a pod; {room.code} is a telecom room."]
    if Rack.objects.filter(room=room, code=code).exists():
        return [f"{room.site.code}-{room.code}-{code} already exists."]
    return []


@dataclass
class RackPreview:
    room: Room
    code: str
    template: RackTemplate
    counts: Counts
    label: str
    panel_lines: list[dict]
    can_plan: bool
    plan: Plan | None
    message: str


def rack_preview(room: Room, code: str, template: RackTemplate, *, links: bool) -> RackPreview:
    """What adding the rack would create (WF-12 note 4) and its planned links or why not."""
    counts = Counts()
    counts.add_template(template)
    label = f"{room.site.code}-{room.code}-{code or '…'}"
    panel_lines = []
    for slot in template.slots.filter(active=True).select_related("panel_template"):
        pt = slot.panel_template
        panel_code = f"{'FPP' if pt.media == Media.FIBER else 'CPP'}{slot.u_position:02d}"
        panel_lines.append(
            {
                "panel": f"{label}-{panel_code}",
                "first": f"{label}-{panel_code}-01",
                "last": f"-{pt.position_count:02d}",
                "count": pt.position_count,
            }
        )
    can_plan = has_uplinks(template)
    plan = plan_rack(room, code or "IT00", template) if links and can_plan else None
    message = capacity_message(plan, room) if plan is not None else ""
    return RackPreview(room, code, template, counts, label, panel_lines, can_plan, plan, message)


def _positions_by_label(room: Room) -> dict[str, TrunkPosition]:
    found = TrunkPosition.objects.filter(panel__rack__room=room).select_related(
        "panel__rack__room__site"
    )
    return {p.label: p for p in found}


def _create_planned(plan: Plan, room: Room) -> list[Link]:
    by_label = _positions_by_label(room)
    created = []
    for planned in plan.links:
        created.append(
            catalog.add_link(by_label[planned.a], by_label[planned.b], status=Link.Status.PLANNED)
        )
    return created


def add_rack(
    room: Room,
    code: str,
    template: RackTemplate,
    *,
    plan_links: bool,
    reason: str,
    user,
) -> tuple[Rack, list[Link]]:
    """Build the rack from its template, with its standard links as planned if asked."""
    code = (code or "").strip().upper()
    errors = check_rack(room, code, template)
    if errors:
        raise GrowError(errors[0])
    if not (reason or "").strip():
        raise GrowError(rules.REASON_REQUIRED)
    plan = None
    if plan_links:
        if not has_uplinks(template):
            raise GrowError(NO_LINKS_TO_PLAN)
        plan = plan_rack(room, code, template)
        if not plan.complete:
            raise GrowError(capacity_message(plan, room))
    label = f"{room.site.code}-{room.code}-{code}"
    with (
        transaction.atomic(),
        change_reason(reason, user=user, action="add_rack", subject=label),
    ):
        rack = catalog.build_rack(room, code, template, reason=reason, user=user)
        links = _create_planned(plan, room) if plan is not None else []
    return rack, links


# ---------------------------------------------------------------- add a pod


@dataclass
class PodPreview:
    code: str
    counts: Counts
    network: RackTemplate
    it: RackTemplate
    plan: Plan
    message: str

    @property
    def it_racks(self) -> int:
        return POD_IT_RACKS


def standard_templates() -> tuple[RackTemplate, RackTemplate]:
    return (
        RackTemplate.objects.get(code=STANDARD_NETWORK),
        RackTemplate.objects.get(code=STANDARD_IT),
    )


def pod_preview(site: Site, code: str) -> PodPreview:
    network, it = standard_templates()
    counts = Counts()
    counts.add_template(network, 2)
    counts.add_template(it, POD_IT_RACKS)
    plan = plan_pod(site, code or "P00", network, it)
    return PodPreview(code, counts, network, it, plan, capacity_message(plan, code or "the pod"))


def check_pod(site: Site, code: str) -> list[str]:
    if not POD_CODE.match(code):
        return ["Pod code must be P plus two digits."]
    if Room.objects.filter(site=site, code=code).exists():
        return [f"{site.code}-{code} already exists."]
    return []


def add_pod(
    site: Site, code: str, *, plan_links: bool, reason: str, user
) -> tuple[Room, Counts, list[Link]]:
    """Build pod `code`: NT01, NT02 and IT01–IT09 from the standard templates (S14 A2)."""
    code = (code or "").strip().upper()
    errors = check_pod(site, code)
    if errors:
        raise GrowError(errors[0])
    if not (reason or "").strip():
        raise GrowError(rules.REASON_REQUIRED)
    preview = pod_preview(site, code)
    if plan_links and not preview.plan.complete:
        raise GrowError(preview.message)
    with (
        transaction.atomic(),
        change_reason(reason, user=user, action="add_pod", subject=f"{site.code}-{code}"),
    ):
        room = Room.objects.create(site=site, code=code, room_type=Room.RoomType.POD)
        for n in (1, 2):
            catalog.build_rack(room, f"NT{n:02d}", preview.network, reason=reason, user=user)
        for n in range(1, POD_IT_RACKS + 1):
            catalog.build_rack(room, f"IT{n:02d}", preview.it, reason=reason, user=user)
        links = _create_planned(preview.plan, room) if plan_links else []
    return room, preview.counts, links


# ---------------------------------------------------------------- panels on a rack


def free_us(rack: Rack, *, keep: int | None = None) -> list[int]:
    """U positions with no panel, top first (`keep` counts as free: the panel being moved)."""
    taken = set(rack.panels.values_list("u_position", flat=True)) - {keep}
    return [u for u in range(rack.height_u, 0, -1) if u not in taken]


def _check_u(rack: Rack, u, errors: list[str], *, moving: Panel | None = None) -> int | None:
    try:
        u = int(str(u).strip().upper().lstrip("U"))
    except (TypeError, ValueError):
        errors.append("Choose a U position.")
        return None
    if not 1 <= u <= rack.height_u:
        errors.append(f"U{u} is outside this {rack.height_u}U rack.")
        return None
    clash = rack.panels.filter(u_position=u).first()
    if clash is not None and clash != moving:
        errors.append(f"U{u} already has a panel ({clash.code}).")
        return None
    if moving is not None and clash == moving:
        errors.append(f"{moving.code} is already at U{u}.")
        return None
    return u


def add_panel(rack: Rack, u, template: PanelTemplate, roles, *, reason: str, user) -> Panel:
    errors: list[str] = []
    u = _check_u(rack, u, errors)
    roles = check_roles(roles, template.position_count, errors)
    if not (reason or "").strip():
        errors.append(rules.REASON_REQUIRED)
    if errors:
        raise GrowError(errors[0])
    prefix = "FPP" if template.media == Media.FIBER else "CPP"
    subject = f"{rack.label}-{prefix}{u:02d}"
    with (
        transaction.atomic(),
        change_reason(reason, user=user, action="add_panel", subject=subject),
    ):
        return catalog.build_panel(rack, u, template, roles=roles, reason=reason, user=user)


def move_panel(panel: Panel, u, *, reason: str, user) -> Panel:
    """Move a panel to a free U: labels follow, link IDs stay, old labels stay in history."""
    errors: list[str] = []
    u = _check_u(panel.rack, u, errors, moving=panel)
    if not (reason or "").strip():
        errors.append(rules.REASON_REQUIRED)
    if errors:
        raise GrowError(errors[0])
    old = panel.label
    prefix = "FPP" if panel.media == Media.FIBER else "CPP"
    with (
        transaction.atomic(),
        change_reason(reason, user=user, action="move_panel", subject=f"{old} → {prefix}{u:02d}"),
    ):
        return catalog.move_panel(panel, u)


# ---------------------------------------------------------------- mark installed


def mark_installed(
    links: list[Link], *, install_date: datetime.date | None, reason: str, user
) -> list[Link]:
    """Planned links become active, with the install date if one is given (S14)."""
    if not (reason or "").strip():
        raise GrowError(rules.REASON_REQUIRED)
    if not links:
        raise GrowError("There are no planned links to mark installed.")
    for link in links:
        if link.status != Link.Status.PLANNED:
            raise GrowError(f"{link.link_id} is not planned.")
    if install_date is not None and install_date > timezone.localdate():
        raise GrowError("Install date can't be in the future.")
    subject = links[0].link_id if len(links) == 1 else f"{len(links)} links"
    with (
        transaction.atomic(),
        change_reason(reason, user=user, action="mark_installed", subject=subject),
    ):
        for link in links:
            link.status = Link.Status.ACTIVE
            fields = ["status"]
            if install_date is not None:
                link.install_date = install_date
                fields.append("install_date")
            link.save(update_fields=fields)
    return links


def planned_links_of(rack: Rack):
    positions = TrunkPosition.objects.filter(panel__rack=rack).values("endpoint_id")
    return (
        Link.objects.filter(status=Link.Status.PLANNED)
        .filter(Q(end_a_id__in=positions) | Q(end_b_id__in=positions))
        .select_related(
            "end_a__trunk_position__panel__rack__room__site",
            "end_b__trunk_position__panel__rack__room__site",
        )
        .order_by("number")
    )


# ---------------------------------------------------------------- templates (WF-13)


def u_range(us: list[int]) -> str:
    """Several U as "42–30", one U as "41"."""
    if not us:
        return ""
    top, bottom = max(us), min(us)
    return f"{top:02d}" if top == bottom else f"{top:02d}–{bottom:02d}"


def template_summary(slots) -> str:
    """For example "FPP42–30 · CPP09–02" (WF-13 list)."""
    fiber = [s.u_position for s in slots if s.panel_template.media == Media.FIBER]
    copper = [s.u_position for s in slots if s.panel_template.media == Media.COPPER]
    parts = []
    if fiber:
        parts.append(f"FPP{u_range(fiber)}")
    if copper:
        parts.append(f"CPP{u_range(copper)}")
    return " · ".join(parts) or "No panels"


def rack_templates():
    """Rack templates with their active panels and how many racks were built from them."""
    templates = list(RackTemplate.objects.annotate(used_by=Count("racks")).order_by("pk"))
    slots: dict[int, list[RackTemplateSlot]] = {t.pk: [] for t in templates}
    for slot in RackTemplateSlot.objects.filter(active=True).select_related("panel_template"):
        slots.setdefault(slot.template_id, []).append(slot)
    for template in templates:
        template.active_slots = slots.get(template.pk, [])
        template.summary = template_summary(template.active_slots)
    return templates


def panel_templates():
    return list(
        PanelTemplate.objects.annotate(
            used_by=Count("slots", filter=Q(slots__active=True))
        ).order_by("pk")
    )


def _next_code(model, prefix: str) -> str:
    """A code nobody types or sees (templates are chosen by name): RT0004, PT0003."""
    n = (model.objects.aggregate(n=Max("pk"))["n"] or 0) + 1
    while model.objects.filter(code=f"{prefix}{n:04d}").exists():
        n += 1
    return f"{prefix}{n:04d}"


@dataclass
class SlotRow:
    u: int | None
    panel_template: PanelTemplate | None
    roles: list[str]


def check_rack_template(
    template: RackTemplate | None, name: str, role: str, height, rows: list[SlotRow]
) -> tuple[list[str], int | None]:
    errors: list[str] = []
    name = (name or "").strip()
    if not name:
        errors.append("Give the template a name.")
    elif (
        RackTemplate.objects.filter(name__iexact=name)
        .exclude(pk=getattr(template, "pk", None))
        .exists()
    ):
        errors.append(f"A rack template named {name} already exists.")
    if role not in Rack.Role.values:
        errors.append("Choose a role: network, IT or cross-connect.")
    try:
        height = int(str(height).strip().upper().rstrip("U"))
    except (TypeError, ValueError):
        height = None
    if height is None or not 1 <= height <= 60:
        errors.append("Height is 1 to 60 U.")
        height = None
    seen: set[int] = set()
    for row in rows:
        if row.u is None or row.panel_template is None:
            errors.append("Each panel needs a U position and a panel template.")
            continue
        if height is not None and not 1 <= row.u <= height:
            errors.append(f"U{row.u} is outside a {height}U rack.")
        if row.u in seen:
            errors.append(f"Two panels at U{row.u}.")
        seen.add(row.u)
    return errors, height


def save_rack_template(
    template: RackTemplate | None,
    *,
    name: str,
    role: str,
    height,
    rows: list[SlotRow],
    reason: str,
    user,
) -> RackTemplate:
    """Create or change a rack template. Racks already built from it don't change (PRD)."""
    errors, height = check_rack_template(template, name, role, height, rows)
    if not (reason or "").strip():
        errors.append(rules.REASON_REQUIRED)
    if errors:
        raise GrowError(errors[0])
    name = name.strip()
    with (
        transaction.atomic(),
        change_reason(reason, user=user, action="edit_template", subject=name),
    ):
        if template is None:
            template = RackTemplate.objects.create(
                code=_next_code(RackTemplate, "RT"), name=name, role=role, height_u=height
            )
        else:
            changed = [
                attname
                for attname, value in (("name", name), ("role", role), ("height_u", height))
                if getattr(template, attname) != value
            ]
            for attname, value in (("name", name), ("role", role), ("height_u", height)):
                setattr(template, attname, value)
            if changed:
                template.save(update_fields=changed)
        current = {s.u_position: s for s in template.slots.filter(active=True)}
        wanted = {row.u: row for row in rows}
        for u, slot in current.items():
            if u not in wanted:
                slot.active = False
                slot.save(update_fields=["active"])
        for u, row in wanted.items():
            roles = catalog.fit_roles(row.roles, row.panel_template.position_count)
            slot = current.get(u)
            if slot is None:
                RackTemplateSlot.objects.create(
                    template=template, u_position=u, panel_template=row.panel_template, roles=roles
                )
            elif slot.panel_template_id != row.panel_template.pk or list(slot.roles) != roles:
                slot.panel_template = row.panel_template
                slot.roles = roles
                slot.save(update_fields=["panel_template", "roles"])
    return template


def duplicate_rack_template(template: RackTemplate, *, reason: str, user) -> RackTemplate:
    name = f"{template.name} (copy)"
    n = 2
    while RackTemplate.objects.filter(name__iexact=name).exists():
        name = f"{template.name} (copy {n})"
        n += 1
    rows = [
        SlotRow(s.u_position, s.panel_template, list(s.roles))
        for s in template.slots.filter(active=True).select_related("panel_template")
    ]
    return save_rack_template(
        None,
        name=name,
        role=template.role,
        height=template.height_u,
        rows=rows,
        reason=reason,
        user=user,
    )


def save_panel_template(
    template: PanelTemplate | None, *, name: str, media: str, positions, reason: str, user
) -> PanelTemplate:
    """Create or change a panel template; media and positions are fixed once used (A5)."""
    errors: list[str] = []
    name = (name or "").strip()
    if not name:
        errors.append("Give the template a name.")
    elif (
        PanelTemplate.objects.filter(name__iexact=name)
        .exclude(pk=getattr(template, "pk", None))
        .exists()
    ):
        errors.append(f"A panel template named {name} already exists.")
    if media not in Media.values:
        errors.append("Choose fiber or copper.")
    try:
        positions = int(positions)
    except (TypeError, ValueError):
        positions = None
    if positions is None or not 1 <= positions <= 4:
        errors.append("A panel has 1 to 4 trunk positions.")
    if (
        template is not None
        and not errors
        and (template.media != media or template.position_count != positions)
        and template.slots.exists()
    ):
        errors.append(
            f"{template.name} is used by rack templates; make a new panel template to change "
            "media or positions."
        )
    if not (reason or "").strip():
        errors.append(rules.REASON_REQUIRED)
    if errors:
        raise GrowError(errors[0])
    trunk = MEDIA_TRUNK[media]
    values = {
        "name": name,
        "media": media,
        "position_count": positions,
        "ports_per_position": TRUNK_PORTS[trunk],
        "trunk_type": trunk,
    }
    with (
        transaction.atomic(),
        change_reason(reason, user=user, action="edit_template", subject=name),
    ):
        if template is None:
            return PanelTemplate.objects.create(code=_next_code(PanelTemplate, "PT"), **values)
        changed = [k for k, v in values.items() if getattr(template, k) != v]
        for k, v in values.items():
            setattr(template, k, v)
        if changed:
            template.save(update_fields=changed)
    return template
