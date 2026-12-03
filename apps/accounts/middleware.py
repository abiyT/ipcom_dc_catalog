"""Sign-in, first-password and role rules applied to every request."""

from urllib.parse import urlencode

from django.contrib.auth.middleware import LoginRequiredMiddleware
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, resolve_url
from django.utils.deprecation import MiddlewareMixin

SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}


def is_htmx(request) -> bool:
    return request.headers.get("HX-Request") == "true"


def with_next(url_name: str, next_url: str) -> str:
    url = resolve_url(url_name)
    return f"{url}?{urlencode({'next': next_url}, safe='/')}" if next_url else url


def htmx_redirect(location: str) -> HttpResponse:
    """HTMX swaps response bodies into the page, so send it to a full page load instead."""
    response = HttpResponse(status=401)
    response["HX-Redirect"] = location
    return response


class SignInRequiredMiddleware(LoginRequiredMiddleware):
    """Every view needs a signed-in user unless marked @login_not_required."""

    def handle_no_permission(self, request, view_func):
        if is_htmx(request):
            return htmx_redirect(with_next(self.get_login_url(view_func), request.get_full_path()))
        return super().handle_no_permission(request, view_func)


class PasswordChangeRequiredMiddleware(MiddlewareMixin):
    """A user with a temporary password can only set a new one (or sign out)."""

    def process_view(self, request, view_func, view_args, view_kwargs):
        user = request.user
        if not user.is_authenticated or not getattr(user, "must_change_password", False):
            return None
        if getattr(view_func, "password_change_exempt", False):
            return None
        if not getattr(view_func, "login_required", True):
            return None
        target = with_next("accounts:set_password", request.get_full_path())
        if is_htmx(request):
            return htmx_redirect(target)
        return redirect(target)


class ViewerWriteGuardMiddleware(MiddlewareMixin):
    """Refuse every write request from anyone but an administrator.

    Views that only touch the user's own sign-in or password are marked @viewer_may_write.
    """

    def process_view(self, request, view_func, view_args, view_kwargs):
        if request.method in SAFE_METHODS:
            return None
        if getattr(view_func, "viewer_may_write", False):
            return None
        if getattr(request.user, "is_administrator", False):
            return None
        if request.path.startswith("/api/"):
            # The read-only API answers in JSON (S17).
            return JsonResponse({"detail": "The API is read-only."}, status=403)
        raise PermissionDenied("You need an administrator account to change data.")
