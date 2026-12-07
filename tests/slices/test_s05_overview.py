"""S05 · Site overview and pod view: automated QA points S05-QA-01 to S05-QA-09.

Run one point with `pytest -k s05_qa03`. Every test uses loaded DC01 (built and imported once per
run, S07 amendment v2). Totals carry data-stat; room cards data-room; mini racks and list rows
data-rack; U rows data-u; position cells data-cell; link groups data-group.
"""

from __future__ import annotations

import time
from html.parser import HTMLParser

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from apps.catalog import services as catalog
from apps.catalog.history import change_reason
from apps.catalog.models import Link, Rack, Room

pytestmark = pytest.mark.django_db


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
        classes = a.get("class", "").split()
        depth = len(self._stack)
        item = None
        if any(k.startswith("data-") for k in a) or tag == "a":
            item = {
                "tag": tag,
                "attrs": a,
                "classes": classes,
                "text": [],
                "depth": depth,
                "anchors": [],
                "children": [],
            }
            for parent in self._open:
                parent["children"].append(item)
                if tag == "a":
                    parent["anchors"].append(item)
            if tag == "a":
                self.anchors.append(item)
            else:
                self.items.append(item)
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

    def having(self, attribute: str, value: str | None = None) -> list[dict]:
        return [
            i
            for i in self.items
            if attribute in i["attrs"] and (value is None or i["attrs"][attribute] == value)
        ]

    def one(self, attribute: str, value: str) -> dict:
        (found,) = self.having(attribute, value)
        return found


def get(client: Client, url: str) -> Page:
    response = client.get(url)
    assert response.status_code == 200, (url, response.status_code)
    return Page(response.content.decode())


def rack(label: str) -> Rack:
    site, room, code = label.split("-")
    return Rack.objects.get(room__site__code=site, room__code=room, code=code)


def room(code: str) -> Room:
    return Room.objects.get(site__code="DC01", code=code)


ORDER = ["NT01", "NT02"] + [f"IT{n:02d}" for n in range(1, 10)]


# ---------------------------------------------------------------- QA points


def test_s05_qa01_overview_navigation_and_access(loaded, viewer_client):
    html = get(viewer_client, "/sites/DC01/")
    assert " ".join(html.h1.split()) == "DC01 · Site overview"
    assert "4 pods · 2 telecom rooms · 46 racks" in html.text
    for url in ("/racks/", f"/racks/{rack('DC01-P03-NT01').pk}/", "/sites/DC01/"):
        nav = [a for a in get(viewer_client, url).anchors if "nav-link" in a["classes"]]
        assert [a["text"] for a in nav][:2] == ["Site", "Racks"], url
        assert nav[0]["attrs"]["href"] == "/sites/DC01/"
    assert viewer_client.get("/sites/DC99/").status_code == 404
    signed_out = Client().get("/sites/DC01/")
    assert signed_out.status_code == 302
    assert signed_out["Location"] == "/sign-in/?next=/sites/DC01/"


def test_s05_qa02_site_totals(loaded, viewer_client, admin_user):
    def stats():
        html = get(viewer_client, "/sites/DC01/")
        return {s["attrs"]["data-stat"]: s["text"] for s in html.having("data-stat")}

    s = stats()
    assert "377" in s["links"] and "189 fiber · 188 copper" in s["links"]
    assert "378 / 392" in s["fiber"] and "14 spare" in s["fiber"]
    assert "376 / 376" in s["copper"] and "0 spare" in s["copper"]
    assert "No copper spare positions on site" in s["copper"]
    assert "2,268" in s["ports"] and "1,128" in s["ports"]
    assert "LC duplex" in s["ports"] and "RJ45" in s["ports"]

    with change_reason("Test decommission", user=admin_user):
        catalog.decommission_link(Link.objects.get(number=298))
    s = stats()
    assert "376" in s["links"] and "188 fiber" in s["links"]
    assert "376 / 392" in s["fiber"] and "16 spare" in s["fiber"]
    assert "2,256" in s["ports"]

    with change_reason("Test planned", user=admin_user):
        planned = Link.objects.get(number=299)
        planned.status = Link.Status.PLANNED
        planned.save(update_fields=["status"])
    s = stats()
    assert s["links"].startswith("Active links 375") and "1 planned" in s["links"]
    assert "376 / 392" in s["fiber"]


