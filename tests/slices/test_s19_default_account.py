"""S19 · Default account: automated QA points S19-QA-01 to S19-QA-06.

Run one point with `pytest -k s19_qa03`. The default account exists only on an installation with
no users, but the shared test database already has users (the loaded DC01's importer). The
`no_users` fixture therefore removes every user inside the test's own transaction, which is
rolled back afterwards; foreign-key checks are paused for that one delete only.
"""

from __future__ import annotations

from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command
from django.db import connection
from django.test import Client

from apps.accounts import services
from apps.accounts.models import AccountEvent, User
from tests.slices.test_s10_qr import Page

pytestmark = pytest.mark.django_db

ROOT = Path(__file__).resolve().parents[2]
CREATED = (
    "Created the default administrator admin (password: admin). "
    "Sign in and change the password now."
)
EXISTS = "Users exist; no default account created."
WARNING = (
    "The default administrator account (admin) still has its starting password. "
    "Sign in and change it now."
)
NEW_PASSWORD = "Rack-Room-2026x"


@pytest.fixture
def no_users(db):
    """An installation with no users yet (inside this test's transaction only)."""
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL session_replication_role = replica")
        cursor.execute("DELETE FROM accounts_user")
        cursor.execute("SET LOCAL session_replication_role = origin")
    assert not User.objects.exists()


def ensure() -> str:
    out = StringIO()
    call_command("ensure_default_admin", stdout=out)
    return out.getvalue().strip()


def default_events():
    return AccountEvent.objects.filter(event_type="user_created", detail__default=True)


def test_s19_qa01_the_default_account_once(no_users, django_user_model):
    assert ensure() == CREATED
    admin = User.objects.get(username="admin")
    assert admin.full_name == "Default Administrator"
    assert admin.role == User.Role.ADMINISTRATOR
    assert admin.is_active and admin.must_change_password
    assert admin.check_password("admin")
    assert admin.password != "admin" and admin.password.startswith(("pbkdf2_", "argon2", "scrypt"))
    (event,) = default_events()
    assert event.actor is None and event.target == admin
    assert event.detail == {"default": True}

    assert ensure() == EXISTS
    assert User.objects.count() == 1
    assert default_events().count() == 1

    # The admin changed its password: a later start leaves it alone.
    admin.set_password(NEW_PASSWORD)
    admin.must_change_password = False
    admin.save()
    assert ensure() == EXISTS
    admin.refresh_from_db()
    assert admin.check_password(NEW_PASSWORD) and not admin.must_change_password


def test_s19_qa01_not_with_other_users(no_users):
    services.create_user(actor=None, full_name="Tech Viewer", username="tech.viewer", role="viewer")
    assert ensure() == EXISTS
    assert not User.objects.filter(username="admin").exists()
    assert not default_events().exists()


def test_s19_qa01_not_on_the_shared_database(db):
    # The test database has users already (as an existing installation does).
    if not User.objects.exists():
        services.create_user(actor=None, full_name="Someone", username="someone", role="viewer")
    before = User.objects.count()
    assert ensure() == EXISTS
    assert User.objects.count() == before


# ---------------------------------------------------------------- start-up and sign-in

SET_PASSWORD = "/account/set-password/"


def sign_in(client: Client, password: str = "admin"):
    return client.post("/sign-in/", {"username": "admin", "password": password})


def test_s19_qa02_runs_on_start():
    script = (ROOT / "docker" / "entrypoint.sh").read_text(encoding="utf-8")
    branch = script.split('if [ "${1:-}" = "gunicorn" ]; then', 1)[1].split("fi", 1)[0]
    lines = [line.strip() for line in branch.splitlines() if line.strip().startswith("python")]
    assert lines == [
        "python manage.py migrate --noinput",
        "python manage.py ensure_default_admin",
        "python manage.py collectstatic --noinput --verbosity 0",
    ]


