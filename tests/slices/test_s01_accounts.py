"""S01 · Accounts and roles: automated QA points S01-QA-01 to S01-QA-23.

Run one point with `pytest -k s01_qa05`. Fixture users come from tests/conftest.py.
"""

from __future__ import annotations

import re
from datetime import timedelta
from io import StringIO

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver, resolve
from django.utils import timezone

from apps.accounts import services
from apps.accounts.models import AccountEvent, SignInThrottle
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db

User = get_user_model()

ERROR_RE = re.compile(r'<p class="form-error"[^>]*>.*?</p>', re.S)
TEMP_RE = re.compile(r'<code class="temp-password"[^>]*>([^<]+)</code>')


# ---------------------------------------------------------------- helpers


def sign_in(client: Client, username: str, password: str, next_url: str = ""):
    data = {"username": username, "password": password}
    if next_url:
        data["next"] = next_url
    return client.post("/sign-in/", data)


def error_html(response) -> str:
    match = ERROR_RE.search(response.content.decode())
    assert match, "no error message on the page"
    return re.sub(r"\s+", " ", match.group(0))


def events(event_type: str, **filters) -> int:
    return AccountEvent.objects.filter(event_type=event_type, **filters).count()


def temp_password(response) -> str:
    match = TEMP_RE.search(response.content.decode())
    assert match, "no temporary password shown"
    return match.group(1).strip()


def row_html(response, username: str) -> str:
    html = response.content.decode()
    match = re.search(rf"<tr[^>]*data-username=\"{re.escape(username)}\".*?</tr>", html, re.S)
    assert match, f"no row for {username}"
    return re.sub(r"\s+", " ", match.group(0))


def lock(username: str) -> None:
    client = Client()
    for _ in range(5):
        sign_in(client, username, "Wrong-password-000")


def all_routes():
    """Yield (url, pattern) for every URL pattern, with sample values for converters."""

    def walk(patterns, prefix):
        for entry in patterns:
            if isinstance(entry, URLResolver):
                yield from walk(entry.url_patterns, prefix + str(entry.pattern))
            elif isinstance(entry, URLPattern):
                yield prefix + str(entry.pattern), entry

    for route, pattern in walk(get_resolver().url_patterns, ""):
        url = "/" + re.sub(r"<int:\w+>", "1", re.sub(r"<(?:str|slug|uuid|path):\w+>", "x", route))
        yield url, pattern


def model_counts() -> dict[str, int]:
    return {m._meta.label: m.objects.count() for m in apps.get_models()}


# ---------------------------------------------------------------- QA points


def test_s01_qa01_custom_user_model_with_two_roles(make_user):
    assert User._meta.label == "accounts.User"
    assert {value for value, _ in User.Role.choices} == {"viewer", "administrator"}
    plain = User.objects.create_user(username="new.person", password=PASSWORD)
    assert plain.role == "viewer"
    assert plain.must_change_password is True
    make_user("tech.viewer")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(username="Tech.Viewer", password=PASSWORD)


def test_s01_qa02_sign_in_required_by_default(client):
    for path in ("/", "/users/"):
        response = client.get(path)
        assert response.status_code == 302
        assert response["Location"].startswith("/sign-in/?next=")
        assert path in response["Location"]
    assert client.get("/health/").status_code == 200
    assert client.get("/sign-in/").status_code == 200


def test_s01_qa03_successful_sign_in(client, viewer_user):
    response = sign_in(client, "tech.viewer", PASSWORD)
    assert response.status_code == 302
    assert response["Location"] == "/"
    viewer_user.refresh_from_db()
    assert viewer_user.last_login is not None
    assert events("sign_in", target=viewer_user) == 1


def test_s01_qa04_failure_message_is_generic_and_counts_down(viewer_user):
    real, ghost = Client(), Client()
    for left in (4, 3, 2, 1):
        word = "attempt" if left == 1 else "attempts"
        expected = (
            f"Wrong username or password. {left} {word} left before the account locks "
            "for 15 minutes."
        )
        real_error = error_html(sign_in(real, "tech.viewer", "Wrong-password-000"))
        ghost_error = error_html(sign_in(ghost, "nobody.here", "Wrong-password-000"))
        assert expected in real_error
        assert real_error == ghost_error


