"""S18 · Public QR view: automated QA points S18-QA-01 to S18-QA-08.

Run one point with `pytest -k s18_qa03`. Every test uses loaded DC01 (built and imported once per
run, S07 amendment v2); changes made inside a test are rolled back after it.
"""

from __future__ import annotations

import importlib
import re

import pytest
from django.apps import apps as django_apps
from django.test import Client

from apps.catalog import growth, qr
from apps.catalog import services as catalog
from apps.catalog.history import change_reason
from apps.catalog.models import Change, Link, Port, Rack, RackTemplate, Room, Site
from tests.slices.test_s10_qr import Page, read_pdf

pytestmark = pytest.mark.django_db

KEY = re.compile(r"[A-Za-z0-9_-]{12}")


def rack(label: str) -> Rack:
    site_code, room_code, rack_code = label.split("-")
    return Rack.objects.get(room__site__code=site_code, room__code=room_code, code=rack_code)


def test_s18_qa01_a_qr_key_per_rack(loaded, admin_user):
    racks = list(Rack.objects.filter(room__site__code="DC01"))
    assert len(racks) == 46
    keys = [r.qr_key for r in racks]
    assert all(KEY.fullmatch(k) for k in keys), keys
    assert len(set(keys)) == 46

    room = Room.objects.get(site__code="DC01", code="P03")
    template = RackTemplate.objects.filter(role="it").order_by("pk").first()
    it10, _ = growth.add_rack(
        room, "IT10", template, plan_links=False, reason="New", user=admin_user
    )
    growth.add_pod(
        Site.objects.get(code="DC01"), "P05", plan_links=False, reason="P05", user=admin_user
    )
    p05 = list(Rack.objects.filter(room__code="P05"))
    assert len(p05) == 11
    new_keys = [it10.qr_key] + [r.qr_key for r in p05]
    assert all(KEY.fullmatch(k) for k in new_keys)
    assert len(set(keys + new_keys)) == 58

    it07 = rack("DC01-P03-IT07")
    before = it07.qr_key
    with change_reason("Test rename", user=admin_user):
        it07.code = "IT11"
        it07.save()
    it07.refresh_from_db()
    assert it07.qr_key == before

    # The migration's data step: every rack gets its own new key, its history rows carry it,
    # and it writes no history rows and no change.
    migration = importlib.import_module("apps.catalog.migrations.0011_rack_qr_key")
    history = Rack.history.model
    counts = (Change.objects.count(), history.objects.count())
    old = dict(Rack.objects.values_list("pk", "qr_key"))
    migration.fill_keys(django_apps, None)
    new = dict(Rack.objects.values_list("pk", "qr_key"))
    assert set(new) == set(old)
    assert all(new[pk] != old[pk] and KEY.fullmatch(new[pk]) for pk in new)
    assert len(set(new.values())) == len(new)
    assert (Change.objects.count(), history.objects.count()) == counts
    for pk, key in new.items():
        assert set(history.objects.filter(id=pk).values_list("qr_key", flat=True)) == {key}


# ---------------------------------------------------------------- pages


def page(client: Client, url: str, status: int = 200) -> Page:
    response = client.get(url)
    assert response.status_code == status, (url, response.status_code)
    return Page(response.content.decode())


def rows(html: Page) -> list[tuple[str, str, str]]:
    return [
        (i["attrs"]["data-position"], i["attrs"]["data-far"], i["attrs"]["data-link"])
        for i in html.having("data-position")
    ]


def test_s18_qa02_qr_codes_carry_the_key(loaded, settings, viewer_client):
    settings.CATALOG_PUBLIC_URL = "https://dccatalog.example"
    it07 = rack("DC01-P03-IT07")
    assert qr.rack_url(it07) == f"https://dccatalog.example/q/{it07.qr_key}/"
    p03 = Room.objects.get(site__code="DC01", code="P03")
    racks = [r for r in Rack.objects.filter(room=p03)]
    html = page(viewer_client, f"/qr/labels/?scope=room&room={p03.pk}")
    by_label = {i["attrs"]["data-label"]: i["attrs"]["data-qr"] for i in html.having("data-label")}
    assert len(by_label) == 11
    for r in racks:
        assert by_label[r.label] == f"https://dccatalog.example/q/{r.qr_key}/"
    (pdf_page,) = read_pdf(viewer_client.get(f"/qr/labels.pdf?scope=room&room={p03.pk}").content)
    order = [i["attrs"]["data-label"] for i in html.having("data-label")]
    assert [uri for _, uri in pdf_page["links"]] == [by_label[label] for label in order]
    for query in ("scope=site", f"scope=room&room={p03.pk}", f"scope=selected&rack={it07.pk}"):
        assert "/r/" not in viewer_client.get(f"/qr/labels/?{query}").content.decode()
        for item in read_pdf(viewer_client.get(f"/qr/labels.pdf?{query}").content):
            assert all("/r/" not in uri for _, uri in item["links"])


