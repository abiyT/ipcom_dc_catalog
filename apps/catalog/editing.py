"""Connectivity editing for administrators (S11; PRD administrator workflows; WF-11).

Every form asks for a reason, checks the rules before saving (`rules.check_new_link`) and
shows a plain message when a change is refused; the database rules stay the final check. All
pages are for administrators only: viewers get 403 on GET and on POST (S01 write guard).
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.accounts.decorators import admin_required

from . import rules
from . import services as catalog
from .elevation import ROLE_ORDER
from .history import change_reason
from .models import MEDIA_TRUNK, TRUNK_PORTS, Link, Port, PortOverride, Room, TrunkPosition

LINK_ID = re.compile(r"^L(\d+)$", re.IGNORECASE)
PORT_LABEL = re.compile(r"^(?P<position>.+-(?:FPP|CPP)\d{2}-\d{2})-P(?P<number>\d{2})$")
CONDITIONS = [
    (Port.Condition.OK, "Normal", "In use or free, depending on the link"),
    (Port.Condition.FAULTY, "Faulty", "Marked × everywhere; not counted as in use or free"),
    (Port.Condition.RESERVED, "Reserved", "Held for a planned use"),
]


# ---------------------------------------------------------------- lookups


def short(position: TrunkPosition) -> str:
    """The label without the site, as in WF-11: P03-IT07-FPP41-01."""
    return position.label.split("-", 1)[1]


def find_position(label: str) -> TrunkPosition:
    """The position with this full label, or RuleError 'No trunk position …'."""
    label = (label or "").strip().upper()
    try:
        return catalog.find_position(label)
    except (ValueError, TrunkPosition.DoesNotExist):
        raise rules.RuleError(f"No trunk position {label}.") from None


def link_or_404(link_id: str, *, live: bool = True) -> Link:
    match = LINK_ID.match(link_id or "")
    if not match:
        raise Http404("Not a link ID")
    link = get_object_or_404(
        Link.objects.select_related(
            "end_a__trunk_position__panel__rack__room__site",
            "end_b__trunk_position__panel__rack__room__site",
        ),
        number=int(match[1]),
    )
    if live and link.status not in Link.LIVE_STATUSES:
        raise Http404("Only planned and active links can be changed.")
    return link


def ends(link: Link) -> tuple[TrunkPosition, TrunkPosition]:
    return link.end_a.trunk_position, link.end_b.trunk_position


# ---------------------------------------------------------------- spare position picker


@dataclass
class SpareOption:
    position: TrunkPosition

    @property
    def label(self) -> str:
        return self.position.label

    @property
    def trunk(self) -> str:
        return MEDIA_TRUNK[self.position.panel.media]


def spare_positions(media: str, *, exclude_panel_id: int | None = None, query: str = ""):
    """Spare positions of one media on the site, in rack order (WF-11 note 2).

    Returns (shown, total): the options matching `query` (any part of the full label) and
    how many spare positions of that media there are, leaving out `exclude_panel_id`.
    """
    live = Link.objects.filter(status__in=Link.LIVE_STATUSES)
    positions = (
        TrunkPosition.objects.filter(
            panel__media=media, panel__rack__room__site__code=settings.CATALOG_SITE
        )
        .exclude(endpoint_id__in=live.values("end_a_id"))
        .exclude(endpoint_id__in=live.values("end_b_id"))
        .select_related("panel__rack__room__site")
    )
    if exclude_panel_id is not None:
        positions = positions.exclude(panel_id=exclude_panel_id)
    options = sorted(
        (SpareOption(p) for p in positions),
        key=lambda o: (
            o.position.panel.rack.room.room_type != Room.RoomType.POD,
            o.position.panel.rack.room.code,
            ROLE_ORDER.get(o.position.panel.rack.role, 9),
            o.position.panel.rack.code,
            -o.position.panel.u_position,
            o.position.number,
        ),
    )
    wanted = (query or "").strip().upper()
    shown = [o for o in options if wanted in o.label] if wanted else options
    return shown, len(options)


def picker_context(media, *, exclude_panel_id, query, name, chosen=""):
    shown, total = spare_positions(media, exclude_panel_id=exclude_panel_id, query=query)
    return {
        "picker_media": media,
        "picker_options": shown,
        "picker_total": total,
        "picker_query": query,
        "picker_name": name,
        "picker_chosen": chosen,
    }


# ---------------------------------------------------------------- shared form parts


def reason_of(request, errors: list[str]) -> str:
    reason = request.POST.get("reason", "").strip()
    if not reason:
        errors.append(rules.REASON_REQUIRED)
    return reason


def parse_details(data, errors: list[str]) -> dict:
    """Cable ID, length, polarity, install date and note from a form (S11 A7)."""
    values = {
        "cable_id": data.get("cable_id", "").strip(),
        "polarity": data.get("polarity", "").strip(),
        "note": data.get("note", "").strip(),
        "length_m": None,
        "install_date": None,
    }
    if len(values["cable_id"]) > 50:
        errors.append("Cable ID is at most 50 characters.")
    if len(values["polarity"]) > 30:
        errors.append("MPO polarity method is at most 30 characters.")
    length = data.get("length_m", "").strip().replace(",", "")
    if length:
        try:
            number = Decimal(length)
        except InvalidOperation:
            number = None
        if (
            number is None
            or not number.is_finite()
            or not Decimal("0.1") <= number <= Decimal("9999.9")
            or number != number.quantize(Decimal("0.1"))
        ):
            errors.append("Length is a number of metres from 0.1 to 9,999.9 (one decimal).")
        else:
            values["length_m"] = number.quantize(Decimal("0.1"))
    installed = data.get("install_date", "").strip()
    if installed:
        try:
            day = datetime.date.fromisoformat(installed)
        except ValueError:
            errors.append("Install date is a date such as 2026-11-20.")
        else:
            if day > timezone.localdate():
                errors.append("Install date can't be in the future.")
            else:
                values["install_date"] = day
    return values


def respond(request, template, context, errors):
    context["errors"] = errors
    return render(request, template, context, status=400 if errors else 200)


def link_url(link: Link) -> str:
    return reverse("catalog:link", args=[link.link_id])


# ---------------------------------------------------------------- re-patch (WF-11)


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def link_repatch(request, link_id):
    link = link_or_404(link_id)
    end_a, end_b = ends(link)
    data = request.POST if request.method == "POST" else request.GET
    keep_label = data.get("keep", "").strip().upper()
    keep = end_a if keep_label == end_a.label else end_b if keep_label == end_b.label else None
    moving = (end_b if keep is end_a else end_a) if keep is not None else None
    query = request.GET.get("q", "")
    errors: list[str] = []
    far = None
    reason = ""
    far_label = request.POST.get("far", "").strip().upper()

    if request.method == "POST":
        if keep is None:
            errors.append("Choose the end that stays.")
        if not far_label:
            errors.append("Choose the new far end.")
        else:
            try:
                far = find_position(far_label)
            except rules.RuleError as exc:
                errors.append(str(exc))
        reason = reason_of(request, errors)
        if not errors:
            try:
                rules.check_new_link(keep, far, link.media, link.trunk_type, ignore=link)
            except rules.RuleError as exc:
                errors.append(str(exc))
        if not errors and request.POST.get("action") == "save":
            try:
                with transaction.atomic(), change_reason(reason, user=request.user):
                    new = catalog.repatch_link(link, keep, far)
            except (rules.RuleError, ValueError) as exc:
                errors.append(str(exc))
            except IntegrityError as exc:
                errors.append(rules.explain(exc, link=link, a=keep, b=far))
            else:
                messages.success(
                    request, f"Re-patched: {link.link_id} decommissioned, {new.link_id} created."
                )
                return redirect(link_url(new))

    context = {
        "link": link,
        "ends": [end_a, end_b],
        "keep": keep,
        "moving": moving,
        "far": far,
        "far_label": far_label,
        "reason": reason or request.POST.get("reason", ""),
        "review": far is not None and not errors and request.method == "POST",
        "old_pair": f"{short(keep)} ↔ {short(moving)}" if keep else "",
        "new_pair": f"{short(keep)} ↔ {short(far)}" if keep and far else "",
        "moving_short": moving.short_label if moving else "",
        "cancel_url": link_url(link),
        "base_url": reverse("catalog:link_repatch", args=[link.link_id]),
        "keep_hidden": [("keep", keep.label)] if keep is not None else [],
    }
    if keep is not None:
        context.update(
            picker_context(
                link.media,
                exclude_panel_id=keep.panel_id,
                query=query,
                name="far",
                chosen=far_label,
            )
        )
    return respond(request, "catalog/link_repatch.html", context, errors)


# ---------------------------------------------------------------- add a link


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def link_add(request):
    data = request.POST if request.method == "POST" else request.GET
    errors: list[str] = []
    a = None
    try:
        a = find_position(data.get("a", ""))
    except rules.RuleError as exc:
        errors.append(str(exc))
    b_label = request.POST.get("b", "").strip().upper()
    status = request.POST.get("status", Link.Status.ACTIVE)
    details = {}
    reason = ""
    if a is not None and request.method == "GET":
        clash = rules.live_link_on(a)
        if clash is not None:
            errors.append(rules.occupied(a, clash))
    if request.method == "POST":
        b = None
        if not b_label:
            errors.append("Choose the other end.")
        else:
            try:
                b = find_position(b_label)
            except rules.RuleError as exc:
                errors.append(str(exc))
        if status not in Link.LIVE_STATUSES:
            errors.append("Status is active or planned.")
        details = parse_details(request.POST, errors)
        reason = reason_of(request, errors)
        if not errors:
            try:
                with transaction.atomic(), change_reason(reason, user=request.user):
                    new = catalog.add_link(a, b, status=status, **details)
            except rules.RuleError as exc:
                errors.append(str(exc))
            except IntegrityError as exc:
                errors.append(rules.explain(exc, link=Link(media=a.panel.media), a=a, b=b))
            else:
                messages.success(request, f"Added: {new.link_id}.")
                return redirect(link_url(new))
    context = {
        "a": a,
        "b_label": b_label,
        "status": status,
        "details": details,
        "reason": request.POST.get("reason", ""),
        "base_url": reverse("catalog:link_add"),
        "a_hidden": [("a", a.label)] if a is not None else [],
        "today": timezone.localdate().isoformat(),
    }
    if a is not None:
        context.update(
            picker_context(
                a.panel.media,
                exclude_panel_id=a.panel_id,
                query=request.GET.get("q", ""),
                name="b",
                chosen=b_label,
            )
        )
    return respond(request, "catalog/link_add.html", context, errors)


# ---------------------------------------------------------------- decommission


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def link_decommission(request, link_id):
    link = link_or_404(link_id)
    errors: list[str] = []
    if request.method == "POST":
        reason = reason_of(request, errors)
        if not errors:
            with transaction.atomic(), change_reason(reason, user=request.user):
                catalog.decommission_link(link)
            messages.success(request, f"Decommissioned: {link.link_id}. Both positions are spare.")
            return redirect(link_url(link))
    return respond(
        request,
        "catalog/link_decommission.html",
        {
            "link": link,
            "ends": ends(link),
            "reason": request.POST.get("reason", ""),
            "cancel_url": link_url(link),
        },
        errors,
    )


# ---------------------------------------------------------------- trunk details


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def link_details(request, link_id):
    link = link_or_404(link_id)
    errors: list[str] = []
    values = {
        "cable_id": link.cable_id,
        "length_m": link.length_m,
        "polarity": link.polarity,
        "install_date": link.install_date,
        "note": link.note,
    }
    if request.method == "POST":
        values = parse_details(request.POST, errors)
        reason = reason_of(request, errors)
        if not errors:
            with transaction.atomic(), change_reason(reason, user=request.user):
                catalog.edit_link_details(link, **values)
            messages.success(request, f"Trunk details saved for {link.link_id}.")
            return redirect(link_url(link))
        values = {k: request.POST.get(k, "") for k in values}
    return respond(
        request,
        "catalog/link_details.html",
        {
            "link": link,
            "values": values,
            "today": timezone.localdate().isoformat(),
            "reason": request.POST.get("reason", ""),
            "cancel_url": link_url(link),
        },
        errors,
    )


# ---------------------------------------------------------------- port override


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def link_override(request, link_id):
    link = link_or_404(link_id)
    top = TRUNK_PORTS[link.trunk_type]
    errors: list[str] = []
    a_port = b_port = None
    if request.method == "POST":
        try:
            a_port = int(request.POST.get("a_port", ""))
            b_port = int(request.POST.get("b_port", ""))
        except ValueError:
            errors.append(f"Ports in this trunk are numbered 1 to {top}.")
        else:
            if not (1 <= a_port <= top and 1 <= b_port <= top):
                errors.append(f"Ports in this trunk are numbered 1 to {top}.")
        reason = reason_of(request, errors)
        if not errors:
            try:
                with transaction.atomic(), change_reason(reason, user=request.user):
                    catalog.add_port_override(link, a_port, b_port, reason=reason)
            except IntegrityError as exc:
                errors.append(rules.explain(exc, link=link, a_port=a_port, b_port=b_port))
            else:
                messages.success(
                    request,
                    f"Override added on {link.link_id}: A-P{a_port:02d} → B-P{b_port:02d}.",
                )
                return redirect(link_url(link))
    return respond(
        request,
        "catalog/link_override.html",
        {
            "link": link,
            "ends": ends(link),
            "ports": range(1, top + 1),
            "overrides": link.port_overrides.order_by("-active", "a_port", "pk"),
            "a_port": a_port,
            "b_port": b_port,
            "reason": request.POST.get("reason", ""),
            "cancel_url": link_url(link),
        },
        errors,
    )


@never_cache
@admin_required
@require_http_methods(["POST"])
def override_end(request, link_id, pk):
    """End one active override on a live link, with a reason (S12 A1)."""
    link = link_or_404(link_id)
    override = get_object_or_404(PortOverride, pk=pk, link=link, active=True)
    errors: list[str] = []
    reason = reason_of(request, errors)
    if not errors:
        with transaction.atomic(), change_reason(reason, user=request.user):
            catalog.end_port_override(override)
        messages.success(
            request,
            f"Override ended on {link.link_id}: "
            f"A-P{override.a_port:02d} → B-P{override.b_port:02d}.",
        )
        return redirect(reverse("catalog:link_override", args=[link.link_id]))
    top = TRUNK_PORTS[link.trunk_type]
    return respond(
        request,
        "catalog/link_override.html",
        {
            "link": link,
            "ends": ends(link),
            "ports": range(1, top + 1),
            "overrides": link.port_overrides.order_by("-active", "a_port", "pk"),
            "ending": override.pk,
            "end_reason": request.POST.get("reason", ""),
            "cancel_url": link_url(link),
        },
        errors,
    )


# ---------------------------------------------------------------- port status


def port_or_404(label: str) -> Port:
    match = PORT_LABEL.match((label or "").strip().upper())
    if not match:
        raise Http404("Not a port label")
    try:
        position = catalog.find_position(match["position"])
    except (ValueError, TrunkPosition.DoesNotExist):
        raise Http404("No such position") from None
    return get_object_or_404(
        Port.objects.select_related("position__panel__rack__room__site"),
        position=position,
        number=int(match["number"]),
    )


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def port_status(request, label):
    port = port_or_404(label)
    phone = (request.POST if request.method == "POST" else request.GET).get("from") == "phone"
    position = port.position
    if phone:
        back = reverse(
            "catalog:phone_position", args=[position.panel.rack_id, position.short_label]
        )
    else:
        short_port = port.short_label
        back = (
            reverse("catalog:panel", args=[position.panel_id]) + f"?port={short_port}#{short_port}"
        )
    errors: list[str] = []
    condition = port.condition
    note = port.note
    if request.method == "POST":
        condition = request.POST.get("condition", "")
        note = request.POST.get("note", "").strip()
        if condition not in Port.Condition.values:
            errors.append("Choose normal, faulty or reserved.")
        reason = reason_of(request, errors)
        if not errors:
            with transaction.atomic(), change_reason(reason, user=request.user):
                catalog.set_port_condition(port, condition, note)
            word = dict((c, label) for c, label, _ in CONDITIONS)[condition].lower()
            messages.success(request, f"{port.short_label} set to {word}.")
            return redirect(back)
    return respond(
        request,
        "catalog/port_status.html",
        {
            "port": port,
            "phone": phone,
            "base": "catalog/phone_base.html" if phone else "base.html",
            "conditions": CONDITIONS,
            "condition": condition,
            "note": note,
            "reason": request.POST.get("reason", ""),
            "back": back,
        },
        errors,
    )