def test_s01_qa05_lockout_for_15_minutes_after_5_failures(viewer_user, monkeypatch):
    client = Client()
    for _ in range(5):
        sign_in(client, "tech.viewer", "Wrong-password-000")
    response = sign_in(client, "tech.viewer", PASSWORD)
    assert response.status_code == 200
    assert "locked for 15 minutes" in error_html(response)
    assert events("locked", username="tech.viewer") == 1

    locked_at = SignInThrottle.objects.get(username="tech.viewer").locked_until - timedelta(
        minutes=15
    )
    monkeypatch.setattr(services, "_now", lambda: locked_at + timedelta(minutes=14, seconds=59))
    response = sign_in(client, "tech.viewer", PASSWORD)
    assert response.status_code == 200
    assert "locked for 15 minutes" in error_html(response)

    monkeypatch.setattr(services, "_now", lambda: locked_at + timedelta(minutes=15, seconds=1))
    response = sign_in(client, "tech.viewer", PASSWORD)
    assert response.status_code == 302
    assert SignInThrottle.objects.get(username="tech.viewer").failures == 0

    ghost = Client()
    for _ in range(5):
        sign_in(ghost, "nobody.here", "Wrong-password-000")
    monkeypatch.setattr(services, "_now", timezone.now)
    assert "locked for 15 minutes" in error_html(sign_in(ghost, "nobody.here", "Anything-1234"))


def test_s01_qa06_sign_out(viewer_client, viewer_user):
    assert viewer_client.get("/sign-out/").status_code == 405
    assert viewer_client.get("/racks/").status_code == 200
    response = viewer_client.post("/sign-out/")
    assert response.status_code == 302
    assert viewer_client.get("/racks/").status_code == 302
    assert events("sign_out", target=viewer_user) == 1


def test_s01_qa07_password_rules(make_user):
    user = make_user("val.user", password="Initial-Temp-Pass-1")
    for bad in ("Short-pw-11", "password1234", "123456789012", "Initial-Temp-Pass-1"):
        with pytest.raises(ValidationError):
            validate_password(bad, user)
    validate_password("Correct-Horse-42", user)

    client = Client()
    client.force_login(user)
    response = client.post(
        "/account/password/",
        {
            "old_password": "Initial-Temp-Pass-1",
            "new_password1": "Short-pw-11",
            "new_password2": "Short-pw-11",
        },
    )
    assert response.status_code == 200
    assert "at least 12 characters" in response.content.decode()


def test_s01_qa08_passwords_stored_hashed(make_user):
    user = make_user("hash.check", password="Correct-Horse-42")
    user.refresh_from_db()
    assert user.password.startswith("pbkdf2_sha256$")
    assert "Correct-Horse-42" not in user.password
    assert user.check_password("Correct-Horse-42")


def test_s01_qa09_temporary_password_must_be_changed(make_user):
    user = make_user("first.timer", must_change_password=True)
    client = Client()
    response = sign_in(client, "first.timer", PASSWORD)
    assert response.status_code == 302
    assert response["Location"].startswith("/account/set-password/")
    for path in ("/", "/users/"):
        response = client.get(path)
        assert response.status_code == 302
        assert response["Location"].startswith("/account/set-password/")
    response = client.post(
        "/account/set-password/",
        {"new_password1": "Brand-New-Pass-77", "new_password2": "Brand-New-Pass-77"},
    )
    assert response.status_code == 302
    user.refresh_from_db()
    assert user.must_change_password is False
    assert user.check_password("Brand-New-Pass-77")
    assert client.get("/racks/").status_code == 200
    assert events("password_changed", target=user) == 1


