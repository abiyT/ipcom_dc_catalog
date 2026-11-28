"""Trace from a trunk position or port to its far end (FR-06; WF-07).

Phase 1 paths are always start → trunk → far end. A port trace follows port overrides with the
same rules as `services.far_end_port` (`panel_view.far_port_number`) and flags overridden hops.
The phase 2 hop (patch cord to a switch or server port) is shown as a placeholder.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlencode

from django.db.models import Q
from django.urls import reverse

from . import labels
from .models import TRUNK_PORTS, Link, Port, PortOverride, TrunkPosition
from .panel_view import CONNECTOR, STATUS_TEXT, far_port_number
from .services import POSITION_LABEL, find_position

PORT_SUFFIX = re.compile(r"^(?P<position>.+)-P(?P<port>\d{2})$")
SHORT_LABEL = re.compile(
    r"^(?:(?:P|TR)\d{2}-)?(?:(?:NT|IT|CR)\d{2}-)?(?:FPP|CPP)\d{2}(?:-\d{2})?(?:-P\d{2})?$"
)


class TraceError(Exception):
    """A label that cannot be traced, with a message for the person."""


class NotFullLabel(TraceError):
    """Not a full position or port label; search may still find what it names (S08)."""


@dataclass
class Hop:
    kind: str  # position, port, trunk or phase2
    label: str
    where: str = ""
    status: str = ""
    status_text: str = ""
    url: str = ""
    flag: str = ""
    media: str = ""


@dataclass
class Trace:
    start: str
    hops: list[Hop] = field(default_factory=list)
    note: str = ""
    far_label: str = ""

    @property
    def path_text(self) -> str:
        parts = []
        for hop in self.hops:
            if hop.kind == "trunk":
                parts.append(f"{hop.label} ({hop.where})")
            elif hop.kind == "phase2":
                parts.append("phase 2: switch / server port (not tracked in phase 1)")
            else:
                parts.append(hop.label + (f" [{hop.flag}]" if hop.flag else ""))
        return " → ".join(parts)


def _where(position: TrunkPosition) -> str:
    return f"{position.panel.rack.code} · U{position.panel.u_position}"


def _position_url(position: TrunkPosition) -> str:
    short = labels.position_short_label(position)
    target = reverse("catalog:rack", args=[position.panel.rack_id])
    return f"{target}?{urlencode({'highlight': short})}#{short}"


def _port_url(position: TrunkPosition, number: int) -> str:
    short = f"{labels.position_short_label(position)}-P{number:02d}"
    target = reverse("catalog:panel", args=[position.panel_id])
    return f"{target}?{urlencode({'port': short})}#{short}"


def _port_status(port: Port | None, linked: bool) -> str:
    if port is not None and port.condition != Port.Condition.OK:
        return port.condition
    return "in_use" if linked else "free"


def _status_text(status: str) -> str:
    return STATUS_TEXT[status] + (" ×" if status == "faulty" else "")


def parse(label: str) -> tuple[TrunkPosition, int | None]:
    """The position (and port number) a full label names, or TraceError."""
    text = label.strip().upper()
    port_number = None
    position_text = text
    match = PORT_SUFFIX.match(text)
    if match and POSITION_LABEL.match(match["position"]):
        position_text, port_number = match["position"], int(match["port"])
    if not POSITION_LABEL.match(position_text):
        if SHORT_LABEL.match(text):
            raise NotFullLabel(
                f"{text} is a short label. Use a full label such as DC01-P03-NT01-FPP36-01."
            )
        raise NotFullLabel(
            f"{text} is not a trunk position or port label. "
            "Use a full label such as DC01-P03-NT01-FPP36-01 or DC01-P03-NT01-FPP36-01-P07."
        )
    try:
        position = find_position(position_text)
    except TrunkPosition.DoesNotExist:
        raise TraceError(f"No trunk position or port {text}") from None
    if port_number is not None and not 1 <= port_number <= position.panel.ports_per_position:
        raise TraceError(f"No trunk position or port {text}")
    return position, port_number


def trace_from(position: TrunkPosition, port_number: int | None = None) -> Trace:
    """Trace a position (port_number None) or one of its ports to the far end."""
    start_label = labels.position_label(position)
    if port_number is not None:
        start_label += f"-P{port_number:02d}"
    trace = Trace(start=start_label)

    link = (
        Link.objects.filter(status__in=Link.LIVE_STATUSES)
        .filter(Q(end_a_id=position.endpoint_id) | Q(end_b_id=position.endpoint_id))
        .first()
    )
    if link is None:
        trace.note = f"{start_label} is spare: nothing to trace"
        return trace

    on_a = link.end_a_id == position.endpoint_id
    far_endpoint = link.end_b_id if on_a else link.end_a_id
    far = TrunkPosition.objects.select_related("panel__rack__room__site").get(
        endpoint_id=far_endpoint
    )
    trunk = Hop(
        kind="trunk",
        label=link.link_id,
        where=f"{link.trunk_type} · {TRUNK_PORTS[link.trunk_type]} {CONNECTOR[link.media]}",
        status=link.status,
        status_text=link.get_status_display(),
        url=reverse("catalog:link", args=[link.link_id]),
        media=link.media,
    )

    if port_number is None:
        trace.hops = [
            Hop(
                "position",
                start_label,
                _where(position),
                "in_use",
                "In use",
                _position_url(position),
                media=link.media,
            ),
            trunk,
            Hop(
                "position",
                labels.position_label(far),
                _where(far),
                "in_use",
                "In use",
                _position_url(far),
                media=link.media,
            ),
        ]
        trace.far_label = labels.position_label(far)
    else:
        overrides = list(PortOverride.objects.filter(link=link, active=True))
        pairs = [(o.a_port, o.b_port) for o in overrides]
        mine = {o.a_port if on_a else o.b_port: o for o in overrides}
        flag = f"Overridden: {mine[port_number].reason}" if port_number in mine else ""
        far_number = far_port_number(port_number, link, on_a, pairs)
        ports = {
            (p.position_id, p.number): p
            for p in Port.objects.filter(
                Q(position=position, number=port_number) | Q(position=far, number=far_number or 0)
            )
        }
        start_status = _port_status(ports.get((position.pk, port_number)), True)
        trace.hops = [
            Hop(
                "port",
                start_label,
                _where(position),
                start_status,
                _status_text(start_status),
                _port_url(position, port_number),
                flag=flag,
                media=link.media,
            ),
            trunk,
        ]
        if far_number is None:
            trace.note = "No far-end port: its partner is used by a port override"
        else:
            far_label = f"{labels.position_label(far)}-P{far_number:02d}"
            far_status = _port_status(ports.get((far.pk, far_number)), True)
            trace.hops.append(
                Hop(
                    "port",
                    far_label,
                    _where(far),
                    far_status,
                    _status_text(far_status),
                    _port_url(far, far_number),
                    flag=flag,
                    media=link.media,
                )
            )
            trace.far_label = far_label

    if trace.far_label:
        trace.hops.append(
            Hop("phase2", "Switch / server port", "Not tracked in phase 1", media=link.media)
        )
    return trace


def trace(label: str) -> Trace:
    """Trace from a full position or port label (TraceError if it cannot be traced)."""
    position, port_number = parse(label)
    return trace_from(position, port_number)
