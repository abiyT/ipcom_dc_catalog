"""Bulk link import: dry run and all-or-none commit (WF-14), shared by the page and the command.

Rows are applied inside one transaction with a savepoint per row, so the database rules from
S02 check every row and each refusal is reported against its row. A dry run always rolls
back; a commit keeps everything only when no row failed.
"""

from __future__ import annotations

import hashlib
import re

from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from apps.catalog import services as catalog
from apps.catalog.history import change_reason
from apps.catalog.models import Link

from .fileformat import FileError, ImportRow, PositionIndex, RowError, check_rows, decode, read_rows
from .models import ImportBatch

COMPARED_FIELDS = ("media", "trunk_type", "status", "source_cell", "source_text", "note")


class _Rollback(Exception):
    """Raised inside the transaction to undo a dry run or a failed commit."""


def create_batch(*, file_name: str, data: bytes, user=None) -> ImportBatch:
    """Store an uploaded file (CSV, or an .xlsx kept as its first sheet in CSV) and dry-run it."""
    text = decode(data, file_name)
    batch = ImportBatch.objects.create(
        file_name=file_name,
        sha256=hashlib.sha256(data).hexdigest(),
        content=text,
        created_by=user,
    )
    run(batch, commit=False, user=user)
    return batch


def run(batch: ImportBatch, *, commit: bool, reason: str = "", user=None) -> ImportBatch:
    """Check and apply every row of the batch. Dry run: always undone. Commit: all or none."""
    if commit and not reason.strip():
        raise ValueError("A commit needs a reason.")
    rows = read_rows(batch.content)
    index = PositionIndex()
    check_rows(rows, index)
    created = unchanged = 0
    try:
        with transaction.atomic():
            _number_blank_rows(rows)
            # The whole import is one change in the change log (S12); each row keeps its own
            # reason "<reason> (import #n, row r)" on its history row.
            with change_reason(
                f"{reason or 'Dry run'} (import #{batch.pk})", user=user, action="import"
            ):
                for row in rows:
                    if row.errors:
                        continue
                    outcome = _apply(row, batch, reason=reason or "Dry run", user=user)
                    if outcome == "created":
                        created += 1
                    elif outcome == "unchanged":
                        unchanged += 1
            failed = any(row.errors for row in rows)
            if not commit or failed:
                raise _Rollback
            _move_sequence_past_numbers()
    except _Rollback:
        pass

    errors = [e for row in rows for e in row.errors]
    failed = bool(errors)
    batch.row_count = len(rows)
    batch.valid_count = sum(1 for row in rows if not row.errors)
    batch.error_count = len(errors)
    batch.errors = [e.as_dict() for e in errors]
    if commit and not failed:
        batch.mode = ImportBatch.Mode.COMMIT
        batch.outcome = ImportBatch.Outcome.COMMITTED
        batch.created_count = created
        batch.unchanged_count = unchanged
        batch.reason = reason.strip()
        batch.committed_at = timezone.now()
    else:
        batch.outcome = ImportBatch.Outcome.HAS_ERRORS if failed else ImportBatch.Outcome.CLEAN
        batch.created_count = created if not failed else 0
        batch.unchanged_count = unchanged if not failed else 0
    batch.save()
    return batch


def _apply(row: ImportRow, batch: ImportBatch, *, reason: str, user) -> str:
    fields = row.link_fields
    if row.number is not None:
        existing = Link.objects.filter(number=row.number).first()
        if existing is not None:
            different = [
                end
                for end, position in (("end_a", row.position_a), ("end_b", row.position_b))
                if getattr(existing, f"{end}_id") != position.endpoint_id
            ] + [name for name in COMPARED_FIELDS if getattr(existing, name) != fields[name]]
            different += [
                name for name, value in row.details.items() if getattr(existing, name) != value
            ]
            if different:
                row.error(
                    f"{existing.link_id} already exists with different values "
                    f"({', '.join(different)})"
                )
                return "error"
            return "unchanged"
    try:
        with (
            transaction.atomic(),
            change_reason(f"{reason} (import #{batch.pk}, row {row.row})", user=user),
        ):
            catalog.create_link(
                row.position_a,
                row.position_b,
                number=row.number,
                media=fields["media"],
                trunk_type=fields["trunk_type"],
                status=fields["status"],
                source_cell=fields["source_cell"],
                source_text=fields["source_text"],
                note=fields["note"],
                **row.details,
            )
    except IntegrityError as exc:
        row.error(explain(exc, row))
        return "error"
    return "created"


RULE_MESSAGES = {
    "catalog_link_same_panel": "Both ends are on the same panel",
    "catalog_link_distinct_ends": "Both ends are the same position",
}


def explain(exc: IntegrityError, row: ImportRow) -> str:
    """A plain message for a database rule refusal (rule names in docs/data-model.md)."""
    cause = exc.__cause__
    rule = getattr(getattr(cause, "diag", None), "constraint_name", "") or ""
    text = str(getattr(getattr(cause, "diag", None), "message_primary", "") or exc)
    if rule == "catalog_link_position_free":
        found = re.search(r"\((L\d+)\)", text)
        return f"Position already used by {found[1] if found else 'another link'}"
    if rule == "catalog_link_same_media":
        panels = {row.position_a.panel.media, row.position_b.panel.media}
        other = next((m for m in panels if m != row.media), row.position_b.panel.media)
        return f"Media mismatch: {row.media} trunk on a {other} panel"
    if rule == "catalog_link_trunk_fits":
        return f"Trunk type {row.trunk_type} does not fit {row.position_a.panel.media} panels"
    if rule in RULE_MESSAGES:
        return RULE_MESSAGES[rule]
    if "number" in rule:
        return f"Link ID L{row.number:04d} already exists"
    return text


def _number_blank_rows(rows: list[ImportRow]) -> None:
    """Give rows without a link ID the next free numbers, without touching the sequence.

    Numbers are worked out here and inserted explicitly, so a dry run or a failed commit never
    uses up sequence numbers. The sequence moves only after a successful commit.
    """
    blank = [row for row in rows if row.number is None and not row.errors]
    if not blank:
        return
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT GREATEST("
            " (SELECT COALESCE(MAX(number), 0) FROM catalog_link),"
            " (SELECT CASE WHEN is_called THEN last_value ELSE 0 END"
            "  FROM catalog_link_number_seq))"
        )
        in_use = cursor.fetchone()[0]
    next_number = max([in_use] + [row.number or 0 for row in rows]) + 1
    for row in blank:
        row.number = next_number
        next_number += 1


def _move_sequence_past_numbers(at_least: int = 0) -> None:
    """Make the next link number larger than every number in use (never moves backwards)."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT setval('catalog_link_number_seq', n) FROM ("
            " SELECT GREATEST("
            "  (SELECT COALESCE(MAX(number), 0) FROM catalog_link), %s,"
            "  (SELECT CASE WHEN is_called THEN last_value ELSE 0 END"
            "   FROM catalog_link_number_seq)) AS n) wanted "
            "WHERE n > 0",
            [at_least],
        )


__all__ = ["FileError", "RowError", "create_batch", "run"]
