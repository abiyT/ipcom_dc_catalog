"""S09 · Utilisation report: automated QA points S09-QA-01 to S09-QA-12.

Run one point with `pytest -k s09_qa03`. Every test uses loaded DC01 (built and imported once per
run, S07 amendment v2); changes made inside a test are rolled back after it. Cards carry
data-stat; table rows data-row (full label) and the total row data-total; figure cells data-col;
spare positions data-spare. Expected figures come from data/corrected_links.csv.
"""

from __future__ import annotations

import csv
import io
import time
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.catalog import services as catalog
from apps.catalog.history import change_reason
from apps.catalog.models import Link, Panel, Port, Rack, Room, TrunkPosition

pytestmark = pytest.mark.django_db

CORRECTED_LINKS = Path(__file__).resolve().parents[2] / "data" / "corrected_links.csv"
URL = "/utilisation/"
BOM = "﻿"
HEADER = [
    "Label",
    "Fiber used",
    "Fiber total",
    "Fiber spare",
    "Copper used",
    "Copper total",
    "Copper spare",
    "Ports in use",
    "Ports free",
    "Ports faulty",
    "Ports reserved",
]
ROOMS = ["DC01-P01", "DC01-P02", "DC01-P03", "DC01-P04", "DC01-TR01", "DC01-TR02"]
RACK_ORDER = ["NT01", "NT02"] + [f"IT{n:02d}" for n in range(1, 10)]
NT01_PANELS = ["FPP42", "FPP40", "FPP38", "FPP36", "FPP34", "FPP32", "FPP30"] + [
    "CPP09", "CPP08", "CPP06", "CPP05", "CPP03", "CPP02",
]  # fmt: skip


def squash(parts: list[str]) -> str:
    return " ".join(" ".join(parts).split())


class Page(HTMLParser):
    """Elements with a data-* attribute (with text, anchors and children), anchors and text."""

    def __init__(self, html: str):
        super().__init__()
        self.items: list[dict] = []
        self.anchors: list[dict] = []
        self.h1 = ""
        self._stack: list[str] = []
        self._open: list[dict] = []
        self._text: list[str] = []
        self._in_h1 = False
        self.feed(html)
        self.text = squash(self._text)

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        depth = len(self._stack)
        if any(k.startswith("data-") for k in a) or tag == "a":
            item = {
                "tag": tag,
                "attrs": a,
                "classes": a.get("class", "").split(),
                "text": [],
                "depth": depth,
                "anchors": [],
                "children": [],
            }
            for parent in self._open:
                parent["children"].append(item)
                if tag == "a":
                    parent["anchors"].append(item)
            (self.anchors if tag == "a" else self.items).append(item)
            self._open.append(item)
        if tag == "h1":
            self._in_h1 = True
        if tag not in ("br", "img", "input", "link", "meta"):
            self._stack.append(tag)

    def handle_endtag(self, tag):
        if self._stack:
            self._stack.pop()
        while (
            self._open
            and self._open[-1]["tag"] == tag
            and self._open[-1]["depth"] == len(self._stack)
        ):
            item = self._open.pop()
            item["text"] = squash(item["text"])
        if tag == "h1":
            self._in_h1 = False

    def handle_data(self, data):
        self._text.append(data)
        for item in self._open:
            item["text"].append(data)
        if self._in_h1:
            self.h1 += data

    def having(self, attribute: str, value: str | None = None) -> list[dict]:
        return [
            i
            for i in self.items
            if attribute in i["attrs"] and (value is None or i["attrs"][attribute] == value)
        ]

    # ------------------------------------------------------------ report parts

    def stats(self) -> dict[str, str]:
        return {s["attrs"]["data-stat"]: s["text"] for s in self.having("data-stat")}

    @staticmethod
    def _cells(row: dict) -> dict[str, str]:
        cells = {
            c["attrs"]["data-col"]: c["text"] for c in row["children"] if "data-col" in c["attrs"]
        }
        cells["anchors"] = row["anchors"]
        return cells

    def rows(self) -> dict[str, dict]:
        return {r["attrs"]["data-row"]: self._cells(r) for r in self.having("data-row")}

    def total(self) -> dict:
        (row,) = self.having("data-total")
        return self._cells(row)

    def spare(self) -> list[dict]:
        return self.having("data-spare")

    def heading(self, text: str) -> bool:
        return text in self.text


