import json

from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund
from fund.remediation import run_pre_live_readiness_gate


class Command(BaseCommand):
    help = "Create or refresh the pre-live operational readiness gate."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--fund", default="First Principal Fund")
        parser.add_argument("--fail-on-blocker", action="store_true")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund was not found.")
        checklist = run_pre_live_readiness_gate(fund=fund, actor=actor)
        payload = {
            "checklist_reference": checklist.checklist_reference,
            "status": checklist.status,
            "open_critical_issue_count": checklist.open_critical_issue_count,
            "open_high_issue_count": checklist.open_high_issue_count,
            "overdue_remediation_count": checklist.overdue_remediation_count,
            "expired_exception_count": checklist.expired_exception_count,
            "unresolved_blocker_count": checklist.unresolved_blocker_count,
            "summary": checklist.data_quality_summary,
        }
        if options["format"] == "json":
            self.stdout.write(json.dumps(payload, default=str, indent=2))
        else:
            for key, value in payload.items():
                self.stdout.write(f"{key}: {value}")
        if options["fail_on_blocker"] and checklist.unresolved_blocker_count:
            raise CommandError("Pre-live readiness gate has blockers.")
