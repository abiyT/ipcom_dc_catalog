"""S11 · Connectivity editing: automated QA points S11-QA-01 to S11-QA-12.

Run one point with `pytest -k s11_qa03`. Every test uses loaded DC01 (built and imported once per
run, S07 amendment v2); changes made inside a test are rolled back after it.

Link numbers: the plan's expected values name the first new link L0378. PostgreSQL sequences
are not rolled back with a test, so a test that runs after another one that created a link gets
a later number. Each test therefore reads the next number from `catalog_link_number_seq`
before acting and expects that one; on a fresh run the first one is L0378.

Pages are read through data-* attributes: picker rows data-spare-option, review rows
data-review-old / data-review-new, admin buttons data-action, elevation cards data-position and
data-far, ports data-port and data-status.
"""

from __future__ import annotations

import datetime
import time
from decimal import Decimal
from html.parser import HTMLParser

import pytest
from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.catalog import editing, rules, utilisation
from apps.catalog import services as catalog
from apps.catalog.history import MissingChangeReason, change_reason
from apps.catalog.models import Link, Media, Port, PortOverride, Site

pytestmark = pytest.mark.django_db

IT07_END = "DC01-P03-IT07-FPP41-01"
NT01_END = "DC01-P03-NT01-FPP36-01"
NEW_FAR = "DC01-P03-NT01-FPP30-04"
SPARE_FIBER_FIRST = "DC01-P01-NT01-FPP30-04"
SPARE_FIBER_LAST = "DC01-TR02-CR01-FPP13-04"
P07 = "DC01-P03-IT07-FPP41-01-P07"


def squash(text: str) -> str:
    return " ".join(text.split())


class Page(HTMLParser):
    """Elements with a data-* attribute or an href, with their text, and the page text."""

    VOID = {"br", "img", "input", "link", "meta", "hr", "source", "path", "rect"}

    def __init__(self, html: str):
        super().__init__()
        self.items: list[dict] = []
        self._open: list[tuple[str, dict | None]] = []
        self._text: list[str] = []
        self.feed(html)
        self.text = squash(" ".join(self._text))
        for item in self.items:
            item["text"] = squash(" ".join(item["text"]))

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        item = None
        if any(k.startswith("data-") for k in a) or "href" in a or tag in ("input", "h1"):
            parents = [i for _, i in self._open if i is not None]
            item = {"tag": tag, "attrs": a, "text": [], "parents": parents}
            self.items.append(item)
        if tag not in self.VOID:
            self._open.append((tag, item))

    def handle_endtag(self, tag):
        while self._open:
            name, _ = self._open.pop()
            if name == tag:
                break

    def handle_data(self, data):
        self._text.append(data)
        for _, item in self._open:
            if item is not None:
                item["text"].append(data)

    def find(self, attr: str, value: str | None = None) -> list[dict]:
        return [
            i
            for i in self.items
            if attr in i["attrs"] and (value is None or i["attrs"][attr] == value)
        ]

    def one(self, attr: str, value: str | None = None) -> dict:
        found = self.find(attr, value)
        assert len(found) == 1, (attr, value, len(found))
        return found[0]

    @property
    def h1(self) -> str:
        return next(i["text"] for i in self.items if i["tag"] == "h1")

    def actions(self) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for item in self.find("data-action"):
            result.setdefault(item["attrs"]["data-action"], []).append(
                item["attrs"].get("href", "")
            )
        return result


def page(response) -> Page:
    return Page(response.content.decode())


def next_link_id() -> str:
    with connection.cursor() as cursor:
        cursor.execute("SELECT last_value, is_called FROM catalog_link_number_seq")
        last, called = cursor.fetchone()
    number = last + 1 if called else last
    assert number >= 378
    return f"L{number:04d}"


def link(link_id: str) -> Link:
    return Link.objects.get(number=int(link_id[1:]))


def position(label: str):
    return editing.find_position(label)


def live_on(label: str) -> Link | None:
    return rules.live_link_on(position(label))


def fiber_use() -> tuple[int, int]:
    report = utilisation.report(Site.objects.get(code=settings.CATALOG_SITE))
    return report.total.fiber.used, report.total.fiber.total


