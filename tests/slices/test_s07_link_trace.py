"""S07 · Link detail and trace: automated QA points S07-QA-01 to S07-QA-10.

Run one point with `pytest -k s07_qa04`. "Loaded DC01" means `build_site DC01` plus a committed
import of data/corrected_links.csv with the reason "Go-live import". Mapping rows carry
data-a-port, data-b-port and data-status; trace hops carry data-type and data-label.
"""

from __future__ import annotations

import csv
import datetime
import io
import time
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from apps.catalog import services as catalog
from apps.catalog.history import change_reason
from apps.catalog.models import Link, Panel, Port, Rack
from apps.catalog.trace import trace_from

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
    """Anchors, mapping rows, trace hops, history entries, end cards, h1 and visible text."""

    COLLECT = {
        ("tr", "data-a-port"): "rows",
        ("li", "data-type"): "hops",
        ("tr", "data-type"): "hop_rows",
        ("article", "data-end"): "ends",
    }

    def __init__(self, html: str):
        super().__init__()
        self.anchors: list[dict] = []
        self.rows: list[dict] = []
        self.hops: list[dict] = []
        self.hop_rows: list[dict] = []
        self.ends: list[dict] = []
        self.history: list[dict] = []
        self.h1 = ""
        self._stack: list[str] = []
        self._open: list[dict] = []
        self._text: list[str] = []
        self._in_h1 = False
        self.feed(html)
        self.text = squash(self._text)

    def _start(self, kind: str, tag: str, attrs: dict, classes: list[str]):
        item = {"attrs": attrs, "classes": classes, "text": [], "anchors": [], "tag": tag}
        item["depth"] = len(self._stack)
        getattr(self, kind).append(item)
        self._open.append(item)
        return item

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        for (wanted_tag, attribute), kind in self.COLLECT.items():
            if tag == wanted_tag and attribute in a:
                self._start(kind, tag, a, classes)
        if tag == "li" and "history-entry" in classes:
            self._start("history", tag, a, classes)
        if tag == "a":
            anchor = {"href": a.get("href", ""), "classes": classes, "text": [], "tag": "a"}
            anchor["depth"] = len(self._stack)
            for item in self._open:
                item["anchors"].append(anchor)
            self.anchors.append(anchor)
            self._open.append(anchor)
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
            and (self._open[-1]["depth"] == len(self._stack))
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

    def anchor(self, text: str) -> dict:
        return next(a for a in self.anchors if a["text"] == text)

    def row(self, a_port: str) -> dict:
        return next(r for r in self.rows if r["attrs"]["data-a-port"] == a_port)


def rack(label: str) -> Rack:
    site, room, code = label.split("-")
    return Rack.objects.get(room__site__code=site, room__code=room, code=code)


def panel(label: str) -> Panel:
    rack_label, code = label.rsplit("-", 1)
    media = "fiber" if code.startswith("FPP") else "copper"
    return Panel.objects.get(rack=rack(rack_label), u_position=int(code[3:]), media=media)


def port(label: str) -> Port:
    position_label, port_number = label.rsplit("-", 1)
    return Port.objects.get(
        position=catalog.find_position(position_label), number=int(port_number[1:])
    )


def get(client: Client, url: str) -> Page:
    response = client.get(url)
    assert response.status_code == 200, (url, response.status_code)
    return Page(response.content.decode())


def link(number: int) -> Link:
    return Link.objects.get(number=number)


def far_hop(page: Page) -> str:
    """The label of the trace's far-end hop, or "" when there is none."""
    ends = [h for h in page.hops if h["attrs"]["data-type"] in ("port", "position")]
    return ends[-1]["attrs"]["data-label"] if len(ends) == 2 else ""


def add_override(admin_user):
    with change_reason("Damaged core", user=admin_user):
        catalog.add_port_override(link(298), 7, 8, reason="Damaged core")


A_END = "DC01-P03-NT01-FPP36-01"
B_END = "DC01-P03-IT07-FPP41-01"


# ---------------------------------------------------------------- QA points


def test_s07_qa01_link_page_and_access(loaded, viewer_client, admin_user):
    html = get(viewer_client, "/links/L0298/")
    assert " ".join(html.h1.split()) == "Link L0298"
    assert "Fiber trunk · MPO-24 · Active" in html.text
    assert " ".join(get(viewer_client, "/links/l0298/").h1.split()) == "Link L0298"
    assert viewer_client.get("/links/L9999/").status_code == 404
    assert viewer_client.get("/links/X1/").status_code == 404

    with change_reason("Test decommission", user=admin_user):
        catalog.decommission_link(link(299))
    gone = get(viewer_client, "/links/L0299/")
    assert "Decommissioned" in gone.text

    signed_out = Client().get("/links/L0298/")
    assert signed_out.status_code == 302
    assert signed_out["Location"] == "/sign-in/?next=/links/L0298/"


