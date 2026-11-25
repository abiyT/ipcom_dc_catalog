"""Phone rack and position pages, opened from a rack's QR code (FR-10; WF-16).

The rack page lists the panels top to bottom as they sit in the rack, each with its 4 positions
and far ends. Racks with more than 4 panels (network racks) fold each panel into a row that
opens with a tap (S10 A2). Both pages build on the desktop page data: `rack_elevation` (S04)
and `panel_page` (S06).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .elevation import MEDIA_TAG, PanelRow, rack_elevation
from .models import Media, Rack

FOLD_OVER = 4
MEDIA_NAME = {Media.FIBER: "Fiber", Media.COPPER: "Copper"}
POSITION_CODE = re.compile(r"^(FPP|CPP)(\d{2})-(\d{2})$")


@dataclass
class PhonePanel:
    row: PanelRow
    open: bool

    @property
    def code(self) -> str:
        return self.row.code

    @property
    def u(self) -> int:
        return self.row.u

    @property
    def media(self) -> str:
        return self.row.panel.media

    @property
    def media_text(self) -> str:
        return f"{MEDIA_NAME[self.media]} · {MEDIA_TAG[self.media]}"

    @property
    def cards(self):
        return self.row.cards

    @property
    def used(self) -> int:
        return self.row.used

    @property
    def total(self) -> int:
        return len(self.row.cards)


@dataclass
class PhoneRack:
    rack: Rack
    role_name: str
    media: str
    folds: bool
    panels: list[PhonePanel] = field(default_factory=list)
    all_panels: int = 0

    @property
    def used(self) -> int:
        return sum(p.used for p in self.panels)

    @property
    def total(self) -> int:
        return sum(p.total for p in self.panels)

    @property
    def summary(self) -> str:
        """'IT rack · 2 panels · 8 of 8 positions in use', or the same for one media."""
        if self.media:
            name = MEDIA_NAME[self.media].lower()
            count = len(self.panels)
            return (
                f"{self.role_name} · {count} {name} panel{'s' if count != 1 else ''} · "
                f"{self.used} of {self.total} {name} positions in use"
            )
        return (
            f"{self.role_name} · {self.all_panels} panel{'s' if self.all_panels != 1 else ''} · "
            f"{self.used} of {self.total} positions in use"
        )


def rack_page(rack: Rack, *, media: str = "", open_code: str = "") -> PhoneRack:
    """Panels of `rack` (fetched with room and site), top U first, for the phone page."""
    elevation = rack_elevation(rack)
    rows = [row for row in elevation.rows if row.kind == "panel"]
    folds = len(rows) > FOLD_OVER
    page = PhoneRack(
        rack=rack, role_name=elevation.role_name, media=media, folds=folds, all_panels=len(rows)
    )
    for row in rows:
        if media and row.panel.media != media:
            continue
        page.panels.append(PhonePanel(row=row, open=not folds or row.code == open_code))
    return page


def parse_position(code: str) -> tuple[str, int, int] | None:
    """'FPP41-01' → (media, U, position number), or None."""
    match = POSITION_CODE.match(code.strip().upper())
    if not match:
        return None
    prefix, u, number = match.groups()
    media = Media.FIBER if prefix == "FPP" else Media.COPPER
    return media, int(u), int(number)
