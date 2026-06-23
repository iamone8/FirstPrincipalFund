from django.core.management.base import BaseCommand, CommandError

from fund.integrity import run_category_integrity_check, run_full_integrity_check
from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund, IntegrityCategory, IntegrityRun


class Command(BaseCommand):
    help = "Run Integrity Center checks."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--fund", default="First Principal Fund")
        parser.add_argument("--category", choices=list(IntegrityCategory.values))

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor was not found.")
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund was not found.")
        if options.get("category"):
            run = run_category_integrity_check(options["category"], fund=fund, actor=actor)
        else:
            run = run_full_integrity_check(fund=fund, actor=actor)
        style = self.style.SUCCESS if run.status != IntegrityRun.Status.FAILED else self.style.ERROR
        self.stdout.write(style(f"{run.run_reference}: {run.get_status_display()} ({run.total_checks} checks, {run.open_issues_created} created, {run.open_issues_updated} updated)."))
