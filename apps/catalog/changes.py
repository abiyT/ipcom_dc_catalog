"""The change log (FR-13, WF-10): what each change did, worked out from the history it wrote.

A change (`models.Change`, #n) groups every history row one save wrote (see history.py). When
it closes, `close_change` names its action and object and records the racks and links it
touched, for the log's filters. The same code groups history written before S12 (migration
0008, `group_history`), so it reads models through an app registry: the live one, or the
migration's.

`change_detail` gives the before and after of every object in a change, for the drawer.
"""

from __future__ import annotations

import datetime
import re
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from django.apps import apps as live_apps
from django.db import connection
from django.db.models import F, Q

from . import labels

# Models with history, in the order objects are shown.
HISTORY_MODELS = [
    "Site",
    "Room",
    "Rack",
    "Panel",
    "Endpoint",
    "TrunkPosition",
    "Port",
    "Link",
    "PortOverride",
    "PanelTemplate",
    "RackTemplate",
    "RackTemplateSlot",
    "CatalogSetting",
]
LIVE = ("planned", "active")
IMPORT_REASON = re.compile(r"^(?P<reason>.*) \(import #(?P<batch>\d+), row \d+\)$", re.S)
EMPTY = "—"
DETAIL_LIMIT = 50


def _model(apps, name: str):
    return apps.get_model("catalog", name)


def _history(apps, name: str):
    return apps.get_model("catalog", f"Historical{name}")


def link_id(number: int) -> str:
    return labels.link_id(number)


def override_text(link_number: int, a_port: int, b_port: int) -> str:
    return f"{link_id(link_number)} A-P{a_port:02d} → B-P{b_port:02d}"


# ---------------------------------------------------------------- closing a change


def close_change(scope) -> None:
    """Name the change and record its racks and links, then clear the database setting.

    One query to read the change's rows (racks joined in) and one to write everything, so a
    save stays within the page speed budgets.
    """
    from .models import Change

    summary = summarise(
        live_apps,
        scope.change_id,
        scope.touched,
        action=scope.action,
        subject=scope.subject,
        reverts=scope.reverts,
    )
    with connection.cursor() as cursor:
        cursor.execute(
            f"WITH named AS (UPDATE {Change._meta.db_table} SET action = %s, subject = %s "
            "WHERE id = %s RETURNING id), "
            f"racks AS (INSERT INTO {Change.racks.through._meta.db_table} (change_id, rack_id) "
            "SELECT %s, unnest(%s::bigint[]) ON CONFLICT DO NOTHING), "
            f"links AS (INSERT INTO {Change.links.through._meta.db_table} (change_id, link_id) "
            "SELECT %s, unnest(%s::bigint[]) ON CONFLICT DO NOTHING) "
            "SELECT set_config('catalog.change', '', true) FROM named",
            [
                summary.action,
                summary.subject[:200],
                scope.change_id,
                scope.change_id,
                sorted(summary.racks),
                scope.change_id,
                sorted(summary.links),
            ],
        )


@dataclass
class Summary:
    action: str
    subject: str
    racks: set[int] = field(default_factory=set)
    links: set[int] = field(default_factory=set)


# Actions named by the code that makes the change (S14): their rows are not read to name them.
NAMED_ACTIONS = {
    "add_rack",
    "add_pod",
    "add_panel",
    "move_panel",
    "edit_template",
    "mark_installed",
}


