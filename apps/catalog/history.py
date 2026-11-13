"""Change history for the catalog: who, when, before/after and a required reason.

Every catalog change runs inside `change_reason("why", user=...)`. A save without a reason is
refused before it reaches the database, and the database refuses an empty reason as well.
"""

from __future__ import annotations

import contextvars
from contextlib import contextmanager

from django.db import models
from simple_history.models import HistoricalRecords

_reason: contextvars.ContextVar[str | None] = contextvars.ContextVar("catalog_reason", default=None)
_user = contextvars.ContextVar("catalog_user", default=None)


class MissingChangeReason(Exception):
    """A catalog change was attempted without a reason."""


def current_reason() -> str | None:
    return _reason.get()


def current_user():
    return _user.get()


@contextmanager
def change_reason(reason: str, user=None):
    """Give every catalog change inside the block this reason (and user, if given)."""
    if not reason or not reason.strip():
        raise MissingChangeReason("Every change needs a reason.")
    reason_token = _reason.set(reason.strip())
    user_token = _user.set(user) if user is not None else None
    try:
        yield
    finally:
        _reason.reset(reason_token)
        if user_token is not None:
            _user.reset(user_token)


def require_change_reason(sender, instance, raw=False, **kwargs):
    """pre_save guard for catalog models: refuse saves that have no reason."""
    if raw:
        return
    if getattr(instance, "_change_reason", None) or current_reason():
        return
    raise MissingChangeReason(
        f"Saving {sender.__name__} needs a reason. Wrap the change in change_reason('…')."
    )


def forget_change_reason(sender, instance, raw=False, **kwargs):
    """post_save: a reason set on an object covers that one save only, never a later one."""
    for attribute in ("_change_reason", "_history_user"):
        if attribute in instance.__dict__:
            del instance.__dict__[attribute]


class CatalogHistory(HistoricalRecords):
    """Historical records whose reason column is required and filled from the context."""

    def __init__(self, **kwargs):
        kwargs.setdefault("history_change_reason_field", models.TextField())
        super().__init__(**kwargs)

    def get_change_reason_for_object(self, instance, history_type, using):
        return super().get_change_reason_for_object(instance, history_type, using) or (
            current_reason()
        )

    def get_history_user(self, instance):
        return current_user() or super().get_history_user(instance)
