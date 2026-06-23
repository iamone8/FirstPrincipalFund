import json

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from fund.models import ReadinessGoNoGoApproval
from fund.readiness_closure import (
    approve_readiness_go_no_go_with_conditions,
    create_readiness_go_no_go_approval,
    submit_readiness_go_no_go_approval,
)


def _actor(email=None):
    qs = get_user_model().objects.filter(is_active=True, profile__role__name="Founder Admin")
    return get_user_model().objects.filter(email=email).first() if email else qs.order_by("id").first()


class Command(BaseCommand):
    help = "Create and optionally conditionally approve an internal staging readiness go/no-go."

    def add_arguments(self, parser):
        parser.add_argument("--scope", choices=[choice[0] for choice in ReadinessGoNoGoApproval.ApprovalScope.choices], default=ReadinessGoNoGoApproval.ApprovalScope.STAGING_READINESS_ONLY)
        parser.add_argument("--conditional", action="store_true")
        parser.add_argument("--conditions", default="Real VPS/cloud staging, SMTP sandbox credentials, DNS, SSL, and external-user validation must be completed later.")
        parser.add_argument("--actor-email", default="")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        actor = _actor(options["actor_email"])
        approval = create_readiness_go_no_go_approval(actor, data={"approval_scope": options["scope"], "conditions": options["conditions"]})
        approval = submit_readiness_go_no_go_approval(approval, actor)
        if options["conditional"] and approval.open_critical_count == 0:
            approval = approve_readiness_go_no_go_with_conditions(approval, actor, options["conditions"])
        payload = {
            "approval_reference": approval.approval_reference,
            "status": approval.status,
            "gate_status": approval.gate_status_at_submission,
            "open_critical": approval.open_critical_count,
            "accepted_risks": approval.accepted_risk_count,
        }
        if options["format"] == "json":
            self.stdout.write(json.dumps(payload, indent=2, default=str))
        else:
            self.stdout.write(f"{approval.approval_reference}: {approval.get_status_display()} gate={approval.get_gate_status_at_submission_display()} critical={approval.open_critical_count}")
