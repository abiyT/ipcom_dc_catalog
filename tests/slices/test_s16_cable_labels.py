"""S16 · Cable labels: automated QA points S16-QA-01 to S16-QA-12.

Run one point with `pytest -k s16_qa03`. Every test uses loaded DC01 (built and imported once per
run, S07 amendment v2); changes made inside a test are rolled back after it. Labels in the page
preview carry data-cable-label (the link ID) and data-end; PDFs are read back with S10's reader.
"""

from __future__ import annotations

import time

import pytest
from django.db import connection
from django.http import QueryDict
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.catalog import cable_labels, growth, labels_sheet
from apps.catalog import services as catalog
from apps.catalog.history import change_reason
from apps.catalog.models import Link, Rack, Room, Site
from apps.core import pdf
from tests.slices.test_s10_qr import Page, read_pdf

pytestmark = pytest.mark.django_db

L0298 = ("DC01-P03-NT01-FPP36-01", "DC01-P03-IT07-FPP41-01")
L0374 = ("DC01-TR01-CR01-CPP08-01", "DC01-TR02-CR01-CPP08-01")
IT07_END = "DC01-P03-IT07-FPP41-01"
SPARE_P03 = "DC01-P03-NT01-FPP30-04"
PLANNED_HINT = 'Tick "Include planned links"'


# ---------------------------------------------------------------- helpers


def site() -> Site:
    return Site.objects.get(code="DC01")


def rack(label: str) -> Rack:
    site_code, room_code, rack_code = label.split("-")
    return Rack.objects.get(room__site__code=site_code, room__code=room_code, code=rack_code)


def room(code: str) -> Room:
    return Room.objects.get(site__code="DC01", code=code)


def link(link_id: str) -> Link:
    return Link.objects.get(number=int(link_id[1:]))


def choose(**params) -> cable_labels.Selection:
    """The selection for query parameters such as scope="racks", rack=[pk, pk], planned="1"."""
    query = QueryDict(mutable=True)
    for key, value in params.items():
        if isinstance(value, list | tuple):
            query.setlist(key, [str(v) for v in value])
        else:
            query[key] = str(value)
    s = site()
    return cable_labels.select(query, s, labels_sheet.ordered_racks(s), labels_sheet.rooms_of(s))


def ids(selection: cable_labels.Selection) -> list[str]:
    return [link.link_id for link in selection.links]


def next_link_number() -> int:
    with connection.cursor() as cursor:
        cursor.execute("SELECT last_value, is_called FROM catalog_link_number_seq")
        last, called = cursor.fetchone()
    return last + 1 if called else last


def admin(loaded):
    from django.contrib.auth import get_user_model

    return get_user_model().objects.get(username="abiy.admin")


def decommission(link_id: str, user) -> None:
    with change_reason("Cable removed", user=user):
        catalog.decommission_link(link(link_id))


def add_pod_p05(user) -> list[str]:
    first = next_link_number()
    growth.add_pod(site(), "P05", plan_links=True, reason="New pod P05", user=user)
    made = list(Link.objects.filter(number__gte=first).order_by("number"))
    assert len(made) == 75
    return [link.link_id for link in made]


# ---------------------------------------------------------------- QA points


def test_s16_qa01_two_labels_per_link_with_the_prd_text(loaded):
    selection = choose(scope="links", links="L0298")
    assert selection.errors == []
    first, second = selection.labels
    assert (first.link_id, first.tag, second.link_id, second.tag) == (
        "L0298",
        "End A",
        "L0298",
        "End B",
    )
    for label in (first, second):
        assert label.lines == (f"{L0298[0]} /", L0298[1])
        assert label.media_line == "Fiber · MPO-24"
        assert "Planned" not in label.media_line
    assert f"{first.end_a} / {first.end_b}" == link("L0298").label

    copper = choose(scope="links", links="L0374").labels
    assert [label.tag for label in copper] == ["End A", "End B"]
    for label in copper:
        assert label.lines == (f"{L0374[0]} /", L0374[1])
        assert label.media_line == "Copper · UTP-6"


