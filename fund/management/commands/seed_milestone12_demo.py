from django.core.management import call_command
from django.core.management.base import BaseCommand

from fund.management.commands._operations import get_actor
from fund.models import PilotIssue
from fund.phase1 import create_pilot_issue, seed_phase1_readiness, seed_pilot_runbook


class Command(BaseCommand):
    help = "Seed Milestone 12 readiness, runbook, and a sample pilot issue."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="Founders!2026")

    def handle(self, *args, **options):
        call_command("seed_milestone11_demo", verbosity=0)
        actor = get_actor()
        readiness = seed_phase1_readiness(actor=actor)
        runbook = seed_pilot_runbook(actor=actor)
        if not PilotIssue.objects.filter(title="Sample pilot issue: confirm live bank statement process").exists():
            create_pilot_issue(
                actor,
                title="Sample pilot issue: confirm live bank statement process",
                issue_type=PilotIssue.IssueType.OPERATIONAL_RISK,
                severity=PilotIssue.Severity.MEDIUM,
                status=PilotIssue.Status.OPEN,
                description="Confirm who exports the first live bank statement and where the evidence is stored.",
                impact="Bank reconciliation could be delayed if this is not agreed before the first contribution cycle.",
                proposed_resolution="Assign Treasurer owner and rehearse the upload flow with a non-live CSV.",
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded Milestone 12 demo data: {len(readiness['created'])} readiness check(s), {len(runbook['created'])} runbook step(s)."
            )
        )
