"""Read-only catalog pages: racks index and rack elevation (S04)."""

from __future__ import annotations

from urllib.parse import urlencode

from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from .elevation import rack_elevation, racks_by_room
from .models import Rack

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
