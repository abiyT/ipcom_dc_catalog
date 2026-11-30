"""S12 · Change history and revert: automated QA points S12-QA-01 to S12-QA-16.

Run one point with `pytest -k s12_qa05`. Every test uses loaded DC01 (built and imported once
per run); changes made inside a test are rolled back after it.

Change numbers and new link IDs come from database sequences, which are not rolled back with a
test, so tests read them as they go (the plan's L0378 is the first new link on a fresh run).
Forms post as `abiy.admin` (`admin_client`) unless stated. Pages are read through data-*
attributes: rows data-change, drawer data-object / data-field / data-before / data-after,
admin buttons data-action.
"""

from __future__ import annotations

import csv
import datetime
import io
import time
from html.parser import HTMLParser

import pytest
from django.apps import apps
from django.conf import settings
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.catalog import editing, utilisation
from apps.catalog import services as catalog
from apps.catalog.changes import HISTORY_MODELS, group_history
from apps.catalog.history import change_reason
from apps.catalog.models import Change, Link, Port, PortOverride, Site

pytestmark = pytest.mark.django_db

IT07_END = "DC01-P03-IT07-FPP41-01"
NT01_END = "DC01-P03-NT01-FPP36-01"
NEW_FAR = "DC01-P03-NT01-FPP30-04"
SPARE_P01 = "DC01-P01-NT01-FPP30-04"
SPARE_P02 = "DC01-P02-NT01-FPP30-04"
P07 = "DC01-P03-IT07-FPP41-01-P07"
REPATCH_REASON = "Moved to spare FPP30-04"


def squash(text: str) -> str:
    return " ".join(text.split())


class Page(HTMLParser):
    """Elements with a data-* attribute, an href or a heading, with text and parents."""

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
        if any(k.startswith("data-") for k in a) or "href" in a or tag in ("h1", "th", "td"):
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

    def inside(self, outer: dict, attr: str, value: str | None = None) -> list[dict]:
        return [i for i in self.find(attr, value) if any(p is outer for p in i["parents"])]

    def actions(self) -> dict[str, list[str]]:
        found: dict[str, list[str]] = {}
        for item in self.find("data-action"):
            name = item["attrs"]["data-action"]
            found.setdefault(name, []).append(item["attrs"].get("href", ""))
        return found

    def anchors(self, text: str) -> list[str]:
        return [i["attrs"]["href"] for i in self.items if i["tag"] == "a" and i["text"] == text]


def page(response) -> Page:
    assert response.status_code == 200, response.status_code
    return Page(response.content.decode())


def next_link_id() -> str:
    with connection.cursor() as cursor:
        cursor.execute("SELECT last_value, is_called FROM catalog_link_number_seq")
        last, called = cursor.fetchone()
    return f"L{(last + 1 if called else last):04d}"


def link(link_id: str) -> Link:
    return Link.objects.get(number=int(link_id[1:]))


def newest() -> Change:
    return Change.objects.order_by("-id").first()


def changes_after(mark: int) -> list[Change]:
    return list(Change.objects.filter(pk__gt=mark).order_by("id"))


def last_id() -> int:
    found = Change.objects.order_by("-id").values_list("id", flat=True).first()
    return found or 0


def fiber_use() -> tuple[int, int]:
    report = utilisation.report(Site.objects.get(code=settings.CATALOG_SITE))
    return report.total.fiber.used, len([s for s in report.spare if "-FPP" in s.label])


# ---------------------------------------------------------------- actions through the forms


def repatch(client, reason=REPATCH_REASON) -> str:
    new = next_link_id()
    response = client.post(
        reverse("catalog:link_repatch", args=["L0298"]),
        {"keep": IT07_END, "far": NEW_FAR, "reason": reason, "action": "save"},
    )
    assert response.status_code == 302, response.status_code
    return new


def add_link(client, a=SPARE_P01, b=SPARE_P02, reason="New uplink") -> str:
    new = next_link_id()
    response = client.post(
        reverse("catalog:link_add"), {"a": a, "b": b, "status": "active", "reason": reason}
    )
    assert response.status_code == 302, response.content.decode()[:500]
    return new


