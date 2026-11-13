"""Labels computed from where an object sits; never typed or stored (PRD Labeling convention).

    <Site>-<Room>-<Rack>-<Panel>-<Position>[-P<Port>]     e.g. DC01-P01-NT01-FPP42-03-P07

Short forms (FPP42-03) are for use inside a rack's own pages; exports and printed labels use
the full form.
"""

from __future__ import annotations


def link_id(number: int) -> str:
    """Permanent link ID: L plus at least four digits (L0001 … L9999, L10000 …)."""
    return f"L{number:04d}"


def rack_label(rack) -> str:
    room = rack.room
    return f"{room.site.code}-{room.code}-{rack.code}"


def panel_code(panel) -> str:
    prefix = "FPP" if panel.media == "fiber" else "CPP"
    return f"{prefix}{panel.u_position:02d}"


def panel_label(panel) -> str:
    return f"{rack_label(panel.rack)}-{panel_code(panel)}"


def position_short_label(position) -> str:
    return f"{panel_code(position.panel)}-{position.number:02d}"


def position_label(position) -> str:
    return f"{rack_label(position.panel.rack)}-{position_short_label(position)}"


def port_short_label(port) -> str:
    return f"{position_short_label(port.position)}-P{port.number:02d}"


def port_label(port) -> str:
    return f"{position_label(port.position)}-P{port.number:02d}"


def endpoint_label(endpoint) -> str:
    position = getattr(endpoint, "trunk_position", None)
    if position is not None:
        return position_label(position)
    return f"Endpoint {endpoint.pk} ({endpoint.get_kind_display()})"


def link_label(link) -> str:
    """Printed on both cable ends: '<end A> / <end B>'."""
    return f"{endpoint_label(link.end_a)} / {endpoint_label(link.end_b)}"
