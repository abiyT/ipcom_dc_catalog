"""S10 · Rack QR pages and labels: automated QA points S10-QA-01 to S10-QA-12.

Run one point with `pytest -k s10_qa03`. Every test uses loaded DC01 (built and imported once per
run, S07 amendment v2); changes made inside a test are rolled back after it. Phone panels carry
data-panel and data-open; position rows data-position, data-far and data-link; ports data-port
and data-status; labels in the sheet preview data-label and data-qr. PDFs are read back with
the small reader at the end of this file.

Changed by S18 (2026-12-04): QR codes encode the rack's public address `/q/<rack QR key>/`
instead of `/r/<rack id>/` (S10-QA-01, 02, 08, 09, 10 and 16); `/r/` pages are unchanged.
"""

from __future__ import annotations

import re
import time
import zlib
from html.parser import HTMLParser

import pytest
import segno
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.catalog import labels_sheet, qr
from apps.catalog import services as catalog
from apps.catalog.history import change_reason
from apps.catalog.models import Panel, Port, Rack, Room
from apps.core import pdf
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db

NT01_PANELS = ["FPP42", "FPP40", "FPP38", "FPP36", "FPP34", "FPP32", "FPP30"] + [
    "CPP09", "CPP08", "CPP06", "CPP05", "CPP03", "CPP02",
]  # fmt: skip
NT01_U = [42, 40, 38, 36, 34, 32, 30, 9, 8, 6, 5, 3, 2]
P03_RACKS = ["NT01", "NT02"] + [f"IT{n:02d}" for n in range(1, 10)]


def squash(parts: list[str]) -> str:
    return " ".join(" ".join(parts).split())


class Page(HTMLParser):
    """Elements with a data-* attribute and anchors (with text and children), and the text."""

    def __init__(self, html: str):
        super().__init__()
        self.html = html
        self.items: list[dict] = []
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
                "children": [],
            }
            for parent in self._open:
                parent["children"].append(item)
            self.items.append(item)
            self._open.append(item)
        if tag == "h1":
            self._in_h1 = True
        if tag not in ("br", "img", "input", "link", "meta", "rect", "path"):
            self._stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if any(k.startswith("data-") for k in a):
            item = {
                "tag": tag,
                "attrs": a,
                "classes": a.get("class", "").split(),
                "text": "",
                "depth": len(self._stack),
                "children": [],
            }
            for parent in self._open:
                parent["children"].append(item)
            self.items.append(item)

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

    def one(self, attribute: str, value: str | None = None) -> dict:
        (found,) = self.having(attribute, value)
        return found

    @property
    def anchors(self) -> list[dict]:
        return [i for i in self.items if i["tag"] == "a"]


def get(client: Client, url: str) -> Page:
    response = client.get(url)
    assert response.status_code == 200, (url, response.status_code)
    return Page(response.content.decode())


def rack(label: str) -> Rack:
    site, room_code, code = label.split("-")
    return Rack.objects.select_related("room__site").get(
        room__site__code=site, room__code=room_code, code=code
    )


def room(code: str) -> Room:
    return Room.objects.get(site__code="DC01", code=code)


def port(label: str) -> Port:
    site, room_code, rack_code, panel_code, position, number = label.split("-")
    media = "fiber" if panel_code.startswith("FPP") else "copper"
    return Port.objects.get(
        position__panel=Panel.objects.get(
            rack=rack(f"{site}-{room_code}-{rack_code}"),
            media=media,
            u_position=int(panel_code[3:]),
        ),
        position__number=int(position),
        number=int(number[1:]),
    )


def rows(page: Page) -> list[tuple[str, str, str]]:
    return [
        (i["attrs"]["data-position"], i["attrs"]["data-far"], i["attrs"]["data-link"])
        for i in page.having("data-position")
    ]


# ---------------------------------------------------------------- a small PDF reader

OBJECT = re.compile(rb"(\d+) 0 obj\n(.*?)\nendobj\n", re.S)
STRING = re.compile(rb"\(((?:\\.|[^\\)])*)\) Tj")
RECT_STROKE = re.compile(rb"([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+) re S")


