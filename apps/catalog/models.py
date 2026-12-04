"""The DC01 cabling catalog: site → room → rack → panel → trunk position → port, and links.

Labels are computed from this structure (see labels.py) and never stored. The connectivity
rules are enforced by PostgreSQL (migration 0002_database_rules); see docs/data-model.md.
"""

from __future__ import annotations

import secrets

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import connection, models
from django.db.models import F, Q
from django.utils import timezone

from . import labels
from .history import CatalogHistory


class Media(models.TextChoices):
    FIBER = "fiber", "Fiber"
    COPPER = "copper", "Copper"


class TrunkType(models.TextChoices):
    MPO24 = "MPO-24", "MPO-24 (12 × LC duplex)"
    UTP6 = "UTP-6", "UTP-6 (6 × RJ45)"


TRUNK_MEDIA = {TrunkType.MPO24: Media.FIBER, TrunkType.UTP6: Media.COPPER}
TRUNK_PORTS = {TrunkType.MPO24: 12, TrunkType.UTP6: 6}
MEDIA_TRUNK = {Media.FIBER: TrunkType.MPO24, Media.COPPER: TrunkType.UTP6}


class PositionRole(models.TextChoices):
    """What a position is for in the standard cabling, used to plan links (S14 A1)."""

    NONE = "", "—"
    NT01 = "nt01", "From NT01"
    NT02 = "nt02", "From NT02"
    IT = "it", "To an IT rack"
    PARTNER = "partner", "To the partner rack"
    OTHER = "other", "Other (by hand)"


def roles_field():
    """One role per position, 01 first (S14)."""
    return ArrayField(
        models.CharField(max_length=10, blank=True, choices=PositionRole.choices),
        default=list,
        blank=True,
        verbose_name="position roles",
    )


class NeverDeleted(models.Model):
    """Catalog records are never hard-deleted (PRD rule 5); the database refuses it too."""

    class Meta:
        abstract = True

    def delete(self, *args, **kwargs):
        raise ValueError(f"{type(self).__name__} records are never deleted.")


# ---------------------------------------------------------------- locations


class Site(NeverDeleted):
    code = models.CharField(max_length=8, unique=True)
    name = models.CharField(max_length=100, blank=True)

    history = CatalogHistory()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(code__regex=r"^DC[0-9]{2}$"), name="catalog_site_code_format"
            ),
        ]

    def __str__(self) -> str:
        return self.code


class Room(NeverDeleted):
    class RoomType(models.TextChoices):
        POD = "pod", "Pod"
        TELECOM = "telecom", "Telecom room"

    site = models.ForeignKey(Site, on_delete=models.PROTECT, related_name="rooms")
    code = models.CharField(max_length=8)
    room_type = models.CharField(max_length=10, choices=RoomType.choices)
    name = models.CharField(max_length=100, blank=True)

    history = CatalogHistory()

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["site", "code"], name="catalog_room_unique_code"),
            models.CheckConstraint(
                condition=(Q(room_type="pod", code__regex=r"^P[0-9]{2}$"))
                | Q(room_type="telecom", code__regex=r"^TR[0-9]{2}$"),
                name="catalog_room_code_format",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.site.code}-{self.code}"


QR_KEY_LENGTH = 12


def new_qr_key() -> str:
    """A random, unguessable key for a rack's public QR address (S18 A2): 12 URL-safe characters."""
    return secrets.token_urlsafe(9)


class Rack(NeverDeleted):
    class Role(models.TextChoices):
        NETWORK = "network", "Network"
        IT = "it", "IT"
        CROSS_CONNECT = "cross_connect", "Cross-connect"

    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="racks")
    code = models.CharField(max_length=8)
    role = models.CharField(max_length=20, choices=Role.choices)
    height_u = models.PositiveSmallIntegerField(default=42)
    template = models.ForeignKey(
        "RackTemplate", null=True, blank=True, on_delete=models.PROTECT, related_name="racks"
    )
    qr_key = models.CharField(
        "QR key", max_length=QR_KEY_LENGTH, unique=True, default=new_qr_key, editable=False
    )

    history = CatalogHistory()

    class Meta:
        ordering = ["room__code", "code"]
        constraints = [
            models.UniqueConstraint(fields=["room", "code"], name="catalog_rack_unique_code"),
            models.CheckConstraint(
                condition=Q(role="network", code__regex=r"^NT[0-9]{2}$")
                | Q(role="it", code__regex=r"^IT[0-9]{2}$")
                | Q(role="cross_connect", code__regex=r"^CR[0-9]{2}$"),
                name="catalog_rack_code_format",
            ),
            models.CheckConstraint(
                condition=Q(height_u__gte=1, height_u__lte=60), name="catalog_rack_height_range"
            ),
        ]

    def __str__(self) -> str:
        return self.label

    @property
    def label(self) -> str:
        return labels.rack_label(self)


