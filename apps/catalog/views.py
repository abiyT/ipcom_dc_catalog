"""Read-only catalog pages: racks, rack elevation (S04), panel (S06), link and trace (S07)."""

from __future__ import annotations

import csv
import io
import re
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from apps.accounts.decorators import admin_required
from apps.core import xlsx

from . import cable_labels, labels_sheet, qr
from . import services as catalog_services
from .elevation import rack_elevation, racks_by_room
from .history import change_reason
from .link_view import link_page
from .models import Change, Link, Panel, Rack, Room, Site
from .overview import ROLE_ORDER, link_groups, site_figures
from .panel_view import panel_page
from .phone import MEDIA_NAME, parse_position, rack_page
from .search import LIMIT, MIN_LENGTH, TYPES, normalise, position_or_port_labels, resolve, search
from .site_state import configured_site, not_built_page
from .trace import NotFullLabel, TraceError, trace
from .utilisation import LEVELS, floor_percent, report

MAX_HIGHLIGHTS = 50


def _highlight_labels(raw: str) -> list[str]:
    seen: list[str] = []
    for part in raw.replace(" ", ",").split(","):
        label = part.strip().upper()
        if label and label not in seen:
            seen.append(label)
    return seen[:MAX_HIGHLIGHTS]


def _link_number(raw: str) -> int | None:
    raw = raw.strip().upper().removeprefix("L")
    return int(raw) if raw.isdigit() else None


@require_safe
def racks(request):
    return render(request, "catalog/racks.html", {"rooms": racks_by_room()})


@never_cache
@require_safe
def rack(request, pk):
    rack = get_object_or_404(Rack.objects.select_related("room__site", "template"), pk=pk)
    request.session["last_rack"] = rack.pk  # S05: "Last viewed" on the pod view
    full = request.GET.get("labels") == "full"
    every_u = request.GET.get("empty") == "all"
    wanted = _highlight_labels(request.GET.get("highlight", ""))
    link_param = request.GET.get("link", "").strip()

    elevation = rack_elevation(rack, condense=not every_u, highlight=frozenset(wanted))
    found = {card.short_label for card in elevation.cards}
    highlighted = [label for label in wanted if label in found]
    missing = [label for label in wanted if label not in found]

    base = reverse("catalog:rack", args=[rack.pk])
    state = {
        "labels": "full" if full else "",
        "empty": "all" if every_u else "",
        "highlight": ",".join(highlighted),
        "link": link_param,
    }

    def url(fragment: str = "", **changes) -> str:
        params = {k: v for k, v in {**state, **changes}.items() if v}
        query = f"?{urlencode(params, safe=',')}" if params else ""
        return f"{base}{query}{'#' + fragment if fragment else ''}"

    def jump(position_rack_pk: int, short_label: str) -> str:
        params = {"highlight": short_label}
        if full:
            params["labels"] = "full"
        target = reverse("catalog:rack", args=[position_rack_pk])
        return f"{target}?{urlencode(params)}#{short_label}"

    for card in elevation.cards:
        if card.link is not None:
            card.open_url = url(card.short_label, link=card.link.link_id)
        if card.far is not None:
            card.far_url = jump(card.far.panel.rack_id, card.far.short_label)

    summary = None
    if link_param:
        number = _link_number(link_param)
        link = elevation.links.get(number) if number is not None else None
        if link is None:
            summary = {"missing": link_param}
        else:
            own_cards = elevation.cards_of(link)
            ends = []
            for card in own_cards:
                ends.append({"label": card.label, "url": jump(rack.pk, card.short_label)})
            if len(own_cards) == 1 and own_cards[0].far is not None:
                ends.append({"label": own_cards[0].far_label, "url": own_cards[0].far_url})
            # Show end A first, as the link list does.
            if own_cards and own_cards[0].position.endpoint_id != link.end_a_id:
                ends.reverse()
            summary = {
                "link": link,
                "ends": ends,
                "page_url": reverse("catalog:link", args=[link.link_id]),
            }

    first = highlighted[0] if highlighted else ""
    search_q = normalise(request.GET.get("search", ""))[:100]
    return render(
        request,
        "catalog/rack_elevation.html",
        {
            "search_q": search_q,
            "search_url": f"{reverse('catalog:search')}?{urlencode({'q': search_q})}"
            if search_q
            else "",
            "rack": rack,
            "planned_count": sum(
                1 for link in elevation.links.values() if link.status == Link.Status.PLANNED
            ),
            "elevation": elevation,
            "full": full,
            "every_u": every_u,
            "highlighted": highlighted,
            "missing": missing,
            "first_highlight": first,
            "summary": summary,
            "urls": {
                "short": url(first, labels=""),
                "full": url(first, labels="full"),
                "condense": url(first, empty=""),
                "every_u": url(first, empty="all"),
                "clear": base,
                "close_link": url(first, link=""),
            },
        },
    )


