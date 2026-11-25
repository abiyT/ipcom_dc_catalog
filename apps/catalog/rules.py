"""Plain messages for connectivity rules (S11; PRD data model rules; WF-11 note 5).

Forms check the rules before saving (`check_new_link`), so the administrator gets a sentence
naming the positions and the link involved, and a refused save never uses up a link ID. The
database enforces the same rules as the final check; `explain` turns any refusal that still
reaches it into the same kind of sentence.
"""

from __future__ import annotations

import re

from django.db import IntegrityError
from django.db.models import Q

from . import labels
from .models import TRUNK_MEDIA, TRUNK_PORTS, Link, TrunkPosition

REASON_REQUIRED = "Give a reason for the change."


class RuleError(ValueError):
    """A change the rules refuse; the message is meant for the administrator."""


def _panel_label(position: TrunkPosition) -> str:
    return labels.panel_label(position.panel)


def live_link_on(position: TrunkPosition, *, ignore: Link | None = None) -> Link | None:
    links = Link.objects.filter(
        Q(end_a_id=position.endpoint_id) | Q(end_b_id=position.endpoint_id),
        status__in=Link.LIVE_STATUSES,
    )
    if ignore is not None:
        links = links.exclude(pk=ignore.pk)
    return links.order_by("number").first()


def occupied(position: TrunkPosition, link: Link) -> str:
    status = "an active" if link.status == Link.Status.ACTIVE else "a planned"
    return f"{position.label} already has {status} link ({link.link_id})."


def wrong_media(position: TrunkPosition, link_media: str) -> str:
    return f"{position.label} is a {position.panel.media} position; this is a {link_media} link."


def check_new_link(
    a: TrunkPosition,
    b: TrunkPosition,
    media: str,
    trunk_type: str | None = None,
    *,
    ignore: Link | None = None,
) -> None:
    """Refuse a link the data model rules would refuse (rules 1–3), with a plain message.

    `ignore` is a link that is being replaced (a re-patch), so its positions count as free.
    """
    if a.pk == b.pk:
        raise RuleError(f"Both ends are the same position ({a.label}).")
    if a.panel_id == b.panel_id:
        raise RuleError(f"Both ends are on the same panel ({_panel_label(a)}).")
    for position in (a, b):
        if position.panel.media != media:
            raise RuleError(wrong_media(position, media))
    if trunk_type and TRUNK_MEDIA.get(trunk_type) != media:
        raise RuleError(f"Trunk type {trunk_type} does not fit {media} panels.")
    for position in (a, b):
        clash = live_link_on(position, ignore=ignore)
        if clash is not None:
            raise RuleError(occupied(position, clash))


RULE_TEXT = {
    "catalog_link_distinct_ends": "Both ends are the same position.",
    "catalog_link_same_panel": "Both ends are on the same panel.",
    "catalog_link_number_fixed": "A link ID never changes.",
    "catalog_link_ends_fixed": "The ends of a link never change; re-patch it instead.",
    "catalog_override_reason": REASON_REQUIRED,
}


def explain(
    exc: IntegrityError,
    *,
    link: Link | None = None,
    a: TrunkPosition | None = None,
    b: TrunkPosition | None = None,
    a_port: int | None = None,
    b_port: int | None = None,
) -> str:
    """A plain sentence for a database rule refusal (rule names in docs/data-model.md)."""
    cause = exc.__cause__
    diag = getattr(cause, "diag", None)
    rule = getattr(diag, "constraint_name", "") or ""
    text = str(getattr(diag, "message_primary", "") or exc)
    positions = [p for p in (a, b) if p is not None]

    if rule == "catalog_link_position_free":
        found = re.search(r"\((L\d+)\)", text)
        clash = Link.objects.filter(number=int(found[1][1:])).first() if found else None
        for position in positions:
            if clash is not None and position.endpoint_id in (clash.end_a_id, clash.end_b_id):
                return occupied(position, clash)
        return f"This trunk position already has a link ({found[1] if found else '?'})."
    if rule == "catalog_link_same_media" and link is not None:
        for position in positions:
            if position.panel.media != link.media:
                return wrong_media(position, link.media)
    if rule == "catalog_link_same_panel" and positions:
        return f"Both ends are on the same panel ({_panel_label(positions[0])})."
    if rule == "catalog_link_distinct_ends" and positions:
        return f"Both ends are the same position ({positions[0].label})."
    if rule == "catalog_link_trunk_fits" and link is not None:
        return f"Trunk type {link.trunk_type} does not fit {link.media} panels."
    if rule == "catalog_override_port_range":
        top = TRUNK_PORTS.get(link.trunk_type, 12) if link is not None else 12
        return f"Ports in this trunk are numbered 1 to {top}."
    if rule == "catalog_override_unique_a" and a_port is not None:
        where = f" on {link.link_id}" if link is not None else ""
        return f"A-P{a_port:02d} already has an override{where}."
    if rule == "catalog_override_unique_b" and b_port is not None:
        where = f" on {link.link_id}" if link is not None else ""
        return f"B-P{b_port:02d} already has an override{where}."
    if rule in RULE_TEXT:
        return RULE_TEXT[rule]
    return text or "The change was refused by a database rule."
