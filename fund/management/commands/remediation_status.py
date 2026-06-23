from django.core.management.base import BaseCommand, CommandError

from fund.models import Fund, OperationalSignoffChecklist, RemediationPlan
from fund.remediation import get_remediation_dashboard_summary, get_remediation_policy


class Command(BaseCommand):
    help = "Print Remediation Center status."

    def add_arguments(self, parser):
        parser.add_argument("--fund", default="First Principal Fund")

    def handle(self, *args, **options):
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund was not found.")
        summary = get_remediation_dashboard_summary(fund)
        policy = get_remediation_policy(fund)
        self.stdout.write(f"Fund: {fund.name}")
        self.stdout.write(f"Remediation enabled: {policy.remediation_enabled}")
        self.stdout.write(f"Open plans: {summary['open_plans']}")
        self.stdout.write(f"Critical awaiting approval: {summary['critical_awaiting_approval']}")
        self.stdout.write(f"Plans ready for review: {summary['ready_for_review']}")
        self.stdout.write(f"Overdue tasks: {summary['overdue_tasks']}")
        self.stdout.write(f"Active exceptions: {summary['active_exceptions']}")
        self.stdout.write(f"Expired exceptions: {summary['expired_exceptions']}")
        latest = summary["latest_gate"]
        self.stdout.write(f"Latest pre-live readiness: {latest.checklist_reference if latest else '-'}")
        self.stdout.write(f"Latest pre-live status: {latest.get_status_display() if latest else 'Not started'}")
        self.stdout.write("Plans by status:")
        for row in summary["plans_by_status"]:
            self.stdout.write(f"  {row['status']}: {row['count']}")
        blocked = OperationalSignoffChecklist.objects.filter(fund=fund, status=OperationalSignoffChecklist.Status.BLOCKED).count()
        if blocked:
            self.stdout.write(self.style.WARNING(f"Blocked sign-off checklists: {blocked}"))
        elif RemediationPlan.objects.filter(fund=fund).exists():
            self.stdout.write(self.style.SUCCESS("Remediation records exist and no blocked sign-off checklists are open."))
        else:
            self.stdout.write(self.style.WARNING("No remediation demo records found."))