def test_s18_qa03_public_rack_page_signed_out(loaded, viewer_client):
    it07 = rack("DC01-P03-IT07")
    anonymous = Client()
    response = anonymous.get(f"/q/{it07.qr_key}/")
    assert response.status_code == 200
    assert "sessionid" not in response.cookies
    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert response["Referrer-Policy"] == "no-referrer"
    public = Page(response.content.decode())
    signed_in = page(viewer_client, f"/r/{it07.pk}/")
    assert "DC01-P03-IT07" in public.text
    assert "IT rack · 2 panels · 8 of 8 positions in use" in public.text
    assert rows(public) == rows(signed_in)
    assert len(rows(public)) == 8
    hrefs = [i["attrs"]["href"] for i in public.having("data-position")]
    assert hrefs[0] == f"/q/{it07.qr_key}/FPP41-01/"
    assert all(h.startswith(f"/q/{it07.qr_key}/") for h in hrefs)
    (sign_in,) = public.having("data-action", "sign-in")
    assert sign_in["attrs"]["href"] == f"/sign-in/?next=/q/{it07.qr_key}/"
    assert sign_in["text"] == "Sign in"
    assert "Account menu" not in public.html
    assert not signed_in.having("data-action", "sign-in")

    nt01 = rack("DC01-P03-NT01")
    query = "?open=FPP36&media=fiber"
    public_nt = page(anonymous, f"/q/{nt01.qr_key}/{query}")
    private_nt = page(viewer_client, f"/r/{nt01.pk}/{query}")
    assert rows(public_nt) == rows(private_nt)
    opened = [i["attrs"]["data-panel"] for i in public_nt.having("data-open", "1")]
    assert opened == ["FPP36"]
    assert opened == [i["attrs"]["data-panel"] for i in private_nt.having("data-open", "1")]
    assert "sessionid" not in anonymous.cookies


def test_s18_qa04_public_position_page_signed_out(loaded, admin_user, viewer_client):
    p07 = Port.objects.get(position=catalog.find_position("DC01-P03-IT07-FPP41-01"), number=7)
    with change_reason("Inspection", user=admin_user):
        catalog.set_port_condition(p07, "faulty", "Dirty connector")
    it07 = rack("DC01-P03-IT07")
    public = page(Client(), f"/q/{it07.qr_key}/FPP41-01/")
    private = page(viewer_client, f"/r/{it07.pk}/FPP41-01/")
    for html in (public, private):
        assert "FPP41-01" in html.text
        assert "Fiber · MPO-24" in html.text
        assert "DC01-P03-NT01-FPP36-01" in html.text
        assert "L0298" in html.text and "active" in html.text
        ports = html.having("data-port")
        assert len(ports) == 12
        assert {p["attrs"]["data-port"]: p["attrs"]["data-status"] for p in ports}[
            "FPP41-01-P07"
        ] == "faulty"
        notes = [n["text"] for n in html.having("data-note")]
        assert notes == ["P07 · Faulty · Dirty connector"]
    for control in ("edit-link", "add-link", "port-status"):
        assert not public.having("data-action", control), control
    assert "Edit link" not in public.text
    assert "Tap a port to set its status" not in public.text
    spare = page(Client(), f"/q/{rack('DC01-P03-NT01').qr_key}/FPP30-04/")
    assert "Spare" in spare.text and "No link on this position" in spare.text
    assert not spare.having("data-note")


