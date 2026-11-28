"""S03 · Site build and import: automated QA points S03-QA-01 to S03-QA-18.

Run one point with `pytest -k s03_qa09`. Most tests build DC01 (46 racks) in the test
database and import data/corrected_links.csv as committed.
"""

from __future__ import annotations

import csv
import io
import re
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command
from django.db.models import Q

from apps.catalog import services as catalog
from apps.catalog.history import change_reason
from apps.catalog.models import Link, Panel, Port, Rack, Room, TrunkPosition
from apps.imports import services
from apps.imports.fileformat import COLUMNS, FileError, read_rows
from apps.imports.models import ImportBatch

pytestmark = pytest.mark.django_db

ROOT = Path(__file__).resolve().parents[2]
CSV_PATH = ROOT / "data" / "corrected_links.csv"
GO_LIVE = "Go-live import"


# ---------------------------------------------------------------- helpers


def corrected_text() -> str:
    return CSV_PATH.read_bytes().decode("utf-8-sig")


def corrected_rows() -> list[dict]:
    return list(csv.DictReader(io.StringIO(corrected_text())))


def to_csv(rows: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def dry_run(text: str, user=None) -> ImportBatch:
    return services.create_batch(file_name="test.csv", data=text.encode("utf-8"), user=user)


def commit(text: str, user, reason: str = GO_LIVE) -> ImportBatch:
    batch = dry_run(text, user)
    return services.run(batch, commit=True, reason=reason, user=user)


def errors_by_row(batch: ImportBatch) -> dict[int, list[str]]:
    found: dict[int, list[str]] = {}
    for error in batch.errors:
        found.setdefault(error["row"], []).append(error["problem"])
    return found


def live_endpoints() -> set[int]:
    links = Link.objects.filter(status__in=Link.LIVE_STATUSES)
    return set(links.values_list("end_a_id", flat=True)) | set(
        links.values_list("end_b_id", flat=True)
    )


@pytest.fixture
def restart_link_numbers(db):
    """Sequences are not rolled back between tests; start numbering afresh."""
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("ALTER SEQUENCE catalog_link_number_seq RESTART WITH 1")


@pytest.fixture
def built_dc01(db, admin_user):
    return catalog.build_site("DC01", reason="Initial DC01 build", user=admin_user)


@pytest.fixture
def imported(built_dc01, admin_user):
    batch = commit(corrected_text(), admin_user)
    assert batch.outcome == "committed", batch.errors[:5]
    return batch


# ---------------------------------------------------------------- QA points


def test_s03_qa01_links_keep_their_source(built_dc01, admin_user):
    with change_reason("QA test", user=admin_user):
        link = catalog.create_link(
            catalog.find_position("DC01-P01-NT01-FPP42-01"),
            catalog.find_position("DC01-P01-IT01-FPP41-01"),
            source_cell="C2",
            source_text="DC01-P01-NT01-FPP42-01 -> DC01-P01-IT01-FPP41-01",
        )
    link.refresh_from_db()
    assert link.source_cell == "C2"
    assert link.source_text == "DC01-P01-NT01-FPP42-01 -> DC01-P01-IT01-FPP41-01"
    record = link.history.get()
    assert record.source_cell == "C2" and record.source_text.startswith("DC01-P01-NT01")


def test_s03_qa02_dc01_built_from_templates(built_dc01):
    assert sorted(Room.objects.values_list("code", "room_type")) == [
        ("P01", "pod"),
        ("P02", "pod"),
        ("P03", "pod"),
        ("P04", "pod"),
        ("TR01", "telecom"),
        ("TR02", "telecom"),
    ]
    assert Rack.objects.count() == 46
    assert Rack.objects.filter(role="network").count() == 8
    assert Rack.objects.filter(role="it").count() == 36
    assert Rack.objects.filter(role="cross_connect").count() == 2
    for pod in ("P01", "P02", "P03", "P04"):
        codes = sorted(Rack.objects.filter(room__code=pod).values_list("code", flat=True))
        assert codes == ["IT01", "IT02", "IT03", "IT04", "IT05", "IT06", "IT07", "IT08", "IT09"] + [
            "NT01",
            "NT02",
        ]
    assert built_dc01 == {
        "racks": 46,
        "fiber_panels": 98,
        "copper_panels": 94,
        "fiber_positions": 392,
        "copper_positions": 376,
        "fiber_ports": 4704,
        "copper_ports": 2256,
    }
    assert Panel.objects.filter(media="fiber").count() == 98
    assert TrunkPosition.objects.count() == 768
    assert Port.objects.count() == 6960
    for rack in Rack.objects.all():
        assert rack.history.get().history_change_reason == "Initial DC01 build"


def test_s03_qa03_build_refuses_existing_site(built_dc01):
    out = StringIO()
    with pytest.raises(CommandError, match="DC01 already exists"):
        call_command("build_site", "DC01", stdout=out)
    assert Rack.objects.count() == 46


def test_s03_qa04_file_format(built_dc01):
    text = corrected_text()
    assert len(read_rows(text)) == 377
    assert len(read_rows("﻿" + text.replace("\r\n", "\n").replace("\n", "\r\n"))) == 377
    assert len(read_rows(text.replace("\r\n", "\n"))) == 377

    rows = corrected_rows()
    without_end_b = io.StringIO()
    fields = [c for c in COLUMNS if c != "end_b"]
    writer = csv.DictWriter(without_end_b, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows[:3])
    with pytest.raises(FileError, match="Missing column: end_b"):
        read_rows(without_end_b.getvalue())
    with pytest.raises(FileError, match="No rows"):
        read_rows(",".join(COLUMNS) + "\r\n")
    with pytest.raises(FileError, match="No rows"):
        read_rows("")


def test_s03_qa05_row_checks_with_row_numbers(built_dc01):
    rows = corrected_rows()[:12]
    rows[0]["end_a"] = "DC01-P03-NT02-FPP03-04"  # row 2
    rows[1]["end_a"] = "DC01-P01-NT1-FPP42-01"  # row 3
    rows[2]["media"] = "Glass"  # row 4
    rows[3]["usable_ports"] = "8"  # row 5 (MPO-24)
    rows[4]["type"] = "NT-NT"  # row 6 (an NT->IT row)
    rows[5]["link_id"] = "L12A"  # row 7
    rows[7]["link_id"] = rows[6]["link_id"]  # row 9 repeats row 8
    rows[9]["end_b"] = rows[8]["end_b"]  # row 11 reuses row 10's position
    batch = dry_run(to_csv(rows))
    found = errors_by_row(batch)
    assert "Unknown panel FPP03 (U3 is copper: CPP03?)" in found[2]
    assert any(p.startswith("Not a position label") for p in found[3])
    assert any(p.startswith("Unknown media") for p in found[4])
    assert "Usable ports must be 12 for MPO-24" in found[5]
    assert "Type should be NT-IT" in found[6]
    assert any(p.startswith("Bad link ID") for p in found[7])
    assert "Link ID also on row 8" in found[9]
    assert "Position already used by row 10" in found[11]
    assert set(found) == {2, 3, 4, 5, 6, 7, 9, 11}
    assert batch.valid_count == 4


def test_s03_qa06_database_rules_reported_per_row(built_dc01, admin_user):
    with change_reason("QA test", user=admin_user):
        catalog.create_link(
            catalog.find_position("DC01-P01-NT01-FPP42-01"),
            catalog.find_position("DC01-P01-IT01-FPP41-01"),
            number=1,
        )
    base = corrected_rows()[1]
    rows = [
        dict(
            base,
            link_id="L9001",
            type="NT-IT",
            end_a="DC01-P01-NT01-FPP42-02",
            end_b="DC01-P01-IT01-CPP39-01",
        ),
        dict(
            base,
            link_id="L9002",
            type="NT-NT",
            end_a="DC01-P01-NT01-FPP40-01",
            end_b="DC01-P01-NT01-FPP40-03",
        ),
        dict(
            base,
            link_id="L9003",
            type="NT-IT",
            end_a="DC01-P01-NT01-FPP38-01",
            end_b="DC01-P01-IT01-FPP41-01",
        ),
        dict(
            base,
            link_id="L9004",
            type="NT-IT",
            end_a="DC01-P01-NT01-FPP38-02",
            end_b="DC01-P01-IT02-FPP41-01",
        ),
    ]
    batch = dry_run(to_csv(rows), admin_user)
    found = errors_by_row(batch)
    assert found[2] == ["Media mismatch: fiber trunk on a copper panel"]
    assert found[3] == ["Both ends are on the same panel"]
    assert found[4] == ["Position already used by L0001"]
    assert 5 not in found
    assert batch.valid_count == 1


def test_s03_qa07_dry_run_saves_nothing(built_dc01, admin_user):
    batch = dry_run(corrected_text(), admin_user)
    assert (batch.row_count, batch.valid_count, batch.error_count) == (377, 377, 0)
    assert Link.objects.count() == 0
    assert Link.history.count() == 0
    stored = ImportBatch.objects.get(pk=batch.pk)
    assert (stored.mode, stored.outcome, stored.row_count) == ("dry_run", "clean", 377)
    assert stored.content == corrected_text()


def test_s03_qa08_commit_is_all_or_none(built_dc01, admin_user):
    rows = corrected_rows()
    rows[100]["end_b"] = rows[0]["end_b"]  # occupied (in the file)
    batch = commit(to_csv(rows), admin_user)
    assert batch.outcome == "has_errors"
    assert batch.error_count == 1
    assert Link.objects.count() == 0

    batch = commit(corrected_text(), admin_user)
    assert batch.outcome == "committed"
    assert Link.objects.count() == 377


def test_s03_qa09_m1_gate_377_links_zero_errors(imported):
    assert imported.error_count == 0
    assert imported.created_count == 377
    links = Link.objects.all()
    assert links.filter(status="active").count() == 377
    assert links.filter(media="fiber").count() == 189
    assert links.filter(media="copper").count() == 188
    assert not links.filter(source_cell="").exists()
    assert Link.objects.get(number=1).source_cell == "C2"
    assert set(Link.objects.filter(number__gte=373).values_list("source_cell", flat=True)) == {
        "TR diagram"
    }

    types: dict[str, int] = {}
    for row in corrected_rows():
        types[row["type"]] = types.get(row["type"], 0) + 1
    assert types == {"NT-IT": 288, "NT-NT": 36, "NT-TR": 48, "TR-TR": 5}

    used = live_endpoints()
    fiber = TrunkPosition.objects.filter(panel__media="fiber")
    copper = TrunkPosition.objects.filter(panel__media="copper")
    assert fiber.count() == 392 and copper.count() == 376
    assert fiber.filter(endpoint_id__in=used).count() == 378
    assert fiber.exclude(endpoint_id__in=used).count() == 14
    assert copper.filter(endpoint_id__in=used).count() == 376
    assert copper.exclude(endpoint_id__in=used).count() == 0


def test_s03_qa10_imported_links_are_the_right_links(imported):
    def ends(number):
        link = Link.objects.get(number=number)
        return link.end_a.label, link.end_b.label

    assert ends(298) == ("DC01-P03-NT01-FPP36-01", "DC01-P03-IT07-FPP41-01")
    assert ends(19) == ("DC01-P01-NT01-FPP34-03", "DC01-TR01-CR01-FPP10-01")
    assert ends(20) == ("DC01-P01-NT01-FPP34-04", "DC01-TR02-CR01-FPP10-01")
    assert ends(377) == ("DC01-TR01-CR01-CPP08-04", "DC01-TR02-CR01-CPP08-04")
    l377 = Link.objects.get(number=377)
    assert (l377.media, l377.trunk_type) == ("copper", "UTP-6")

    it07 = TrunkPosition.objects.filter(panel__rack__room__code="P03", panel__rack__code="IT07")
    assert it07.count() == 8 and all(p.status == "in_use" for p in it07)

    trunk = {"MPO-24 (12 x LC duplex)": "MPO-24", "UTP trunk (6 x RJ45)": "UTP-6"}
    by_number = {link.number: link for link in Link.objects.select_related("end_a", "end_b")}
    for row in corrected_rows():
        link = by_number[int(row["link_id"][1:])]
        assert link.end_a.label == row["end_a"], row["link_id"]
        assert link.end_b.label == row["end_b"], row["link_id"]
        assert link.media == row["media"].lower()
        assert link.trunk_type == trunk[row["trunk_type"]]


def test_s03_qa11_numbering_continues(restart_link_numbers, imported, admin_user):
    with change_reason("QA test", user=admin_user):
        link = catalog.create_link(
            catalog.find_position("DC01-P01-NT01-FPP30-04"),
            catalog.find_position("DC01-P02-NT01-FPP30-04"),
        )
    assert link.link_id == "L0378"

    base = corrected_rows()[0]
    row = dict(
        base,
        link_id="",
        type="NT-NT",
        end_a="DC01-P02-NT02-FPP30-04",
        end_b="DC01-P03-NT01-FPP30-04",
    )
    batch = commit(to_csv([row]), admin_user, reason="Blank ID test")
    assert batch.outcome == "committed", batch.errors
    newest = Link.objects.order_by("-number").first()
    assert newest.link_id == "L0379"


def test_s03_qa12_reimport_changes_nothing(imported, admin_user):
    history_before = Link.history.count()
    again = commit(corrected_text(), admin_user, reason="Second import")
    assert again.outcome == "committed"
    assert (again.created_count, again.unchanged_count, again.error_count) == (0, 377, 0)
    assert Link.history.count() == history_before

    row = dict(corrected_rows()[0], end_b="DC01-P01-IT02-FPP41-01")
    changed = commit(to_csv([row]), admin_user, reason="Changed row")
    assert changed.outcome == "has_errors"
    assert changed.errors[0]["problem"] == "L0001 already exists with different values (end_b)"
    assert Link.objects.get(number=1).end_b.label == "DC01-P01-IT01-FPP41-01"


def test_s03_qa13_every_imported_link_has_its_history(imported, admin_user):
    row_of = {int(r["link_id"][1:]): n for n, r in enumerate(corrected_rows(), start=2)}
    for link in Link.objects.all():
        records = list(link.history.all())
        assert len(records) == 1, link.link_id
        record = records[0]
        assert record.history_user == admin_user
        assert record.history_change_reason == (
            f"{GO_LIVE} (import #{imported.pk}, row {row_of[link.number]})"
        )
    assert Link.objects.get(number=1).history.get().history_change_reason.endswith("row 2)")


def test_s03_qa14_command_line_import(built_dc01, admin_user):
    out = StringIO()
    call_command("import_links", str(CSV_PATH), "--reason", "CLI test", stdout=out)
    assert "377 rows, 377 valid, 0 errors" in out.getvalue()
    assert Link.objects.count() == 0

    out = StringIO()
    call_command(
        "import_links",
        str(CSV_PATH),
        "--commit",
        "--reason",
        "CLI test",
        "--user",
        "abiy.admin",
        stdout=out,
    )
    assert "377 created" in out.getvalue()
    assert Link.objects.count() == 377

    bad = ROOT / ".pytest_cache" / "s03_bad.csv"
    bad.parent.mkdir(exist_ok=True)
    rows = corrected_rows()[:3]
    rows[1]["media"] = "Glass"
    bad.write_text(to_csv(rows), encoding="utf-8")
    out = StringIO()
    with pytest.raises(CommandError):
        call_command("import_links", str(bad), "--reason", "x", stdout=out)
    assert re.search(r"row 3: .*Unknown media", out.getvalue())


def test_s03_qa15_only_administrators_can_import(viewer_client, client, built_dc01):
    for url in ("/import/", "/import/template.csv"):
        assert viewer_client.get(url).status_code == 403
    upload = io.BytesIO(corrected_text().encode("utf-8"))
    upload.name = "corrected_links.csv"
    assert viewer_client.post("/import/", {"file": upload}).status_code == 403
    assert viewer_client.post("/import/1/commit/", {"reason": "x"}).status_code == 403
    assert ImportBatch.objects.count() == 0 and Link.objects.count() == 0
    response = client.get("/import/")
    assert response.status_code == 302 and response["Location"].startswith("/sign-in/")


def test_s03_qa16_upload_dry_run_and_commit_on_the_page(admin_client, built_dc01):
    def upload(text: str, name: str = "corrected_links.csv"):
        handle = io.BytesIO(text.encode("utf-8"))
        handle.name = name
        response = admin_client.post("/import/", {"file": handle})
        assert response.status_code == 302, response.content[:300]
        return response["Location"]

    clean_url = upload(corrected_text())
    html = admin_client.get(clean_url).content.decode()
    assert "377 rows · 377 valid · 0 errors" in html
    assert re.search(r"<button type=\"submit\" class=\"btn btn-primary\">Commit 377 rows", html)

    rows = corrected_rows()
    rows[0]["end_a"] = "DC01-P03-NT02-FPP03-04"
    rows[1]["media"] = "Glass"
    rows[2]["usable_ports"] = "8"
    bad_url = upload(to_csv(rows), "bad.csv")
    html = admin_client.get(bad_url).content.decode()
    assert "3 errors" in html
    assert html.count('class="import-error"') == 3
    for row_number in ("2", "3", "4"):
        assert re.search(rf'<td class="mono">{row_number}</td>', html)
    assert "Unknown panel FPP03 (U3 is copper: CPP03?)" in html
    assert re.search(r"Commit 377 rows", html) and " disabled" in html
    assert "Fix the errors and upload again. Commit is all-or-none." in html
    bad_pk = int(bad_url.rstrip("/").split("/")[-1])
    response = admin_client.post(f"/import/{bad_pk}/commit/", {"reason": "Try anyway"})
    assert response.status_code == 400
    assert Link.objects.count() == 0

    clean_pk = int(clean_url.rstrip("/").split("/")[-1])
    response = admin_client.post(f"/import/{clean_pk}/commit/", {"reason": ""})
    assert response.status_code == 400
    assert Link.objects.count() == 0
    response = admin_client.post(f"/import/{clean_pk}/commit/", {"reason": GO_LIVE})
    assert response.status_code == 302
    html = admin_client.get(response["Location"]).content.decode()
    assert "377 created" in html
    assert Link.objects.count() == 377


def test_s03_qa17_csv_template_download(admin_client):
    response = admin_client.get("/import/template.csv")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    first_line = response.content.decode("utf-8").splitlines()[0]
    # Amended by S13 v2: the template now ends with the optional trunk-detail columns
    # (checked by S13-QA-01); the 11 columns of the import format come first, in order.
    assert first_line.startswith(
        "link_id,type,media,trunk_type,usable_ports,end_a,end_b,status,source_cell,"
        "original_excel_text,note"
    )


def test_s03_qa18_import_format_documented():
    text = (ROOT / "docs" / "import-format.md").read_text(encoding="utf-8")
    for column in COLUMNS:
        assert f"`{column}`" in text, column
    assert "`OK` (= active" in text
    assert "already exists with different values" in text
    assert "unchanged" in text


def test_s03_link_lookup_by_endpoint_is_unique(imported):
    """Supporting test: no position appears in two live links after the import."""
    seen = set()
    for a, b in Link.objects.values_list("end_a_id", "end_b_id"):
        assert a not in seen and b not in seen
        seen.update((a, b))
    assert not Link.objects.filter(Q(end_a_id=None) | Q(end_b_id=None)).exists()
