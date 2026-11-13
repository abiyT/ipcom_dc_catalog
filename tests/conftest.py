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
