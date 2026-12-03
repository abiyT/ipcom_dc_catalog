"""S17 · Read-only API: automated QA points S17-QA-01 to S17-QA-12.

Run one point with `pytest -k s17_qa05`. Catalog points use loaded DC01 (built and imported once
per run, S07 amendment v2); changes made inside a test are rolled back after it.
"""

from __future__ import annotations

import re
import time
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test import Client

from apps.accounts import services as accounts
from apps.accounts import totp
from apps.accounts.models import AccountEvent, ApiToken
from apps.catalog import growth
from apps.catalog import services as catalog
from apps.catalog.history import change_reason
from apps.catalog.models import Change, Link, Port, Rack, Site
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db

TOKEN = re.compile(r"dcc_[A-Za-z0-9_-]{40}")


# ---------------------------------------------------------------- helpers


def issue(admin, user, name="NMS sync", reason="Monitoring") -> str:
    _, raw = accounts.issue_api_token(actor=admin, target=user, name=name, reason=reason)
    return raw


def bearer(raw: str) -> Client:
    """A client that sends only the token: no session."""
    return Client(HTTP_AUTHORIZATION=f"Bearer {raw}")


# ---------------------------------------------------------------- QA points


def test_s17_qa01_tokens_issue_check_revoke(admin_user, viewer_user, monkeypatch):
    token, raw = accounts.issue_api_token(
        actor=admin_user, target=viewer_user, name="NMS sync", reason="Monitoring"
    )
    assert TOKEN.fullmatch(raw)
    row = ApiToken.objects.get(pk=token.pk)
    assert row.prefix == raw[4:12]
    assert len(row.key_hash) == 64 and re.fullmatch(r"[0-9a-f]{64}", row.key_hash)
    assert row.user == viewer_user and row.created_by == admin_user and row.name == "NMS sync"
    with connection.cursor() as cursor:
        cursor.execute("SELECT * FROM accounts_apitoken")
        for record in cursor.fetchall():
            assert not any(raw in str(value) for value in record)
            assert not any(raw[4:] in str(value) for value in record)

    assert accounts.user_for_api_token(raw) == viewer_user
    first_use = ApiToken.objects.get(pk=token.pk).last_used_at
    assert first_use is not None
    assert accounts.user_for_api_token(raw) == viewer_user
    assert ApiToken.objects.get(pk=token.pk).last_used_at == first_use  # within a minute
    later = first_use + timedelta(minutes=2)
    monkeypatch.setattr(accounts, "_now", lambda: later)
    accounts.user_for_api_token(raw)
    assert ApiToken.objects.get(pk=token.pk).last_used_at == later
    monkeypatch.undo()

    changed = raw[:-1] + ("A" if raw[-1] != "A" else "B")
    assert accounts.user_for_api_token(changed) is None
    assert accounts.user_for_api_token("") is None
    assert accounts.user_for_api_token(raw[4:]) is None

    accounts.revoke_api_token(actor=admin_user, token=token, reason="Replaced")
    revoked = ApiToken.objects.get(pk=token.pk)
    assert revoked.revoked_at is not None and revoked.revoked_by == admin_user
    assert revoked.revoke_reason == "Replaced"
    assert accounts.user_for_api_token(raw) is None

    other = issue(admin_user, viewer_user, name="Second")
    assert accounts.user_for_api_token(other) == viewer_user
    viewer_user.is_active = False
    viewer_user.save(update_fields=["is_active"])
    assert accounts.user_for_api_token(other) is None

    events = AccountEvent.objects.filter(
        event_type__in=["api_token_issued", "api_token_revoked"], target=viewer_user
    ).order_by("pk")
    first, second = list(events)[:2]
    assert (first.event_type, second.event_type) == ("api_token_issued", "api_token_revoked")
    for event in (first, second):
        assert event.actor == admin_user
        assert event.detail["token"] == "NMS sync"
    assert first.detail["reason"] == "Monitoring"
    assert second.detail["reason"] == "Replaced"

    with pytest.raises(ValueError):
        revoked.delete()
    assert ApiToken.objects.filter(pk=token.pk).exists()


