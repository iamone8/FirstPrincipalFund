from django.core.management.base import BaseCommand

from fund.acceptance import seed_clean_pilot_dataset
from fund.management.commands._operations import add_actor_argument, get_actor


class Command(BaseCommand):
    help = "Seed a conservative local clean pilot dataset for Milestone 24."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--fund", default="First Principal Fund", help="Fund name to seed.")
        parser.add_argument("--reset-demo-data", action="store_true", help="Local-development reset marker; does not delete immutable financial history.")
        parser.add_argument("--founder-admin-email", default="founder.admin@firstprincipalfund.local")
        parser.add_argument("--member-count", type=int, default=3)
        parser.add_argument("--with-sample-ledger", action="store_true")
        parser.add_argument("--with-sample-statements", action="store_true")
        parser.add_argument("--with-sample-loans", action="store_true")
        parser.add_argument("--with-sample-distributions", action="store_true")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        run = seed_clean_pilot_dataset(
            fund_name=options["fund"],
            actor=actor,
            founder_admin_email=options["founder_admin_email"],
            member_count=options["member_count"],
            reset_demo_data=options["reset_demo_data"],
            with_sample_ledger=options["with_sample_ledger"],
            with_sample_statements=options["with_sample_statements"],
            with_sample_loans=options["with_sample_loans"],
            with_sample_distributions=options["with_sample_distributions"],
            dry_run=options["dry_run"],
        )
        style = self.style.SUCCESS if run.status == run.Status.COMPLETED else self.style.ERROR
        self.stdout.write(style(f"{run.run_reference}: {run.get_status_display()}"))
        self.stdout.write(run.summary)
        if run.error_message:
            self.stdout.write(self.style.ERROR(run.error_message))
        if not options["dry_run"]:
            self.stdout.write("Next: run route_permission_check --fail-on-error and review /acceptance/.")
