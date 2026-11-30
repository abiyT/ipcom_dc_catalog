"""S14 · Grow from templates: automated QA points S14-QA-01 to S14-QA-16.

Run one point with `pytest -k s14_qa05`. Every test uses loaded DC01 (built and imported once per
run, S07 amendment v2); changes made inside a test are rolled back after it.

Link numbers: the plan names the first new link L0378. PostgreSQL sequences are not rolled back
with a test, so each test reads the next number from `catalog_link_number_seq` before acting
and expects that one (as in S11).
"""

from __future__ import annotations

import importlib
import re
import time

import pytest
from django.apps import apps as django_apps
from django.db import connection
from django.db.models import Count
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.catalog import growth
from apps.catalog import services as catalog
from apps.catalog.history import change_reason
from apps.catalog.models import (
    Change,
    Link,
    Media,
    Panel,
    PanelTemplate,
    Port,
    Rack,
    RackTemplate,
    RackTemplateSlot,
    Room,
    TrunkPosition,
)
from tests.slices.test_s11_editing import Page, page

pytestmark = pytest.mark.django_db

IT4 = ["it", "it", "it", "it"]
UPLINKS = ["nt01", "nt01", "nt02", "nt02"]
REASON = "S14 test"


@pytest.fixture
def admin(loaded, admin_client):
    return admin_client


# ---------------------------------------------------------------- helpers


def me():
    """`abiy.admin`: changes made by the tests have a user, as every change in the app does."""
    from django.contrib.auth import get_user_model

    return get_user_model().objects.get(username="abiy.admin")


def room(code: str) -> Room:
    return Room.objects.select_related("site").get(code=code)


def rack(label: str) -> Rack:
    _site, room_code, code = label.split("-")
    return Rack.objects.select_related("room__site").get(room__code=room_code, code=code)


def panel(label: str) -> Panel:
    site, room_code, code, panel_code = label.split("-")
    media = Media.FIBER if panel_code.startswith("FPP") else Media.COPPER
    return Panel.objects.select_related("rack__room__site").get(
        rack__room__code=room_code, rack__code=code, media=media, u_position=int(panel_code[3:])
    )


def template(code: str) -> RackTemplate:
    return RackTemplate.objects.get(code=code)


def panel_template(media: str) -> PanelTemplate:
    return PanelTemplate.objects.get(code="FIBER-1U" if media == Media.FIBER else "COPPER-1U")


def position(label: str) -> TrunkPosition:
    return catalog.find_position(label)


def next_number() -> int:
    with connection.cursor() as cursor:
        cursor.execute("SELECT last_value, is_called FROM catalog_link_number_seq")
        last, called = cursor.fetchone()
    number = last + 1 if called else last
    assert number >= 378
    return number


def link_between(a: str, b: str) -> Link:
    return Link.objects.get(end_a=position(a).endpoint, end_b=position(b).endpoint)


def text_of(response) -> str:
    return Page(response.content.decode()).text


def errors_of(response) -> str:
    return Page(response.content.decode()).one("data-errors")["text"]


def input_value(response, name: str) -> str:
    found = [
        i
        for i in Page(response.content.decode()).items
        if i["tag"] == "input" and i["attrs"].get("name") == name
    ]
    assert len(found) == 1, name
    return found[0]["attrs"].get("value", "")


def last_change() -> Change:
    return Change.objects.order_by("-pk").first()


def add_network_panels(room_code: str, racks=("NT01", "NT02")) -> None:
    """A Fiber 1U at U28 and a Copper 1U at U7, all positions "To an IT rack" (QA-05)."""
    for code in racks:
        target = rack(f"DC01-{room_code}-{code}")
        for u, media in ((28, Media.FIBER), (7, Media.COPPER)):
            growth.add_panel(target, u, panel_template(media), IT4, reason=REASON, user=me())


def grow_rack(client, room_code="P03", code="IT10", tpl="IT", **extra):
    data = {
        "room": room(room_code).pk,
        "code": code,
        "template": template(tpl).pk,
        "reason": "New rack IT10",
    }
    data.update(extra)
    return client.post(reverse("catalog:admin_grow"), data)


def revert(client, change: Change, reason="Test revert"):
    return client.post(reverse("catalog:history_revert", args=[change.pk]), {"reason": reason})


# ---------------------------------------------------------------- QA-01 position roles


def test_s14_qa01_position_roles(loaded):
    it = {s.u_position: s for s in template("IT").slots.filter(active=True)}
    assert it[41].roles == UPLINKS and it[39].roles == UPLINKS
    assert growth.roles_text(it[41].roles) == "01–02 from NT01 · 03–04 from NT02"
    network = {s.u_position: s for s in template("NETWORK").slots.filter(active=True)}
    assert network[30].roles == ["other", "other", "partner", ""]
    assert growth.roles_text(network[30].roles) == "01–02 other · 03 to the partner rack · 04 —"

    assert panel("DC01-P03-NT01-FPP42").roles == IT4
    assert panel("DC01-P03-NT01-FPP34").roles == ["it", "it", "other", "other"]
    assert panel("DC01-P03-NT01-CPP03").roles == ["it", "it", "partner", "partner"]
    assert panel("DC01-P03-NT01-CPP02").roles == ["other"] * 4
    assert panel("DC01-P03-IT07-FPP41").roles == UPLINKS
    assert panel("DC01-TR01-CR01-FPP13").roles == ["other", "", "", ""]
    panels = list(Panel.objects.all())
    assert len(panels) == 192
    assert all(len(p.roles) == p.position_count for p in panels)

    # The migration's data step fills a panel whose roles are empty from its rack template.
    target = panel("DC01-P03-NT01-FPP34")
    Panel.objects.filter(pk=target.pk).update(roles=[])
    migration = importlib.import_module("apps.catalog.migrations.0009_grow")
    migration.fill_roles(django_apps, None)
    target.refresh_from_db()
    assert target.roles == ["it", "it", "other", "other"]
    assert Link.objects.count() == 377


