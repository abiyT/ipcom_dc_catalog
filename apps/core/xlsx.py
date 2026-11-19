"""A small XLSX writer on the standard library (S09 A3).

Writes plain worksheets: strings as inline strings, int and float as numbers, None or "" as an
empty cell, and the first row of each sheet in bold. It is enough for report tables; S13 may
reuse it or replace it with a library.

    data = workbook([("Utilisation", rows), ("Spare positions", spare_rows)])
"""

from __future__ import annotations

import io
import zipfile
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


def _sheet(rows: list[list]) -> str:
    cols = "".join(
        f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
        for i, w in enumerate(_widths(rows), start=1)
    )
    body = []
    for r, row in enumerate(rows, start=1):
        style = 1 if r == 1 else 0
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


def workbook(sheets: list[tuple[str, list[list]]]) -> bytes:
    """An .xlsx file with one worksheet per (name, rows) pair, in order."""
    names = [sheet_name(name) for name, _ in sheets]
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
        package.writestr("[Content_Types].xml", content_types)
        package.writestr("_rels/.rels", root_rels)
        package.writestr("xl/workbook.xml", book)
        package.writestr("xl/_rels/workbook.xml.rels", book_rels)
        package.writestr("xl/styles.xml", _STYLES)
        for i, (_, rows) in enumerate(sheets, start=1):
            package.writestr(f"xl/worksheets/sheet{i}.xml", _sheet(rows))
    return buffer.getvalue()
