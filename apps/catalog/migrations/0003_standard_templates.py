"""Seed the standard templates from the PRD (Administrator workflows; panel layout)."""

from django.db import migrations

PANELS = [
    # code, name, media, positions, ports per position, trunk type
    ("FIBER-1U", "Fiber 1U, 4 × MPO-24 (48 ports)", "fiber", 4, 12, "MPO-24"),
    ("COPPER-1U", "Copper 1U, 4 × UTP-6 (24 ports)", "copper", 4, 6, "UTP-6"),
]

RACKS = [
    # code, name, role, fiber U positions, copper U positions
    (
        "NETWORK",
        "Standard network rack",
        "network",
        [42, 40, 38, 36, 34, 32, 30],
        [9, 8, 6, 5, 3, 2],
    ),
    ("IT", "Standard IT rack", "it", [41], [39]),
    ("TELECOM", "Telecom cross-connect (as TR01)", "cross_connect", [13, 11, 10], [8, 6, 5, 3, 2]),
]


def seed(apps, schema_editor):
    PanelTemplate = apps.get_model("catalog", "PanelTemplate")
    RackTemplate = apps.get_model("catalog", "RackTemplate")
    RackTemplateSlot = apps.get_model("catalog", "RackTemplateSlot")
    panels = {}
    for code, name, media, positions, ports, trunk in PANELS:
        panels[media] = PanelTemplate.objects.create(
            code=code,
            name=name,
            media=media,
            position_count=positions,
            ports_per_position=ports,
            trunk_type=trunk,
        )
    for code, name, role, fiber_us, copper_us in RACKS:
        template = RackTemplate.objects.create(code=code, name=name, role=role, height_u=42)
        for media, us in (("fiber", fiber_us), ("copper", copper_us)):
            for u in us:
                RackTemplateSlot.objects.create(
                    template=template, u_position=u, panel_template=panels[media]
                )


class Migration(migrations.Migration):
    dependencies = [("catalog", "0002_database_rules")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
