import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import StagingDeploymentRehearsal, StagingServerProfile
from fund.staging_activation import (
    create_staging_deployment_rehearsal,
    create_staging_server_profile,
    generate_staging_deployment_evidence_archive,
    run_staging_deployment_rehearsal,
    seed_staging_rehearsal_steps,
)


class Command(BaseCommand):
    help = "Create and run a staging activation rehearsal without deploying production."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--profile", default="Local VPS Rehearsal")
        parser.add_argument("--title", default="Local Staging Activation Rehearsal")
        parser.add_argument("--mode", choices=[choice[0] for choice in StagingDeploymentRehearsal.Mode.choices], default=StagingDeploymentRehearsal.Mode.PLAN_ONLY)
        parser.add_argument("--execute-remote", action="store_true")
        parser.add_argument("--generate-archive", action="store_true")
        parser.add_argument("--fail-on-critical", action="store_true")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")
        profile = StagingServerProfile.objects.filter(name=options["profile"]).first()
        if profile is None:
            profile = create_staging_server_profile(actor, {"name": options["profile"], "environment_type": StagingServerProfile.EnvironmentType.LOCAL_REHEARSAL, "status": StagingServerProfile.Status.READY_FOR_REHEARSAL})
        rehearsal = create_staging_deployment_rehearsal(
            actor,
            profile,
            {"title": options["title"], "mode": options["mode"], "execute_remote": options["execute_remote"]},
        )
        seed_staging_rehearsal_steps(rehearsal, actor=actor)
        run_staging_deployment_rehearsal(rehearsal, actor=actor)
        if options["generate_archive"]:
            generate_staging_deployment_evidence_archive(rehearsal, actor=actor)
        payload = {"reference": rehearsal.rehearsal_reference, "status": rehearsal.status, "failed_critical": rehearsal.steps_failed_critical, "archive": rehearsal.evidence_archive_filename}
        self.stdout.write(json.dumps(payload, indent=2, default=str) if options["format"] == "json" else f"{rehearsal.rehearsal_reference}: {rehearsal.get_status_display()} critical_failed={rehearsal.steps_failed_critical}")
        if options["fail_on_critical"] and rehearsal.steps_failed_critical:
            raise CommandError(f"Staging activation rehearsal has {rehearsal.steps_failed_critical} critical failed step(s).")
