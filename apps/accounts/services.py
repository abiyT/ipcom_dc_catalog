"""Account rules: sign-in throttling, temporary passwords, statuses, administrator count, events."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import AccountEvent, ApiToken, SignInThrottle, User

MAX_FAILURES = getattr(settings, "SIGN_IN_MAX_FAILURES", 5)
LOCK_MINUTES = getattr(settings, "SIGN_IN_LOCK_MINUTES", 15)

# No look-alikes: 0/O, 1/l/I are left out so a temporary password can be read out or copied.
TEMP_PASSWORD_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
TEMP_PASSWORD_LENGTH = 16


def _now() -> datetime:
    """Current time; tests replace this to move the clock."""
    return timezone.now()


def normalise_username(username: str | None) -> str:
    return (username or "").strip().lower()


# ---------------------------------------------------------------- events


def client_ip(request) -> str | None:
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        # nginx appends the real client address last.
        return forwarded.split(",")[-1].strip() or None
    return request.META.get("REMOTE_ADDR") or None


def log_event(
    event_type: str,
    *,
    request=None,
    actor: User | None = None,
    target: User | None = None,
    username: str = "",
    **detail,
) -> AccountEvent:
    if actor is None and request is not None and request.user.is_authenticated:
        actor = request.user
    return AccountEvent.objects.create(
        event_type=event_type,
        actor=actor,
        target=target,
        username=username or (target.username if target else ""),
        detail=detail,
        ip_address=client_ip(request),
    )


# ---------------------------------------------------------------- sign-in throttle


@dataclass(frozen=True)
class FailureResult:
    attempts_left: int
    locked: bool


def locked_until(username: str) -> datetime | None:
    """When the lock on this username ends, or None if it is not locked now."""
    throttle = SignInThrottle.objects.filter(username=normalise_username(username)).first()
    if throttle and throttle.locked_until and throttle.locked_until > _now():
        return throttle.locked_until
    return None


def record_failure(username: str, request=None) -> FailureResult:
    key = normalise_username(username)
    now = _now()
    with transaction.atomic():
        throttle, _ = SignInThrottle.objects.select_for_update().get_or_create(username=key)
        if throttle.locked_until and throttle.locked_until <= now:
            throttle.failures = 0
            throttle.locked_until = None
        throttle.failures += 1
        throttle.last_failure_at = now
        just_locked = throttle.failures >= MAX_FAILURES
        if just_locked:
            throttle.locked_until = now + timedelta(minutes=LOCK_MINUTES)
        throttle.save()
    user = User.objects.filter(username__iexact=key).first()
    log_event(AccountEvent.Type.SIGN_IN_FAILED, request=request, target=user, username=key)
    if just_locked:
        log_event(
            AccountEvent.Type.LOCKED,
            request=request,
            target=user,
            username=key,
            minutes=LOCK_MINUTES,
        )
    return FailureResult(attempts_left=max(MAX_FAILURES - throttle.failures, 0), locked=just_locked)


def clear_failures(username: str) -> None:
    SignInThrottle.objects.filter(username=normalise_username(username)).update(
        failures=0, locked_until=None
    )


def locked_usernames() -> set[str]:
    return set(
        SignInThrottle.objects.filter(locked_until__gt=_now()).values_list("username", flat=True)
    )


# ---------------------------------------------------------------- statuses


STATUSES = {
    "active": "Active",
    "must_change": "Must change password",
    "locked": f"Locked ({LOCK_MINUTES} min)",
    "disabled": "Disabled",
}


def status_key(user: User, locked: set[str] | None = None) -> str:
    if locked is None:
        locked = locked_usernames()
    if not user.is_active:
        return "disabled"
    if user.username.lower() in locked:
        return "locked"
    if user.must_change_password:
        return "must_change"
    return "active"


# ---------------------------------------------------------------- user management


def generate_temporary_password() -> str:
    return "".join(secrets.choice(TEMP_PASSWORD_ALPHABET) for _ in range(TEMP_PASSWORD_LENGTH))


def active_admin_count() -> int:
    return User.objects.filter(is_active=True, role=User.Role.ADMINISTRATOR).count()


def check_admin_change(
    *, actor: User, target: User, disabling: bool = False, new_role: str | None = None
) -> tuple[bool, bool, str]:
    """Return (allowed, needs_confirmation, message) for a change to `target`.

    Never zero active administrators; confirm when exactly one would be left; nobody
    disables or demotes their own account.
    """
    removes_admin = target.is_administrator and (
        disabling or (new_role is not None and new_role != User.Role.ADMINISTRATOR)
    )
    if actor.pk == target.pk and (disabling or removes_admin):
        return False, False, "You cannot disable or demote your own account."
    if not removes_admin:
        return True, False, ""
    remaining = active_admin_count() - 1
    if remaining <= 0:
        return False, False, "This would leave no administrator, so it is not allowed."
    if remaining == 1:
        return (
            True,
            True,
            "This leaves 1 administrator. Keep at least 2, so one can unlock or reset the other.",
        )
    return True, False, ""


def create_user(*, actor: User | None, full_name: str, username: str, role: str, request=None):
    password = generate_temporary_password()
    user = User.objects.create_user(
        username=normalise_username(username),
        password=password,
        full_name=full_name.strip(),
        role=role,
        must_change_password=True,
    )
    log_event(AccountEvent.Type.USER_CREATED, request=request, actor=actor, target=user, role=role)
    return user, password


def reset_password(*, actor: User, target: User, request=None) -> str:
    password = generate_temporary_password()
    target.set_password(password)  # also ends the user's other sessions
    target.must_change_password = True
    target.save(update_fields=["password", "must_change_password"])
    clear_failures(target.username)
    log_event(AccountEvent.Type.PASSWORD_RESET, request=request, actor=actor, target=target)
    return password


def change_role(*, actor: User, target: User, role: str, request=None) -> None:
    before = target.role
    if before == role:
        return
    target.role = role
    target.save(update_fields=["role"])
    log_event(
        AccountEvent.Type.ROLE_CHANGED,
        request=request,
        actor=actor,
        target=target,
        **{"from": before, "to": role},
    )


def set_active(*, actor: User, target: User, active: bool, request=None) -> None:
    if target.is_active == active:
        return
    target.is_active = active
    target.save(update_fields=["is_active"])
    event = AccountEvent.Type.ENABLED if active else AccountEvent.Type.DISABLED
    log_event(event, request=request, actor=actor, target=target)


def unlock(*, actor: User, target: User, request=None) -> None:
    clear_failures(target.username)
    log_event(AccountEvent.Type.UNLOCKED, request=request, actor=actor, target=target)


# ---------------------------------------------------------------- two-step sign-in (S15)

TWO_STEP_MINUTES = 5


def turn_on_two_step(*, user: User, secret: str, code: str, request=None) -> bool:
    """Turn two-step sign-in on after the first code from the app matches; False if not."""
    from . import totp

    step = totp.verify(secret, code)
    if step is None:
        return False
    user.totp_secret = secret
    user.totp_enabled_at = _now()
    user.totp_last_step = step
    user.save(update_fields=["totp_secret", "totp_enabled_at", "totp_last_step"])
    log_event(AccountEvent.Type.TWO_STEP_ON, request=request, actor=user, target=user)
    return True


def check_two_step_code(user: User, code: str) -> bool:
    """Accept a current, unused code and remember its step, so it can't be used again."""
    from . import totp

    step = totp.verify(user.totp_secret, code, last_step=user.totp_last_step)
    if step is None:
        return False
    user.totp_last_step = step
    user.save(update_fields=["totp_last_step"])
    return True