def _unescape(raw: bytes) -> str:
    out = bytearray()
    i = 0
    while i < len(raw):
        b = raw[i]
        if b == 0x5C:  # backslash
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


def _pdf_string(body: bytes, key: bytes) -> str:
    match = re.search(key + rb" \(((?:\\.|[^\\)])*)\)", body)
    return _unescape(match.group(1)) if match else ""


def read_pdf(data: bytes) -> list[dict]:
    """Pages with media box, text lines, stroked rectangles and links (rect, URI)."""
    assert data.startswith(b"%PDF-1.4\n")
    assert data.rstrip().endswith(b"%%EOF")
    objects = {int(n): body for n, body in OBJECT.findall(data)}
    xref = int(re.search(rb"startxref\n(\d+)", data).group(1))
    assert data[xref : xref + 4] == b"xref"
    pages = []
    for body in objects.values():
        if b"/Type /Page " not in body:
            continue
        box = [float(v) for v in re.search(rb"/MediaBox \[([^\]]+)\]", body).group(1).split()]
        content_id = int(re.search(rb"/Contents (\d+) 0 R", body).group(1))
        raw = objects[content_id]
        stream = raw[raw.index(b"stream\n") + 7 : raw.rindex(b"\nendstream")]
        content = zlib.decompress(stream)
        links = []
        annots = re.search(rb"/Annots \[([^\]]+)\]", body)
        for annot_id in re.findall(rb"(\d+) 0 R", annots.group(1)) if annots else []:
            annot = objects[int(annot_id)]
            rect = [float(v) for v in re.search(rb"/Rect \[([^\]]+)\]", annot).group(1).split()]
            links.append((rect, _pdf_string(annot, rb"/URI")))
        pages.append(
            {
                "box": box,
                "text": [_unescape(s) for s in STRING.findall(content)],
                "boxes": [tuple(float(v) for v in m) for m in RECT_STROKE.findall(content)],
                "links": links,
            }
        )
    return pages


def pdf_pages(client: Client, url: str) -> tuple[object, list[dict]]:
    response = client.get(url)
    assert response.status_code == 200, (url, response.status_code)
    assert response["Content-Type"] == "application/pdf"
    return response, read_pdf(response.content)


def overlaps(a, b) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return (
        ax < bx + bw - 0.01 and bx < ax + aw - 0.01 and ay < by + bh - 0.01 and by < ay + ah - 0.01
    )


# ---------------------------------------------------------------- QA points


def test_s10_qa01_qr_payload_by_permanent_id(loaded, settings, viewer_client, admin_user):
    racks = list(Rack.objects.filter(room__site__code="DC01"))
    assert len(racks) == 46
    it07 = rack("DC01-P03-IT07")
    for base in ("https://dccatalog.example", "https://dccatalog.example/"):
        settings.CATALOG_PUBLIC_URL = base
        urls = {qr.rack_url(r) for r in racks}
        assert len(urls) == 46
        assert qr.rack_url(it07) == f"https://dccatalog.example/q/{it07.qr_key}/"

    before = qr.rack_url(it07)
    with change_reason("Test rename", user=admin_user):
        it07.code = "IT10"
        it07.save()
    assert qr.rack_url(it07) == before
    html = get(viewer_client, f"/qr/labels/?scope=selected&rack={it07.pk}")
    label = html.one("data-label")
    assert label["attrs"]["data-label"] == "DC01-P03-IT10"
    assert label["attrs"]["data-qr"] == before

    settings.CATALOG_PUBLIC_URL = ""
    html = get(viewer_client, f"/qr/labels/?scope=selected&rack={it07.pk}")
    assert html.one("data-label")["attrs"]["data-qr"] == f"http://testserver/q/{it07.qr_key}/"