def test_s05_qa03_room_cards(loaded, viewer_client):
    html = get(viewer_client, "/sites/DC01/")
    cards = html.having("data-room")
    assert [c["attrs"]["data-room"] for c in cards] == [
        "DC01-P01", "DC01-P02", "DC01-P03", "DC01-P04", "DC01-TR01", "DC01-TR02",
    ]  # fmt: skip
    for card in cards[:4]:
        for text in ("Pod", "11 racks", "Fiber positions 90 / 92", "Copper positions 84 / 84"):
            assert text in card["text"], (card["attrs"], text)
    for card in cards[4:]:
        for text in ("Telecom room", "1 rack", "9 / 12", "20 / 20"):
            assert text in card["text"], (card["attrs"], text)

    p03 = cards[2]
    chips = [a for a in p03["anchors"] if "rack-chip" in a["classes"]]
    assert [c["text"].split()[0] for c in chips] == ORDER
    for chip in chips:
        assert chip["attrs"]["href"] == f"/racks/{rack('DC01-P03-' + chip['text'].split()[0]).pk}/"
    assert p03["anchors"][0]["attrs"]["href"] == f"/rooms/{room('P03').pk}/"
    uses = [c for c in p03["children"] if "data-use" in c["attrs"]]
    assert [u["text"] for u in uses] == [
        "Fiber positions 90 / 92 2 spare",
        "Copper positions 84 / 84 0 spare",
    ]


def test_s05_qa04_pod_view_header_and_access(loaded, viewer_client):
    html = get(viewer_client, f"/rooms/{room('P03').pk}/")
    crumbs = [a for a in html.anchors if a["text"] == "DC01"]
    assert crumbs and crumbs[0]["attrs"]["href"] == "/sites/DC01/"
    assert " ".join(html.h1.split()) == "DC01-P03 · Pod"
    assert "2 network racks · 9 IT racks · fiber 90/92 · copper 84/84 positions used" in html.text
    telecom = get(viewer_client, f"/rooms/{room('TR01').pk}/")
    assert " ".join(telecom.h1.split()) == "DC01-TR01 · Telecom room"
    assert "1 cross-connect rack · fiber 9/12 · copper 20/20 positions used" in telecom.text
    missing = Room.objects.order_by("-pk").first().pk + 1000
    assert viewer_client.get(f"/rooms/{missing}/").status_code == 404


def test_s05_qa05_mini_elevations(loaded, viewer_client):
    html = get(viewer_client, f"/rooms/{room('P03').pk}/")
    minis = [i for i in html.having("data-rack") if i["tag"] == "li"]
    assert [m["attrs"]["data-rack"] for m in minis] == ORDER
    for mini in minis:
        rows = [c for c in mini["children"] if "data-u" in c["attrs"]]
        assert [r["attrs"]["data-u"] for r in rows] == [str(u) for u in range(42, 0, -1)]
        link = mini["anchors"][0]["attrs"]["href"]
        assert link == f"/racks/{rack('DC01-P03-' + mini['attrs']['data-rack']).pk}/"

    nt01 = minis[0]
    panels = [c for c in nt01["children"] if "data-panel" in c["attrs"]]
    assert [p["attrs"]["data-u"] for p in panels] == [
        "42", "40", "38", "36", "34", "32", "30", "9", "8", "6", "5", "3", "2",
    ]  # fmt: skip
    for panel in panels:
        assert len([c for c in panel["children"] if "data-cell" in c["attrs"]]) == 4
    assert "F 27/28 · C 24/24" in nt01["text"]
    spare = next(c for c in nt01["children"] if c["attrs"].get("data-cell") == "FPP30-04")
    assert "cell-spare" in spare["classes"] and spare["text"] == "spare"
    used = next(c for c in nt01["children"] if c["attrs"].get("data-cell") == "FPP30-01")
    assert "cell-used" in used["classes"] and used["text"] == "used"

    it07 = minis[ORDER.index("IT07")]
    assert [p["attrs"]["data-u"] for p in it07["children"] if "data-panel" in p["attrs"]] == [
        "41",
        "39",
    ]
    assert "F 4/4 · C 4/4" in it07["text"]