def spare_labels() -> list[str]:
    report = utilisation.report(Site.objects.get(code=settings.CATALOG_SITE))
    return [s.label for s in report.spare]


def rack_page(client, label: str) -> Page:
    rack = position(label).panel.rack
    response = client.get(reverse("catalog:rack", args=[rack.pk]))
    assert response.status_code == 200
    return page(response)


def card(elevation: Page, label: str) -> dict:
    short = label.split("-", 3)[3]
    cards = [i for i in elevation.find("data-position", short) if i["tag"] == "li"]
    assert len(cards) == 1, label
    return cards[0]


def far_text(elevation: Page, label: str) -> str:
    """The far-end text on the elevation card for `label`, or "Spare"."""
    item = card(elevation, label)
    far = [
        i
        for i in elevation.items
        if any(parent is item for parent in i["parents"])
        and "card-far" in i["attrs"].get("class", "").split()
    ]
    if far:
        return far[0]["text"]
    return "Spare" if "Spare" in item["text"] else ""


def inside(elevation: Page, outer: dict, attr: str) -> list[dict]:
    return [i for i in elevation.find(attr) if any(parent is outer for parent in i["parents"])]


def repatch(client, *, keep=IT07_END, far=NEW_FAR, reason="Moved to spare FPP30-04", action="save"):
    return client.post(
        reverse("catalog:link_repatch", args=["L0298"]),
        {"keep": keep, "far": far, "reason": reason, "action": action},
    )


@pytest.fixture
def admin(loaded, admin_client):
    return admin_client


# ---------------------------------------------------------------- QA-01 re-patch


def test_s11_qa01_repatch_keeping_it07_end(admin, admin_user):
    old = link("L0298")
    expected = next_link_id()
    before = fiber_use()
    response = admin.post(
        reverse("catalog:link_repatch", args=["L0298"]) + f"?keep={IT07_END}",
        {"keep": IT07_END, "far": NEW_FAR, "reason": "Moved to spare FPP30-04", "action": "save"},
    )
    assert response.status_code == 302
    assert response["Location"] == f"/links/{expected}/"

    # The redirect target shows the message (the next page shown uses it up).
    shown = admin.get(response["Location"])
    assert f"Re-patched: L0298 decommissioned, {expected} created" in page(shown).text

    old.refresh_from_db()
    assert old.status == Link.Status.DECOMMISSIONED
    new = link(expected)
    assert new.status == Link.Status.ACTIVE
    assert (new.media, new.trunk_type) == (Media.FIBER, "MPO-24")
    assert {new.end_a.trunk_position.label, new.end_b.trunk_position.label} == {IT07_END, NEW_FAR}
    for name in catalog.LINK_DETAILS:
        assert getattr(new, name) == getattr(old, name), name

    nt01 = rack_page(admin, NEW_FAR)
    assert card(nt01, NEW_FAR)["attrs"]["data-far"] == IT07_END
    assert far_text(nt01, NEW_FAR) == "IT07 · FPP41-01"
    assert card(nt01, NT01_END)["attrs"]["data-far"] == ""
    assert far_text(nt01, NT01_END) == "Spare"
    it07 = rack_page(admin, IT07_END)
    assert card(it07, IT07_END)["attrs"]["data-far"] == NEW_FAR
    assert far_text(it07, IT07_END) == "NT01 · FPP30-04"

    assert fiber_use() == before
    assert before[0] == 378

    for row in (old.history.first(), new.history.first()):
        assert row.history_user == admin_user
        assert row.history_change_reason == "Moved to spare FPP30-04"
    assert old.history.first().status == Link.Status.DECOMMISSIONED


# ---------------------------------------------------------------- QA-02 refusals


def assert_untouched(count: int) -> None:
    assert link("L0298").status == Link.Status.ACTIVE
    assert Link.objects.count() == count


