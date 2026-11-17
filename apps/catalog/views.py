"""Read-only catalog pages: racks index and rack elevation (S04)."""

from __future__ import annotations

from urllib.parse import urlencode

from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from .elevation import rack_elevation, racks_by_room
from .models import Panel, Rack
from .panel_view import panel_page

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
            summary = {"link": link, "ends": ends}

    first = highlighted[0] if highlighted else ""
    return render(
        request,
        "catalog/rack_elevation.html",
        {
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
            block.open_url = (
                f"{rack_url}?{urlencode({'link': block.link.link_id})}#{block.short_label}"
            )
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
            "selected_block": next(
                (b for b in page.blocks if selected is not None and selected in b.ports), None
            ),
            "clear_url": panel_url,
        },
    )
