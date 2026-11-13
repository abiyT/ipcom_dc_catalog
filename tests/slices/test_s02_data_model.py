"""S02 · Data model and labels: QA points S02-QA-01 to S02-QA-23.

"Refused by the database" is checked both through the ORM (bypassing services) and through
raw SQL, and the PostgreSQL rule name is asserted so each test proves the rule it names.
Run one point with `pytest -k s02_qa09`. The `dc01` fixture is in tests/conftest.py.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pytest
from django.apps import apps
from django.db import IntegrityError, connection, transaction

from apps.catalog import services
from apps.catalog.history import MissingChangeReason, change_reason
from apps.catalog.models import (
    Endpoint,
    Link,
    Panel,
    PanelTemplate,
    Port,
    PortOverride,
    Rack,
    RackTemplate,
    Room,
    TrunkPosition,
)

pytestmark = pytest.mark.django_db

ROOT = Path(__file__).resolve().parents[2]
REASON = "QA test"


# ---------------------------------------------------------------- helpers


@contextmanager
def refused(rule: str | None = None):
    """Expect the database to refuse the statement; check the rule name when given."""
    with pytest.raises(IntegrityError) as excinfo, transaction.atomic():
        yield
    if rule:
        cause = excinfo.value.__cause__
        name = getattr(getattr(cause, "diag", None), "constraint_name", None) or ""
        assert rule in name or rule in str(excinfo.value), (rule, name, str(excinfo.value))


def sql(statement: str, params=()):
    with connection.cursor() as cursor:
        cursor.execute(statement, params)


def link(pos_a, pos_b, *, admin, **kwargs) -> Link:
    with change_reason(REASON, user=admin):
        return services.create_link(pos_a, pos_b, **kwargs)


def raw_link_insert(end_a, end_b, media, trunk_type, number, status="active"):
    sql(
        "INSERT INTO catalog_link (number, end_a_id, end_b_id, media, trunk_type, cable_id, "
        "polarity, status, note, length_m, install_date) "
        "VALUES (%s, %s, %s, %s, %s, '', '', %s, '', NULL, NULL)",
        [number, end_a.endpoint_id, end_b.endpoint_id, media, trunk_type, status],
    )


def catalog_models():
    return [m for m in apps.get_app_config("catalog").get_models()]


@pytest.fixture
def restart_link_numbers(db):
    sql("ALTER SEQUENCE catalog_link_number_seq RESTART WITH 1")


# ---------------------------------------------------------------- QA points


def test_s02_qa01_location_labels(dc01):
    assert dc01["racks"]["P01-NT01"].label == "DC01-P01-NT01"
    assert dc01["racks"]["TR01-CR01"].label == "DC01-TR01-CR01"
    for model in catalog_models():
        assert "label" not in {f.name for f in model._meta.get_fields()}, model


def test_s02_qa02_codes_and_uniqueness(dc01, admin_user):
    site, p01 = dc01["site"], dc01["P01"]
    with change_reason(REASON, user=admin_user):
        with refused("catalog_room_code_format"):
            Room.objects.create(site=site, code="P1", room_type="pod")
        with refused("catalog_room_code_format"):
            Room.objects.create(site=site, code="TR03", room_type="pod")
        with refused("catalog_rack_code_format"):
            Rack.objects.create(room=p01, code="NT1", role="network")
        with refused("catalog_rack_code_format"):
            Rack.objects.create(room=p01, code="IT03", role="network")
        with refused("catalog_rack_unique_code"):
            Rack.objects.create(room=p01, code="NT01", role="network")
        with refused("catalog_room_unique_code"):
            Room.objects.create(site=site, code="P01", room_type="pod")
    with refused("catalog_room_code_format"):
        sql(
            "INSERT INTO catalog_room (site_id, code, room_type, name) "
            "VALUES (%s, 'P1', 'pod', '')",
            [site.pk],
        )


def test_s02_qa03_panel_position_port_labels(dc01, position):
    pos = position("DC01-P01-NT01-FPP42-03")
    assert pos.panel.label == "DC01-P01-NT01-FPP42"
    assert pos.label == "DC01-P01-NT01-FPP42-03"
    assert pos.ports.get(number=7).label == "DC01-P01-NT01-FPP42-03-P07"
    assert position("DC01-TR01-CR01-FPP10-02").label == "DC01-TR01-CR01-FPP10-02"
    assert position("DC01-P01-IT01-CPP39-04").ports.get(number=6).label == (
        "DC01-P01-IT01-CPP39-04-P06"
    )
    assert pos.panel.short_label == "FPP42"
    assert pos.short_label == "FPP42-03"
    assert pos.ports.get(number=7).short_label == "FPP42-03-P07"


def test_s02_qa04_panel_created_with_positions_and_ports(dc01, admin_user):
    rack = dc01["racks"]["P01-IT02"]
    with change_reason(REASON, user=admin_user):
        fiber = services.build_panel(rack, 30, PanelTemplate.objects.get(code="FIBER-1U"))
        copper = services.build_panel(rack, 20, PanelTemplate.objects.get(code="COPPER-1U"))
    for panel, ports in ((fiber, 12), (copper, 6)):
        numbers = list(panel.positions.order_by("number").values_list("number", flat=True))
        assert numbers == [1, 2, 3, 4]
        assert Port.objects.filter(position__panel=panel).count() == 4 * ports
        for pos in panel.positions.all():
            assert list(pos.ports.order_by("number").values_list("number", flat=True)) == list(
                range(1, ports + 1)
            )
            assert pos.endpoint.kind == Endpoint.Kind.TRUNK_POSITION


def test_s02_qa05_numbers_in_range(dc01, admin_user, position):
    rack = dc01["racks"]["P01-NT01"]
    pos = position("DC01-P01-NT01-FPP42-01")
    with change_reason(REASON, user=admin_user):
        endpoint = Endpoint.objects.create(kind=Endpoint.Kind.TRUNK_POSITION)
        with refused("catalog_position_number_range"):
            TrunkPosition.objects.create(panel=pos.panel, number=5, endpoint=endpoint)
        with refused("catalog_port_number_range"):
            Port.objects.create(position=pos, number=13)
        with refused("catalog_port_number_range"):
            Port.objects.create(position=pos, number=0)
        with refused("catalog_panel_ports_fit_media"):
            Panel.objects.create(rack=rack, u_position=20, media="fiber", ports_per_position=8)
        with refused("catalog_panel_u_in_rack"):
            Panel.objects.create(rack=rack, u_position=43, media="fiber", ports_per_position=12)
        with refused("catalog_panel_unique_u"):
            Panel.objects.create(rack=rack, u_position=42, media="fiber", ports_per_position=12)


def test_s02_qa06_standard_templates_seeded():
    fiber = PanelTemplate.objects.get(code="FIBER-1U")
    copper = PanelTemplate.objects.get(code="COPPER-1U")
    assert (fiber.media, fiber.position_count, fiber.trunk_type, fiber.ports_per_position) == (
        "fiber",
        4,
        "MPO-24",
        12,
    )
    assert (copper.media, copper.position_count, copper.trunk_type, copper.ports_per_position) == (
        "copper",
        4,
        "UTP-6",
        6,
    )

    def layout(code):
        slots = RackTemplate.objects.get(code=code).slots.select_related("panel_template")
        return {
            media: sorted(
                (s.u_position for s in slots if s.panel_template.media == media), reverse=True
            )
            for media in ("fiber", "copper")
        }

    assert layout("NETWORK") == {
        "fiber": [42, 40, 38, 36, 34, 32, 30],
        "copper": [9, 8, 6, 5, 3, 2],
    }
    assert layout("IT") == {"fiber": [41], "copper": [39]}
    assert layout("TELECOM") == {"fiber": [13, 11, 10], "copper": [8, 6, 5, 3, 2]}
    assert RackTemplate.objects.get(code="NETWORK").role == "network"
    assert RackTemplate.objects.get(code="IT").role == "it"
    assert RackTemplate.objects.get(code="TELECOM").role == "cross_connect"


def test_s02_qa07_racks_built_from_templates(dc01):
    def counts(rack):
        return (
            rack.panels.count(),
            TrunkPosition.objects.filter(panel__rack=rack).count(),
            Port.objects.filter(position__panel__rack=rack).count(),
        )

    it01 = dc01["racks"]["P01-IT01"]
    assert counts(it01) == (2, 8, 72)
    ports = Port.objects.filter(position__panel__rack=it01)
    labels = sorted(p.label for p in ports)
    assert "DC01-P01-IT01-FPP41-01-P01" in labels
    assert "DC01-P01-IT01-CPP39-04-P06" in labels
    assert counts(dc01["racks"]["P01-NT01"]) == (13, 52, 480)
    assert counts(dc01["racks"]["TR01-CR01"]) == (8, 32, 264)


def test_s02_qa08_permanent_link_ids(dc01, admin_user, position, restart_link_numbers):
    l1 = link(
        position("DC01-P01-NT01-FPP42-01"), position("DC01-P01-IT01-FPP41-01"), admin=admin_user
    )
    l2 = link(
        position("DC01-P01-NT01-FPP42-02"), position("DC01-P01-IT01-FPP41-02"), admin=admin_user
    )
    l3 = link(
        position("DC01-P01-NT01-FPP42-03"), position("DC01-P01-IT02-FPP41-01"), admin=admin_user
    )
    assert [l1.link_id, l2.link_id, l3.link_id] == ["L0001", "L0002", "L0003"]
    with change_reason(REASON, user=admin_user):
        services.decommission_link(l2)
    l4 = link(
        position("DC01-P01-NT01-FPP42-02"), position("DC01-P01-IT01-FPP41-02"), admin=admin_user
    )
    assert l4.link_id == "L0004"
    assert l1.label == "DC01-P01-NT01-FPP42-01 / DC01-P01-IT01-FPP41-01"

    panel = position("DC01-P01-NT01-FPP42-01").panel
    with change_reason(REASON, user=admin_user):
        services.move_panel(panel, 28)
    l1 = Link.objects.get(pk=l1.pk)
    assert l1.link_id == "L0001"
    assert l1.label == "DC01-P01-NT01-FPP28-01 / DC01-P01-IT01-FPP41-01"

    with refused("catalog_link_number_fixed"):
        sql("UPDATE catalog_link SET number = 99 WHERE id = %s", [l1.pk])
    big = link(
        position("DC01-P01-NT01-FPP40-01"),
        position("DC01-P01-IT02-FPP41-02"),
        admin=admin_user,
        number=10000,
    )
    assert big.link_id == "L10000"


def test_s02_qa09_one_live_link_per_position(dc01, admin_user, position):
    nt = position("DC01-P01-NT01-FPP42-01")
    it1 = position("DC01-P01-IT01-FPP41-01")
    it2 = position("DC01-P01-IT02-FPP41-01")
    l1 = link(nt, it1, admin=admin_user)
    with change_reason(REASON, user=admin_user):
        with refused("catalog_link_position_free"):
            Link.objects.create(
                end_a=nt.endpoint, end_b=it2.endpoint, media="fiber", trunk_type="MPO-24"
            )
        with refused("catalog_link_position_free"):
            Link.objects.create(
                end_a=it2.endpoint, end_b=nt.endpoint, media="fiber", trunk_type="MPO-24"
            )
    with refused("catalog_link_position_free"):
        raw_link_insert(it2, nt, "fiber", "MPO-24", 9001)

    with change_reason(REASON, user=admin_user):
        services.decommission_link(l1)
    planned = link(nt, it2, admin=admin_user, status=Link.Status.PLANNED)
    with refused("catalog_link_position_free"):
        raw_link_insert(position("DC01-P01-IT02-FPP41-02"), nt, "fiber", "MPO-24", 9002)
    assert planned.status == "planned"

    a = link(
        position("DC01-P01-NT01-FPP34-03"), position("DC01-TR01-CR01-FPP10-01"), admin=admin_user
    )
    b = link(
        position("DC01-P01-NT02-FPP34-03"), position("DC01-TR01-CR01-FPP10-02"), admin=admin_user
    )
    assert a.pk and b.pk


def test_s02_qa10_same_media_at_both_ends(dc01, admin_user, position):
    fiber = position("DC01-P01-NT01-FPP42-02")
    copper = position("DC01-P01-IT01-CPP39-01")
    with change_reason(REASON, user=admin_user):
        with refused("catalog_link_same_media"):
            Link.objects.create(
                end_a=fiber.endpoint, end_b=copper.endpoint, media="fiber", trunk_type="MPO-24"
            )
    with refused("catalog_link_same_media"):
        raw_link_insert(fiber, copper, "fiber", "MPO-24", 9010)
    with refused("catalog_link_same_media"):
        raw_link_insert(fiber, position("DC01-P01-IT01-FPP41-02"), "copper", "UTP-6", 9011)


def test_s02_qa11_trunk_type_fits_both_panels(dc01, admin_user, position):
    with refused("catalog_link_trunk_fits"):
        raw_link_insert(
            position("DC01-P01-NT01-FPP42-01"),
            position("DC01-P01-IT01-FPP41-01"),
            "fiber",
            "UTP-6",
            9020,
        )
    with refused("catalog_link_trunk_fits"):
        raw_link_insert(
            position("DC01-P01-NT01-CPP09-01"),
            position("DC01-P01-IT01-CPP39-01"),
            "copper",
            "MPO-24",
            9021,
        )


def test_s02_qa12_no_link_within_one_panel_or_to_itself(dc01, admin_user, position):
    a = position("DC01-P01-NT01-FPP42-01")
    with refused("catalog_link_same_panel"):
        raw_link_insert(a, position("DC01-P01-NT01-FPP42-03"), "fiber", "MPO-24", 9030)
    with change_reason(REASON, user=admin_user):
        with refused("catalog_link_distinct_ends"):
            Link.objects.create(
                end_a=a.endpoint, end_b=a.endpoint, media="fiber", trunk_type="MPO-24"
            )


def test_s02_qa13_link_ends_never_change(dc01, admin_user, position):
    l1 = link(
        position("DC01-P01-NT01-FPP42-01"), position("DC01-P01-IT01-FPP41-01"), admin=admin_user
    )
    other = position("DC01-P01-IT02-FPP41-03")
    with refused("catalog_link_ends_fixed"):
        sql("UPDATE catalog_link SET end_a_id = %s WHERE id = %s", [other.endpoint_id, l1.pk])
    with refused("catalog_link_ends_fixed"):
        sql("UPDATE catalog_link SET end_b_id = %s WHERE id = %s", [other.endpoint_id, l1.pk])


def test_s02_qa14_nothing_hard_deleted(dc01, admin_user, position):
    l1 = link(
        position("DC01-P01-NT01-FPP42-01"), position("DC01-P01-IT01-FPP41-01"), admin=admin_user
    )
    with change_reason(REASON, user=admin_user):
        services.add_port_override(l1, 3, 5, reason="Core 3 damaged")
    tables = sorted({m._meta.db_table for m in catalog_models()})
    assert any(t.startswith("catalog_historical") for t in tables)
    for table in tables:
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT count(*) FROM {table}")
            before = cursor.fetchone()[0]
        if before == 0:
            continue
        with refused("catalog_no_hard_delete"):
            sql(f"DELETE FROM {table}")
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT count(*) FROM {table}")
            assert cursor.fetchone()[0] == before, table
    for obj in (
        l1,
        l1.end_a,
        position("DC01-P01-NT01-FPP42-01"),
        Port.objects.first(),
        Rack.objects.first(),
    ):
        with pytest.raises(ValueError):
            obj.delete()


def test_s02_qa15_position_status_follows_its_link(dc01, admin_user, position):
    rack = dc01["racks"]["P01-IT01"]
    assert {p.status for p in TrunkPosition.objects.filter(panel__rack=rack)} == {"spare"}
    l1 = link(
        position("DC01-P01-NT01-FPP42-01"), position("DC01-P01-IT01-FPP41-01"), admin=admin_user
    )
    assert position("DC01-P01-IT01-FPP41-01").status == "in_use"
    with change_reason(REASON, user=admin_user):
        services.decommission_link(l1)
    assert position("DC01-P01-IT01-FPP41-01").status == "spare"
    assert Link.objects.get(pk=l1.pk).status == "decommissioned"


def test_s02_qa16_port_status(dc01, admin_user, position):
    linked = position("DC01-P01-IT01-FPP41-01")
    spare = position("DC01-P01-IT01-FPP41-02")
    link(position("DC01-P01-NT01-FPP42-01"), linked, admin=admin_user)
    assert linked.ports.get(number=1).status == "in_use"
    assert spare.ports.get(number=1).status == "free"
    with change_reason(REASON, user=admin_user):
        services.set_port_condition(linked.ports.get(number=3), Port.Condition.FAULTY, note="Dirty")
        services.set_port_condition(spare.ports.get(number=3), Port.Condition.FAULTY)
        services.set_port_condition(spare.ports.get(number=4), Port.Condition.RESERVED)
    assert linked.ports.get(number=3).status == "faulty"
    assert spare.ports.get(number=3).status == "faulty"
    assert spare.ports.get(number=4).status == "reserved"


def test_s02_qa17_port_n_maps_to_port_n(dc01, admin_user, position):
    nt = position("DC01-P01-NT01-FPP42-01")
    it = position("DC01-P01-IT01-FPP41-01")
    link(nt, it, admin=admin_user)
    far = services.far_end_port(nt.ports.get(number=7))
    assert far.label == "DC01-P01-IT01-FPP41-01-P07"
    assert services.far_end_port(far).label == "DC01-P01-NT01-FPP42-01-P07"
    assert services.far_end_port(position("DC01-P01-IT01-FPP41-02").ports.get(number=1)) is None


def test_s02_qa18_port_override_with_reason(dc01, admin_user, position):
    nt = position("DC01-P01-NT01-FPP42-01")
    it = position("DC01-P01-IT01-FPP41-01")
    l1 = link(nt, it, admin=admin_user)
    with change_reason(REASON, user=admin_user):
        services.add_port_override(l1, 3, 5, reason="Core 3 damaged")
    assert services.far_end_port(nt.ports.get(number=3)).label == "DC01-P01-IT01-FPP41-01-P05"
    assert services.far_end_port(it.ports.get(number=5)).label == "DC01-P01-NT01-FPP42-01-P03"
    assert services.far_end_port(nt.ports.get(number=5)) is None

    with change_reason(REASON, user=admin_user):
        with refused("catalog_override_reason"):
            PortOverride.objects.create(link=l1, a_port=1, b_port=2, reason="")
        with refused("catalog_override_port_range"):
            PortOverride.objects.create(link=l1, a_port=13, b_port=2, reason="x")
        with refused("catalog_override_unique_a"):
            PortOverride.objects.create(link=l1, a_port=3, b_port=8, reason="x")
        with refused("catalog_override_unique_b"):
            PortOverride.objects.create(link=l1, a_port=9, b_port=5, reason="x")


def test_s02_qa19_every_change_recorded(dc01, admin_user, position):
    with change_reason("Initial import test", user=admin_user):
        l1 = services.create_link(
            position("DC01-P01-NT01-FPP42-01"), position("DC01-P01-IT01-FPP41-01")
        )
    first = l1.history.get()
    assert first.history_user == admin_user
    assert first.history_change_reason == "Initial import test"
    assert first.history_date is not None
    assert first.status == "active" and first.number == l1.number
    with change_reason("Cable removed", user=admin_user):
        services.decommission_link(l1)
    newest, older = l1.history.order_by("-history_id")[:2]
    delta = newest.diff_against(older)
    changes = {c.field: (c.old, c.new) for c in delta.changes}
    assert changes["status"] == ("active", "decommissioned")
    assert newest.history_change_reason == "Cable removed"


def test_s02_qa20_reason_required(dc01, admin_user, position):
    rack = dc01["racks"]["P01-IT01"]
    port = position("DC01-P01-IT01-FPP41-01").ports.get(number=1)
    for obj, field, value in (
        (rack, "height_u", 45),
        (rack.panels.first(), "u_position", 20),
        (port, "note", "no reason given"),
    ):
        setattr(obj, field, value)
        with pytest.raises(MissingChangeReason):
            obj.save()
        obj.refresh_from_db()
        assert getattr(obj, field) != value
    with pytest.raises(MissingChangeReason):
        services.create_link(position("DC01-P01-NT01-FPP42-01"), position("DC01-P01-IT01-FPP41-01"))
    assert not Link.objects.exists()
    with refused("reason_not_empty"):
        sql(
            "INSERT INTO catalog_historicalsite "
            "(id, code, name, history_date, history_change_reason, history_type) "
            "VALUES (%s, 'DC09', '', now(), '  ', '+')",
            [dc01["site"].pk],
        )


def test_s02_qa21_labels_follow_moves(dc01, admin_user, position):
    panel = position("DC01-P01-NT01-FPP42-03").panel
    with change_reason("Panel moved down", user=admin_user):
        services.move_panel(panel, 39)  # U39 is free in a network rack
    assert position("DC01-P01-NT01-FPP39-03").label == "DC01-P01-NT01-FPP39-03"
    assert not TrunkPosition.objects.filter(panel__rack__code="NT01", panel__u_position=42).exists()
    history = list(panel.history.order_by("history_id").values_list("u_position", flat=True))
    assert history[0] == 42 and history[-1] == 39


def test_s02_qa22_link_ends_are_generic_endpoints(dc01, admin_user):
    assert Link._meta.get_field("end_a").related_model is Endpoint
    assert Link._meta.get_field("end_b").related_model is Endpoint
    assert (
        TrunkPosition.objects.count()
        == Endpoint.objects.filter(
            kind=Endpoint.Kind.TRUNK_POSITION, trunk_position__isnull=False
        ).count()
    )
    with change_reason(REASON, user=admin_user):
        loose = Endpoint.objects.create(kind=Endpoint.Kind.DEVICE_PORT)
    assert loose.pk
    assert not TrunkPosition.objects.filter(endpoint=loose).exists()


def test_s02_qa23_data_model_documented():
    text = (ROOT / "docs" / "data-model.md").read_text(encoding="utf-8")
    for model in catalog_models():
        if model.__name__.startswith("Historical"):
            continue
        assert model.__name__ in text, model.__name__
    for rule in (
        "catalog_link_position_free",
        "catalog_link_same_media",
        "catalog_link_trunk_fits",
        "catalog_link_same_panel",
        "catalog_link_distinct_ends",
        "catalog_link_ends_fixed",
        "catalog_link_number_fixed",
        "catalog_no_hard_delete",
        "catalog_panel_u_in_rack",
        "catalog_override_port_range",
        "reason_not_empty",
    ):
        assert rule in text, rule


def test_s02_install_date_and_details_are_stored(dc01, admin_user, position):
    """Supporting test: trunk details from the PRD key fields are stored on the link."""
    l1 = link(
        position("DC01-P01-NT01-FPP42-01"),
        position("DC01-P01-IT01-FPP41-01"),
        admin=admin_user,
        cable_id="TRK-0001",
        length_m="12.5",
        polarity="Type B",
        install_date=date(2024, 3, 1),
    )
    l1.refresh_from_db()
    assert (l1.cable_id, str(l1.length_m), l1.polarity, l1.install_date) == (
        "TRK-0001",
        "12.5",
        "Type B",
        date(2024, 3, 1),
    )