# ---------------------------------------------------------------- panels, positions, ports


class Panel(NeverDeleted):
    rack = models.ForeignKey(Rack, on_delete=models.PROTECT, related_name="panels")
    u_position = models.PositiveSmallIntegerField()
    media = models.CharField(max_length=10, choices=Media.choices)
    position_count = models.PositiveSmallIntegerField(default=4)
    ports_per_position = models.PositiveSmallIntegerField()
    template = models.ForeignKey(
        "PanelTemplate", null=True, blank=True, on_delete=models.PROTECT, related_name="panels"
    )
    roles = roles_field()

    history = CatalogHistory()

    class Meta:
        ordering = ["rack", "-u_position"]
        constraints = [
            models.UniqueConstraint(fields=["rack", "u_position"], name="catalog_panel_unique_u"),
            models.CheckConstraint(
                condition=Q(position_count__gte=1, position_count__lte=4),
                name="catalog_panel_position_count_range",
            ),
            models.CheckConstraint(
                condition=Q(media="fiber", ports_per_position=12)
                | Q(media="copper", ports_per_position=6),
                name="catalog_panel_ports_fit_media",
            ),
        ]

    def __str__(self) -> str:
        return self.label

    @property
    def code(self) -> str:
        return labels.panel_code(self)

    @property
    def label(self) -> str:
        return labels.panel_label(self)

    @property
    def short_label(self) -> str:
        return self.code


class Endpoint(NeverDeleted):
    """One end of a link. A trunk position today; a device port in phase 2 (PRD rule 6)."""

    class Kind(models.TextChoices):
        TRUNK_POSITION = "trunk_position", "Trunk position"
        DEVICE_PORT = "device_port", "Device port (phase 2)"

    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.TRUNK_POSITION)

    history = CatalogHistory()

    def __str__(self) -> str:
        return labels.endpoint_label(self)

    @property
    def label(self) -> str:
        return labels.endpoint_label(self)


class TrunkPosition(NeverDeleted):
    """One MPO adapter or copper trunk slot on a panel; the unit people work with."""

    panel = models.ForeignKey(Panel, on_delete=models.PROTECT, related_name="positions")
    number = models.PositiveSmallIntegerField()
    endpoint = models.OneToOneField(
        Endpoint, on_delete=models.PROTECT, related_name="trunk_position"
    )

    history = CatalogHistory()

    class Meta:
        ordering = ["panel", "number"]
        constraints = [
            models.UniqueConstraint(fields=["panel", "number"], name="catalog_position_unique"),
            models.CheckConstraint(
                condition=Q(number__gte=1, number__lte=4), name="catalog_position_number_range"
            ),
        ]

    def __str__(self) -> str:
        return self.label

    @property
    def label(self) -> str:
        return labels.position_label(self)

    @property
    def short_label(self) -> str:
        return labels.position_short_label(self)

    @property
    def live_link(self) -> Link | None:
        """The planned or active link on this position, if any."""
        return (
            Link.objects.filter(Q(end_a_id=self.endpoint_id) | Q(end_b_id=self.endpoint_id))
            .filter(status__in=Link.LIVE_STATUSES)
            .first()
        )

    @property
    def status(self) -> str:
        return "in_use" if self.live_link else "spare"