@never_cache
@require_safe
def panel(request, pk):
    panel = get_object_or_404(Panel.objects.select_related("rack__room__site", "template"), pk=pk)
    page = panel_page(panel)
    rack_url = reverse("catalog:rack", args=[panel.rack_id])
    panel_url = reverse("catalog:panel", args=[panel.pk])
    wanted = request.GET.get("port", "").strip().upper()

    def jump(rack_pk: int, short_label: str) -> str:
        target = reverse("catalog:rack", args=[rack_pk])
        return f"{target}?{urlencode({'highlight': short_label})}#{short_label}"

    for block in page.blocks:
        if block.link is not None:
            block.open_url = reverse("catalog:link", args=[block.link.link_id])
            block.trace_url = trace_url(block.label)
        if block.far is not None:
            block.far_url = jump(block.far.panel.rack_id, block.far.short_label)
        for cell in block.ports:
            cell.url = f"{panel_url}?{urlencode({'port': cell.short_label})}#{cell.short_label}"
            cell.selected = cell.short_label == wanted
            if cell.far_position is not None:
                far_panel = reverse("catalog:panel", args=[cell.far_position.panel_id])
                cell.far_url = (
                    f"{far_panel}?{urlencode({'port': cell.far_short_label})}"
                    f"#{cell.far_short_label}"
                )

    selected = page.cell(wanted) if wanted else None
    selected_block = next(
        (b for b in page.blocks if selected is not None and selected in b.ports), None
    )
    selected_trace = ""
    if selected is not None and selected_block is not None and selected_block.link is not None:
        selected_trace = trace_url(f"{selected_block.label}-{selected.number}")
    shorts = [block.short_label for block in page.blocks]
    elevation_url = f"{rack_url}?{urlencode({'highlight': ','.join(shorts)}, safe=',')}"
    if shorts:
        elevation_url += f"#{shorts[0]}"
    return render(
        request,
        "catalog/panel.html",
        {
            "panel": panel,
            "page": page,
            "rack": panel.rack,
            "rack_url": rack_url,
            "elevation_url": elevation_url,
            "wanted": wanted,
            "selected": selected,
            "selected_block": selected_block,
            "clear_url": panel_url,
            "selected_trace_url": selected_trace,
        },
    )


LINK_ID = re.compile(r"^L(\d+)$", re.IGNORECASE)


def _rack_jump(rack_pk: int, short_label: str) -> str:
    target = reverse("catalog:rack", args=[rack_pk])
    return f"{target}?{urlencode({'highlight': short_label})}#{short_label}"


def trace_url(label: str) -> str:
    return f"{reverse('catalog:trace')}?{urlencode({'from': label})}"


@never_cache
@require_safe
def link(request, link_id):
    match = LINK_ID.match(link_id)
    if not match:
        raise Http404("Not a link ID")
    link = get_object_or_404(Link, number=int(match[1]))
    page = link_page(link)
    ends = [
        {
            "end": end,
            "elevation_url": _rack_jump(end.rack.pk, end.short_label),
            "panel_url": reverse("catalog:panel", args=[end.position.panel_id]),
        }
        for end in page.ends
    ]
    return render(
        request,
        "catalog/link.html",
        {
            "link": link,
            "page": page,
            "ends": ends,
            "trace_url": trace_url(page.end_a.label) if page.end_a else "",
        },
    )


