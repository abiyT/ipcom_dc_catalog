"""Build a site (DC01) from the standard rack templates: 4 pods and 2 telecom rooms, 46 racks."""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.catalog import services


class Command(BaseCommand):
    help = "Build a site from the standard templates (DC01: 4 pods, 2 telecom rooms, 46 racks)."

    def add_arguments(self, parser):
        parser.add_argument("site", help="Site code, for example DC01")
        parser.add_argument("--name", default="")
        parser.add_argument("--pods", type=int, default=services.DEFAULT_PODS)
        parser.add_argument("--it-racks", type=int, default=services.DEFAULT_IT_RACKS)
        parser.add_argument("--telecom-rooms", type=int, default=services.DEFAULT_TELECOM_ROOMS)
        parser.add_argument("--reason", default="", help='Defaults to "Initial <site> build"')
        parser.add_argument("--user", default="", help="Username recorded in the history")

    def handle(self, *args, **options):
        code = options["site"].strip().upper()
        user = None
        if options["user"]:
            user = get_user_model().objects.filter(username__iexact=options["user"]).first()
            if user is None:
                raise CommandError(f"No user {options['user']}.")
        try:
            counts = services.build_site(
                code,
                name=options["name"],
                pods=options["pods"],
                it_racks=options["it_racks"],
                telecom_rooms=options["telecom_rooms"],
                reason=options["reason"] or f"Initial {code} build",
                user=user,
            )
        except services.SiteExists as exc:
            raise CommandError(str(exc)) from exc
        positions = counts["fiber_positions"] + counts["copper_positions"]
        ports = counts["fiber_ports"] + counts["copper_ports"]
        self.stdout.write(
            f"Built {code}: {counts['racks']} racks, "
            f"{counts['fiber_panels'] + counts['copper_panels']} panels "
            f"({counts['fiber_panels']} fiber, {counts['copper_panels']} copper), "
            f"{positions:,} positions, {ports:,} ports."
        )
