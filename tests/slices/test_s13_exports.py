"""S13 · Exports: automated QA points S13-QA-01 to S13-QA-11.

Run one point with `pytest -k s13_qa06`. Every test uses loaded DC01 (built and imported once
per run); changes made inside a test are rolled back after it. Downloads run as `tech.viewer`
unless stated; imports run as `abiy.admin`. Link IDs come from the sequence (the plan's L0378
is the first new link on a fresh run), so tests read them as they go.
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import io
import re
import time
import zlib
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.catalog import editing
from apps.catalog import services as catalog
from apps.catalog.history import change_reason
from apps.catalog.models import Change, Link, Rack, Room, Site
from apps.core import xlsx
from apps.imports import services as imports
from apps.imports.models import ImportBatch

pytestmark = pytest.mark.django_db

ROOT = Path(__file__).resolve().parents[2]
CORRECTED = ROOT / "data" / "corrected_links.csv"
IT07_END = "DC01-P03-IT07-FPP41-01"
NT01_END = "DC01-P03-NT01-FPP36-01"
SPARE_P03 = "DC01-P03-NT01-FPP30-04"
SPARE_P01 = "DC01-P01-NT01-FPP30-04"
SPARE_P02 = "DC01-P02-NT01-FPP30-04"
HEADER_11 = [
    "link_id",
    "type",
    "media",
    "trunk_type",
    "usable_ports",
    "end_a",
    "end_b",
    "status",
    "source_cell",
    "original_excel_text",
    "note",
]
HEADER_15 = HEADER_11 + ["cable_id", "length_m", "polarity", "install_date"]


def today() -> str:
    return timezone.localdate().isoformat()


def corrected_rows() -> list[list[str]]:
    return list(csv.reader(io.StringIO(CORRECTED.read_text(encoding="utf-8-sig"))))


def csv_rows(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))


def position(label: str):
    return editing.find_position(label)


def link(link_id: str) -> Link:
    return Link.objects.get(number=int(link_id[1:]))


def next_link_id() -> str:
    with connection.cursor() as cursor:
        cursor.execute("SELECT last_value, is_called FROM catalog_link_number_seq")
        last, called = cursor.fetchone()
    return f"L{(last + 1 if called else last):04d}"


def repatch_l0298(user) -> str:
    new = next_link_id()
    with change_reason("Moved to spare FPP30-04", user=user):
        catalog.repatch_link(link("L0298"), position(IT07_END), position(SPARE_P03))
    return new


def download(client, name: str, *args) -> bytes:
    response = client.get(reverse(f"catalog:{name}", args=args))
    assert response.status_code == 200, (name, response.status_code)
    return response.content


def file_of(rows: list[list[str]]) -> bytes:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\r\n").writerows(rows)
    return buffer.getvalue().encode("utf-8")


def dry_run(rows, user, name="test.csv") -> ImportBatch:
    return imports.create_batch(file_name=name, data=file_of(rows), user=user)


def problems(batch: ImportBatch) -> list[str]:
    return [e["problem"] for e in batch.errors]


def new_row(**changes) -> list[str]:
    values = {
        "link_id": "",
        "type": "NT-NT",
        "media": "Fiber",
        "trunk_type": "MPO-24 (12 x LC duplex)",
        "usable_ports": "12",
        "end_a": SPARE_P01,
        "end_b": SPARE_P02,
        "status": "active",
        "source_cell": "",
        "original_excel_text": "",
        "note": "",
        "cable_id": "TRK-0001",
        "length_m": "12.5",
        "polarity": "Method B",
        "install_date": "2026-11-20",
    }
    values.update(changes)
    return [values[c] for c in HEADER_15]


# ---------------------------------------------------------------- QA-01 trunk details


def test_s13_qa01_new_link_with_details(loaded, admin_user):
    batch = dry_run([HEADER_15, new_row()], admin_user)
    assert (batch.valid_count, batch.error_count) == (1, 0), batch.errors
    expected = next_link_id()
    batch = imports.run(batch, commit=True, reason="Uplink", user=admin_user)
    assert batch.created_count == 1
    made = link(expected)
    assert made.cable_id == "TRK-0001"
    assert str(made.length_m) == "12.5"
    assert made.polarity == "Method B"
    assert made.install_date.isoformat() == "2026-11-20"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"length_m": "0"}, "Length must be 0.1 to 9999.9 m"),
        ({"length_m": "abc"}, "Length must be 0.1 to 9999.9 m"),
        ({"install_date": "2099-01-01"}, "Install date can't be in the future"),
        ({"cable_id": "C" * 51}, "Cable ID is longer than 50 characters"),
    ],
    ids=["length-0", "length-abc", "future-date", "long-cable"],
)
def test_s13_qa01_details_refused(loaded, admin_user, changes, message):
    batch = dry_run([HEADER_15, new_row(**changes)], admin_user)
    assert batch.error_count == 1
    assert message in problems(batch)
    assert batch.errors[0]["row"] == 2


def test_s13_qa01_existing_link_detail_compared(loaded, admin_user):
    rows = corrected_rows()
    header, first = rows[0], rows[1]
    batch = dry_run([header + ["cable_id"], first + ["X-1"]], admin_user)
    assert "L0001 already exists with different values (cable_id)" in problems(batch)


def test_s13_qa01_template_and_old_files(loaded, admin_client, admin_user):
    response = admin_client.get("/import/template.csv")
    assert response.content.decode().splitlines()[0] == ",".join(HEADER_15)
    batch = imports.create_batch(
        file_name="corrected_links.csv", data=CORRECTED.read_bytes(), user=admin_user
    )
    assert (batch.row_count, batch.valid_count, batch.error_count) == (377, 377, 0)


# ---------------------------------------------------------------- QA-02 decommissioned rows


def test_s13_qa02_decommissioned_rows_dont_block(loaded, admin_user):
    new = repatch_l0298(admin_user)
    exported = {r[0]: r for r in csv_rows(_link_csv())}
    batch = dry_run([HEADER_15, exported["L0298"], exported[new]], admin_user)
    assert exported["L0298"][7] == "decommissioned"
    assert batch.error_count == 0, batch.errors
    assert not [p for p in problems(batch) if p.startswith("Position already used")]

    twice = dry_run([HEADER_15, new_row(), new_row(end_b="DC01-P04-NT01-FPP30-04")], admin_user)
    assert "Position already used by row 2" in problems(twice)


def _link_csv() -> bytes:
    from apps.catalog import exports

    return exports.link_csv(Site.objects.get(code="DC01"))


# ---------------------------------------------------------------- QA-03 link list export


def test_s13_qa03_link_list_csv(loaded, viewer_client):
    response = viewer_client.get(reverse("catalog:export_links_csv"))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    assert f'filename="DC01-links-{today()}.csv"' in response["Content-Disposition"]
    data = response.content
    assert data.startswith(b"\xef\xbb\xbf")
    assert data.count(b"\r\n") == 378 and data.count(b"\n") == 378
    rows = csv_rows(data)
    assert rows[0] == HEADER_15
    expected = corrected_rows()
    assert len(rows) == len(expected) == 378
    for got, want in zip(rows[1:], expected[1:], strict=True):
        want = list(want)
        want[7] = "active" if want[7] == "OK" else want[7]
        assert got == want + ["", "", "", ""], (got[0], got, want)


def test_s13_qa03_link_list_xlsx_and_changes(loaded, viewer_client, admin_user):
    response = viewer_client.get(reverse("catalog:export_links_xlsx"))
    assert response["Content-Type"] == xlsx.CONTENT_TYPE
    assert f'filename="DC01-links-{today()}.xlsx"' in response["Content-Disposition"]
    sheet = xlsx.read_sheet(response.content)
    assert sheet == csv_rows(download(viewer_client, "export_links_csv"))
    assert b'name="Links"' in _zip_part(response.content, "xl/workbook.xml")

    new = repatch_l0298(admin_user)
    with change_reason("Installer records", user=admin_user):
        catalog.edit_link_details(link(new), cable_id="C-0298")
    rows = {r[0]: r for r in csv_rows(download(viewer_client, "export_links_csv"))}
    assert rows["L0298"][7] == "decommissioned"
    row = rows[new]
    assert (row[1], row[7], row[5], row[6], row[11]) == (
        "NT-IT",
        "active",
        SPARE_P03,
        IT07_END,
        "C-0298",
    )
    for name in ("export_links_csv", "export_links_xlsx"):
        assert download(viewer_client, name) == download(viewer_client, name)


def _zip_part(data: bytes, name: str) -> bytes:
    import zipfile

    with zipfile.ZipFile(io.BytesIO(data)) as package:
        return package.read(name)


# ---------------------------------------------------------------- QA-04 .xlsx import


def upload(client, data: bytes, name: str):
    file = io.BytesIO(data)
    file.name = name
    return client.post(reverse("imports:upload"), {"file": file})


def test_s13_qa04_import_reads_xlsx(loaded, viewer_client, admin_client):
    data = download(viewer_client, "export_links_xlsx")
    name = f"DC01-links-{today()}.xlsx"
    response = upload(admin_client, data, name)
    assert response.status_code == 302, response.content.decode()[:400]
    batch = ImportBatch.objects.order_by("-pk").first()
    assert (batch.row_count, batch.valid_count, batch.error_count) == (377, 377, 0)
    assert batch.file_name == name
    assert batch.sha256 == hashlib.sha256(data).hexdigest()
    assert list(csv.reader(io.StringIO(batch.content))) == xlsx.read_sheet(data)
    committed = admin_client.post(
        reverse("imports:commit", args=[batch.pk]), {"reason": "Re-import check"}
    )
    assert committed.status_code == 302
    batch.refresh_from_db()
    assert (batch.created_count, batch.unchanged_count) == (0, 377)


def test_s13_qa04_bad_workbooks(loaded, admin_client):
    rows = [c for c in HEADER_15 if c != "end_b"]
    missing = xlsx.workbook([("Links", [rows])])
    response = upload(admin_client, missing, "links.xlsx")
    assert response.status_code == 400
    assert "Missing column: end_b" in response.content.decode()
    response = upload(admin_client, bytes(range(256)) * 4, "links.xlsx")
    assert response.status_code == 400
    assert "This is not an Excel workbook (.xlsx) or a CSV file." in response.content.decode()


# ---------------------------------------------------------------- QA-05 round trip


def test_s13_qa05_export_import_export_is_identical(loaded, viewer_client, admin_user):
    repatch_l0298(admin_user)
    with change_reason("Equipment removed", user=admin_user):
        catalog.decommission_link(link("L0299"))
    with change_reason("New uplink", user=admin_user):
        catalog.add_link(position(SPARE_P01), position(SPARE_P02), status=Link.Status.PLANNED)
    with change_reason("Installer records", user=admin_user):
        catalog.edit_link_details(
            link("L0001"),
            cable_id="TRK-0001",
            length_m=Decimal("12.5"),
            polarity="Method B",
            install_date=datetime.date(2026, 11, 20),
        )
    total = Link.objects.count()
    assert total == 379
    for name, file_name in (
        ("export_links_csv", "round-trip.csv"),
        ("export_links_xlsx", "round-trip.xlsx"),
    ):
        first = download(viewer_client, name)
        changes = Change.objects.count()
        batch = imports.create_batch(file_name=file_name, data=first, user=admin_user)
        assert batch.error_count == 0, batch.errors[:3]
        batch = imports.run(batch, commit=True, reason="Round trip", user=admin_user)
        assert batch.outcome == ImportBatch.Outcome.COMMITTED
        assert (batch.created_count, batch.unchanged_count) == (0, total)
        assert Change.objects.count() == changes
        assert download(viewer_client, name) == first, name


# ---------------------------------------------------------------- QA-06 site grid


def cell(sheet: list[list[str]], ref: str) -> str:
    match = re.match(r"^([A-Z]+)(\d+)$", ref)
    row, column = int(match[2]) - 1, xlsx.column_index(match[1])
    if row >= len(sheet) or column >= len(sheet[row]):
        return ""
    return sheet[row][column]


def test_s13_qa06_site_grid(loaded, viewer_client, admin_user):
    response = viewer_client.get(reverse("catalog:export_site_grid"))
    assert f'filename="DC01-grid-{today()}.xlsx"' in response["Content-Disposition"]
    assert b'name="DC01"' in _zip_part(response.content, "xl/workbook.xml")
    sheet = xlsx.read_sheet(response.content)
    with_cells = [r for r in corrected_rows()[1:] if re.match(r"^[A-Z]+\d+$", r[8])]
    assert len(with_cells) == 372
    for row in with_cells:
        assert cell(sheet, row[8]) == f"{row[5]} -> {row[6]}", row[0]
    assert cell(sheet, "C2") == "DC01-P01-NT01-FPP42-01 -> DC01-P01-IT01-FPP41-01"
    assert cell(sheet, "F14") == "DC01-P01-NT01-FPP30-04 -> spare"
    positions = [v for r in sheet for v in r if re.match(r"^DC01-P0\d-NT0\d-[FC]PP\d\d-0\d -> ", v)]
    assert len(positions) == 416
    assert sum(v.endswith(" -> spare") for v in positions) == 8
    headers = {"C1": "DC01-P01-NT01", "J1": "DC01-P01-NT02", "Q1": "DC01-P02-NT01"}
    headers |= {"X1": "DC01-P02-NT02", "C60": "DC01-P04-NT01", "Q60": "DC01-P03-NT01"}
    for ref, value in headers.items():
        assert cell(sheet, ref) == value, ref
    assert (cell(sheet, "A2"), cell(sheet, "B2")) == ("U42", "FPP42")

    repatch_l0298(admin_user)
    sheet = xlsx.read_sheet(download(viewer_client, "export_site_grid"))
    assert cell(sheet, "Q67") == f"{NT01_END} -> spare"
    assert cell(sheet, "T73") == f"{SPARE_P03} -> {IT07_END}"


# ---------------------------------------------------------------- QA-07 single rack


def rack(label: str) -> Rack:
    site, room, code = label.split("-")
    return Rack.objects.get(room__site__code=site, room__code=room, code=code)


def test_s13_qa07_rack_grid(loaded, viewer_client):
    it07 = rack("DC01-P03-IT07")
    response = viewer_client.get(reverse("catalog:export_rack_grid", args=[it07.pk]))
    assert f'filename="DC01-P03-IT07-grid-{today()}.xlsx"' in response["Content-Disposition"]
    assert b'name="DC01-P03-IT07"' in _zip_part(response.content, "xl/workbook.xml")
    sheet = xlsx.read_sheet(response.content)
    assert sheet[0] == ["U", "Panel", "01", "02", "03", "04"]
    assert [r[0] for r in sheet[1:]] == [f"U{u}" for u in range(42, 0, -1)]
    u41 = sheet[1 + 42 - 41]
    assert u41[1] == "FPP41"
    assert u41[2] == f"{IT07_END} -> {NT01_END}"
    u39 = sheet[1 + 42 - 39]
    assert u39[1] == "CPP39" and all(" -> " in v for v in u39[2:6])
    u40 = sheet[1 + 42 - 40]
    assert u40[0] == "U40" and not any(u40[1:])

    tr01 = xlsx.read_sheet(download(viewer_client, "export_rack_grid", rack("DC01-TR01-CR01").pk))
    fpp13 = next(r for r in tr01 if len(r) > 1 and r[1] == "FPP13")
    for n, value in zip((2, 3, 4), fpp13[3:6], strict=True):
        assert value == f"DC01-TR01-CR01-FPP13-0{n} -> spare"


# ---------------------------------------------------------------- QA-08 PDF

OBJECT = re.compile(rb"(\d+) 0 obj\n(.*?)\nendobj\n", re.S)
STRING = re.compile(rb"\(((?:\\.|[^\\)])*)\) Tj")


def _unescape(raw: bytes) -> str:
    out = bytearray()
    i = 0
    while i < len(raw):
        b = raw[i]
        if b == 0x5C:
            nxt = raw[i + 1 : i + 4]
            if nxt[:1].isdigit():
                out.append(int(nxt, 8))
                i += 4
                continue
            out.append(raw[i + 1])
            i += 2
            continue
        out.append(b)
        i += 1
    return out.decode("cp1252")


def read_pdf(data: bytes) -> list[dict]:
    """Pages (in object order) with their media box and text."""
    assert data.startswith(b"%PDF-1.4\n") and data.rstrip().endswith(b"%%EOF")
    objects = {int(n): body for n, body in OBJECT.findall(data)}
    xref = int(re.search(rb"startxref\n(\d+)", data).group(1))
    assert data[xref : xref + 4] == b"xref"
    pages = []
    for number in sorted(objects):
        body = objects[number]
        if b"/Type /Page " not in body:
            continue
        box = [float(v) for v in re.search(rb"/MediaBox \[([^\]]+)\]", body).group(1).split()]
        raw = objects[int(re.search(rb"/Contents (\d+) 0 R", body).group(1))]
        content = zlib.decompress(raw[raw.index(b"stream\n") + 7 : raw.rindex(b"\nendstream")])
        text = " ".join(_unescape(s) for s in STRING.findall(content))
        pages.append({"box": box, "text": text, "dashed": b"] 0 d" in content})
    return pages


def test_s13_qa08_rack_pdf(loaded, viewer_client, admin_user):
    it07 = rack("DC01-P03-IT07")
    response = viewer_client.get(reverse("catalog:export_rack_pdf", args=[it07.pk]))
    assert response["Content-Type"] == "application/pdf"
    assert f'filename="DC01-P03-IT07-elevation-{today()}.pdf"' in response["Content-Disposition"]
    pages = read_pdf(response.content)
    assert len(pages) == 1
    assert pages[0]["box"] == [0, 0, 595.28, 841.89]
    for word in ("DC01-P03-IT07", "IT rack", "FPP41", "Fiber", "L0298", NT01_END, "CPP39"):
        assert word in pages[0]["text"], word
    assert "Copper" in pages[0]["text"]

    nt01 = rack("DC01-P03-NT01")
    page = read_pdf(download(viewer_client, "export_rack_pdf", nt01.pk))[0]
    assert "FPP30" in page["text"] and "04 · Spare" in page["text"] and page["dashed"]
    with change_reason("New uplink", user=admin_user):
        catalog.add_link(position(SPARE_P03), position(SPARE_P02), status=Link.Status.PLANNED)
    page = read_pdf(download(viewer_client, "export_rack_pdf", nt01.pk))[0]
    assert "Planned" in page["text"]

    p03 = Room.objects.get(site__code="DC01", code="P03")
    room = read_pdf(download(viewer_client, "export_room_pdf", p03.pk))
    assert len(room) == 11
    assert room[0]["text"].startswith("DC01-P03-NT01 ")


# ---------------------------------------------------------------- QA-09 page and ways in


class Page(HTMLParser):
    def __init__(self, html: str):
        super().__init__()
        self.anchors: list[dict] = []
        self.options: dict[str, list[str]] = {}
        self._select = None
        self._anchor = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "a":
            self._anchor = {"attrs": a, "text": ""}
            self.anchors.append(self._anchor)
        elif tag == "select":
            self._select = a.get("data-choices", a.get("name", ""))
            self.options[self._select] = []
        elif tag == "option" and self._select is not None:
            self.options[self._select].append(a.get("value", ""))

    def handle_endtag(self, tag):
        if tag == "a":
            self._anchor = None
        elif tag == "select":
            self._select = None

    def handle_data(self, data):
        if self._anchor is not None:
            self._anchor["text"] += data

    def href(self, text: str) -> list[str]:
        return [a["attrs"]["href"] for a in self.anchors if " ".join(a["text"].split()) == text]

    def action(self, name: str) -> str:
        return next(
            a["attrs"]["href"] for a in self.anchors if a["attrs"].get("data-action") == name
        )


def test_s13_qa09_exports_page_and_ways_in(loaded, viewer_client):
    response = viewer_client.get(reverse("catalog:exports"))
    assert response.status_code == 200
    html = Page(response.content.decode())
    assert "<h1>Exports</h1>" in response.content.decode()
    downloads = {a["attrs"].get("data-download"): a["attrs"]["href"] for a in html.anchors}
    assert downloads["links-xlsx"] == "/exports/links.xlsx"
    assert downloads["links-csv"] == "/exports/links.csv"
    assert downloads["utilisation-xlsx"] == "/utilisation/export.xlsx"
    assert downloads["utilisation-csv"] == "/utilisation/export.csv"
    assert downloads["history-csv"] == "/history/export.csv"
    assert len(html.options["grid"]) == 47 and html.options["grid"][0] == "site"
    assert len([o for o in html.options["pdf"] if o.startswith("rack-")]) == 46
    assert len([o for o in html.options["pdf"] if o.startswith("room-")]) == 6
    nav = [a for a in html.anchors if a["text"].strip() == "Exports"]
    assert nav and nav[0]["attrs"].get("aria-current") == "page"

    chosen = viewer_client.get(reverse("catalog:export_choose"), {"what": "grid", "target": "site"})
    assert chosen.status_code == 302 and chosen["Location"] == "/exports/grid.xlsx"

    it07 = rack("DC01-P03-IT07")
    elevation = Page(viewer_client.get(reverse("catalog:rack", args=[it07.pk])).content.decode())
    assert elevation.action("export-excel") == f"/exports/racks/{it07.pk}/grid.xlsx"
    assert elevation.action("export-pdf") == f"/exports/racks/{it07.pk}/elevation.pdf"
    assert elevation.href("Export Excel") and elevation.href("Export PDF")
    overview = Page(viewer_client.get(reverse("catalog:site", args=["DC01"])).content.decode())
    assert overview.href("Export site (Excel)") == ["/exports/grid.xlsx"]


# ---------------------------------------------------------------- QA-10 everyone, no changes


def export_urls() -> list[str]:
    it07 = rack("DC01-P03-IT07")
    p03 = Room.objects.get(site__code="DC01", code="P03")
    return [
        reverse("catalog:exports"),
        reverse("catalog:export_links_csv"),
        reverse("catalog:export_links_xlsx"),
        reverse("catalog:export_site_grid"),
        reverse("catalog:export_rack_grid", args=[it07.pk]),
        reverse("catalog:export_rack_pdf", args=[it07.pk]),
        reverse("catalog:export_room_pdf", args=[p03.pk]),
    ]


def test_s13_qa10_everyone_exports_nothing_changes(loaded, viewer_client, admin_client):
    changes, batches = Change.objects.count(), ImportBatch.objects.count()
    for url in export_urls():
        assert viewer_client.get(url).status_code == 200, url
        # Viewers' writes are refused by the S01 guard (403); for administrators the export
        # pages accept no writes at all (405).
        assert viewer_client.post(url).status_code == 403, url
        assert admin_client.post(url).status_code == 405, url
    missing = 999999
    assert viewer_client.get(reverse("catalog:export_rack_grid", args=[missing])).status_code == 404
    assert viewer_client.get(reverse("catalog:export_rack_pdf", args=[missing])).status_code == 404
    assert viewer_client.get(reverse("catalog:export_room_pdf", args=[missing])).status_code == 404
    assert (Change.objects.count(), ImportBatch.objects.count()) == (changes, batches)


# ---------------------------------------------------------------- QA-11 speed


def timed(fn):
    with CaptureQueriesContext(connection) as queries:
        start = time.perf_counter()
        response = fn()
        seconds = time.perf_counter() - start
    return response, len(queries), seconds


def test_s13_qa11_speed(loaded, viewer_client):
    viewer_client.get(reverse("catalog:exports"))  # warm up the session and templates
    it07 = rack("DC01-P03-IT07")
    p03 = Room.objects.get(site__code="DC01", code="P03")
    checks = [
        ("link list CSV", reverse("catalog:export_links_csv"), 1),
        ("link list XLSX", reverse("catalog:export_links_xlsx"), 1),
        ("site grid", reverse("catalog:export_site_grid"), 1),
        ("rack grid", reverse("catalog:export_rack_grid", args=[it07.pk]), 1),
        ("rack PDF", reverse("catalog:export_rack_pdf", args=[it07.pk]), 1),
        ("exports page", reverse("catalog:exports"), 1),
        ("room PDF", reverse("catalog:export_room_pdf", args=[p03.pk]), 2),
    ]
    for name, url, limit in checks:
        response, count, seconds = timed(lambda url=url: viewer_client.get(url))
        assert response.status_code == 200, name
        assert count <= 20, f"{name}: {count} queries"
        assert seconds < limit, f"{name}: {seconds:.2f} s"
