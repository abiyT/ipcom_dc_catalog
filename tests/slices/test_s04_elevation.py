"""S04 · Rack elevation: automated QA points S04-QA-01 to S04-QA-12.

Run one point with `pytest -k s04_qa07`. "Loaded DC01" means `build_site DC01` plus a committed
import of data/corrected_links.csv. Tests read what the page shows: every position card carries
data-position (short label), data-far (full far-end label, empty when spare) and data-link.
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
from apps.catalog.models import Link, Rack
from apps.imports import services as imports

pytestmark = pytest.mark.django_db

ROOT = Path(__file__).resolve().parents[2]
CSV_PATH = ROOT / "data" / "corrected_links.csv"


# ---------------------------------------------------------------- helpers


def corrected_text() -> str:
    return CSV_PATH.read_bytes().decode("utf-8-sig")


def corrected_rows() -> list[dict]:
    return list(csv.DictReader(io.StringIO(corrected_text())))


class Page(HTMLParser):
    """Collects the elements a test looks at: cards, links, rows, headings and visible text."""

    def __init__(self, html: str):
        super().__init__()
        self.cards: list[dict] = []
        self.anchors: list[dict] = []
        self.rows: list[dict] = []
        self.far_racks: list[dict] = []
        self.totals: dict[str, str] = {}
        self.h1 = ""
        self._stack: list[tuple[str, dict]] = []
        self._text: list[str] = []
        self._card: dict | None = None
        self._row: dict | None = None
        self._anchor: dict | None = None
        self._total: str | None = None
        self._in_h1 = False
        self.feed(html)
        self.text = " ".join(" ".join(self._text).split())

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "li" and "card" in classes:
            self._card = {
                "position": a.get("data-position"),
                "far": a.get("data-far"),
                "link": a.get("data-link"),
                "id": a.get("id"),
                "classes": classes,
                "anchors": [],
                "text": [],
            }
            self.cards.append(self._card)
            self._card_depth = len(self._stack)
        if tag == "li" and "u-row" in classes:
            self._row = {"classes": classes, "u": a.get("data-u"), "text": []}
            self._row_depth = len(self._stack)
            self.rows.append(self._row)
        if tag == "tr" and a.get("data-far-rack"):
            self.far_racks.append(
                {"rack": a["data-far-rack"], "fiber": a["data-fiber"], "copper": a["data-copper"]}
            )
        if tag == "td" and a.get("data-total"):
            self._total = a["data-total"]
            self.totals[self._total] = ""
        if tag == "a":
            self._anchor = {"href": a.get("href", ""), "classes": classes, "text": []}
            self.anchors.append(self._anchor)
            if self._card is not None:
                self._card["anchors"].append(self._anchor)
        if tag == "h1":
            self._in_h1 = True
        if tag not in ("br", "img", "input", "link", "meta"):
            self._stack.append((tag, a))

    def handle_endtag(self, tag):
        if self._stack:
            self._stack.pop()
        if tag == "li" and self._card is not None and len(self._stack) == self._card_depth:
            self._card["text"] = " ".join(" ".join(self._card["text"]).split())
            self._card = None
        if tag == "li" and self._row is not None and len(self._stack) == self._row_depth:
            self._row = None
        if tag == "a" and self._anchor is not None:
            self._anchor["text"] = " ".join(" ".join(self._anchor["text"]).split())
            self._anchor = None
        if tag == "td":
            self._total = None
        if tag == "h1":
            self._in_h1 = False

    def handle_data(self, data):
        self._text.append(data)
        if self._card is not None:
            self._card["text"].append(data)
        if self._anchor is not None:
            self._anchor["text"].append(data)
        if self._row is not None:
            self._row["text"].append(data)
        if self._total:
            self.totals[self._total] += data.strip()
        if self._in_h1:
            self.h1 += data.strip()

    def card(self, position: str) -> dict:
        found = [c for c in self.cards if c["position"] == position]
        assert len(found) == 1, f"{position}: {len(found)} cards"
        return found[0]

    def row_texts(self) -> list[str]:
        return [" ".join(" ".join(r["text"]).split()) for r in self.rows]


def rack(label: str) -> Rack:
    site, room, code = label.split("-")
    return Rack.objects.get(room__site__code=site, room__code=room, code=code)


def page(client: Client, label: str, query: str = "") -> Page:
    response = client.get(f"/racks/{rack(label).pk}/{query}")
    assert response.status_code == 200
    return Page(response.content.decode())


def far_link(card: dict) -> dict:
    return next(a for a in card["anchors"] if "card-far" in a["classes"])


def main_link(card: dict) -> dict | None:
    return next((a for a in card["anchors"] if "card-main" in a["classes"]), None)


@pytest.fixture
def loaded(db, admin_user):
    catalog.build_site("DC01", reason="Initial DC01 build", user=admin_user)
    batch = imports.create_batch(
        file_name="corrected_links.csv", data=corrected_text().encode(), user=admin_user
    )
    batch = imports.run(batch, commit=True, reason="Go-live import", user=admin_user)
    assert batch.outcome == "committed", batch.errors[:5]
    return batch


# ---------------------------------------------------------------- QA points


def test_s04_qa01_racks_index(loaded, viewer_client, admin_client):
    response = viewer_client.get("/racks/")
    assert response.status_code == 200
    html = Page(response.content.decode())
    rack_links = [a for a in html.anchors if "rack-chip" in a["classes"]]
    assert len(rack_links) == 46
    assert {a["href"] for a in rack_links} == {f"/racks/{r.pk}/" for r in Rack.objects.all()}
    for room in ("P01", "P02", "P03", "P04"):
        assert f"DC01-{room}" in html.text
        for code in ["NT01", "NT02"] + [f"IT{n:02d}" for n in range(1, 10)]:
            assert f"DC01-{room}-{code}" in html.text
    assert "DC01-TR01-CR01" in html.text and "DC01-TR02-CR01" in html.text
    assert html.text.index("DC01-P01") < html.text.index("DC01-P04") < html.text.index("DC01-TR01")

    for client in (viewer_client, admin_client):
        home = Page(client.get("/").content.decode())
        assert any(a["href"] == "/racks/" and a["text"] == "Racks" for a in home.anchors)

    signed_out = Client().get("/racks/")
    assert signed_out.status_code == 302
    assert signed_out["Location"].startswith("/sign-in/")


def test_s04_qa02_header_and_access(loaded, viewer_client):
    nt01 = rack("DC01-P03-NT01")
    response = viewer_client.get(f"/racks/{nt01.pk}/")
    assert response.status_code == 200
    html = Page(response.content.decode())
    assert html.h1 == "DC01-P03-NT01"
    for text in ("Network rack", "42U", "Standard network rack", "front view"):
        assert text in html.text

    missing = Rack.objects.order_by("-pk").first().pk + 1000
    assert viewer_client.get(f"/racks/{missing}/").status_code == 404

    signed_out = Client().get(f"/racks/{nt01.pk}/")
    assert signed_out.status_code == 302
    assert signed_out["Location"] == f"/sign-in/?next=/racks/{nt01.pk}/"


def test_s04_qa03_u_scale_and_panel_rows(loaded, viewer_client):
    html = page(viewer_client, "DC01-P03-NT01")
    panel_rows = [r for r in html.rows if "u-panel" in r["classes"]]
    codes = [" ".join(" ".join(r["text"]).split()).split()[1] for r in panel_rows]
    assert codes == [
        "FPP42", "FPP40", "FPP38", "FPP36", "FPP34", "FPP32", "FPP30",
        "CPP09", "CPP08", "CPP06", "CPP05", "CPP03", "CPP02",
    ]  # fmt: skip
    for code in codes:
        cards = [c for c in html.cards if c["position"].startswith(code + "-")]
        assert [c["position"] for c in cards] == [f"{code}-0{n}" for n in range(1, 5)]
        assert [c["text"].split()[0] for c in cards] == ["01", "02", "03", "04"]
    texts = html.row_texts()
    assert any(t.startswith("U30 FPP30 Fiber · 3/4") for t in texts)
    assert any(t.startswith("U42 FPP42 Fiber · 4/4") for t in texts)
    assert any(t.startswith("U9 CPP09 Copper · 4/4") for t in texts)

    it07 = page(viewer_client, "DC01-P03-IT07")
    it07_codes = [
        " ".join(" ".join(r["text"]).split()).split()[1]
        for r in it07.rows
        if "u-panel" in r["classes"]
    ]
    assert it07_codes == ["FPP41", "CPP39"]


def test_s04_qa04_condensed_empty_u(loaded, viewer_client):
    html = page(viewer_client, "DC01-P03-NT01")
    texts = html.row_texts()
    assert "U29–U10 · 20U empty (switches and servers are phase 2)" in texts
    assert "U41 · empty" in texts and "U1 · empty" in texts
    # U41, U39, U37, U35, U33, U31, U29–U10, U7, U4, U1
    assert len([t for t in texts if "empty" in t]) == 10
    assert len(html.rows) == 13 + 10  # 13 panel rows

    every = page(viewer_client, "DC01-P03-NT01", "?empty=all")
    assert len(every.rows) == 42
    assert [r["u"] for r in every.rows] == [str(u) for u in range(42, 0, -1)]


def test_s04_qa05_card_states_are_not_colour_alone(loaded, viewer_client, admin_user):
    html = page(viewer_client, "DC01-P03-NT01")
    fiber = html.card("FPP42-01")
    assert "card-fiber" in fiber["classes"] and "MPO-24" in fiber["text"]
    copper = html.card("CPP09-01")
    assert "card-copper" in copper["classes"] and "UTP-6" in copper["text"]
    spare = html.card("FPP30-04")
    assert "card-spare" in spare["classes"] and "Spare" in spare["text"]
    assert spare["anchors"] == [] and spare["link"] == "" and spare["far"] == ""

    planned = Link.objects.get(number=298)
    decommissioned = Link.objects.get(number=299)
    with change_reason("Test states", user=admin_user):
        planned.status = Link.Status.PLANNED
        planned.save(update_fields=["status"])
        catalog.decommission_link(decommissioned)

    html = page(viewer_client, "DC01-P03-NT01")
    card = html.card("FPP36-01")
    assert "card-planned" in card["classes"] and "Planned" in card["text"]
    assert card["link"] == "L0298"
    gone = html.card("FPP36-02")
    assert "card-spare" in gone["classes"] and "Spare" in gone["text"]
    assert "L0299" not in html.text
    assert "51 of 52" not in html.text and "50 of 52 used" in html.text


def test_s04_qa06_short_and_full_labels(loaded, viewer_client):
    html = page(viewer_client, "DC01-P03-NT01")
    assert far_link(html.card("FPP36-01"))["text"] == "IT07 · FPP41-01"
    assert far_link(html.card("FPP34-03"))["text"] == "TR01-CR01 · FPP11-01"
    assert "DC01-P03-NT01-FPP36-01" not in html.card("FPP36-01")["text"]

    full = page(viewer_client, "DC01-P03-NT01", "?labels=full")
    assert far_link(full.card("FPP36-01"))["text"] == "DC01-P03-IT07-FPP41-01"
    assert far_link(full.card("FPP34-03"))["text"] == "DC01-TR01-CR01-FPP11-01"
    assert "DC01-P03-NT01-FPP36-01" in full.card("FPP36-01")["text"]

    highlighted = page(viewer_client, "DC01-P03-NT01", "?highlight=FPP36-01")
    toggles = {a["text"]: a["href"] for a in highlighted.anchors if "toggle-option" in a["classes"]}
    assert "highlight=FPP36-01" in toggles["Full labels"]
    assert "labels=full" in toggles["Full labels"]
    assert "highlight=FPP36-01" in toggles["Short labels"]
    assert "labels=" not in toggles["Short labels"]


def test_s04_qa07_highlight_from_url(loaded, viewer_client):
    nt01 = rack("DC01-P03-NT01")
    html = page(viewer_client, "DC01-P03-NT01", "?highlight=FPP36-01,FPP36-02")
    marked = [c["position"] for c in html.cards if "card-highlighted" in c["classes"]]
    assert marked == ["FPP36-01", "FPP36-02"]
    for position in marked:
        assert "Highlighted" in html.card(position)["text"]
    assert "Highlighted" not in html.card("FPP36-03")["text"]
    assert "2 positions highlighted" in html.text
    clear = next(a for a in html.anchors if a["text"] == "Clear")
    assert clear["href"] == f"/racks/{nt01.pk}/"

    unknown = page(viewer_client, "DC01-P03-NT01", "?highlight=FPP99-09")
    assert not any("card-highlighted" in c["classes"] for c in unknown.cards)
    assert "FPP99-09 is not on this rack" in unknown.text
    assert "1 position highlighted" not in unknown.text
    assert "positions highlighted" not in unknown.text


def test_s04_qa08_far_end_jumps(loaded, viewer_client):
    nt01, it07 = rack("DC01-P03-NT01"), rack("DC01-P03-IT07")
    html = page(viewer_client, "DC01-P03-NT01")
    href = far_link(html.card("FPP36-01"))["href"]
    assert href == f"/racks/{it07.pk}/?highlight=FPP41-01#FPP41-01"

    jumped = Page(viewer_client.get(href.split("#")[0]).content.decode())
    assert jumped.h1 == "DC01-P03-IT07"
    target = jumped.card("FPP41-01")
    assert "card-highlighted" in target["classes"] and target["id"] == "FPP41-01"
    assert far_link(target)["href"] == f"/racks/{nt01.pk}/?highlight=FPP36-01#FPP36-01"

    # Every far-end link on every rack points to the rack holding that position.
    by_pk = {r.pk: r.label for r in Rack.objects.select_related("room__site")}
    for r in Rack.objects.all():
        for card in page(viewer_client, by_pk[r.pk]).cards:
            if not card["far"]:
                continue
            link = far_link(card)["href"]
            far_pk = int(link.split("/")[2])
            short = card["far"].split("-", 3)[3]
            assert card["far"] == f"{by_pk[far_pk]}-{short}"
            assert link.endswith(f"?highlight={short}#{short}")


def test_s04_qa09_card_opens_its_link(loaded, viewer_client):
    nt01 = rack("DC01-P03-NT01")
    html = page(viewer_client, "DC01-P03-NT01")
    href = main_link(html.card("FPP36-01"))["href"]
    assert href.startswith(f"/racks/{nt01.pk}/?") and "link=L0298" in href

    source = next(r["source_cell"] for r in corrected_rows() if r["link_id"] == "L0298")
    shown = Page(viewer_client.get(href.split("#")[0]).content.decode())
    summary = shown.text[shown.text.index("Link L0298") :]
    for text in (
        "L0298",
        "DC01-P03-NT01-FPP36-01",
        "DC01-P03-IT07-FPP41-01",
        "Fiber",
        "MPO-24",
        "Active",
        source,
    ):
        assert text in summary

    other = page(viewer_client, "DC01-P03-NT01", "?link=L0001")
    assert "Link not found on this rack" in other.text
    assert main_link(html.card("FPP30-04")) is None


def test_s04_qa10_rack_facts_and_connections(loaded, viewer_client):
    html = page(viewer_client, "DC01-P03-NT01")
    for text in ("P03 · Pod", "Network", "42U", "7 fiber · 6 copper", "51 of 52 used"):
        assert text in html.text
    far = {f["rack"]: (int(f["fiber"]), int(f["copper"])) for f in html.far_racks}
    expected = {f"DC01-P03-IT{n:02d}": (2, 2) for n in range(1, 10)}
    expected["DC01-P03-NT02"] = (1, 2)
    for other in ("P01-NT01", "P01-NT02", "P02-NT01", "P02-NT02", "P04-NT01", "P04-NT02"):
        expected[f"DC01-{other}"] = (1, 0)
    expected["DC01-TR01-CR01"] = (1, 2)
    expected["DC01-TR02-CR01"] = (1, 2)
    assert far == expected
    assert [f["rack"] for f in html.far_racks][:10] == [
        *(f"DC01-P03-IT{n:02d}" for n in range(1, 10)),
        "DC01-P03-NT02",
    ]
    assert html.totals == {"fiber": "27", "copper": "24"}
    assert "18 racks · 51 trunks" in html.text

    tr01 = page(viewer_client, "DC01-TR01-CR01")
    assert "29 of 32 used" in tr01.text
    assert len(tr01.far_racks) == 9


def test_s04_qa11_all_46_elevations_match_corrected_list(loaded, viewer_client):
    expected: dict[str, tuple[str, str]] = {}
    for row in corrected_rows():
        expected[row["end_a"]] = (row["end_b"], row["link_id"])
        expected[row["end_b"]] = (row["end_a"], row["link_id"])
    assert len(expected) == 754

    index = Page(viewer_client.get("/racks/").content.decode())
    hrefs = [a["href"] for a in index.anchors if "rack-chip" in a["classes"]]
    assert len(hrefs) == 46

    seen: dict[str, tuple[str, str]] = {}
    for href in hrefs:
        html = Page(viewer_client.get(href).content.decode())
        assert html.h1.startswith("DC01-")
        for card in html.cards:
            label = f"{html.h1}-{card['position']}"
            assert label not in seen, f"{label} shown twice"
            seen[label] = (card["far"], card["link"])

    assert len(seen) == 768
    used = {label: value for label, value in seen.items() if value != ("", "")}
    # Report differences compactly; a full dict diff of 754 entries is very slow to build.
    wrong = sorted(
        f"{label}: page {used.get(label)} list {expected.get(label)}"
        for label in set(used) | set(expected)
        if used.get(label) != expected.get(label)
    )
    assert not wrong, f"{len(wrong)} positions differ, first: {wrong[:5]}"
    assert len(seen) - len(used) == 14


def test_s04_qa12_page_speed(loaded, viewer_client):
    counts = {}
    for label in ("DC01-P03-NT01", "DC01-P03-IT07", "DC01-TR01-CR01"):
        pk = rack(label).pk
        viewer_client.get(f"/racks/{pk}/")  # warm up the session
        with CaptureQueriesContext(connection) as queries:
            started = time.perf_counter()
            response = viewer_client.get(f"/racks/{pk}/")
            elapsed = time.perf_counter() - started
        assert response.status_code == 200
        assert elapsed < 1.0, f"{label}: {elapsed:.2f} s"
        counts[label] = len(queries)
    assert counts["DC01-P03-NT01"] <= 15, counts
    assert len(set(counts.values())) == 1, counts