def test_s01_qa10_deep_link_kept_through_sign_in(admin_user, make_user):
    deep = "/users/?status=locked"
    client = Client()
    response = client.get(deep)
    assert response.status_code == 302
    assert response["Location"] == "/sign-in/?next=/users/%3Fstatus%3Dlocked"
    response = sign_in(client, "abiy.admin", PASSWORD, next_url=deep)
    assert response["Location"] == deep

    make_user("new.admin", role="administrator", must_change_password=True)
    client = Client()
    response = sign_in(client, "new.admin", PASSWORD, next_url=deep)
    assert response["Location"] == "/account/set-password/?next=/users/%3Fstatus%3Dlocked"
    response = client.post(
        "/account/set-password/",
        {"new_password1": "Brand-New-Pass-77", "new_password2": "Brand-New-Pass-77", "next": deep},
    )
    assert response["Location"] == deep

    client = Client()
    response = sign_in(client, "abiy.admin", PASSWORD, next_url="https://evil.example/")
    assert response["Location"] == "/"


def test_s01_qa11_idle_timeout_30_minutes(settings, viewer_client):
    assert settings.SESSION_COOKIE_AGE == 1800
    assert settings.SESSION_SAVE_EVERY_REQUEST is True

    key = viewer_client.session.session_key
    Session.objects.filter(session_key=key).update(
        expire_date=timezone.now() + timedelta(minutes=1)
    )
    assert viewer_client.get("/racks/").status_code == 200
    expiry = Session.objects.get(session_key=key).expire_date
    assert expiry > timezone.now() + timedelta(minutes=29)

    Session.objects.filter(session_key=key).update(
        expire_date=timezone.now() - timedelta(seconds=1)
    )
    response = viewer_client.get("/users/")
    assert response.status_code == 302
    assert response["Location"] == "/sign-in/?next=/users/"


def test_s01_qa12_htmx_request_on_expired_session(client):
    response = client.get("/", headers={"HX-Request": "true"})
    assert response.status_code == 401
    assert response["HX-Redirect"] == "/sign-in/?next=/"
    assert response.content == b""


ALLOWED_VIEWER_WRITES = {
    "accounts:sign_in",
    "accounts:sign_out",
    "accounts:set_password",
    "accounts:change_password",
}


def test_s01_qa13_viewer_cannot_change_any_data(viewer_client, admin_user):
    routes = list(all_routes())
    admin_only = [url for url, p in routes if getattr(p.callback, "admin_required", False)]
    assert "/users/" in admin_only and len(admin_only) >= 7

    before = model_counts()
    for url, _pattern in routes:
        if resolve(url).view_name in ALLOWED_VIEWER_WRITES:
            continue
        response = viewer_client.post(url, {"role": "administrator", "confirm": "yes"})
        assert response.status_code == 403, f"POST {url} -> {response.status_code}"
        for method in ("put", "patch", "delete"):
            response = getattr(viewer_client, method)(url)
            assert response.status_code == 403, f"{method.upper()} {url} -> {response.status_code}"
    for url in admin_only:
        assert viewer_client.get(url).status_code == 403, url
    assert model_counts() == before
    assert User.objects.get(username="tech.viewer").role == "viewer"


def test_s01_qa14_create_user_with_temporary_password_shown_once(admin_client, admin_user):
    response = admin_client.post(
        "/users/new/",
        {"full_name": "Contractor One", "username": "contractor.one", "role": "viewer"},
    )
    assert response.status_code == 200
    password = temp_password(response)
    assert len(password) == 16
    assert password not in admin_client.get("/users/").content.decode()

    user = User.objects.get(username="contractor.one")
    assert user.full_name == "Contractor One"
    assert user.role == "viewer"
    assert user.must_change_password is True
    response = sign_in(Client(), "contractor.one", password)
    assert response["Location"].startswith("/account/set-password/")
    assert events("user_created", target=user, actor=admin_user) == 1


def test_s01_qa15_change_role(admin_client, viewer_user):
    tech = Client()
    tech.force_login(viewer_user)
    response = admin_client.post(f"/users/{viewer_user.pk}/role/", {"role": "administrator"})
    assert response.status_code == 302
    assert tech.get("/users/").status_code == 200
    response = admin_client.post(
        f"/users/{viewer_user.pk}/role/", {"role": "viewer", "confirm": "yes"}
    )
    assert response.status_code == 302
    assert tech.get("/users/").status_code == 403
    event = AccountEvent.objects.filter(event_type="role_changed", target=viewer_user).first()
    assert event.detail == {"from": "administrator", "to": "viewer"}
    assert events("role_changed", target=viewer_user) == 2