@never_cache
@require_safe
def trace_page(request):
    wanted = request.GET.get("from", "").strip()
    result, error, matched = None, "", ""
    matches: list[dict] = []
    match_count = 0
    if wanted:
        try:
            result = trace(wanted)
        except NotFullLabel:
            # S08: a partial label is traced when it names exactly one position (or port).
            found, match_count = resolve(wanted)
            if match_count == 1:
                matched = found[0]
                result = trace(matched)
            elif match_count == 0:
                error = f"No trunk position or port matches {normalise(wanted)}"
            else:
                matches = [{"label": label, "url": trace_url(label)} for label in found]
        except TraceError as problem:
            error = str(problem)
    return render(
        request,
        "catalog/trace.html",
        {
            "wanted": wanted.upper(),
            "result": result,
            "error": error,
            "matched": matched,
            "matches": matches,
            "match_count": match_count,
        },
    )


def _rack_jump_search(rack_pk: int, shorts: list[str], q: str) -> str:
    target = reverse("catalog:rack", args=[rack_pk])
    query = urlencode({"highlight": ",".join(shorts), "search": q}, safe=",")
    return f"{target}?{query}#{shorts[0]}" if shorts else f"{target}?{urlencode({'search': q})}"


@never_cache
@require_safe
def search_page(request):
    q = normalise(request.GET.get("q", ""))[:100]
    kind = request.GET.get("type", "")
    kind = kind if kind in TYPES else ""
    media = request.GET.get("media", "")
    media = media if media in ("fiber", "copper") else ""
    results, hint = None, ""
    if not q:
        hint = "Type a label, link ID or cable ID, for example P03-IT07, L0298 or FPP41-01."
    elif len(q) < MIN_LENGTH:
        hint = f"Type at least {MIN_LENGTH} characters."
    else:
        results = search(q, media, (kind,) if kind else TYPES)
        for row in results.groups.get("racks", []):
            row.urls["open"] = _rack_jump_search(row.obj.pk, row.matched_positions, q)
        for row in results.groups.get("panels", []):
            row.urls["open"] = reverse("catalog:panel", args=[row.obj.pk])
        for row in results.groups.get("positions", []):
            short = row.label.split("-", 3)[3]
            row.urls["open"] = _rack_jump_search(row.obj.panel.rack_id, [short], q)
            if row.far is not None:
                row.urls["far"] = _rack_jump(row.far.panel.rack_id, row.far_label.split("-", 3)[3])
            if row.link_id:
                row.urls["link"] = reverse("catalog:link", args=[row.link_id])
        for row in results.groups.get("links", []):
            row.urls["open"] = reverse("catalog:link", args=[row.label])
        for row in results.groups.get("ports", []):
            short = row.label.split("-", 3)[3]
            target = reverse("catalog:panel", args=[row.obj.position.panel_id])
            row.urls["open"] = f"{target}?{urlencode({'port': short})}#{short}"
        closest = []
        for kind_name, label, obj in results.closest:
            if kind_name == "rack":
                url = reverse("catalog:rack", args=[obj.pk])
            elif kind_name == "panel":
                url = reverse("catalog:panel", args=[obj.pk])
            else:
                url = _rack_jump(obj.panel.rack_id, label.split("-", 3)[3])
            closest.append({"kind": kind_name, "label": label, "url": url})
        results.closest_links = closest

    def url(**changes) -> str:
        params = {"q": q, "type": kind, "media": media, **changes}
        return f"{reverse('catalog:search')}?{urlencode({k: v for k, v in params.items() if v})}"

    tabs = []
    if results is not None:
        tabs.append({"type": "", "label": "All", "count": results.total, "url": url(type="")})
        for name in TYPES:
            tabs.append(
                {
                    "type": name,
                    "label": name.capitalize(),
                    "count": results.counts[name],
                    "url": url(type=name),
                }
            )
    media_options = [
        {"value": value, "label": label, "url": url(media=value)}
        for value, label in (("", "All"), ("fiber", "Fiber"), ("copper", "Copper"))
    ]
    return render(
        request,
        "catalog/search.html",
        {
            "search_query": q,
            "kind": kind,
            "media": media,
            "results": results,
            "hint": hint,
            "tabs": tabs,
            "media_options": media_options,
            "limit": LIMIT,
        },
    )


