"""Read-only JSON endpoints for racks, panels, positions, ports and links (FR-15; WF-18; S17).

Lists come in pages (S17 A2) in site order: pods before telecom rooms, then room code, rack role
(network, IT, cross-connect) and code, U from the top, position and port; links by link ID.
"""

from __future__ import annotations

import re

from django.conf import settings
from django.db.models import Case, IntegerField, Value, When
from django.http import JsonResponse

from apps.catalog.models import Link, Panel, Port, Rack, Site, TrunkPosition

from . import filters, serializers
from .auth import ApiError, api_view
from .paging import page_of

LINK_ID = re.compile(r"L(\d{4,})", re.IGNORECASE)
ENDPOINTS = ("racks", "panels", "positions", "ports", "links")


def _site() -> Site:
    site = Site.objects.filter(code=settings.CATALOG_SITE).first()
    if site is None:
        raise ApiError(404, f"Site {settings.CATALOG_SITE} is not built yet.")
    return site


def _role_order(prefix: str = ""):
    return Case(
        When(**{f"{prefix}role": Rack.Role.NETWORK}, then=Value(0)),
        When(**{f"{prefix}role": Rack.Role.IT}, then=Value(1)),
        default=Value(2),
        output_field=IntegerField(),
    )


def _rack_order(prefix: str = "") -> list:
    return [f"{prefix}room__room_type", f"{prefix}room__code", "role_order", f"{prefix}code"]


def _ordered_racks(queryset):
    return (
        queryset.select_related("room__site")
        .annotate(role_order=_role_order())
        .order_by(*_rack_order())
    )


def _ordered_panels(queryset):
    return (
        queryset.select_related("rack__room__site")
        .annotate(role_order=_role_order("rack__"))
        .order_by(*_rack_order("rack__"), "-u_position")
    )


def _ordered_positions(queryset):
    return (
        queryset.select_related("panel__rack__room__site")
        .annotate(role_order=_role_order("panel__rack__"))
        .order_by(*_rack_order("panel__rack__"), "-panel__u_position", "number")
    )


def _ordered_ports(queryset):
    return (
        queryset.select_related("position__panel__rack__room__site")
        .annotate(role_order=_role_order("position__panel__rack__"))
        .order_by(
            *_rack_order("position__panel__rack__"),
            "-position__panel__u_position",
            "position__number",
            "number",
        )
    )


def _one(queryset, pk: int, noun: str, serialize) -> JsonResponse:
    found = queryset.filter(pk=pk).first()
    if found is None:
        raise ApiError(404, f"No {noun} with id {pk}.")
    return JsonResponse(serialize([found])[0])


@api_view
def index(request):
    return JsonResponse(
        {"site": _site().code, "endpoints": {name: f"/api/{name}/" for name in ENDPOINTS}}
    )


@api_view
def racks(request):
    site = _site()
    queryset = _ordered_racks(filters.racks(request.GET, site))
    return JsonResponse(page_of(request, queryset, serializers.racks))


@api_view
def rack(request, pk: int):
    queryset = _ordered_racks(Rack.objects.filter(room__site=_site()))
    return _one(queryset, pk, "rack", serializers.racks)


@api_view
def panels(request):
    site = _site()
    queryset = _ordered_panels(filters.panels(request.GET, site))
    return JsonResponse(page_of(request, queryset, serializers.panels))


@api_view
def panel(request, pk: int):
    queryset = _ordered_panels(Panel.objects.filter(rack__room__site=_site()))
    return _one(queryset, pk, "panel", serializers.panels)


@api_view
def positions(request):
    site = _site()
    queryset = _ordered_positions(filters.positions(request.GET, site))
    return JsonResponse(page_of(request, queryset, serializers.positions))


@api_view
def position(request, pk: int):
    queryset = _ordered_positions(TrunkPosition.objects.filter(panel__rack__room__site=_site()))
    return _one(queryset, pk, "position", serializers.positions)


@api_view
def ports(request):
    site = _site()
    queryset = _ordered_ports(filters.ports(request.GET, site))
    return JsonResponse(page_of(request, queryset, serializers.ports))


@api_view
def port(request, pk: int):
    queryset = _ordered_ports(Port.objects.filter(position__panel__rack__room__site=_site()))
    return _one(queryset, pk, "port", serializers.ports)


@api_view
def links(request):
    site = _site()
    queryset = filters.links(request.GET, site).order_by("number")
    return JsonResponse(page_of(request, queryset, serializers.links))


@api_view
def link(request, link_id: str):
    match = LINK_ID.fullmatch(link_id)
    found = Link.objects.filter(number=int(match.group(1))).first() if match else None
    if found is None:
        raise ApiError(404, f"No link {link_id.upper()}.")
    return JsonResponse(serializers.links([found])[0])


@api_view
def not_found(request, rest: str = ""):
    raise ApiError(404, f"No such API endpoint: {request.path}. See /api/.")