def details(client, link_id="L0298", reason="Audit"):
    response = client.post(
        reverse("catalog:link_details", args=[link_id]),
        {
            "cable_id": "C-0298",
            "length_m": "12.5",
            "polarity": "Method B",
            "install_date": "2026-11-20",
            "note": "Re-terminated",
            "reason": reason,
        },
    )
    assert response.status_code == 302, response.status_code


def port_status(client, condition="faulty", note="Dirty connector", reason="Inspection"):
    response = client.post(
        reverse("catalog:port_status", args=[P07]),
        {"condition": condition, "note": note, "reason": reason},
    )
    assert response.status_code == 302, response.status_code


def override(client, a_port=7, b_port=8, reason="Core 7 damaged") -> PortOverride:
    response = client.post(
        reverse("catalog:link_override", args=["L0298"]),
        {"a_port": a_port, "b_port": b_port, "reason": reason},
    )
    assert response.status_code == 302, response.status_code
    return PortOverride.objects.get(link=link("L0298"), a_port=a_port, active=True)


def end_override(client, item: PortOverride, reason="Core 7 repaired"):
    return client.post(reverse("catalog:override_end", args=["L0298", item.pk]), {"reason": reason})


def revert(client, number: int, reason="Wrong position chosen"):
    return client.post(reverse("catalog:history_revert", args=[number]), {"reason": reason})


def errors_of(response) -> str:
    return Page(response.content.decode()).one("data-errors")["text"]


def drawer(client, number: int, **params) -> Page:
    return page(client.get(reverse("catalog:history"), {"change": number, **params}))


def field_rows(html: Page, title: str) -> dict[str, tuple[str, str]]:
    """{field: (before, after)} for the object titled `title` in the drawer."""
    section = html.one("data-object", title)
    found = {}
    for row in html.inside(section, "data-field"):
        before = html.inside(row, "data-before")
        after = html.inside(row, "data-after")
        found[row["attrs"]["data-field"]] = (
            before[0]["text"] if before else "",
            after[0]["text"] if after else "",
        )
    return found


# ---------------------------------------------------------------- QA-01 one change per save


def test_s12_qa01_loaded_dc01_is_two_changes(loaded):
    build = Change.objects.get(action="build_site")
    assert (build.subject, build.reason, build.user.username) == (
        "DC01",
        "Initial DC01 build",
        "abiy.admin",
    )
    imported = Change.objects.get(action="import")
    assert imported.subject == "377 links"
    assert imported.reason == f"Go-live import (import #{loaded.pk})"
    assert imported.user.username == "abiy.admin"
    for name in HISTORY_MODELS:
        history = apps.get_model("catalog", f"Historical{name}")
        assert not history.objects.filter(history_change__isnull=True).exists(), name
    assert Link.history.filter(history_change=imported.pk).count() == 377


@pytest.mark.parametrize(
    "kind",
    [
        "repatch",
        "add_link",
        "decommission",
        "details",
        "port_status",
        "override",
        "end_override",
        "qr_address",
    ],
)
def test_s12_qa01_each_save_is_one_change(loaded, admin_client, admin_user, kind):
    before = last_id()
    if kind == "end_override":
        item = override(admin_client)
        before = last_id()
        assert end_override(admin_client, item).status_code == 302
        expected = ("end_override", "L0298 A-P07 → B-P08", "Core 7 repaired")
    elif kind == "repatch":
        new = repatch(admin_client)
        expected = ("repatch", f"L0298 → {new}", REPATCH_REASON)
    elif kind == "add_link":
        new = add_link(admin_client)
        expected = ("add_link", new, "New uplink")
    elif kind == "decommission":
        response = admin_client.post(
            reverse("catalog:link_decommission", args=["L0298"]), {"reason": "Cable removed"}
        )
        assert response.status_code == 302
        expected = ("decommission", "L0298", "Cable removed")
    elif kind == "details":
        details(admin_client)
        expected = ("edit_details", "L0298", "Audit")
    elif kind == "port_status":
        port_status(admin_client)
        expected = ("port_status", P07, "Inspection")
    elif kind == "override":
        override(admin_client)
        expected = ("override", "L0298 A-P07 → B-P08", "Core 7 damaged")
    else:
        response = admin_client.post(
            reverse("catalog:qr_address"),
            {"address": "http://192.168.1.20:8080", "reason": "New server"},
        )
        assert response.status_code == 302
        expected = ("qr_address", "QR code address", "New server")
    made = changes_after(before)
    assert len(made) == 1, [(c.action, c.subject) for c in made]
    change = made[0]
    assert (change.action, change.subject, change.reason) == expected
    assert change.user == admin_user


