"""Change log pages (FR-13, WF-10): the log with filters and drawer, revert, and CSV export.

Everyone signed in reads the log and exports it; only administrators revert (S12 A7).
"""

from __future__ import annotations

import csv
import datetime
import io
import re
from dataclasses import dataclass, field
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from apps.accounts.decorators import admin_required

from . import rules
from .changes import change_detail
from .link_view import user_name
from .models import Change, Rack
from .revert import RevertRefused, plan_revert, revert

PAGE_SIZE = 50
PERIODS = [("7", "Last 7 days"), ("30", "Last 30 days"), ("90", "Last 90 days"), ("all", "All")]
DEFAULT_PERIOD = "30"
RACK_LABEL = re.compile(r"^(?:(?P<site>DC\d{2})-)?(?P<room>[A-Z0-9]+)-(?P<rack>[A-Z0-9]+)$")
LINK_ID = re.compile(r"^L?(\d{1,6})$")


@dataclass
class Filters:
    user: str = ""
    period: str = DEFAULT_PERIOD
    date_from: str = ""
    date_to: str = ""
    rack: str = ""
    link: str = ""
    action: str = ""
    problems: list[str] = field(default_factory=list)

    def params(self, **extra) -> dict:
        found = {
            "user": self.user,
            "period": self.period if self.period != DEFAULT_PERIOD or self.link else "",
            "from": self.date_from,
            "to": self.date_to,
            "rack": self.rack,
            "link": self.link,
            "action": self.action,
        }
        found.update(extra)
        return {k: v for k, v in found.items() if v not in ("", None)}

    def query(self, **extra) -> str:
        params = self.params(**extra)
        return f"?{urlencode(params)}" if params else ""

    @property
    def active(self) -> bool:
        return bool(
            self.user
            or self.date_from
            or self.date_to
            or self.rack
            or self.link
            or self.action
            or self.period != DEFAULT_PERIOD
        )


def _date(raw: str) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError:
        return None


def read_filters(request) -> Filters:
    data = request.GET
    # A link's full change log (from the link page) covers all dates unless a period is chosen.
    default = "all" if data.get("link") and not (data.get("from") or data.get("to")) else None
    period = data.get("period", default or DEFAULT_PERIOD)
    return Filters(
        user=data.get("user", "").strip(),
        period=period if period in dict(PERIODS) else DEFAULT_PERIOD,
        date_from=data.get("from", "").strip(),
        date_to=data.get("to", "").strip(),
        rack=data.get("rack", "").strip().upper(),
        link=data.get("link", "").strip().upper(),
        action=data.get("action", "").strip() if data.get("action") in Change.Action.values else "",
    )


def filtered(filters: Filters):
    """Changes matching the filters, newest first. Unknown racks or links match nothing."""
    changes = Change.objects.select_related("user", "reverts", "reverted_by")
    if filters.user:
        changes = changes.filter(user__username=filters.user)
    start, end = _date(filters.date_from), _date(filters.date_to)
    if filters.date_from and start is None:
        filters.problems.append(f'"{filters.date_from}" is not a date.')
    if filters.date_to and end is None:
        filters.problems.append(f'"{filters.date_to}" is not a date.')
    zone = timezone.get_current_timezone()
    if start or end:
        if start:
            changes = changes.filter(
                created_at__gte=datetime.datetime.combine(start, datetime.time.min, zone)
            )
        if end:
            changes = changes.filter(
                created_at__lt=datetime.datetime.combine(
                    end + datetime.timedelta(days=1), datetime.time.min, zone
                )
            )
    elif filters.period != "all":
        changes = changes.filter(
            created_at__gte=timezone.now() - datetime.timedelta(days=int(filters.period))
        )
    if filters.rack:
        match = RACK_LABEL.match(filters.rack)
        rack = None
        if match:
            rack = Rack.objects.filter(
                room__site__code=match["site"] or "DC01",
                room__code=match["room"],
                code=match["rack"],
            ).first()
        changes = changes.filter(racks=rack) if rack else changes.none()
    if filters.link:
        match = LINK_ID.match(filters.link)
        changes = changes.filter(links__number=int(match[1])) if match else changes.none()
    if filters.action:
        changes = changes.filter(action=filters.action)
    return changes.order_by("-created_at", "-id").distinct()


def _choices():
    users = (
        get_user_model()
        .objects.filter(catalog_changes__isnull=False)
        .distinct()
        .order_by("username")
    )
    racks = Rack.objects.select_related("room__site").order_by("room__code", "code")
    return users, racks


@never_cache
@require_safe
def history(request):
    filters = read_filters(request)
    changes = filtered(filters)
    page = Paginator(changes, PAGE_SIZE).get_page(request.GET.get("page"))
    detail = None
    open_id = request.GET.get("change", "")
    if open_id:
        if not open_id.isdigit():
            raise Http404("No such change")
        change = get_object_or_404(
            Change.objects.select_related("user", "reverts", "reverted_by"), pk=int(open_id)
        )
        detail = change_detail(change)
    users, racks = _choices()
    return render(
        request,
        "catalog/history.html",
        {
            "filters": filters,
            "page": page,
            "rows": page.object_list,
            "detail": detail,
            "periods": PERIODS,
            "actions": Change.Action.choices,
            "users": users,
            "racks": racks,
            "close_url": reverse("catalog:history") + filters.query(page=_page_param(page)),
            "export_url": reverse("catalog:history_csv") + filters.query(),
        },
    )


def _page_param(page) -> str:
    return str(page.number) if page.number > 1 else ""


@never_cache
@require_safe
def history_csv(request):
    """The filtered log as CSV, UTF-8 with a byte-order mark so Excel reads it right."""
    filters = read_filters(request)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(["Change", "When", "Who", "Action", "Object", "Reason", "Reverted by"])
    zone = timezone.get_current_timezone()
    for change in filtered(filters).iterator(chunk_size=500):
        later = change.reverted_by_change
        writer.writerow(
            [
                f"#{change.pk}",
                change.created_at.astimezone(zone).isoformat(timespec="seconds"),
                user_name(change.user),
                change.get_action_display(),
                change.subject,
                change.reason,
                f"#{later.pk}" if later else "",
            ]
        )
    name = f"DC01-history-{timezone.localdate().isoformat()}.csv"
    response = HttpResponse("﻿" + buffer.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def history_revert(request, pk):
    change = get_object_or_404(
        Change.objects.select_related("user", "reverts", "reverted_by"), pk=pk
    )
    errors: list[str] = []
    reason = request.POST.get("reason", "").strip() if request.method == "POST" else ""
    if request.method == "POST":
        if not reason:
            errors.append(rules.REASON_REQUIRED)
        else:
            try:
                new = revert(change, reason=reason, user=request.user)
            except RevertRefused as exc:
                errors.append(str(exc))
            else:
                messages.success(request, f"Reverted change #{change.pk}.")
                return redirect(reverse("catalog:history") + f"?change={new.pk}")
    plan = plan_revert(change)
    if plan.refusal and plan.refusal not in errors:
        errors.insert(0, plan.refusal)
    response = render(
        request,
        "catalog/history_revert.html",
        {
            "change": change,
            "plan": plan,
            "steps": plan.steps[:50],
            "more": max(0, len(plan.steps) - 50),
            "reason": reason,
            "errors": errors,
            "cancel_url": reverse("catalog:history") + f"?change={change.pk}",
        },
    )
    if request.method == "POST" and errors:
        response.status_code = 400
    return response
