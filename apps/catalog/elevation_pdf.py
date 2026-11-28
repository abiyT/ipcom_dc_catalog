"""Rack elevation as a PDF in the Print theme (FR-12, WF-18 "Rack elevation · drawing").

One A4 page per rack: the front view to U scale with every U from the top, each panel with its
code and media written, and its trunk positions as boxes showing the position, the link ID and
the full far-end label. Spare positions are dashed and say "Spare"; planned links say
"Planned". Fiber and copper are told apart by the written media as well as the outline colour,
so the page reads the same in black and white (design: never colour alone).
"""

from __future__ import annotations

from dataclasses import dataclass

from django.utils import timezone

from apps.core.pdf import A4, Document, Page, text_width

from .models import Link, Panel, Rack, Room, TrunkPosition

INK = "#111827"
RULE = "#9CA3AF"
FIBER = "#C2410C"
COPPER = "#15803D"
PAPER_TINT = "#F3F4F6"
MEDIA_TEXT = {"fiber": "Fiber", "copper": "Copper"}
MEDIA_COLOR = {"fiber": FIBER, "copper": COPPER}
ROLE_ORDER = {"network": 0, "it": 1, "cross_connect": 2}

MARGIN = 36
HEADER = 64
FOOTER = 44
U_COLUMN = 28
PANEL_COLUMN = 58


@dataclass
class Box:
    position: TrunkPosition
    link: Link | None
    far: str


def _load(racks: list[Rack]):
    """Positions of the racks and the live link with its far-end label for each (4 queries)."""
    positions = list(
        TrunkPosition.objects.filter(panel__rack__in=racks)
        .select_related("panel__rack__room__site")
        .order_by("panel__rack_id", "-panel__u_position", "number")
    )
    endpoint_ids = [p.endpoint_id for p in positions]
    links = list(
        Link.objects.filter(status__in=Link.LIVE_STATUSES).filter(end_a__in=endpoint_ids)
    ) + list(Link.objects.filter(status__in=Link.LIVE_STATUSES).filter(end_b__in=endpoint_ids))
    by_end: dict[int, Link] = {}
    far_ids = set()
    for link in links:
        by_end[link.end_a_id] = link
        by_end[link.end_b_id] = link
        far_ids.update({link.end_a_id, link.end_b_id})
    labels = {p.endpoint_id: p.label for p in positions}
    missing = far_ids - set(labels)
    if missing:
        for p in TrunkPosition.objects.filter(endpoint_id__in=missing).select_related(
            "panel__rack__room__site"
        ):
            labels[p.endpoint_id] = p.label
    per_rack: dict[int, dict[int, tuple[Panel, list[Box]]]] = {}
    for p in positions:
        link = by_end.get(p.endpoint_id)
        far = ""
        if link is not None:
            other = link.end_b_id if link.end_a_id == p.endpoint_id else link.end_a_id
            far = labels.get(other, "")
        panels = per_rack.setdefault(p.panel.rack_id, {})
        panels.setdefault(p.panel.u_position, (p.panel, []))[1].append(Box(p, link, far))
    return per_rack


def _fit(text: str, font: str, size: float, width: float) -> float:
    """The font size (at most `size`) at which `text` fits `width`."""
    needed = text_width(text, font, size)
    return size if needed <= width else max(4.0, size * width / needed)