# ---------------------------------------------------------------- QA-02 a standard IT rack


def test_s14_qa02_standard_it_rack(admin, viewer_client):
    p03 = room("P03")
    response = grow_rack(admin)
    assert response.status_code == 302, text_of(response)
    new = rack("DC01-P03-IT10")
    assert response["Location"] == reverse("catalog:rack", args=[new.pk])
    shown = admin.get(response["Location"])
    assert "Created DC01-P03-IT10: 2 panels, 8 positions, 72 ports." in text_of(shown)

    assert (new.role, new.height_u, new.template.code) == ("it", 42, "IT")
    panels = list(new.panels.order_by("-u_position"))
    assert [p.code for p in panels] == ["FPP41", "CPP39"]
    assert panels[0].roles == UPLINKS
    positions = TrunkPosition.objects.filter(panel__rack=new).select_related(
        "panel__rack__room__site"
    )
    assert sorted(p.label for p in positions) == sorted(
        [f"DC01-P03-IT10-FPP41-0{n}" for n in range(1, 5)]
        + [f"DC01-P03-IT10-CPP39-0{n}" for n in range(1, 5)]
    )
    assert all(p.status == "spare" for p in positions)
    ports = Port.objects.filter(position__panel__rack=new).select_related(
        "position__panel__rack__room__site"
    )
    assert ports.count() == 72
    assert ports.filter(position__panel__media=Media.FIBER).count() == 48
    assert ports.filter(position__panel__media=Media.COPPER).count() == 24
    ordered = sorted(
        ports, key=lambda p: (-p.position.panel.u_position, p.position.number, p.number)
    )
    assert ordered[0].label == "DC01-P03-IT10-FPP41-01-P01"
    assert ordered[-1].label == "DC01-P03-IT10-CPP39-04-P06"
    assert all(p.status == "free" for p in ports)

    assert viewer_client.get(f"/r/{new.pk}/").status_code == 200
    sheet = viewer_client.get(f"/qr/labels/?scope=room&room={p03.pk}").content.decode()
    assert len(re.findall(r'data-label="DC01-P03-', sheet)) == 12
    assert 'data-label="DC01-P03-IT10"' in sheet
    assert Rack.objects.count() == 47


# ---------------------------------------------------------------- QA-03 rack code checks


def test_s14_qa03_suggestions(admin):
    url = reverse("catalog:admin_grow")
    p03, tr01 = room("P03"), room("TR01")
    cases = [(p03, "IT", "IT10"), (p03, "NETWORK", "NT03"), (tr01, "TELECOM", "CR02")]
    for where, tpl, expected in cases:
        response = admin.get(url, {"room": where.pk, "template": template(tpl).pk})
        assert response.status_code == 200
        assert input_value(response, "code") == expected, (where.code, tpl)


def test_s14_qa03_refusals(admin):
    cases = [
        ({"code": "IT07"}, "DC01-P03-IT07 already exists."),
        ({"code": "IT1"}, "Rack code must be NT, IT or CR plus two digits."),
        ({"code": "NT10"}, "An IT rack's code starts with IT."),
        ({"room_code": "TR01", "code": "IT10"}, "IT racks go in a pod; TR01 is a telecom room."),
        (
            {"code": "CR02", "tpl": "TELECOM"},
            "Cross-connect racks go in a telecom room; P03 is a pod.",
        ),
        ({"code": "IT10", "reason": ""}, "Give a reason for the change."),
    ]
    for values, message in cases:
        values = dict(values)
        room_code = values.pop("room_code", "P03")
        tpl = values.pop("tpl", "IT")
        code = values.pop("code")
        response = grow_rack(admin, room_code, code, tpl, **values)
        assert response.status_code == 400, message
        assert message in errors_of(response)
        assert Rack.objects.count() == 46


# ---------------------------------------------------------------- QA-04 capacity up front

CAPACITY_P03 = (
    "Can't plan all links: NT01 and NT02 in P03 have no spare IT positions for fiber or copper. "
    "Add panels to the network racks first, or create the rack without links."
)


def test_s14_qa04_capacity_check(admin):
    p03 = room("P03")
    preview = admin.get(
        reverse("catalog:admin_grow_preview"),
        {"room": p03.pk, "template": template("IT").pk, "code": "IT10", "links": "1"},
    )
    assert preview.status_code == 200
    shown = page(preview)
    assert shown.one("data-capacity")["text"] == CAPACITY_P03
    assert not shown.find("data-planned")

    refused = grow_rack(admin, links="1")
    assert refused.status_code == 400
    assert CAPACITY_P03 in errors_of(refused)
    assert Rack.objects.count() == 46

    network = admin.get(
        reverse("catalog:admin_grow"), {"room": p03.pk, "template": template("NETWORK").pk}
    )
    assert growth.NO_LINKS_TO_PLAN in text_of(network)
    assert 'name="links"' not in network.content.decode()


