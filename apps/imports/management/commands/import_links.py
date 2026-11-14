"""Import a link list in the corrected_links.csv format: dry run by default, --commit to save."""

from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.imports import services
from apps.imports.fileformat import FileError


class Command(BaseCommand):
    help = "Dry-run or commit a link list. Commit saves all rows or none."

    def add_arguments(self, parser):
        parser.add_argument("file")
        parser.add_argument("--commit", action="store_true", help="Save the rows (all or none)")
        parser.add_argument("--reason", default="", help="Required with --commit")
        parser.add_argument("--user", default="", help="Username recorded in the history")

    def handle(self, *args, **options):
        path = Path(options["file"])
        if not path.is_file():
            raise CommandError(f"No file {path}.")
        user = None
        if options["user"]:
            user = get_user_model().objects.filter(username__iexact=options["user"]).first()
            if user is None:
                raise CommandError(f"No user {options['user']}.")
        if options["commit"] and (not options["reason"].strip() or user is None):
            raise CommandError("--commit needs --reason and --user.")
        try:
            batch = services.create_batch(file_name=path.name, data=path.read_bytes(), user=user)
        except FileError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            f"Import #{batch.pk}: {batch.row_count} rows, {batch.valid_count} valid, "
            f"{batch.error_count} errors"
        )
        if batch.error_count:
            for error in batch.errors:
                self.stdout.write(f"row {error['row']}: {error['label']}: {error['problem']}")
            raise CommandError(f"{batch.error_count} errors. Nothing was saved.")
        if not options["commit"]:
            self.stdout.write(
                f"Dry run only: {batch.created_count} would be created. Nothing saved."
            )
            return
        services.run(batch, commit=True, reason=options["reason"], user=user)
        if batch.error_count:
            for error in batch.errors:
                self.stdout.write(f"row {error['row']}: {error['label']}: {error['problem']}")
            raise CommandError(f"{batch.error_count} errors at commit. Nothing was saved.")
        self.stdout.write(f"{batch.created_count} created, {batch.unchanged_count} unchanged.")