@never_cache
@require_safe
def search_suggest(request):
    """Up to 10 position and port labels for the trace "From" field (S08)."""
    return JsonResponse({"labels": position_or_port_labels(request.GET.get("q", ""))})


# ---------------------------------------------------------------- S05: site overview and pod view


@never_cache
@require_safe
def site(request, code):
    code = code.upper()
    site = configured_site() if code == settings.CATALOG_SITE else None
    site = site or get_object_or_404(Site, code=code)
    figures, _ = site_figures(site)
    recent = Change.objects.select_related("user").order_by("-created_at", "-id")[:5]
    return render(
        request,
        "catalog/site.html",
        {"site": site, "figures": figures, "recent_changes": recent},
    )


@never_cache
@admin_required
@require_http_methods(["POST"])
def site_build(request, code):
    """Build the configured site from the standard templates (S20), with a reason."""
    code = code.upper()
    if code != settings.CATALOG_SITE:
        raise Http404("Only the configured site can be built here.")
    reason = request.POST.get("reason", "").strip()
    try:
        counts = catalog_services.build_site(code, reason=reason, user=request.user)
    except catalog_services.SiteExists:
        messages.info(request, f"{code} already exists. Nothing was changed.")
        return redirect("catalog:site", code=code)
    except catalog_services.MissingChangeReason as error:
        return not_built_page(request, status=400, reason=reason, error=str(error))
    panels = counts["fiber_panels"] + counts["copper_panels"]
    positions = counts["fiber_positions"] + counts["copper_positions"]
    ports = counts["fiber_ports"] + counts["copper_ports"]
    messages.info(
        request,
        format_html(
            "Built {}: {} racks, {} panels ({} fiber, {} copper), {} positions, {} ports. "
            'Next: import the link list on <a href="{}">Import</a>.',
            code,
            counts["racks"],
            panels,
            counts["fiber_panels"],
            counts["copper_panels"],
            f"{positions:,}",
            f"{ports:,}",
            reverse("imports:upload"),
        ),
        extra_tags="html",
    )
    return redirect("catalog:site", code=code)


def _role_key(figures) -> int:
    return ROLE_ORDER.get(figures.rack.role, 9)


ROOM_SORTS = {
    "rack": lambda f: (f.rack.code,),
    "role": lambda f: (_role_key(f), f.rack.code),
    "fiber": lambda f: (f.fiber.ratio, _role_key(f), f.rack.code),
    "copper": lambda f: (f.copper.ratio, _role_key(f), f.rack.code),
}


@never_cache
@require_safe
def room(request, pk):
    room = get_object_or_404(Room.objects.select_related("site"), pk=pk)
    view = "list" if request.GET.get("view") == "list" else "minis"
    sort = request.GET.get("sort", "")
    sort = sort if sort in ROOM_SORTS else ""
    figures, _ = site_figures(room.site, last_rack_id=request.session.get("last_rack"))
    room_figures = figures.room(room.pk)
    racks = list(room_figures.racks)
    if sort:
        racks.sort(key=ROOM_SORTS[sort])
    groups = link_groups(room, room.site)
    base = reverse("catalog:room", args=[room.pk])

    def url(**changes) -> str:
        params = {"view": "list" if view == "list" else "", "sort": sort, **changes}
        query = urlencode({k: v for k, v in params.items() if v})
        return f"{base}?{query}" if query else base

    return render(
        request,
        "catalog/room.html",
        {
            "room": room,
            "figures": room_figures,
            "racks": racks,
            "groups": groups,
            "group_totals": {
                "fiber": sum(g.fiber for g in groups),
                "copper": sum(g.copper for g in groups),
                "total": sum(g.total for g in groups),
            },
            "view": view,
            "sort": sort,
            "urls": {
                "minis": url(view=""),
                "list": url(view="list"),
                "sort": {key: url(view="list", sort=key) for key in ROOM_SORTS},
            },
        },
    )