def test_s07_qa02_both_ends(loaded, viewer_client):
    nt01 = rack("DC01-P03-NT01")
    html = get(viewer_client, "/links/L0298/")
    end_a, end_b = html.ends
    assert end_a["attrs"]["data-end"] == "A" and end_b["attrs"]["data-end"] == "B"
    assert A_END in end_a["text"] and "Network rack NT01 · U36 · position 01" in end_a["text"]
    assert B_END in end_b["text"] and "IT rack IT07 · U41 · position 01" in end_b["text"]
    elevation = next(a for a in end_a["anchors"] if a["text"] == "Open in elevation")
    assert elevation["href"] == f"/racks/{nt01.pk}/?highlight=FPP36-01#FPP36-01"
    panel_link = next(a for a in end_a["anchors"] if a["text"] == "Panel")
    assert panel_link["href"] == f"/panels/{panel('DC01-P03-NT01-FPP36').pk}/"
    assert f"Printed on both cable ends: {A_END} / {B_END}" in html.text

    telecom = get(viewer_client, "/links/L0374/")
    for end in telecom.ends:
        assert "Cross-connect rack CR01 · U8 · position 01" in end["text"]


def test_s07_qa03_trunk_details(loaded, viewer_client, admin_user):
    source = next(r["source_cell"] for r in corrected_rows() if r["link_id"] == "L0298")
    assert source == "Q67"
    html = get(viewer_client, "/links/L0298/")
    assert "Media Fiber Trunk type MPO-24 · 12 LC duplex" in html.text
    assert "Cable ID — Length — MPO polarity — Install date — Status Active Note —" in html.text
    assert "Source corrected_links.csv · Excel cell Q67" in html.text

    with change_reason("Installer records", user=admin_user):
        details = link(298)
        details.cable_id = "TRK-0298"
        details.length_m = Decimal("7.5")
        details.polarity = "Type B"
        details.install_date = datetime.date(2026, 11, 1)
        details.save(update_fields=["cable_id", "length_m", "polarity", "install_date"])
    html = get(viewer_client, "/links/L0298/")
    assert "Cable ID TRK-0298 Length 7.5 m MPO polarity Type B Install date 1 Nov 2026" in html.text

    copper = get(viewer_client, "/links/L0307/")
    assert "Media Copper Trunk type UTP-6 · 6 RJ45" in copper.text


def test_s07_qa04_port_mapping(loaded, viewer_client, admin_user):
    html = get(viewer_client, "/links/L0298/")
    assert len(html.rows) == 12
    for n, row in enumerate(html.rows, start=1):
        assert row["attrs"]["data-a-port"] == row["attrs"]["data-b-port"] == f"P{n:02d}"
        assert row["attrs"]["data-status"] == "in_use" and "In use" in row["text"]

    with change_reason("Inspection", user=admin_user):
        catalog.set_port_condition(port(f"{A_END}-P07"), Port.Condition.FAULTY)
        catalog.set_port_condition(port(f"{B_END}-P03"), Port.Condition.RESERVED)
    html = get(viewer_client, "/links/L0298/")
    p07 = html.row("P07")
    assert "Faulty × (end A)" in p07["text"] and "map-faulty" in p07["classes"]
    assert "Reserved (end B)" in html.row("P03")["text"]

    add_override(admin_user)
    html = get(viewer_client, "/links/L0298/")
    p07 = html.row("P07")
    assert p07["attrs"]["data-b-port"] == "P08" and "Overridden: Damaged core" in p07["text"]
    p08 = html.row("P08")
    assert p08["attrs"]["data-b-port"] == "" and "P08 → no far end" in p08["text"]

    copper = get(viewer_client, "/links/L0307/")
    assert len(copper.rows) == 6
    assert not any(r["attrs"]["data-a-port"] == "P07" for r in copper.rows)


