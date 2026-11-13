"""Markers and checks for views. Attributes survive Django's decorators (functools.wraps)."""

from functools import wraps

from django.core.exceptions import PermissionDenied


def admin_required(view_func):
    """Only active administrators may open this view (GET included)."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not getattr(request.user, "is_administrator", False):
            raise PermissionDenied("You need an administrator account for this page.")
        return view_func(request, *args, **kwargs)

    _wrapped.admin_required = True
    return _wrapped


def viewer_may_write(view_func):
    """Allow POSTs from viewers. Only for views that act on the user's own sign-in or password."""
    view_func.viewer_may_write = True
    return view_func


def password_change_exempt(view_func):
    """Reachable while the user still has to replace a temporary password."""
    view_func.password_change_exempt = True
    return view_func
