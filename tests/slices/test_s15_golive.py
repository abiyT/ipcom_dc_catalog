"""S15 · Go-live hardening: automated QA points S15-QA-01 to S15-QA-13.

Run one point with `pytest -k s15_qa05`. QA-02, QA-07 and QA-08 are scripts (see the plan and
docs/QA.md); their tests here only check the files they rely on.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, override_settings
from django.urls import reverse

from apps.accounts import services, totp
from apps.accounts.models import AccountEvent
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db

ROOT = Path(__file__).resolve().parents[2]
User = get_user_model()

RFC_SECRET = totp.base64.b32encode(b"12345678901234567890").decode()


# ---------------------------------------------------------------- helpers


def text(response) -> str:
    html = response.content.decode()
    html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S)
    plain = re.sub(r"<[^>]+>", " ", html)
    for entity, char in (("&#x27;", "'"), ("&quot;", '"'), ("&amp;", "&"), ("&lt;", "<")):
        plain = plain.replace(entity, char)
    return re.sub(r"\s+", " ", plain).strip()


def events(event_type: str, **filters) -> int:
    return AccountEvent.objects.filter(event_type=event_type, **filters).count()


def turn_on(user) -> str:
    """Two-step sign-in on for `user`, through the service; returns the secret."""
    secret = totp.new_secret()
    # Use the previous step, so the test's own "current" code is still unused.
    assert services.turn_on_two_step(
        user=user, secret=secret, code=totp.code(secret, time.time() - 30)
    )
    return secret


def password_step(client: Client, username: str, next_url: str = ""):
    data = {"username": username, "password": PASSWORD}
    if next_url:
        data["next"] = next_url
    return client.post("/sign-in/", data)


def code_step(client: Client, code: str):
    return client.post("/sign-in/", {"step": "code", "code": code})


def settings_with(env: dict) -> dict:
    """config.settings imported in a fresh Python with `env` added; selected values back."""
    program = (
        "import json, config.settings as s; "
        "print(json.dumps({k: getattr(s, k, None) for k in ("
        "'SESSION_COOKIE_SECURE', 'CSRF_COOKIE_SECURE', 'SECURE_SSL_REDIRECT', "
        "'SECURE_HSTS_SECONDS', 'SECURE_HSTS_INCLUDE_SUBDOMAINS', 'SECURE_HSTS_PRELOAD', "
        "'SECURE_REDIRECT_EXEMPT')}))"
    )
    full = {**os.environ, "DJANGO_SECRET_KEY": "s15-test-" + "x" * 50, **env}
    out = subprocess.run(
        [sys.executable, "-c", program], cwd=ROOT, env=full, capture_output=True, text=True
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


# ---------------------------------------------------------------- QA-01 deployment settings


def test_s15_qa01_https_settings(db):
    on = settings_with({"DJANGO_HTTPS": "1", "DJANGO_DEBUG": "0"})
    assert on["SESSION_COOKIE_SECURE"] is True
    assert on["CSRF_COOKIE_SECURE"] is True
    assert on["SECURE_SSL_REDIRECT"] is True
    assert on["SECURE_HSTS_SECONDS"] == 31536000
    assert on["SECURE_REDIRECT_EXEMPT"] == [r"^health/$"]
    off = settings_with({"DJANGO_HTTPS": "0", "DJANGO_DEBUG": "1"})
    assert not off["SESSION_COOKIE_SECURE"]
    assert not off["SECURE_SSL_REDIRECT"]
    assert not off["SECURE_HSTS_SECONDS"]

    secure = {k: v for k, v in on.items() if v is not None}
    # SecurityMiddleware reads its settings when it is built, so each case uses a new client.
    client = Client()
    with override_settings(**secure):
        plain = client.get("/sign-in/", headers={"X-Forwarded-Proto": "http"})
        assert plain.status_code == 301
        assert plain["Location"].startswith("https://")
        assert plain["Location"].endswith("/sign-in/")
        health = client.get("/health/", headers={"X-Forwarded-Proto": "http"})
        assert health.status_code == 200
        https = client.get("/sign-in/", headers={"X-Forwarded-Proto": "https"})
        assert https.status_code == 200
        assert https["Strict-Transport-Security"].startswith("max-age=31536000")
    development = Client().get("/sign-in/", headers={"X-Forwarded-Proto": "http"})
    assert development.status_code == 200
    assert "Strict-Transport-Security" not in development


def test_s15_qa01_https_files():
    """The files QA-02 (the HTTPS server stack) uses."""
    template = (ROOT / "docker" / "nginx" / "https.conf.template").read_text(encoding="utf-8")
    for needle in (
        "listen 443 ssl;",
        "ssl_certificate /etc/nginx/certs/cert.pem;",
        "ssl_certificate_key /etc/nginx/certs/key.pem;",
        "ssl_protocols TLSv1.2 TLSv1.3;",
        "return 301 https://$host:${HTTPS_PORT}$request_uri;",
        "proxy_set_header Host $http_host;",
        "proxy_set_header X-Forwarded-Proto $scheme;",
    ):
        assert needle in template, needle
    for script in ("make_test_cert.sh", "https_check.py"):
        assert (ROOT / "scripts" / script).is_file(), script
    assert "certs/" in (ROOT / ".gitignore").read_text(encoding="utf-8")


# ---------------------------------------------------------------- QA-03 time-based codes


def test_s15_qa03_codes():
    assert totp.code(RFC_SECRET, 59) == "287082"
    assert totp.code(RFC_SECRET, 1111111109) == "081804"
    assert totp.code(RFC_SECRET, 1234567890) == "005924"
    now = 1234567890
    assert totp.verify(RFC_SECRET, totp.code(RFC_SECRET, now - 30), at=now) is not None
    assert totp.verify(RFC_SECRET, totp.code(RFC_SECRET, now + 30), at=now) is not None
    assert totp.verify(RFC_SECRET, totp.code(RFC_SECRET, now - 60), at=now) is None
    assert totp.verify(RFC_SECRET, totp.code(RFC_SECRET, now + 60), at=now) is None
    step = totp.verify(RFC_SECRET, "005924", at=now)
    assert step == now // 30
    assert totp.verify(RFC_SECRET, "005924", at=now, last_step=step) is None

    secret = totp.new_secret()
    assert re.fullmatch(r"[A-Z2-7]{32}", secret)
    uri = totp.provisioning_uri(secret, "abiy.admin")
    assert uri == (f"otpauth://totp/DC%20Catalog:abiy.admin?secret={secret}&issuer=DC%20Catalog")


# ---------------------------------------------------------------- QA-04 turn on and off


def test_s15_qa04_turn_on_and_off(admin_client, admin_user, viewer_client):
    url = reverse("accounts:two_step")
    page = admin_client.get(url)
    assert page.status_code == 200
    assert "Two-step sign-in: off" in text(page)
    html = page.content.decode()
    svg = re.search(r"<svg[^>]*>", html).group(0)
    # The QR code scales to its box: a viewBox, no fixed width or height (it was cropped).
    assert re.search(r'viewBox="0 0 (\d+) \1"', svg), svg
    assert " width=" not in svg and " height=" not in svg, svg
    secret = admin_client.session["two_step_setup"]
    assert totp.grouped(secret) in html

    wrong = admin_client.post(url, {"code": "000000" if totp.code(secret) != "000000" else "1"})
    assert wrong.status_code == 400
    assert "That code didn't match. Check the time on your phone and try again." in text(wrong)
    admin_user.refresh_from_db()
    assert not admin_user.two_step_on

    right = admin_client.post(url, {"code": totp.code(secret)}, follow=True)
    assert "Two-step sign-in is on." in text(right)
    assert "Two-step sign-in: on" in text(right)
    admin_user.refresh_from_db()
    assert admin_user.two_step_on and admin_user.totp_secret == secret
    assert events("two_step_on", target=admin_user) == 1

    reused = admin_client.post(url, {"code": totp.code(secret)})
    assert reused.status_code == 400  # the same step can't be used twice
    admin_user.refresh_from_db()
    admin_user.totp_last_step -= 1  # as if the next 30 seconds had passed
    admin_user.save(update_fields=["totp_last_step"])
    off = admin_client.post(url, {"code": totp.code(secret)}, follow=True)
    assert "Two-step sign-in is off." in text(off)
    admin_user.refresh_from_db()
    assert not admin_user.two_step_on and admin_user.totp_secret == ""
    assert events("two_step_off", target=admin_user) == 1

    assert viewer_client.get(url).status_code == 403
    assert viewer_client.post(url, {"code": "123456"}).status_code == 403


# ---------------------------------------------------------------- QA-05 second sign-in step


def test_s15_qa05_second_step(loaded, admin_user):
    from apps.catalog.models import Rack

    it07 = Rack.objects.get(room__code="P03", code="IT07")
    next_url = f"/r/{it07.pk}/"
    secret = turn_on(admin_user)

    client = Client()
    first = password_step(client, "abiy.admin", next_url)
    assert first.status_code == 302 and first["Location"] == reverse("accounts:sign_in_code")
    assert "_auth_user_id" not in client.session
    page = client.get(first["Location"])
    assert page.status_code == 200
    assert "Two-step sign-in" in text(page)
    assert "Enter the 6-digit code from your authenticator app." in text(page)
    assert client.get(next_url).status_code == 302  # still signed out
    done = code_step(client, totp.code(secret))
    assert done.status_code == 302 and done["Location"] == next_url
    assert client.get(next_url).status_code == 200

    wrong = totp.code(secret, time.time() + 600)
    client = Client()
    password_step(client, "abiy.admin")
    for left in (4, 3, 2, 1):
        answer = code_step(client, wrong)
        assert answer.status_code == 400
        word = "attempt" if left == 1 else "attempts"
        assert f"Wrong code. {left} {word} left before the account locks for 15 minutes." in (
            text(answer)
        )
    assert events("two_step_failed", target=admin_user) == 4
    locked = code_step(client, wrong)
    assert "Too many failed attempts. This account is locked for 15 minutes." in text(locked)
    assert services.locked_until("abiy.admin") is not None
    services.clear_failures("abiy.admin")

    client = Client()
    password_step(client, "abiy.admin")
    pending = client.session["two_step"]
    pending["at"] -= 6 * 60
    session = client.session
    session["two_step"] = pending
    session.save()
    late = code_step(client, totp.code(secret, time.time() + 30))
    assert late.status_code == 400
    assert "Sign-in took too long. Start again." in text(late)
    assert "_auth_user_id" not in client.session


def test_s15_qa05_others_unchanged(make_user, viewer_user):
    make_user("second.admin", role="administrator")
    for username in ("second.admin", "tech.viewer"):
        client = Client()
        response = password_step(client, username)
        assert response.status_code == 302
        assert response["Location"] != reverse("accounts:sign_in_code")
        assert "_auth_user_id" in client.session


# ---------------------------------------------------------------- QA-06 users page and reset


def test_s15_qa06_users_page_and_reset(admin_user, second_admin, viewer_user):
    turn_on(admin_user)
    second = Client()
    second.force_login(second_admin)
    users = second.get(reverse("accounts:users")).content.decode()
    assert '<th scope="col">2FA</th>' in users

    def cell(username):
        row = re.search(rf'<tr[^>]*data-username="{re.escape(username)}".*?</tr>', users, re.S)
        return re.search(r"<td data-two-step>(.*?)</td>", row.group(0)).group(1)

    assert cell("abiy.admin") == "On"
    assert cell("second.admin") == "—" and cell("tech.viewer") == "—"

    url = reverse("accounts:user_two_step_reset", args=[admin_user.pk])
    missing = second.post(url, {"reason": " "})
    assert missing.status_code == 400 and "Give a reason." in text(missing)
    admin_user.refresh_from_db()
    assert admin_user.two_step_on

    done = second.post(url, {"reason": "Lost phone"}, follow=True)
    assert "Two-step sign-in is off for abiy.admin." in text(done)
    admin_user.refresh_from_db()
    assert not admin_user.two_step_on
    event = AccountEvent.objects.get(event_type="two_step_reset", target=admin_user)
    assert event.actor == second_admin and event.detail == {"reason": "Lost phone"}
    client = Client()
    signed = password_step(client, "abiy.admin")
    assert signed["Location"] != reverse("accounts:sign_in_code")
    assert "_auth_user_id" in client.session

    turn_on(second_admin)
    own = second.post(
        reverse("accounts:user_two_step_reset", args=[second_admin.pk]), {"reason": "Mine"}
    )
    assert own.status_code == 400
    assert "Use your account page to turn off your own two-step sign-in." in text(own)
    second_admin.refresh_from_db()
    assert second_admin.two_step_on


# ---------------------------------------------------------------- QA-13 viewers (recheck)


def test_s15_qa13_viewers_change_nothing(viewer_client, viewer_user, admin_user):
    turn_on(admin_user)
    before = (
        AccountEvent.objects.count(),
        list(User.objects.values_list("pk", "totp_secret", "totp_enabled_at", "role")),
    )
    for url in (
        reverse("accounts:two_step"),
        reverse("accounts:user_two_step_reset", args=[admin_user.pk]),
    ):
        assert viewer_client.get(url).status_code == 403, url
        assert viewer_client.post(url, {"code": "123456", "reason": "x"}).status_code == 403, url
    assert viewer_client.post(reverse("accounts:sign_in_code")).status_code == 403
    after = (
        AccountEvent.objects.count(),
        list(User.objects.values_list("pk", "totp_secret", "totp_enabled_at", "role")),
    )
    assert after == before
    client = Client()
    response = password_step(client, "tech.viewer")
    assert response["Location"] != reverse("accounts:sign_in_code")


# ---------------------------------------------------------------- QA-09 performance at 10 pods


def test_s15_qa09_ten_pods(loaded, admin_client, admin_user):
    from apps.catalog.models import Link, Panel, Port, Rack, Room
    from apps.catalog.synthetic import build_synthetic_site

    counts = build_synthetic_site("DC02", user=admin_user)
    assert counts["racks"] == 112
    assert counts["fiber_ports"] + counts["copper_ports"] == 16608
    assert counts["links"] == 810
    dc02 = Link.objects.filter(end_a__trunk_position__panel__rack__room__site__code="DC02")
    assert dc02.count() == 810
    assert Link.objects.count() > 1100
    assert Port.objects.count() > 15000

    p01 = Room.objects.get(site__code="DC02", code="P01")
    p10 = Room.objects.get(site__code="DC02", code="P10")
    nt01 = Rack.objects.get(room=p10, code="NT01")
    fpp42 = Panel.objects.get(rack=nt01, u_position=42, media="fiber")
    link = Link.objects.filter(end_a__trunk_position__panel=fpp42).order_by("number").first()
    pages = {
        "site overview": "/sites/DC02/",
        "pod view": f"/rooms/{p01.pk}/",
        "elevation P10-NT01": f"/racks/{nt01.pk}/",
        "panel view": f"/panels/{fpp42.pk}/",
        "link page": f"/links/{link.link_id}/",
        "trace": "/trace/?from=DC02-P10-NT01-FPP42-01",
        "search": "/search/?q=P10-NT01",
        "utilisation site": "/utilisation/",
        "utilisation pod": f"/utilisation/?room={p10.pk}",
        "change log": "/history/",
        "phone rack": f"/r/{nt01.pk}/",
        "grow": "/grow/",
        "link list CSV": "/exports/links.csv",
    }
    admin_client.get("/history/")  # warm up the session and templates
    slow = {}
    with override_settings(CATALOG_SITE="DC02"):
        for name, url in pages.items():
            start = time.perf_counter()
            response = admin_client.get(url)
            seconds = time.perf_counter() - start
            assert response.status_code == 200, (name, response.status_code)
            if seconds >= 1:
                slow[name] = round(seconds, 2)
    assert not slow, slow


# ---------------------------------------------------------------- QA-10 to QA-12 documents


def _sections(path: Path) -> list[str]:
    return re.findall(r"^## (.+)$", path.read_text(encoding="utf-8"), re.M)


def test_s15_qa10_runbook():
    runbook = ROOT / "docs" / "runbook.md"
    body = runbook.read_text(encoding="utf-8")
    assert _sections(runbook) == [
        "Server",
        "Install",
        "Certificate",
        "Network share",
        "First start",
        "Administrators",
        "Production build and import",
        "QR address and labels",
        "Backups",
        "Restore",
        "Restore test",
        "Updates",
        "Troubleshooting",
    ]
    for script in ("make_test_cert.sh", "restore.sh", "restore_check.sh", "backup_check.sh"):
        assert f"scripts/{script}" in body, script
        assert (ROOT / "scripts" / script).is_file(), script
    assert (ROOT / "docker" / "backup.sh").is_file()
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    names = re.findall(r"^([A-Z_]+)=", example, re.M)
    assert names
    for name in names:
        assert f"`{name}`" in body, name


def test_s15_qa11_admin_guide():
    from django.urls import Resolver404, resolve

    guide = ROOT / "docs" / "admin-guide.md"
    assert _sections(guide) == [
        "Users and roles",
        "Two-step sign-in",
        "Re-patch a link",
        "Add or decommission a link",
        "Trunk details and port status",
        "Change log and revert",
        "Bulk import",
        "Exports",
        "Grow the site",
        "QR labels",
        "Audit",
    ]
    paths = re.findall(r"`(/[^`\s]*)`", guide.read_text(encoding="utf-8"))
    assert len(paths) >= 15
    for path in paths:
        try:
            resolve(path)
        except Resolver404:
            pytest.fail(f"{path} is not a page")


def test_s15_qa12_acceptance_record():
    prd = next((ROOT / "docs").glob("DC01 Port Mapping Catalog*Requirements Document.md"))
    text_prd = prd.read_text(encoding="utf-8")
    block = text_prd.split("**Acceptance criteria for go-live**", 1)[1].split("**Assumptions**")[0]
    criteria = re.findall(r"^- \[ \] (.+)$", block, re.M)
    assert len(criteria) == 10
    record = (ROOT / "docs" / "acceptance.md").read_text(encoding="utf-8")
    header = "| # | Criterion (PRD, word for word) | Proven in | Evidence | Ticked |"
    assert header in record
    rows = [line for line in record.splitlines() if re.match(r"^\| \d+ \|", line)]
    assert len(rows) == 10
    for number, (criterion, row) in enumerate(zip(criteria, rows, strict=True), start=1):
        cells = [c.strip() for c in row.strip("|").split("|")]
        assert cells[0] == str(number)
        assert cells[1] == criterion.strip(), number
        assert re.search(r"S\d\d-QA-\d\d", cells[2]), number
        assert cells[3], number
