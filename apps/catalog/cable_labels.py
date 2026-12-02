"""Cable labels (FR-14; WF-17, Cable labels tab; S16).

Two labels per link, one for each cable end, in link ID order (End A, then End B). Both carry the
link line the PRD prints on both cable ends, word for word, plus an "End A" or "End B" tag
(S16 A1). Links are chosen by typed link IDs, by rack, by room or for the whole site; active
links print, planned ones on request, decommissioned ones never (A3, A4). Labels are computed
from the links' current positions each time; nothing is stored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from django.db.models import Q

from apps.core import pdf

from . import labels
from .labels_sheet import CABLE_LAYOUT, PRINT, helvetica_width
from .models import Link, Media, Rack, Room, Site, TrunkPosition

SCOPES = ("links", "racks", "room", "site")
LINK_TOKEN = re.compile(r"L(\d{4,})", re.IGNORECASE)
SEPARATORS = re.compile(r"[\s,;]+")
MEDIA_NAME = {Media.FIBER: "Fiber", Media.COPPER: "Copper"}
MEDIA_PRINT = {Media.FIBER: "#C2410C", Media.COPPER: "#15803D"}
PLANNED_TICK = 'tick "Include planned links"'
NO_LINKS = "No links to label in this selection."


@dataclass(frozen=True)
class CableLabel:
    """One cable end's label."""

    link_id: str
    end: str  # "A" or "B"
    end_a: str
    end_b: str
    media: str
    trunk_type: str
    planned: bool

    @property
    def tag(self) -> str:
        return f"End {self.end}"

    @property
    def lines(self) -> tuple[str, str]:
        """The PRD link line on two lines: '<end A> /' and '<end B>'."""
        return f"{self.end_a} /", self.end_b

    @property
    def media_line(self) -> str:
        text = f"{MEDIA_NAME.get(self.media, self.media)} · {self.trunk_type}"
        return f"{text} · Planned" if self.planned else text


@dataclass
class Selection:
    site: Site
    scope: str = "room"
    room: Room | None = None
    rack_ids: list[int] = field(default_factory=list)
    racks: list[Rack] = field(default_factory=list)
    link_text: str = ""
    link_ids: list[str] = field(default_factory=list)
    planned: bool = False
    start: int = 1
    errors: list[str] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    labels: list[CableLabel] = field(default_factory=list)

    @property
    def where(self) -> str:
        if self.scope == "room" and self.room is not None:
            return f"{self.site.code}-{self.room.code}"
        if self.scope == "site":
            return self.site.code
        if self.scope == "racks":
            return self.racks[0].label if len(self.racks) == 1 else f"{len(self.racks)} racks"
        return self.link_ids[0] if len(self.link_ids) == 1 else "selected links"

    @property
    def title(self) -> str:
        links, count = len(self.links), len(self.labels)
        return (
            f"Cable labels · {self.where} · {links} link{'s' if links != 1 else ''}"
            f" · {count} label{'s' if count != 1 else ''}"
        )

    @property
    def scope_code(self) -> str:
        """For file names: L0298 or links, P03-IT07 or racks, P03, site."""
        if self.scope == "links":
            return self.link_ids[0] if len(self.link_ids) == 1 else "links"
        if self.scope == "racks":
            if len(self.racks) == 1:
                rack = self.racks[0]
                return f"{rack.room.code}-{rack.code}"
            return "racks"
        if self.scope == "room" and self.room is not None:
            return self.room.code
        return "site"

    @property
    def sheets(self) -> list[list[CableLabel | None]]:
        slots: list[CableLabel | None] = [None] * (self.start - 1) + list(self.labels)
        n = CABLE_LAYOUT.per_sheet
        sheets = []
        for i in range(0, len(slots), n):
            sheet = slots[i : i + n]
            sheets.append(sheet + [None] * (n - len(sheet)))
        return sheets


def _statuses(planned: bool) -> list[str]:
    return [Link.Status.ACTIVE, Link.Status.PLANNED] if planned else [Link.Status.ACTIVE]


