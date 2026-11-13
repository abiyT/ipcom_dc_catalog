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
