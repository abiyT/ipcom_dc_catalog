"""Rack QR label sheets (FR-11; WF-17).

One label per rack: its QR code (the phone page by permanent ID), the logo slot, the full rack
label, role and room, and its panels. Labels print by room, for the whole site or for selected
racks, on A4 sheets of 2 × 6 labels (placeholder stock, S10 A5: change LAYOUT only).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db.models import Count

from apps.core import pdf

from . import qr
from .elevation import ROLE_NAME, ROLE_ORDER
from .models import Media, Panel, Rack, Room, Site

SCOPES = ("room", "site", "selected")
PRINT = {"paper": "#FFFFFF", "ink": "#111827", "brand": "#293896", "rule": "#9CA3AF"}


@dataclass(frozen=True)
class Layout:
    """Label stock in millimetres. A4 2 × 6 is a placeholder until the stock is chosen.

    Labels fill the page inside `margin_mm` unless the stock gives its own label size, left and
    top margins and the gaps between labels (S16: the cable label stock).
    """

    page: tuple[float, float] = pdf.A4
    columns: int = 2
    rows: int = 6
    margin_mm: float = 10
    padding_mm: float = 4
    qr_mm: float = 36
    label_mm: tuple[float, float] | None = None
    left_mm: float | None = None
    top_mm: float | None = None
    gap_mm: tuple[float, float] = (0, 0)

    @property
    def per_sheet(self) -> int:
        return self.columns * self.rows

    @property
    def label_size(self) -> tuple[float, float]:
        if self.label_mm is not None:
            return self.label_mm[0] * pdf.MM, self.label_mm[1] * pdf.MM
        width, height = self.page
        margin = self.margin_mm * pdf.MM
        return (width - 2 * margin) / self.columns, (height - 2 * margin) / self.rows

    def box(self, slot: int) -> tuple[float, float, float, float]:
        """(x, y, w, h) of label slot 0…per_sheet-1, left to right, top to bottom."""
        w, h = self.label_size
        left = (self.margin_mm if self.left_mm is None else self.left_mm) * pdf.MM
        top = (self.margin_mm if self.top_mm is None else self.top_mm) * pdf.MM
        gap_x, gap_y = self.gap_mm[0] * pdf.MM, self.gap_mm[1] * pdf.MM
        column, row = slot % self.columns, slot // self.columns
        x = left + column * w + column * gap_x
        y = self.page[1] - top - (row + 1) * h - row * gap_y
        return x, y, w, h


LAYOUT = Layout()

# Cable labels (S16 A2): A4 3 × 8 labels of 63.5 × 33.9 mm, a common office-label sheet, as a
# placeholder until the client chooses the stock or a label printer. Change it here only.
CABLE_LAYOUT = Layout(
    columns=3,
    rows=8,
    padding_mm=3,
    label_mm=(63.5, 33.9),
    left_mm=7.2,
    top_mm=12.9,
    gap_mm=(2.5, 0),
)


def room_words(room: Room) -> str:
    """'Pod 3' for P03, 'Telecom room 1' for TR01 (S10 A8)."""
    digits = "".join(ch for ch in room.code if ch.isdigit())
    number = int(digits) if digits else room.code
    if room.room_type == Room.RoomType.POD:
        return f"Pod {number}"
    return f"Telecom room {number}"


@dataclass
class Label:
    rack: Rack
    url: str
    fiber_panels: int
    copper_panels: int
    code: qr.Code | None = None

    @property
    def label(self) -> str:
        return self.rack.label

    @property
    def role_room(self) -> str:
        role = ROLE_NAME.get(self.rack.role, self.rack.get_role_display())
        return f"{role} · {room_words(self.rack.room)}"

    @property
    def panels_line(self) -> str:
        total = self.fiber_panels + self.copper_panels
        return (
            f"{total} panel{'s' if total != 1 else ''} · "
            f"{self.fiber_panels} fiber, {self.copper_panels} copper"
        )

    @property
    def svg(self) -> str:
        return qr.svg(self.code, f"QR code for {self.label}", css_class="qr-code")


@dataclass
class Selection:
    site: Site
    scope: str = "room"
    room: Room | None = None
    rack_ids: list[int] = field(default_factory=list)
    start: int = 1
    logo: bool = True
    errors: list[str] = field(default_factory=list)
    labels: list[Label] = field(default_factory=list)

    @property
    def scope_code(self) -> str:
        """For file names: P03, site or selected."""
        if self.scope == "room" and self.room is not None:
            return self.room.code
        return self.scope

    @property
    def title(self) -> str:
        count = len(self.labels)
        if self.scope == "room" and self.room is not None:
            where = f"{self.site.code}-{self.room.code}"
        elif self.scope == "site":
            where = self.site.code
        else:
            where = "selected racks"
        return f"Rack QR labels · {where} · {count} label{'s' if count != 1 else ''}"

    @property
    def sheets(self) -> list[list[Label | None]]:
        slots: list[Label | None] = [None] * (self.start - 1) + list(self.labels)
        n = LAYOUT.per_sheet
        sheets = []
        for i in range(0, len(slots), n):
            sheet = slots[i : i + n]
            sheets.append(sheet + [None] * (n - len(sheet)))
        return sheets


def ordered_racks(site: Site):
    racks = list(Rack.objects.filter(room__site=site).select_related("room__site"))
    racks.sort(
        key=lambda r: (
            r.room.room_type != Room.RoomType.POD,
            r.room.code,
            ROLE_ORDER.get(r.role, 9),
            r.code,
        )
    )
    return racks


def rooms_of(site: Site) -> list[Room]:
    rooms = list(Room.objects.filter(site=site))
    rooms.sort(key=lambda r: (r.room_type != Room.RoomType.POD, r.code))
    return rooms


def select(params, site: Site, racks: list[Rack], rooms: list[Room]) -> Selection:
    """Read scope, room, racks, start and logo from the query string (WF-17 print settings)."""
    selection = Selection(site=site)
    scope = params.get("scope", "room")
    selection.scope = scope if scope in SCOPES else "room"

    if selection.scope == "room":
        wanted = params.get("room", "")
        by_pk = {str(room.pk): room for room in rooms}
        selection.room = by_pk.get(wanted) or (rooms[0] if rooms and not wanted else None)
        if selection.room is None:
            selection.errors.append("Choose a room.")
        chosen = [r for r in racks if selection.room and r.room_id == selection.room.pk]
    elif selection.scope == "site":
        chosen = list(racks)
    else:
        ids = {int(v) for v in params.getlist("rack") if v.isdigit()}
        selection.rack_ids = sorted(ids)
        chosen = [r for r in racks if r.pk in ids]
        if not chosen:
            selection.errors.append("Select at least one rack.")

    start = params.get("start", "1").strip() or "1"
    if start.isdigit() and 1 <= int(start) <= LAYOUT.per_sheet:
        selection.start = int(start)
    else:
        selection.errors.append(
            f"Start at a label position from 1 to {LAYOUT.per_sheet} "
            "(left to right, top to bottom)."
        )
    logo = params.getlist("logo")
    selection.logo = (logo[-1] if logo else "1") != "0"
    selection.labels = [] if selection.errors else _labels(chosen)
    return selection


def _labels(racks: list[Rack]) -> list[Label]:
    counts: dict[tuple[int, str], int] = {}
    for row in (
        Panel.objects.filter(rack__in=[r.pk for r in racks])
        .values("rack_id", "media")
        .annotate(n=Count("pk"))
    ):
        counts[(row["rack_id"], row["media"])] = row["n"]
    return [
        Label(
            rack=rack,
            url="",
            fiber_panels=counts.get((rack.pk, Media.FIBER), 0),
            copper_panels=counts.get((rack.pk, Media.COPPER), 0),
        )
        for rack in racks
    ]


def add_codes(selection: Selection, request) -> None:
    base = qr.public_base(request)
    for label in selection.labels:
        label.url = qr.rack_url(label.rack.pk, base=base)
        label.code = qr.code(label.url)


# ---------------------------------------------------------------- PDF

HELVETICA = {
    " ": 278, "!": 278, "(": 333, ")": 333, ",": 278, "-": 333, ".": 278, "/": 278, ":": 278,
    "A": 667, "B": 667, "C": 722, "D": 722, "E": 667, "F": 611, "G": 778, "H": 722, "I": 278,
    "J": 500, "K": 667, "L": 556, "M": 833, "N": 722, "O": 778, "P": 667, "Q": 778, "R": 722,
    "S": 667, "T": 611, "U": 722, "V": 667, "W": 944, "X": 667, "Y": 667, "Z": 611,
    "c": 500, "f": 278, "i": 222, "j": 222, "k": 500, "l": 222, "m": 833, "r": 333, "s": 500,
    "t": 278, "v": 500, "w": 722, "x": 500, "y": 500, "z": 500, "·": 278,
}  # fmt: skip


def helvetica_width(text: str, size: float, bold: bool = False) -> float:
    """Text width from the Helvetica metrics (digits and other letters are 556/1000 em)."""
    units = sum(HELVETICA.get(ch, 556) for ch in text)
    return units / 1000 * size * (1.06 if bold else 1)


def _fit(text: str, size: float, width: float, *, minimum: float, bold: bool = False) -> float:
    while size > minimum and helvetica_width(text, size, bold) > width:
        size -= 0.5
    return size


def _wrap(text: str, size: float, width: float) -> list[str]:
    """One line, or two split at ' · ' when it does not fit."""
    if helvetica_width(text, size) <= width or " · " not in text:
        return [text]
    head, tail = text.split(" · ", 1)
    return [head, tail]


def draw_label(page: pdf.Page, label: Label, box, logo: bool) -> None:
    x, y, w, h = box
    pad = LAYOUT.padding_mm * pdf.MM
    side = LAYOUT.qr_mm * pdf.MM

    # Cut guide.
    page.stroke_color(PRINT["rule"])
    page.line_width(0.5)
    page.rect(x, y, w, h, fill=False)

    # QR code, vertically centred, with its quiet zone inside `side`.
    qx, qy = x + pad, y + (h - side) / 2
    module = side / label.code.size
    page.fill_color(PRINT["ink"])
    page.rects(
        [
            (qx + c * module, qy + side - (r + 1) * module, n * module, module)
            for r, c, n in label.code.runs
        ]
    )
    page.link(qx, qy, side, side, label.url)

    # Text to the right of the code, centred on it: (text, font, size, colour, line height).
    tx = qx + side + pad
    available = x + w - pad - tx
    lines: list[tuple[str, str, float, str, float]] = []
    if logo:
        lines.append(("Awash Bank", "Helvetica-Bold", 9, PRINT["brand"], 16))
    size = 14.0
    while size > 9 and pdf.text_width(label.label, "Courier-Bold", size) > available:
        size -= 0.5
    lines.append((label.label, "Courier-Bold", size, PRINT["ink"], 16))
    for line in _wrap(label.role_room, 9, available):
        lines.append((line, "Helvetica", _fit(line, 9, available, minimum=7), PRINT["ink"], 11))
    panels_size = _fit(label.panels_line, 8.5, available, minimum=7)
    lines.append((label.panels_line, "Helvetica", panels_size, PRINT["ink"], 14))
    lines.append(("Scan to open this rack", "Helvetica-Bold", 8, PRINT["ink"], 8))
    block = sum(step for *_, step in lines[:-1]) + lines[-1][2]
    line_y = y + h / 2 + block / 2 - lines[0][2]
    for text, font, font_size, colour, step in lines:
        page.fill_color(colour)
        page.text(tx, line_y, text, font=font, size=font_size)
        line_y -= step


def pdf_bytes(selection: Selection) -> bytes:
    document = pdf.Document(title=selection.title)
    for sheet in selection.sheets:
        page = document.page(LAYOUT.page)
        for slot, label in enumerate(sheet):
            if label is not None:
                draw_label(page, label, LAYOUT.box(slot), selection.logo)
    return document.bytes()
