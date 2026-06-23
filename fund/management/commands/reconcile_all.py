from django.core.management.base import BaseCommand, CommandError

from fund.integrity import reconcile_all
from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund


class Command(BaseCommand):
    help = "Run read-only reconciliation integrity checks across supported domains."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--fund", default="First Principal Fund")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor was not found.")
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund was not found.")
        result = reconcile_all(actor=actor, fund=fund)
        for run in result["runs"]:
            self.stdout.write(f"{run.get_run_type_display()}: {run.get_status_display()} ({run.open_issues_created} created, {run.open_issues_updated} updated)")
        self.stdout.write(self.style.SUCCESS(f"Open critical issues: {result['summary']['open_critical']}"))
