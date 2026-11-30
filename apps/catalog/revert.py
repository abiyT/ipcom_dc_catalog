"""Revert a change from the change log (PRD administrator workflows; WF-10 note 4).

A revert puts back what one change did, newest row first, in one transaction, and is itself a
change ("Revert", linked both ways). Fields the change edited go back to their values before
it; a link it created is decommissioned and an override it created is ended (nothing is ever
deleted). It is refused, changing nothing, when:

- the change was already reverted;
- it created racks, panels, positions or ports, which are never removed (the site build);
- anything in it has been changed again since: revert the newest change first (S12 A2);
- the result would break a rule (for example, the old position is now used by another link).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.apps import apps
from django.db import IntegrityError, transaction

from . import rules
from .changes import (
    HIDDEN,
    HISTORY_MODELS,
    FieldChange,
    history_rows,
    override_text,
    show,
)
from .history import change_reason, current_change_id
from .models import Change, Link, PortOverride, TrunkPosition

# Created objects of these models can be undone without removing anything.
UNDOABLE = {"Link": "decommissioned", "PortOverride": "ended"}
# Fields a revert never writes: identity and source.
FIXED = {"id", "number"}


class RevertRefused(Exception):
    """The revert can't be done; the message says why, in plain words."""


@dataclass
class Step:
    model: str
    instance: object
    title: str
    created: bool
    target: dict = field(default_factory=dict)
    fields: list[FieldChange] = field(default_factory=list)

    @property
    def outcome(self) -> str:
        if self.created:
            return UNDOABLE[self.model]
        return "goes back"


@dataclass
class RevertPlan:
    change: Change
    steps: list[Step] = field(default_factory=list)
    refusal: str = ""

    @property
    def summary(self) -> str:
        """For example "377 links will be decommissioned"."""
        parts = []
        created_links = sum(1 for s in self.steps if s.created and s.model == "Link")
        created_overrides = sum(1 for s in self.steps if s.created and s.model == "PortOverride")
        restored = sum(1 for s in self.steps if not s.created)
        if created_links:
            noun = "link" if created_links == 1 else "links"
            parts.append(f"{created_links} {noun} will be decommissioned")
        if created_overrides:
            noun = "override" if created_overrides == 1 else "overrides"
            parts.append(f"{created_overrides} port {noun} will be ended")
        if restored:
            noun = "object goes" if restored == 1 else "objects go"
            parts.append(f"{restored} {noun} back to the values before the change")
        return "; ".join(parts)


def _model(name: str):
    return apps.get_model("catalog", name)


def _title(name: str, instance) -> str:
    if name == "Link":
        return instance.link_id
    if name == "PortOverride":
        return override_text(instance.link.number, instance.a_port, instance.b_port)
    if name == "CatalogSetting":
        return "QR code address"
    if name == "RackTemplateSlot":
        return f"{instance.template.name} · U{instance.u_position}"
    if name in ("RackTemplate", "PanelTemplate"):
        return instance.name
    return getattr(instance, "label", None) or str(instance)


def _instances(name: str, ids):
    queryset = _model(name).objects.filter(pk__in=ids)
    if name == "Port":
        queryset = queryset.select_related("position__panel__rack__room__site")
    elif name == "PortOverride":
        queryset = queryset.select_related("link")
    elif name == "TrunkPosition":
        queryset = queryset.select_related("panel__rack__room__site")
    return {obj.pk: obj for obj in queryset}


