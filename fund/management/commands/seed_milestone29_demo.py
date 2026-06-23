from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.models import ReadinessBlockerClosurePlan, ReadinessGoNoGoApproval
from fund.readiness_closure import (
    create_blocker_closure_plan,
    create_readiness_go_no_go_approval,
    generate_blocker_closure_evidence_archive,
    seed_blocker_closure_items,
)
from fund.staging_readiness import scan_staging_readiness_blockers


def _actor(email=None):
    qs = get_user_model().objects.filter(is_active=True, profile__role__name="Founder Admin")
    return get_user_model().objects.filter(email=email).first() if email else qs.order_by("id").first()


class Command(BaseCommand):
    help = "Seed Milestone 29 readiness closure demo data."

    def add_arguments(self, parser):
        parser.add_argument("--actor-email", default="")
        parser.add_argument("--generate-archive", action="store_true")

    def handle(self, *args, **options):
        call_command("seed_milestone28_demo", actor_email=options["actor_email"], generate_archive=True, verbosity=0)
        actor = _actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found. Run seed_demo first or pass --actor-email for an active Founder Admin.")
        scan_staging_readiness_blockers(actor=actor)
        plan = ReadinessBlockerClosurePlan.objects.filter(title="Milestone 29 Demo Closure Plan").first()
        created = False
        if plan is None:
            plan = create_blocker_closure_plan(actor, title="Milestone 29 Demo Closure Plan")
            created = True
        items = seed_blocker_closure_items(plan, actor=actor)
        approval = ReadinessGoNoGoApproval.objects.filter(title="Milestone 29 Demo Readiness Go/No-Go").first()
        if approval is None:
            approval = create_readiness_go_no_go_approval(actor, data={"title": "Milestone 29 Demo Readiness Go/No-Go"})
        if options["generate_archive"]:
            plan = generate_blocker_closure_evidence_archive(plan, actor=actor)
        self.stdout.write(
            f"Milestone 29 demo seeded. Plan={plan.plan_reference}; created={created}; items={len(items)}; go_no_go={approval.approval_reference}; archive={'yes' if plan.evidence_archive else 'no'}."
        )
