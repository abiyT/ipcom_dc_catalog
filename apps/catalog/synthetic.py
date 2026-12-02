"""Synthetic site for the performance check at 10 pods (S15-QA-09; PRD NFR Performance).

`build_synthetic_site("DC02")` builds a site from the standard templates (NT01, NT02 and
IT01–IT09 in each of 10 pods, CR01 in 2 telecom rooms) and gives it active links:
- inside each pod, the standard links the Add pod planner makes (72 dual-homing, 3 partner);
- a mesh between pods: the FPP32-01 to -04 and FPP30-01 to -02 positions of NT01 and NT02 in
  pod p join the same positions in pod p + 5 (60 links).
That is 112 racks, 16,608 ports and 810 links. Only tests use it; it never touches DC01.
"""

from __future__ import annotations

from django.db import transaction

from . import growth
from . import services as catalog
from .history import change_reason
from .models import Link, Room, Site, TrunkPosition

MESH = [(32, n) for n in (1, 2, 3, 4)] + [(30, n) for n in (1, 2)]


@transaction.atomic
def build_synthetic_site(code: str = "DC02", *, pods: int = 10, user=None) -> dict:
    reason = "Synthetic data for the performance check (S15)"
    catalog.build_site(code, pods=pods, reason=reason, user=user)
    site = Site.objects.get(code=code)
    network, it = growth.standard_templates()
    by_label = {
        p.label: p
        for p in TrunkPosition.objects.filter(panel__rack__room__site=site).select_related(
            "panel__rack__room__site"
        )
    }
    pairs: list[tuple[str, str]] = []
    for room in Room.objects.filter(site=site, room_type=Room.RoomType.POD).order_by("code"):
        plan = growth.plan_pod(site, room.code, network, it)
        pairs += [(planned.a, planned.b) for planned in plan.links]
    for p in range(1, pods // 2 + 1):
        for rack in ("NT01", "NT02"):
            for u, n in MESH:
                pairs.append(
                    (
                        f"{code}-P{p:02d}-{rack}-FPP{u:02d}-{n:02d}",
                        f"{code}-P{p + pods // 2:02d}-{rack}-FPP{u:02d}-{n:02d}",
                    )
                )
    with change_reason(reason, user=user):
        for a, b in pairs:
            catalog.create_link(by_label[a], by_label[b], status=Link.Status.ACTIVE)
    return {**catalog.site_counts(site), "links": len(pairs)}