def _clear_two_step(user: User) -> None:
    user.totp_secret = ""
    user.totp_enabled_at = None
    user.totp_last_step = None
    user.save(update_fields=["totp_secret", "totp_enabled_at", "totp_last_step"])


def turn_off_two_step(*, user: User, code: str, request=None) -> bool:
    """Turn two-step sign-in off with a current code from the app; False if the code is wrong."""
    if not check_two_step_code(user, code):
        return False
    _clear_two_step(user)
    log_event(AccountEvent.Type.TWO_STEP_OFF, request=request, actor=user, target=user)
    return True


def reset_two_step(*, actor: User, target: User, reason: str, request=None) -> None:
    """Another administrator turns two-step sign-in off for an account that lost its phone."""
    _clear_two_step(target)
    log_event(
        AccountEvent.Type.TWO_STEP_RESET,
        request=request,
        actor=actor,
        target=target,
        reason=reason,
    )


# ---------------------------------------------------------------- API tokens (S17)

API_TOKEN_PREFIX = "dcc_"
API_TOKEN_LENGTH = 40  # characters after the prefix (secrets.token_urlsafe(30) gives 40)
API_TOKEN_TOUCH_SECONDS = 60


def api_token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def issue_api_token(
    *, actor: User, target: User, name: str, reason: str, request=None
) -> tuple[ApiToken, str]:
    """Create a read-only API token for `target`; the token text is returned once only."""
    raw = API_TOKEN_PREFIX + secrets.token_urlsafe(30)
    token = ApiToken.objects.create(
        user=target,
        name=name,
        prefix=raw[len(API_TOKEN_PREFIX) : len(API_TOKEN_PREFIX) + 8],
        key_hash=api_token_hash(raw),
        created_by=actor,
    )
    log_event(
        AccountEvent.Type.API_TOKEN_ISSUED,
        request=request,
        actor=actor,
        target=target,
        token=name,
        prefix=token.prefix,
        reason=reason,
    )
    return token, raw