# ---------------------------------------------------------------- catalog helpers

API_URLS = [
    "/api/",
    "/api/racks/",
    "/api/panels/",
    "/api/positions/",
    "/api/ports/",
    "/api/links/",
]


def rack(label: str) -> Rack:
    site_code, room_code, rack_code = label.split("-")
    return Rack.objects.get(room__site__code=site_code, room__code=room_code, code=rack_code)


def link(link_id: str) -> Link:
    return Link.objects.get(number=int(link_id[1:]))


def port(label: str) -> Port:
    position_label, _, number = label.rpartition("-P")
    return Port.objects.get(position=catalog.find_position(position_label), number=int(number))


def get(client: Client, url: str, params=None, status: int = 200) -> dict:
    response = client.get(url, params or {})
    assert response.status_code == status, (url, params, response.status_code, response.content)
    assert response["Content-Type"] == "application/json", url
    return response.json()


def detail_urls(loaded_client: Client) -> list[str]:
    it07 = rack("DC01-P03-IT07")
    panel = it07.panels.order_by("-u_position").first()
    position = panel.positions.order_by("number").first()
    first_port = position.ports.order_by("number").first()
    return [
        f"/api/racks/{it07.pk}/",
        f"/api/panels/{panel.pk}/",
        f"/api/positions/{position.pk}/",
        f"/api/ports/{first_port.pk}/",
        "/api/links/L0298/",
    ]


def all_results(client: Client, url: str, params=None) -> list[dict]:
    params = dict(params or {}, page_size=1000)
    body = get(client, url, params)
    results = list(body["results"])
    page = 1
    while body["next"]:
        page += 1
        body = get(client, url, dict(params, page=page))
        results += body["results"]
    assert len(results) == body["count"]
    return results


def test_s17_qa02_sign_in_same_roles(loaded, admin_user, viewer_user, admin_client, viewer_client):
    for url in ("/api/", "/api/racks/", "/api/links/L0298/"):
        response = Client().get(url)
        assert response.status_code == 401, url
        assert response.json() == {"detail": "Sign in or send an API token."}
        assert response["WWW-Authenticate"].startswith("Bearer")
        get(viewer_client, url)
        get(admin_client, url)

    raw = issue(admin_user, viewer_user)
    assert get(bearer(raw), "/api/racks/")["count"] == 46
    for bad in ("dcc_" + "x" * 40, "nonsense"):
        refused = bearer(bad).get("/api/racks/")
        assert refused.status_code == 401
        assert refused.json() == {"detail": "Invalid or revoked API token."}
    assert Client().get("/api/racks/", {"token": raw}).status_code == 401
    token = viewer_user.api_tokens.get()
    accounts.revoke_api_token(actor=admin_user, token=token, reason="Replaced")
    assert bearer(raw).get("/api/racks/").json() == {"detail": "Invalid or revoked API token."}

    second = issue(admin_user, viewer_user, name="Second")
    viewer_user.is_active = False
    viewer_user.save(update_fields=["is_active"])
    assert bearer(second).get("/api/racks/").status_code == 401

    fresh = Client()
    temporary = fresh.get("/api/racks/")  # nothing yet
    assert temporary.status_code == 401
    from django.contrib.auth import get_user_model

    newcomer = get_user_model().objects.create_user(
        username="new.viewer", password=PASSWORD, role="viewer", must_change_password=True
    )
    fresh.force_login(newcomer)
    must = fresh.get("/api/racks/")
    assert must.status_code == 403
    assert must.json() == {"detail": "Set a new password before using the API."}

    two_step_admin = get_user_model().objects.create_user(
        username="twostep.admin",
        password=PASSWORD,
        role="administrator",
        must_change_password=False,
    )
    secret = totp.new_secret()
    assert accounts.turn_on_two_step(
        user=two_step_admin, secret=secret, code=totp.code(secret, time.time() - 30)
    )
    halfway = Client()
    step = halfway.post("/sign-in/", {"username": "twostep.admin", "password": PASSWORD})
    assert (step.status_code, step["Location"]) == (302, "/sign-in/code/")
    pending = halfway.get("/api/racks/")
    assert pending.status_code == 401
    assert pending["Content-Type"] == "application/json"