def summarise(apps, change_id: int, touched, *, action=None, subject=None, reverts=None) -> Summary:
    """Action, object, racks and links of change `change_id` from its history rows."""
    rows = {}
    if reverts is None and action in NAMED_ACTIONS:
        summary = Summary(action, subject or "")
        summary.racks, summary.links = _touches(apps, change_id, touched, rows)
        return summary
    # A revert is named after the change it reverts, so it needs only its links' ids.
    wanted = (
        ("Link", "PortOverride")
        if reverts is not None
        else (
            "Link",
            "PortOverride",
            "Port",
            "Site",
            "CatalogSetting",
        )
    )
    for name in wanted:
        if name in touched:
            rows[name] = _rows_with_racks(apps, name, change_id)
    summary = Summary("other", "")
    links = rows.get("Link", [])
    created = [r for r in links if r["history_type"] == "+"]
    changed = [r for r in links if r["history_type"] == "~"]
    # Only live links can be decommissioned or edited (S11 A6), so a changed row that says
    # decommissioned is the decommissioning itself.
    decommissioned = [r for r in changed if r["status"] == "decommissioned"]

    if reverts is not None:
        summary.action = "revert"
        summary.subject = f"#{reverts.pk} {reverts.get_action_display()} {reverts.subject}".strip()
    elif action == "import":
        summary.action = "import"
        summary.subject = _count(len(created), "link")
    elif rows.get("Site"):
        summary.action = "build_site"
        summary.subject = rows["Site"][0]["code"]
    elif created and decommissioned:
        summary.action = "repatch"
        old = ", ".join(link_id(r["number"]) for r in decommissioned)
        new = ", ".join(link_id(r["number"]) for r in created)
        summary.subject = f"{old} → {new}"
    elif created and not changed:
        summary.action = "add_link"
        summary.subject = (
            link_id(created[0]["number"]) if len(created) == 1 else _count(len(created), "link")
        )
    elif decommissioned:
        summary.action = "decommission"
        summary.subject = ", ".join(link_id(r["number"]) for r in decommissioned)
    elif changed:
        summary.action = "edit_details"
        summary.subject = ", ".join(sorted({link_id(r["number"]) for r in changed}))
    elif rows.get("PortOverride"):
        overrides = rows["PortOverride"]
        first = overrides[0]
        number = (
            _model(apps, "Link")
            .objects.filter(pk=first["link_id"])
            .values_list("number", flat=True)[0]
        )
        ended = first["history_type"] == "~" and not first["active"]
        summary.action = "end_override" if ended else "override"
        summary.subject = override_text(number, first["a_port"], first["b_port"])
    elif rows.get("Port"):
        ports = rows["Port"]
        summary.action = "port_status"
        summary.subject = (
            port_label(apps, ports[0]["position_id"], ports[0]["number"])
            if len({r["id"] for r in ports}) == 1
            else _count(len({r["id"] for r in ports}), "port")
        )
    elif rows.get("CatalogSetting"):
        summary.action = "qr_address"
        summary.subject = "QR code address"
    else:
        name = next((n for n in HISTORY_MODELS if n in touched), "")
        summary.subject = _model(apps, name)._meta.verbose_name.capitalize() if name else ""

    summary.racks, summary.links = _touches(apps, change_id, touched, rows)
    return summary


def _rows_with_racks(apps, name: str, change_id: int) -> list[dict]:
    """The change's rows of one model, oldest first, with the racks they touch joined in."""
    queryset = _history(apps, name).objects.filter(history_change=change_id)
    paths = RACK_PATHS.get(name, [])
    if paths:
        queryset = queryset.annotate(**{f"rack_join_{n}": F(path) for n, path in enumerate(paths)})
    return list(queryset.order_by("history_id").values())


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def _previous(apps, name: str, rows: list[dict], change_id: int) -> dict[int, dict]:
    """For each object in `rows`, its last history row before this change."""
    if not rows:
        return {}
    first = min(r["history_id"] for r in rows)
    found = (
        _history(apps, name)
        .objects.filter(id__in={r["id"] for r in rows}, history_id__lt=first)
        .exclude(history_change=change_id)
        .order_by("id", "-history_id")
        .distinct("id")
        .values()
    )
    return {r["id"]: r for r in found}


def port_label(apps, position_id: int, number: int) -> str:
    position = (
        _model(apps, "TrunkPosition")
        .objects.select_related("panel__rack__room__site")
        .get(pk=position_id)
    )
    return f"{labels.position_label(position)}-P{number:02d}"


# Racks a history row touches, as a path from the historical model.
RACK_PATHS = {
    "Rack": ["id"],
    "Panel": ["rack_id"],
    "TrunkPosition": ["panel__rack_id"],
    "Port": ["position__panel__rack_id"],
    "Link": ["end_a__trunk_position__panel__rack_id", "end_b__trunk_position__panel__rack_id"],
    "PortOverride": [
        "link__end_a__trunk_position__panel__rack_id",
        "link__end_b__trunk_position__panel__rack_id",
    ],
}


def _touches(apps, change_id: int, touched, rows=None) -> tuple[set[int], set[int]]:
    racks: set[int] = set()
    links: set[int] = set()
    rows = rows or {}
    for name, paths in RACK_PATHS.items():
        if name not in touched:
            continue
        if name in rows:
            for r in rows[name]:
                racks.update(
                    r[f"rack_join_{n}"]
                    for n in range(len(paths))
                    if r[f"rack_join_{n}"] is not None
                )
            continue
        found = _history(apps, name).objects.filter(history_change=change_id)
        for values in found.values_list(*paths).distinct():
            racks.update(v for v in values if v is not None)
    if "Link" in rows:
        links.update(r["id"] for r in rows["Link"])
    elif "Link" in touched:
        links.update(
            _history(apps, "Link")
            .objects.filter(history_change=change_id)
            .values_list("id", flat=True)
            .distinct()
        )
    if "PortOverride" in rows:
        links.update(r["link_id"] for r in rows["PortOverride"])
    elif "PortOverride" in touched:
        links.update(
            _history(apps, "PortOverride")
            .objects.filter(history_change=change_id)
            .values_list("link_id", flat=True)
            .distinct()
        )
    if "Port" in touched and "Site" not in touched:
        # A port change counts for the link live on its position (S12 A6).
        positions = (
            _history(apps, "Port").objects.filter(history_change=change_id).values("position_id")
        )
        links.update(
            _model(apps, "Link")
            .objects.filter(status__in=LIVE)
            .filter(Q(end_a__trunk_position__in=positions) | Q(end_b__trunk_position__in=positions))
            .values_list("id", flat=True)
        )
    return racks, links


