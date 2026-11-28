"""Export pages and downloads (FR-12, WF-18). Everyone signed in can export (PRD roles)."""

from __future__ import annotations

from django.conf import settings
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from apps.core import xlsx

from . import exports
from .elevation_pdf import ROLE_ORDER, elevation_pdf, room_racks
from .models import Rack, Room, Site

CSV = "text/csv; charset=utf-8"
PDF = "application/pdf"


def _site() -> Site:
    return get_object_or_404(Site, code=settings.CATALOG_SITE)


def _name(prefix: str, kind: str, extension: str) -> str:
    return f"{prefix}-{kind}-{timezone.localdate().isoformat()}.{extension}"


def _download(content: bytes, content_type: str, name: str) -> HttpResponse:
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


def _rack(pk: int) -> Rack:
    return get_object_or_404(Rack.objects.select_related("room__site"), pk=pk)


@never_cache
@require_safe
def exports_page(request):
    site = _site()
    racks = sorted(
        Rack.objects.filter(room__site=site).select_related("room__site"),
        key=lambda r: (r.room.code, ROLE_ORDER.get(r.role, 9), r.code),
    )
    rooms = Room.objects.filter(site=site).select_related("site").order_by("code")
    return render(
        request,
        "catalog/exports.html",
        {"site": site, "racks": racks, "rooms": rooms},
    )


@never_cache
@require_safe
def links_csv(request):
    site = _site()
    return _download(exports.link_csv(site), CSV, _name(site.code, "links", "csv"))


@never_cache
@require_safe
def links_xlsx(request):
    site = _site()
    return _download(exports.link_xlsx(site), xlsx.CONTENT_TYPE, _name(site.code, "links", "xlsx"))


@never_cache
@require_safe
def site_grid(request):
    site = _site()
    return _download(
        exports.site_grid_xlsx(site), xlsx.CONTENT_TYPE, _name(site.code, "grid", "xlsx")
    )


@never_cache
@require_safe
def rack_grid(request, pk):
    rack = _rack(pk)
    return _download(
        exports.rack_grid_xlsx(rack), xlsx.CONTENT_TYPE, _name(rack.label, "grid", "xlsx")
    )


@never_cache
@require_safe
def rack_pdf(request, pk):
    rack = _rack(pk)
    return _download(elevation_pdf([rack], rack.label), PDF, _name(rack.label, "elevation", "pdf"))


@never_cache
@require_safe
def room_pdf(request, pk):
    room = get_object_or_404(Room.objects.select_related("site"), pk=pk)
    label = f"{room.site.code}-{room.code}"
    return _download(elevation_pdf(room_racks(room), label), PDF, _name(label, "elevation", "pdf"))


@never_cache
@require_safe
def choose(request):
    """The rack and room choices on the exports page: send the right download (no script)."""
    what = request.GET.get("what")
    target = request.GET.get("target", "")
    if what == "grid" and target == "site":
        return redirect("catalog:export_site_grid")
    kind, _, number = target.partition("-")
    if what in ("grid", "pdf") and kind == "rack" and number.isdigit():
        name = "catalog:export_rack_grid" if what == "grid" else "catalog:export_rack_pdf"
        return redirect(name, pk=int(number))
    if what == "pdf" and kind == "room" and number.isdigit():
        return redirect("catalog:export_room_pdf", pk=int(number))
    raise Http404("Choose a rack or room")