def test_s17_qa03_read_only(loaded, admin_user, viewer_user, admin_client, viewer_client):
    raw = issue(admin_user, viewer_user)
    urls = API_URLS[:] + detail_urls(admin_client)
    before = (
        Link.objects.count(),
        Port.objects.count(),
        Change.objects.count(),
        ApiToken.objects.count(),
    )
    for url in urls:
        for method in ("post", "put", "patch", "delete"):
            for client in (viewer_client, bearer(raw), Client()):
                response = getattr(client, method)(url)
                assert response.status_code == 403, (url, method)
            response = getattr(admin_client, method)(url)
            assert response.status_code == 405, (url, method)
            assert response.json() == {"detail": "The API is read-only."}
            assert response["Allow"] == "GET, HEAD, OPTIONS"
        assert admin_client.head(url).status_code == 200, url
        options = admin_client.options(url)
        assert options.status_code == 200
        assert options["Allow"] == "GET, HEAD, OPTIONS"
    after = (
        Link.objects.count(),
        Port.objects.count(),
        Change.objects.count(),
        ApiToken.objects.count(),
    )
    assert before == after


def test_s17_qa04_paging(loaded, viewer_client):
    body = get(viewer_client, "/api/ports/")
    assert (body["count"], body["page"], body["pages"], body["page_size"]) == (6960, 1, 70, 100)
    assert len(body["results"]) == 100
    assert (body["next"], body["previous"]) == ("/api/ports/?page=2", None)
    last = get(viewer_client, "/api/ports/", {"page": 70})
    assert len(last["results"]) == 60
    assert (last["next"], last["previous"]) == (None, "/api/ports/?page=69")
    free = viewer_client.get("/api/ports/?status=free&page_size=50").json()
    assert (free["count"], free["pages"]) == (168, 4)
    assert free["next"] == "/api/ports/?status=free&page_size=50&page=2"
    assert get(viewer_client, "/api/ports/", {"page_size": 1000})["pages"] == 7
    for size in ("0", "1001", "x"):
        refused = get(viewer_client, "/api/ports/", {"page_size": size}, status=400)
        assert refused == {"detail": "page_size must be a whole number from 1 to 1000."}
    assert get(viewer_client, "/api/ports/", {"page": 71}, status=404) == {
        "detail": "Page 71 does not exist; there are 70 pages."
    }
    assert get(viewer_client, "/api/ports/", {"page": "x"}, status=400) == {
        "detail": "page must be a whole number."
    }
    labels = [p["label"] for p in all_results(viewer_client, "/api/ports/")]
    assert len(labels) == 6960 == len(set(labels))
    assert labels[0] == "DC01-P01-NT01-FPP42-01-P01"
    assert labels[-1].startswith("DC01-TR02-CR01-")
    order = {name: i for i, name in enumerate(labels)}
    assert order["DC01-P03-NT01-FPP36-01-P12"] + 1 == order["DC01-P03-NT01-FPP36-02-P01"]