def test_s16_qa02_links_typed_in(loaded):
    selection = choose(scope="links", links="l0298 L0001,L0298")
    assert selection.errors == []
    assert ids(selection) == ["L0001", "L0298"]
    assert [(label.link_id, label.end) for label in selection.labels] == [
        ("L0001", "A"),
        ("L0001", "B"),
        ("L0298", "A"),
        ("L0298", "B"),
    ]
    newline = choose(scope="links", links="L0298;\nL0374")
    assert ids(newline) == ["L0298", "L0374"]

    for text, message in [
        ("L9999", "Unknown link ID: L9999."),
        ("X12", "X12 is not a link ID (L followed by 4 digits)."),
        ("", "Enter at least one link ID."),
        ("  ,  ", "Enter at least one link ID."),
    ]:
        refused = choose(scope="links", links=text)
        assert refused.errors == [message], text
        assert refused.labels == []

    decommission("L0299", admin(loaded))
    refused = choose(scope="links", links="L0298, L0299")
    assert refused.errors == ["L0299 is decommissioned; its cable has no labels to print."]
    assert refused.labels == []


def test_s16_qa03_by_rack(loaded):
    it07 = rack("DC01-P03-IT07")
    selection = choose(scope="racks", rack=[it07.pk])
    assert selection.errors == []
    assert len(selection.links) == 8
    assert len(selection.labels) == 16
    assert len(selection.sheets) == 1
    assert (selection.labels[0].link_id, selection.labels[0].tag) == ("L0298", "End A")
    assert (selection.labels[-1].link_id, selection.labels[-1].tag) == ("L0356", "End B")
    assert selection.title == "Cable labels · DC01-P03-IT07 · 8 links · 16 labels"

    both = choose(scope="racks", rack=[rack("DC01-P03-NT01").pk, it07.pk])
    assert len(both.links) == 55
    assert len(set(ids(both))) == 55
    assert ids(both) == sorted(ids(both))
    assert len(both.labels) == 110
    assert len(both.sheets) == 5

    none = choose(scope="racks")
    assert none.errors == ["Select at least one rack."]
    assert none.labels == []


def test_s16_qa04_by_room_and_site(loaded):
    p03 = choose(scope="room", room=room("P03").pk)
    assert p03.errors == []
    assert len(p03.links) == 99
    assert (ids(p03)[0], ids(p03)[-1]) == ("L0023", "L0372")
    to_tr01 = [
        lk
        for lk in p03.links
        if "TR01" in lk.end_a.trunk_position.panel.rack.room.code
        or "TR01" in lk.end_b.trunk_position.panel.rack.room.code
    ]
    assert len(to_tr01) == 6
    assert len(p03.labels) == 198
    assert len(p03.sheets) == 9
    assert p03.title == "Cable labels · DC01-P03 · 99 links · 198 labels"

    tr01 = choose(scope="room", room=room("TR01").pk)
    assert (len(tr01.links), len(tr01.labels), len(tr01.sheets)) == (29, 58, 3)

    whole = choose(scope="site")
    assert (len(whole.links), len(whole.labels), len(whole.sheets)) == (377, 754, 32)
    assert ids(whole)[:2] == ["L0001", "L0002"]