def plan_revert(change: Change) -> RevertPlan:
    """What reverting `change` would do, or why it can't be done."""
    plan = RevertPlan(change)
    later = change.reverted_by_change
    if later is not None:
        plan.refusal = f"Change #{change.pk} was already reverted (#{later.pk})."
        return plan

    rows = history_rows(change.pk)
    structure = [
        name
        for name, found in rows.items()
        if name not in UNDOABLE and any(r["history_type"] == "+" for r in found)
    ]
    if "Site" in structure:
        plan.refusal = (
            "A site build can't be reverted: racks, panels and positions are never removed."
        )
        return plan
    templates = {"RackTemplate", "PanelTemplate", "RackTemplateSlot"}
    if structure and set(structure) <= templates:
        if set(structure) == {"RackTemplateSlot"}:
            plan.refusal = (
                f"Change #{change.pk} added a panel to a template, which is never removed, so "
                "it can't be reverted. Remove the panel in the template editor instead."
            )
        else:
            plan.refusal = (
                f"Change #{change.pk} created a template, which is never removed, so it can't "
                "be reverted."
            )
        return plan
    if structure:
        plan.refusal = (
            f"Change #{change.pk} created racks, panels or positions, which are never removed, "
            "so it can't be reverted."
        )
        return plan

    history: dict[str, list[dict]] = {}
    # Newest first: every object must still be as this change left it. A later change that
    # was itself reverted leaves the object as it was, so it doesn't count (S12 A2).
    for name in HISTORY_MODELS:
        if name not in rows:
            continue
        left: dict[int, dict] = {}
        for r in rows[name]:
            left[r["id"]] = r
        # Every history row of these objects, newest first: the latest shows the object now,
        # and the last row before this change shows what the revert goes back to.
        history[name] = list(
            _model(name).history.filter(id__in=set(left)).order_by("id", "-history_id").values()
        )
        latest = {}
        for r in history[name]:
            latest.setdefault(r["id"], r)
        for now in latest.values():
            after = left[now["id"]]
            if now["history_change"] != change.pk and _state(now) != _state(after):
                instance = _instances(name, [now["id"]])[now["id"]]
                plan.refusal = (
                    f"{_title(name, instance)} has changed since "
                    f"(change #{now['history_change']}). Revert that first."
                )
                return plan

    # Steps: objects in the order their last row was written, newest first.
    ordered = []
    for name, found in rows.items():
        if name in HIDDEN:
            continue
        by_object: dict[int, list[dict]] = {}
        for r in found:
            by_object.setdefault(r["id"], []).append(r)
        for object_id, object_rows in by_object.items():
            ordered.append(
                (
                    object_rows[-1]["history_date"],
                    object_rows[-1]["history_id"],
                    name,
                    object_id,
                    object_rows,
                )
            )
    ordered.sort(key=lambda item: (item[0], item[1]), reverse=True)

    instances = {name: _instances(name, {o[3] for o in ordered if o[2] == name}) for name in rows}
    previous: dict[str, dict[int, dict]] = {name: {} for name in rows}
    for name, found in history.items():
        first = {}
        for r in rows[name]:
            first.setdefault(r["id"], r["history_id"])
        for r in found:  # newest first per object
            if r["history_id"] < first[r["id"]] and r["id"] not in previous[name]:
                previous[name][r["id"]] = r
    # Link ends never change (catalog_link_ends_fixed), so labels are needed only if they did.
    ends_differ = any(
        (row.get("end_a_id"), row.get("end_b_id"))
        != (instances["Link"][object_id].end_a_id, instances["Link"][object_id].end_b_id)
        for object_id, row in previous.get("Link", {}).items()
    )
    endpoints = _endpoint_labels(ordered, previous, instances) if ends_differ else {}
    for _date, _hid, name, object_id, object_rows in ordered:
        instance = instances[name][object_id]
        created = object_rows[0]["history_type"] == "+"
        step = Step(name, instance, _title(name, instance), created)
        if created:
            attname = "status" if name == "Link" else "active"
            value = Link.Status.DECOMMISSIONED if name == "Link" else False
            if getattr(instance, attname) != value:
                step.target[attname] = value
                step.fields.append(
                    FieldChange(
                        "Status" if name == "Link" else "State",
                        show(attname, getattr(instance, attname), endpoints),
                        show(attname, value, endpoints),
                    )
                )
        else:
            before = previous[name].get(object_id, {})
            for model_field in type(instance)._meta.concrete_fields:
                attname = model_field.attname
                if attname in FIXED or attname not in before:
                    continue
                if getattr(instance, attname) != before[attname]:
                    step.target[attname] = before[attname]
                    step.fields.append(
                        FieldChange(
                            str(model_field.verbose_name).capitalize(),
                            show(attname, getattr(instance, attname), endpoints),
                            show(attname, before[attname], endpoints),
                        )
                    )
        if step.target:
            plan.steps.append(step)
    return plan


def _state(row: dict) -> dict:
    """The object's values in a history row (history bookkeeping left out)."""
    return {k: v for k, v in row.items() if not k.startswith("history_")}


def _endpoint_labels(ordered, previous, instances) -> dict[int, str]:
    ids = set()
    for _d, _h, name, object_id, _rows in ordered:
        if name == "Link":
            link = instances[name][object_id]
            ids.update({link.end_a_id, link.end_b_id})
    return {
        p.endpoint_id: p.label
        for p in TrunkPosition.objects.filter(endpoint_id__in=ids).select_related(
            "panel__rack__room__site"
        )
    }


def revert(change: Change, *, reason: str, user) -> Change:
    """Revert `change` as one new change; raise RevertRefused with a plain message if not."""
    if not reason or not reason.strip():
        raise RevertRefused(rules.REASON_REQUIRED)
    plan = plan_revert(change)
    if plan.refusal:
        raise RevertRefused(plan.refusal)
    if not plan.steps:
        raise RevertRefused(f"Change #{change.pk} has nothing left to put back.")
    step = new_id = None
    try:
        # One savepoint: a refusal undoes the whole revert and leaves the caller's
        # transaction usable.
        with transaction.atomic(), change_reason(reason, user=user, reverts=change):
            for step in plan.steps:
                for attname, value in step.target.items():
                    setattr(step.instance, attname, value)
                step.instance.save()
            new_id = current_change_id()
    except IntegrityError as exc:
        raise RevertRefused(_explain(exc, step)) from exc
    return Change.objects.get(pk=new_id)


def _explain(exc: IntegrityError, step: Step | None) -> str:
    if step is None:
        return rules.explain(exc)
    instance = step.instance
    if isinstance(instance, Link):
        ends = {
            p.endpoint_id: p
            for p in TrunkPosition.objects.filter(
                endpoint_id__in=[instance.end_a_id, instance.end_b_id]
            ).select_related("panel__rack__room__site")
        }
        return rules.explain(
            exc, link=instance, a=ends.get(instance.end_a_id), b=ends.get(instance.end_b_id)
        )
    if isinstance(instance, PortOverride):
        return rules.explain(
            exc, link=instance.link, a_port=instance.a_port, b_port=instance.b_port
        )
    return rules.explain(exc)
