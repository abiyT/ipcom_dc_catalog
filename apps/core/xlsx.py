"""A small XLSX writer on the standard library (S09 A3).

Writes plain worksheets: strings as inline strings, int and float as numbers, None or "" as an
empty cell, and the first row of each sheet in bold. It is enough for report tables and the
S13 exports. The same data always gives the same bytes (fixed zip timestamps), so an export can
be compared with an earlier one. `read_sheet` reads the first sheet back (S13: the import
reads .xlsx).

    data = workbook([("Utilisation", rows), ("Spare positions", spare_rows)])
    data = workbook([("DC01", rows, {"bold_rows": {1, 60}})])
    rows = read_sheet(data)
"""

from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree
from xml.sax.saxutils import escape

CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"

_INVALID = "[]:*?/\\"


def column_name(index: int) -> str:
    """0 → A, 25 → Z, 26 → AA."""
    name = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        name = chr(65 + remainder) + name
    return name


def sheet_name(name: str) -> str:
    """Excel sheet names: at most 31 characters, none of []:*?/\\."""
    cleaned = "".join("-" if ch in _INVALID else ch for ch in name).strip("'")
    return cleaned[:31] or "Sheet"


def _text(value: str) -> str:
    # Control characters other than tab, newline and carriage return are not allowed in XML.
    value = "".join(ch for ch in value if ch >= " " or ch in "\t\n\r")
    return escape(value)


def _cell(ref: str, value, style: int) -> str:
    s = f' s="{style}"' if style else ""
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return f'<c r="{ref}"{s} t="b"><v>{int(value)}</v></c>'
    if isinstance(value, int | float):
        return f'<c r="{ref}"{s}><v>{value}</v></c>'
    text = _text(str(value))
    return f'<c r="{ref}"{s} t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'


def _widths(rows: list[list]) -> list[int]:
    widths: list[int] = []
    for row in rows:
        for i, value in enumerate(row):
            length = len(str(value)) if value is not None else 0
            if i >= len(widths):
                widths.append(0)
            widths[i] = max(widths[i], length)
    return [min(max(w + 2, 8), 60) for w in widths]


def _sheet(rows: list[list], bold_rows=frozenset({1})) -> str:
    cols = "".join(
        f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
        for i, w in enumerate(_widths(rows), start=1)
    )
    body = []
    for r, row in enumerate(rows, start=1):
        style = 1 if r in bold_rows else 0
        cells = "".join(_cell(f"{column_name(c)}{r}", v, style) for c, v in enumerate(row))
        body.append(f'<row r="{r}">{cells}</row>')
    return (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="{MAIN}">'
        + (f"<cols>{cols}</cols>" if cols else "")
        + f"<sheetData>{''.join(body)}</sheetData></worksheet>"
    )


_STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    f'<styleSheet xmlns="{MAIN}">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    "</styleSheet>"
)


XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
PACKAGE_RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
DOCUMENT_RELS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
SHEET_TYPES = "application/vnd.openxmlformats-officedocument.spreadsheetml"


def _relationship(rid: str, kind: str, target: str) -> str:
    return f'<Relationship Id="{rid}" Type="{DOCUMENT_RELS}/{kind}" Target="{target}"/>'


def _override(part: str, kind: str) -> str:
    return f'<Override PartName="{part}" ContentType="{SHEET_TYPES}.{kind}+xml"/>'


# Fixed timestamp for every part, so the same data gives the same file.
STAMP = (2026, 1, 1, 0, 0, 0)


def _part(package: zipfile.ZipFile, name: str, text: str) -> None:
    info = zipfile.ZipInfo(name, date_time=STAMP)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o600 << 16
    package.writestr(info, text)