def test_s05_qa06_list_view_and_sorting(loaded, viewer_client):
    base = f"/rooms/{room('P03').pk}/"
    html = get(viewer_client, f"{base}?view=list")
    rows = [i for i in html.having("data-rack") if i["tag"] == "tr"]
    assert [r["attrs"]["data-rack"] for r in rows] == ORDER
    nt01 = rows[0]["text"]
    assert nt01 == "NT01 Network 13 27 / 28 24 / 24 1"
    it07 = rows[ORDER.index("IT07")]["text"]
    assert it07 == "IT07 IT 2 4 / 4 4 / 4 0"

    by_fiber = get(viewer_client, f"{base}?view=list&sort=fiber")
    order = [i["attrs"]["data-rack"] for i in by_fiber.having("data-rack") if i["tag"] == "tr"]
    assert order[:2] == ["NT01", "NT02"]
    by_rack = get(viewer_client, f"{base}?view=list&sort=rack")
    order = [i["attrs"]["data-rack"] for i in by_rack.having("data-rack") if i["tag"] == "tr"]
    assert order == [f"IT{n:02d}" for n in range(1, 10)] + ["NT01", "NT02"]

    toggles = {
        a["text"]: a["attrs"]["href"]
        for a in by_fiber.anchors
        if a["text"] in ("Mini elevations", "List")
    }
    assert toggles["List"] == f"{base}?view=list&sort=fiber"
    assert toggles["Mini elevations"] == f"{base}?sort=fiber"


def test_s05_qa07_links_touching_the_room(loaded, viewer_client, admin_user):
    def groups(code):
        html = get(viewer_client, f"/rooms/{room(code).pk}/")
        found = {}
        for g in html.having("data-group"):
            found[g["attrs"]["data-group"]] = (
                int(g["attrs"]["data-fiber"]),
                int(g["attrs"]["data-copper"]),
            )
        total = html.one("data-total", "links")["text"]
        return found, int(total)

    p03, total = groups("P03")
    assert p03 == {
        "IT racks ↔ network racks": (36, 36),
        "Network racks ↔ network racks": (1, 2),
        "Network racks ↔ other pods": (12, 0),
        "Network racks ↔ telecom rooms": (4, 8),
    }
    assert total == 99
    tr01, total = groups("TR01")
    assert tr01 == {
        "Cross-connect racks ↔ pods": (8, 16),
        "Cross-connect racks ↔ other telecom rooms": (1, 4),
    }
    assert total == 29

    with change_reason("Test decommission", user=admin_user):
        catalog.decommission_link(Link.objects.get(number=298))
    p03, total = groups("P03")
    assert p03["IT racks ↔ network racks"] == (35, 36) and total == 98


def test_s05_qa08_last_viewed_and_ways_in(loaded, viewer_client, admin_client):
    url = f"/rooms/{room('P03').pk}/"
    before = get(viewer_client, url)
    assert not [i for i in before.items if "rack-last-viewed" in i["classes"]]

    viewer_client.get(f"/racks/{rack('DC01-P03-IT07').pk}/")
    after = get(viewer_client, url)
    marked = [i for i in after.items if "rack-last-viewed" in i["classes"]]
    assert [m["attrs"]["data-rack"] for m in marked] == ["IT07"]
    assert "Last viewed" in marked[0]["text"]
    listed = get(viewer_client, f"{url}?view=list")
    marked = [i for i in listed.items if "rack-last-viewed" in i["classes"]]
    assert [m["attrs"]["data-rack"] for m in marked] == ["IT07"]

    other = get(admin_client, url)
    assert not [i for i in other.items if "rack-last-viewed" in i["classes"]]

    index = get(viewer_client, "/racks/")
    for code in ("P01", "P02", "P03", "P04", "TR01", "TR02"):
        heading = next(a for a in index.anchors if a["text"] == f"DC01-{code}")
        assert heading["attrs"]["href"] == f"/rooms/{room(code).pk}/"


def test_s05_qa09_speed(loaded, viewer_client):
    p03, tr01 = room("P03").pk, room("TR01").pk
    for url in (
        "/sites/DC01/",
        f"/rooms/{p03}/",
        f"/rooms/{p03}/?view=list&sort=fiber",
        f"/rooms/{tr01}/",
    ):
        viewer_client.get(url)  # warm up the session
        with CaptureQueriesContext(connection) as queries:
            started = time.perf_counter()
            response = viewer_client.get(url)
            elapsed = time.perf_counter() - started
        assert response.status_code == 200
        assert len(queries) <= 20, (url, len(queries))
        assert elapsed < 1.0, f"{url}: {elapsed:.2f} s"
