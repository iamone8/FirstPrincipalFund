import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.deployment_hardening import create_production_preflight_check, run_production_preflight_check
from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund, ProductionPreflightItem


class Command(BaseCommand):
    help = "Create and run production deployment hardening preflight checks."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--environment", choices=["local", "staging", "production", "custom"], default="staging")
        parser.add_argument("--fail-on-critical", action="store_true")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user not found. Run seed_demo first or pass --actor-email.")
        fund = Fund.objects.filter(name="First Principal Fund").first()
        check = create_production_preflight_check(actor, environment_name=options["environment"], fund=fund)
        check = run_production_preflight_check(check, actor=actor)
        critical_failed = check.items.filter(status=ProductionPreflightItem.Status.FAILED, severity=ProductionPreflightItem.Severity.CRITICAL).count()
        if options["format"] == "json":
            self.stdout.write(json.dumps({"reference": check.check_reference, "status": check.status, "critical_failed": critical_failed, "summary": check.overall_summary}, indent=2, default=str))
        else:
            self.stdout.write(f"{check.check_reference}: {check.get_status_display()}")
            self.stdout.write(check.overall_summary)
        if options["fail_on_critical"] and critical_failed:
            raise CommandError(f"Production preflight has {critical_failed} critical failed item(s).")