# ---------------------------------------------------------------- S09: utilisation report

MEDIA_FILTERS = ("fiber", "copper")


def _scope_id(request, name: str) -> int | None:
    value = request.GET.get(name, "").strip()
    if not value:
        return None
    if not value.isdigit():
        raise Http404(f"No such {name}.")
    return int(value)


def _utilisation_report(request):
    """The report for the scope and media filter in the query string (S09 A1)."""
    site = configured_site()
    room = rack = panel = None
    panel_id, rack_id, room_id = (_scope_id(request, n) for n in ("panel", "rack", "room"))
    if panel_id is not None:
        panel = get_object_or_404(
            Panel.objects.select_related("rack__room"), pk=panel_id, rack__room__site=site
        )
    elif rack_id is not None:
        rack = get_object_or_404(Rack.objects.select_related("room"), pk=rack_id, room__site=site)
    elif room_id is not None:
        room = get_object_or_404(Room, pk=room_id, site=site)
    media = request.GET.get("media", "")
    media = media if media in MEDIA_FILTERS else None
    return report(site, room=room, rack=rack, panel=panel, media=media)


def _utilisation_query(scope: dict, media: str | None) -> str:
    params = {**scope, "media": media or ""}
    query = urlencode({k: v for k, v in params.items() if v})
    return f"?{query}" if query else ""


@never_cache
@require_safe
def utilisation(request):
    result = _utilisation_report(request)
    base = reverse("catalog:utilisation")
    media = result.media

    # Scope of each level above the current one, for crumbs and the scope control.
    panel = result.panel
    rack = result.rack or (panel.rack if panel else None)
    room = result.room or (rack.room if rack else None)
    scopes = {"site": {}}
    if room is not None:
        scopes["room"] = {"room": room.pk}
    if rack is not None:
        scopes["rack"] = {"rack": rack.pk}
    if panel is not None:
        scopes["panel"] = {"panel": panel.pk}
    names = {
        "site": "Utilisation",
        "room": room.code if room else "",
        "rack": rack.code if rack else "",
        "panel": result.total.code if panel else "",
    }
    current = LEVELS.index(result.level)
    levels = []
    for i, level in enumerate(LEVELS):
        levels.append(
            {
                "name": level.capitalize(),
                "crumb": names[level],
                "url": f"{base}{_utilisation_query(scopes[level], media)}" if i <= current else "",
                "current": i == current,
            }
        )

    scope = scopes[result.level]
    child = result.child
    for row in result.rows:
        if child == "position":
            row.url = reverse("catalog:link", args=[row.link_id]) if row.in_use else ""
        else:
            row.url = f"{base}{_utilisation_query({child: row.pk}, media)}"
    for spare in result.spare:
        target = reverse("catalog:rack", args=[spare.rack_pk])
        spare.url = f"{target}?{urlencode({'highlight': spare.short_label})}#{spare.short_label}"
    return render(
        request,
        "catalog/utilisation.html",
        {
            "report": result,
            "levels": levels,
            "crumbs": levels[: current + 1],
            "site_url": reverse("catalog:site", args=[result.site.code]),
            "media_urls": [
                (label, value, f"{base}{_utilisation_query(scope, value)}")
                for label, value in (("All", None), ("Fiber", "fiber"), ("Copper", "copper"))
            ],
            "export_csv": reverse("catalog:utilisation_csv") + _utilisation_query(scope, media),
            "export_xlsx": reverse("catalog:utilisation_xlsx") + _utilisation_query(scope, media),
            "spare_counts": [(m, result.spare_count(m)) for m in result.medias],
            "cards": _utilisation_cards(result),
            "show_fiber": result.media != "copper",
            "show_copper": result.media != "fiber",
            "table_help": TABLE_HELP.get(child, ""),
        },
    )