def _record_touches(apps, change, summary: Summary) -> None:
    Change = _model(apps, "Change")
    if summary.racks:
        Change.racks.through.objects.bulk_create(
            [Change.racks.through(change_id=change.pk, rack_id=r) for r in sorted(summary.racks)],
            ignore_conflicts=True,
        )
    if summary.links:
        Change.links.through.objects.bulk_create(
            [Change.links.through(change_id=change.pk, link_id=n) for n in sorted(summary.links)],
            ignore_conflicts=True,
        )


# ---------------------------------------------------------------- history written before S12


GROUP_GAP = datetime.timedelta(seconds=60)


def group_history(apps) -> int:
    """Group history rows without a change into changes (migration 0008). Returns how many.

    Import rows ("… (import #n, row r)") group by import; other rows by the same user and
    reason, each within 60 seconds of the previous one.
    """
    Change = _model(apps, "Change")
    rows = []
    for name in HISTORY_MODELS:
        for r in (
            _history(apps, name)
            .objects.filter(history_change__isnull=True)
            .values("history_id", "history_date", "history_user_id", "history_change_reason")
        ):
            rows.append((r["history_date"], name, r))
    rows.sort(key=lambda item: (item[0], HISTORY_MODELS.index(item[1]), item[2]["history_id"]))

    groups: list[dict] = []
    open_groups: dict[tuple, dict] = {}
    for date, name, r in rows:
        reason = r["history_change_reason"] or "(no reason recorded)"
        found = IMPORT_REASON.match(reason)
        if found:
            key = ("import", found["batch"])
            reason = f"{found['reason']} (import #{found['batch']})"
        else:
            key = ("rows", r["history_user_id"], reason)
        group = open_groups.get(key)
        if group is None or (key[0] == "rows" and date - group["last"] > GROUP_GAP):
            group = {
                "key": key,
                "user_id": r["history_user_id"],
                "reason": reason,
                "first": date,
                "last": date,
                "rows": defaultdict(list),
            }
            open_groups[key] = group
            groups.append(group)
        group["last"] = date
        group["rows"][name].append(r["history_id"])

    for group in groups:
        # bulk_create: no save signals, which would ask for a change reason.
        (change,) = Change.objects.bulk_create(
            [Change(user_id=group["user_id"], created_at=group["first"], reason=group["reason"])]
        )
        for name, ids in group["rows"].items():
            _history(apps, name).objects.filter(history_id__in=ids).update(history_change=change.pk)
        summary = summarise(
            apps,
            change.pk,
            set(group["rows"]),
            action="import" if group["key"][0] == "import" else None,
        )
        Change.objects.filter(pk=change.pk).update(
            action=summary.action, subject=summary.subject[:200]
        )
        _record_touches(apps, change, summary)
    return len(groups)


# ---------------------------------------------------------------- before and after (drawer)


FIELDS = {
    "Link": [
        ("status", "Status"),
        ("end_a_id", "End A"),
        ("end_b_id", "End B"),
        ("media", "Media"),
        ("trunk_type", "Trunk type"),
        ("cable_id", "Cable ID"),
        ("length_m", "Length"),
        ("polarity", "MPO polarity"),
        ("install_date", "Install date"),
        ("note", "Note"),
    ],
    "Port": [("condition", "Condition"), ("note", "Note")],
    "PortOverride": [
        ("a_port", "End A port"),
        ("b_port", "End B port"),
        ("reason", "Reason"),
        ("active", "State"),
    ],
    "CatalogSetting": [("qr_base_url", "QR code address")],
    "Rack": [("code", "Code"), ("role", "Role"), ("height_u", "Height")],
    "Panel": [("u_position", "U position"), ("media", "Media"), ("roles", "Standard links")],
    "RackTemplate": [("name", "Name"), ("role", "Role"), ("height_u", "Height")],
    "RackTemplateSlot": [
        ("u_position", "U position"),
        ("panel_template_id", "Panel template"),
        ("roles", "Standard links"),
        ("active", "In the template"),
    ],
    "PanelTemplate": [("name", "Name"), ("media", "Media"), ("position_count", "Positions")],
}
# Shown for created objects; changed objects show every field that differs.
CREATED_FIELDS = {
    "Link": ["status", "end_a_id", "end_b_id", "trunk_type"],
    "PortOverride": ["a_port", "b_port", "reason"],
}
# Objects people don't see as such: summarised by count only.
HIDDEN = {"Endpoint"}
STATUS = {"planned": "Planned", "active": "Active", "decommissioned": "Decommissioned"}
CONDITION = {"ok": "Normal", "faulty": "Faulty", "reserved": "Reserved"}


