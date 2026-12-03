"""Local accounts with two roles, the sign-in throttle and the account event log."""

from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


class UserManager(DjangoUserManager):
    def get_by_natural_key(self, username):
        # Usernames are unique ignoring case, so sign-in ignores case too.
        return self.get(username__iexact=username)


class User(AbstractUser):
    """A local account. Roles live here, not in the password source, so LDAP can be added later."""

    class Role(models.TextChoices):
        VIEWER = "viewer", "Viewer"
        ADMINISTRATOR = "administrator", "Administrator"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.VIEWER)
    full_name = models.CharField(max_length=150, blank=True)
    must_change_password = models.BooleanField(
        default=True, help_text="Set for temporary passwords; cleared when the user sets their own."
    )
    # Two-step sign-in with an authenticator app (S15; administrators, optional).
    totp_secret = models.CharField(
        "two-step key", max_length=64, blank=True, help_text="Base32; blank when two-step is off."
    )
    totp_enabled_at = models.DateTimeField("two-step on since", null=True, blank=True)
    totp_last_step = models.BigIntegerField(
        null=True, blank=True, help_text="The last 30-second step accepted, so no code is reused."
    )

    objects = UserManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("username"), name="accounts_user_username_ci_unique"),
        ]

    def __str__(self) -> str:
        return self.username

    @property
    def is_administrator(self) -> bool:
        return self.is_active and self.role == self.Role.ADMINISTRATOR

    @property
    def two_step_on(self) -> bool:
        return self.totp_enabled_at is not None and bool(self.totp_secret)

    @property
    def display_name(self) -> str:
        return self.full_name or self.username

    @property
    def initials(self) -> str:
        words = [w for w in self.display_name.replace(".", " ").split() if w]
        letters = "".join(w[0] for w in words[:2]) if words else self.username[:2]
        return letters.upper()

    @property
    def role_badge(self) -> str:
        return "ADMIN" if self.role == self.Role.ADMINISTRATOR else "VIEWER"


class SignInThrottle(models.Model):
    """Failed sign-ins per username (existing or not), so replies never reveal which exist."""

    username = models.CharField(max_length=150, unique=True)
    failures = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_failure_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.username}: {self.failures} failures"


class AccountEvent(models.Model):
    """Insert-only security record of sign-ins and user management."""

    class Type(models.TextChoices):
        SIGN_IN = "sign_in", "Signed in"
        SIGN_IN_FAILED = "sign_in_failed", "Sign-in failed"
        LOCKED = "locked", "Locked after failed attempts"
        SIGN_OUT = "sign_out", "Signed out"
        PASSWORD_CHANGED = "password_changed", "Changed own password"
        USER_CREATED = "user_created", "User created"
        ROLE_CHANGED = "role_changed", "Role changed"
        PASSWORD_RESET = "password_reset", "Password reset"
        DISABLED = "disabled", "Account disabled"
        ENABLED = "enabled", "Account enabled"
        UNLOCKED = "unlocked", "Account unlocked"
        TWO_STEP_ON = "two_step_on", "Two-step sign-in turned on"
        TWO_STEP_OFF = "two_step_off", "Two-step sign-in turned off"
        TWO_STEP_RESET = "two_step_reset", "Two-step sign-in reset by an administrator"
        TWO_STEP_FAILED = "two_step_failed", "Two-step code wrong"
        API_TOKEN_ISSUED = "api_token_issued", "API token issued"
        API_TOKEN_REVOKED = "api_token_revoked", "API token revoked"

    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    event_type = models.CharField(max_length=32, choices=Type.choices)
    actor = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    target = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.PROTECT, related_name="account_events"
    )
    username = models.CharField(max_length=150, blank=True, help_text="Username as typed.")
    detail = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.event_type} {self.username}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("Account events cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Account events cannot be deleted.")


class ApiToken(models.Model):
    """A personal read-only API token (S17 A1). It acts as its user, with the user's role.

    The token itself is shown once when issued; only its SHA-256 hash and the first 8
    characters after "dcc_" are kept. Tokens are revoked, never deleted.
    """

    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="api_tokens")
    name = models.CharField(max_length=100)
    prefix = models.CharField(max_length=8)
    key_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    revoke_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.name} ({self.user.username})"

    @property
    def active(self) -> bool:
        return self.revoked_at is None

    @property
    def shown_prefix(self) -> str:
        return f"dcc_{self.prefix}…"

    def delete(self, *args, **kwargs):
        raise ValueError("API tokens are revoked, never deleted.")
