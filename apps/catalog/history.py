"""Change history for the catalog: who, when, before/after and a required reason.

Every catalog change runs inside `change_reason("why", user=...)`. A save without a reason is
refused before it reaches the database, and the database refuses an empty reason as well.

Change sets (S12): the outermost `change_reason` is one change in the change log (`Change`,
#n). It runs in a transaction, creates the change row first and tells PostgreSQL its number
(`set_config('catalog.change', …)`), so every history row written inside it, including bulk
ones, gets that number through the column default `CurrentChange()`. Nested `change_reason`
calls join the open change and only set the reason for their own rows (the import gives each
row its own reason). When the change closes, its action, object, racks and links are worked
out from the rows it wrote (changes.py). A change that wrote no rows is rolled back.
"""

from __future__ import annotations

import contextvars
from contextlib import contextmanager
from dataclasses import dataclass, field

from django.db import connection, models, transaction
from django.utils import timezone
from simple_history.models import HistoricalRecords

_reason: contextvars.ContextVar[str | None] = contextvars.ContextVar("catalog_reason", default=None)
_user = contextvars.ContextVar("catalog_user", default=None)
_scope: contextvars.ContextVar[Scope | None] = contextvars.ContextVar(
    "catalog_change", default=None
)


class MissingChangeReason(Exception):
    """A catalog change was attempted without a reason."""


def current_reason() -> str | None:
    return _reason.get()


def current_user():
    return _user.get()


@dataclass
class Scope:
    """The change being written, and hints from the code that opened it."""

    reason: str
    action: str | None = None
    subject: str | None = None
    reverts: models.Model | None = None
    change_id: int | None = None
    touched: set[str] = field(default_factory=set)


def current_change_id() -> int | None:
    """The number of the change being written, or None (also before its first save)."""
    scope = _scope.get()
    return scope.change_id if scope is not None else None


def _request_user():
    request = getattr(HistoricalRecords.context, "request", None)
    user = getattr(request, "user", None)
    return user if getattr(user, "is_authenticated", False) else None


def _start_change(scope: Scope) -> None:
    """Create the change row and give its number to PostgreSQL, in one statement.

    Called at the first catalog save in the change, so a change that saves nothing leaves no
    row behind.
    """
    from .models import Change

    user = current_user() or _request_user()
    with connection.cursor() as cursor:
        cursor.execute(
            f"WITH new AS (INSERT INTO {Change._meta.db_table} "
            "(user_id, created_at, reason, action, subject, reverts_id) "
            "VALUES (%s, %s, %s, 'other', '', %s) RETURNING id) "
            "SELECT id, set_config('catalog.change', id::text, true) FROM new",
            [
                getattr(user, "pk", None),
                timezone.now(),
                scope.reason,
                getattr(scope.reverts, "pk", None),
            ],
        )
        scope.change_id = cursor.fetchone()[0]


@contextmanager
def change_reason(
    reason: str,
    user=None,
    *,
    action: str | None = None,
    subject: str | None = None,
    reverts=None,
):
    """Give every catalog change inside the block this reason (and user, if given).

    The outermost block is one change in the change log. `action` names it when the rows alone
    can't (the import; adding racks, pods and panels, S14), with `subject` as its object;
    `reverts` marks a revert of that change. It runs in a transaction: its
    own when none is open, otherwise the caller's (so errors behave as before S12).
    """
    if not reason or not reason.strip():
        raise MissingChangeReason("Every change needs a reason.")
    reason_token = _reason.set(reason.strip())
    user_token = _user.set(user) if user is not None else None
    try:
        if _scope.get() is not None:
            yield
            return
        scope = Scope(reason.strip(), action=action, subject=subject, reverts=reverts)
        if connection.in_atomic_block:
            yield from _run_change(scope)
        else:
            with transaction.atomic():
                yield from _run_change(scope)
    finally:
        _reason.reset(reason_token)
        if user_token is not None:
            _user.reset(user_token)


def _run_change(scope: Scope):
    from .changes import close_change

    scope_token = _scope.set(scope)
    try:
        yield
    finally:
        _scope.reset(scope_token)
    # Only after a normal exit: after an error the caller's transaction or savepoint rolls
    # back, which also undoes the change row and set_config.
    if scope.change_id is not None:
        close_change(scope)


def require_change_reason(sender, instance, raw=False, **kwargs):
    """pre_save guard for catalog models: refuse saves that have no reason."""
    if raw:
        return
    if getattr(instance, "_change_reason", None) or current_reason():
        scope = _scope.get()
        if scope is not None and scope.change_id is None:
            _start_change(scope)
        return
    raise MissingChangeReason(
        f"Saving {sender.__name__} needs a reason. Wrap the change in change_reason('…')."
    )


def forget_change_reason(sender, instance, raw=False, **kwargs):
    """post_save: a reason set on an object covers that one save only, never a later one.

    Also notes the model in the open change, so the change knows which history to read.
    """
    scope = _scope.get()
    if scope is not None and not raw:
        scope.touched.add(sender.__name__)
    for attribute in ("_change_reason", "_history_user"):
        if attribute in instance.__dict__:
            del instance.__dict__[attribute]


class CurrentChange(models.Func):
    """The number of the change being written (set by `change_reason`), or NULL."""

    template = "NULLIF(current_setting('catalog.change', true), '')::bigint"
    output_field = models.BigIntegerField()


class InChange(models.Model):
    """History rows know the change (#n in the change log) they belong to."""

    history_change = models.BigIntegerField(
        null=True, blank=True, db_index=True, db_default=CurrentChange()
    )

    class Meta:
        abstract = True


class CatalogHistory(HistoricalRecords):
    """Historical records whose reason column is required and filled from the context."""

    def __init__(self, **kwargs):
        kwargs.setdefault("history_change_reason_field", models.TextField())
        kwargs.setdefault("bases", [InChange])
        super().__init__(**kwargs)

    def get_change_reason_for_object(self, instance, history_type, using):
        return super().get_change_reason_for_object(instance, history_type, using) or (
            current_reason()
        )

    def get_history_user(self, instance):
        return current_user() or super().get_history_user(instance)