def test_s17_qa05_index_and_racks(loaded, viewer_client):
    assert get(viewer_client, "/api/") == {
        "site": "DC01",
        "endpoints": {
            "racks": "/api/racks/",
            "panels": "/api/panels/",
            "positions": "/api/positions/",
            "ports": "/api/ports/",
            "links": "/api/links/",
        },
    }
    body = get(viewer_client, "/api/racks/")
    assert body["count"] == 46
    assert body["results"][0]["label"] == "DC01-P01-NT01"
    assert body["results"][-1]["label"] == "DC01-TR02-CR01"
    assert get(viewer_client, "/api/racks/", {"room": "P03"})["count"] == 11
    assert get(viewer_client, "/api/racks/", {"room": "p03"})["count"] == 11
    assert get(viewer_client, "/api/racks/", {"role": "network"})["count"] == 8
    found = get(viewer_client, "/api/racks/", {"label": "p03-it07"})
    assert found["count"] == 1
    it07 = rack("DC01-P03-IT07")
    expected = {
        "id": it07.pk,
        "label": "DC01-P03-IT07",
        "url": f"/api/racks/{it07.pk}/",
        "page_url": f"/racks/{it07.pk}/",
        "phone_url": f"/r/{it07.pk}/",
        "site": "DC01",
        "room": "P03",
        "room_type": "pod",
        "code": "IT07",
        "role": "it",
        "height_u": 42,
        "panels": 2,
        "positions": 8,
        "positions_in_use": 8,
    }
    assert found["results"][0] == expected
    assert get(viewer_client, f"/api/racks/{it07.pk}/") == expected
    nt01 = get(viewer_client, "/api/racks/", {"label": "DC01-P03-NT01"})["results"][0]
    assert (nt01["panels"], nt01["positions"], nt01["positions_in_use"]) == (13, 52, 51)

    assert get(viewer_client, "/api/racks/", {"role": "storage"}, status=400) == {
        "detail": "role must be network, it or cross_connect."
    }
    assert get(viewer_client, "/api/racks/", {"room": "P09"}, status=400) == {
        "detail": "Unknown room: P09."
    }
    assert get(viewer_client, "/api/racks/99999/", status=404) == {
        "detail": "No rack with id 99999."
    }
    assert get(viewer_client, "/api/nothing/", status=404) == {
        "detail": "No such API endpoint: /api/nothing/. See /api/."
    }


def test_s17_qa06_panels(loaded, viewer_client):
    assert get(viewer_client, "/api/panels/")["count"] == 192
    assert get(viewer_client, "/api/panels/", {"media": "fiber"})["count"] == 98
    assert get(viewer_client, "/api/panels/", {"media": "copper"})["count"] == 94
    nt01 = get(viewer_client, "/api/panels/", {"rack": "DC01-P03-NT01"})
    assert nt01["count"] == 13
    results = nt01["results"]
    assert [p["u"] for p in results] == sorted((p["u"] for p in results), reverse=True)
    assert results[0]["label"] == "DC01-P03-NT01-FPP42"
    assert (results[0]["u"], results[-1]["u"]) == (42, 2)
    assert sum(p["media"] == "fiber" for p in results) == 7
    assert sum(p["media"] == "copper" for p in results) == 6
    fpp36 = next(p for p in results if p["label"] == "DC01-P03-NT01-FPP36")
    rack_id = rack("DC01-P03-NT01").pk
    assert fpp36 == {
        "id": fpp36["id"],
        "label": "DC01-P03-NT01-FPP36",
        "url": f"/api/panels/{fpp36['id']}/",
        "page_url": f"/panels/{fpp36['id']}/",
        "rack": "DC01-P03-NT01",
        "rack_id": rack_id,
        "room": "P03",
        "u": 36,
        "media": "fiber",
        "trunk_type": "MPO-24",
        "positions": 4,
        "ports_per_position": 12,
        "positions_in_use": 4,
    }
    assert get(viewer_client, f"/api/panels/{fpp36['id']}/") == fpp36
    assert get(viewer_client, "/api/panels/", {"rack": "dc01-p03-nt01"})["count"] == 13
    assert get(viewer_client, "/api/panels/", {"rack": "DC01-P09-NT01"}, status=400) == {
        "detail": "Unknown rack: DC01-P09-NT01."
    }
    assert get(viewer_client, "/api/panels/", {"media": "coax"}, status=400) == {
        "detail": "media must be fiber or copper."
    }


