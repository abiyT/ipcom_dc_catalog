"""Create the default administrator on a fresh installation (S19); run at every start.

Only when there are no users at all: administrator `admin` with password `admin`, which must be
replaced at first sign-in. On an installation that has users it does nothing.
"""

from django.core.management.base import BaseCommand

from apps.accounts import services


class Command(BaseCommand):
    help = "Create administrator admin / admin if the installation has no users yet."

    def handle(self, *args, **options):
        user = services.create_default_admin()
        if user is None:
            self.stdout.write("Users exist; no default account created.")
            return
        self.stdout.write(
            f"Created the default administrator {user.username} "
            f"(password: {services.DEFAULT_ADMIN_PASSWORD}). Sign in and change the password now."
        )