def test_s10_qa02_qr_code_content(loaded, viewer_client, settings):
    settings.CATALOG_PUBLIC_URL = ""
    it07 = rack("DC01-P03-IT07")
    url = f"http://testserver/q/{it07.qr_key}/"
    code = qr.code(url)
    reference = segno.make_qr(url, error="m", boost_error=False)
    assert not reference.is_micro
    assert code.error == "M" and str(reference.error).upper() == "M"
    assert code.version == reference.version
    matrix = reference.matrix
    assert code.size == len(matrix) + 2 * qr.QUIET_ZONE
    dark = {
        (r + qr.QUIET_ZONE, c + qr.QUIET_ZONE)
        for r, row in enumerate(matrix)
        for c, value in enumerate(row)
        if value
    }
    covered = set()
    for r, c, n in code.runs:
        for k in range(n):
            assert (r, c + k) not in covered
            covered.add((r, c + k))
    assert covered == dark

    svg = qr.svg(code, "QR code for DC01-P03-IT07")
    assert "<title>QR code for DC01-P03-IT07</title>" in svg
    assert sum(int(n) for n in re.findall(r"h(\d+)v1", svg)) == len(dark)
    html = get(viewer_client, f"/qr/labels/?scope=selected&rack={it07.pk}")
    assert "<title>QR code for DC01-P03-IT07</title>" in html.html


def test_s10_qa03_phone_rack_page_for_an_it_rack(loaded, viewer_client):
    it07 = rack("DC01-P03-IT07")
    html = get(viewer_client, f"/r/{it07.pk}/")
    assert "DC01 / P03" in html.text
    assert html.h1.strip() == "DC01-P03-IT07"
    assert "IT rack · 2 panels · 8 of 8 positions in use" in html.text
    panels = html.having("data-panel")
    assert [p["attrs"]["data-panel"] for p in panels] == ["FPP41", "CPP39"]
    assert all(p["attrs"]["data-open"] == "1" for p in panels)
    assert "U41" in panels[0]["text"] and "Fiber · MPO-24" in panels[0]["text"]
    assert "U39" in panels[1]["text"] and "Copper · UTP-6" in panels[1]["text"]
    assert rows(html) == [
        ("FPP41-01", "NT01 · FPP36-01", "L0298"),
        ("FPP41-02", "NT01 · FPP36-02", "L0299"),
        ("FPP41-03", "NT02 · FPP40-01", "L0335"),
        ("FPP41-04", "NT02 · FPP40-02", "L0336"),
        ("CPP39-01", "NT01 · CPP05-01", "L0319"),
        ("CPP39-02", "NT01 · CPP05-02", "L0320"),
        ("CPP39-03", "NT02 · CPP08-01", "L0355"),
        ("CPP39-04", "NT02 · CPP08-02", "L0356"),
    ]
    for item in html.having("data-position"):
        assert item["attrs"]["href"] == f"/r/{it07.pk}/{item['attrs']['data-position']}/"
    assert any(a["attrs"].get("href") == f"/racks/{it07.pk}/" for a in html.anchors)
    assert viewer_client.get("/r/999999/").status_code == 404