def test_s16_qa05_planned_and_decommissioned_links(loaded):
    user = admin(loaded)
    planned_ids = add_pod_p05(user)
    p05 = room("P05")

    shut = choose(scope="room", room=p05.pk)
    assert shut.labels == []
    assert shut.errors == [
        f"No links to label in this selection. {PLANNED_HINT} to add the 75 planned links."
    ]
    opened = choose(scope="room", room=p05.pk, planned="1")
    assert opened.errors == []
    assert (len(opened.links), len(opened.labels)) == (75, 150)
    assert all(label.media_line.endswith(" · Planned") for label in opened.labels)

    assert len(choose(scope="site").links) == 377
    assert len(choose(scope="site", planned="1").links) == 452

    first = planned_ids[0]
    refused = choose(scope="links", links=first)
    assert refused.errors == [f'{first} is planned; tick "Include planned links" to print it.']
    assert len(choose(scope="links", links=first, planned="1").labels) == 2

    it01 = rack("DC01-P05-IT01")
    planned_it01 = list(
        Link.objects.filter(status=Link.Status.PLANNED, end_b__trunk_position__panel__rack=it01)
    )
    assert planned_it01
    growth.mark_installed(planned_it01, install_date=None, reason="Installed", user=user)
    installed = choose(scope="racks", rack=[it01.pk])
    assert installed.errors == []
    assert set(ids(installed)) == {lk.link_id for lk in planned_it01}
    assert not any("Planned" in label.media_line for label in installed.labels)

    decommission("L0298", user)
    for selection in (
        choose(scope="site"),
        choose(scope="site", planned="1"),
        choose(scope="room", room=room("P03").pk, planned="1"),
        choose(scope="racks", rack=[rack("DC01-P03-IT07").pk], planned="1"),
    ):
        assert "L0298" not in ids(selection)
        assert all(lk.status != Link.Status.DECOMMISSIONED for lk in selection.links)


def test_s16_qa06_labels_follow_changes(loaded):
    new_number = next_link_number()
    with change_reason("Moved to spare FPP30-04", user=admin(loaded)):
        catalog.repatch_link(
            link("L0298"), catalog.find_position(IT07_END), catalog.find_position(SPARE_P03)
        )
    new_id = f"L{new_number:04d}"
    it07 = choose(scope="racks", rack=[rack("DC01-P03-IT07").pk])
    assert len(it07.links) == 8
    assert "L0298" not in ids(it07)
    assert new_id in ids(it07)
    new_labels = [label for label in it07.labels if label.link_id == new_id]
    assert [label.tag for label in new_labels] == ["End A", "End B"]
    for label in new_labels:
        assert label.lines == (f"{SPARE_P03} /", IT07_END)
    refused = choose(scope="links", links="L0298")
    assert refused.errors == ["L0298 is decommissioned; its cable has no labels to print."]


def test_s16_qa07_label_stock_layout(loaded):
    layout = labels_sheet.CABLE_LAYOUT
    mm = pdf.MM
    assert layout.per_sheet == 24
    width, height = layout.label_size
    assert (round(width / mm, 3), round(height / mm, 3)) == (63.5, 33.9)
    page_h = layout.page[1]
    x, y, w, h = layout.box(0)
    assert (round(x / mm, 3), round((page_h - y - h) / mm, 3)) == (7.2, 12.9)
    assert round((layout.box(1)[0] - x) / mm, 3) == 66.0
    x, y, w, h = layout.box(23)
    assert (round((x + w) / mm, 3), round((page_h - y) / mm, 3)) == (202.7, 284.1)

    started = choose(scope="racks", rack=[rack("DC01-P03-IT07").pk], start="5")
    assert started.sheets[0][:4] == [None] * 4
    assert started.sheets[0][4].link_id == "L0298"
    for bad in ("25", "x", "0"):
        refused = choose(scope="site", start=bad)
        assert refused.errors == [
            "Start at a label position from 1 to 24 (left to right, top to bottom)."
        ]

    # The rack QR layout (S10) is unchanged.
    rack_layout = labels_sheet.LAYOUT
    margin = 10 * mm
    rack_w = (pdf.A4[0] - 2 * margin) / 2
    rack_h = (pdf.A4[1] - 2 * margin) / 6
    assert rack_layout.box(0) == (margin, pdf.A4[1] - margin - rack_h, rack_w, rack_h)
    assert rack_layout.box(11) == (
        margin + rack_w,
        pdf.A4[1] - margin - 6 * rack_h,
        rack_w,
        rack_h,
    )


