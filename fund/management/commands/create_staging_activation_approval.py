import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import StagingDeploymentApproval, StagingDeploymentRehearsal, StagingServerProfile
from fund.staging_activation import (
    approve_staging_deployment,
    approve_staging_deployment_with_conditions,
    create_staging_deployment_approval,
    create_staging_deployment_rehearsal,
    create_staging_server_profile,
    seed_staging_rehearsal_steps,
    submit_staging_deployment_approval,
)


class Command(BaseCommand):
    help = "Create and optionally submit/approve an internal staging activation go/no-go record."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--title", default="Staging Activation Go/No-Go")
        parser.add_argument("--submit", action="store_true")
        parser.add_argument("--approve", action="store_true")
        parser.add_argument("--conditional", action="store_true")
        parser.add_argument("--conditions", default="Local staging activation only. No production deployment and no external users.")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")
        profile = StagingServerProfile.objects.first() or create_staging_server_profile(actor, {"name": "Local VPS Rehearsal", "environment_type": StagingServerProfile.EnvironmentType.LOCAL_REHEARSAL})
        rehearsal = StagingDeploymentRehearsal.objects.first()
        if rehearsal is None:
            rehearsal = create_staging_deployment_rehearsal(actor, profile, {"title": "Approval Rehearsal"})
            seed_staging_rehearsal_steps(rehearsal, actor=actor)
        approval = create_staging_deployment_approval(actor, rehearsal, {"title": options["title"], "conditions": options["conditions"] if options["conditional"] else ""})
        if options["submit"] or options["approve"] or options["conditional"]:
            approval = submit_staging_deployment_approval(approval, actor)
        if options["approve"]:
            approval = approve_staging_deployment(approval, actor, reason="Approved by command.")
        elif options["conditional"]:
            approval = approve_staging_deployment_with_conditions(approval, actor, options["conditions"])
        payload = {"reference": approval.approval_reference, "status": approval.status, "critical": approval.open_critical_count, "external_users_allowed": approval.external_users_allowed}
        self.stdout.write(json.dumps(payload, indent=2, default=str) if options["format"] == "json" else f"{approval.approval_reference}: {approval.get_status_display()} critical={approval.open_critical_count}")
