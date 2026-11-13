"""Shared test helpers for every slice.

Fixture users (S01): `abiy.admin` and `second.admin` are administrators, `tech.viewer` is a
viewer. All use PASSWORD unless a test says otherwise, and none must change their password.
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