class Port(NeverDeleted):
    class Condition(models.TextChoices):
        OK = "ok", "OK"
        FAULTY = "faulty", "Faulty"
        RESERVED = "reserved", "Reserved"

    position = models.ForeignKey(TrunkPosition, on_delete=models.PROTECT, related_name="ports")
    number = models.PositiveSmallIntegerField()
    condition = models.CharField(max_length=10, choices=Condition.choices, default=Condition.OK)
    note = models.TextField(blank=True)

    history = CatalogHistory()

    class Meta:
        ordering = ["position", "number"]
        constraints = [
            models.UniqueConstraint(fields=["position", "number"], name="catalog_port_unique"),
            models.CheckConstraint(
                condition=Q(number__gte=1, number__lte=12), name="catalog_port_number_range"
            ),
        ]

    def __str__(self) -> str:
        return self.label

    @property
    def label(self) -> str:
        return labels.port_label(self)

    @property
    def short_label(self) -> str:
        return labels.port_short_label(self)

    @property
    def status(self) -> str:
        """free, in_use, faulty or reserved: faulty and reserved are set by administrators."""
        if self.condition != self.Condition.OK:
            return self.condition
        return "in_use" if self.position.live_link else "free"


# ---------------------------------------------------------------- links


class Link(NeverDeleted):
    """The trunk cable between two endpoints. `number` is the permanent ID (L0001…)."""

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        ACTIVE = "active", "Active"
        DECOMMISSIONED = "decommissioned", "Decommissioned"

    LIVE_STATUSES = (Status.PLANNED, Status.ACTIVE)

    number = models.PositiveIntegerField(unique=True)
    end_a = models.ForeignKey(Endpoint, on_delete=models.PROTECT, related_name="links_as_a")
    end_b = models.ForeignKey(Endpoint, on_delete=models.PROTECT, related_name="links_as_b")
    media = models.CharField(max_length=10, choices=Media.choices)
    trunk_type = models.CharField(max_length=10, choices=TrunkType.choices)
    cable_id = models.CharField(max_length=50, blank=True)
    length_m = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    polarity = models.CharField("MPO polarity method", max_length=30, blank=True)
    install_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    note = models.TextField(blank=True)
    # Traceability to the source the link came from (S03): the Excel cell, or "TR diagram".
    source_cell = models.CharField(max_length=30, blank=True)
    source_text = models.TextField(blank=True)

    history = CatalogHistory()

    class Meta:
        ordering = ["number"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(end_a=F("end_b")), name="catalog_link_distinct_ends"
            ),
            models.CheckConstraint(condition=Q(number__gte=1), name="catalog_link_number_min"),
        ]

    def __str__(self) -> str:
        return self.link_id

    def save(self, *args, **kwargs):
        if self.number is None:
            with connection.cursor() as cursor:
                cursor.execute("SELECT nextval('catalog_link_number_seq')")
                self.number = cursor.fetchone()[0]
        super().save(*args, **kwargs)

    @property
    def link_id(self) -> str:
        return labels.link_id(self.number)

    @property
    def label(self) -> str:
        return labels.link_label(self)


class PortOverride(NeverDeleted):
    """Port `a_port` at end A connects to port `b_port` at end B instead of n → n."""

    link = models.ForeignKey(Link, on_delete=models.PROTECT, related_name="port_overrides")
    a_port = models.PositiveSmallIntegerField()
    b_port = models.PositiveSmallIntegerField()
    reason = models.TextField()
    # An ended override stays in history but no longer changes the mapping (S12 A1).
    active = models.BooleanField(default=True)

    history = CatalogHistory()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["link", "a_port"],
                condition=Q(active=True),
                name="catalog_override_unique_a",
            ),
            models.UniqueConstraint(
                fields=["link", "b_port"],
                condition=Q(active=True),
                name="catalog_override_unique_b",
            ),
            models.CheckConstraint(
                condition=Q(a_port__gte=1, a_port__lte=12, b_port__gte=1, b_port__lte=12),
                name="catalog_override_port_range",
            ),
            models.CheckConstraint(
                condition=Q(reason__regex=r"\S"), name="catalog_override_reason"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.link.link_id}: A-P{self.a_port:02d} → B-P{self.b_port:02d}"


# ---------------------------------------------------------------- templates


