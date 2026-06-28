import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import StagingDeploymentRehearsal, StagingServerProfile, StagingSmokeTestRun
from fund.staging_activation import (
    create_staging_deployment_rehearsal,
    create_staging_server_profile,
    create_staging_smoke_test_run,
    run_staging_smoke_tests,
    seed_staging_rehearsal_steps,
)


class Command(BaseCommand):
    help = "Create and run staging smoke tests against a local or staging base URL."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--base-url", default="http://localhost:8000")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")
        profile = StagingServerProfile.objects.first() or create_staging_server_profile(actor, {"name": "Local VPS Rehearsal", "environment_type": StagingServerProfile.EnvironmentType.LOCAL_REHEARSAL})
        rehearsal = StagingDeploymentRehearsal.objects.filter(staging_server_profile=profile).first()
        if rehearsal is None:
            rehearsal = create_staging_deployment_rehearsal(actor, profile, {"title": "Smoke Test Rehearsal"})
            seed_staging_rehearsal_steps(rehearsal, actor=actor)
        smoke = create_staging_smoke_test_run(actor, rehearsal, {"base_url": options["base_url"], "run_mode": StagingSmokeTestRun.RunMode.LOCAL})
        smoke = run_staging_smoke_tests(smoke, actor=actor)
        payload = {"reference": smoke.smoke_reference, "status": smoke.status, "base_url": smoke.base_url, "health": smoke.health_url_status, "login": smoke.login_page_status, "summary": smoke.overall_summary}
        self.stdout.write(json.dumps(payload, indent=2, default=str) if options["format"] == "json" else f"{smoke.smoke_reference}: {smoke.get_status_display()} {smoke.overall_summary}")