def test_s10_qa04_network_rack_folding_and_jump(loaded, viewer_client):
    nt01 = rack("DC01-P03-NT01")
    base = f"/r/{nt01.pk}/"
    html = get(viewer_client, base)
    assert "Network rack · 13 panels · 51 of 52 positions in use" in html.text
    panels = html.having("data-panel")
    assert [p["attrs"]["data-panel"] for p in panels] == NT01_PANELS
    assert all(p["attrs"]["data-open"] == "0" for p in panels)
    for p in panels:
        expected = "3/4" if p["attrs"]["data-panel"] == "FPP30" else "4/4"
        assert expected in p["text"], p["attrs"]
    options = re.findall(r'<option value="([A-Z0-9]+)"[^>]*>([^<]+)</option>', html.html)
    assert options == [
        (code, f"U{u} · {code}") for code, u in zip(NT01_PANELS, NT01_U, strict=True)
    ]
    assert html.having("data-jump")

    html = get(viewer_client, f"{base}?open=FPP36")
    opened = [
        p["attrs"]["data-panel"]
        for p in html.having("data-panel")
        if p["attrs"]["data-open"] == "1"
    ]
    assert opened == ["FPP36"]
    assert [r for r in rows(html) if r[0].startswith("FPP36")] == [
        ("FPP36-01", "IT07 · FPP41-01", "L0298"),
        ("FPP36-02", "IT07 · FPP41-02", "L0299"),
        ("FPP36-03", "IT08 · FPP41-01", "L0300"),
        ("FPP36-04", "IT08 · FPP41-02", "L0301"),
    ]

    html = get(viewer_client, f"{base}?open=FPP30")
    assert [r for r in rows(html) if r[0].startswith("FPP30")] == [
        ("FPP30-01", "P04-NT01 · FPP30-01", "L0215"),
        ("FPP30-02", "P04-NT02 · FPP30-01", "L0262"),
        ("FPP30-03", "NT02 · FPP30-03", "L0306"),
        ("FPP30-04", "", ""),
    ]
    spare = html.one("data-position", "FPP30-04")
    assert "pos-spare" in spare["classes"] and "Spare" in spare["text"]

    html = get(viewer_client, f"{base}?open=FPP34")
    assert ("FPP34-03", "TR01-CR01 · FPP11-01", "L0304") in rows(html)


def test_s10_qa05_media_filter_on_the_phone_page(loaded, viewer_client):
    nt01 = rack("DC01-P03-NT01")
    base = f"/r/{nt01.pk}/"
    html = get(viewer_client, f"{base}?media=copper")
    assert [p["attrs"]["data-panel"] for p in html.having("data-panel")] == NT01_PANELS[7:]
    assert "24 of 24 copper positions in use" in html.text
    html = get(viewer_client, f"{base}?media=fiber")
    assert [p["attrs"]["data-panel"] for p in html.having("data-panel")] == NT01_PANELS[:7]
    assert "27 of 28 fiber positions in use" in html.text

    html = get(viewer_client, f"{base}?open=FPP36&media=fiber")
    filters = {
        a["text"]: a["attrs"]["href"] for a in html.anchors if "toggle-option" in a["classes"]
    }
    assert filters == {
        "All": f"{base}?open=FPP36",
        "Fiber": f"{base}?media=fiber&open=FPP36",
        "Copper": f"{base}?media=copper&open=FPP36",
    }
    html = get(viewer_client, f"{base}?media=xyz")
    assert len(html.having("data-panel")) == 13


def test_s10_qa06_phone_position_page(loaded, viewer_client, admin_user):
    it07 = rack("DC01-P03-IT07")
    nt01 = rack("DC01-P03-NT01")
    url = f"/r/{it07.pk}/FPP41-01/"
    html = get(viewer_client, url)
    assert any(a["attrs"].get("href") == f"/r/{it07.pk}/" for a in html.anchors)
    assert "FPP41-01" in html.h1 and "Fiber · MPO-24" in html.h1
    assert html.one("data-far-end")["text"] == "DC01-P03-NT01-FPP36-01"
    link = html.one("data-link-id")
    assert link["text"] == "L0298" and link["attrs"]["href"] == "/links/L0298/"
    assert "L0298 · active" in html.text
    ports = html.having("data-port")
    assert [p["attrs"]["data-port"] for p in ports] == [f"FPP41-01-P{n:02d}" for n in range(1, 13)]
    assert {p["attrs"]["data-status"] for p in ports} == {"in_use"}
    assert html.one("data-trace")["attrs"]["href"] == "/trace/?from=DC01-P03-IT07-FPP41-01"

    with change_reason("Test port status", user=admin_user):
        catalog.set_port_condition(port("DC01-P03-IT07-FPP41-01-P07"), Port.Condition.FAULTY)
        catalog.set_port_condition(port("DC01-P03-IT07-FPP41-01-P08"), Port.Condition.RESERVED)
    html = get(viewer_client, url)
    p07 = html.one("data-port", "FPP41-01-P07")
    assert p07["attrs"]["data-status"] == "faulty" and "×" in p07["text"]
    assert "faulty" in p07["text"]
    assert html.one("data-port", "FPP41-01-P08")["attrs"]["data-status"] == "reserved"

    html = get(viewer_client, f"/r/{it07.pk}/CPP39-01/")
    assert len(html.having("data-port")) == 6 and "Copper · UTP-6" in html.h1

    html = get(viewer_client, f"/r/{nt01.pk}/FPP30-04/")
    assert "Spare" in html.text and "No link on this position" in html.text
    statuses = [p["attrs"]["data-status"] for p in html.having("data-port")]
    assert statuses == ["free"] * 12

    for bad in (f"/r/{it07.pk}/FPP36-01/", f"/r/{it07.pk}/XYZ/"):
        assert viewer_client.get(bad).status_code == 404, bad