TABLE_HELP = {
    "room": "Select a room to see its racks.",
    "rack": "Select a rack to see its panels.",
    "panel": "Select a panel to see its positions.",
    "position": "Select a link ID to open the link.",
}


def _utilisation_cards(result) -> list[dict]:
    cards = []
    for media in result.medias:
        use = result.total.use(media)
        name = "Fiber" if media == "fiber" else "Copper"
        if use.total:
            value = f"{floor_percent(use)}%"
            sub = f"{use.used:,} used · {use.spare:,} spare"
        else:
            value, sub = "—", f"No {media} positions here"
        cards.append(
            {
                "key": media,
                "css": f"stat-{media}",
                "label": f"{name} positions",
                "value": value,
                "sub": sub,
                "none": bool(use.total) and not use.spare,
            }
        )
    for key, label in (("faulty", "Faulty ports"), ("reserved", "Reserved ports")):
        value = getattr(result.total.ports, key)
        cards.append(
            {
                "key": key,
                "css": "",
                "label": label,
                "value": f"{value:,}",
                "sub": "set by administrators",
            }
        )
    return cards


def _export_name(result, extension: str) -> str:
    today = timezone.localdate().isoformat()
    media = result.media or "all"
    return f"{result.site.code}-utilisation-{result.scope_code}-{media}-{today}.{extension}"


def _attachment(content, content_type: str, name: str) -> HttpResponse:
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


@never_cache
@require_safe
def utilisation_csv(request):
    """The report table as CSV, UTF-8 with a byte-order mark so Excel keeps the labels (A4)."""
    result = _utilisation_report(request)
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\r\n").writerows(result.export_rows())
    return _attachment(
        "\ufeff" + buffer.getvalue(), "text/csv; charset=utf-8", _export_name(result, "csv")
    )


@never_cache
@require_safe
def utilisation_xlsx(request):
    """The report table and the spare positions as an Excel workbook (A3, A4)."""
    result = _utilisation_report(request)
    data = xlsx.workbook(
        [("Utilisation", result.export_rows()), ("Spare positions", result.export_spare())]
    )
    return _attachment(data, xlsx.CONTENT_TYPE, _export_name(result, "xlsx"))


# ---------------------------------------------------------------- S10: phone rack and position


def _phone_rack_or_404(pk: int) -> Rack:
    return get_object_or_404(Rack.objects.select_related("room__site", "template"), pk=pk)


def _public_rack_or_404(key: str) -> Rack:
    """The rack for a public QR key (S18); any unknown or malformed key is the same 404."""
    return get_object_or_404(Rack.objects.select_related("room__site", "template"), qr_key=key)


def _phone_urls(rack: Rack, public: bool):
    """(rack page URL, position URL maker) for the signed-in /r/ or the public /q/ address."""
    if public:
        home = reverse("catalog:public_rack", args=[rack.qr_key])

        def position_url(short: str) -> str:
            return reverse("catalog:public_position", args=[rack.qr_key, short])

    else:
        home = reverse("catalog:phone_rack", args=[rack.pk])

        def position_url(short: str) -> str:
            return reverse("catalog:phone_position", args=[rack.pk, short])

    return home, position_url


def _public_headers(response):
    """Public QR pages are not for search engines and don't leak their address (S18)."""
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = "no-referrer"
    return response


def _render_phone_rack(request, rack: Rack, *, public: bool):
    media = request.GET.get("media", "")
    media = media if media in MEDIA_FILTERS else ""
    open_code = request.GET.get("open", "").strip().upper()
    page = rack_page(rack, media=media, open_code=open_code)
    base, position_url = _phone_urls(rack, public)
    for panel in page.panels:
        for card in panel.cards:
            card.open_url = position_url(card.short_label)

    def url(**changes) -> str:
        params = {"media": media, "open": open_code, **changes}
        query = urlencode({k: v for k, v in params.items() if v})
        return f"{base}?{query}" if query else base

    return render(
        request,
        "catalog/phone_rack.html",
        {
            "rack": rack,
            "page": page,
            "media_urls": [
                (label, value, url(media=value))
                for label, value in (("All", ""), ("Fiber", "fiber"), ("Copper", "copper"))
            ],
            "jump_options": [(p.code, f"U{p.u} · {p.code}") for p in page.panels],
            "open_code": open_code,
            "elevation_url": reverse("catalog:rack", args=[rack.pk]),
            "room_url": reverse("catalog:room", args=[rack.room_id]),
        },
    )


