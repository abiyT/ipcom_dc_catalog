import time
from urllib.parse import urlencode, urlsplit

import segno
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_not_required
from django.shortcuts import get_object_or_404, redirect, render, resolve_url
from django.urls import Resolver404, resolve
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from . import services, totp
from .decorators import admin_required, password_change_exempt, viewer_may_write
from .forms import ChangeOwnPasswordForm, CreateUserForm, FirstPasswordForm, RoleForm, SignInForm
from .models import AccountEvent, User

LOCKED_MESSAGE = (
    f"Too many failed attempts. This account is locked for {services.LOCK_MINUTES} minutes. "
    "Try again later or ask a DC Catalog administrator to unlock it."
)


def _safe_next(request, candidate: str) -> str:
    if candidate and url_has_allowed_host_and_scheme(
        candidate, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return candidate
    return ""


def _failure_message(attempts_left: int) -> str:
    word = "attempt" if attempts_left == 1 else "attempts"
    return (
        f"Wrong username or password. {attempts_left} {word} left before the account locks "
        f"for {services.LOCK_MINUTES} minutes."
    )


def _code_failure_message(attempts_left: int) -> str:
    word = "attempt" if attempts_left == 1 else "attempts"
    return (
        f"Wrong code. {attempts_left} {word} left before the account locks "
        f"for {services.LOCK_MINUTES} minutes."
    )


WRONG_SETUP_CODE = "That code didn't match. Check the time on your phone and try again."
TOO_SLOW = "Sign-in took too long. Start again."
PENDING = "two_step"  # session key: a password accepted, waiting for the code (S15)
SETUP = "two_step_setup"  # session key: the key being set up, until the first code matches


PHONE_PAGES = ("phone_rack", "phone_position")


def _opening_rack(next_url: str) -> str:
    """The rack label when sign-in leads to a rack's QR page (S10, WF-16 note 2), else ""."""
    if not next_url:
        return ""
    try:
        match = resolve(urlsplit(next_url).path)
    except Resolver404:
        return ""
    if match.app_name != "catalog" or match.url_name not in PHONE_PAGES:
        return ""
    from apps.catalog.models import Rack

    rack = Rack.objects.select_related("room__site").filter(pk=match.kwargs.get("pk")).first()
    return rack.label if rack is not None else ""


# ---------------------------------------------------------------- sign-in and passwords


@login_not_required
@viewer_may_write
@sensitive_post_parameters("password")
@never_cache
@require_http_methods(["GET", "POST"])
def sign_in(request):
    next_url = _safe_next(request, request.POST.get("next") or request.GET.get("next", ""))
    if request.user.is_authenticated and request.method == "GET":
        return redirect(next_url or resolve_url("core:home"))

    if request.method == "POST" and request.POST.get("step") == "code":
        return _code_step(request)

    form = SignInForm(request.POST or None)
    error = ""
    if request.method == "POST" and form.is_valid():
        username = form.cleaned_data["username"]
        if services.locked_until(username):
            error = LOCKED_MESSAGE
        else:
            user = authenticate(request, username=username, password=form.cleaned_data["password"])
            if user is None:
                result = services.record_failure(username, request)
                error = LOCKED_MESSAGE if result.locked else _failure_message(result.attempts_left)
            elif user.two_step_on:
                # The password is right; the code comes next (S15, WF-01 State C). Failures
                # are cleared only when the code is right too.
                request.session[PENDING] = {
                    "user": user.pk,
                    "at": time.time(),
                    "next": next_url,
                    "backend": user.backend,
                }
                return redirect("accounts:sign_in_code")
            else:
                services.clear_failures(username)
                return _signed_in(request, user, next_url)
    elif request.method == "POST":
        error = "Enter your username and password."

    return render(
        request,
        "accounts/sign_in.html",
        {
            "form": form,
            "error": error,
            "next": next_url,
            "rack_label": _opening_rack(next_url),
            "default_admin_pending": services.default_admin_pending(),  # S19
        },
    )


def _signed_in(request, user, next_url: str, backend: str | None = None):
    login(request, user, backend=backend)
    services.log_event(AccountEvent.Type.SIGN_IN, request=request, target=user)
    if user.must_change_password:
        target = resolve_url("accounts:set_password")
        if next_url:
            target += "?" + urlencode({"next": next_url}, safe="/")
        return redirect(target)
    return redirect(next_url or resolve_url("core:home"))


def _pending(request):
    """The account waiting for its code, or (None, response) when sign-in must start again."""
    pending = request.session.get(PENDING)
    if not pending:
        return None, None, redirect("accounts:sign_in")
    next_url = pending.get("next", "")
    user = User.objects.filter(pk=pending.get("user"), is_active=True).first()
    if user is None or not user.two_step_on:
        request.session.pop(PENDING, None)
        return None, None, redirect("accounts:sign_in")
    if time.time() - pending.get("at", 0) > services.TWO_STEP_MINUTES * 60:
        request.session.pop(PENDING, None)
        page = render(
            request,
            "accounts/sign_in.html",
            {
                "form": SignInForm(),
                "error": TOO_SLOW,
                "next": next_url,
                "rack_label": _opening_rack(next_url),
            },
            status=400,
        )
        return None, None, page
    return user, pending, None


def _code_page(request, next_url: str, error: str = ""):
    return render(
        request,
        "accounts/sign_in_code.html",
        {"error": error, "next": next_url, "rack_label": _opening_rack(next_url)},
        status=400 if error else 200,
    )


@login_not_required
@never_cache
@require_safe
def sign_in_code(request):
    """The second sign-in step: a code from the authenticator app (S15, WF-01 State C).

    The form posts to the sign-in page itself (step=code), which already accepts sign-in posts.
    """
    user, pending, stop = _pending(request)
    if stop is not None:
        return stop
    return _code_page(request, pending.get("next", ""))


@sensitive_post_parameters("code")
def _code_step(request):
    user, pending, stop = _pending(request)
    if stop is not None:
        return stop
    next_url = pending.get("next", "")
    if services.locked_until(user.username):
        request.session.pop(PENDING, None)
        return _code_page(request, next_url, LOCKED_MESSAGE)
    if services.check_two_step_code(user, request.POST.get("code", "")):
        request.session.pop(PENDING, None)
        services.clear_failures(user.username)
        return _signed_in(request, user, next_url, backend=pending.get("backend"))
    services.log_event(AccountEvent.Type.TWO_STEP_FAILED, request=request, target=user)
    result = services.record_failure(user.username, request)
    if result.locked:
        request.session.pop(PENDING, None)
        return _code_page(request, next_url, LOCKED_MESSAGE)
    return _code_page(request, next_url, _code_failure_message(result.attempts_left))


@viewer_may_write
@password_change_exempt
@require_POST
def sign_out(request):
    if request.user.is_authenticated:
        services.log_event(AccountEvent.Type.SIGN_OUT, request=request, target=request.user)
    logout(request)
    return redirect("accounts:sign_in")


def _password_page(request, form_class, *, first: bool):
    next_url = _safe_next(request, request.POST.get("next") or request.GET.get("next", ""))
    form = form_class(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        if user.must_change_password:
            user.must_change_password = False
            user.save(update_fields=["must_change_password"])
        update_session_auth_hash(request, user)
        services.log_event(AccountEvent.Type.PASSWORD_CHANGED, request=request, target=user)
        if not first:
            messages.info(request, "Your password has been changed.")
        return redirect(next_url or resolve_url("core:home"))
    return render(
        request,
        "accounts/set_password.html",
        {"form": form, "first": first, "next": next_url},
    )


@viewer_may_write
@password_change_exempt
@sensitive_post_parameters("new_password1", "new_password2")
@never_cache
@require_http_methods(["GET", "POST"])
def set_password(request):
    if not request.user.must_change_password:
        return redirect("accounts:change_password")
    return _password_page(request, FirstPasswordForm, first=True)


@viewer_may_write
@sensitive_post_parameters("old_password", "new_password1", "new_password2")
@never_cache
@require_http_methods(["GET", "POST"])
def change_password(request):
    return _password_page(request, ChangeOwnPasswordForm, first=False)


# ---------------------------------------------------------------- user management


@admin_required
@require_http_methods(["GET"])
def users(request):
    status_filter = request.GET.get("status", "")
    locked = services.locked_usernames()
    rows = []
    for user in User.objects.order_by("-is_active", "role", "full_name", "username"):
        key = services.status_key(user, locked)
        if status_filter and key != status_filter:
            continue
        rows.append({"user": user, "status_key": key, "status": services.STATUSES[key]})
    return render(
        request,
        "accounts/users.html",
        {
            "rows": rows,
            "statuses": services.STATUSES,
            "status_filter": status_filter,
            "admin_count": services.active_admin_count(),
        },
    )


@admin_required
@never_cache
@require_http_methods(["GET", "POST"])
def user_create(request):
    form = CreateUserForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user, password = services.create_user(
            actor=request.user,
            full_name=form.cleaned_data["full_name"],
            username=form.cleaned_data["username"],
            role=form.cleaned_data["role"],
            request=request,
        )
        return render(
            request,
            "accounts/temporary_password.html",
            {"target": user, "password": password, "created": True},
        )
    return render(request, "accounts/user_form.html", {"form": form})


ACTIONS = {
    "role": {
        "title": "Change role",
        "button": "Change role",
        "text": "Administrators can change data; viewers can only read.",
    },
    "reset-password": {
        "title": "Reset password",
        "button": "Reset password",
        "text": "A new temporary password is shown once. The user must replace it at their "
        "next sign-in, and is signed out everywhere now.",
    },
    "disable": {
        "title": "Disable account",
        "button": "Disable",
        "text": "The user is signed out and cannot sign in until the account is enabled again. "
        "Nothing is deleted.",
    },
    "enable": {
        "title": "Enable account",
        "button": "Enable",
        "text": "The user can sign in again with their current password.",
    },
    "unlock": {
        "title": "Unlock account",
        "button": "Unlock",
        "text": "Clears the failed sign-in attempts so the user can sign in at once.",
    },
    "two-step-reset": {
        "title": "Turn off two-step sign-in",
        "button": "Turn off two-step sign-in",
        "text": "For an administrator who lost the phone with the authenticator app. They sign "
        "in with their password only, and can turn two-step sign-in on again from their "
        "account page.",
    },
}


def _action_page(
    request, target, action, *, form=None, warning="", error="", reason_error="", status=200
):
    return render(
        request,
        "accounts/user_action.html",
        {
            "target": target,
            "action": action,
            "info": ACTIONS[action],
            "form": form,
            "warning": warning,
            "error": error,
            "reason_error": reason_error,
            "reason": request.POST.get("reason", "") if request.method == "POST" else "",
            "status_label": services.STATUSES[services.status_key(target)],
        },
        status=status,
    )


def _guarded_change(request, target, action, *, disabling=False, new_role=None, form=None):
    """Apply the administrator-count rules; return a response if the change must stop here."""
    allowed, needs_confirm, message = services.check_admin_change(
        actor=request.user, target=target, disabling=disabling, new_role=new_role
    )
    if not allowed:
        return _action_page(request, target, action, form=form, error=message, status=400)
    if needs_confirm and request.POST.get("confirm") != "yes":
        return _action_page(request, target, action, form=form, warning=message)
    return None


@admin_required
@require_http_methods(["GET", "POST"])
def user_role(request, pk):
    target = get_object_or_404(User, pk=pk)
    form = RoleForm(request.POST or None, initial={"role": target.role})
    if request.method == "POST" and form.is_valid():
        new_role = form.cleaned_data["role"]
        stop = _guarded_change(request, target, "role", new_role=new_role, form=form)
        if stop:
            return stop
        services.change_role(actor=request.user, target=target, role=new_role, request=request)
        messages.info(request, f"{target.username} is now {target.get_role_display().lower()}.")
        return redirect("accounts:users")
    return _action_page(request, target, "role", form=form)


@admin_required
@never_cache
@require_http_methods(["GET", "POST"])
def user_reset_password(request, pk):
    target = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        password = services.reset_password(actor=request.user, target=target, request=request)
        return render(
            request,
            "accounts/temporary_password.html",
            {"target": target, "password": password, "created": False},
        )
    return _action_page(request, target, "reset-password")


@admin_required
@require_http_methods(["GET", "POST"])
def user_disable(request, pk):
    target = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        stop = _guarded_change(request, target, "disable", disabling=True)
        if stop:
            return stop
        services.set_active(actor=request.user, target=target, active=False, request=request)
        messages.info(request, f"{target.username} is disabled.")
        return redirect("accounts:users")
    allowed, needs_confirm, message = services.check_admin_change(
        actor=request.user, target=target, disabling=True
    )
    return _action_page(
        request,
        target,
        "disable",
        warning=message if allowed and needs_confirm else "",
        error="" if allowed else message,
    )


@admin_required
@require_http_methods(["GET", "POST"])
def user_enable(request, pk):
    target = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        services.set_active(actor=request.user, target=target, active=True, request=request)
        messages.info(request, f"{target.username} is enabled.")
        return redirect("accounts:users")
    return _action_page(request, target, "enable")


@admin_required
@require_http_methods(["GET", "POST"])
def user_unlock(request, pk):
    target = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        services.unlock(actor=request.user, target=target, request=request)
        messages.info(request, f"{target.username} is unlocked.")
        return redirect("accounts:users")
    return _action_page(request, target, "unlock")


# ---------------------------------------------------------------- two-step sign-in (S15)


@admin_required
@sensitive_post_parameters("code")
@never_cache
@require_http_methods(["GET", "POST"])
def two_step(request):
    """Turn two-step sign-in on (QR code, first code) or off (current code). Administrators."""
    user = request.user
    error = ""
    if user.two_step_on:
        if request.method == "POST":
            if services.turn_off_two_step(
                user=user, code=request.POST.get("code", ""), request=request
            ):
                messages.success(request, "Two-step sign-in is off.")
                return redirect("accounts:two_step")
            error = WRONG_SETUP_CODE
        context = {"on": True, "error": error}
    else:
        secret = request.session.get(SETUP) or totp.new_secret()
        request.session[SETUP] = secret
        if request.method == "POST":
            if services.turn_on_two_step(
                user=user, secret=secret, code=request.POST.get("code", ""), request=request
            ):
                request.session.pop(SETUP, None)
                messages.success(request, "Two-step sign-in is on.")
                return redirect("accounts:two_step")
            error = WRONG_SETUP_CODE
        uri = totp.provisioning_uri(secret, user.username)
        context = {
            "on": False,
            "error": error,
            # omitsize: a viewBox instead of a fixed size, so the code scales to its box
            # (with a fixed size the page's 200 px box cropped it; S15 QA run 2026-12-01).
            "qr_svg": segno.make(uri, error="m").svg_inline(
                scale=5,
                dark="#111827",
                light="#ffffff",
                title="QR code for DC Catalog",
                omitsize=True,
            ),
            "key": totp.grouped(secret),
        }
    return render(request, "accounts/two_step.html", context, status=400 if error else 200)


@admin_required
@require_http_methods(["GET", "POST"])
def user_two_step_reset(request, pk):
    """Another administrator turns two-step sign-in off for an account that lost its phone."""
    target = get_object_or_404(User, pk=pk)
    if target.pk == request.user.pk:
        return _action_page(
            request,
            target,
            "two-step-reset",
            error="Use your account page to turn off your own two-step sign-in.",
            status=400,
        )
    if not target.two_step_on:
        return _action_page(
            request,
            target,
            "two-step-reset",
            error=f"Two-step sign-in is already off for {target.username}.",
            status=400 if request.method == "POST" else 200,
        )
    if request.method == "POST":
        reason = request.POST.get("reason", "").strip()
        if not reason:
            return _action_page(
                request, target, "two-step-reset", reason_error="Give a reason.", status=400
            )
        services.reset_two_step(actor=request.user, target=target, reason=reason, request=request)
        messages.info(request, f"Two-step sign-in is off for {target.username}.")
        return redirect("accounts:users")
    return _action_page(request, target, "two-step-reset")


# ---------------------------------------------------------------- S17: API tokens


def _api_tokens_page(request, target, *, errors=None, values=None, status=200):
    return render(
        request,
        "accounts/api_tokens.html",
        {
            "target": target,
            "tokens": target.api_tokens.select_related("created_by", "revoked_by"),
            "errors": errors or {},
            "values": values or {},
            "status_label": services.STATUSES[services.status_key(target)],
        },
        status=status,
    )


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def user_api_tokens(request, pk):
    """An administrator issues read-only API tokens for a user (S17 A1)."""
    target = get_object_or_404(User, pk=pk)
    if request.method == "GET":
        return _api_tokens_page(request, target)
    name = request.POST.get("name", "").strip()
    reason = request.POST.get("reason", "").strip()
    errors = {}
    if not name:
        errors["name"] = "Give the token a name."
    elif len(name) > 100:
        errors["name"] = "Keep the name to 100 characters."
    if not reason:
        errors["reason"] = "Give a reason."
    if errors:
        values = {"name": name, "reason": reason}
        return _api_tokens_page(request, target, errors=errors, values=values, status=400)
    token, raw = services.issue_api_token(
        actor=request.user, target=target, name=name, reason=reason, request=request
    )
    # Shown on this answer only: never stored, never put in a message or a redirect.
    return render(
        request, "accounts/api_token_issued.html", {"target": target, "token": token, "raw": raw}
    )


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def user_api_token_revoke(request, pk, token_pk):
    target = get_object_or_404(User, pk=pk)
    token = get_object_or_404(target.api_tokens, pk=token_pk)
    error = ""
    if request.method == "POST" and token.active:
        reason = request.POST.get("reason", "").strip()
        if not reason:
            error = "Give a reason."
        else:
            services.revoke_api_token(
                actor=request.user, token=token, reason=reason, request=request
            )
            messages.info(request, f"API token “{token.name}” revoked.")
            return redirect("accounts:user_api_tokens", pk=target.pk)
    return render(
        request,
        "accounts/api_token_revoke.html",
        {"target": target, "token": token, "error": error},
        status=400 if error else 200,
    )
