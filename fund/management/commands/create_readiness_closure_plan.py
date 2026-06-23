import json

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from fund.readiness_closure import create_blocker_closure_plan, seed_blocker_closure_items


def _actor(email=None):
    qs = get_user_model().objects.filter(is_active=True, profile__role__name="Founder Admin")
    return get_user_model().objects.filter(email=email).first() if email else qs.order_by("id").first()


class Command(BaseCommand):
    help = "Create a Milestone 29 readiness closure plan."

    def add_arguments(self, parser):
        parser.add_argument("--title", default="Milestone 29 Critical Readiness Blocker Closure Plan")
        parser.add_argument("--seed-items", action="store_true")
        parser.add_argument("--actor-email", default="")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        actor = _actor(options["actor_email"])
        plan = create_blocker_closure_plan(actor, title=options["title"])
        items = seed_blocker_closure_items(plan, actor=actor) if options["seed_items"] else []
        payload = {
            "plan_reference": plan.plan_reference,
            "status": plan.status,
            "open_critical_at_start": plan.open_critical_at_start,
            "open_high_at_start": plan.open_high_at_start,
            "items_seeded": len(items),
        }
        if options["format"] == "json":
            self.stdout.write(json.dumps(payload, indent=2, default=str))
        else:
            self.stdout.write(f"{plan.plan_reference}: {plan.get_status_display()} ({len(items)} item(s) seeded)")