def test_s16_qa08_label_pdf(loaded, viewer_client):
    it07 = rack("DC01-P03-IT07")
    url = reverse("catalog:cable_labels_pdf")
    today = timezone.localdate().isoformat()
    response = viewer_client.get(url, {"scope": "racks", "rack": it07.pk})
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"] == (
        f'attachment; filename="DC01-cable-labels-P03-IT07-{today}.pdf"'
    )
    (page,) = read_pdf(response.content)
    assert [round(v, 2) for v in page["box"]] == [0, 0, 595.28, 841.89]
    text = page["text"]
    expected = choose(scope="racks", rack=[it07.pk])
    for lk in expected.links:
        assert text.count(lk.link_id) == 2, lk.link_id
    assert text.count("End A") == 8
    assert text.count("End B") == 8
    for label in expected.labels:
        assert label.lines[0] in text
        assert label.lines[1] in text
    assert text.count(f"{L0298[0]} /") == 2
    assert text.count("Fiber · MPO-24") == 8
    assert text.count("Copper · UTP-6") == 8
    # 16 cut guides plus 16 tags, each inside its label slot.
    assert len(page["boxes"]) == 32

    site_pages = read_pdf(viewer_client.get(url, {"scope": "site"}).content)
    assert len(site_pages) == 32

    for params, code in [
        ({"scope": "links", "links": "L0298"}, "L0298"),
        ({"scope": "links", "links": "L0298 L0374"}, "links"),
        ({"scope": "racks", "rack": [it07.pk, rack("DC01-P03-IT08").pk]}, "racks"),
        ({"scope": "room", "room": room("P03").pk}, "P03"),
        ({"scope": "site"}, "site"),
    ]:
        named = viewer_client.get(url, params)
        assert named.status_code == 200, params
        assert named["Content-Disposition"] == (
            f'attachment; filename="DC01-cable-labels-{code}-{today}.pdf"'
        )

    # Both end-label lines of every link fit inside the label at 7 pt or more.
    left, width = cable_labels.text_area(labels_sheet.CABLE_LAYOUT.box(0))
    for label in choose(scope="site").labels[::2]:
        for line in label.lines:
            size = cable_labels.line_size(line, width)
            assert size >= 7
            assert pdf.text_width(line, "Courier-Bold", size) <= width, line

    refused = viewer_client.get(url, {"scope": "links", "links": "L9999"})
    assert refused.status_code == 400
    assert refused.content.decode() == "Unknown link ID: L9999."


