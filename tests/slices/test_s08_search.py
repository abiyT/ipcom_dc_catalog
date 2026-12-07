"""S08 · Search: automated QA points S08-QA-01 to S08-QA-09.

Run one point with `pytest -k s08_qa02`. Every test uses loaded DC01 (built and imported once per
run, S07 amendment v2). Result rows carry data-type and data-label; type tabs carry data-type and
data-count; collapsed groups are <details data-group="…">.
"""

from __future__ import annotations

import json
import time
from html.parser import HTMLParser
from urllib.parse import quote

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from apps.catalog.history import change_reason
from apps.catalog.models import Link, Panel, Rack

pytestmark = pytest.mark.django_db


def squash(parts: list[str]) -> str:
    return " ".join(" ".join(parts).split())


class Page(HTMLParser):
    """Rows, tabs, details groups, anchors, forms and visible text of a page."""

    def __init__(self, html: str):
        super().__init__()
        self.rows: list[dict] = []
        self.tabs: list[dict] = []
        self.details: list[dict] = []
        self.anchors: list[dict] = []
        self.forms: list[dict] = []
        self.inputs: list[dict] = []
        self.labels: list[dict] = []
        self.datalists: list[str] = []
        self.marks: list[str] = []
        self._stack: list[str] = []
        self._open: list[dict] = []
        self._text: list[str] = []
        self._in_mark = False
        self.feed(html)
        self.text = squash(self._text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        depth = len(self._stack)
        item = None
        if a.get("data-label") is not None and a.get("data-type"):
            item = {"attrs": a, "text": [], "anchors": [], "tag": tag, "depth": depth}
            self.rows.append(item)
        if tag == "a":
            anchor = {
                "href": a.get("href", ""),
                "classes": classes,
                "text": [],
                "attrs": a,
                "tag": "a",
                "depth": depth,
                "anchors": [],
            }
            for open_item in self._open:
                open_item["anchors"].append(anchor)
            self.anchors.append(anchor)
            if a.get("data-count") is not None:
                self.tabs.append(anchor)
            self._open.append(anchor)
        if tag == "details":
            self.details.append(a)
        if tag == "form":
            self.forms.append(a)
        if tag == "input":
            self.inputs.append(a)
        if tag == "label":
            item_label = {"attrs": a, "text": [], "tag": "label", "depth": depth, "anchors": []}
            self.labels.append(item_label)
            self._open.append(item_label)
        if tag == "datalist":
            self.datalists.append(a.get("id", ""))
        if tag == "mark":
            self._in_mark = True
            self.marks.append("")
        if item is not None:
            self._open.append(item)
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
        if tag == "mark":
            self._in_mark = False

    def handle_data(self, data):
        self._text.append(data)
        for item in self._open:
            item["text"].append(data)
        if self._in_mark:
            self.marks[-1] += data

    def counts(self) -> dict[str, int]:
        return {t["attrs"]["data-type"]: int(t["attrs"]["data-count"]) for t in self.tabs}

    def rows_of(self, kind: str) -> list[dict]:
        return [r for r in self.rows if r["attrs"]["data-type"] == kind]

    def anchor(self, text: str) -> dict:
        return next(a for a in self.anchors if a["text"] == text)


def get(client: Client, url: str) -> Page:
    response = client.get(url)
    assert response.status_code == 200, (url, response.status_code)
    return Page(response.content.decode())


def rack(label: str) -> Rack:
    site, room, code = label.split("-")
    return Rack.objects.get(room__site__code=site, room__code=room, code=code)


def panel(label: str) -> Panel:
    rack_label, code = label.rsplit("-", 1)
    media = "fiber" if code.startswith("FPP") else "copper"
    return Panel.objects.get(rack=rack(rack_label), u_position=int(code[3:]), media=media)


P03_IT07 = {"all": 91, "racks": 1, "panels": 2, "positions": 8, "links": 8, "ports": 72}


# ---------------------------------------------------------------- QA points


def test_s08_qa01_search_field_page_and_access(loaded, viewer_client):
    nt01 = rack("DC01-P03-NT01")
    for url in ("/racks/", f"/racks/{nt01.pk}/", f"/panels/{panel('DC01-P03-NT01-FPP36').pk}/"):
        page = get(viewer_client, url)
        assert any(f.get("action") == "/search/" for f in page.forms), url
        field = next(i for i in page.inputs if i.get("id") == "topbar-q")
        assert field["name"] == "q"
        label = next(lab for lab in page.labels if lab["attrs"].get("for") == "topbar-q")
        assert label["text"] == "Search label, link or cable ID"

    page = get(viewer_client, "/search/?q=P03-IT07")
    assert next(i for i in page.inputs if i.get("id") == "topbar-q")["value"] == "P03-IT07"
    empty = get(viewer_client, "/search/")
    assert empty.rows == [] and "Type a label, link ID or cable ID" in empty.text
    short = get(viewer_client, "/search/?q=P")
    assert short.rows == [] and "Type at least 2 characters" in short.text

    signed_out = Client().get("/search/?q=P03-IT07")
    assert signed_out.status_code == 302
    assert signed_out["Location"] == "/sign-in/?next=/search/%3Fq%3DP03-IT07"


def test_s08_qa02_p03_it07_counts(loaded, viewer_client):
    assert get(viewer_client, "/search/?q=P03-IT07").counts() == P03_IT07
    assert get(viewer_client, "/search/?q=p03-it07").counts() == P03_IT07


def test_s08_qa03_result_rows(loaded, viewer_client):
    html = get(viewer_client, "/search/?q=P03-IT07")
    (rack_row,) = html.rows_of("rack")
    assert rack_row["attrs"]["data-label"] == "DC01-P03-IT07"
    for text in ("IT rack", "P03", "42U", "Fiber 4/4 · Copper 4/4"):
        assert text in rack_row["text"], text

    panels = html.rows_of("panel")
    assert [p["attrs"]["data-label"] for p in panels] == [
        "DC01-P03-IT07-FPP41",
        "DC01-P03-IT07-CPP39",
    ]
    assert "U41 · Fiber · 4/4 in use" in panels[0]["text"]
    for row, label in zip(panels, ("DC01-P03-IT07-FPP41", "DC01-P03-IT07-CPP39"), strict=True):
        open_panel = next(a for a in row["anchors"] if a["text"] == "Open panel")
        assert open_panel["href"] == f"/panels/{panel(label).pk}/"

    positions = html.rows_of("position")
    assert [p["attrs"]["data-label"] for p in positions] == [
        f"DC01-P03-IT07-{code}"
        for code in (
            "FPP41-01", "FPP41-02", "FPP41-03", "FPP41-04",
            "CPP39-01", "CPP39-02", "CPP39-03", "CPP39-04",
        )
    ]  # fmt: skip
    expected = [
        ("MPO-24", "NT01 · FPP36-01", "L0298"),
        ("MPO-24", "NT01 · FPP36-02", "L0299"),
        ("MPO-24", "NT02 · FPP40-01", "L0335"),
        ("MPO-24", "NT02 · FPP40-02", "L0336"),
        ("UTP-6", "NT01 · CPP05-01", "L0319"),
        ("UTP-6", "NT01 · CPP05-02", "L0320"),
        ("UTP-6", "NT02 · CPP08-01", "L0355"),
        ("UTP-6", "NT02 · CPP08-02", "L0356"),
    ]
    for row, (tag, far, link_id) in zip(positions, expected, strict=True):
        assert tag in row["text"]
        assert any(a["text"] == far for a in row["anchors"]), (row["attrs"], far)
        link = next(a for a in row["anchors"] if a["text"] == link_id)
        assert link["href"] == f"/links/{link_id}/"
    assert html.marks.count("P03-IT07") >= 1 + 2 + 8


def test_s08_qa04_type_and_media_filters(loaded, viewer_client):
    only = get(viewer_client, "/search/?q=P03-IT07&type=positions")
    assert {r["attrs"]["data-type"] for r in only.rows} == {"position"}
    assert len(only.rows) == 8 and only.counts() == P03_IT07

    copper = get(viewer_client, "/search/?q=P03-IT07&media=copper")
    assert copper.counts() == {
        "all": 34, "racks": 1, "panels": 1, "positions": 4, "links": 4, "ports": 24,
    }  # fmt: skip

    html = get(viewer_client, "/search/?q=P03-IT07")
    # Result groups only (the account menu in the top bar is a <details> too).
    groups = {d["data-group"]: d for d in html.details if d.get("data-group")}
    assert set(groups) == {"links", "ports"}
    assert all("open" not in d for d in groups.values())
    assert len(html.rows_of("position")) == 8  # positions are listed, not collapsed


def test_s08_qa05_other_queries(loaded, viewer_client, admin_user):
    for q in ("L0298", "l298"):
        page = get(viewer_client, f"/search/?q={q}")
        assert page.counts() == {
            "all": 1, "racks": 0, "panels": 0, "positions": 0, "links": 1, "ports": 0,
        }  # fmt: skip
        assert [r["attrs"]["data-label"] for r in page.rows_of("link")] == ["L0298"]

    it07 = get(viewer_client, "/search/?q=IT07").counts()
    assert it07["racks"] == 4 and it07["links"] == 32
    assert get(viewer_client, "/search/?q=FPP41-01").counts()["positions"] == 36
    one = get(viewer_client, "/search/?q=P03-IT07-FPP41-01").counts()
    assert (one["positions"], one["ports"], one["links"]) == (1, 12, 1)

    with change_reason("Installer records", user=admin_user):
        link = Link.objects.get(number=298)
        link.cable_id = "TRK-0298"
        link.save(update_fields=["cable_id"])
    assert get(viewer_client, "/search/?q=trk-0298").counts()["links"] == 1

    everything = get(viewer_client, "/search/?q=DC01")
    assert everything.counts() == {
        "all": 46 + 192 + 768 + 377 + 6960,
        "racks": 46, "panels": 192, "positions": 768, "links": 377, "ports": 6960,
    }  # fmt: skip
    for kind in ("rack", "panel", "position", "link", "port"):
        assert len(everything.rows_of(kind)) <= 50, kind
    assert "Showing 50 of 768" in everything.text


def test_s08_qa06_no_matches_and_closest_labels(loaded, viewer_client):
    typo = get(viewer_client, "/search/?q=P03-IT7")
    assert "No matches for P03-IT7" in typo.text
    closest = [r for r in typo.rows if r["attrs"]["data-type"].startswith("closest-")]
    assert 0 < len(closest) <= 10
    labels = [r["attrs"]["data-label"] for r in closest]
    assert "DC01-P03-IT07" in labels
    it07 = next(r for r in closest if r["attrs"]["data-label"] == "DC01-P03-IT07")
    assert it07["anchors"][0]["href"] == f"/racks/{rack('DC01-P03-IT07').pk}/"

    nothing = get(viewer_client, "/search/?q=ZZZ-999")
    assert "No matches for ZZZ-999" in nothing.text
    assert not [r for r in nothing.rows if r["attrs"]["data-type"].startswith("closest-")]


def test_s08_qa07_opening_results(loaded, viewer_client):
    it07, nt01 = rack("DC01-P03-IT07"), rack("DC01-P03-NT01")
    html = get(viewer_client, "/search/?q=P03-IT07")
    first = html.rows_of("position")[0]
    open_link = next(a for a in first["anchors"] if a["text"] == "Open in elevation")
    assert open_link["href"] == (f"/racks/{it07.pk}/?highlight=FPP41-01&search=P03-IT07#FPP41-01")
    far = next(a for a in first["anchors"] if a["text"] == "NT01 · FPP36-01")
    assert far["href"] == f"/racks/{nt01.pk}/?highlight=FPP36-01#FPP36-01"

    (rack_row,) = html.rows_of("rack")
    open_rack = next(a for a in rack_row["anchors"] if a["text"] == "Open elevation")
    elevation = get(viewer_client, open_rack["href"].split("#")[0])
    assert "8 positions highlighted" in elevation.text
    assert 'Opened from search "P03-IT07"' in elevation.text
    assert elevation.anchor("Back to results")["href"] == "/search/?q=P03-IT07"

    ports = get(viewer_client, "/search/?q=P03-IT07-FPP41-01-P01")
    (port_row,) = ports.rows_of("port")
    fpp41 = panel("DC01-P03-IT07-FPP41")
    assert port_row["anchors"][0]["href"] == (f"/panels/{fpp41.pk}/?port=FPP41-01-P01#FPP41-01-P01")


def test_s08_qa08_trace_suggestions_and_partial_labels(loaded, viewer_client):
    response = viewer_client.get("/search/suggest/?q=P03-IT07-FPP41")
    assert response.status_code == 200
    labels = json.loads(response.content)["labels"]
    assert 0 < len(labels) <= 10
    assert labels[:4] == [f"DC01-P03-IT07-FPP41-0{n}" for n in range(1, 5)]

    form = get(viewer_client, "/trace/")
    assert "trace-suggestions" in form.datalists
    assert next(i for i in form.inputs if i.get("id") == "trace-from")["list"] == (
        "trace-suggestions"
    )

    partial = get(viewer_client, f"/trace/?from={quote('P03-IT07-FPP41-01')}")
    assert "Matched DC01-P03-IT07-FPP41-01" in partial.text
    hops = [r["attrs"]["data-label"] for r in partial.rows if r["tag"] == "li"]
    assert hops[:3] == ["DC01-P03-IT07-FPP41-01", "L0298", "DC01-P03-NT01-FPP36-01"]

    many = get(viewer_client, "/trace/?from=FPP36-01")
    assert "8 matches for FPP36-01" in many.text
    matches = many.rows_of("match")
    assert len(matches) == 8
    for row in matches:
        label = row["attrs"]["data-label"]
        assert label.endswith("-FPP36-01")
        assert row["anchors"][0]["href"] == f"/trace/?from={label}"

    none = get(viewer_client, "/trace/?from=ZZZ-999")
    assert "No trunk position or port matches ZZZ-999" in none.text

    full = get(viewer_client, "/trace/?from=DC01-P03-IT07-FPP41-01-P08")
    hops = [r["attrs"]["data-label"] for r in full.rows if r["tag"] == "li"]
    assert hops[:3] == ["DC01-P03-IT07-FPP41-01-P08", "L0298", "DC01-P03-NT01-FPP36-01-P08"]
    assert "Matched" not in full.text


def test_s08_qa09_speed(loaded, viewer_client):
    for url in (
        "/search/?q=P03-IT07",
        "/search/?q=DC01",
        "/search/?q=DC01&type=ports",
        "/search/?q=L0298",
        "/search/?q=P03-IT7",
    ):
        viewer_client.get(url)  # warm up the session
        with CaptureQueriesContext(connection) as queries:
            started = time.perf_counter()
            response = viewer_client.get(url)
            elapsed = time.perf_counter() - started
        assert response.status_code == 200
        assert len(queries) <= 20, (url, len(queries))
        assert elapsed < 1.0, f"{url}: {elapsed:.2f} s"