def test_s10_qa07_sign_in_keeps_the_deep_link(loaded, viewer_user):
    it07 = rack("DC01-P03-IT07")
    for target in (f"/r/{it07.pk}/", f"/r/{it07.pk}/FPP41-01/"):
        client = Client()
        response = client.get(target)
        assert response.status_code == 302
        assert response["Location"] == f"/sign-in/?next={target}"
        html = get(client, response["Location"])
        assert "Sign in to open rack DC01-P03-IT07" in html.text
        response = client.post(
            "/sign-in/", {"username": "tech.viewer", "password": PASSWORD, "next": target}
        )
        assert response.status_code == 302
        assert response["Location"] == target
        assert client.get(target).status_code == 200

    plain = get(Client(), "/sign-in/")
    assert "Sign in to open rack" not in plain.text


def labels_of(html: Page) -> list[str]:
    return [i["attrs"]["data-label"] for i in html.having("data-label")]


def test_s10_qa08_label_sheet_page(loaded, viewer_client, settings):
    settings.CATALOG_PUBLIC_URL = ""
    html = get(viewer_client, "/qr/labels/")
    assert labels_of(html) == [f"DC01-P01-{code}" for code in P03_RACKS]
    assert html.having("data-public-url-warning")

    p03 = room("P03")
    html = get(viewer_client, f"/qr/labels/?scope=room&room={p03.pk}")
    assert labels_of(html) == [f"DC01-P03-{code}" for code in P03_RACKS]
    nt01 = html.one("data-label", "DC01-P03-NT01")
    for text in ("Network rack · Pod 3", "13 panels · 7 fiber, 6 copper", "Scan to open this rack"):
        assert text in nt01["text"], text
    it07 = html.one("data-label", "DC01-P03-IT07")
    assert "IT rack · Pod 3" in it07["text"] and "2 panels · 1 fiber, 1 copper" in it07["text"]
    for item in html.having("data-label"):
        target = rack(item["attrs"]["data-label"])
        assert item["attrs"]["data-qr"] == f"http://testserver/q/{target.qr_key}/"

    html = get(viewer_client, f"/qr/labels/?scope=room&room={room('TR01').pk}")
    assert labels_of(html) == ["DC01-TR01-CR01"]
    tr = html.one("data-label", "DC01-TR01-CR01")
    assert "Cross-connect rack · Telecom room 1" in tr["text"]
    assert "8 panels · 3 fiber, 5 copper" in tr["text"]

    html = get(viewer_client, "/qr/labels/?scope=site")
    assert len(labels_of(html)) == 46
    sheets = html.having("data-sheet")
    assert [len([c for c in s["children"] if "data-label" in c["attrs"]]) for s in sheets] == [
        12, 12, 12, 10,
    ]  # fmt: skip

    it07_rack, nt01_rack = rack("DC01-P03-IT07"), rack("DC01-P03-NT01")
    html = get(viewer_client, f"/qr/labels/?scope=selected&rack={it07_rack.pk}&rack={nt01_rack.pk}")
    assert labels_of(html) == ["DC01-P03-NT01", "DC01-P03-IT07"]

    html = get(viewer_client, f"/qr/labels/?scope=room&room={p03.pk}&start=5")
    first = html.having("data-sheet")[0]["children"]
    slots = [c for c in first if "data-slot-empty" in c["attrs"] or "data-label" in c["attrs"]]
    kinds = ["empty" if "data-slot-empty" in c["attrs"] else "label" for c in slots]
    assert kinds[:5] == ["empty", "empty", "empty", "empty", "label"]

    for start in ("0", "13", "x"):
        html = get(viewer_client, f"/qr/labels/?scope=room&room={p03.pk}&start={start}")
        assert "Start at a label position from 1 to 12" in html.text, start
        assert not labels_of(html)
    html = get(viewer_client, "/qr/labels/?scope=selected")
    assert "Select at least one rack." in html.text

    settings.CATALOG_PUBLIC_URL = "https://dccatalog.example"
    assert not get(viewer_client, "/qr/labels/").having("data-public-url-warning")