def test_s07_qa05_history_with_before_and_after(loaded, viewer_client, admin_user):
    html = get(viewer_client, "/links/L0298/")
    assert len(html.history) == 1
    created = html.history[0]["text"]
    assert "Created" in created and "Go-live import" in created and "Abiy Admin" in created

    with change_reason("Installer records", user=admin_user):
        details = link(298)
        details.cable_id = "TRK-0298"
        details.save(update_fields=["cable_id"])
    with change_reason("Inspection", user=admin_user):
        catalog.set_port_condition(
            port(f"{A_END}-P07"), Port.Condition.FAULTY, note="Dirty connector"
        )
    add_override(admin_user)
    # A change to a port of another link (L0299 on FPP36-02) must not appear on L0298.
    with change_reason("Other link", user=admin_user):
        catalog.set_port_condition(port("DC01-P03-NT01-FPP36-02-P05"), Port.Condition.FAULTY)

    html = get(viewer_client, "/links/L0298/")
    entries = [e["text"] for e in html.history]
    assert len(entries) == 4, entries
    override, port_change, cable, first = entries
    assert "Port override A-P07 → B-P08" in override and "Damaged core" in override
    assert "End A port P07" in port_change
    assert "Condition: OK → Faulty" in port_change and "Note: — → Dirty connector" in port_change
    assert "Inspection" in port_change
    assert "Cable ID: — → TRK-0298" in cable and "Installer records" in cable
    assert "Created" in first and "Go-live import" in first
    assert all("Abiy Admin" in entry for entry in entries)

    with change_reason("Test decommission", user=admin_user):
        catalog.decommission_link(link(299))
    other = get(viewer_client, "/links/L0299/")
    assert any("Status: Active → Decommissioned" in e["text"] for e in other.history)


def test_s07_qa06_trace_from_a_position(loaded, viewer_client):
    nt01, it07 = rack("DC01-P03-NT01"), rack("DC01-P03-IT07")
    html = get(viewer_client, f"/trace/?from={B_END}")
    assert [h["attrs"]["data-type"] for h in html.hops] == [
        "position",
        "trunk",
        "position",
        "phase2",
    ]
    assert [h["attrs"]["data-label"] for h in html.hops][:3] == [B_END, "L0298", A_END]
    start, trunk, far, phase2 = (h["text"] for h in html.hops)
    assert "IT07 · U41" in start and "In use" in start
    assert "MPO-24" in trunk and "Active" in trunk
    assert "NT01 · U36" in far and "In use" in far
    assert "Phase 2" in phase2 and "Switch / server port" in phase2
    assert "Not tracked in phase 1" in phase2
    assert [r["anchors"][0]["href"] for r in html.hop_rows] == [
        f"/racks/{it07.pk}/?highlight=FPP41-01#FPP41-01",
        "/links/L0298/",
        f"/racks/{nt01.pk}/?highlight=FPP36-01#FPP36-01",
    ]

    spare = get(viewer_client, "/trace/?from=DC01-P03-NT01-FPP30-04")
    assert "DC01-P03-NT01-FPP30-04 is spare: nothing to trace" in spare.text
    assert spare.hops == []
    unknown = get(viewer_client, "/trace/?from=DC01-P09-NT01-FPP42-01")
    assert "No trunk position or port DC01-P09-NT01-FPP42-01" in unknown.text
    # S08 (as S07 A2 planned): a short label lists its matches instead of asking for a full one.
    short = get(viewer_client, "/trace/?from=FPP36-01")
    assert "8 matches for FPP36-01" in short.text
    empty = get(viewer_client, "/trace/")
    assert empty.hops == [] and "From" in empty.text


def test_s07_qa07_trace_from_a_port_with_an_override(loaded, viewer_client, admin_user):
    fpp41, fpp36 = panel("DC01-P03-IT07-FPP41"), panel("DC01-P03-NT01-FPP36")
    html = get(viewer_client, f"/trace/?from={B_END}-P08")
    assert [h["attrs"]["data-label"] for h in html.hops][:3] == [
        f"{B_END}-P08",
        "L0298",
        f"{A_END}-P08",
    ]
    assert "In use" in html.hops[0]["text"] and "In use" in html.hops[2]["text"]
    hrefs = [r["anchors"][0]["href"] for r in html.hop_rows]
    assert hrefs[0] == f"/panels/{fpp41.pk}/?port=FPP41-01-P08#FPP41-01-P08"
    assert hrefs[2] == f"/panels/{fpp36.pk}/?port=FPP36-01-P08#FPP36-01-P08"

    add_override(admin_user)
    forward = get(viewer_client, f"/trace/?from={A_END}-P07")
    assert far_hop(forward) == f"{B_END}-P08"
    assert "Overridden: Damaged core" in forward.text
    back = get(viewer_client, f"/trace/?from={B_END}-P08")
    assert far_hop(back) == f"{A_END}-P07" and "Overridden: Damaged core" in back.text
    none = get(viewer_client, f"/trace/?from={A_END}-P08")
    assert far_hop(none) == ""
    assert "No far-end port: its partner is used by a port override" in none.text

    with change_reason("Inspection", user=admin_user):
        catalog.set_port_condition(port(f"{B_END}-P02"), Port.Condition.FAULTY)
    faulty = get(viewer_client, f"/trace/?from={B_END}-P02")
    assert "Faulty ×" in faulty.hops[0]["text"]


