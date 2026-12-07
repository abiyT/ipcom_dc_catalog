"""S20 · Empty installation: automated QA points S20-QA-01 to S20-QA-06.

Run one point with `pytest -k s20_qa03`. Points that need an unbuilt site set CATALOG_SITE to DC09,
a code no test builds (A5): the shared test database may already hold DC01.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from django.test import Client

from apps.accounts import services as accounts
from apps.catalog.models import Change, Rack, Room, Site
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"

SITE_PAGES = [
    "/sites/DC09/",
    "/utilisation/",
    "/utilisation/export.csv",
    "/utilisation/export.xlsx",
    "/exports/",
    "/exports/links.csv",
    "/exports/links.xlsx",
    "/exports/grid.xlsx",
    "/qr/labels/",
    "/qr/labels.pdf",
    "/labels/cables/",
    "/labels/cables.pdf",
]
ADMIN_ONLY_PAGES = ["/grow/", "/grow/pod/"]
HEADING = "DC09 isn't built yet"
SENTENCE = (
    "The catalog has no racks yet. Build DC09 from the standard templates, "
    "then import the link list."
)
VIEWER_TEXT = "An administrator builds it. Ask a DC Catalog administrator."
BUILT = (
    "Built DC09: 46 racks, 192 panels (98 fiber, 94 copper), 768 positions, 6,960 ports. "
    "Next: import the link list on Import."
)
API_ENDPOINTS = ["/api/", "/api/racks/", "/api/panels/", "/api/positions/", "/api/ports/"]
API_ENDPOINTS += ["/api/links/"]


@pytest.fixture
def dc09(settings):
    settings.CATALOG_SITE = "DC09"
    return "DC09"


def text(response) -> str:
    """The page as plain text: tags removed, entities for quotes undone, spaces collapsed."""
    html = response.content.decode()
    html = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    plain = re.sub(r"<[^>]+>", " ", html).replace("&#x27;", "'").replace("&#39;", "'")
    plain = plain.replace("&amp;", "&")
    return re.sub(r"\s+([.,:])", r"\1", re.sub(r"\s+", " ", plain))


def build_form(html: str) -> str | None:
    match = re.search(r'<form[^>]*action="/sites/DC09/build/".*?</form>', html, re.S)
    return match.group(0) if match else None


def assert_admin_page(response):
    html = response.content.decode()
    plain = text(response)
    assert '<header class="topbar"' in html
    assert re.search(r"<h1[^>]*>\s*DC09 isn(?:'|&#x27;|&#39;)t built yet\s*</h1>", html)
    assert SENTENCE in plain
    form = build_form(html)
    assert form, "no build form"
    assert 'method="post"' in form
    assert re.search(r'<input[^>]*name="reason"[^>]*value="Initial DC09 build"', form)
    assert re.search(r"<button[^>]*>\s*Build DC09\s*</button>", form)
    assert VIEWER_TEXT not in plain


def assert_viewer_page(response):
    html = response.content.decode()
    plain = text(response)
    assert '<header class="topbar"' in html
    assert HEADING in plain and SENTENCE in plain and VIEWER_TEXT in plain
    assert build_form(html) is None
    assert not re.search(r"<button[^>]*>\s*Build DC09", html)


# ---------------------------------------------------------------- QA points


def test_s20_qa01_not_built_page(dc09, admin_client, viewer_client):
    for url in SITE_PAGES + ADMIN_ONLY_PAGES:
        response = admin_client.get(url)
        assert response.status_code == 404, url
        assert response["Content-Type"].startswith("text/html"), url
        assert_admin_page(response)
    for url in SITE_PAGES:
        response = viewer_client.get(url)
        assert response.status_code == 404, url
        assert_viewer_page(response)
    for url in ADMIN_ONLY_PAGES:
        assert viewer_client.get(url).status_code == 403, url
    other = admin_client.get("/sites/XX99/")
    assert other.status_code == 404
    assert "isn't built yet" not in text(other)
    assert build_form(other.content.decode()) is None


def test_s20_qa02_home_when_empty(dc09, admin_client, viewer_client):
    response = admin_client.get("/")
    assert response.status_code == 200
    assert_admin_page(response)
    response = viewer_client.get("/")
    assert response.status_code == 200
    assert_viewer_page(response)
    for client in (admin_client, viewer_client):
        assert "added step by step" not in text(client.get("/"))


def test_s20_qa02_home_opens_overview(loaded, admin_client, viewer_client, admin_user):
    for client in (admin_client, viewer_client):
        response = client.get("/")
        assert response.status_code == 302
        assert response["Location"] == "/sites/DC01/"
    signed_out = Client().get("/")
    assert signed_out.status_code == 302
    assert signed_out["Location"].startswith("/sign-in/")
    response = Client().post("/sign-in/", {"username": admin_user.username, "password": PASSWORD})
    assert response.status_code == 302
    assert response["Location"] == "/"


def test_s20_qa03_build_button(dc09, admin_client, viewer_client, admin_user):
    # Refused before anything is built.
    assert admin_client.get("/sites/DC09/build/").status_code == 405
    assert admin_client.post("/sites/XX99/build/", {"reason": "x"}).status_code == 404
    assert viewer_client.post("/sites/DC09/build/", {"reason": "x"}).status_code == 403
    empty = admin_client.post("/sites/DC09/build/", {"reason": "  "})
    assert empty.status_code == 400
    assert "Every catalog change needs a reason." in text(empty)
    assert HEADING in text(empty) and build_form(empty.content.decode())
    assert not Site.objects.filter(code="DC09").exists()
    assert not Change.objects.filter(reason="Initial DC09 build").exists()

    response = admin_client.post("/sites/DC09/build/", {"reason": "Initial DC09 build"})
    assert response.status_code == 302
    assert response["Location"] == "/sites/DC09/"
    site = Site.objects.get(code="DC09")
    rooms = set(Room.objects.filter(site=site).values_list("code", flat=True))
    assert rooms == {"P01", "P02", "P03", "P04", "TR01", "TR02"}
    assert Rack.objects.filter(room__site=site).count() == 46
    changes = Change.objects.filter(reason="Initial DC09 build")
    assert changes.count() == 1
    assert changes.get().user == admin_user
    assert changes.get().action == Change.Action.BUILD_SITE

    overview = admin_client.get("/sites/DC09/")
    assert overview.status_code == 200
    assert BUILT in text(overview)
    assert re.search(r'<a [^>]*href="/import/"[^>]*>\s*Import\s*</a>', overview.content.decode())
    assert admin_client.get("/utilisation/").status_code == 200
    assert admin_client.get("/exports/").status_code == 200
    assert admin_client.get("/").status_code == 302

    again = admin_client.post("/sites/DC09/build/", {"reason": "Initial DC09 build"}, follow=True)
    assert again.redirect_chain[-1][0] == "/sites/DC09/"
    assert "DC09 already exists. Nothing was changed." in text(again)
    assert Rack.objects.filter(room__site__code="DC09").count() == 46
    assert Change.objects.filter(reason="Initial DC09 build").count() == 1


def test_s20_qa04_api(dc09, admin_user, viewer_user):
    _, raw = accounts.issue_api_token(
        actor=admin_user, target=viewer_user, name="NMS sync", reason="Monitoring"
    )
    client = Client(HTTP_AUTHORIZATION=f"Bearer {raw}")
    for url in API_ENDPOINTS:
        response = client.get(url)
        assert response.status_code == 404, url
        assert response.json() == {"detail": "Site DC09 is not built yet."}, url


def test_s20_qa05_nothing_else_changes(loaded, admin_client, viewer_client):
    for url in ("/sites/DC01/", "/utilisation/", "/exports/", "/qr/labels/"):
        response = viewer_client.get(url)
        assert response.status_code == 200, url
        assert "isn't built yet" not in text(response), url
    missing = admin_client.get("/racks/999999/")
    assert missing.status_code == 404
    assert "isn't built yet" not in text(missing)


def test_s20_qa06_docs():
    runbook = (DOCS / "runbook.md").read_text(encoding="utf-8")
    section = runbook.split("## Production build and import", 1)[1].split("\n## ", 1)[0]
    step2 = re.search(r"\n2\. (.*?)(?=\n3\. )", section, re.S).group(1)
    assert "build_site" in step2 and "**Build DC01**" in step2 and "Home" in step2

    guide = (DOCS / "admin-guide.md").read_text(encoding="utf-8")
    grow = guide.split("\n## Grow the site", 1)[1].split("\n## ", 1)[0]
    assert "\n### Empty installation" in grow

    prd = next(DOCS.glob("DC01 Port Mapping Catalog*Product Requirements Document.md"))
    migration = prd.read_text(encoding="utf-8").split("\n## Data migration", 1)[1]
    migration = migration.split("\n## ", 1)[0]
    assert re.search(r"S20.*2026-12-07|2026-12-07.*S20", migration)