def revoke_api_token(*, actor: User, token: ApiToken, reason: str, request=None) -> None:
    if token.revoked_at is not None:
        return
    token.revoked_at = _now()
    token.revoked_by = actor
    token.revoke_reason = reason
    token.save(update_fields=["revoked_at", "revoked_by", "revoke_reason"])
    log_event(
        AccountEvent.Type.API_TOKEN_REVOKED,
        request=request,
        actor=actor,
        target=token.user,
        token=token.name,
        prefix=token.prefix,
        reason=reason,
    )


def user_for_api_token(raw: str | None) -> User | None:
    """The active user a token belongs to, or None (unknown, revoked or disabled)."""
    if not raw or not raw.startswith(API_TOKEN_PREFIX):
        return None
    token = (
        ApiToken.objects.select_related("user")
        .filter(key_hash=api_token_hash(raw), revoked_at__isnull=True)
        .first()
    )
    if token is None or not token.user.is_active:
        return None
    now = _now()
    if token.last_used_at is None or now - token.last_used_at >= timedelta(
        seconds=API_TOKEN_TOUCH_SECONDS
    ):
        ApiToken.objects.filter(pk=token.pk).update(last_used_at=now)
    return token.user


# ---------------------------------------------------------------- default account (S19)

DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = "admin"  # starting password only; S19 A1 (agreed exception)
DEFAULT_ADMIN_NAME = "Default Administrator"


def create_default_admin() -> User | None:
    """On an installation with no users at all, create administrator admin / admin (S19).

    The password must be replaced at first sign-in; the new one follows the normal rules. Returns
    None, and changes nothing, when any user exists.
    """
    with transaction.atomic():
        if User.objects.exists():
            return None
        user = User.objects.create_user(
            username=DEFAULT_ADMIN_USERNAME,
            password=DEFAULT_ADMIN_PASSWORD,
            full_name=DEFAULT_ADMIN_NAME,
            role=User.Role.ADMINISTRATOR,
            must_change_password=True,
        )
        log_event(AccountEvent.Type.USER_CREATED, target=user, default=True)
    return user


def default_admin_pending() -> bool:
    """The default account is still active and still has its starting password (S19)."""
    return AccountEvent.objects.filter(
        event_type=AccountEvent.Type.USER_CREATED,
        detail__default=True,
        target__is_active=True,
        target__must_change_password=True,
    ).exists()
