from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund
from fund.remediation import refresh_remediation_sla_status


class Command(BaseCommand):
    help = "Refresh remediation SLA/ageing status without repairing source records."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--fund", default="First Principal Fund")
        parser.add_argument("--notify", action="store_true", help="Allow policy-controlled notifications for overdue remediation.")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund was not found.")
        summary = refresh_remediation_sla_status(fund=fund, actor=actor)
        self.stdout.write(f"Fund: {fund.name}")
        for key, value in summary.items():
            self.stdout.write(f"{key}: {value}")
        if summary["overdue"] or summary["overdue_tasks"]:
            self.stdout.write(self.style.WARNING("Overdue remediation exists."))
        else:
            self.stdout.write(self.style.SUCCESS("No overdue remediation found."))