def test_s12_qa01_refused_save_writes_no_change(loaded, admin_client):
    before = last_id()
    response = admin_client.post(
        reverse("catalog:link_repatch", args=["L0298"]),
        {"keep": IT07_END, "far": "DC01-P03-NT01-FPP30-03", "reason": "x", "action": "save"},
    )
    assert response.status_code == 400
    assert changes_after(before) == []


# ---------------------------------------------------------------- QA-02 racks and links


def labels_of(change: Change) -> tuple[set[str], set[str]]:
    racks = {r.label for r in change.racks.select_related("room__site")}
    links = {item.link_id for item in change.links.all()}
    return racks, links


def test_s12_qa02_racks_and_links_touched(loaded, admin_client):
    port_status(admin_client)
    status_change = newest()
    new = repatch(admin_client)
    repatch_change = newest()
    added = add_link(admin_client)
    add_change = newest()

    assert labels_of(repatch_change) == (
        {"DC01-P03-NT01", "DC01-P03-IT07"},
        {"L0298", new},
    )
    assert labels_of(status_change) == ({"DC01-P03-IT07"}, {"L0298"})
    assert labels_of(add_change) == ({"DC01-P01-NT01", "DC01-P02-NT01"}, {added})
    racks, links = labels_of(Change.objects.get(action="import"))
    assert len(racks) == 46 and len(links) == 377


# ---------------------------------------------------------------- QA-03 grouping old history


def test_s12_qa03_existing_history_grouped(loaded, admin_client):
    details(admin_client)
    new = repatch(admin_client)
    mark = last_id()
    # S14 amendment v4: the seeded templates' change (migration 0010) stays attached.
    seeded = Change.objects.get(action="edit_template", subject="Standard templates").pk
    for name in HISTORY_MODELS:
        apps.get_model("catalog", f"Historical{name}").objects.exclude(
            history_change=seeded
        ).update(history_change=None)

    made = group_history(apps)
    groups = changes_after(mark)
    assert made == len(groups) == 4
    found = {c.action: c for c in groups}
    assert set(found) == {"build_site", "import", "edit_details", "repatch"}
    assert (found["build_site"].subject, found["build_site"].reason) == (
        "DC01",
        "Initial DC01 build",
    )
    assert found["import"].subject == "377 links"
    assert found["import"].reason == f"Go-live import (import #{loaded.pk})"
    assert Link.history.filter(history_change=found["import"].pk).count() == 377
    assert (found["edit_details"].subject, found["edit_details"].reason) == ("L0298", "Audit")
    assert (found["repatch"].subject, found["repatch"].reason) == (
        f"L0298 → {new}",
        REPATCH_REASON,
    )
    assert {c.user.username for c in groups} == {"abiy.admin"}
    for name in HISTORY_MODELS:
        history = apps.get_model("catalog", f"Historical{name}")
        assert not history.objects.filter(history_change__isnull=True).exists(), name


# ---------------------------------------------------------------- QA-04 end an override