def test_s07_qa08_every_port_traces_to_the_right_far_end(loaded, viewer_client, admin_user):
    add_override(admin_user)

    # Service level: all 6,960 ports.
    ports = list(Port.objects.select_related("position__panel__rack__room__site"))
    assert len(ports) == 6960
    wrong = []
    for each in ports:
        traced = trace_from(each.position, each.number)
        far = catalog.far_end_port(each)
        if traced.far_label != (far.label if far else ""):
            wrong.append((each.label, traced.far_label, far.label if far else ""))
    assert not wrong, f"{len(wrong)} ports differ, first: {wrong[:5]}"

    # Page level: every port of six sample links, from both ends.
    traced = 0
    for number in (298, 307, 215, 304, 306, 374):
        sample = link(number)
        ends = {
            "A": catalog.find_position(
                next(r["end_a"] for r in corrected_rows() if r["link_id"] == sample.link_id)
            ),
            "B": catalog.find_position(
                next(r["end_b"] for r in corrected_rows() if r["link_id"] == sample.link_id)
            ),
        }
        for side, position in ends.items():
            for each in Port.objects.filter(position=position).order_by("number"):
                html = get(viewer_client, f"/trace/?from={each.label}")
                far = catalog.far_end_port(each)
                assert far_hop(html) == (far.label if far else ""), each.label
                if number == 298 and each.number in ((7,) if side == "A" else (8,)):
                    assert "Overridden: Damaged core" in html.text, each.label
                traced += 1
    assert traced == 120  # 4 fiber links × 12 × 2 + 2 copper links × 6 × 2 (plan v3)


def test_s07_qa09_ways_in(loaded, viewer_client, admin_client):
    html = get(viewer_client, "/links/L0298/")
    assert html.anchor("Trace")["href"] == f"/trace/?from={A_END}"

    fpp36 = panel("DC01-P03-NT01-FPP36")
    panel_page = get(viewer_client, f"/panels/{fpp36.pk}/")
    block_links = [
        a for a in panel_page.anchors if a["href"] in ("/links/L0298/", f"/trace/?from={A_END}")
    ]
    assert {a["text"] for a in block_links} == {"Open link", "Trace"}
    selected = get(viewer_client, f"/panels/{fpp36.pk}/?port=FPP36-01-P07")
    assert selected.anchor("Trace this port")["href"] == f"/trace/?from={A_END}-P07"

    nt01 = rack("DC01-P03-NT01")
    summary = get(viewer_client, f"/racks/{nt01.pk}/?link=L0298")
    assert summary.anchor("Open link page")["href"] == "/links/L0298/"

    # Amended by S11 v2: administrators get the S11 editing controls (checked by S11-QA-11).
    # Changed by S16 (2026-12-02): everyone gets "Cable labels" for an active link (S16-QA-10).
    page = get(viewer_client, "/links/L0298/")
    for control in ("Edit details", "Re-patch", "Decommission", "Override"):
        assert control not in page.text, control
    cable = "/labels/cables/?scope=links&links=L0298"
    assert page.anchor("Cable labels")["href"] == cable
    assert get(admin_client, "/links/L0298/").anchor("Cable labels")["href"] == cable


def test_s07_qa10_page_speed(loaded, viewer_client, admin_user):
    with change_reason("Installer records", user=admin_user):
        details = link(298)
        details.cable_id = "TRK-0298"
        details.save(update_fields=["cable_id"])
    with change_reason("Inspection", user=admin_user):
        catalog.set_port_condition(
            port(f"{A_END}-P07"), Port.Condition.FAULTY, note="Dirty connector"
        )
    add_override(admin_user)

    for url in ("/links/L0298/", f"/trace/?from={B_END}-P08", f"/trace/?from={B_END}"):
        viewer_client.get(url)  # warm up the session
        with CaptureQueriesContext(connection) as queries:
            started = time.perf_counter()
            response = viewer_client.get(url)
            elapsed = time.perf_counter() - started
        assert response.status_code == 200
        assert len(queries) <= 20, (url, len(queries))
        assert elapsed < 1.0, f"{url}: {elapsed:.2f} s"