def test_s01_qa16_reset_password(admin_client, viewer_user):
    tech = Client()
    tech.force_login(viewer_user)
    lock("tech.viewer")
    response = admin_client.post(f"/users/{viewer_user.pk}/reset-password/")
    assert response.status_code == 200
    password = temp_password(response)
    assert len(password) == 16

    viewer_user.refresh_from_db()
    assert viewer_user.must_change_password is True
    assert tech.get("/racks/").status_code == 302
    assert not SignInThrottle.objects.filter(
        username="tech.viewer", locked_until__isnull=False
    ).exists()
    assert sign_in(Client(), "tech.viewer", PASSWORD).status_code == 200
    response = sign_in(Client(), "tech.viewer", password)
    assert response["Location"].startswith("/account/set-password/")
    assert events("password_reset", target=viewer_user) == 1


def test_s01_qa17_disable_and_enable(admin_client, viewer_user):
    tech = Client()
    tech.force_login(viewer_user)
    assert admin_client.post(f"/users/{viewer_user.pk}/disable/").status_code == 302
    assert tech.get("/racks/").status_code == 302
    response = sign_in(Client(), "tech.viewer", PASSWORD)
    assert response.status_code == 200
    assert "Wrong username or password." in error_html(response)

    assert admin_client.post(f"/users/{viewer_user.pk}/enable/").status_code == 302
    assert sign_in(Client(), "tech.viewer", PASSWORD).status_code == 302
    assert events("disabled", target=viewer_user) == 1
    assert events("enabled", target=viewer_user) == 1


def test_s01_qa18_unlock(admin_client, viewer_user):
    lock("tech.viewer")
    assert "Locked (15 min)" in row_html(admin_client.get("/users/"), "tech.viewer")
    assert admin_client.post(f"/users/{viewer_user.pk}/unlock/").status_code == 302
    assert "Active" in row_html(admin_client.get("/users/"), "tech.viewer")
    assert sign_in(Client(), "tech.viewer", PASSWORD).status_code == 302
    assert events("unlocked", target=viewer_user) == 1


def test_s01_qa19_administrator_count_rules(admin_client, admin_user, second_admin):
    response = admin_client.post(f"/users/{second_admin.pk}/disable/")
    assert response.status_code == 200
    assert "This leaves 1 administrator" in response.content.decode()
    second_admin.refresh_from_db()
    assert second_admin.is_active is True

    response = admin_client.post(f"/users/{second_admin.pk}/role/", {"role": "viewer"})
    assert "This leaves 1 administrator" in response.content.decode()
    second_admin.refresh_from_db()
    assert second_admin.role == "administrator"

    response = admin_client.post(f"/users/{second_admin.pk}/disable/", {"confirm": "yes"})
    assert response.status_code == 302
    second_admin.refresh_from_db()
    assert second_admin.is_active is False

    for url, data in (
        (f"/users/{admin_user.pk}/disable/", {"confirm": "yes"}),
        (f"/users/{admin_user.pk}/role/", {"role": "viewer", "confirm": "yes"}),
    ):
        response = admin_client.post(url, data)
        assert response.status_code == 400
        assert "your own account" in response.content.decode()
    admin_user.refresh_from_db()
    assert admin_user.is_active and admin_user.role == "administrator"

    allowed, needs_confirm, message = services.check_admin_change(
        actor=second_admin, target=admin_user, disabling=True
    )
    assert not allowed and "no administrator" in message


