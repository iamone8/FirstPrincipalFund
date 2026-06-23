from django.core.management.base import BaseCommand

from fund.models import OnboardingChecklist
from fund.services import refresh_onboarding_checklist


class Command(BaseCommand):
    help = "Refresh all onboarding checklist readiness flags."

    def handle(self, *args, **options):
        refreshed = 0
        for checklist in OnboardingChecklist.objects.all():
            refresh_onboarding_checklist(checklist, log_action=True)
            refreshed += 1
        self.stdout.write(self.style.SUCCESS(f"Refreshed {refreshed} onboarding checklist(s)."))
