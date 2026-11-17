"""S06 · Panel view and port grid: automated QA points S06-QA-01 to S06-QA-09.

Run one point with `pytest -k s06_qa05`. "Loaded DC01" means `build_site DC01` plus a committed
import of data/corrected_links.csv. Tests read what the page shows: position blocks carry
data-position, data-far (full far-end label) and data-link; port cells carry data-port,
data-status and data-far-port (full far-end port label, empty when there is none).
"""

from __future__ import annotations

import csv
import io
import time
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from apps.catalog import services as catalog
from apps.catalog.history import change_reason
from apps.catalog.models import Link, Panel, Port, Rack
from apps.imports import services as imports

pytestmark = pytest.mark.django_db

ROOT = Path(__file__).resolve().parents[2]
CSV_PATH = ROOT / "data" / "corrected_links.csv"


# ---------------------------------------------------------------- helpers


def corrected_text() -> str:
    return CSV_PATH.read_bytes().decode("utf-8-sig")


def corrected_rows() -> list[dict]:
    return list(csv.DictReader(io.StringIO(corrected_text())))


def squash(parts: list[str]) -> str:
    return " ".join(" ".join(parts).split())


class Page(HTMLParser):
    """Position blocks, port cells, anchors, the h1 and the visible text of a page."""

    def __init__(self, html: str):
        super().__init__()
        self.blocks: list[dict] = []
        self.ports: list[dict] = []
        self.anchors: list[dict] = []
        self.legend: list[str] = []
        self.h1 = ""
        self._stack: list[str] = []
        self._text: list[str] = []
        self._block: dict | None = None
        self._anchors: list[dict] = []
        self._in_h1 = False
        self._legend_depth: int | None = None
        self.feed(html)
        self.text = squash(self._text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "section" and "block" in classes:
            self._block = {
                "position": a.get("data-position"),
                "far": a.get("data-far"),
                "link": a.get("data-link"),
                "classes": classes,
                "anchors": [],
                "text": [],
                "depth": len(self._stack),
            }
            self.blocks.append(self._block)
        if tag == "a":
            anchor = {"href": a.get("href", ""), "classes": classes, "text": [], "attrs": a}
            self.anchors.append(anchor)
            self._anchors.append(anchor)
            if self._block is not None:
                self._block["anchors"].append(anchor)
            if "port" in classes:
                self.ports.append(anchor)
        if tag == "ul" and "legend" in classes:
            self._legend_depth = len(self._stack)
        if tag == "h1":
            self._in_h1 = True
        if tag not in ("br", "img", "input", "link", "meta"):
            self._stack.append(tag)

    def handle_endtag(self, tag):
        if self._stack:
            self._stack.pop()
        if self._block is not None and tag == "section":
            if len(self._stack) == self._block["depth"]:
                self._block["text"] = squash(self._block["text"])
                self._block = None
        if tag == "a" and self._anchors:
            anchor = self._anchors.pop()
            anchor["text"] = squash(anchor["text"])
        if tag == "ul" and self._legend_depth == len(self._stack):
            self._legend_depth = None
        if tag == "h1":
            self._in_h1 = False

    def handle_data(self, data):
        self._text.append(data)
        if self._block is not None:
            self._block["text"].append(data)
        for anchor in self._anchors:
            anchor["text"].append(data)
        if self._legend_depth is not None and data.strip():
            self.legend.append(data.strip())
        if self._in_h1:
            self.h1 += data.strip()

    def block(self, position: str) -> dict:
        found = [b for b in self.blocks if b["position"] == position]
        assert len(found) == 1, f"{position}: {len(found)} blocks"
        return found[0]

    def port(self, label: str) -> dict:
        found = [p for p in self.ports if p["attrs"].get("data-port") == label]
        assert len(found) == 1, f"{label}: {len(found)} port cells"
        return found[0]

    def anchor(self, text: str) -> dict:
        return next(a for a in self.anchors if a["text"] == text)


def rack(label: str) -> Rack:
    site, room, code = label.split("-")
    return Rack.objects.get(room__site__code=site, room__code=room, code=code)


def panel(label: str) -> Panel:
    """Panel by full label, e.g. DC01-P03-NT01-FPP36."""
    rack_label, code = label.rsplit("-", 1)
    media = "fiber" if code.startswith("FPP") else "copper"
    return Panel.objects.get(rack=rack(rack_label), u_position=int(code[3:]), media=media)


def port(label: str) -> Port:
    """Port by full label, e.g. DC01-P03-NT01-FPP36-01-P06."""
    panel_label, number, port_number = label.rsplit("-", 2)
    return Port.objects.get(
        position__panel=panel(panel_label),
        position__number=int(number),
        number=int(port_number[1:]),
    )


def page(client: Client, label: str, query: str = "") -> Page:
    response = client.get(f"/panels/{panel(label).pk}/{query}")
    assert response.status_code == 200
    return Page(response.content.decode())


@pytest.fixture
def loaded(db, admin_user):
    catalog.build_site("DC01", reason="Initial DC01 build", user=admin_user)
    batch = imports.create_batch(
        file_name="corrected_links.csv", data=corrected_text().encode(), user=admin_user
    )
    batch = imports.run(batch, commit=True, reason="Go-live import", user=admin_user)
    assert batch.outcome == "committed", batch.errors[:5]
    return batch


FPP36 = "DC01-P03-NT01-FPP36"
CPP09 = "DC01-P03-NT01-CPP09"


# ---------------------------------------------------------------- QA points


def test_s06_qa01_header_and_access(loaded, viewer_client):
    nt01 = rack("DC01-P03-NT01")
    pk = panel(FPP36).pk
    response = viewer_client.get(f"/panels/{pk}/")
    assert response.status_code == 200
    html = Page(response.content.decode())
    assert html.h1 == FPP36
    for text in (
        "U36",
        "Fiber",
        "4 × MPO-24",
        "48 LC duplex ports",
        "Fiber 1U, 4 × MPO-24 (48 ports)",
        "rack QR: DC01-P03-NT01",
    ):
        assert text in html.text, text
    assert any(a["href"] == f"/racks/{nt01.pk}/" and a["text"] == "NT01" for a in html.anchors)

    copper = page(viewer_client, CPP09)
    for text in ("Copper", "4 × UTP-6", "24 RJ45 ports"):
        assert text in copper.text, text

    missing = Panel.objects.order_by("-pk").first().pk + 1000
    assert viewer_client.get(f"/panels/{missing}/").status_code == 404

    signed_out = Client().get(f"/panels/{pk}/")
    assert signed_out.status_code == 302
    assert signed_out["Location"] == f"/sign-in/?next=/panels/{pk}/"


def test_s06_qa02_position_blocks(loaded, viewer_client):
    it07 = rack("DC01-P03-IT07")
    html = page(viewer_client, FPP36)
    assert [b["position"] for b in html.blocks] == [f"FPP36-0{n}" for n in range(1, 5)]
    assert [b["link"] for b in html.blocks] == ["L0298", "L0299", "L0300", "L0301"]
    fars = []
    for block in html.blocks:
        assert "Active" in block["text"] and "MPO-24" in block["text"]
        assert "block-in-use" in block["classes"]
        far = next(
            a for a in block["anchors"] if a["attrs"].get("aria-label", "").startswith("Far")
        )
        fars.append(far["text"])
        assert "Cable — · length — · polarity —" in block["text"]
    assert fars == ["IT07 · FPP41-01", "IT07 · FPP41-02", "IT08 · FPP41-01", "IT08 · FPP41-02"]
    first_far = next(a for a in html.block("FPP36-01")["anchors"] if a["text"] == "IT07 · FPP41-01")
    assert first_far["href"] == f"/racks/{it07.pk}/?highlight=FPP41-01#FPP41-01"
    assert "Trunk positions · 4 of 4 in use" in html.text

    fpp34 = page(viewer_client, "DC01-P03-NT01-FPP34")
    assert "TR01-CR01 · FPP11-01" in fpp34.block("FPP34-03")["text"]


def test_s06_qa03_spare_and_planned_positions(loaded, viewer_client, admin_user):
    label = "DC01-P03-NT01-FPP30"
    html = page(viewer_client, label)
    assert "3 of 4 in use" in html.text
    spare = html.block("FPP30-04")
    assert "block-spare" in spare["classes"] and "Spare" in spare["text"]
    assert spare["link"] == "" and spare["far"] == ""
    assert not any(a["text"] == "Open link" for a in spare["anchors"])
    assert not any(a["attrs"].get("aria-label", "").startswith("Far") for a in spare["anchors"])

    with change_reason("Test states", user=admin_user):
        planned = Link.objects.get(number=215)
        planned.status = Link.Status.PLANNED
        planned.save(update_fields=["status"])
        catalog.decommission_link(Link.objects.get(number=262))

    html = page(viewer_client, label)
    first = html.block("FPP30-01")
    assert "block-planned" in first["classes"] and "Planned" in first["text"]
    assert first["link"] == "L0215"
    gone = html.block("FPP30-02")
    assert "block-spare" in gone["classes"] and "Spare" in gone["text"]
    assert "2 of 4 in use" in html.text


def test_s06_qa04_port_counts(loaded, viewer_client):
    for label, total, per in (
        (FPP36, 48, 12),
        (CPP09, 24, 6),
        ("DC01-P03-IT07-FPP41", 48, 12),
        ("DC01-P03-IT07-CPP39", 24, 6),
    ):
        html = page(viewer_client, label)
        assert len(html.ports) == total, label
        code = label.rsplit("-", 1)[1]
        for n in range(1, 5):
            numbers = [
                p["text"] for p in html.ports if p["attrs"]["data-port"].startswith(f"{code}-0{n}-")
            ]
            assert numbers == [f"P{i:02d}" for i in range(1, per + 1)], (label, n)
    copper = page(viewer_client, CPP09)
    assert not any(p["attrs"]["data-port"].endswith("-P07") for p in copper.ports)


def test_s06_qa05_port_states_by_shape(loaded, viewer_client, admin_user):
    html = page(viewer_client, FPP36)
    for cell in html.ports:
        assert cell["attrs"]["data-status"] == "in_use" and "port-in-use" in cell["classes"]
    spare = page(viewer_client, "DC01-P03-NT01-FPP30")
    for cell in spare.ports:
        if cell["attrs"]["data-port"].startswith("FPP30-04-"):
            assert cell["attrs"]["data-status"] == "free" and "port-free" in cell["classes"]

    with change_reason("Test port states", user=admin_user):
        catalog.set_port_condition(
            port(f"{FPP36}-01-P06"), Port.Condition.FAULTY, note="Dirty connector"
        )
        catalog.set_port_condition(port(f"{FPP36}-02-P03"), Port.Condition.RESERVED)

    html = page(viewer_client, FPP36)
    faulty = html.port("FPP36-01-P06")
    assert "port-faulty" in faulty["classes"] and "×" in faulty["text"]
    assert faulty["attrs"]["aria-label"] == "P06, faulty"
    reserved = html.port("FPP36-02-P03")
    assert "port-reserved" in reserved["classes"] and "×" not in reserved["text"]
    assert reserved["attrs"]["aria-label"] == "P03, reserved"
    assert html.port("FPP36-01-P07")["attrs"]["aria-label"] == "P07, in use"
    for cell in html.ports:
        status = cell["attrs"]["data-status"]
        assert cell["attrs"]["aria-label"].endswith(status.replace("_", " "))
    assert html.legend == ["In use", "Free", "×", "Faulty ×", "Reserved"]

    with change_reason("Test decommission", user=admin_user):
        catalog.decommission_link(Link.objects.get(number=299))
    html = page(viewer_client, FPP36)
    for cell in html.ports:
        if cell["attrs"]["data-port"].startswith("FPP36-02-"):
            expected = "reserved" if cell["attrs"]["data-port"] == "FPP36-02-P03" else "free"
            assert cell["attrs"]["data-status"] == expected
    spare = page(viewer_client, "DC01-P03-NT01-FPP30")
    assert all("port-free" in c["classes"] for c in spare.ports if "FPP30-04" in c["href"])


def test_s06_qa06_port_selection_and_far_end_port(loaded, viewer_client, admin_user):
    fpp41 = panel("DC01-P03-IT07-FPP41")
    html = page(viewer_client, FPP36, "?port=FPP36-01-P07")
    assert "port-selected" in html.port("FPP36-01-P07")["classes"]
    assert sum("port-selected" in p["classes"] for p in html.ports) == 1
    detail = html.text[html.text.index("Port FPP36-01-P07") :]
    assert f"{FPP36}-01-P07" in detail and "In use" in detail
    far = html.anchor("DC01-P03-IT07-FPP41-01-P07")
    assert far["href"] == f"/panels/{fpp41.pk}/?port=FPP41-01-P07#FPP41-01-P07"

    with change_reason("Test port note", user=admin_user):
        catalog.set_port_condition(
            port(f"{FPP36}-01-P06"), Port.Condition.FAULTY, note="Dirty connector"
        )
    faulty = page(viewer_client, FPP36, "?port=FPP36-01-P06")
    assert "Dirty connector" in faulty.text and "Faulty" in faulty.text

    with change_reason("Test override", user=admin_user):
        catalog.add_port_override(Link.objects.get(number=298), 7, 8, reason="Damaged core")
    html = page(viewer_client, FPP36, "?port=FPP36-01-P07")
    assert html.port("FPP36-01-P07")["attrs"]["data-far-port"] == "DC01-P03-IT07-FPP41-01-P08"
    assert html.port("FPP36-01-P08")["attrs"]["data-far-port"] == ""
    assert "DC01-P03-IT07-FPP41-01-P08" in html.text

    copper = page(viewer_client, CPP09, "?port=CPP09-01-P04")
    assert copper.port("CPP09-01-P04")["attrs"]["data-far-port"] == "DC01-P03-IT01-CPP39-01-P04"
    spare = page(viewer_client, "DC01-P03-NT01-FPP30", "?port=FPP30-04-P01")
    assert "No far end: spare position" in spare.text
    unknown = page(viewer_client, FPP36, "?port=FPP36-09-P01")
    assert "FPP36-09-P01 is not on this panel" in unknown.text

    # The page's far-end port agrees with the S02 service for every port.
    for label in (FPP36, CPP09):
        html = page(viewer_client, label)
        for cell in html.ports:
            the_port = port(f"{label}-{cell['attrs']['data-port'].split('-', 1)[1]}")
            far = catalog.far_end_port(the_port)
            assert cell["attrs"]["data-far-port"] == (far.label if far else ""), cell["href"]


def test_s06_qa07_links_between_elevation_and_panel(loaded, viewer_client):
    nt01 = rack("DC01-P03-NT01")
    fpp36 = panel(FPP36)
    elevation = viewer_client.get(f"/racks/{nt01.pk}/").content.decode()
    assert f'href="/panels/{fpp36.pk}/">FPP36</a>' in elevation

    html = page(viewer_client, FPP36)
    assert html.anchor("View in elevation")["href"] == (
        f"/racks/{nt01.pk}/?highlight=FPP36-01,FPP36-02,FPP36-03,FPP36-04#FPP36-01"
    )
    open_link = next(a for a in html.block("FPP36-01")["anchors"] if a["text"] == "Open link")
    assert open_link["href"] == f"/racks/{nt01.pk}/?link=L0298#FPP36-01"
    for word in ("Trace", "Edit link", "Set port status", "History"):
        assert word not in html.text, word

    # Every panel row on every rack links to its own panel.
    for r in Rack.objects.all():
        content = viewer_client.get(f"/racks/{r.pk}/").content.decode()
        for p in Panel.objects.filter(rack=r):
            code = ("FPP" if p.media == "fiber" else "CPP") + f"{p.u_position:02d}"
            assert f'href="/panels/{p.pk}/">{code}</a>' in content, (r.label, code)


def test_s06_qa08_all_192_panels_match_corrected_list(loaded, viewer_client):
    expected: dict[str, tuple[str, str]] = {}
    for row in corrected_rows():
        expected[row["end_a"]] = (row["end_b"], row["link_id"])
        expected[row["end_b"]] = (row["end_a"], row["link_id"])

    panel_urls: list[str] = []
    for r in Rack.objects.order_by("pk"):
        content = viewer_client.get(f"/racks/{r.pk}/").content.decode()
        rack_page = Page(content)
        panel_urls += [a["href"] for a in rack_page.anchors if "panel-code" in a["classes"]]
    assert len(panel_urls) == 192

    seen: dict[str, tuple[str, str]] = {}
    ports_total = 0
    for url in panel_urls:
        html = Page(viewer_client.get(url).content.decode())
        rack_label, code = html.h1.rsplit("-", 1)
        assert len(html.blocks) == 4
        assert len(html.ports) == (48 if code.startswith("FPP") else 24), html.h1
        ports_total += len(html.ports)
        for block in html.blocks:
            label = f"{rack_label}-{block['position']}"
            assert label not in seen
            seen[label] = (block["far"], block["link"])

    assert len(seen) == 768
    assert ports_total == 6960
    used = {label: value for label, value in seen.items() if value != ("", "")}
    wrong = sorted(
        f"{label}: page {used.get(label)} list {expected.get(label)}"
        for label in set(used) | set(expected)
        if used.get(label) != expected.get(label)
    )
    assert not wrong, f"{len(wrong)} positions differ, first: {wrong[:5]}"
    assert len(seen) - len(used) == 14


def test_s06_qa09_page_speed(loaded, viewer_client):
    counts = {}
    for label, query in ((FPP36, ""), (CPP09, ""), (FPP36, "?port=FPP36-01-P07")):
        url = f"/panels/{panel(label).pk}/{query}"
        viewer_client.get(url)  # warm up the session
        with CaptureQueriesContext(connection) as queries:
            started = time.perf_counter()
            response = viewer_client.get(url)
            elapsed = time.perf_counter() - started
        assert response.status_code == 200
        assert elapsed < 1.0, f"{url}: {elapsed:.2f} s"
        counts[(label, query)] = len(queries)
    assert all(n <= 15 for n in counts.values()), counts
    assert counts[(FPP36, "")] == counts[(CPP09, "")], counts