def test_s01_qa20_users_list_shows_states_as_text(admin_client, make_user):
    make_user("must.change", must_change_password=True)
    make_user("locked.out")
    make_user("gone.away", is_active=False)
    lock("locked.out")
    response = admin_client.get("/users/")
    assert "Active" in row_html(response, "abiy.admin")
    assert "ADMIN" in row_html(response, "abiy.admin")
    assert "Must change password" in row_html(response, "must.change")
    assert "Locked (15 min)" in row_html(response, "locked.out")
    assert "Disabled" in row_html(response, "gone.away")
    assert "VIEWER" in row_html(response, "gone.away")
    assert "—" in row_html(response, "gone.away")

    html = admin_client.get("/users/?status=locked").content.decode()
    assert 'data-username="locked.out"' in html
    assert 'data-username="abiy.admin"' not in html


def test_s01_qa21_every_account_event_is_recorded(admin_client, admin_user, make_user):
    viewer = make_user("ev.viewer")
    newbie = make_user("ev.newbie", must_change_password=True)

    def delta(event_type, action):
        before = events(event_type)
        action()
        assert events(event_type) - before == 1, event_type

    client = Client()
    delta("sign_in_failed", lambda: sign_in(client, "ev.viewer", "Wrong-password-000"))
    delta("sign_in", lambda: sign_in(client, "ev.viewer", PASSWORD))
    delta("sign_out", lambda: client.post("/sign-out/"))
    for _ in range(4):
        sign_in(client, "lock.me", "Wrong-password-000")
    delta("locked", lambda: sign_in(client, "lock.me", "Wrong-password-000"))
    newbie_client = Client()
    newbie_client.force_login(newbie)
    delta(
        "password_changed",
        lambda: newbie_client.post(
            "/account/set-password/",
            {"new_password1": "Brand-New-Pass-77", "new_password2": "Brand-New-Pass-77"},
        ),
    )
    delta(
        "user_created",
        lambda: admin_client.post(
            "/users/new/", {"full_name": "Ev Created", "username": "ev.created", "role": "viewer"}
        ),
    )
    delta(
        "role_changed",
        lambda: admin_client.post(f"/users/{viewer.pk}/role/", {"role": "administrator"}),
    )
    delta("password_reset", lambda: admin_client.post(f"/users/{viewer.pk}/reset-password/"))
    delta("disabled", lambda: admin_client.post(f"/users/{newbie.pk}/disable/"))
    delta("enabled", lambda: admin_client.post(f"/users/{newbie.pk}/enable/"))
    lock("ev.newbie")
    delta("unlocked", lambda: admin_client.post(f"/users/{newbie.pk}/unlock/"))

    event = AccountEvent.objects.first()
    event.detail = {"changed": True}
    with pytest.raises(ValueError):
        event.save()
    with pytest.raises(ValueError):
        event.delete()
    assert not [url for url, _ in all_routes() if "event" in url]


def test_s01_qa22_first_administrator_from_command_line():
    out = StringIO()
    call_command(
        "create_admin", "--username", "first.admin", "--full-name", "First Admin", stdout=out
    )
    user = User.objects.get(username="first.admin")
    assert user.role == "administrator"
    assert user.is_active and user.must_change_password
    assert user.full_name == "First Admin"
    shown = re.findall(r"Temporary password[^:]*:\s*(\S+)", out.getvalue())
    assert len(shown) == 1 and len(shown[0]) == 16
    assert user.check_password(shown[0])

    with pytest.raises(CommandError):
        call_command("create_admin", "--username", "First.Admin", "--full-name", "X", stdout=out)
    assert User.objects.filter(username__iexact="first.admin").count() == 1


def test_s01_qa23_top_bar_shows_role_and_admin_link(admin_client, viewer_client):
    html = admin_client.get("/racks/").content.decode()
    topbar = html.split('<header class="topbar"', 1)[1].split("</header>", 1)[0]
    assert "ADMIN" in topbar
    assert ">AA<" in topbar
    assert 'action="/sign-out/"' in topbar
    assert re.search(r'<a [^>]*href="/users/"[^>]*>\s*Admin\s*</a>', topbar)

    html = viewer_client.get("/racks/").content.decode()
    topbar = html.split('<header class="topbar"', 1)[1].split("</header>", 1)[0]
    assert "VIEWER" in topbar
    assert 'href="/users/"' not in topbar