def test_s12_qa04_end_override(loaded, admin_client):
    item = override(admin_client)
    response = end_override(admin_client, item)
    assert response.status_code == 302
    item.refresh_from_db()
    assert item.active is False
    assert item.history.count() == 2

    mapping = page(admin_client.get("/links/L0298/"))
    row = mapping.one("data-a-port", "P07")
    assert row["attrs"]["data-b-port"] == "P07"
    assert "Overridden" not in row["text"]
    far = catalog.far_end_port(editing.port_or_404("DC01-P03-IT07-FPP41-01-P08"))
    assert far.label == "DC01-P03-NT01-FPP36-01-P08"

    form = page(admin_client.get(reverse("catalog:link_override", args=["L0298"])))
    listed = form.one("data-override", "A-P07")
    assert listed["attrs"]["data-state"] == "ended"
    assert form.inside(listed, "data-action", "end-override") == []

    again = override(admin_client, 7, 9, reason="Core 7 rerouted")
    assert again.b_port == 9

    refused = end_override(admin_client, again, reason="")
    assert refused.status_code == 400
    assert "Give a reason for the change." in errors_of(refused)
    again.refresh_from_db()
    assert again.active is True


# ---------------------------------------------------------------- QA-05 drawer


def test_s12_qa05_drawer_before_and_after(loaded, admin_client):
    port_status(admin_client)
    status_change = newest()
    details(admin_client)
    details_change = newest()
    new = repatch(admin_client)
    repatch_change = newest()

    html = drawer(admin_client, repatch_change.pk)
    box = html.one("data-drawer", str(repatch_change.pk))
    assert "Re-patch" in box["text"] and "Abiy Admin" in box["text"]
    assert f"“{REPATCH_REASON}”" in box["text"]
    assert field_rows(html, "L0298")["Status"] == ("Active", "Decommissioned")
    created = html.one("data-object", new)
    assert html.inside(created, "data-created")
    values = field_rows(html, new)
    assert values["End A"] == ("", NEW_FAR)
    assert values["End B"] == ("", IT07_END)
    assert values["Status"] == ("", "Active")
    assert html.one("data-racks")["text"] == "DC01-P03-IT07, DC01-P03-NT01"
    assert html.actions()["open-link"] == [f"/links/{new}/"]

    values = field_rows(drawer(admin_client, details_change.pk), "L0298")
    assert values["Cable ID"] == ("—", "C-0298")
    assert values["Length"] == ("—", "12.5 m")
    values = field_rows(drawer(admin_client, status_change.pk), P07)
    assert values["Condition"] == ("Normal", "Faulty")
    assert values["Note"] == ("—", "Dirty connector")

    imported = drawer(admin_client, Change.objects.get(action="import").pk)
    assert len(imported.find("data-model", "Link")) == 50
    assert imported.one("data-more")["attrs"]["data-more"] == "327"
    assert "and 327 more" in imported.text


# ---------------------------------------------------------------- QA-06 the log page


def test_s12_qa06_change_log_page(loaded, admin_client, viewer_client):
    # Trunk details first: a decommissioned link can't be edited (S11 A6).
    details(admin_client)
    new = repatch(admin_client)

    html = page(viewer_client.get(reverse("catalog:history")))
    assert "Change history" in html.text
    heads = [i["text"] for i in html.items if i["tag"] == "th"]
    assert heads[:5] == ["When", "Who", "Action", "Object", "Reason"]
    rows = html.find("data-change")
    first, second = rows[0], rows[1]
    cells = [i["text"] for i in html.items if i["tag"] == "td" and first in i["parents"]]
    assert cells[2] == "Re-patch" and cells[3] == f"L0298 → {new}" and cells[4] == REPATCH_REASON
    cells = [i["text"] for i in html.items if i["tag"] == "td" and second in i["parents"]]
    assert cells[2] == "Edit trunk details" and cells[3] == "L0298" and cells[4] == "Audit"
    for row in rows:
        cells = [i["text"] for i in html.items if i["tag"] == "td" and row in i["parents"]]
        assert cells[4], row
    nav = [i for i in html.items if i["tag"] == "a" and i["text"] == "History"]
    assert nav and nav[0]["attrs"].get("aria-current") == "page"


def test_s12_qa06_pages_of_fifty(loaded, admin_user, admin_client):
    port = editing.port_or_404(P07)
    for n in range(60):
        with change_reason(f"Check {n}", user=admin_user):
            catalog.set_port_condition(port, "faulty" if n % 2 == 0 else "ok", f"n{n}")
    total = Change.objects.filter(
        created_at__gte=timezone.now() - datetime.timedelta(days=30)
    ).count()
    assert total >= 62
    first = page(admin_client.get(reverse("catalog:history")))
    assert len(first.find("data-change")) == 50
    assert first.one("data-count")["attrs"]["data-count"] == str(total)
    second = page(admin_client.get(reverse("catalog:history"), {"page": 2}))
    assert len(second.find("data-change")) == total - 50