def test_s17_qa07_positions(loaded, admin_user, viewer_client):
    assert get(viewer_client, "/api/positions/")["count"] == 768
    it07 = get(viewer_client, "/api/positions/", {"label": "P03-IT07"})
    assert it07["count"] == 8
    first = it07["results"][0]
    assert first["label"] == "DC01-P03-IT07-FPP41-01"
    assert (first["state"], first["far_end"]) == ("in_use", "DC01-P03-NT01-FPP36-01")
    assert first["link"] == {"link_id": "L0298", "status": "active", "url": "/api/links/L0298/"}
    assert (first["rack"], first["panel"], first["number"], first["media"]) == (
        "DC01-P03-IT07",
        "DC01-P03-IT07-FPP41",
        1,
        "fiber",
    )
    assert get(viewer_client, f"/api/positions/{first['id']}/") == first
    spare = all_results(viewer_client, "/api/positions/", {"state": "spare"})
    assert len(spare) == 14
    fpp30 = next(p for p in spare if p["label"] == "DC01-P03-NT01-FPP30-04")
    assert (fpp30["state"], fpp30["link"], fpp30["far_end"]) == ("spare", None, None)
    tr01 = {"rack": "DC01-TR01-CR01", "state": "spare"}
    assert get(viewer_client, "/api/positions/", tr01)["count"] == 3
    assert get(viewer_client, "/api/positions/", {"rack": "DC01-P03-NT01"})["count"] == 52
    assert get(viewer_client, "/api/positions/", {"state": "in_use"})["count"] == 754

    growth.add_pod(
        Site.objects.get(code="DC01"), "P05", plan_links=True, reason="P05", user=admin_user
    )
    planned = all_results(viewer_client, "/api/positions/", {"room": "P05", "state": "planned"})
    assert len(planned) == 150
    assert all(p["link"]["status"] == "planned" for p in planned)
    assert get(viewer_client, "/api/positions/", {"state": "busy"}, status=400) == {
        "detail": "state must be in_use, planned or spare."
    }


def test_s17_qa08_ports(loaded, admin_user, viewer_client):
    assert get(viewer_client, "/api/ports/")["count"] == 6960
    assert get(viewer_client, "/api/ports/", {"status": "in_use"})["count"] == 6792
    assert get(viewer_client, "/api/ports/", {"status": "free"})["count"] == 168
    assert get(viewer_client, "/api/ports/", {"status": "faulty"})["count"] == 0

    p07 = port("DC01-P03-NT01-FPP36-01-P07")
    with change_reason("Inspection", user=admin_user):
        catalog.set_port_condition(p07, "faulty", "Dirty connector")
    faulty = get(viewer_client, "/api/ports/", {"status": "faulty"})
    assert faulty["count"] == 1
    (row,) = faulty["results"]
    assert row["label"] == "DC01-P03-NT01-FPP36-01-P07"
    assert (row["status"], row["condition"], row["note"]) == ("faulty", "faulty", "Dirty connector")
    assert row["link"]["link_id"] == "L0298"
    assert row["far_end_port"] == "DC01-P03-IT07-FPP41-01-P07"
    assert row["position"] == "DC01-P03-NT01-FPP36-01"
    assert get(viewer_client, f"/api/ports/{p07.pk}/") == row

    with change_reason("Damaged core", user=admin_user):
        catalog.add_port_override(link("L0298"), 7, 8, reason="Damaged core")
    moved = get(viewer_client, f"/api/ports/{p07.pk}/")
    assert moved["far_end_port"] == "DC01-P03-IT07-FPP41-01-P08"

    twelve = get(viewer_client, "/api/ports/", {"position": "DC01-P03-IT07-FPP41-01"})
    assert twelve["count"] == 12
    assert [p["number"] for p in twelve["results"]] == list(range(1, 13))
    assert get(viewer_client, "/api/ports/", {"status": "broken"}, status=400) == {
        "detail": "status must be in_use, free, faulty or reserved."
    }