@pytest.mark.parametrize(
    ("far", "reason", "message"),
    [
        (
            "DC01-P03-NT01-FPP30-03",
            "x",
            "DC01-P03-NT01-FPP30-03 already has an active link (L0306).",
        ),
        (
            "DC01-P01-NT01-CPP09-01",
            "x",
            "DC01-P01-NT01-CPP09-01 is a copper position; this is a fiber link.",
        ),
        ("DC01-P03-IT07-FPP41-02", "x", "Both ends are on the same panel (DC01-P03-IT07-FPP41)."),
        ("DC01-P03-NT01-FPP99-01", "x", "No trunk position DC01-P03-NT01-FPP99-01."),
        (NEW_FAR, "", "Give a reason for the change."),
    ],
    ids=["occupied", "media", "same-panel", "unknown", "no-reason"],
)
def test_s11_qa02_repatch_refused_with_plain_message(admin, far, reason, message):
    count = Link.objects.count()
    sequence = next_link_id()
    for action in ("review", "save"):
        response = repatch(admin, far=far, reason=reason, action=action)
        assert response.status_code == 400
        errors = page(response).one("data-errors")
        assert message in errors["text"]
        assert_untouched(count)
    assert next_link_id() == sequence  # a refused save uses up no link ID


def test_s11_qa02_media_checked_before_occupied(loaded):
    copper = position("DC01-P01-NT01-CPP09-01")
    assert rules.live_link_on(copper) is not None  # occupied too
    with pytest.raises(rules.RuleError) as caught:
        rules.check_new_link(
            position(IT07_END), copper, Media.FIBER, "MPO-24", ignore=link("L0298")
        )
    assert str(caught.value) == (
        "DC01-P01-NT01-CPP09-01 is a copper position; this is a fiber link."
    )


def database_refusal(a: str, b: str, media: str = Media.FIBER) -> IntegrityError:
    """Save a link straight past the form checks and return the database's refusal."""
    with pytest.raises(IntegrityError) as caught:
        with transaction.atomic(), change_reason("Testing the database rule"):
            catalog.create_link(position(a), position(b), media=media)
    return caught.value


def test_s11_qa02_explain_names_database_rules(loaded):
    l0298 = link("L0298")
    cases = [
        (
            (SPARE_FIBER_FIRST, "DC01-P03-NT01-FPP30-03"),
            "DC01-P03-NT01-FPP30-03 already has an active link (L0306).",
        ),
        (
            (SPARE_FIBER_FIRST, "DC01-P03-NT01-CPP09-01"),
            "DC01-P03-NT01-CPP09-01 is a copper position; this is a fiber link.",
        ),
        (
            (NEW_FAR, "DC01-P03-NT01-FPP30-01"),
            "Both ends are on the same panel (DC01-P03-NT01-FPP30).",
        ),
    ]
    for (a, b), message in cases:
        exc = database_refusal(a, b)
        assert (
            rules.explain(exc, link=Link(media=Media.FIBER), a=position(a), b=position(b))
            == message
        )

    with pytest.raises(IntegrityError) as caught:
        with transaction.atomic(), change_reason("Testing the database rule"):
            catalog.add_port_override(l0298, 7, 13, reason="Core 7 damaged")
    assert rules.explain(caught.value, link=l0298, a_port=7, b_port=13) == (
        "Ports in this trunk are numbered 1 to 12."
    )
    with transaction.atomic(), change_reason("Core 7 damaged"):
        catalog.add_port_override(l0298, 7, 8, reason="Core 7 damaged")
    with pytest.raises(IntegrityError) as caught:
        with transaction.atomic(), change_reason("Again"):
            catalog.add_port_override(l0298, 7, 9, reason="Again")
    assert rules.explain(caught.value, link=l0298, a_port=7, b_port=9) == (
        "A-P07 already has an override on L0298."
    )


def test_s11_qa02_services_need_a_reason(loaded):
    with pytest.raises(MissingChangeReason):
        catalog.repatch_link(link("L0298"), position(IT07_END), position(NEW_FAR))
    assert link("L0298").status == Link.Status.ACTIVE


# ---------------------------------------------------------------- QA-03 picker


