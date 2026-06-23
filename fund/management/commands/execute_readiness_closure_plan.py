import json

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from fund.models import ReadinessBlockerClosurePlan
from fund.readiness_closure import execute_readiness_closure_plan


def _actor(email=None):
    qs = get_user_model().objects.filter(is_active=True, profile__role__name="Founder Admin")
    return get_user_model().objects.filter(email=email).first() if email else qs.order_by("id").first()


class Command(BaseCommand):
    help = "Execute a readiness closure plan without deploying anything."

    def add_arguments(self, parser):
        parser.add_argument("--plan", required=True)
        parser.add_argument("--auto-accept-local-only", action="store_true")
        parser.add_argument("--fail-on-unresolved-critical", action="store_true")
        parser.add_argument("--actor-email", default="")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        actor = _actor(options["actor_email"])
        plan = ReadinessBlockerClosurePlan.objects.filter(plan_reference=options["plan"]).first()
        if plan is None:
            raise CommandError(f"Closure plan not found: {options['plan']}")
        result = execute_readiness_closure_plan(
            plan,
            actor,
            auto_accept_local_only=options["auto_accept_local_only"],
            fail_on_unresolved_critical=options["fail_on_unresolved_critical"],
        )
        payload = {
            "plan_reference": result["plan"].plan_reference,
            "executed": result["executed"],
            "skipped": result["skipped"],
            "gate": result["gate"],
        }
        if options["format"] == "json":
            self.stdout.write(json.dumps(payload, indent=2, default=str))
        else:
            self.stdout.write(f"{plan.plan_reference}: executed {len(result['executed'])}, skipped {len(result['skipped'])}, gate={result['gate']['status']}")
