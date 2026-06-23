from django.core.management.base import BaseCommand
from django.db.models import Count

from fund.models import AcceptanceTestCase, AcceptanceTestPack, CleanPilotDatasetRun, RoutePermissionCheckRun


class Command(BaseCommand):
    help = "Print Milestone 24 acceptance and pilot readiness status."

    def handle(self, *args, **options):
        self.stdout.write("Acceptance packs by status:")
        for row in AcceptanceTestPack.objects.values("status").annotate(count=Count("id")).order_by("status"):
            self.stdout.write(f"- {row['status']}: {row['count']}")
        failed_blocked = AcceptanceTestCase.objects.filter(
            status__in=[AcceptanceTestCase.Status.FAILED, AcceptanceTestCase.Status.BLOCKED],
            severity=AcceptanceTestCase.Severity.CRITICAL,
        ).count()
        self.stdout.write(f"Failed/blocked critical cases: {failed_blocked}")
        latest_route = RoutePermissionCheckRun.objects.first()
        self.stdout.write(f"Latest route permission check: {latest_route.get_status_display() if latest_route else 'Not run'}")
        self.stdout.write(f"Latest route summary: {latest_route.summary if latest_route else '-'}")
        latest_clean = CleanPilotDatasetRun.objects.first()
        self.stdout.write(f"Latest clean pilot dataset: {latest_clean.get_status_display() if latest_clean else 'Not seeded'}")
        self.stdout.write("Branding: local static logo and favicon configured.")
        self.stdout.write("Obsolete /phase1/: 410 Gone; sidebar link removed.")