def test_s11_qa03_picker_offers_spare_fiber_only(admin):
    response = admin.get(reverse("catalog:link_repatch", args=["L0298"]), {"keep": IT07_END})
    assert response.status_code == 200
    options = [i["attrs"]["data-spare-option"] for i in page(response).find("data-spare-option")]
    assert len(options) == 14
    assert options[0] == SPARE_FIBER_FIRST and options[-1] == SPARE_FIBER_LAST
    assert len(set(options)) == 14
    for label in options:
        p = position(label)
        assert p.panel.media == Media.FIBER
        assert rules.live_link_on(p) is None
    assert "Showing spare fiber positions only" in page(response).text

    shown, total = editing.spare_positions(Media.FIBER)
    assert [o.label for o in shown] == options and total == 14


def test_s11_qa03_picker_filter(admin):
    url = reverse("catalog:link_repatch", args=["L0298"])
    p03 = page(admin.get(url, {"keep": IT07_END, "q": "P03"}))
    assert [i["attrs"]["data-spare-option"] for i in p03.find("data-spare-option")] == [
        "DC01-P03-NT01-FPP30-04",
        "DC01-P03-NT02-FPP30-04",
    ]
    tr02 = page(admin.get(url, {"keep": IT07_END, "q": "tr02"}))
    assert len(tr02.find("data-spare-option")) == 3
    assert all("TR02" in i["attrs"]["data-spare-option"] for i in tr02.find("data-spare-option"))


def test_s11_qa03_copper_picker_is_empty(admin):
    copper = Link.objects.filter(media=Media.COPPER, status=Link.Status.ACTIVE).first()
    keep = copper.end_a.trunk_position.label
    response = admin.get(reverse("catalog:link_repatch", args=[copper.link_id]), {"keep": keep})
    assert response.status_code == 200
    html = page(response)
    assert html.find("data-spare-option") == []
    assert "No spare copper positions on site" in html.text


def test_s11_qa03_kept_panel_left_out(admin):
    neighbour = live_on("DC01-P03-IT07-FPP41-02")
    with change_reason("Free a position on the kept panel"):
        catalog.decommission_link(neighbour)
    shown, total = editing.spare_positions(Media.FIBER)
    assert "DC01-P03-IT07-FPP41-02" in [o.label for o in shown]
    response = admin.get(reverse("catalog:link_repatch", args=["L0298"]), {"keep": IT07_END})
    options = [i["attrs"]["data-spare-option"] for i in page(response).find("data-spare-option")]
    assert "DC01-P03-IT07-FPP41-02" not in options
    # The neighbour's far end becomes spare and is offered; FPP41-02 on the kept panel is not.
    assert len(options) == total - 1 == 15


# ---------------------------------------------------------------- QA-04 form steps and review


def test_s11_qa04_step_one_chooses_the_end_that_stays(admin):
    response = admin.get(reverse("catalog:link_repatch", args=["L0298"]))
    assert response.status_code == 200
    html = page(response)
    assert html.h1 == "Re-patch link L0298"
    assert [i["attrs"]["data-keep"] for i in html.find("data-keep")] == [NT01_END, IT07_END]
    assert html.one("data-action", "cancel")["attrs"]["href"] == "/links/L0298/"
    assert "Administrators only · every change asks for a reason" in html.text


def test_s11_qa04_review_says_what_happens_and_saves_nothing(admin):
    count = Link.objects.count()
    response = repatch(admin, action="review")
    assert response.status_code == 200
    html = page(response)
    old = html.one("data-review-old")["text"]
    new = html.one("data-review-new")["text"]
    assert "Old" in old and "P03-IT07-FPP41-01 ↔ P03-NT01-FPP36-01" in old
    assert "Decommissioned. FPP36-01 becomes spare." in old
    assert "New" in new and "P03-IT07-FPP41-01 ↔ P03-NT01-FPP30-04" in new
    assert "New link ID. Labels update on both racks." in new
    assert html.one("data-action", "save")["text"] == "Save re-patch"
    chosen = [i for i in html.find("data-spare-option", NEW_FAR)]
    assert chosen, "the chosen far end stays picked"
    assert_untouched(count)