def test_s10_qa09_label_pdf_layout(loaded, viewer_client, settings):
    settings.CATALOG_PUBLIC_URL = ""
    today = timezone.localdate().isoformat()
    p03 = room("P03")
    response, pages = pdf_pages(viewer_client, f"/qr/labels.pdf?scope=room&room={p03.pk}")
    assert response["Content-Disposition"] == (
        f'attachment; filename="DC01-rack-qr-labels-P03-{today}.pdf"'
    )
    assert len(pages) == 1
    page = pages[0]
    assert [round(v) for v in page["box"]] == [0, 0, 595, 842]
    expected = [rack(f"DC01-P03-{code}") for code in P03_RACKS]
    assert [uri for _, uri in page["links"]] == [
        f"http://testserver/q/{r.qr_key}/" for r in expected
    ]
    for r in expected:
        assert r.label in page["text"]
    assert page["text"].count("Scan to open this rack") == 11
    assert page["text"].count("Awash Bank") == 11
    for rect, _ in page["links"]:
        x1, y1, x2, y2 = rect
        assert x2 - x1 >= 99 and y2 - y1 >= 99, rect

    boxes = page["boxes"]
    assert len(boxes) == 11
    width, height = page["box"][2], page["box"][3]
    for i, box in enumerate(boxes):
        x, y, w, h = box
        assert 0 <= x and 0 <= y and x + w <= width and y + h <= height, box
        for other in boxes[i + 1 :]:
            assert not overlaps(box, other), (box, other)
    for rect, _ in page["links"]:
        x1, y1, x2, y2 = rect
        assert any(
            bx <= x1 and by <= y1 and x2 <= bx + bw and y2 <= by + bh for bx, by, bw, bh in boxes
        )

    _, pages = pdf_pages(viewer_client, f"/qr/labels.pdf?scope=room&room={p03.pk}&logo=0")
    assert "Awash Bank" not in pages[0]["text"]


def test_s10_qa10_label_pdf_scopes_and_pages(loaded, viewer_client, settings):
    settings.CATALOG_PUBLIC_URL = ""
    response, pages = pdf_pages(viewer_client, "/qr/labels.pdf?scope=site")
    assert "-site-" in response["Content-Disposition"]
    assert [len(p["links"]) for p in pages] == [12, 12, 12, 10]

    p03 = room("P03")
    _, pages = pdf_pages(viewer_client, f"/qr/labels.pdf?scope=room&room={p03.pk}&start=5")
    assert [len(p["links"]) for p in pages] == [8, 3]
    x, y, w, h = labels_sheet.LAYOUT.box(4)
    (x1, y1, x2, y2), _ = pages[0]["links"][0]
    assert x <= x1 and x2 <= x + w and y <= y1 and y2 <= y + h

    it07 = rack("DC01-P03-IT07")
    response, pages = pdf_pages(viewer_client, f"/qr/labels.pdf?scope=selected&rack={it07.pk}")
    assert "-selected-" in response["Content-Disposition"]
    assert [len(p["links"]) for p in pages] == [1]
    assert viewer_client.get(f"/qr/labels.pdf?scope=room&room={p03.pk}&start=13").status_code == 400

    # The writer on its own: pages, sizes, text with escapes and links read back.
    document = pdf.Document(title="Test")
    first = document.page()
    first.text(72, 770, "Awash (Bank) · back\\slash", font="Helvetica-Bold", size=12)
    first.link(72, 600, 100, 100, "https://example.test/r/1/")
    second = document.page((300, 200))
    second.text(10, 10, "Second", font="Courier", size=8)
    pages = read_pdf(document.bytes())
    assert len(pages) == 2
    assert pages[0]["text"] == ["Awash (Bank) · back\\slash"]
    assert pages[0]["links"] == [([72.0, 600.0, 172.0, 700.0], "https://example.test/r/1/")]
    assert pages[1]["box"] == [0.0, 0.0, 300.0, 200.0] and pages[1]["text"] == ["Second"]


