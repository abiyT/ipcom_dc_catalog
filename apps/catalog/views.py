"""Read-only catalog pages: racks, rack elevation (S04), panel (S06), link and trace (S07)."""

from __future__ import annotations

import re
from urllib.parse import urlencode

from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from .elevation import rack_elevation, racks_by_room
from .link_view import link_page
from .models import Link, Panel, Rack, Room, Site
from .overview import ROLE_ORDER, link_groups, site_figures
from .panel_view import panel_page
from .search import LIMIT, MIN_LENGTH, TYPES, normalise, position_or_port_labels, resolve, search
from .trace import NotFullLabel, TraceError, trace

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
    site = get_object_or_404(Site, code=code.upper())
    figures, _ = site_figures(site)
    return render(request, "catalog/site.html", {"site": site, "figures": figures})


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