def get(client: Client, url: str) -> Page:
    response = client.get(url)
    assert response.status_code == 200, (url, response.status_code)
    return Page(response.content.decode())


def room(code: str) -> Room:
    return Room.objects.get(site__code="DC01", code=code)


def rack(label: str) -> Rack:
    site, room_code, code = label.split("-")
    return Rack.objects.get(room__site__code=site, room__code=room_code, code=code)


def panel(label: str) -> Panel:
    site, room_code, rack_code, code = label.split("-")
    media = "fiber" if code.startswith("FPP") else "copper"
    return Panel.objects.get(
        rack=rack(f"{site}-{room_code}-{rack_code}"), media=media, u_position=int(code[3:])
    )


def port(label: str) -> Port:
    *panel_parts, position, number = label.split("-")
    return Port.objects.get(
        position__panel=panel("-".join(panel_parts)),
        position__number=int(position),
        number=int(number[1:]),
    )


def csv_links() -> list[dict]:
    with CORRECTED_LINKS.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def all_position_labels() -> dict[str, str]:
    """Label → media of every trunk position of DC01 (built from the templates)."""
    positions = TrunkPosition.objects.filter(panel__rack__room__site__code="DC01")
    return {p.label: p.panel.media for p in positions.select_related("panel__rack__room__site")}


def figures(cells: dict, *names: str) -> list[str]:
    return [cells[name] for name in names]


PORT_COLS = ("in-use", "free", "faulty", "reserved")
ALL_COLS = ("fiber", "fiber-spare", "copper", "copper-spare", *PORT_COLS)


# ---------------------------------------------------------------- QA points


def test_s09_qa01_page_navigation_and_access(loaded, viewer_client):
    html = get(viewer_client, URL)
    assert html.h1.strip() == "Utilisation"
    assert "DC01 / Utilisation" in html.text
    crumbs = [a for a in html.anchors if a["text"] == "DC01"]
    assert crumbs and crumbs[0]["attrs"]["href"] == "/sites/DC01/"
    for url in ("/racks/", "/sites/DC01/", f"/racks/{rack('DC01-P03-NT01').pk}/", URL):
        nav = [a for a in get(viewer_client, url).anchors if "nav-link" in a["classes"]]
        assert [a["text"] for a in nav][:3] == ["Site", "Racks", "Utilisation"], url
        assert nav[2]["attrs"]["href"] == URL
        current = [a["text"] for a in nav if a["attrs"].get("aria-current") == "page"]
        if url == URL:
            assert current == ["Utilisation"]
        else:
            assert "Utilisation" not in current
    signed_out = Client().get(URL)
    assert signed_out.status_code == 302
    assert signed_out["Location"] == "/sign-in/?next=/utilisation/"


def test_s09_qa02_site_totals_match_the_link_list(loaded, viewer_client):
    links = csv_links()
    positions = all_position_labels()
    for media, name in (("fiber", "Fiber"), ("copper", "Copper")):
        csv_used = 2 * sum(1 for row in links if row["media"] == name)
        db_used = 2 * Link.objects.filter(status__in=Link.LIVE_STATUSES, media=media).count()
        total = sum(1 for m in positions.values() if m == media)
        assert csv_used == db_used
        assert (media, csv_used, total) in (("fiber", 378, 392), ("copper", 376, 376))

    s = get(viewer_client, URL).stats()
    assert s["fiber"] == "Fiber positions 96% 378 used · 14 spare"
    assert s["copper"] == "Copper positions 100% 376 used · 0 spare"


def test_s09_qa03_room_table_and_total(loaded, viewer_client):
    html = get(viewer_client, URL)
    rows = html.rows()
    assert list(rows) == ROOMS
    for label in ROOMS[:4]:
        assert figures(rows[label], *ALL_COLS) == [
            "90 / 92", "2", "84 / 84", "0", "1,584", "24", "0", "0",
        ], label  # fmt: skip
    for label in ROOMS[4:]:
        assert figures(rows[label], *ALL_COLS) == [
            "9 / 12", "3", "20 / 20", "0", "228", "36", "0", "0",
        ], label  # fmt: skip
    assert figures(html.total(), *ALL_COLS) == [
        "378 / 392", "14", "376 / 376", "0", "6,792", "168", "0", "0",
    ]  # fmt: skip