def test_s10_qa11_ways_in(loaded, viewer_client):
    def action(html: Page, name: str) -> str:
        return html.one("data-action", name)["attrs"]["href"]

    assert action(get(viewer_client, "/sites/DC01/"), "print-labels") == "/qr/labels/?scope=site"
    p03 = room("P03")
    html = get(viewer_client, f"/rooms/{p03.pk}/")
    assert action(html, "print-labels") == f"/qr/labels/?scope=room&room={p03.pk}"
    it07 = rack("DC01-P03-IT07")
    html = get(viewer_client, f"/racks/{it07.pk}/")
    assert action(html, "phone-view") == f"/r/{it07.pk}/"
    assert action(html, "print-label") == f"/qr/labels/?scope=selected&rack={it07.pk}"


def test_s10_qa12_speed(loaded, viewer_client, settings):
    settings.CATALOG_PUBLIC_URL = ""
    nt01, it07 = rack("DC01-P03-NT01"), rack("DC01-P03-IT07")
    urls = (
        f"/r/{nt01.pk}/?open=FPP36",
        f"/r/{it07.pk}/",
        f"/r/{it07.pk}/FPP41-01/",
        "/qr/labels/?scope=site",
        "/qr/labels.pdf?scope=site",
    )
    viewer_client.get(f"/r/{it07.pk}/")  # warm up: session, templates
    for url in urls:
        with CaptureQueriesContext(connection) as queries:
            started = time.perf_counter()
            response = viewer_client.get(url)
            elapsed = time.perf_counter() - started
        assert response.status_code == 200, url
        assert len(queries) <= 20, (url, len(queries))
        assert elapsed < 1.0, f"{url}: {elapsed:.2f} s"


# ---------------------------------------------------------------- amendment v2: QR code address

ADDRESS_URL = "/qr/address/"