def _ends_in(**lookups) -> Q:
    """Links with either end's trunk position matching `lookups` (TrunkPosition paths)."""
    a = Q(**{f"end_a__trunk_position__{k}": v for k, v in lookups.items()})
    b = Q(**{f"end_b__trunk_position__{k}": v for k, v in lookups.items()})
    return a | b


def select(params, site: Site, racks: list[Rack], rooms: list[Room]) -> Selection:
    """Read scope, links, racks, room, planned and start from the query string (WF-17)."""
    selection = Selection(site=site)
    scope = params.get("scope", "room")
    selection.scope = scope if scope in SCOPES else "room"
    planned = params.getlist("planned")
    selection.planned = (planned[-1] if planned else "") == "1"
    statuses = _statuses(selection.planned)

    links = Link.objects.none()
    if selection.scope == "links":
        links = _typed_links(params.get("links", ""), selection)
    elif selection.scope == "racks":
        ids = {int(v) for v in params.getlist("rack") if v.isdigit()}
        selection.racks = [r for r in racks if r.pk in ids]
        selection.rack_ids = [r.pk for r in selection.racks]
        if not selection.racks:
            selection.errors.append("Select at least one rack.")
        else:
            links = Link.objects.filter(
                _ends_in(panel__rack_id__in=selection.rack_ids), status__in=statuses
            )
    elif selection.scope == "room":
        wanted = params.get("room", "")
        by_pk = {str(room.pk): room for room in rooms}
        selection.room = by_pk.get(wanted) or (rooms[0] if rooms and not wanted else None)
        if selection.room is None:
            selection.errors.append("Choose a room.")
        else:
            links = Link.objects.filter(
                _ends_in(panel__rack__room=selection.room), status__in=statuses
            )
    else:
        links = Link.objects.filter(_ends_in(panel__rack__room__site=site), status__in=statuses)

    start = params.get("start", "1").strip() or "1"
    if start.isdigit() and 1 <= int(start) <= CABLE_LAYOUT.per_sheet:
        selection.start = int(start)
    else:
        selection.errors.append(
            f"Start at a label position from 1 to {CABLE_LAYOUT.per_sheet} "
            "(left to right, top to bottom)."
        )

    if selection.errors:
        return selection
    selection.links = list(links.distinct().order_by("number"))
    if not selection.links:
        selection.errors.append(_no_links_message(selection))
        return selection
    selection.labels = make_labels(selection.links)
    return selection


def _typed_links(text: str, selection: Selection):
    selection.link_text = text
    tokens = [t for t in SEPARATORS.split(text.strip()) if t]
    if not tokens:
        selection.errors.append("Enter at least one link ID.")
        return Link.objects.none()
    numbers: list[int] = []
    for token in tokens:
        match = LINK_TOKEN.fullmatch(token)
        if not match:
            selection.errors.append(f"{token} is not a link ID (L followed by 4 digits).")
            continue
        number = int(match.group(1))
        if number not in numbers:
            numbers.append(number)
    numbers.sort()
    selection.link_ids = [labels.link_id(n) for n in numbers]
    found = {link.number: link for link in Link.objects.filter(number__in=numbers)}
    for number in numbers:
        link_id = labels.link_id(number)
        link = found.get(number)
        if link is None:
            selection.errors.append(f"Unknown link ID: {link_id}.")
        elif link.status == Link.Status.DECOMMISSIONED:
            selection.errors.append(
                f"{link_id} is decommissioned; its cable has no labels to print."
            )
        elif link.status == Link.Status.PLANNED and not selection.planned:
            selection.errors.append(f"{link_id} is planned; {PLANNED_TICK} to print it.")
    return Link.objects.filter(number__in=numbers)


def _no_links_message(selection: Selection) -> str:
    if selection.planned or selection.scope == "links":
        return NO_LINKS
    if selection.scope == "racks":
        where = _ends_in(panel__rack_id__in=selection.rack_ids)
    elif selection.scope == "room":
        where = _ends_in(panel__rack__room=selection.room)
    else:
        where = _ends_in(panel__rack__room__site=selection.site)
    planned = Link.objects.filter(where, status=Link.Status.PLANNED).distinct().count()
    if not planned:
        return NO_LINKS
    noun = "link" if planned == 1 else "links"
    return f'{NO_LINKS} Tick "Include planned links" to add the {planned} planned {noun}.'