def test_s09_qa04_spare_positions_list(loaded, viewer_client):
    used = {row[end] for row in csv_links() for end in ("end_a", "end_b")}
    positions = all_position_labels()
    expected = {label for label in positions if label not in used}
    assert len(expected) == 14

    html = get(viewer_client, URL)
    assert html.heading("Spare positions · 14 fiber, 0 copper")
    spare = html.spare()
    assert {s["attrs"]["data-spare"] for s in spare} == expected
    assert [s["attrs"]["data-spare"] for s in spare] == [
        f"DC01-{pod}-{nt}-FPP30-04"
        for pod in ("P01", "P02", "P03", "P04")
        for nt in ("NT01", "NT02")
    ] + [f"DC01-{tr}-CR01-FPP13-0{n}" for tr in ("TR01", "TR02") for n in (2, 3, 4)]
    for item in spare:
        label = item["attrs"]["data-spare"]
        short = "-".join(label.split("-")[3:])
        target = rack("-".join(label.split("-")[:3]))
        (anchor,) = item["anchors"]
        assert anchor["attrs"]["href"] == f"/racks/{target.pk}/?highlight={short}#{short}"


def test_s09_qa05_figures_follow_changes(loaded, viewer_client, admin_user):
    with change_reason("Test decommission", user=admin_user):
        catalog.decommission_link(Link.objects.get(number=298))
    html = get(viewer_client, URL)
    assert html.stats()["fiber"].endswith("376 used · 16 spare")
    assert figures(html.rows()["DC01-P03"], "fiber", "fiber-spare", "in-use", "free") == [
        "88 / 92", "4", "1,560", "48",
    ]  # fmt: skip
    spare = {s["attrs"]["data-spare"] for s in html.spare()}
    assert {"DC01-P03-NT01-FPP36-01", "DC01-P03-IT07-FPP41-01"} <= spare
    assert html.heading("Spare positions · 16 fiber, 0 copper")

    with change_reason("Test planned", user=admin_user):
        planned = Link.objects.get(number=299)
        planned.status = Link.Status.PLANNED
        planned.save(update_fields=["status"])
    html = get(viewer_client, URL)
    assert html.stats()["fiber"].endswith("376 used · 16 spare")
    assert "DC01-P03-NT01-FPP36-02" not in {s["attrs"]["data-spare"] for s in html.spare()}


def test_s09_qa06_port_status_counts(loaded, viewer_client, admin_user):
    s = get(viewer_client, URL).stats()
    assert s["faulty"] == "Faulty ports 0 set by administrators"
    assert s["reserved"] == "Reserved ports 0 set by administrators"

    with change_reason("Test port status", user=admin_user):
        catalog.set_port_condition(port("DC01-P03-NT01-FPP36-01-P06"), Port.Condition.FAULTY)
        catalog.set_port_condition(port("DC01-P03-NT01-FPP30-04-P01"), Port.Condition.RESERVED)
    html = get(viewer_client, URL)
    s = html.stats()
    assert s["faulty"] == "Faulty ports 1 set by administrators"
    assert s["reserved"] == "Reserved ports 1 set by administrators"
    rows = html.rows()
    assert figures(rows["DC01-P03"], *PORT_COLS) == ["1,583", "23", "1", "1"]
    assert figures(html.total(), *PORT_COLS) == ["6,791", "167", "1", "1"]

    def number(text: str) -> int:
        return int(text.replace(",", ""))

    for scope in (URL, f"{URL}?room={room('P03').pk}", f"{URL}?rack={rack('DC01-P03-NT01').pk}"):
        page = get(viewer_client, scope)
        for cells in [*page.rows().values(), page.total()]:
            ports = sum(number(cells[c]) for c in PORT_COLS)
            positions = {"fiber": 12, "copper": 6}
            expected = 0
            for media, per in positions.items():
                if cells[media] != "—":
                    expected += number(cells[media].split(" / ")[1]) * per
            assert ports == expected, (scope, cells)