# ---------------------------------------------------------------- QA-05 planned uplinks


def test_s14_qa05_planned_uplinks(admin):
    add_network_panels("P03")
    p03 = room("P03")
    preview = page(
        admin.get(
            reverse("catalog:admin_grow_preview"),
            {"room": p03.pk, "template": template("IT").pk, "code": "IT10", "links": "1"},
        )
    )
    expected = [
        ("DC01-P03-NT01-FPP28-01", "DC01-P03-IT10-FPP41-01"),
        ("DC01-P03-NT01-FPP28-02", "DC01-P03-IT10-FPP41-02"),
        ("DC01-P03-NT02-FPP28-01", "DC01-P03-IT10-FPP41-03"),
        ("DC01-P03-NT02-FPP28-02", "DC01-P03-IT10-FPP41-04"),
        ("DC01-P03-NT01-CPP07-01", "DC01-P03-IT10-CPP39-01"),
        ("DC01-P03-NT01-CPP07-02", "DC01-P03-IT10-CPP39-02"),
        ("DC01-P03-NT02-CPP07-01", "DC01-P03-IT10-CPP39-03"),
        ("DC01-P03-NT02-CPP07-02", "DC01-P03-IT10-CPP39-04"),
    ]
    assert [(i["attrs"]["data-a"], i["attrs"]["data-b"]) for i in preview.find("data-planned")] == (
        expected
    )

    first = next_number()
    response = grow_rack(admin, links="1")
    assert response.status_code == 302, text_of(response)
    for offset, (a, b) in enumerate(expected):
        made = link_between(a, b)
        assert made.number == first + offset
        assert made.status == Link.Status.PLANNED
        media = Media.FIBER if "FPP" in a else Media.COPPER
        assert (made.media, made.trunk_type) == (media, catalog.MEDIA_TRUNK[media])
    elevation = admin.get(reverse("catalog:rack", args=[rack("DC01-P03-IT10").pk]))
    cards = [
        i
        for i in page(elevation).find("data-position")
        if i["tag"] == "li" and "card-planned" in i["attrs"]["class"]
    ]
    assert len(cards) == 8
    assert all("Planned" in c["text"] for c in cards)
    change = last_change()
    assert (change.action, change.subject) == ("add_rack", "DC01-P03-IT10")
    assert set(change.links.values_list("number", flat=True)) == set(range(first, first + 8))


def test_s14_qa05_only_nt01_has_room(admin):
    add_network_panels("P03", racks=("NT01",))
    plan = growth.plan_rack(room("P03"), "IT10", template("IT"))
    assert not plan.complete
    assert growth.capacity_message(plan, room("P03")) == (
        "Can't plan all links: NT02 in P03 has no spare IT positions for fiber or copper. "
        "Add panels to the network racks first, or create the rack without links."
    )
    refused = grow_rack(admin, links="1")
    assert refused.status_code == 400
    assert not Rack.objects.filter(code="IT10").exists()


# ---------------------------------------------------------------- QA-06 add a pod


def test_s14_qa06_add_pod(admin):
    url = reverse("catalog:admin_grow_pod")
    shown = admin.get(url)
    assert shown.status_code == 200
    assert input_value(shown, "code") == "P05"
    figures = {i["attrs"]["data-stat"]: i["text"] for i in page(shown).find("data-stat")}
    assert figures == {
        "racks": "Racks 2 network + 9 IT",
        "panels": "Panels 44",
        "positions": "Trunk positions 176",
        "ports": "Ports 1,608",
        "links": "Links inside the pod (planned) 75",
    }
    assert page(shown).one("data-note")["text"] == (
        "Mesh and telecom-room links need spare positions there; add them by hand."
    )

    first = next_number()
    started = time.perf_counter()
    response = admin.post(url, {"code": "P05", "links": "1", "reason": "New pod P05"})
    assert time.perf_counter() - started < 10
    assert response.status_code == 302, text_of(response)
    p05 = room("P05")
    assert response["Location"] == reverse("catalog:room", args=[p05.pk])
    assert (
        "Created DC01-P05: 11 racks, 44 panels, 176 positions, 1,608 ports, 75 planned links."
        in text_of(admin.get(response["Location"]))
    )
    codes = sorted(p05.racks.values_list("code", flat=True))
    assert codes == ["IT01", "IT02", "IT03", "IT04", "IT05", "IT06", "IT07", "IT08", "IT09"] + [
        "NT01",
        "NT02",
    ]
    counts = catalog.site_counts(p05.site)
    assert counts["racks"] == 57
    assert Panel.objects.filter(rack__room=p05).count() == 44
    assert TrunkPosition.objects.filter(panel__rack__room=p05).count() == 176
    assert Port.objects.filter(position__panel__rack__room=p05).count() == 1608
    made = Link.objects.filter(number__gte=first)
    assert made.count() == 75
    assert set(made.values_list("status", flat=True)) == {"planned"}
    assert sorted(made.values_list("number", flat=True)) == list(range(first, first + 75))
    for a, b in [
        ("DC01-P05-NT01-FPP42-01", "DC01-P05-IT01-FPP41-01"),
        ("DC01-P05-NT02-FPP42-01", "DC01-P05-IT01-FPP41-03"),
        ("DC01-P05-NT01-FPP34-01", "DC01-P05-IT09-FPP41-01"),
        ("DC01-P05-NT01-CPP09-01", "DC01-P05-IT01-CPP39-01"),
        ("DC01-P05-NT01-FPP30-03", "DC01-P05-NT02-FPP30-03"),
        ("DC01-P05-NT01-CPP03-04", "DC01-P05-NT02-CPP03-04"),
    ]:
        assert link_between(a, b).status == Link.Status.PLANNED
    network_only = made.filter(
        end_a__trunk_position__panel__rack__role="network",
        end_b__trunk_position__panel__rack__role="network",
    )
    assert network_only.count() == 3
    assert Room.objects.filter(site=p05.site, room_type="pod").count() == 5
    change = last_change()
    assert (change.action, change.subject) == ("add_pod", "DC01-P05")

    preview = page(
        admin.get(
            reverse("catalog:admin_grow_preview"),
            {"room": p05.pk, "template": template("IT").pk, "code": "IT10", "links": "1"},
        )
    )
    assert preview.one("data-capacity")["text"].startswith(
        "Can't plan all links: NT01 and NT02 in P05 have no spare IT positions"
    )

    for code, message in (
        ("P03", "DC01-P03 already exists."),
        ("P5", "Pod code must be P plus two digits."),
    ):
        refused = admin.post(url, {"code": code, "links": "1", "reason": "Try"})
        assert refused.status_code == 400
        assert message in errors_of(refused)
    assert Rack.objects.count() == 57