def test_s10_qa16_qr_address_setting(loaded, settings, admin_client, viewer_client, admin_user):
    from apps.catalog.models import CatalogSetting

    settings.CATALOG_PUBLIC_URL = ""
    it07 = rack("DC01-P03-IT07")
    p03 = room("P03")

    response = admin_client.post(
        ADDRESS_URL, {"address": "http://192.168.1.20:8080/", "reason": "Phone test"}
    )
    assert response.status_code == 302
    assert CatalogSetting.objects.get(pk=1).qr_base_url == "http://192.168.1.20:8080"
    html = get(viewer_client, f"/qr/labels/?scope=selected&rack={it07.pk}")
    assert (
        html.one("data-label")["attrs"]["data-qr"] == f"http://192.168.1.20:8080/q/{it07.qr_key}/"
    )
    assert not html.having("data-public-url-warning")
    _, pages = pdf_pages(viewer_client, f"/qr/labels.pdf?scope=room&room={p03.pk}")
    assert all(uri.startswith("http://192.168.1.20:8080/q/") for _, uri in pages[0]["links"])

    # Order of use: the setting, then CATALOG_PUBLIC_URL, then the page's own address.
    settings.CATALOG_PUBLIC_URL = "https://dccatalog.example"
    assert qr.rack_url(it07) == f"http://192.168.1.20:8080/q/{it07.qr_key}/"
    response = admin_client.post(
        ADDRESS_URL, {"address": "", "clear": "1", "reason": "Back to .env"}
    )
    assert response.status_code == 302
    assert CatalogSetting.objects.get(pk=1).qr_base_url == ""
    assert qr.rack_url(it07) == f"https://dccatalog.example/q/{it07.qr_key}/"
    settings.CATALOG_PUBLIC_URL = ""
    html = get(viewer_client, f"/qr/labels/?scope=selected&rack={it07.pk}")
    assert html.one("data-label")["attrs"]["data-qr"] == f"http://testserver/q/{it07.qr_key}/"

    # Refused, nothing saved.
    for bad in ("192.168.1.20", "ftp://x", "http://x/path", "http://x?y=1"):
        response = admin_client.post(ADDRESS_URL, {"address": bad, "reason": "Try"})
        assert response.status_code == 400, bad
        assert "http://192.168.1.20:8080" in response.content.decode()  # the help text
        assert CatalogSetting.objects.get(pk=1).qr_base_url == "", bad
    response = admin_client.post(ADDRESS_URL, {"address": "http://10.0.0.5:8080", "reason": " "})
    assert response.status_code == 400
    assert "Give a reason" in response.content.decode()
    assert CatalogSetting.objects.get(pk=1).qr_base_url == ""

    # History: old and new values with the user and the reason.
    history = list(CatalogSetting.history.order_by("history_id"))
    assert [(h.qr_base_url, h.history_change_reason) for h in history] == [
        ("http://192.168.1.20:8080", "Phone test"),
        ("", "Back to .env"),
    ]
    assert all(h.history_user_id == admin_user.pk for h in history)


def test_s10_qa17_admin_only_and_detection(loaded, settings, admin_client, viewer_client):
    from pathlib import Path

    import yaml

    from apps.catalog.models import CatalogSetting

    settings.CATALOG_PUBLIC_URL = ""
    settings.ALLOWED_HOSTS = ["*"]
    assert viewer_client.get(ADDRESS_URL).status_code == 403
    response = viewer_client.post(ADDRESS_URL, {"address": "http://10.0.0.5", "reason": "x"})
    assert response.status_code == 403
    assert not CatalogSetting.objects.filter(qr_base_url="http://10.0.0.5").exists()

    response = admin_client.get(ADDRESS_URL, HTTP_HOST="192.168.1.20:8080")
    assert response.status_code == 200
    html = Page(response.content.decode())
    button = html.one("data-detected")
    assert button["attrs"]["data-detected"] == "http://192.168.1.20:8080"
    assert "Use this browser's address (http://192.168.1.20:8080)" in button["text"]
    assert html.one("data-qr-address")["attrs"]["data-qr-address"] == "http://192.168.1.20:8080"

    response = admin_client.post(
        ADDRESS_URL,
        {"use_detected": "1", "address": "", "reason": "Office PC"},
        HTTP_HOST="192.168.1.20:8080",
    )
    assert response.status_code == 302
    assert CatalogSetting.objects.get(pk=1).qr_base_url == "http://192.168.1.20:8080"

    labels = get(admin_client, "/qr/labels/")
    assert labels.one("data-action", "qr-address")["attrs"]["href"] == ADDRESS_URL
    users = get(admin_client, "/users/")
    assert users.one("data-action", "qr-address")["attrs"]["href"] == ADDRESS_URL
    assert not get(viewer_client, "/qr/labels/").having("data-action", "qr-address")

    root = Path(__file__).resolve().parents[2]
    nginx = (root / "docker" / "nginx" / "default.conf").read_text(encoding="utf-8")
    assert "proxy_set_header Host $http_host;" in nginx
    dev = yaml.safe_load((root / "compose.override.yaml").read_text(encoding="utf-8"))
    assert dev["services"]["app"]["environment"]["DJANGO_ALLOWED_HOSTS"] == "*"
    server = yaml.safe_load((root / "compose.yaml").read_text(encoding="utf-8"))
    env = server["services"]["app"].get("environment") or {}
    assert "DJANGO_ALLOWED_HOSTS" not in env