# ---------------------------------------------------------------- QA-07 filters


def shown(client, **params) -> list[str]:
    html = page(client.get(reverse("catalog:history"), params))
    return [i["attrs"]["data-action-name"] for i in html.find("data-change")]


def test_s12_qa07_filters(loaded, admin_client, second_admin):
    from django.test import Client

    port_status(admin_client)
    repatch(admin_client)
    other = Client()
    other.force_login(second_admin)
    add_link(other)

    assert shown(admin_client, user="second.admin") == ["add_link"]
    assert shown(admin_client, rack="DC01-P03-IT07") == [
        "repatch",
        "port_status",
        "import",
        "build_site",
    ]
    assert shown(admin_client, link="L0298") == ["repatch", "port_status", "import"]
    assert shown(admin_client, action="repatch") == ["repatch"]
    tomorrow = (timezone.localdate() + datetime.timedelta(days=1)).isoformat()
    assert shown(admin_client, **{"from": tomorrow}) == []
    everything = shown(admin_client)
    assert everything[:3] == ["add_link", "repatch", "port_status"]
    assert {"import", "build_site"} <= set(everything)
    assert shown(admin_client, user="second.admin", action="repatch") == []

    html = page(admin_client.get(reverse("catalog:history"), {"rack": "DC01-P09-IT99"}))
    assert html.find("data-change") == [] and html.find("data-empty")
    html = page(admin_client.get(reverse("catalog:history"), {"link": "nonsense"}))
    assert html.find("data-change") == [] and html.find("data-empty")

    html = page(
        admin_client.get(reverse("catalog:history"), {"action": "repatch", "user": "abiy.admin"})
    )
    href = html.find("data-open")[0]["attrs"]["href"]
    assert "action=repatch" in href and "user=abiy.admin" in href
    assert "action=repatch" in html.one("data-export", "csv")["attrs"]["href"]


# ---------------------------------------------------------------- QA-08 revert trunk details


def test_s12_qa08_revert_trunk_details(loaded, admin_client):
    before = link("L0298")
    details(admin_client)
    original = newest()
    review = page(admin_client.get(reverse("catalog:history_revert", args=[original.pk])))
    assert review.one("data-step", "L0298")

    refused = revert(admin_client, original.pk, reason="")
    assert refused.status_code == 400
    assert "Give a reason for the change." in errors_of(refused)

    response = revert(admin_client, original.pk, reason="Entered on the wrong link")
    assert response.status_code == 302
    undo = newest()
    assert response["Location"] == f"/history/?change={undo.pk}"
    shown_page = page(admin_client.get(response["Location"]))
    assert f"Reverted change #{original.pk}." in shown_page.text
    after = link("L0298")
    for name in ("cable_id", "length_m", "polarity", "install_date", "note"):
        assert getattr(after, name) == getattr(before, name), name
    assert (undo.action, undo.reason) == ("revert", "Entered on the wrong link")
    assert undo.subject == f"#{original.pk} Edit trunk details L0298"
    assert undo.reverts == original
    assert (
        f"Reverted by #{undo.pk}"
        in drawer(admin_client, original.pk).one("data-reverted-by")["text"]
    )
    assert f"Reverts #{original.pk}" in drawer(admin_client, undo.pk).one("data-reverts")["text"]


# ---------------------------------------------------------------- QA-09 revert a re-patch


def test_s12_qa09_revert_repatch(loaded, admin_client):
    new = repatch(admin_client)
    change = newest()
    assert revert(admin_client, change.pk).status_code == 302
    assert link(new).status == Link.Status.DECOMMISSIONED
    assert link("L0298").status == Link.Status.ACTIVE
    assert catalog.find_position(NEW_FAR).live_link is None
    nt01 = catalog.find_position(NT01_END).panel.rack
    html = page(admin_client.get(reverse("catalog:rack", args=[nt01.pk])))
    card = [i for i in html.find("data-position", "FPP36-01") if i["tag"] == "li"][0]
    assert card["attrs"]["data-far"] == IT07_END
    assert fiber_use() == (378, 14)

    undo = newest()
    assert revert(admin_client, undo.pk, reason="Re-patch was right").status_code == 302
    assert link(new).status == Link.Status.ACTIVE
    assert link("L0298").status == Link.Status.DECOMMISSIONED