# ---------------------------------------------------------------- QA-07 add a panel


def test_s14_qa07_add_panel(admin):
    nt01 = rack("DC01-P03-NT01")
    url = reverse("catalog:panel_add", args=[nt01.pk])
    form = page(admin.get(url))
    free = {int(i["attrs"]["data-free-u"]) for i in form.find("data-free-u")}
    assert 28 in free and not {30, 32, 34, 42, 9, 2} & free
    assert len(free) == 42 - 13

    data = {"u": "28", "template": panel_template(Media.FIBER).pk, "reason": "Room for IT10"}
    data.update({f"role_{n}": "it" for n in range(1, 5)})
    response = admin.post(url, data)
    assert response.status_code == 302, text_of(response)
    added = panel("DC01-P03-NT01-FPP28")
    assert added.roles == IT4
    positions = list(added.positions.order_by("number"))
    assert [p.label for p in positions] == [f"DC01-P03-NT01-FPP28-0{n}" for n in range(1, 5)]
    assert all(p.status == "spare" for p in positions)
    assert Port.objects.filter(position__panel=added).count() == 48
    elevation = page(admin.get(reverse("catalog:rack", args=[nt01.pk])))
    assert elevation.find("data-position", "FPP28-01")
    change = last_change()
    assert (change.action, change.subject) == ("add_panel", "DC01-P03-NT01-FPP28")

    count = Panel.objects.count()
    for u, reason, message in (
        ("30", "Try", "U30 already has a panel (FPP30)."),
        ("43", "Try", "U43 is outside this 42U rack."),
        ("27", "", "Give a reason for the change."),
    ):
        refused = admin.post(url, {**data, "u": u, "reason": reason})
        assert refused.status_code == 400
        assert message in errors_of(refused)
    assert Panel.objects.count() == count


# ---------------------------------------------------------------- QA-08 move a panel


def test_s14_qa08_move_panel(admin):
    fpp30 = panel("DC01-P03-NT01-FPP30")
    l0306 = Link.objects.get(number=306)
    url = reverse("catalog:panel_move", args=[fpp30.pk])
    refused = admin.post(url, {"u": "32", "reason": "Try"})
    assert refused.status_code == 400
    assert "U32 already has a panel (FPP32)." in errors_of(refused)

    response = admin.post(url, {"u": "28", "reason": "Make room at U30"})
    assert response.status_code == 302, text_of(response)
    fpp30.refresh_from_db()
    assert fpp30.u_position == 28 and fpp30.code == "FPP28"
    assert fpp30.positions.count() == 4
    assert Port.objects.filter(position__panel=fpp30).count() == 48
    ends = {
        TrunkPosition.objects.select_related("panel__rack__room__site").get(endpoint=e).label
        for e in (l0306.end_a_id, l0306.end_b_id)
    }
    assert "DC01-P03-NT01-FPP28-03" in ends
    assert Link.objects.get(pk=l0306.pk).number == 306
    assert 30 in set(fpp30.history.values_list("u_position", flat=True))
    change = last_change()
    assert (change.action, change.subject) == ("move_panel", "DC01-P03-NT01-FPP30 → FPP28")

    back = revert(admin, change)
    assert back.status_code == 302, text_of(back)
    fpp30.refresh_from_db()
    assert fpp30.u_position == 30
    assert position("DC01-P03-NT01-FPP30-03").live_link.number == 306


# ---------------------------------------------------------------- QA-09 templates page