def test_s11_qa04_decommissioned_link_cannot_be_repatched(admin):
    with change_reason("Retired"):
        catalog.decommission_link(link("L0298"))
    assert admin.get(reverse("catalog:link_repatch", args=["L0298"])).status_code == 404
    assert repatch(admin).status_code == 404


# ---------------------------------------------------------------- QA-05 keep end A


def test_s11_qa05_repatch_keeping_end_a(admin):
    old = link("L0298")
    assert old.end_a.trunk_position.label == NT01_END
    with change_reason("Core 7 damaged"):
        catalog.add_port_override(old, 7, 8, reason="Core 7 damaged")
    expected = next_link_id()
    response = repatch(admin, keep=NT01_END, far="DC01-P04-NT01-FPP30-04", reason="Move to P04")
    assert response.status_code == 302 and response["Location"] == f"/links/{expected}/"
    new = link(expected)
    assert new.end_a.trunk_position.label == NT01_END
    assert new.end_b.trunk_position.label == "DC01-P04-NT01-FPP30-04"
    assert live_on(IT07_END) is None
    assert not PortOverride.objects.filter(link=new).exists()
    assert PortOverride.objects.filter(link=old, a_port=7, b_port=8).exists()


# ---------------------------------------------------------------- QA-06 add a link


def test_s11_qa06_add_link(admin):
    expected = next_link_id()
    a, b = SPARE_FIBER_FIRST, "DC01-P02-NT01-FPP30-04"
    form = admin.get(reverse("catalog:link_add"), {"a": a})
    assert form.status_code == 200
    assert b in [i["attrs"]["data-spare-option"] for i in page(form).find("data-spare-option")]
    response = admin.post(
        reverse("catalog:link_add"),
        {"a": a, "b": b, "status": "planned", "cable_id": "C-NEW-1", "reason": "New uplink"},
    )
    assert response.status_code == 302 and response["Location"] == f"/links/{expected}/"
    new = link(expected)
    assert (new.media, new.trunk_type, new.status, new.cable_id) == (
        Media.FIBER,
        "MPO-24",
        Link.Status.PLANNED,
        "C-NEW-1",
    )
    assert {new.end_a.trunk_position.label, new.end_b.trunk_position.label} == {a, b}
    assert new.history.first().history_change_reason == "New uplink"
    assert fiber_use() == (380, 392)


@pytest.mark.parametrize(
    ("a", "b", "reason", "message"),
    [
        (
            "DC01-P01-NT01-FPP30-03",
            "DC01-P02-NT01-FPP30-04",
            "x",
            "DC01-P01-NT01-FPP30-03 already has an active link (L0027).",
        ),
        (
            SPARE_FIBER_FIRST,
            SPARE_FIBER_FIRST,
            "x",
            "Both ends are the same position (DC01-P01-NT01-FPP30-04).",
        ),
        (SPARE_FIBER_FIRST, "DC01-P02-NT01-FPP30-04", "", "Give a reason for the change."),
    ],
    ids=["a-used", "same-position", "no-reason"],
)
def test_s11_qa06_add_link_refused(admin, a, b, reason, message):
    count = Link.objects.count()
    response = admin.post(
        reverse("catalog:link_add"), {"a": a, "b": b, "status": "active", "reason": reason}
    )
    assert response.status_code == 400
    assert message in page(response).one("data-errors")["text"]
    assert Link.objects.count() == count


# ---------------------------------------------------------------- QA-07 decommission


def test_s11_qa07_decommission(admin, admin_user):
    spare_before = spare_labels()
    assert len(spare_before) == 14
    url = reverse("catalog:link_decommission", args=["L0298"])
    refused = admin.post(url, {"reason": ""})
    assert refused.status_code == 400
    assert "Give a reason for the change." in page(refused).one("data-errors")["text"]
    assert link("L0298").status == Link.Status.ACTIVE

    response = admin.post(url, {"reason": "Cable removed"})
    assert response.status_code == 302 and response["Location"] == "/links/L0298/"
    l0298 = link("L0298")
    assert l0298.status == Link.Status.DECOMMISSIONED
    row = l0298.history.first()
    assert (row.history_change_reason, row.history_user) == ("Cable removed", admin_user)

    assert far_text(rack_page(admin, NT01_END), NT01_END) == "Spare"
    assert far_text(rack_page(admin, IT07_END), IT07_END) == "Spare"
    spare_after = spare_labels()
    assert len(spare_after) == 16 and {NT01_END, IT07_END} <= set(spare_after)

    shown = page(admin.get("/links/L0298/"))
    assert "Decommissioned" in shown.text
    assert not EDIT_ACTIONS & set(shown.actions())
    assert admin.post(url, {"reason": "Again"}).status_code == 404


