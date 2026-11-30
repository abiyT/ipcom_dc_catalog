"""Grow the site (S14; WF-12): add a rack or a pod, add or move a panel, mark links installed.

Administrators only: viewers get 403 on GET and on POST (S01 write guard). Every form asks for
a reason, checks before saving and shows a plain message when something is refused.
"""

from __future__ import annotations

import datetime

from django.conf import settings
from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from apps.accounts.decorators import admin_required

from . import growth
from .editing import link_or_404, link_url, reason_of
from .models import Link, Panel, PanelTemplate, PositionRole, Rack, RackTemplate, Room, Site


def _site() -> Site:
    return get_object_or_404(Site, code=settings.CATALOG_SITE)


def _rooms(site: Site):
    return list(Room.objects.filter(site=site).order_by("room_type", "code"))


def _pick(model, value, queryset=None):
    try:
        pk = int(value)
    except (TypeError, ValueError):
        return None
    return (queryset if queryset is not None else model.objects).filter(pk=pk).first()


def _default_template(room: Room | None):
    """The Standard IT rack in a pod, the Telecom cross-connect in a telecom room."""
    code = "TELECOM" if room is not None and room.room_type == Room.RoomType.TELECOM else "IT"
    return RackTemplate.objects.filter(code=code).first()


def _rack_context(request, data, errors=None) -> dict:
    site = _site()
    room = _pick(Room, data.get("room"), Room.objects.filter(site=site).select_related("site"))
    template = _pick(RackTemplate, data.get("template")) or _default_template(room)
    suggested = growth.suggest_rack_code(room, template)
    code = (data.get("code") or "").strip().upper()
    if not code and request.method == "GET":
        code = suggested
    links = data.get("links") == "1"
    preview = None
    code_errors: list[str] = []
    if room is not None and template is not None:
        preview = growth.rack_preview(room, code, template, links=links)
        if code:
            code_errors = growth.check_rack(room, code, template)
    context = {
        "tab": "rack",
        "rooms": _rooms(site),
        "templates": growth.rack_templates(),
        "room": room,
        "template": template,
        "code": code,
        "suggested": suggested,
        "links": links,
        "preview": preview,
        "code_errors": code_errors,
        "no_links_text": growth.NO_LINKS_TO_PLAN,
        "reason": data.get("reason", "") if request.method == "POST" else "",
        "errors": errors or [],
    }
    return context


def _rack_form(request, data, *, errors=None, status=200):
    return render(request, "catalog/grow.html", _rack_context(request, data, errors), status=status)


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def grow_rack(request):
    """WF-12 "Add rack": room, code, template, links as planned, reason; with a preview."""
    if request.method == "GET":
        return _rack_form(request, request.GET)
    data = request.POST
    errors: list[str] = []
    site = _site()
    room = _pick(Room, data.get("room"), Room.objects.filter(site=site).select_related("site"))
    template = _pick(RackTemplate, data.get("template"))
    if room is None:
        errors.append("Choose a room.")
    if template is None:
        errors.append("Choose a template.")
    reason = reason_of(request, errors)
    if not errors:
        try:
            rack, links = growth.add_rack(
                room,
                data.get("code", ""),
                template,
                plan_links=data.get("links") == "1",
                reason=reason,
                user=request.user,
            )
        except growth.GrowError as exc:
            errors.append(str(exc))
        else:
            counts = growth.Counts()
            counts.add_template(template)
            text = (
                f"Created {rack.label}: {counts.panels} panels, {counts.positions} positions, "
                f"{counts.ports:,} ports"
            )
            if links:
                text += f", {len(links)} planned link{'s' if len(links) != 1 else ''}"
            messages.success(request, f"{text}.")
            return redirect("catalog:rack", rack.pk)
    return _rack_form(request, data, errors=errors, status=400)


@never_cache
@admin_required
@require_safe
def grow_preview(request):
    """The preview part of the Add rack form, refreshed as the form changes (HTMX)."""
    return render(request, "catalog/_grow_preview.html", _rack_context(request, request.GET))


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def grow_pod(request):
    """WF-12 "Add pod": 2 network racks and 9 IT racks from the standard templates."""
    site = _site()
    data = request.POST if request.method == "POST" else request.GET
    errors: list[str] = []
    suggested = growth.suggest_pod_code(site)
    code = (data.get("code") or "").strip().upper() or (
        suggested if request.method == "GET" else ""
    )
    links = data.get("links", "1" if request.method == "GET" else "") == "1"
    if request.method == "POST":
        reason = reason_of(request, errors)
        if not errors:
            try:
                room, counts, created = growth.add_pod(
                    site, code, plan_links=links, reason=reason, user=request.user
                )
            except growth.GrowError as exc:
                errors.append(str(exc))
            else:
                text = (
                    f"Created {site.code}-{room.code}: {counts.racks} racks, {counts.panels} "
                    f"panels, {counts.positions} positions, {counts.ports:,} ports"
                )
                if created:
                    text += f", {len(created)} planned links"
                messages.success(request, f"{text}.")
                return redirect("catalog:room", room.pk)
    preview = growth.pod_preview(site, code)
    return render(
        request,
        "catalog/grow.html",
        {
            "tab": "pod",
            "site": site,
            "code": code,
            "suggested": suggested,
            "links": links,
            "pod": preview,
            "code_errors": growth.check_pod(site, code) if code else [],
            "reason": data.get("reason", "") if request.method == "POST" else "",
            "errors": errors,
        },
        status=400 if errors else 200,
    )


# ---------------------------------------------------------------- panels on a rack