def test_s14_qa09_templates_page(admin):
    shown = admin.get(reverse("catalog:admin_templates"))
    assert shown.status_code == 200
    listed = {
        i["attrs"]["data-rack-template"]: i["text"] for i in page(shown).find("data-rack-template")
    }
    assert listed["Standard network rack"].endswith("FPP42–30 · CPP09–02 · used by 8")
    assert listed["Standard IT rack"].endswith("FPP41 · CPP39 · used by 36")
    assert listed["Telecom cross-connect (as TR01)"].endswith("FPP13–10 · CPP08–02 · used by 2")
    panels = [i["text"] for i in page(shown).find("data-panel-template")]
    assert any(t.endswith("48 ports") for t in panels)
    assert any(t.endswith("24 ports") for t in panels)

    editor = admin.get(reverse("catalog:admin_rack_template", args=[template("IT").pk]))
    html = editor.content.decode()
    shown = page(editor)
    assert input_value(editor, "name") == "Standard IT rack"
    assert input_value(editor, "height") == "42"
    assert '<option value="it" selected>' in html
    assert [i["attrs"]["data-slot"] for i in shown.find("data-slot")] == ["U41", "U39"]
    assert [i["text"] for i in shown.find("data-roles-text")] == [
        "01–02 from NT01 · 03–04 from NT02"
    ] * 2
    assert html.count('<option value="nt01" selected>') == 4
    assert html.count('<option value="nt02" selected>') == 4
    assert "+ Add panel at U…" in shown.text
    assert {"duplicate", "save"} <= set(shown.actions())
    assert shown.one("data-note")["text"] == (
        "Changing a template does not change the 36 racks already built from it."
    )


# ---------------------------------------------------------------- QA-10 rack templates


def editor_data(tpl: RackTemplate, **extra) -> dict:
    data = {"name": tpl.name, "role": tpl.role, "height": tpl.height_u, "reason": "Template edit"}
    slots = list(tpl.slots.filter(active=True).order_by("-u_position"))
    data["rows"] = len(slots)
    for i, slot in enumerate(slots):
        data[f"u_{i}"] = slot.u_position
        data[f"panel_{i}"] = slot.panel_template_id
        for n, role in enumerate(slot.roles, start=1):
            data[f"role_{i}_{n}"] = role
    data.update(extra)
    return data


def test_s14_qa10_refusals(admin):
    it = template("IT")
    url = reverse("catalog:admin_rack_template", args=[it.pk])
    copper = panel_template(Media.COPPER).pk
    before = RackTemplateSlot.objects.count()
    for extra, message in (
        ({"new_u": "43", "new_panel": copper}, "U43 is outside a 42U rack."),
        ({"u_1": "41"}, "Two panels at U41."),
        ({"name": ""}, "Give the template a name."),
    ):
        refused = admin.post(url, editor_data(it, **extra))
        assert refused.status_code == 400
        assert message in errors_of(refused)
    new = admin.post(
        reverse("catalog:admin_rack_template_new"),
        {"name": "Standard IT rack", "role": "it", "height": "42", "rows": "0", "reason": "New"},
    )
    assert new.status_code == 400
    assert "A rack template named Standard IT rack already exists." in errors_of(new)
    assert RackTemplateSlot.objects.count() == before
    assert RackTemplate.objects.count() == 3


def test_s14_qa10_edit_duplicate_new(admin):
    it = template("IT")
    url = reverse("catalog:admin_rack_template", args=[it.pk])
    copper = panel_template(Media.COPPER).pk
    saved = admin.post(url, editor_data(it, new_u="37", new_panel=copper))
    assert saved.status_code == 302, text_of(saved)
    assert sorted(it.slots.filter(active=True).values_list("u_position", flat=True)) == [37, 39, 41]
    it01 = rack("DC01-P01-IT01")
    assert it01.panels.count() == 2
    assert Port.objects.filter(position__panel__rack=it01).count() == 72
    built, _ = growth.add_rack(room("P03"), "IT10", it, plan_links=False, reason=REASON, user=me())
    assert built.panels.count() == 3
    assert TrunkPosition.objects.filter(panel__rack=built).count() == 12
    assert Port.objects.filter(position__panel__rack=built).count() == 96

    data = editor_data(it)
    data["remove_2"] = "1"  # rows top first: U41, U39, U37
    removed = admin.post(url, data)
    assert removed.status_code == 302, text_of(removed)
    slot = RackTemplateSlot.objects.get(template=it, u_position=37)
    assert slot.active is False
    assert slot.history.count() == 2
    later, _ = growth.add_rack(room("P03"), "IT11", it, plan_links=False, reason=REASON, user=me())
    assert later.panels.count() == 2

    copy = admin.post(
        reverse("catalog:admin_rack_template_duplicate", args=[it.pk]), {"reason": "Copy"}
    )
    assert copy.status_code == 302, text_of(copy)
    duplicate = RackTemplate.objects.get(name="Standard IT rack (copy)")
    assert [(s.u_position, s.panel_template_id, s.roles) for s in duplicate.slots.all()] == [
        (s.u_position, s.panel_template_id, s.roles) for s in it.slots.filter(active=True)
    ]
    assert duplicate.racks.count() == 0

    new = admin.post(
        reverse("catalog:admin_rack_template_new"),
        {"name": "Edge rack", "role": "it", "height": "42", "rows": "0", "reason": "New"},
    )
    assert new.status_code == 302, text_of(new)
    edge = RackTemplate.objects.get(name="Edge rack")
    assert (edge.role, edge.height_u, edge.slots.count()) == ("it", 42, 0)


# ---------------------------------------------------------------- QA-11 panel templates