def test_s16_qa09_print_page(loaded, admin_client):
    it07 = rack("DC01-P03-IT07")
    url = reverse("catalog:cable_labels")
    response = admin_client.get(url, {"scope": "racks", "rack": it07.pk})
    assert response.status_code == 200
    html = Page(response.content.decode())
    tabs = {i["attrs"]["data-tab"]: i for i in html.having("data-tab")}
    assert tabs["rack"]["attrs"]["href"] == "/qr/labels/"
    assert tabs["rack"]["text"] == "Rack QR labels"
    assert tabs["cable"]["text"] == "Cable labels"
    assert tabs["cable"]["attrs"].get("aria-current") == "page"
    assert "aria-current" not in tabs["rack"]["attrs"]

    raw = html.html
    for value in ("links", "racks", "room", "site"):
        assert f'name="scope" value="{value}"' in raw
    assert 'name="scope" value="racks" checked' in raw
    for field in ('name="links"', 'name="room"', 'name="planned" value="1"', 'name="start"'):
        assert field in raw
    assert f'name="rack" value="{it07.pk}" checked' in raw
    assert html.one("data-stock")["text"] == (
        "A4 · 3 × 8 labels, 63.5 × 33.9 mm (placeholder until the stock is chosen)"
    )
    assert raw.count('<option value="') >= 24
    assert "Update preview" in html.text
    download = html.one("data-download")
    assert download["attrs"]["formaction"] == "/labels/cables.pdf"
    assert html.one("data-preview-title")["text"] == (
        "Cable labels · DC01-P03-IT07 · 8 links · 16 labels"
    )
    assert "Sheet 1 of 1" in html.text
    shown = [
        (i["attrs"]["data-cable-label"], i["attrs"]["data-end"])
        for i in html.having("data-cable-label")
    ]
    expected = [
        (label.link_id, label.end) for label in choose(scope="racks", rack=[it07.pk]).labels
    ]
    assert shown == expected
    assert len(html.having("data-slot-empty")) == 8
    first = html.having("data-cable-label")[0]
    assert first["text"] == f"L0298 End A {L0298[0]} / {L0298[1]} Fiber · MPO-24"

    rack_page = Page(admin_client.get("/qr/labels/").content.decode())
    rack_tabs = {i["attrs"]["data-tab"]: i for i in rack_page.having("data-tab")}
    assert rack_tabs["cable"]["attrs"]["href"] == "/labels/cables/"
    assert rack_tabs["rack"]["attrs"].get("aria-current") == "page"

    plain = Page(admin_client.get(url).content.decode())
    assert plain.one("data-preview-title")["text"] == (
        "Cable labels · DC01-P01 · 99 links · 198 labels"
    )
    assert 'name="scope" value="room" checked' in plain.html

    refused = Page(admin_client.get(url, {"scope": "links", "links": "L9999"}).content.decode())
    assert "Unknown link ID: L9999." in refused.text
    assert refused.having("data-cable-label") == []


def test_s16_qa10_ways_in(loaded, admin_client, viewer_client):
    cable = "/labels/cables/?scope=links&links=L0298"
    for client in (admin_client, viewer_client):
        html = Page(client.get("/links/L0298/").content.decode())
        (button,) = html.having("data-action", "cable-labels")
        assert button["attrs"]["href"] == cable
        assert button["text"] == "Cable labels"

    decommission("L0299", admin(loaded))
    gone = Page(admin_client.get("/links/L0299/").content.decode())
    assert gone.having("data-action", "cable-labels") == []
    assert "Cable labels" not in gone.text

    it07 = rack("DC01-P03-IT07")
    for client in (admin_client, viewer_client):
        html = Page(client.get(f"/racks/{it07.pk}/").content.decode())
        (button,) = html.having("data-action", "cable-labels")
        assert button["attrs"]["href"] == f"/labels/cables/?scope=racks&rack={it07.pk}"
        assert button["text"] == "Cable labels"


def test_s16_qa11_access(loaded, viewer_client, admin_client):
    page_url = reverse("catalog:cable_labels")
    pdf_url = reverse("catalog:cable_labels_pdf")
    before = Link.objects.count(), Link.objects.filter(status="active").count()
    for url in (page_url, pdf_url):
        signed_out = Client().get(url, {"scope": "site"})
        assert signed_out.status_code == 302
        assert signed_out["Location"].startswith("/sign-in/?next=")
        assert url in signed_out["Location"]
        assert viewer_client.get(url, {"scope": "site"}).status_code == 200
        assert viewer_client.post(url, {"scope": "site"}).status_code == 403
        assert admin_client.post(url, {"scope": "site"}).status_code == 405
    assert (Link.objects.count(), Link.objects.filter(status="active").count()) == before


def test_s16_qa12_speed(loaded, admin_client):
    for name in ("catalog:cable_labels", "catalog:cable_labels_pdf"):
        url = reverse(name)
        admin_client.get(url, {"scope": "site"})  # warm up
        started = time.perf_counter()
        response = admin_client.get(url, {"scope": "site"})
        elapsed = time.perf_counter() - started
        assert response.status_code == 200
        assert elapsed < 1.0, (name, elapsed)