def _render_phone_position(request, rack: Rack, position: str, *, public: bool):
    parsed = parse_position(position)
    if parsed is None:
        raise Http404("No such position.")
    media, u, number = parsed
    panel = get_object_or_404(
        Panel.objects.select_related("rack__room__site", "template"),
        rack=rack,
        media=media,
        u_position=u,
    )
    page = panel_page(panel)
    block = next((b for b in page.blocks if b.position.number == number), None)
    if block is None:
        raise Http404("No such position.")
    rack_url, _ = _phone_urls(rack, public)
    if block.link is not None:
        block.open_url = reverse("catalog:link", args=[block.link.link_id])
        block.trace_url = trace_url(block.label)
    if block.far is not None:
        far_panel = block.far.panel
        far_code = f"{'FPP' if far_panel.media == 'fiber' else 'CPP'}{far_panel.u_position:02d}"
        # The far end's rack is another rack: its signed-in page (S18 A3).
        block.far_url = (
            reverse("catalog:phone_rack", args=[far_panel.rack_id])
            + f"?{urlencode({'open': far_code})}#{far_code}"
        )
    return render(
        request,
        "catalog/phone_position.html",
        {
            "rack": rack,
            "panel": page,
            "pos": block,  # not "block": inside {% block %} that name is the template block
            "port_notes": [cell for cell in block.ports if cell.port.note],  # S18 v2
            "media_text": f"{MEDIA_NAME[media]} · {page.trunk_tag}",
            "rack_url": f"{rack_url}?{urlencode({'open': page.code})}#{page.code}",
            "rack_home": rack_url,
        },
    )


@never_cache
@require_safe
def phone_rack(request, pk):
    """The rack's phone page for signed-in users (FR-10; WF-16)."""
    return _render_phone_rack(request, _phone_rack_or_404(pk), public=False)


@never_cache
@require_safe
def phone_position(request, pk, position):
    """One position on a phone: far end, link and ports (FR-10; WF-16 note 4)."""
    return _render_phone_position(request, _phone_rack_or_404(pk), position, public=False)


@login_not_required
@never_cache
@require_safe
def public_rack(request, key):
    """The page a rack's QR code opens, with or without sign-in, read-only (S18)."""
    return _public_headers(_render_phone_rack(request, _public_rack_or_404(key), public=True))


@login_not_required
@never_cache
@require_safe
def public_position(request, key, position):
    """A position of the scanned rack, with or without sign-in, read-only (S18)."""
    rack = _public_rack_or_404(key)
    return _public_headers(_render_phone_position(request, rack, position, public=True))


# ---------------------------------------------------------------- S10: rack QR label sheets


def _label_selection(request):
    site = configured_site()
    racks = labels_sheet.ordered_racks(site)
    rooms = labels_sheet.rooms_of(site)
    selection = labels_sheet.select(request.GET, site, racks, rooms)
    labels_sheet.add_codes(selection, request)
    return selection, racks, rooms


@never_cache
@require_safe
def qr_labels(request):
    """Print settings and preview for rack QR labels (FR-11; WF-17)."""
    selection, racks, rooms = _label_selection(request)
    racks_by_room = []
    for room in rooms:
        racks_by_room.append((room, [r for r in racks if r.room_id == room.pk]))
    query = request.GET.urlencode()
    return render(
        request,
        "catalog/qr_labels.html",
        {
            "selection": selection,
            "rooms": rooms,
            "racks_by_room": racks_by_room,
            "per_sheet": labels_sheet.LAYOUT.per_sheet,
            "slots": range(1, labels_sheet.LAYOUT.per_sheet + 1),
            "public_url_set": qr.public_url_set(),
            "public_base": qr.public_base(request),
            "pdf_url": reverse("catalog:qr_labels_pdf") + (f"?{query}" if query else ""),
            "site_url": reverse("catalog:site", args=[selection.site.code]),
        },
    )