def test_s14_qa11_panel_templates(admin):
    created = admin.post(
        reverse("catalog:admin_panel_template_new"),
        {"name": "Fiber 1U · 2 × MPO-24", "media": "fiber", "positions": "2", "reason": "New"},
    )
    assert created.status_code == 302, text_of(created)
    two = PanelTemplate.objects.get(name="Fiber 1U · 2 × MPO-24")
    assert (two.position_count, two.ports_per_position, two.trunk_type) == (2, 12, "MPO-24")
    small = growth.save_rack_template(
        None,
        name="Small IT rack",
        role="it",
        height=42,
        rows=[growth.SlotRow(41, two, UPLINKS)],
        reason=REASON,
        user=me(),
    )
    assert small.slots.get().roles == ["nt01", "nt01"]
    built, _ = growth.add_rack(
        room("P03"), "IT10", small, plan_links=False, reason=REASON, user=me()
    )
    assert built.panels.get().positions.count() == 2

    fiber = panel_template(Media.FIBER)
    url = reverse("catalog:admin_panel_template", args=[fiber.pk])
    renamed = admin.post(
        url, {"name": "Fiber 1U renamed", "media": "fiber", "positions": "4", "reason": "Rename"}
    )
    assert renamed.status_code == 302, text_of(renamed)
    fiber.refresh_from_db()
    assert fiber.name == "Fiber 1U renamed"
    refused = admin.post(
        url, {"name": "Fiber 1U renamed", "media": "copper", "positions": "4", "reason": "Try"}
    )
    assert refused.status_code == 400
    assert (
        "Fiber 1U renamed is used by rack templates; make a new panel template to change media "
        "or positions." in errors_of(refused)
    )
    fiber.refresh_from_db()
    assert (fiber.media, fiber.position_count) == ("fiber", 4)
    assert panel("DC01-P01-NT01-FPP42").position_count == 4


# ---------------------------------------------------------------- QA-12 mark installed


def test_s14_qa12_mark_one_link(admin):
    number = next_number()
    with change_reason(REASON, user=me()):
        catalog.add_link(
            position("DC01-P01-NT01-FPP30-04"),
            position("DC01-P02-NT01-FPP30-04"),
            status=Link.Status.PLANNED,
        )
    link_id = f"L{number:04d}"
    assert "mark-installed" in page(admin.get(f"/links/{link_id}/")).actions()
    response = admin.post(
        reverse("catalog:link_install", args=[link_id]),
        {"install_date": "2026-11-28", "reason": "Installed by the contractor"},
    )
    assert response.status_code == 302, text_of(response)
    made = Link.objects.get(number=number)
    assert made.status == Link.Status.ACTIVE
    assert made.install_date.isoformat() == "2026-11-28"
    assert f"{link_id} marked installed." in text_of(admin.get(response["Location"]))
    change = last_change()
    assert (change.action, change.subject) == ("mark_installed", link_id)

    before = Link.objects.get(number=1)
    assert admin.get(reverse("catalog:link_install", args=["L0001"])).status_code == 404
    assert (
        admin.post(reverse("catalog:link_install", args=["L0001"]), {"reason": "x"}).status_code
        == 404
    )
    assert Link.objects.get(number=1).status == before.status


def test_s14_qa12_mark_a_rack(admin):
    growth.add_pod(room("P01").site, "P05", plan_links=True, reason=REASON, user=me())
    it01 = rack("DC01-P05-IT01")
    elevation = page(admin.get(reverse("catalog:rack", args=[it01.pk])))
    button = elevation.one("data-action", "mark-installed")
    assert button["text"] == "Mark planned links installed (8)"
    url = reverse("catalog:rack_install", args=[it01.pk])
    review = page(admin.get(url))
    assert len(review.find("data-planned-link")) == 8
    response = admin.post(url, {"install_date": "", "reason": "IT01 cabled"})
    assert response.status_code == 302, text_of(response)
    links = list(growth.planned_links_of(it01))
    assert links == []
    change = last_change()
    assert (change.action, change.subject) == ("mark_installed", "8 links")
    assert change.links.count() == 8
    assert set(change.links.values_list("status", flat=True)) == {"active"}

    back = revert(admin, change)
    assert back.status_code == 302, text_of(back)
    assert set(change.links.values_list("status", flat=True)) == {"planned"}


# ---------------------------------------------------------------- QA-13 change log