def test_s17_qa09_links(loaded, admin_user, viewer_client):
    assert get(viewer_client, "/api/links/")["count"] == 377
    assert get(viewer_client, "/api/links/", {"media": "fiber"})["count"] == 189
    assert get(viewer_client, "/api/links/", {"media": "copper"})["count"] == 188
    l0298 = get(viewer_client, "/api/links/L0298/")
    assert get(viewer_client, "/api/links/l0298/") == l0298
    assert l0298 == {
        "link_id": "L0298",
        "url": "/api/links/L0298/",
        "page_url": "/links/L0298/",
        "status": "active",
        "media": "fiber",
        "trunk_type": "MPO-24",
        "end_a": {"label": "DC01-P03-NT01-FPP36-01", "rack": "DC01-P03-NT01"},
        "end_b": {"label": "DC01-P03-IT07-FPP41-01", "rack": "DC01-P03-IT07"},
        "cable_id": "",
        "length_m": None,
        "polarity": "",
        "install_date": None,
        "note": "",
        "source_cell": "Q67",
        "overrides": [],
    }
    assert get(viewer_client, "/api/links/", {"rack": "DC01-P03-IT07"})["count"] == 8
    assert get(viewer_client, "/api/links/", {"room": "TR01"})["count"] == 29
    by_label = all_results(viewer_client, "/api/links/", {"label": "FPP36-01"})
    assert "L0298" in {lk["link_id"] for lk in by_label}

    with change_reason("Moved to spare FPP30-04", user=admin_user):
        new = catalog.repatch_link(
            link("L0298"),
            catalog.find_position("DC01-P03-IT07-FPP41-01"),
            catalog.find_position("DC01-P03-NT01-FPP30-04"),
        )
    default = {lk["link_id"] for lk in all_results(viewer_client, "/api/links/")}
    assert "L0298" not in default and new.link_id in default
    gone = get(viewer_client, "/api/links/", {"status": "decommissioned"})
    assert gone["count"] == 1 and gone["results"][0]["link_id"] == "L0298"
    assert get(viewer_client, "/api/links/", {"status": "all"})["count"] == 378
    with change_reason("Installer records", user=admin_user):
        catalog.edit_link_details(
            new, cable_id="C-0298", length_m=Decimal("7.5"), install_date=date(2026, 11, 1)
        )
    shown = get(viewer_client, f"/api/links/{new.link_id}/")
    assert (shown["cable_id"], shown["length_m"], shown["install_date"]) == (
        "C-0298",
        "7.5",
        "2026-11-01",
    )
    assert get(viewer_client, "/api/links/L9999/", status=404) == {"detail": "No link L9999."}
    assert get(viewer_client, "/api/links/", {"status": "gone"}, status=400) == {
        "detail": "status must be active, planned, decommissioned or all."
    }


def test_s17_qa10_token_pages(admin_user, viewer_user, admin_client, viewer_client):
    from tests.slices.test_s10_qr import Page

    url = f"/users/{viewer_user.pk}/api-tokens/"
    users = Page(admin_client.get("/users/").content.decode())
    hrefs = [i["attrs"]["href"] for i in users.having("data-action", "api-tokens")]
    assert url in hrefs

    empty = admin_client.get(url)
    assert empty.status_code == 200
    assert "No API tokens for this user." in empty.content.decode()

    issued = admin_client.post(url, {"name": "NMS sync", "reason": "Monitoring"})
    assert issued.status_code == 200
    text = issued.content.decode()
    assert "Copy it now; it can't be shown again." in text or "Copy it now; it can&#x27;t" in text
    raw = TOKEN.search(text).group(0)
    assert "no-cache" in issued["Cache-Control"] or "no-store" in issued["Cache-Control"]

    listing = Page(admin_client.get(url).content.decode())
    assert raw not in listing.html
    assert raw[4:] not in listing.html
    (row,) = listing.having("data-token")
    token = ApiToken.objects.get(user=viewer_user)
    assert row["attrs"]["data-token"] == "NMS sync"
    page = listing.html
    assert f"dcc_{token.prefix}…" in page
    assert "by abiy.admin" in page
    assert ">Never<" in page
    assert ">Active<" in page
    assert accounts.user_for_api_token(raw) == viewer_user

    for data, message in [
        ({"name": "", "reason": "Monitoring"}, "Give the token a name."),
        ({"name": "Other", "reason": ""}, "Give a reason."),
    ]:
        refused = admin_client.post(url, data)
        assert refused.status_code == 400
        assert message in refused.content.decode()
    assert ApiToken.objects.filter(user=viewer_user).count() == 1

    revoke_url = f"/users/{viewer_user.pk}/api-tokens/{token.pk}/revoke/"
    assert "Give a reason." in admin_client.post(revoke_url, {"reason": ""}).content.decode()
    done = admin_client.post(revoke_url, {"reason": "Replaced"})
    assert (done.status_code, done["Location"]) == (302, url)
    after = admin_client.get(url).content.decode()
    assert "Revoked " in after and "by abiy.admin" in after
    assert accounts.user_for_api_token(raw) is None
    assert AccountEvent.objects.filter(event_type="api_token_revoked", target=viewer_user).exists()

    assert viewer_client.get(url).status_code == 403
    assert viewer_client.post(url, {"name": "x", "reason": "y"}).status_code == 403
    assert viewer_client.get(revoke_url).status_code == 403
    viewer_users = viewer_client.get("/users/")
    assert viewer_users.status_code == 403
    assert "api-tokens" not in viewer_users.content.decode()


