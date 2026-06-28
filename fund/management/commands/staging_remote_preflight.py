import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import StagingDeploymentRehearsal, StagingRemoteEnvironmentCheck, StagingServerProfile
from fund.staging_activation import (
    create_staging_remote_environment_check,
    create_staging_server_profile,
    run_staging_remote_environment_check,
)


class Command(BaseCommand):
    help = "Run a staging remote preflight record. Remote execution is disabled unless --execute is passed."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--profile", default="Local VPS Rehearsal")
        parser.add_argument("--execute", action="store_true")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")
        profile = StagingServerProfile.objects.filter(name=options["profile"]).first()
        if profile is None:
            profile = create_staging_server_profile(actor, {"name": options["profile"], "environment_type": StagingServerProfile.EnvironmentType.LOCAL_REHEARSAL, "status": StagingServerProfile.Status.READY_FOR_REHEARSAL})
        rehearsal = StagingDeploymentRehearsal.objects.filter(staging_server_profile=profile).first()
        check = create_staging_remote_environment_check(actor, profile, {"rehearsal": rehearsal, "execute_remote": options["execute"], "check_mode": StagingRemoteEnvironmentCheck.CheckMode.MANUAL_REMOTE if options["execute"] else StagingRemoteEnvironmentCheck.CheckMode.PLAN_ONLY})
        check = run_staging_remote_environment_check(check, actor=actor, execute_remote=options["execute"])
        payload = {"reference": check.check_reference, "status": check.status, "connection": check.connection_status, "execute_remote": check.execute_remote, "summary": check.overall_summary}
        self.stdout.write(json.dumps(payload, indent=2, default=str) if options["format"] == "json" else f"{check.check_reference}: {check.get_status_display()} connection={check.get_connection_status_display()}")