def test_s14_qa13_change_log_and_revert(admin):
    p03 = room("P03")
    nt01 = rack("DC01-P03-NT01")
    made = {}
    growth.add_rack(p03, "IT10", template("IT"), plan_links=False, reason=REASON, user=me())
    made["add_rack"] = last_change()
    growth.add_panel(nt01, 28, panel_template(Media.FIBER), IT4, reason=REASON, user=me())
    made["add_panel"] = last_change()
    growth.move_panel(panel("DC01-P03-NT01-FPP28"), 27, reason=REASON, user=me())
    made["move_panel"] = last_change()
    it = template("IT")
    growth.save_rack_template(
        it,
        name="Standard IT rack v2",
        role="it",
        height=42,
        rows=[growth.SlotRow(s.u_position, s.panel_template, s.roles) for s in it.slots.all()],
        reason=REASON,
        user=me(),
    )
    made["edit_template"] = last_change()
    growth.save_rack_template(
        None, name="Edge rack", role="it", height=42, rows=[], reason=REASON, user=me()
    )
    new_template = last_change()
    with change_reason(REASON, user=me()):
        planned = catalog.add_link(
            position("DC01-P01-NT01-FPP30-04"),
            position("DC01-P02-NT01-FPP30-04"),
            status=Link.Status.PLANNED,
        )
    growth.mark_installed([planned], install_date=None, reason=REASON, user=me())
    made["mark_installed"] = last_change()
    growth.add_pod(p03.site, "P05", plan_links=False, reason=REASON, user=me())
    made["add_pod"] = last_change()

    subjects = {
        "add_rack": ("Add rack", "DC01-P03-IT10"),
        "add_pod": ("Add pod", "DC01-P05"),
        "add_panel": ("Add panel", "DC01-P03-NT01-FPP28"),
        "move_panel": ("Move panel", "DC01-P03-NT01-FPP28 → FPP27"),
        "edit_template": ("Edit template", "Standard IT rack v2"),
        "mark_installed": ("Mark installed", planned.link_id),
    }
    for action, (name, subject) in subjects.items():
        change = made[action]
        assert (change.action, change.subject) == (action, subject)
        log = page(admin.get(reverse("catalog:history"), {"action": action, "period": "all"}))
        rows = log.find("data-action-name", action)
        mine = [r for r in rows if r["attrs"]["data-change"] == str(change.pk)]
        assert len(mine) == 1, action
        assert name in mine[0]["text"] and subject in mine[0]["text"]

    for action in ("add_rack", "add_pod", "add_panel"):
        refused = revert(admin, made[action])
        assert refused.status_code == 400
        assert (
            f"Change #{made[action].pk} created racks, panels or positions, which are never "
            "removed, so it can't be reverted." in errors_of(refused)
        )
    refused = revert(admin, new_template)
    assert refused.status_code == 400
    assert (
        f"Change #{new_template.pk} created a template, which is never removed, so it can't be "
        "reverted." in errors_of(refused)
    )
    renamed = revert(admin, made["edit_template"])
    assert renamed.status_code == 302, text_of(renamed)
    assert template("IT").name == "Standard IT rack"


# ---------------------------------------------------------------- QA-14 ways in


def test_s14_qa14_ways_in(admin, viewer_client):
    p03 = room("P03")
    nt01 = rack("DC01-P03-NT01")
    site = admin.get(reverse("catalog:site", args=["DC01"]))
    assert page(site).actions()["add-pod"] == ["/grow/pod/"]
    pod = admin.get(reverse("catalog:room", args=[p03.pk]))
    assert page(pod).actions()["add-rack"] == [f"/grow/?room={p03.pk}"]
    elevation = page(admin.get(reverse("catalog:rack", args=[nt01.pk])))
    assert elevation.actions()["add-panel"] == [f"/racks/{nt01.pk}/panels/new/"]
    assert len(elevation.actions()["move-panel"]) == 13
    assert "mark-installed" not in elevation.actions()
    with change_reason(REASON, user=me()):
        planned = catalog.add_link(
            position("DC01-P01-NT01-FPP30-04"),
            position("DC01-P02-NT01-FPP30-04"),
            status=Link.Status.PLANNED,
        )
    assert page(admin.get(f"/links/{planned.link_id}/")).actions()["mark-installed"] == [
        f"/links/{planned.link_id}/install/"
    ]
    assert "mark-installed" not in page(admin.get("/links/L0001/")).actions()

    for url, current in (
        (reverse("accounts:users"), "users"),
        (reverse("catalog:admin_grow"), "grow"),
        (reverse("catalog:admin_templates"), "templates"),
    ):
        shown = page(admin.get(url))
        tabs = [i["attrs"]["data-tab"] for i in shown.find("data-tab") if i["parents"]]
        assert {"users", "grow", "templates"} <= set(tabs)
        here = [
            i["attrs"]["data-tab"]
            for i in shown.find("data-tab")
            if i["attrs"].get("aria-current") == "page"
        ]
        assert here == [current], url
        nav = [
            i["text"]
            for i in shown.items
            if i["tag"] == "a"
            and i["attrs"].get("aria-current") == "page"
            and "nav-link" in i["attrs"].get("class", "")
        ]
        assert nav == ["Admin"], url

    hidden = {"add-pod", "add-rack", "add-panel", "move-panel", "mark-installed"}
    for url in (
        reverse("catalog:site", args=["DC01"]),
        reverse("catalog:room", args=[p03.pk]),
        reverse("catalog:rack", args=[nt01.pk]),
        f"/links/{planned.link_id}/",
    ):
        response = viewer_client.get(url)
        assert response.status_code == 200
        assert not hidden & set(page(response).actions()), url
        assert "data-admin-tabs" not in response.content.decode()


# ---------------------------------------------------------------- QA-15 viewers


