"""A small PDF writer on the standard library (S10 A7).

Enough for printed label sheets and simple drawings: pages of any size (A4 by default), filled
and stroked rectangles, lines, text in the built-in Helvetica and Courier fonts (WinAnsi
encoding, so no font files are embedded) and clickable URI areas. Content streams are
Flate-compressed. Coordinates are PDF points (1/72 inch) from the bottom-left corner.

    doc = Document()
    page = doc.page()
    page.text(72, 770, "Hello", font="Helvetica-Bold", size=14)
    data = doc.bytes()

S13 uses it for the rack elevation PDF (and adds dashed strokes).
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass, field

A4 = (595.28, 841.89)
MM = 72 / 25.4
FONTS = {"Helvetica": "F1", "Helvetica-Bold": "F2", "Courier": "F3", "Courier-Bold": "F4"}


def _number(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _string(text: str) -> str:
    """A PDF literal string in WinAnsi (cp1252); characters it lacks become '?'."""
    raw = text.encode("cp1252", errors="replace")
    out = []
    for byte in raw:
        ch = chr(byte)
        if ch in "\\()":
            out.append("\\" + ch)
        elif byte < 32 or byte > 126:
            out.append(f"\\{byte:03o}")
        else:
            out.append(ch)
    return "(" + "".join(out) + ")"


def hex_color(value: str) -> tuple[float, float, float]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def text_width(text: str, font: str, size: float) -> float:
    """Width of `text` in points. Exact for Courier (600/1000 em); an estimate for Helvetica."""
    per_char = 0.6 if font.startswith("Courier") else 0.55
    return len(text) * per_char * size


@dataclass
class Page:
    width: float
    height: float
    ops: list[str] = field(default_factory=list)
    links: list[tuple[tuple[float, float, float, float], str]] = field(default_factory=list)

    def fill_color(self, color: str) -> None:
        r, g, b = hex_color(color)
        self.ops.append(f"{_number(r)} {_number(g)} {_number(b)} rg")

    def stroke_color(self, color: str) -> None:
        r, g, b = hex_color(color)
        self.ops.append(f"{_number(r)} {_number(g)} {_number(b)} RG")

    def line_width(self, width: float) -> None:
        self.ops.append(f"{_number(width)} w")

    def dash(self, on: float = 0, off: float = 0) -> None:
        """Dashed strokes from now on (`dash()` with no arguments: solid again)."""
        pattern = f"{_number(on)} {_number(off)}" if on else ""
        self.ops.append(f"[{pattern}] 0 d")

    def rect(self, x: float, y: float, w: float, h: float, *, fill: bool = True) -> None:
        paint = "f" if fill else "S"
        self.ops.append(f"{_number(x)} {_number(y)} {_number(w)} {_number(h)} re {paint}")

    def rects(self, boxes: list[tuple[float, float, float, float]]) -> None:
        """Many filled rectangles in one path (for QR modules)."""
        if not boxes:
            return
        parts = [f"{_number(x)} {_number(y)} {_number(w)} {_number(h)} re" for x, y, w, h in boxes]
        self.ops.append("\n".join(parts) + "\nf")

    def line(self, x1: float, y1: float, x2: float, y2: float) -> None:
        self.ops.append(f"{_number(x1)} {_number(y1)} m {_number(x2)} {_number(y2)} l S")

    def text(
        self, x: float, y: float, text: str, *, font: str = "Helvetica", size: float = 10
    ) -> None:
        """One line of text with its baseline at (x, y), in the current fill colour."""
        name = FONTS[font]
        self.ops.append(
            f"BT /{name} {_number(size)} Tf {_number(x)} {_number(y)} Td {_string(text)} Tj ET"
        )

    def link(self, x: float, y: float, w: float, h: float, uri: str) -> None:
        """A clickable area that opens `uri`."""
        self.links.append(((x, y, x + w, y + h), uri))


@dataclass
class Document:
    title: str = ""
    pages: list[Page] = field(default_factory=list)

    def page(self, size: tuple[float, float] = A4) -> Page:
        page = Page(width=size[0], height=size[1])
        self.pages.append(page)
        return page

    def bytes(self) -> bytes:
        objects: list[bytes] = []  # object n is objects[n - 1]

        def add(body: bytes) -> int:
            objects.append(body)
            return len(objects)

        catalog = add(b"")  # filled in below
        pages_id = add(b"")
        font_ids = {}
        for base, name in FONTS.items():
            font_ids[name] = add(
                f"<< /Type /Font /Subtype /Type1 /BaseFont /{base} "
                f"/Encoding /WinAnsiEncoding >>".encode()
            )
        fonts = " ".join(f"/{name} {oid} 0 R" for name, oid in font_ids.items())
        info = add(f"<< /Producer (DC Catalog) /Title {_string(self.title)} >>".encode())

        page_ids = []
        for page in self.pages:
            content = zlib.compress("\n".join(page.ops).encode("latin-1"))
            content_id = add(
                f"<< /Length {len(content)} /Filter /FlateDecode >>\nstream\n".encode()
                + content
                + b"\nendstream"
            )
            annot_ids = []
            for (x1, y1, x2, y2), uri in page.links:
                annot_ids.append(
                    add(
                        (
                            "<< /Type /Annot /Subtype /Link "
                            f"/Rect [{_number(x1)} {_number(y1)} {_number(x2)} {_number(y2)}] "
                            "/Border [0 0 0] "
                            f"/A << /Type /Action /S /URI /URI {_string(uri)} >> >>"
                        ).encode()
                    )
                )
            annots = f" /Annots [{' '.join(f'{a} 0 R' for a in annot_ids)}]" if annot_ids else ""
            page_ids.append(
                add(
                    (
                        f"<< /Type /Page /Parent {pages_id} 0 R "
                        f"/MediaBox [0 0 {_number(page.width)} {_number(page.height)}] "
                        f"/Resources << /Font << {fonts} >> >> "
                        f"/Contents {content_id} 0 R{annots} >>"
                    ).encode()
                )
            )
        objects[catalog - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()
        kids = " ".join(f"{p} 0 R" for p in page_ids)
        objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for number, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
        for offset in offsets:
            out += f"{offset:010d} 00000 n \n".encode()
        out += (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R /Info {info} 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n"
        ).encode()
        return bytes(out)
