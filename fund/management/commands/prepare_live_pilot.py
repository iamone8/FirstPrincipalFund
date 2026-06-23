from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.phase1 import prepare_live_pilot


class Command(BaseCommand):
    help = "Safely prepare the system for a live 3-founder pilot. Defaults to dry-run."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Print what would change. This is the default.")
        parser.add_argument("--confirm", action="store_true", help="Make conservative changes. Required for non-dry-run.")
        parser.add_argument("--allow-production-reset", action="store_true", help="Required for confirmed reset in production-like settings.")
        parser.add_argument("--keep-admin", required=True)
        parser.add_argument("--fund-name", default="First Principal Fund")
        parser.add_argument("--create-founders", action="store_true", help="Reserved for operator flow; use setup_founder_pilot for founder creation.")
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if not options["confirm"]:
            self.stdout.write("Running dry-run. No data will be changed.")
        try:
            record = prepare_live_pilot(
                keep_admin_email=options["keep_admin"],
                fund_name=options["fund_name"],
                actor=actor,
                confirm=options["confirm"],
                create_founders=options["create_founders"],
                allow_production_reset=options["allow_production_reset"],
            )
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)) from exc
        self.stdout.write(f"Reference: {record.run_reference}")
        self.stdout.write(f"Mode: {record.get_mode_display()}")
        self.stdout.write(f"Status: {record.get_status_display()}")
        self.stdout.write(f"Summary: {record.summary}")
        self.stdout.write(f"Identified: {record.objects_identified}")
        self.stdout.write(f"Changed: {record.objects_removed}")
        self.stdout.write(f"Skipped: {record.objects_skipped}")