class PanelTemplate(NeverDeleted):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    media = models.CharField(max_length=10, choices=Media.choices)
    position_count = models.PositiveSmallIntegerField(default=4)
    ports_per_position = models.PositiveSmallIntegerField()
    trunk_type = models.CharField(max_length=10, choices=TrunkType.choices)

    history = CatalogHistory()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(media="fiber", ports_per_position=12, trunk_type="MPO-24")
                | Q(media="copper", ports_per_position=6, trunk_type="UTP-6"),
                name="catalog_paneltemplate_fits_media",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class RackTemplate(NeverDeleted):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    role = models.CharField(max_length=20, choices=Rack.Role.choices)
    height_u = models.PositiveSmallIntegerField(default=42)

    history = CatalogHistory()

    def __str__(self) -> str:
        return self.name


class RackTemplateSlot(NeverDeleted):
    template = models.ForeignKey(RackTemplate, on_delete=models.PROTECT, related_name="slots")
    u_position = models.PositiveSmallIntegerField()
    panel_template = models.ForeignKey(
        PanelTemplate, on_delete=models.PROTECT, related_name="slots"
    )
    roles = roles_field()
    # A panel removed from a template stays in history (nothing is deleted, S14 A4).
    active = models.BooleanField(default=True)

    history = CatalogHistory()

    class Meta:
        ordering = ["template", "-u_position"]
        constraints = [
            models.UniqueConstraint(
                fields=["template", "u_position"],
                condition=Q(active=True),
                name="catalog_templateslot_unique_u",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.template.code} U{self.u_position}"


# ---------------------------------------------------------------- app settings (S10 amendment v2)


class CatalogSetting(NeverDeleted):
    """Settings an administrator changes in the app, with a reason and history. One row (id 1).

    `qr_base_url` is the address printed in every rack QR code, for example
    http://192.168.1.20:8080 or https://dccatalog.example. Blank: `CATALOG_PUBLIC_URL`, then
    the address of the current page, is used (see qr.py).
    """

    qr_base_url = models.CharField("QR code address", max_length=200, blank=True)

    history = CatalogHistory()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="catalog_setting_single_row"),
        ]

    def __str__(self) -> str:
        return "Catalog settings"


# ---------------------------------------------------------------- change log (S12)


class Change(NeverDeleted):
    """One change in the change log (#n): everything one save wrote, with who, when and why.

    History rows point to their change (`history_change` on every historical table). Action,
    object, racks and links are worked out from those rows when the change closes (changes.py).
    """

    class Action(models.TextChoices):
        BUILD_SITE = "build_site", "Build site"
        IMPORT = "import", "Import"
        ADD_LINK = "add_link", "Add link"
        REPATCH = "repatch", "Re-patch"
        DECOMMISSION = "decommission", "Decommission"
        EDIT_DETAILS = "edit_details", "Edit trunk details"
        PORT_STATUS = "port_status", "Set port status"
        OVERRIDE = "override", "Override a port"
        END_OVERRIDE = "end_override", "End override"
        QR_ADDRESS = "qr_address", "QR code address"
        ADD_RACK = "add_rack", "Add rack"
        ADD_POD = "add_pod", "Add pod"
        ADD_PANEL = "add_panel", "Add panel"
        MOVE_PANEL = "move_panel", "Move panel"
        EDIT_TEMPLATE = "edit_template", "Edit template"
        MARK_INSTALLED = "mark_installed", "Mark installed"
        REVERT = "revert", "Revert"
        OTHER = "other", "Other"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="catalog_changes",
    )
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    reason = models.TextField()
    action = models.CharField(
        max_length=20, choices=Action.choices, default=Action.OTHER, db_index=True
    )
    subject = models.CharField("object", max_length=200, blank=True)
    reverts = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="reverted_by"
    )
    racks = models.ManyToManyField(Rack, blank=True, related_name="changes")
    links = models.ManyToManyField(Link, blank=True, related_name="changes")

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(reason__regex=r"\S"), name="catalog_change_reason"),
        ]

    def __str__(self) -> str:
        return f"#{self.pk} {self.get_action_display()} {self.subject}".strip()

    @property
    def number(self) -> str:
        return f"#{self.pk}"

    @property
    def reverted_by_change(self):
        """The revert of this change, or None."""
        try:
            return self.reverted_by
        except Change.DoesNotExist:
            return None