def test_s14_qa15_viewers_change_nothing(loaded, viewer_client):
    nt01 = rack("DC01-P03-NT01")
    fpp30 = panel("DC01-P03-NT01-FPP30")
    it = template("IT")
    fiber = panel_template(Media.FIBER)
    urls = [
        reverse("catalog:admin_grow"),
        reverse("catalog:admin_grow_preview"),
        reverse("catalog:admin_grow_pod"),
        reverse("catalog:panel_add", args=[nt01.pk]),
        reverse("catalog:panel_move", args=[fpp30.pk]),
        reverse("catalog:admin_templates"),
        reverse("catalog:admin_rack_template", args=[it.pk]),
        reverse("catalog:admin_rack_template_new"),
        reverse("catalog:admin_rack_template_duplicate", args=[it.pk]),
        reverse("catalog:admin_panel_template", args=[fiber.pk]),
        reverse("catalog:admin_panel_template_new"),
        reverse("catalog:link_install", args=["L0001"]),
        reverse("catalog:rack_install", args=[nt01.pk]),
    ]
    data = {
        "room": room("P03").pk, "code": "IT10", "template": it.pk, "u": "28", "reason": "Viewer",
        "name": "Hack", "role": "it", "height": "42", "rows": "0", "media": "fiber",
        "positions": "4", "links": "1",
    }  # fmt: skip
    changes = Change.objects.count()
    slots = list(RackTemplateSlot.objects.values_list("pk", "u_position", "active", "roles"))
    names = list(RackTemplate.objects.values_list("name", flat=True))
    for url in urls:
        assert viewer_client.get(url).status_code == 403, url
        assert viewer_client.post(url, data).status_code == 403, url
    assert Rack.objects.count() == 46
    assert Panel.objects.count() == 192
    assert Change.objects.count() == changes
    assert (
        list(RackTemplateSlot.objects.values_list("pk", "u_position", "active", "roles")) == slots
    )
    assert list(RackTemplate.objects.values_list("name", flat=True)) == names
    assert PanelTemplate.objects.get(pk=fiber.pk).name == fiber.name
    assert Link.objects.get(number=1).status == Link.Status.ACTIVE


# ---------------------------------------------------------------- QA-16 speed


def timed(fn):
    with CaptureQueriesContext(connection) as queries:
        start = time.perf_counter()
        result = fn()
        seconds = time.perf_counter() - start
    return result, seconds, len(queries)


def test_s14_qa16_speed(admin):
    p03 = room("P03")
    it = template("IT")
    admin.get(reverse("catalog:admin_templates"))  # warm up templates and the session
    pages = {
        "grow": lambda: admin.get(reverse("catalog:admin_grow"), {"room": p03.pk}),
        "preview": lambda: admin.get(
            reverse("catalog:admin_grow_preview"),
            {"room": p03.pk, "template": it.pk, "code": "IT10", "links": "1"},
        ),
        "pod": lambda: admin.get(reverse("catalog:admin_grow_pod")),
        "templates": lambda: admin.get(reverse("catalog:admin_templates")),
        "editor": lambda: admin.get(reverse("catalog:admin_rack_template", args=[it.pk])),
    }
    for name, fn in pages.items():
        response, seconds, queries = timed(fn)
        assert response.status_code == 200, name
        assert queries <= 30, (name, queries)
        assert seconds < 1, (name, seconds)

    _, seconds, _ = timed(
        lambda: growth.add_rack(p03, "IT10", it, plan_links=False, reason=REASON, user=me())
    )
    assert seconds < 2, ("add rack", seconds)
    _, seconds, _ = timed(
        lambda: growth.add_pod(p03.site, "P05", plan_links=True, reason=REASON, user=me())
    )
    assert seconds < 10, ("add pod", seconds)
    it01 = rack("DC01-P05-IT01")
    planned = list(growth.planned_links_of(it01))
    assert len(planned) == 8
    _, seconds, _ = timed(
        lambda: growth.mark_installed(planned, install_date=None, reason=REASON, user=me())
    )
    assert seconds < 2, ("mark installed", seconds)


# ---------------------------------------------------------------- QA-19 seeded templates (v2, v3)

SEEDED = "Standard templates from the PRD, seeded in S02; recorded in history by migration 0010"


def test_s14_qa19_seeded_templates_in_history(admin):
    change = Change.objects.get(action="edit_template", subject="Standard templates")
    assert change.reason == SEEDED
    assert change.user is None
    counts = {}
    for name in ("RackTemplate", "RackTemplateSlot", "PanelTemplate"):
        historical = django_apps.get_model("catalog", f"Historical{name}")
        rows = historical.objects.filter(history_change=change.pk)
        assert set(rows.values_list("history_type", flat=True)) == {"+"}
        counts[name] = rows.count()
    assert counts == {"RackTemplate": 3, "RackTemplateSlot": 23, "PanelTemplate": 2}
    by_template = dict(
        django_apps.get_model("catalog", "HistoricalRackTemplateSlot")
        .objects.filter(history_change=change.pk)
        .order_by()
        .values_list("template_id")
        .annotate(n=Count("history_id"))
    )
    assert sorted(by_template.values()) == [2, 8, 13]
    u41 = (
        django_apps.get_model("catalog", "HistoricalRackTemplateSlot")
        .objects.filter(history_change=change.pk, template_id=template("IT").pk, u_position=41)
        .get()
    )
    assert u41.roles == UPLINKS

    refused = revert(admin, change)
    assert refused.status_code == 400
    assert (
        f"Change #{change.pk} created a template, which is never removed, so it can't be "
        "reverted." in errors_of(refused)
    )

    log = admin.get(reverse("catalog:history"), {"action": "edit_template", "period": "all"})
    assert log.status_code == 200
    row = page(log).one("data-change", str(change.pk))
    assert "System" in row["text"]
    drawer = admin.get(reverse("catalog:history"), {"change": change.pk, "period": "all"})
    assert drawer.status_code == 200
    assert "System" in text_of(drawer)
    review = admin.get(reverse("catalog:history_revert", args=[change.pk]))
    assert review.status_code == 200
    assert "System" in text_of(review)
    site = admin.get(reverse("catalog:site", args=["DC01"]))
    assert site.status_code == 200
    recent = page(site).find("data-change", str(change.pk))
    assert all("System" in r["text"] for r in recent)