# ---------------------------------------------------------------- QA-08 trunk details


def test_s11_qa08_edit_trunk_details(admin):
    url = reverse("catalog:link_details", args=["L0298"])
    assert admin.get(url).status_code == 200
    response = admin.post(
        url,
        {
            "cable_id": "C-0298",
            "length_m": "12.5",
            "polarity": "Method B",
            "install_date": "2026-11-20",
            "note": "Re-terminated",
            "reason": "Audit",
        },
    )
    assert response.status_code == 302
    l0298 = link("L0298")
    assert (l0298.cable_id, l0298.length_m, l0298.polarity) == (
        "C-0298",
        Decimal("12.5"),
        "Method B",
    )
    assert (l0298.install_date, l0298.note) == (datetime.date(2026, 11, 20), "Re-terminated")
    assert l0298.history.first().history_change_reason == "Audit"
    text = page(admin.get("/links/L0298/")).text
    for value in ("C-0298", "12.5 m", "Method B", "Re-terminated"):
        assert value in text


@pytest.mark.parametrize(
    "change",
    [
        {"length_m": "0"},
        {"length_m": "abc"},
        {"install_date": "tomorrow"},
        {"reason": ""},
    ],
    ids=["length-0", "length-abc", "future-date", "no-reason"],
)
def test_s11_qa08_details_refused(admin, change):
    before = link("L0298")
    data = {"cable_id": "C-0298", "length_m": "12.5", "reason": "Audit"}
    if change.get("install_date") == "tomorrow":
        change = {"install_date": (timezone.localdate() + datetime.timedelta(days=1)).isoformat()}
    data.update(change)
    response = admin.post(reverse("catalog:link_details", args=["L0298"]), data)
    assert response.status_code == 400
    assert page(response).find("data-errors")
    after = link("L0298")
    for name in catalog.LINK_DETAILS:
        assert getattr(after, name) == getattr(before, name)


def test_s11_qa08_decommissioned_details_404(admin):
    with change_reason("Retired"):
        catalog.decommission_link(link("L0298"))
    assert admin.get(reverse("catalog:link_details", args=["L0298"])).status_code == 404


# ---------------------------------------------------------------- QA-09 port status


def port_p07() -> Port:
    return editing.port_or_404(P07)


def test_s11_qa09_set_port_faulty_and_back(admin):
    url = reverse("catalog:port_status", args=[P07])
    assert admin.get(url).status_code == 200
    response = admin.post(
        url, {"condition": "faulty", "note": "Dirty connector", "reason": "Inspection"}
    )
    assert response.status_code == 302
    panel_id = port_p07().position.panel_id
    assert response["Location"].startswith(f"/panels/{panel_id}/")
    port = port_p07()
    assert (port.condition, port.note) == ("faulty", "Dirty connector")
    assert port.history.first().history_change_reason == "Inspection"

    panel = page(admin.get(reverse("catalog:panel", args=[panel_id])))
    cell = [i for i in panel.find("data-port", "FPP41-01-P07") if i["tag"] == "a"][0]
    assert cell["attrs"]["data-status"] == "faulty" and "×" in cell["text"]
    rack_id = port.position.panel.rack_id
    phone = page(admin.get(f"/r/{rack_id}/FPP41-01/"))
    pcell = phone.one("data-port", "FPP41-01-P07")
    assert pcell["attrs"]["data-status"] == "faulty" and "faulty" in pcell["text"]

    cleaned = admin.post(url, {"condition": "ok", "note": "", "reason": "Cleaned"})
    assert cleaned.status_code == 302
    assert port_p07().condition == Port.Condition.OK
    panel = page(admin.get(reverse("catalog:panel", args=[panel_id])))
    cell = [i for i in panel.find("data-port", "FPP41-01-P07") if i["tag"] == "a"][0]
    assert cell["attrs"]["data-status"] == "in_use"