# ---------------------------------------------------------------- QA-10 newest first


def test_s12_qa10_newest_first(loaded, admin_client):
    new = repatch(admin_client)
    first = newest()
    details(admin_client, link_id=new)
    second = newest()
    mark = last_id()

    refused = revert(admin_client, first.pk)
    assert refused.status_code == 400
    assert f"{new} has changed since (change #{second.pk}). Revert that first." in errors_of(
        refused
    )
    assert last_id() == mark
    assert link(new).status == Link.Status.ACTIVE

    assert revert(admin_client, second.pk).status_code == 302
    third = newest()
    assert revert(admin_client, first.pk).status_code == 302
    assert link("L0298").status == Link.Status.ACTIVE

    again = revert(admin_client, second.pk)
    assert again.status_code == 400
    assert f"Change #{second.pk} was already reverted (#{third.pk})." in errors_of(again)


# ---------------------------------------------------------------- QA-11 rules still hold


def test_s12_qa11_refused_when_rule_breaks(loaded, admin_client):
    new = repatch(admin_client)
    first = newest()
    other = add_link(admin_client, a=NT01_END, b=SPARE_P01, reason="Reuse FPP36-01")
    mark = last_id()

    refused = revert(admin_client, first.pk)
    assert refused.status_code == 400
    assert f"{NT01_END} already has an active link ({other})." in errors_of(refused)
    assert link(new).status == Link.Status.ACTIVE
    assert link("L0298").status == Link.Status.DECOMMISSIONED
    assert last_id() == mark


# ---------------------------------------------------------------- QA-12 import and site build


def test_s12_qa12_revert_import(loaded, admin_client):
    imported = Change.objects.get(action="import")
    review = page(admin_client.get(reverse("catalog:history_revert", args=[imported.pk])))
    assert "377 links will be decommissioned" in review.one("data-summary")["text"]
    mark = last_id()
    assert revert(admin_client, imported.pk, reason="Test revert").status_code == 302
    assert not Link.objects.filter(status__in=Link.LIVE_STATUSES).exists()
    assert fiber_use()[0] == 0
    made = changes_after(mark)
    assert [c.action for c in made] == ["revert"]

    assert revert(admin_client, made[0].pk, reason="Put it back").status_code == 302
    assert Link.objects.filter(status=Link.Status.ACTIVE).count() == 377


def test_s12_qa12_import_after_a_change(loaded, admin_client):
    details(admin_client)
    edited = newest()
    imported = Change.objects.get(action="import")
    refused = revert(admin_client, imported.pk, reason="Test revert")
    assert refused.status_code == 400
    assert f"L0298 has changed since (change #{edited.pk}). Revert that first." in errors_of(
        refused
    )


def test_s12_qa12_site_build_refused(loaded, admin_client):
    build = Change.objects.get(action="build_site")
    refused = revert(admin_client, build.pk, reason="Test revert")
    assert refused.status_code == 400
    assert (
        "A site build can't be reverted: racks, panels and positions are never removed."
        in errors_of(refused)
    )


# ---------------------------------------------------------------- QA-13 CSV


def test_s12_qa13_export_csv(loaded, admin_client, viewer_client):
    details(admin_client)
    new = repatch(admin_client)
    response = admin_client.get(reverse("catalog:history_csv"), {"link": "L0298"})
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    today = timezone.localdate().isoformat()
    assert f'filename="DC01-history-{today}.csv"' in response["Content-Disposition"]
    body = response.content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(body)))
    assert rows[0] == ["Change", "When", "Who", "Action", "Object", "Reason", "Reverted by"]
    assert [(r[3], r[4]) for r in rows[1:]] == [
        ("Re-patch", f"L0298 → {new}"),
        ("Edit trunk details", "L0298"),
        ("Import", "377 links"),
    ]
    assert rows[1][2] == "Abiy Admin"
    datetime.datetime.fromisoformat(rows[1][1])
    viewer = viewer_client.get(reverse("catalog:history_csv"), {"link": "L0298"})
    assert viewer.status_code == 200 and viewer.content == response.content