def test_s18_qa05_only_what_they_scan(loaded, admin_user, admin_client, viewer_client):
    it07 = rack("DC01-P03-IT07")
    key = it07.qr_key
    anonymous = Client()
    texts = set()
    for url in (
        "/q/AAAAAAAAAAAA/",
        f"/q/{key[:-1]}/",
        f"/q/{key}/FPP36-01/",
        f"/q/{key}/XYZ/",
    ):
        response = anonymous.get(url)
        assert response.status_code == 404, url
        texts.add(response.content.decode())
    assert len(texts) == 1
    for url in (
        f"/r/{it07.pk}/",
        "/links/L0298/",
        "/trace/?from=DC01-P03-IT07-FPP41-01",
        f"/racks/{it07.pk}/",
        "/search/?q=IT07",
    ):
        response = anonymous.get(url)
        assert response.status_code == 302, url
        assert response["Location"].startswith("/sign-in/?next="), url
    public = page(anonymous, f"/q/{key}/FPP41-01/")
    for anchor in public.anchors:
        href = anchor["attrs"].get("href", "")
        if href.startswith(("/links/", "/trace/")):
            response = anonymous.get(href)
            assert response.status_code == 302
            assert response["Location"].startswith("/sign-in/?next=")
    assert any(a["attrs"].get("href") == "/links/L0298/" for a in public.anchors)
    assert any(a["attrs"].get("href", "").startswith("/trace/") for a in public.anchors)

    before = (Link.objects.count(), Port.objects.count(), Change.objects.count())
    for url in (f"/q/{key}/", f"/q/{key}/FPP41-01/"):
        for method in ("post", "put", "delete"):
            assert getattr(anonymous, method)(url).status_code == 403, (url, method)
            assert getattr(viewer_client, method)(url).status_code == 403, (url, method)
            assert getattr(admin_client, method)(url).status_code == 405, (url, method)
    assert (Link.objects.count(), Port.objects.count(), Change.objects.count()) == before


def test_s18_qa06_signed_in_on_the_public_address(loaded, viewer_client, admin_client, viewer_user):
    from tests.conftest import PASSWORD

    it07 = rack("DC01-P03-IT07")
    url = f"/q/{it07.qr_key}/FPP41-01/"
    viewer = page(viewer_client, url)
    assert "Account menu" in viewer.html
    assert not viewer.having("data-action", "sign-in")
    for control in ("edit-link", "port-status"):
        assert not viewer.having("data-action", control)
    admin = page(admin_client, url)
    private = page(admin_client, f"/r/{it07.pk}/FPP41-01/")
    assert admin.having("data-action", "edit-link")
    assert len(admin.having("data-action", "port-status")) == 12
    assert [a["attrs"].get("href") for a in admin.having("data-action")] == [
        a["attrs"].get("href") for a in private.having("data-action")
    ]
    fresh = Client()
    response = fresh.post(
        f"/sign-in/?next={url}", {"username": viewer_user.username, "password": PASSWORD}
    )
    assert response.status_code == 302
    assert response["Location"] == url


def test_s18_qa07_docs(loaded):
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    prd = (
        root / "docs" / "DC01 Port Mapping Catalog — Product Requirements Document.md"
    ).read_text(encoding="utf-8")
    fr10 = next(line for line in prd.splitlines() if line.startswith("| FR-10 |"))
    assert "S18" in fr10 and "2026-12-04" in fr10
    lines = prd.splitlines()
    at = next(
        i for i, line in enumerate(lines) if line.startswith("- [ ] Scanning a rack's QR code")
    )
    # The criterion keeps its words (S15-QA-12); the dated note is the line under it.
    assert lines[at].endswith("any panel in it is one tap away.")
    note = lines[at + 1]
    assert note.startswith("  - ") and "S18" in note and "2026-12-04" in note
    acceptance = (root / "docs" / "acceptance.md").read_text(encoding="utf-8")
    assert "Row 6, changed 2026-12-04 (S18)" in acceptance
    guide = (root / "docs" / "admin-guide.md").read_text(encoding="utf-8")
    qr_section = guide.split("## QR labels", 1)[1].split("\n## ", 1)[0]
    assert "without signing in" in qr_section and "/q/" in qr_section


def test_s18_qa08_speed(loaded, admin_user, django_assert_max_num_queries):
    import time

    from django.test.utils import override_settings

    from apps.catalog.synthetic import build_synthetic_site

    build_synthetic_site("DC02", user=admin_user)
    nt01 = Rack.objects.get(room__site__code="DC02", room__code="P10", code="NT01")
    it07 = rack("DC01-P03-IT07")
    anonymous = Client()
    urls = [
        f"/q/{nt01.qr_key}/?open=FPP42",
        f"/q/{nt01.qr_key}/FPP42-01/",
        f"/q/{it07.qr_key}/",
    ]
    anonymous.get(urls[0])  # warm up templates
    slow = {}
    with override_settings(CATALOG_SITE="DC02"):
        for url in urls:
            with django_assert_max_num_queries(20):
                start = time.perf_counter()
                response = anonymous.get(url)
                seconds = time.perf_counter() - start
            assert response.status_code == 200, url
            if seconds >= 1.0:
                slow[url] = round(seconds, 2)
    assert slow == {}, slow
