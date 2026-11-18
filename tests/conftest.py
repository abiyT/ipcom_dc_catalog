"""Shared test helpers for every slice.

Fixture users (S01): `abiy.admin` and `second.admin` are administrators, `tech.viewer` is a
viewer. All use PASSWORD unless a test says otherwise, and none must change their password.

Loaded DC01 (S07 amendment v2): `loaded` gives a test the full DC01 site with the 377 links of
data/corrected_links.csv. It is built and imported once per test run, the first time a test asks
for it, and committed; each test's own changes are still rolled back. Tests that need an empty
catalog (S00–S03) come earlier in the run, so they never see it.
"""

from __future__ import annotations

import pytest
from django.test import Client

PASSWORD = "Correct-Horse-42"


@pytest.fixture
def make_user(db, django_user_model):
    def _make(
        username: str,
        *,
        role: str = "viewer",
        full_name: str | None = None,
        password: str = PASSWORD,
        must_change_password: bool = False,
        is_active: bool = True,
    ):
        existing = django_user_model.objects.filter(username=username).first()
        if existing is not None:
            # Created once per run by the loaded-DC01 setup (`abiy.admin`); reuse it.
            return existing
        return django_user_model.objects.create_user(
            username=username,
            password=password,
            role=role,
            full_name=full_name if full_name is not None else username.replace(".", " ").title(),
            must_change_password=must_change_password,
            is_active=is_active,
        )

    return _make


@pytest.fixture
def admin_user(make_user):
    return make_user("abiy.admin", role="administrator", full_name="Abiy Admin")


@pytest.fixture
def second_admin(make_user):
    return make_user("second.admin", role="administrator", full_name="Second Admin")


@pytest.fixture
def viewer_user(make_user):
    return make_user("tech.viewer", full_name="Tech Viewer")


@pytest.fixture
def admin_client(admin_user):
    client = Client()
    client.force_login(admin_user)
    return client


@pytest.fixture
def viewer_client(viewer_user):
    client = Client()
    client.force_login(viewer_user)
    return client


# ---------------------------------------------------------------- catalog (S02)


@pytest.fixture
def dc01(db, admin_user):
    """DC01 with pod P01 (NT01, NT02, IT01, IT02) and telecom rooms TR01, TR02 (CR01 each).

    Racks are built from the seeded standard templates. Returns a dict of the objects.
    """
    from apps.catalog.history import change_reason
    from apps.catalog.models import RackTemplate, Room, Site
    from apps.catalog.services import build_rack

    reason = "Test fixture"
    with change_reason(reason, user=admin_user):
        site = Site.objects.create(code="DC01", name="DC01")
        p01 = Room.objects.create(site=site, code="P01", room_type="pod")
        tr01 = Room.objects.create(site=site, code="TR01", room_type="telecom")
        tr02 = Room.objects.create(site=site, code="TR02", room_type="telecom")
    network = RackTemplate.objects.get(code="NETWORK")
    it = RackTemplate.objects.get(code="IT")
    telecom = RackTemplate.objects.get(code="TELECOM")
    racks = {}
    for room, code, template in (
        (p01, "NT01", network),
        (p01, "NT02", network),
        (p01, "IT01", it),
        (p01, "IT02", it),
        (tr01, "CR01", telecom),
        (tr02, "CR01", telecom),
    ):
        racks[f"{room.code}-{code}"] = build_rack(
            room, code, template, reason=reason, user=admin_user
        )
    return {"site": site, "P01": p01, "TR01": tr01, "TR02": tr02, "racks": racks}


@pytest.fixture
def position(dc01):
    """Look up a trunk position by its full label, e.g. position("DC01-P01-NT01-FPP42-01")."""
    from apps.catalog.services import find_position

    return find_position


# ---------------------------------------------------------------- loaded DC01 (S07 amendment v2)

CORRECTED_LINKS = "data/corrected_links.csv"


@pytest.fixture(scope="session")
def _dc01_loaded_once(django_db_setup, django_db_blocker):
    """Build DC01 and import the corrected link list once per test run, committed.

    Runs outside any test transaction (session fixtures are set up first), then refreshes the
    table statistics so later queries get good plans. Returns the import batch's ID.
    """
    from pathlib import Path

    from django.contrib.auth import get_user_model
    from django.db import connection

    from apps.catalog.models import Site
    from apps.catalog.services import build_site
    from apps.imports import services as imports
    from apps.imports.models import ImportBatch

    with django_db_blocker.unblock():
        user_model = get_user_model()
        admin = user_model.objects.filter(username="abiy.admin").first()
        if admin is None:
            admin = user_model.objects.create_user(
                username="abiy.admin",
                password=PASSWORD,
                role="administrator",
                full_name="Abiy Admin",
                must_change_password=False,
            )
        if not Site.objects.filter(code="DC01").exists():
            build_site("DC01", reason="Initial DC01 build", user=admin)
            data = (Path(__file__).resolve().parents[1] / CORRECTED_LINKS).read_bytes()
            batch = imports.create_batch(file_name="corrected_links.csv", data=data, user=admin)
            batch = imports.run(batch, commit=True, reason="Go-live import", user=admin)
            assert batch.outcome == "committed", batch.errors[:5]
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE")
        return ImportBatch.objects.filter(outcome="committed").order_by("pk").last().pk


@pytest.fixture
def loaded(_dc01_loaded_once, db):
    """Loaded DC01 (built and imported once per run); this test's changes are rolled back."""
    from apps.imports.models import ImportBatch

    return ImportBatch.objects.get(pk=_dc01_loaded_once)
