"""Sign-in and errors for the read-only API (S17; FR-15).

The API uses the same accounts and roles as the pages: a signed-in browser session, or a
personal read-only token sent as `Authorization: Bearer <token>` (S17 A1). Every answer is
JSON. Only GET, HEAD and OPTIONS are served; the S01 write guard still refuses writes from
anyone but an administrator, and administrators get 405 here.
"""

from __future__ import annotations

from functools import wraps

from django.contrib.auth.decorators import login_not_required
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from apps.accounts import services as accounts

READ_METHODS = ("GET", "HEAD", "OPTIONS")
ALLOW = ", ".join(READ_METHODS)
SIGN_IN = "Sign in or send an API token."
BAD_TOKEN = "Invalid or revoked API token."
NEW_PASSWORD = "Set a new password before using the API."
READ_ONLY = "The API is read-only."


class ApiError(Exception):
    """An error answered as JSON: {"detail": message} with its HTTP status."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def json_error(status: int, detail: str) -> JsonResponse:
    response = JsonResponse({"detail": detail}, status=status)
    if status == 401:
        response["WWW-Authenticate"] = 'Bearer realm="DC Catalog API"'
    if status == 405:
        response["Allow"] = ALLOW
    return response


def api_user(request):
    """The user for this request: the Bearer token's user, else the session user."""
    header = request.headers.get("Authorization", "")
    if header:
        scheme, _, raw = header.partition(" ")
        if scheme.lower() != "bearer":
            raise ApiError(401, SIGN_IN)
        user = accounts.user_for_api_token(raw.strip())
        if user is None:
            raise ApiError(401, BAD_TOKEN)
        return user
    user = request.user
    if not user.is_authenticated:
        raise ApiError(401, SIGN_IN)
    if getattr(user, "must_change_password", False):
        raise ApiError(403, NEW_PASSWORD)
    return user


def api_view(view):
    """A read-only JSON endpoint with the API's own sign-in (session or Bearer token)."""

    @login_not_required
    @csrf_exempt
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        try:
            if request.method not in READ_METHODS:
                raise ApiError(405, READ_ONLY)
            request.api_user = api_user(request)
            if request.method == "OPTIONS":
                response = JsonResponse({"methods": list(READ_METHODS)})
                response["Allow"] = ALLOW
                return response
            return view(request, *args, **kwargs)
        except ApiError as error:
            return json_error(error.status, error.detail)

    return wrapper