def workbook(sheets: list[tuple]) -> bytes:
    """An .xlsx file with one worksheet per (name, rows) or (name, rows, options), in order.

    Options: "bold_rows", the row numbers shown in bold (default: the first row).
    """
    names = [sheet_name(sheet[0]) for sheet in sheets]
    n = len(sheets)
    rels_type = "application/vnd.openxmlformats-package.relationships+xml"
    content_types = (
        XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        f'<Default Extension="rels" ContentType="{rels_type}"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        + _override("/xl/workbook.xml", "sheet.main")
        + _override("/xl/styles.xml", "styles")
        + "".join(_override(f"/xl/worksheets/sheet{i}.xml", "worksheet") for i in range(1, n + 1))
        + "</Types>"
    )
    root_rels = (
        XML
        + f'<Relationships xmlns="{PACKAGE_RELS}">'
        + _relationship("rId1", "officeDocument", "xl/workbook.xml")
        + "</Relationships>"
    )
    book = (
        XML
        + f'<workbook xmlns="{MAIN}" xmlns:r="{DOCUMENT_RELS}"><sheets>'
        + "".join(
            f'<sheet name="{escape(name, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>'
            for i, name in enumerate(names, start=1)
        )
        + "</sheets></workbook>"
    )
    book_rels = (
        XML
        + f'<Relationships xmlns="{PACKAGE_RELS}">'
        + "".join(
            _relationship(f"rId{i}", "worksheet", f"worksheets/sheet{i}.xml")
            for i in range(1, n + 1)
        )
        + _relationship(f"rId{n + 1}", "styles", "styles.xml")
        + "</Relationships>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as package:
        _part(package, "[Content_Types].xml", content_types)
        _part(package, "_rels/.rels", root_rels)
        _part(package, "xl/workbook.xml", book)
        _part(package, "xl/_rels/workbook.xml.rels", book_rels)
        _part(package, "xl/styles.xml", _STYLES)
        for i, sheet in enumerate(sheets, start=1):
            options = sheet[2] if len(sheet) > 2 else {}
            bold = frozenset(options.get("bold_rows", {1}))
            _part(package, f"xl/worksheets/sheet{i}.xml", _sheet(sheet[1], bold))
    return buffer.getvalue()


# ---------------------------------------------------------------- reading (S13)

NS = {"m": MAIN}
RELS_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
CELL_REF = re.compile(r"^([A-Z]+)(\d+)$")


def column_index(letters: str) -> int:
    """A → 0, Z → 25, AA → 26."""
    index = 0
    for ch in letters:
        index = index * 26 + ord(ch) - 64
    return index - 1


def _xml(package: zipfile.ZipFile, name: str):
    return ElementTree.fromstring(package.read(name))


def _plain(node) -> str:
    """All text in a string item or inline string (rich text runs joined)."""
    return "".join(t.text or "" for t in node.iter(f"{{{MAIN}}}t"))


def _number_text(raw: str) -> str:
    """A stored number as Excel shows it plainly: 12 not 12.0, 12.5 stays 12.5."""
    try:
        value = float(raw)
    except ValueError:
        return raw
    if value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value)


def read_sheet(data: bytes) -> list[list[str]]:
    """The first worksheet of an .xlsx file as rows of text (empty cells as "").

    Reads shared strings, inline strings, formula results, booleans and numbers. Raises
    zipfile.BadZipFile, KeyError or ValueError for a file that isn't a readable workbook.
    """
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        book = _xml(package, "xl/workbook.xml")
        first = book.find("m:sheets/m:sheet", NS)
        if first is None:
            raise ValueError("The workbook has no sheets.")
        rels = _xml(package, "xl/_rels/workbook.xml.rels")
        target = next(r.get("Target") for r in rels if r.get("Id") == first.get(RELS_NS))
        target = target.lstrip("/")
        path = target if target.startswith("xl/") else f"xl/{target}"
        shared = []
        if "xl/sharedStrings.xml" in package.namelist():
            shared = [_plain(item) for item in _xml(package, "xl/sharedStrings.xml")]
        sheet = _xml(package, path)

    rows: dict[int, dict[int, str]] = {}
    for row in sheet.iter(f"{{{MAIN}}}row"):
        for cell in row.findall("m:c", NS):
            match = CELL_REF.match(cell.get("r", ""))
            if not match:
                continue
            kind = cell.get("t", "n")
            value_node = cell.find("m:v", NS)
            raw = value_node.text if value_node is not None and value_node.text else ""
            if kind == "s":
                text = shared[int(raw)] if raw else ""
            elif kind == "inlineStr":
                inline = cell.find("m:is", NS)
                text = _plain(inline) if inline is not None else ""
            elif kind in ("str", "e"):
                text = raw
            elif kind == "b":
                text = "TRUE" if raw == "1" else "FALSE"
            else:
                text = _number_text(raw) if raw else ""
            rows.setdefault(int(match[2]), {})[column_index(match[1])] = text
    if not rows:
        return []
    width = max(max(cells) for cells in rows.values()) + 1
    return [[rows.get(r, {}).get(c, "") for c in range(width)] for r in range(1, max(rows) + 1)]