@never_cache
@require_safe
def qr_labels_pdf(request):
    """The label sheets as an A4 PDF (FR-11; WF-17)."""
    selection, _, _ = _label_selection(request)
    if selection.errors:
        return HttpResponse(
            " ".join(selection.errors), status=400, content_type="text/plain; charset=utf-8"
        )
    today = timezone.localdate().isoformat()
    name = f"{selection.site.code}-rack-qr-labels-{selection.scope_code}-{today}.pdf"
    return _attachment(labels_sheet.pdf_bytes(selection), "application/pdf", name)


# ---------------------------------------------------------------- S16: cable labels


def _cable_selection(request):
    site = configured_site()
    racks = labels_sheet.ordered_racks(site)
    rooms = labels_sheet.rooms_of(site)
    return cable_labels.select(request.GET, site, racks, rooms), racks, rooms


@never_cache
@require_safe
def cable_label_sheet(request):
    """Print settings and preview for cable labels (FR-14; WF-17, Cable labels tab)."""
    selection, racks, rooms = _cable_selection(request)
    racks_by_room = [(room, [r for r in racks if r.room_id == room.pk]) for room in rooms]
    query = request.GET.urlencode()
    return render(
        request,
        "catalog/cable_labels.html",
        {
            "selection": selection,
            "rooms": rooms,
            "racks_by_room": racks_by_room,
            "slots": range(1, labels_sheet.CABLE_LAYOUT.per_sheet + 1),
            "pdf_url": reverse("catalog:cable_labels_pdf") + (f"?{query}" if query else ""),
            "site_url": reverse("catalog:site", args=[selection.site.code]),
        },
    )


@never_cache
@require_safe
def cable_label_pdf(request):
    """The cable labels as an A4 PDF of 3 × 8 labels (FR-14; S16 A2)."""
    selection, _, _ = _cable_selection(request)
    if selection.errors:
        return HttpResponse(
            " ".join(selection.errors), status=400, content_type="text/plain; charset=utf-8"
        )
    today = timezone.localdate().isoformat()
    name = cable_labels.file_name(selection, today)
    return _attachment(cable_labels.pdf_bytes(selection), "application/pdf", name)


# ---------------------------------------------------------------- S10 v2: QR code address


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def qr_address(request):
    """Administrators set the address printed in every rack QR code (S10 amendment v2)."""
    detected = qr.detected_base(request)
    error = ""
    value = request.POST.get("address", "") if request.method == "POST" else ""
    reason = request.POST.get("reason", "").strip() if request.method == "POST" else ""
    if request.method == "POST":
        if "use_detected" in request.POST:
            value = detected
        elif "clear" in request.POST:
            value = ""
        if not reason:
            error = "Give a reason for the change; it is kept in the change history."
        else:
            try:
                with change_reason(reason, user=request.user):
                    catalog_services.set_qr_address(value)
            except ValueError as exc:
                error = str(exc)
            else:
                address = catalog_services.normalise_qr_address(value)
                messages.success(
                    request,
                    f"QR code address set to {address}." if address else "QR code address cleared.",
                )
                return redirect("catalog:qr_address")
    current, source = qr.configured_base()
    return render(
        request,
        "catalog/qr_address.html",
        {
            "current": current or detected,
            "source": source or qr.SOURCE_PAGE,
            "stored": source == qr.SOURCE_SETTING,
            "detected": detected,
            "value": value if request.method == "POST" else (current if source else detected),
            "reason": reason,
            "error": error,
            "help": catalog_services.QR_ADDRESS_HELP,
            "labels_url": reverse("catalog:qr_labels"),
        },
        status=400 if error else 200,
    )