@dataclass
class FieldChange:
    name: str
    before: str
    after: str


@dataclass
class ObjectChange:
    model: str
    object_id: int
    title: str
    created: bool
    fields: list[FieldChange] = field(default_factory=list)
    url: str = ""


@dataclass
class ChangeDetail:
    change: object
    objects: list[ObjectChange]
    more: int
    racks: list[str]
    counts: dict[str, int]

    @property
    def link_url(self) -> str:
        """The "Open link" target: the link the change created, or the one link it changed."""
        links = [o for o in self.objects if o.model == "Link"]
        created = [o for o in links if o.created]
        if len(created) == 1 and not self.more:
            return created[0].url
        urls = {o.url for o in links} or {
            o.url for o in self.objects if o.model == "PortOverride" and o.url
        }
        return urls.pop() if len(urls) == 1 and not self.more else ""


def show(name: str, value, endpoints: dict[int, str]) -> str:
    if value is None or value == "":
        return EMPTY
    if name == "status":
        return STATUS.get(value, str(value))
    if name == "condition":
        return CONDITION.get(value, str(value))
    if name in ("end_a_id", "end_b_id"):
        return endpoints.get(value, f"endpoint {value}")
    if name == "length_m":
        return f"{Decimal(value).normalize():f} m"
    if name == "install_date":
        return f"{value.day} {value:%b %Y}"
    if name in ("a_port", "b_port"):
        return f"P{value:02d}"
    if name == "active":
        return "Active" if value else "Ended"
    if name == "roles":
        from .growth import roles_text

        return roles_text(value)
    if name == "panel_template_id":
        from .models import PanelTemplate

        found = PanelTemplate.objects.filter(pk=value).values_list("name", flat=True).first()
        return found or f"panel template {value}"
    if name == "media":
        return {"fiber": "Fiber", "copper": "Copper"}.get(value, str(value))
    return str(value)


def history_rows(change_id: int) -> dict[str, list[dict]]:
    """Every history row of the change, by model, oldest first (one query per model)."""
    from django.db import connection

    tables = []
    for name in HISTORY_MODELS:
        tables.append((name, _history(live_apps, name)._meta.db_table))
    union = " UNION ALL ".join(
        f"SELECT %s AS model, COUNT(*) FROM {table} WHERE history_change = %s"
        for _, table in tables
    )
    params = []
    for name, _ in tables:
        params += [name, change_id]
    with connection.cursor() as cursor:
        cursor.execute(union, params)
        present = [name for name, count in cursor.fetchall() if count]
    rows = {}
    for name in present:
        rows[name] = list(
            _history(live_apps, name)
            .objects.filter(history_change=change_id)
            .order_by("history_id")
            .values()
        )
    return rows