def test_s11_qa09_phone_form(admin):
    url = reverse("catalog:port_status", args=[P07])
    rack_id = port_p07().position.panel.rack_id
    form = admin.get(url, {"from": "phone"})
    assert form.status_code == 200
    html = form.content.decode()
    assert "page-phone" in html and "edit-touch" in html and "css/phone.css" in html
    response = admin.post(
        url, {"from": "phone", "condition": "faulty", "note": "Dirty", "reason": "Inspection"}
    )
    assert response.status_code == 302
    assert response["Location"] == f"/r/{rack_id}/FPP41-01/"


def test_s11_qa09_errors(admin):
    unknown = reverse("catalog:port_status", args=["DC01-P03-IT07-FPP41-01-P99"])
    assert admin.get(unknown).status_code == 404
    assert admin.get(reverse("catalog:port_status", args=["NOT-A-PORT"])).status_code == 404
    response = admin.post(
        reverse("catalog:port_status", args=[P07]), {"condition": "faulty", "reason": ""}
    )
    assert response.status_code == 400
    assert "Give a reason for the change." in page(response).one("data-errors")["text"]
    assert port_p07().condition == Port.Condition.OK


# ---------------------------------------------------------------- QA-10 port override


def test_s11_qa10_override(admin):
    url = reverse("catalog:link_override", args=["L0298"])
    assert admin.get(url).status_code == 200
    response = admin.post(url, {"a_port": "7", "b_port": "8", "reason": "Core 7 damaged"})
    assert response.status_code == 302
    rows = page(admin.get("/links/L0298/")).find("data-a-port", "P07")
    assert rows and rows[0]["attrs"]["data-b-port"] == "P08"
    assert "Overridden: Core 7 damaged" in rows[0]["text"]
    it07_p08 = editing.port_or_404("DC01-P03-IT07-FPP41-01-P08")
    far = catalog.far_end_port(it07_p08)
    assert far.label == "DC01-P03-NT01-FPP36-01-P07"

    for data, message in [
        ({"a_port": "1", "b_port": "13"}, "Ports in this trunk are numbered 1 to 12."),
        ({"a_port": "7", "b_port": "9"}, "A-P07 already has an override on L0298."),
        ({"a_port": "3", "b_port": "4", "reason": ""}, "Give a reason for the change."),
    ]:
        data = {"reason": "Again", **data}
        refused = admin.post(url, data)
        assert refused.status_code == 400
        assert message in page(refused).one("data-errors")["text"]
    assert PortOverride.objects.filter(link=link("L0298")).count() == 1


# ---------------------------------------------------------------- QA-11 ways in; viewers


def test_s11_qa11_admin_sees_the_ways_in(admin):
    actions = page(admin.get("/links/L0298/")).actions()
    assert actions["repatch"] == ["/links/L0298/repatch/"]
    assert actions["decommission"] == ["/links/L0298/decommission/"]
    assert actions["details"] == ["/links/L0298/details/"]
    assert actions["override"] == ["/links/L0298/override/"]

    it07 = rack_page(admin, IT07_END)
    edit = inside(it07, card(it07, IT07_END), "data-action")
    assert [i["attrs"]["href"] for i in edit] == [f"/links/L0298/repatch/?keep={IT07_END}"]
    assert edit[0]["text"] == "Edit link"
    nt01 = rack_page(admin, NEW_FAR)
    add = inside(nt01, card(nt01, NEW_FAR), "data-action")
    assert [i["attrs"]["href"] for i in add] == [f"/links/new/?a={NEW_FAR}"]
    assert add[0]["text"] == "Add link"

    port = port_p07()
    panel_url = reverse("catalog:panel", args=[port.position.panel_id])
    detail = page(admin.get(panel_url, {"port": "FPP41-01-P07"})).actions()
    assert f"/ports/{P07}/status/" in detail["port-status"]
    phone = page(admin.get(f"/r/{port.position.panel.rack_id}/FPP41-01/")).actions()
    assert f"/ports/{P07}/status/?from=phone" in phone["port-status"]
    assert phone["edit-link"] == [f"/links/L0298/repatch/?keep={IT07_END}"]