# ---------------------------------------------------------------- QA-14 ways in


def test_s12_qa14_ways_in(loaded, admin_user, admin_client, viewer_client):
    for client in (admin_client, viewer_client):
        html = page(client.get(reverse("catalog:racks")))
        assert html.anchors("History") == ["/history/"]
    linked = page(admin_client.get("/links/L0298/"))
    assert linked.anchors("Full change log") == ["/history/?link=L0298"]
    assert "comes with the history page" not in linked.text

    port = editing.port_or_404(P07)
    for n in range(5):
        with change_reason(f"Recent {n}", user=admin_user):
            catalog.set_port_condition(port, "faulty" if n % 2 == 0 else "ok")
    site = page(viewer_client.get(reverse("catalog:site", args=["DC01"])))
    card = site.one("data-recent")
    rows = site.inside(card, "data-change")
    expected = list(Change.objects.order_by("-created_at", "-id").values_list("id", flat=True)[:5])
    assert [int(r["attrs"]["data-change"]) for r in rows] == expected
    assert site.inside(card, "data-action", "open-history")[0]["attrs"]["href"] == "/history/"


# ---------------------------------------------------------------- QA-15 viewers


def test_s12_qa15_viewers_cannot_revert_or_end(loaded, admin_client, viewer_client):
    item = override(admin_client)
    added = newest()
    before = link("L0298")
    mark = last_id()

    html = page(viewer_client.get(reverse("catalog:history"), {"change": added.pk}))
    assert "revert" not in html.actions()
    assert viewer_client.get(reverse("catalog:link_override", args=["L0298"])).status_code == 403
    url = reverse("catalog:history_revert", args=[added.pk])
    assert viewer_client.get(url).status_code == 403
    assert viewer_client.post(url, {"reason": "Viewer try"}).status_code == 403
    end_url = reverse("catalog:override_end", args=["L0298", item.pk])
    assert viewer_client.post(end_url, {"reason": "Viewer try"}).status_code == 403

    assert last_id() == mark
    item.refresh_from_db()
    assert item.active is True
    after = link("L0298")
    assert (after.status, after.cable_id) == (before.status, before.cable_id)


# ---------------------------------------------------------------- QA-16 speed


def timed(fn):
    with CaptureQueriesContext(connection) as queries:
        start = time.perf_counter()
        response = fn()
        seconds = time.perf_counter() - start
    return response, len(queries), seconds


def test_s12_qa16_speed(loaded, admin_user, admin_client):
    port = editing.port_or_404(P07)
    for n in range(60):
        with change_reason(f"Speed {n}", user=admin_user):
            catalog.set_port_condition(port, "faulty" if n % 2 == 0 else "ok")
    repatch(admin_client)
    change = newest()
    imported = Change.objects.get(action="import")
    admin_client.get(reverse("catalog:history"))  # warm up templates and the session
    checks = {
        "log": lambda: admin_client.get(reverse("catalog:history")),
        "import drawer": lambda: admin_client.get(
            reverse("catalog:history"), {"change": imported.pk}
        ),
        "re-patch drawer": lambda: admin_client.get(
            reverse("catalog:history"), {"change": change.pk}
        ),
        "revert review": lambda: admin_client.get(
            reverse("catalog:history_revert", args=[change.pk])
        ),
        "export": lambda: admin_client.get(reverse("catalog:history_csv")),
        "revert save": lambda: revert(admin_client, change.pk),
    }
    for name, fn in checks.items():
        response, count, seconds = timed(fn)
        assert response.status_code in (200, 302), name
        assert count <= 25, f"{name}: {count} queries"
        assert seconds < 1, f"{name}: {seconds:.2f} s"
    assert Port.objects.get(pk=port.pk)