def test_s19_qa03_first_sign_in_forces_a_new_password(no_users):
    ensure()
    client = Client()
    response = sign_in(client)
    assert response.status_code == 302
    assert response["Location"].startswith(SET_PASSWORD)
    for url in ("/", "/racks/", "/users/", "/exports/"):
        blocked = client.get(url)
        assert blocked.status_code == 302, url
        assert blocked["Location"].startswith(SET_PASSWORD), url
    api = client.get("/api/racks/")
    assert api.status_code == 403
    assert api.json() == {"detail": "Set a new password before using the API."}
    for weak in ("admin", "short-pass1", "123456789012"):
        refused = client.post(SET_PASSWORD, {"new_password1": weak, "new_password2": weak})
        assert refused.status_code == 200, weak
        assert 'class="field-error"' in refused.content.decode(), weak
        assert User.objects.get(username="admin").check_password("admin"), weak
    done = client.post(SET_PASSWORD, {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD})
    assert done.status_code == 302
    assert client.get(done["Location"], follow=True).status_code == 200
    admin = User.objects.get(username="admin")
    assert not admin.must_change_password and admin.check_password(NEW_PASSWORD)
    assert AccountEvent.objects.filter(event_type="password_changed", target=admin).exists()
    fresh = Client()
    assert sign_in(fresh).status_code == 200  # the starting password no longer works
    assert sign_in(Client(), NEW_PASSWORD).status_code == 302


def test_s19_qa04_warning_on_the_sign_in_page(no_users):
    page = Page(Client().get("/sign-in/").content.decode())
    assert not page.having("data-default-admin")  # no default account yet
    ensure()
    page = Page(Client().get("/sign-in/").content.decode())
    (warning,) = page.having("data-default-admin")
    # The parser joins text nodes with spaces: "( admin )" is "(admin)" on the page.
    text = warning["text"].replace("( ", "(").replace(" )", ")")
    assert text == f"! {WARNING}"
    assert warning["attrs"]["role"] == "status"
    assert 'class="form-error-mark" aria-hidden="true">!</span>' in page.html

    admin = User.objects.get(username="admin")
    services.set_active(actor=None, target=admin, active=False)
    assert not Page(Client().get("/sign-in/").content.decode()).having("data-default-admin")
    services.set_active(actor=None, target=admin, active=True)
    assert Page(Client().get("/sign-in/").content.decode()).having("data-default-admin")

    admin.set_password(NEW_PASSWORD)
    admin.must_change_password = False
    admin.save()
    assert not Page(Client().get("/sign-in/").content.decode()).having("data-default-admin")


def test_s19_qa04_no_warning_for_create_admin(no_users):
    call_command("create_admin", username="first.admin", full_name="First Admin", stdout=StringIO())
    assert ensure() == EXISTS
    assert not Page(Client().get("/sign-in/").content.decode()).having("data-default-admin")


def test_s19_qa05_lockout_applies(no_users):
    from apps.accounts.views import LOCKED_MESSAGE

    ensure()
    for _ in range(5):
        assert sign_in(Client(), "wrong-password").status_code == 200
    locked = sign_in(Client())
    assert locked.status_code == 200
    assert LOCKED_MESSAGE in locked.content.decode().replace("&#x27;", "'")
    other = services.create_user(
        actor=None, full_name="Other", username="other.admin", role="administrator"
    )[0]
    services.unlock(actor=other, target=User.objects.get(username="admin"))
    again = sign_in(Client())
    assert again.status_code == 302
    assert again["Location"].startswith(SET_PASSWORD)


def test_s19_qa06_docs():
    runbook = (ROOT / "docs" / "runbook.md").read_text(encoding="utf-8")
    section = runbook.split("## Administrators", 1)[1].split("\n## ", 1)[0]
    for words in ("`admin` / `admin`", "new password", "disable `admin`", "create_admin"):
        assert words in section, words
    guide = (ROOT / "docs" / "admin-guide.md").read_text(encoding="utf-8")
    users = guide.split("## Users and roles", 1)[1].split("\n## ", 1)[0]
    assert "### Default account" in users
    prd = next((ROOT / "docs").glob("DC01 Port Mapping Catalog*Requirements Document.md"))
    roles = prd.read_text(encoding="utf-8").split("## Users and roles", 1)[1].split("\n## ", 1)[0]
    assert "S19" in roles and "2026-12-04" in roles