def test_s17_qa11_exports_card_and_guides(loaded, viewer_client):
    from pathlib import Path

    from django.urls import resolve

    from tests.slices.test_s10_qr import Page

    page = Page(viewer_client.get("/exports/").content.decode())
    (card,) = page.having("data-card", "api")
    assert card["text"].startswith("Read-only API")
    links = [i["attrs"]["href"] for i in page.having("data-api")]
    assert links == [
        "/api/racks/",
        "/api/panels/?rack=DC01-P03-NT01",
        "/api/positions/?label=P03-IT07",
        "/api/ports/?status=faulty",
        "/api/links/?media=fiber",
    ]
    assert page.one("data-api-note")["text"] == "JSON · same sign-in and roles"
    assert "docs/api.md" in card["text"]
    for href in links:
        get(viewer_client, href)

    root = Path(__file__).resolve().parents[2]
    guide = (root / "docs" / "api.md").read_text(encoding="utf-8")
    sections = re.findall(r"^## (.+)$", guide, re.M)
    assert sections == [
        "Sign-in and tokens",
        "Paging",
        "Errors",
        "Racks",
        "Panels",
        "Positions",
        "Ports",
        "Links",
        "Examples",
    ]
    paths = set(re.findall(r"`(?:GET )?(/api/[^`\s]*)`", guide))
    assert len(paths) >= 10
    for path in paths:
        concrete = path.split("?")[0].replace("<id>", "1").replace("<link ID>", "L0298")
        assert resolve(concrete).url_name != "not_found", path

    admin_guide = (root / "docs" / "admin-guide.md").read_text(encoding="utf-8")
    assert "### API tokens" in admin_guide
    users_section = admin_guide.split("## Users and roles", 1)[1].split("\n## ", 1)[0]
    assert "### API tokens" in users_section


def test_s17_qa12_speed_at_ten_pods(loaded, admin_user, viewer_client):
    from django.db import connection as db
    from django.test.utils import CaptureQueriesContext, override_settings

    from apps.catalog.synthetic import build_synthetic_site

    counts = build_synthetic_site("DC02", user=admin_user)
    assert counts["fiber_ports"] + counts["copper_ports"] == 16608
    urls = [
        "/api/ports/?page_size=1000",
        "/api/positions/?page_size=1000",
        "/api/links/?page_size=1000",
        "/api/panels/?page_size=1000",
        "/api/racks/",
    ]
    with override_settings(CATALOG_SITE="DC02"):
        assert get(viewer_client, "/api/ports/")["count"] == 16608
        assert get(viewer_client, "/api/racks/")["count"] == 112
        viewer_client.get("/api/")  # warm up the session
        slow = {}
        for url in urls:
            start = time.perf_counter()
            response = viewer_client.get(url)
            seconds = time.perf_counter() - start
            assert response.status_code == 200, url
            if seconds >= 1.0:
                slow[url] = round(seconds, 2)
        assert slow == {}, slow

        queries = {}
        for size in (10, 1000):
            with CaptureQueriesContext(db) as captured:
                get(viewer_client, "/api/ports/", {"page_size": size, "page": 3})
            queries[size] = len(captured)
        assert queries[10] == queries[1000], queries
