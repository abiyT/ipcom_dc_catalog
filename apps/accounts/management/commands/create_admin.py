"""Create an administrator from the server's command line (the first one, or as a break-glass)."""

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts import services
from apps.accounts.models import User


class Command(BaseCommand):
    help = (
        "Create an administrator with a temporary password that must be changed at first sign-in."
    )

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--full-name", required=True)

    def handle(self, *args, **options):
        username = services.normalise_username(options["username"])
        try:
            User.username_validator(username)
        except ValidationError as exc:
            raise CommandError(f"Invalid username: {' '.join(exc.messages)}") from exc
        if User.objects.filter(username__iexact=username).exists():
            raise CommandError(f"A user named {username} already exists. Nothing was changed.")
        user, password = services.create_user(
            actor=None,
            full_name=options["full_name"],
            username=username,
            role=User.Role.ADMINISTRATOR,
        )
        self.stdout.write(f"Created administrator {user.username} ({user.full_name}).")
        self.stdout.write(f"Temporary password (shown once): {password}")
        self.stdout.write("They must replace it at first sign-in.")