def change_detail(change, limit: int = DETAIL_LIMIT) -> ChangeDetail:
    """Before and after for each object in `change`; the first `limit` objects in full."""
    rows = history_rows(change.pk)
    counts = {name: len({r["id"] for r in found}) for name, found in rows.items()}
    objects: list[tuple[str, int, list[dict]]] = []
    for name in HISTORY_MODELS:
        if name in HIDDEN or name not in rows:
            continue
        by_object: dict[int, list[dict]] = {}
        for r in rows[name]:
            by_object.setdefault(r["id"], []).append(r)
        objects.extend((name, object_id, found) for object_id, found in by_object.items())
    shown, more = objects[:limit], max(0, len(objects) - limit)

    previous: dict[tuple[str, int], dict] = {}
    for name in {n for n, _, _ in shown}:
        changed = [
            found[0] for n, _, found in shown if n == name and found[0]["history_type"] != "+"
        ]
        for object_id, row in _previous(live_apps, name, changed, change.pk).items():
            previous[(name, object_id)] = row

    titles, urls, endpoints = _titles(shown, previous)
    result = []
    for name, object_id, found in shown:
        first, last = found[0], found[-1]
        before = previous.get((name, object_id))
        created = first["history_type"] == "+"
        fields = []
        for attname, title in FIELDS.get(name, []):
            if created:
                if attname not in CREATED_FIELDS.get(name, [a for a, _ in FIELDS.get(name, [])]):
                    continue
                if last.get(attname) in (None, ""):
                    continue
                fields.append(FieldChange(title, "", show(attname, last.get(attname), endpoints)))
            elif before is not None and before.get(attname) != last.get(attname):
                fields.append(
                    FieldChange(
                        title,
                        show(attname, before.get(attname), endpoints),
                        show(attname, last.get(attname), endpoints),
                    )
                )
        result.append(
            ObjectChange(
                name,
                object_id,
                titles.get((name, object_id), f"{name} {object_id}"),
                created,
                fields,
                urls.get((name, object_id), ""),
            )
        )
    racks = list(change.racks.select_related("room__site").order_by("room__code", "code")[:20])
    return ChangeDetail(change, result, more, [r.label for r in racks], counts)


def _titles(shown, previous):
    """Display titles and page URLs for the shown objects, and labels for link ends."""
    from django.urls import reverse

    from .models import (
        Link,
        Panel,
        PanelTemplate,
        Port,
        PortOverride,
        Rack,
        RackTemplate,
        RackTemplateSlot,
        Room,
        Site,
        TrunkPosition,
    )

    ids = defaultdict(set)
    endpoint_ids = set()
    for name, object_id, found in shown:
        ids[name].add(object_id)
        if name == "Link":
            for r in found + (
                [previous[(name, object_id)]] if (name, object_id) in previous else []
            ):
                endpoint_ids.update({r["end_a_id"], r["end_b_id"]})
    titles, urls = {}, {}
    endpoints = {
        p.endpoint_id: p.label
        for p in TrunkPosition.objects.filter(endpoint_id__in=endpoint_ids).select_related(
            "panel__rack__room__site"
        )
    }
    for link in Link.objects.filter(pk__in=ids["Link"]):
        titles[("Link", link.pk)] = link.link_id
        urls[("Link", link.pk)] = reverse("catalog:link", args=[link.link_id])
    for override in PortOverride.objects.filter(pk__in=ids["PortOverride"]).select_related("link"):
        titles[("PortOverride", override.pk)] = override_text(
            override.link.number, override.a_port, override.b_port
        )
        urls[("PortOverride", override.pk)] = reverse("catalog:link", args=[override.link.link_id])
    for port in Port.objects.filter(pk__in=ids["Port"]).select_related(
        "position__panel__rack__room__site"
    ):
        titles[("Port", port.pk)] = port.label
    for rack in Rack.objects.filter(pk__in=ids["Rack"]).select_related("room__site"):
        titles[("Rack", rack.pk)] = rack.label
        urls[("Rack", rack.pk)] = reverse("catalog:rack", args=[rack.pk])
    for panel in Panel.objects.filter(pk__in=ids["Panel"]).select_related("rack__room__site"):
        titles[("Panel", panel.pk)] = panel.label
    for position in TrunkPosition.objects.filter(pk__in=ids["TrunkPosition"]).select_related(
        "panel__rack__room__site"
    ):
        titles[("TrunkPosition", position.pk)] = position.label
    for site in Site.objects.filter(pk__in=ids["Site"]):
        titles[("Site", site.pk)] = site.code
    for room in Room.objects.filter(pk__in=ids["Room"]).select_related("site"):
        titles[("Room", room.pk)] = f"{room.site.code}-{room.code}"
    for template in RackTemplate.objects.filter(pk__in=ids["RackTemplate"]):
        titles[("RackTemplate", template.pk)] = template.name
        urls[("RackTemplate", template.pk)] = reverse(
            "catalog:admin_rack_template", args=[template.pk]
        )
    for slot in RackTemplateSlot.objects.filter(pk__in=ids["RackTemplateSlot"]).select_related(
        "template"
    ):
        titles[("RackTemplateSlot", slot.pk)] = f"{slot.template.name} · U{slot.u_position}"
    for template in PanelTemplate.objects.filter(pk__in=ids["PanelTemplate"]):
        titles[("PanelTemplate", template.pk)] = template.name
        urls[("PanelTemplate", template.pk)] = reverse(
            "catalog:admin_panel_template", args=[template.pk]
        )
    if ids["CatalogSetting"]:
        for object_id in ids["CatalogSetting"]:
            titles[("CatalogSetting", object_id)] = "QR code address"
    return titles, urls, endpoints