EDIT_ACTIONS = {"repatch", "decommission", "details", "override", "edit-link", "add-link"}
EDIT_ACTIONS |= {"port-status"}

EDIT_URLS = [
    f"/links/L0298/repatch/?keep={IT07_END}",
    f"/links/new/?a={NEW_FAR}",
    "/links/L0298/decommission/",
    "/links/L0298/details/",
    "/links/L0298/override/",
    f"/ports/{P07}/status/",
]


def test_s11_qa11_viewer_sees_no_buttons_and_is_refused(loaded, viewer_client):
    port = port_p07()
    pages = [
        "/links/L0298/",
        reverse("catalog:rack", args=[port.position.panel.rack_id]),
        reverse("catalog:rack", args=[position(NEW_FAR).panel.rack_id]),
        reverse("catalog:panel", args=[port.position.panel_id]) + "?port=FPP41-01-P07",
        f"/r/{port.position.panel.rack_id}/FPP41-01/",
    ]
    for url in pages:
        response = viewer_client.get(url)
        assert response.status_code == 200, url
        assert not EDIT_ACTIONS & set(page(response).actions()), url

    before = link("L0298")
    data = {
        "keep": IT07_END, "far": NEW_FAR, "a": NEW_FAR, "b": SPARE_FIBER_FIRST,
        "status": "active", "action": "save", "reason": "Viewer try", "cable_id": "HACK",
        "a_port": "7", "b_port": "8", "condition": "faulty", "note": "HACK",
    }  # fmt: skip
    count = Link.objects.count()
    for url in EDIT_URLS:
        assert viewer_client.get(url).status_code == 403, url
        assert viewer_client.post(url, data).status_code == 403, url
    after = link("L0298")
    assert after.status == Link.Status.ACTIVE
    for name in catalog.LINK_DETAILS:
        assert getattr(after, name) == getattr(before, name)
    assert Link.objects.count() == count
    assert not PortOverride.objects.filter(link=after).exists()
    assert (port_p07().condition, port_p07().note) == (port.condition, port.note)


# ---------------------------------------------------------------- QA-12 speed


def timed(fn):
    with CaptureQueriesContext(connection) as queries:
        start = time.perf_counter()
        response = fn()
        seconds = time.perf_counter() - start
    return response, len(queries), seconds


def test_s11_qa12_speed(admin):
    client = admin
    client.get("/links/L0298/")  # warm up templates and the session
    picker = page(client.get(reverse("catalog:link_add"), {"a": SPARE_FIBER_FIRST}))
    assert len(picker.find("data-spare-option")) == 13  # the 14 spare less end A's own panel
    checks = {
        "re-patch page": lambda: client.get(
            reverse("catalog:link_repatch", args=["L0298"]), {"keep": IT07_END}
        ),
        "add-link page": lambda: client.get(reverse("catalog:link_add"), {"a": NEW_FAR}),
        "port status page": lambda: client.get(reverse("catalog:port_status", args=[P07])),
        "re-patch save": lambda: repatch(client),
    }
    for name, fn in checks.items():
        response, count, seconds = timed(fn)
        assert response.status_code in (200, 302), name
        assert count <= 25, f"{name}: {count} queries"
        assert seconds < 1, f"{name}: {seconds:.2f} s"


def test_s11_qa12_client_is_a_fresh_admin(loaded, admin_user):
    """The speed check also holds for a first request on a new session."""
    client = Client()
    client.force_login(admin_user)
    response, count, seconds = timed(
        lambda: client.get(reverse("catalog:link_repatch", args=["L0298"]), {"keep": IT07_END})
    )
    assert response.status_code == 200 and count <= 25 and seconds < 1