ROLE_CHOICES = PositionRole.choices


def _roles_from(data, prefix: str, count: int = 4) -> list[str]:
    return [data.get(f"{prefix}{n}", "") for n in range(1, count + 1)]


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def panel_add(request, pk):
    """WF-04 "Add panel": a free U, a panel template and the role of each position."""
    rack = get_object_or_404(Rack.objects.select_related("room__site"), pk=pk)
    data = request.POST if request.method == "POST" else request.GET
    errors: list[str] = []
    template = _pick(PanelTemplate, data.get("template"))
    roles = _roles_from(data, "role_")
    if request.method == "POST":
        if template is None:
            errors.append("Choose a panel template.")
        reason = reason_of(request, errors)
        if not errors:
            try:
                panel = growth.add_panel(
                    rack, data.get("u", ""), template, roles, reason=reason, user=request.user
                )
            except growth.GrowError as exc:
                errors.append(str(exc))
            else:
                messages.success(
                    request,
                    f"Added {panel.label}: {panel.position_count} positions, "
                    f"{panel.position_count * panel.ports_per_position} ports.",
                )
                return redirect("catalog:rack", rack.pk)
    return render(
        request,
        "catalog/panel_add.html",
        {
            "rack": rack,
            "free": growth.free_us(rack),
            "u": data.get("u", ""),
            "panel_templates": growth.panel_templates(),
            "template": template,
            "role_rows": list(enumerate(roles, start=1)),
            "role_choices": ROLE_CHOICES,
            "reason": data.get("reason", "") if request.method == "POST" else "",
            "errors": errors,
            "cancel_url": reverse("catalog:rack", args=[rack.pk]),
        },
        status=400 if errors else 200,
    )


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def panel_move(request, pk):
    """Move a panel to another free U: labels follow, link IDs stay (PRD labeling)."""
    panel = get_object_or_404(Panel.objects.select_related("rack__room__site"), pk=pk)
    rack = panel.rack
    data = request.POST if request.method == "POST" else request.GET
    errors: list[str] = []
    if request.method == "POST":
        reason = reason_of(request, errors)
        if not errors:
            old = panel.label
            try:
                growth.move_panel(panel, data.get("u", ""), reason=reason, user=request.user)
            except growth.GrowError as exc:
                errors.append(str(exc))
            else:
                messages.success(request, f"Moved {old} to U{panel.u_position}: now {panel.label}.")
                return redirect("catalog:rack", rack.pk)
    return render(
        request,
        "catalog/panel_move.html",
        {
            "panel": panel,
            "rack": rack,
            "free": growth.free_us(rack),
            "u": data.get("u", ""),
            "reason": data.get("reason", "") if request.method == "POST" else "",
            "errors": errors,
            "cancel_url": reverse("catalog:rack", args=[rack.pk]),
        },
        status=400 if errors else 200,
    )


# ---------------------------------------------------------------- mark installed


def _install_date(data, errors: list[str]) -> datetime.date | None:
    value = (data.get("install_date") or "").strip()
    if not value:
        return None
    try:
        day = datetime.date.fromisoformat(value)
    except ValueError:
        errors.append("Install date is a date such as 2026-11-20.")
        return None
    if day > timezone.localdate():
        errors.append("Install date can't be in the future.")
        return None
    return day


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def link_install(request, link_id):
    """A planned link becomes active once installed (PRD add a pod)."""
    link = link_or_404(link_id)
    if link.status != Link.Status.PLANNED:
        raise Http404("Only planned links can be marked installed.")
    errors: list[str] = []
    data = request.POST if request.method == "POST" else request.GET
    if request.method == "POST":
        day = _install_date(data, errors)
        reason = reason_of(request, errors)
        if not errors:
            try:
                growth.mark_installed([link], install_date=day, reason=reason, user=request.user)
            except growth.GrowError as exc:
                errors.append(str(exc))
            else:
                messages.success(request, f"{link.link_id} marked installed.")
                return redirect(link_url(link))
    return render(
        request,
        "catalog/link_install.html",
        {
            "link": link,
            "install_date": data.get("install_date", timezone.localdate().isoformat()),
            "today": timezone.localdate().isoformat(),
            "reason": data.get("reason", "") if request.method == "POST" else "",
            "errors": errors,
            "cancel_url": link_url(link),
        },
        status=400 if errors else 200,
    )


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def rack_install(request, pk):
    """Every planned link of a rack becomes active, after a review of the list."""
    rack = get_object_or_404(Rack.objects.select_related("room__site"), pk=pk)
    planned = list(growth.planned_links_of(rack))
    errors: list[str] = []
    data = request.POST if request.method == "POST" else request.GET
    if request.method == "POST":
        day = _install_date(data, errors)
        reason = reason_of(request, errors)
        if not errors:
            try:
                growth.mark_installed(planned, install_date=day, reason=reason, user=request.user)
            except growth.GrowError as exc:
                errors.append(str(exc))
            else:
                noun = "link" if len(planned) == 1 else "links"
                messages.success(request, f"Marked {len(planned)} {noun} installed.")
                return redirect("catalog:rack", rack.pk)
    return render(
        request,
        "catalog/rack_install.html",
        {
            "rack": rack,
            "planned": planned,
            "install_date": data.get("install_date", timezone.localdate().isoformat()),
            "today": timezone.localdate().isoformat(),
            "reason": data.get("reason", "") if request.method == "POST" else "",
            "errors": errors,
            "cancel_url": reverse("catalog:rack", args=[rack.pk]),
        },
        status=400 if errors else 200,
    )