def test_s09_qa07_drill_down_to_room_and_rack(loaded, viewer_client):
    p03, nt01 = room("P03"), rack("DC01-P03-NT01")
    site = get(viewer_client, URL)
    (anchor,) = site.rows()["DC01-P03"]["anchors"]
    assert anchor["attrs"]["href"] == f"{URL}?room={p03.pk}"

    html = get(viewer_client, anchor["attrs"]["href"])
    assert "DC01 / Utilisation / P03" in html.text
    scope = html.having("data-control", "scope")[0]
    assert [a["text"] for a in scope["anchors"] if a["attrs"].get("aria-current")] == ["Room"]
    rows = html.rows()
    assert list(rows) == [f"DC01-P03-{code}" for code in RACK_ORDER]
    assert figures(rows["DC01-P03-NT01"], *ALL_COLS[:4], "in-use", "free") == [
        "27 / 28", "1", "24 / 24", "0", "468", "12",
    ]  # fmt: skip
    assert figures(rows["DC01-P03-IT07"], *ALL_COLS[:4], "in-use", "free") == [
        "4 / 4", "0", "4 / 4", "0", "72", "0",
    ]  # fmt: skip
    assert [s["attrs"]["data-spare"] for s in html.spare()] == [
        "DC01-P03-NT01-FPP30-04",
        "DC01-P03-NT02-FPP30-04",
    ]

    (anchor,) = rows["DC01-P03-NT01"]["anchors"]
    assert anchor["attrs"]["href"] == f"{URL}?rack={nt01.pk}"
    html = get(viewer_client, anchor["attrs"]["href"])
    rows = html.rows()
    assert list(rows) == [f"DC01-P03-NT01-{code}" for code in NT01_PANELS]
    assert figures(rows["DC01-P03-NT01-FPP30"], *ALL_COLS[:4], "in-use", "free") == [
        "3 / 4", "1", "—", "—", "36", "12",
    ]  # fmt: skip


def test_s09_qa08_drill_down_to_panel_and_unknown_scope(loaded, viewer_client):
    nt01 = rack("DC01-P03-NT01")
    fpp30 = panel("DC01-P03-NT01-FPP30")
    rack_page = get(viewer_client, f"{URL}?rack={nt01.pk}")
    (anchor,) = rack_page.rows()["DC01-P03-NT01-FPP30"]["anchors"]
    assert anchor["attrs"]["href"] == f"{URL}?panel={fpp30.pk}"

    html = get(viewer_client, anchor["attrs"]["href"])
    rows = html.rows()
    assert list(rows) == [f"DC01-P03-NT01-FPP30-0{n}" for n in range(1, 5)]
    for n, link in ((1, "L0215"), (2, "L0262"), (3, "L0306")):
        cells = rows[f"DC01-P03-NT01-FPP30-0{n}"]
        assert figures(cells, "status", "link", "in-use", "free") == ["In use", link, "12", "0"]
        (link_anchor,) = cells["anchors"]
        assert link_anchor["attrs"]["href"] == f"/links/{link}/"
    spare = rows["DC01-P03-NT01-FPP30-04"]
    assert figures(spare, "status", "link", "in-use", "free") == ["Spare", "—", "0", "12"]

    assert "DC01 / Utilisation / P03 / NT01 / FPP30" in html.text
    crumbs = {a["text"]: a["attrs"]["href"] for a in html.anchors}
    assert crumbs["Utilisation"] == URL
    assert crumbs["P03"] == f"{URL}?room={room('P03').pk}"
    assert crumbs["NT01"] == f"{URL}?rack={nt01.pk}"

    fpp13 = panel("DC01-TR01-CR01-FPP13")
    rows = get(viewer_client, f"{URL}?panel={fpp13.pk}").rows()
    assert [rows[f"DC01-TR01-CR01-FPP13-0{n}"]["status"] for n in range(1, 5)] == [
        "In use", "Spare", "Spare", "Spare",
    ]  # fmt: skip
    assert rows["DC01-TR01-CR01-FPP13-01"]["link"] == "L0373"

    for query in ("room=999999", "rack=999999", "panel=999999", "room=abc"):
        assert viewer_client.get(f"{URL}?{query}").status_code == 404, query