def _draw_rack(page: Page, rack: Rack, panels: dict, generated: str) -> None:
    width, height = A4
    page.fill_color(INK)
    page.text(MARGIN, height - MARGIN - 14, rack.label, font="Helvetica-Bold", size=16)
    room = rack.room
    page.text(
        MARGIN,
        height - MARGIN - 32,
        f"{rack.get_role_display()} rack · {room.site.code}-{room.code} · {rack.height_u}U · "
        "front view",
        size=10,
    )

    top = height - MARGIN - HEADER
    bottom = MARGIN + FOOTER
    u_height = (top - bottom) / rack.height_u
    left = MARGIN
    frame_w = width - 2 * MARGIN
    boxes_left = left + U_COLUMN + PANEL_COLUMN
    boxes_w = frame_w - U_COLUMN - PANEL_COLUMN

    page.stroke_color(INK)
    page.line_width(1)
    page.rect(left, bottom, frame_w, top - bottom, fill=False)
    page.line_width(0.4)
    for u in range(rack.height_u, 0, -1):
        y = bottom + (u - 1) * u_height
        page.stroke_color(RULE)
        page.line(left, y, left + frame_w, y)
        page.fill_color(INK)
        page.text(left + 3, y + u_height / 2 - 2.5, f"U{u}", font="Courier", size=6.5)
        if u not in panels:
            continue
        panel, boxes = panels[u]
        color = MEDIA_COLOR.get(panel.media, INK)
        page.fill_color(INK)
        page.text(
            left + U_COLUMN, y + u_height / 2 + 0.5, panel.code, font="Helvetica-Bold", size=7
        )
        page.fill_color(color)
        page.text(left + U_COLUMN, y + u_height / 2 - 6, MEDIA_TEXT.get(panel.media, ""), size=5.5)
        count = max(4, len(boxes))
        box_w = boxes_w / count
        for box in boxes:
            x = boxes_left + (box.position.number - 1) * box_w + 1.5
            w = box_w - 3
            bx_y = y + 1.2
            bx_h = u_height - 2.4
            page.line_width(0.8)
            if box.link is None:
                page.stroke_color(RULE)
                page.dash(2, 1.5)
                page.rect(x, bx_y, w, bx_h, fill=False)
                page.dash()
                lines = (f"{box.position.number:02d} · Spare", "")
            else:
                page.stroke_color(color)
                page.rect(x, bx_y, w, bx_h, fill=False)
                state = " · Planned" if box.link.status == Link.Status.PLANNED else ""
                lines = (f"{box.position.number:02d} · {box.link.link_id}{state}", box.far)
            page.fill_color(INK)
            first, second = lines
            page.text(x + 2.5, bx_y + bx_h - 5.6, first, font="Helvetica-Bold", size=5.6)
            if second:
                size = _fit(second, "Helvetica", 5.4, w - 5)
                page.text(x + 2.5, bx_y + 1.9, second, size=size)

    # Legend and footer, in words.
    page.fill_color(INK)
    legend_y = MARGIN + 22
    page.stroke_color(FIBER)
    page.line_width(0.8)
    page.rect(MARGIN, legend_y, 14, 8, fill=False)
    page.text(MARGIN + 18, legend_y + 1.5, "Fiber (MPO-24)", size=7)
    page.stroke_color(COPPER)
    page.rect(MARGIN + 90, legend_y, 14, 8, fill=False)
    page.text(MARGIN + 108, legend_y + 1.5, "Copper (UTP-6)", size=7)
    page.stroke_color(RULE)
    page.dash(2, 1.5)
    page.rect(MARGIN + 180, legend_y, 14, 8, fill=False)
    page.dash()
    page.text(MARGIN + 198, legend_y + 1.5, "Spare", size=7)
    page.text(MARGIN + 240, legend_y + 1.5, 'Planned links are marked "Planned".', size=7)
    page.text(
        MARGIN,
        MARGIN + 6,
        f"DC Catalog · {rack.label} · generated {generated} · far ends in full labels",
        size=6.5,
    )


def elevation_pdf(racks: list[Rack], title: str) -> bytes:
    """One A4 page per rack, in the order given."""
    racks = list(racks)
    data = _load(racks)
    generated = timezone.localtime().strftime("%Y-%m-%d %H:%M")
    document = Document(title=title)
    for rack in racks:
        _draw_rack(document.page(), rack, data.get(rack.pk, {}), generated)
    return document.bytes()


def room_racks(room: Room) -> list[Rack]:
    """A room's racks: network first, then IT, then cross-connect, each by code."""
    racks = Rack.objects.filter(room=room).select_related("room__site")
    return sorted(racks, key=lambda r: (ROLE_ORDER.get(r.role, 9), r.code))
