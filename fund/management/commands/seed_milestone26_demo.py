from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from fund.deployment_hardening import create_or_update_preflight_item
from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund, ProductionHardeningDecision, ProductionPreflightCheck, ProductionPreflightItem


class Command(BaseCommand):
    help = "Seed Milestone 26 production hardening demo records."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user not found.")
        fund = Fund.objects.filter(name="First Principal Fund").first()
        check, created = ProductionPreflightCheck.objects.update_or_create(
            check_reference="FPF-PREFLIGHT-M26-DEMO",
            defaults={
                "fund": fund,
                "environment_name": ProductionPreflightCheck.EnvironmentName.STAGING,
                "status": ProductionPreflightCheck.Status.PASSED_WITH_WARNINGS,
                "started_by": actor,
                "started_at": timezone.now(),
                "completed_at": timezone.now(),
                "overall_summary": "Demo production hardening preflight with passed, warning, and failed example items.",
                "warning_summary": "Admin URL remains default.",
                "failure_summary": "SMTP password missing in demo environment.",
                "notes": "Seeded by seed_milestone26_demo.",
            },
        )
        items = [
            ("PREFLIGHT-DEMO-HEALTH", "healthcheck_status", ProductionPreflightItem.Category.HEALTHCHECK, "Healthcheck endpoint", ProductionPreflightItem.Status.PASSED, ProductionPreflightItem.Severity.HIGH, "Health endpoint returns safe JSON."),
            ("PREFLIGHT-DEMO-ADMIN", "admin_hardening_status", ProductionPreflightItem.Category.ADMIN, "Admin URL default warning", ProductionPreflightItem.Status.WARNING, ProductionPreflightItem.Severity.WARNING, "Default admin URL should be changed before production."),
            ("PREFLIGHT-DEMO-SMTP", "email_status", ProductionPreflightItem.Category.EMAIL, "SMTP password missing", ProductionPreflightItem.Status.FAILED, ProductionPreflightItem.Severity.CRITICAL, "EMAIL_HOST_PASSWORD is not configured in this demo."),
        ]
        created_items = 0
        for reference, component, category, title, status, severity, actual in items:
            _, was_created = create_or_update_preflight_item(
                check,
                {
                    "item_reference": reference,
                    "component_status_field": component,
                    "category": category,
                    "title": title,
                    "status": status,
                    "severity": severity,
                    "expected_result": "Production hardening demo evidence.",
                    "actual_result": actual,
                    "remediation_hint": "Configure production env vars before staging deployment.",
                },
            )
            created_items += int(was_created)
        ProductionHardeningDecision.objects.get_or_create(
            preflight_check=check,
            decision_type=ProductionHardeningDecision.DecisionType.NOTE_ADDED,
            notes="Milestone 26 demo preflight seeded.",
            defaults={"actor": actor, "new_status": check.status},
        )
        self.stdout.write(self.style.SUCCESS(f"Milestone 26 demo seeded. Preflight: {check.check_reference}. Created items: {created_items}. Created check: {created}"))