def test_s09_qa09_media_filter(loaded, viewer_client):
    html = get(viewer_client, f"{URL}?media=fiber")
    assert set(html.stats()) == {"fiber", "faulty", "reserved"}
    assert not html.having("data-col", "copper")
    assert figures(html.total(), "fiber", "in-use", "free") == ["378 / 392", "4,536", "168"]
    assert len(html.spare()) == 14

    html = get(viewer_client, f"{URL}?media=copper")
    assert set(html.stats()) == {"copper", "faulty", "reserved"}
    assert not html.having("data-col", "fiber")
    assert figures(html.total(), "copper", "in-use", "free") == ["376 / 376", "2,256", "0"]
    assert not html.spare() and "No copper spare positions" in html.text
    (anchor,) = html.rows()["DC01-P03"]["anchors"]
    assert anchor["attrs"]["href"] == f"{URL}?room={room('P03').pk}&media=copper"
    exports = {
        a["attrs"]["data-export"]: a["attrs"]["href"]
        for a in html.anchors
        if "data-export" in a["attrs"]
    }
    assert exports == {
        "xlsx": "/utilisation/export.xlsx?media=copper",
        "csv": "/utilisation/export.csv?media=copper",
    }

    nt01 = rack("DC01-P03-NT01")
    html = get(viewer_client, f"{URL}?rack={nt01.pk}&media=copper")
    assert list(html.rows()) == [
        f"DC01-P03-NT01-{code}" for code in NT01_PANELS if code.startswith("CPP")
    ]
    crumbs = {a["text"]: a["attrs"]["href"] for a in html.anchors}
    assert crumbs["P03"] == f"{URL}?room={room('P03').pk}&media=copper"
    assert crumbs["Utilisation"] == f"{URL}?media=copper"

    html = get(viewer_client, f"{URL}?media=xyz")
    assert set(html.stats()) == {"fiber", "copper", "faulty", "reserved"}
    assert html.having("data-col", "fiber") and html.having("data-col", "copper")


def read_csv(response) -> list[list[str]]:
    content = response.content.decode("utf-8")
    assert content.startswith(BOM)
    return list(csv.reader(io.StringIO(content[1:])))


SITE_ROWS = [
    ["DC01-P01", "90", "92", "2", "84", "84", "0", "1584", "24", "0", "0"],
    ["DC01-P02", "90", "92", "2", "84", "84", "0", "1584", "24", "0", "0"],
    ["DC01-P03", "90", "92", "2", "84", "84", "0", "1584", "24", "0", "0"],
    ["DC01-P04", "90", "92", "2", "84", "84", "0", "1584", "24", "0", "0"],
    ["DC01-TR01", "9", "12", "3", "20", "20", "0", "228", "36", "0", "0"],
    ["DC01-TR02", "9", "12", "3", "20", "20", "0", "228", "36", "0", "0"],
    ["DC01 total", "378", "392", "14", "376", "376", "0", "6792", "168", "0", "0"],
]


def test_s09_qa10_csv_export(loaded, viewer_client):
    today = timezone.localdate().isoformat()
    response = viewer_client.get("/utilisation/export.csv")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    assert response["Content-Disposition"] == (
        f'attachment; filename="DC01-utilisation-site-all-{today}.csv"'
    )
    rows = read_csv(response)
    assert rows == [HEADER, *SITE_ROWS]

    p03 = room("P03")
    response = viewer_client.get(f"/utilisation/export.csv?room={p03.pk}&media=fiber")
    assert f'filename="DC01-utilisation-P03-fiber-{today}.csv"' in response["Content-Disposition"]
    rows = read_csv(response)
    assert [r[0] for r in rows[1:-1]] == [f"DC01-P03-{code}" for code in RACK_ORDER]
    assert rows[1] == ["DC01-P03-NT01", "27", "28", "1", "", "", "", "324", "12", "0", "0"]
    assert rows[-1][0] == "DC01-P03 total"
    assert all(r[4:7] == ["", "", ""] for r in rows[1:])

    fpp30 = panel("DC01-P03-NT01-FPP30")
    rows = read_csv(viewer_client.get(f"/utilisation/export.csv?panel={fpp30.pk}"))
    assert [r[0] for r in rows[1:]] == [
        *(f"DC01-P03-NT01-FPP30-0{n}" for n in range(1, 5)),
        "DC01-P03-NT01-FPP30 total",
    ]
    assert rows[4] == ["DC01-P03-NT01-FPP30-04", "0", "1", "1", "", "", "", "0", "12", "0", "0"]


NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def sheet_rows(package: zipfile.ZipFile, name: str) -> list[list]:
    """Cell values of a worksheet; numbers as int, inline strings as str, gaps as ""."""
    root = ElementTree.fromstring(package.read(name))
    rows = []
    for row in root.iterfind(".//x:sheetData/x:row", NS):
        values: list = []
        for cell in row.iterfind("x:c", NS):
            column = "".join(ch for ch in cell.get("r") if ch.isalpha())
            index = 0
            for ch in column:
                index = index * 26 + ord(ch) - 64
            while len(values) < index - 1:
                values.append("")
            if cell.get("t") == "inlineStr":
                values.append(cell.find("x:is/x:t", NS).text or "")
            else:
                assert cell.get("t") is None, cell.get("t")
                values.append(int(cell.find("x:v", NS).text))
        rows.append(values)
    return rows


def test_s09_qa11_excel_export(loaded, viewer_client):
    today = timezone.localdate().isoformat()
    response = viewer_client.get("/utilisation/export.xlsx")
    assert response.status_code == 200
    assert response["Content-Type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert response["Content-Disposition"] == (
        f'attachment; filename="DC01-utilisation-site-all-{today}.xlsx"'
    )
    package = zipfile.ZipFile(io.BytesIO(response.content))
    assert package.testzip() is None
    names = set(package.namelist())
    assert {
        "[Content_Types].xml",
        "_rels/.rels",
        "xl/workbook.xml",
        "xl/_rels/workbook.xml.rels",
        "xl/worksheets/sheet1.xml",
        "xl/worksheets/sheet2.xml",
    } <= names
    book = ElementTree.fromstring(package.read("xl/workbook.xml"))
    assert [s.get("name") for s in book.iterfind(".//x:sheet", NS)] == [
        "Utilisation",
        "Spare positions",
    ]

    csv_rows = read_csv(viewer_client.get("/utilisation/export.csv"))
    sheet = sheet_rows(package, "xl/worksheets/sheet1.xml")
    assert [[str(v) for v in row] for row in sheet] == csv_rows
    assert all(isinstance(v, int) for row in sheet[1:] for v in row[1:])

    spare = sheet_rows(package, "xl/worksheets/sheet2.xml")
    assert spare[0] == ["Label", "Media"]
    assert len(spare) == 15 and {row[1] for row in spare[1:]} == {"Fiber"}
    assert spare[1] == ["DC01-P01-NT01-FPP30-04", "Fiber"]

    p03 = room("P03")
    response = viewer_client.get(f"/utilisation/export.xlsx?room={p03.pk}&media=fiber")
    package = zipfile.ZipFile(io.BytesIO(response.content))
    sheet = sheet_rows(package, "xl/worksheets/sheet1.xml")
    csv_rows = read_csv(viewer_client.get(f"/utilisation/export.csv?room={p03.pk}&media=fiber"))
    assert [[str(v) for v in row] + [""] * (11 - len(row)) for row in sheet] == csv_rows
    assert len(sheet_rows(package, "xl/worksheets/sheet2.xml")) == 3


def test_s09_qa12_speed(loaded, viewer_client):
    p03 = room("P03")
    nt01 = rack("DC01-P03-NT01")
    fpp30 = panel("DC01-P03-NT01-FPP30")
    urls = (
        URL,
        f"{URL}?room={p03.pk}",
        f"{URL}?rack={nt01.pk}",
        f"{URL}?panel={fpp30.pk}",
        f"{URL}?media=copper",
        "/utilisation/export.csv",
        "/utilisation/export.xlsx",
    )
    viewer_client.get(URL)  # warm up: session, templates
    for url in urls:
        with CaptureQueriesContext(connection) as queries:
            started = time.perf_counter()
            response = viewer_client.get(url)
            elapsed = time.perf_counter() - started
        assert response.status_code == 200, url
        assert len(queries) <= 20, (url, len(queries))
        assert elapsed < 1.0, f"{url}: {elapsed:.2f} s"