def make_labels(links: list[Link]) -> list[CableLabel]:
    """Two labels per link, End A then End B, with labels from the current positions."""
    endpoint_ids = {link.end_a_id for link in links} | {link.end_b_id for link in links}
    names = {
        p.endpoint_id: labels.position_label(p)
        for p in TrunkPosition.objects.filter(endpoint_id__in=endpoint_ids).select_related(
            "panel__rack__room__site"
        )
    }
    out: list[CableLabel] = []
    for link in links:
        end_a = names.get(link.end_a_id, f"Endpoint {link.end_a_id}")
        end_b = names.get(link.end_b_id, f"Endpoint {link.end_b_id}")
        for end in ("A", "B"):
            out.append(
                CableLabel(
                    link_id=link.link_id,
                    end=end,
                    end_a=end_a,
                    end_b=end_b,
                    media=link.media,
                    trunk_type=link.trunk_type,
                    planned=link.status == Link.Status.PLANNED,
                )
            )
    return out


# ---------------------------------------------------------------- PDF

ID_SIZE = 12.0
TAG_SIZE = 8.0
LINE_SIZE = 10.0
LINE_MINIMUM = 7.0
MEDIA_SIZE = 8.0


def line_size(text: str, width: float) -> float:
    """Courier-Bold size for an end-label line: 10 pt, smaller only if it must, never below 7."""
    size = LINE_SIZE
    while size > LINE_MINIMUM and pdf.text_width(text, "Courier-Bold", size) > width:
        size -= 0.5
    return size


def text_area(box) -> tuple[float, float]:
    """(left, width) of the text inside a label box."""
    x, _, w, _ = box
    pad = CABLE_LAYOUT.padding_mm * pdf.MM
    return x + pad, w - 2 * pad


def draw_label(page: pdf.Page, label: CableLabel, box) -> None:
    x, y, w, h = box
    left, width = text_area(box)

    # Cut guide.
    page.stroke_color(PRINT["rule"])
    page.line_width(0.5)
    page.rect(x, y, w, h, fill=False)

    one, two = label.lines
    size = min(line_size(one, width), line_size(two, width))
    # Baselines from the top of a block centred in the label: ID, two end lines, media.
    steps = (ID_SIZE + 4, size + 3, MEDIA_SIZE + 6)
    block = ID_SIZE * 0.72 + sum(steps)
    top = y + h / 2 + block / 2
    id_y = top - ID_SIZE * 0.72

    page.fill_color(PRINT["ink"])
    page.text(left, id_y, label.link_id, font="Helvetica-Bold", size=ID_SIZE)

    # "End A" / "End B" tag: boxed, at the right of the ID line.
    tag_w = helvetica_width(label.tag, TAG_SIZE, bold=True) + 6
    tag_h = TAG_SIZE + 4
    tag_x = left + width - tag_w
    page.stroke_color(PRINT["ink"])
    page.line_width(0.75)
    page.rect(tag_x, id_y - 2.5, tag_w, tag_h, fill=False)
    page.text(tag_x + 3, id_y, label.tag, font="Helvetica-Bold", size=TAG_SIZE)

    line_y = id_y - steps[0]
    page.text(left, line_y, one, font="Courier-Bold", size=size)
    line_y -= steps[1]
    page.text(left, line_y, two, font="Courier-Bold", size=size)
    line_y -= steps[2]
    page.fill_color(MEDIA_PRINT.get(label.media, PRINT["ink"]))
    page.text(left, line_y, label.media_line, font="Helvetica-Bold", size=MEDIA_SIZE)


def pdf_bytes(selection: Selection) -> bytes:
    document = pdf.Document(title=selection.title)
    for sheet in selection.sheets:
        page = document.page(CABLE_LAYOUT.page)
        for slot, label in enumerate(sheet):
            if label is not None:
                draw_label(page, label, CABLE_LAYOUT.box(slot))
    return document.bytes()


def file_name(selection: Selection, today: str) -> str:
    return f"{selection.site.code}-cable-labels-{selection.scope_code}-{today}.pdf"
