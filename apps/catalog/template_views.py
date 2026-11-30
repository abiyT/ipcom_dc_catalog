"""Templates (S14; WF-13): the standard racks and panels used to grow the site.

The list on the left with usage counts, the editor on the right. Changing a template does not
change racks already built from it (PRD), and the page says so. Administrators only.
"""

from __future__ import annotations

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from apps.accounts.decorators import admin_required

from . import growth
from .editing import reason_of
from .models import Media, PanelTemplate, PositionRole, Rack, RackTemplate

NEW_ROWS = 1


def _base_context(**extra) -> dict:
    context = {
        "rack_templates": growth.rack_templates(),
        "panel_templates": growth.panel_templates(),
        "role_choices": PositionRole.choices,
        "rack_roles": Rack.Role.choices,
        "media_choices": Media.choices,
        "positions": range(1, 5),
        "errors": [],
        "reason": "",
    }
    context.update(extra)
    return context


@never_cache
@admin_required
@require_safe
def templates_page(request):
    return render(request, "catalog/templates.html", _base_context(editor=None))


# ---------------------------------------------------------------- rack templates


def _int(value):
    try:
        return int(str(value).strip().upper().lstrip("U"))
    except (TypeError, ValueError):
        return None


def _rows_from(data) -> list[growth.SlotRow]:
    """Panel rows from the editor form; removed rows left out, a filled new row added."""
    panel_templates = {pt.pk: pt for pt in PanelTemplate.objects.all()}
    rows = []
    count = _int(data.get("rows")) or 0
    for i in range(count):
        if data.get(f"remove_{i}") == "1":
            continue
        rows.append(
            growth.SlotRow(
                _int(data.get(f"u_{i}")),
                panel_templates.get(_int(data.get(f"panel_{i}"))),
                [data.get(f"role_{i}_{n}", "") for n in range(1, 5)],
            )
        )
    if (data.get("new_u") or "").strip():
        rows.append(
            growth.SlotRow(
                _int(data.get("new_u")),
                panel_templates.get(_int(data.get("new_panel"))),
                [data.get(f"new_role_{n}", "") for n in range(1, 5)],
            )
        )
    return rows


def _editor_rows(rows: list[growth.SlotRow]) -> list[dict]:
    shown = []
    for row in sorted(rows, key=lambda r: -(r.u or 0)):
        count = row.panel_template.position_count if row.panel_template else 4
        roles = (list(row.roles) + [""] * 4)[:count]
        shown.append(
            {
                "u": row.u,
                "panel_template": row.panel_template,
                "roles": roles,
                "text": growth.roles_text(roles),
            }
        )
    return shown


def _rack_editor(request, template, *, values=None, rows=None, errors=None, status=200):
    if rows is None:
        rows = (
            [
                growth.SlotRow(s.u_position, s.panel_template, list(s.roles))
                for s in template.slots.filter(active=True).select_related("panel_template")
            ]
            if template is not None
            else []
        )
    values = values or {
        "name": template.name if template else "",
        "role": template.role if template else Rack.Role.IT,
        "height": template.height_u if template else 42,
    }
    used_by = template.racks.count() if template is not None else 0
    return render(
        request,
        "catalog/templates.html",
        _base_context(
            editor="rack",
            template=template,
            values=values,
            rows=_editor_rows(rows),
            used_by=used_by,
            errors=errors or [],
            reason=request.POST.get("reason", "") if request.method == "POST" else "",
        ),
        status=status,
    )


def _save_rack(request, template):
    data = request.POST
    errors: list[str] = []
    rows = _rows_from(data)
    reason = reason_of(request, errors)
    values = {
        "name": data.get("name", ""),
        "role": data.get("role", ""),
        "height": data.get("height", ""),
    }
    if not errors:
        try:
            saved = growth.save_rack_template(
                template,
                name=values["name"],
                role=values["role"],
                height=values["height"],
                rows=rows,
                reason=reason,
                user=request.user,
            )
        except growth.GrowError as exc:
            errors.append(str(exc))
        else:
            messages.success(request, f"Saved {saved.name}.")
            return redirect("catalog:admin_rack_template", saved.pk)
    return _rack_editor(request, template, values=values, rows=rows, errors=errors, status=400)


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def rack_template(request, pk):
    template = get_object_or_404(RackTemplate, pk=pk)
    if request.method == "POST":
        return _save_rack(request, template)
    return _rack_editor(request, template)


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def rack_template_new(request):
    if request.method == "POST":
        return _save_rack(request, None)
    return _rack_editor(request, None)


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def rack_template_duplicate(request, pk):
    template = get_object_or_404(RackTemplate, pk=pk)
    errors: list[str] = []
    if request.method == "POST":
        reason = reason_of(request, errors)
        if not errors:
            try:
                copy = growth.duplicate_rack_template(template, reason=reason, user=request.user)
            except growth.GrowError as exc:
                errors.append(str(exc))
            else:
                messages.success(request, f"Created {copy.name}.")
                return redirect("catalog:admin_rack_template", copy.pk)
    return render(
        request,
        "catalog/templates.html",
        _base_context(
            editor="duplicate",
            template=template,
            errors=errors,
            reason=request.POST.get("reason", "") if request.method == "POST" else "",
        ),
        status=400 if errors else 200,
    )


# ---------------------------------------------------------------- panel templates


def _panel_editor(request, template, *, values=None, errors=None, status=200):
    values = values or {
        "name": template.name if template else "",
        "media": template.media if template else Media.FIBER,
        "positions": template.position_count if template else 4,
    }
    used_by = template.slots.filter(active=True).count() if template is not None else 0
    return render(
        request,
        "catalog/templates.html",
        _base_context(
            editor="panel",
            template=template,
            values=values,
            used_by=used_by,
            errors=errors or [],
            reason=request.POST.get("reason", "") if request.method == "POST" else "",
        ),
        status=status,
    )


def _save_panel(request, template):
    data = request.POST
    errors: list[str] = []
    reason = reason_of(request, errors)
    values = {
        "name": data.get("name", ""),
        "media": data.get("media", ""),
        "positions": data.get("positions", ""),
    }
    if not errors:
        try:
            saved = growth.save_panel_template(
                template,
                name=values["name"],
                media=values["media"],
                positions=values["positions"],
                reason=reason,
                user=request.user,
            )
        except growth.GrowError as exc:
            errors.append(str(exc))
        else:
            messages.success(request, f"Saved {saved.name}.")
            return redirect("catalog:admin_panel_template", saved.pk)
    return _panel_editor(request, template, values=values, errors=errors, status=400)


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def panel_template(request, pk):
    template = get_object_or_404(PanelTemplate, pk=pk)
    if request.method == "POST":
        return _save_panel(request, template)
    return _panel_editor(request, template)


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def panel_template_new(request):
    if request.method == "POST":
        return _save_panel(request, None)
    return _panel_editor(request, None)
