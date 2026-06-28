import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import StagingServerProfile
from fund.staging_activation import create_staging_server_profile


class Command(BaseCommand):
    help = "Create a redacted staging server profile."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--name", default="Local VPS Rehearsal")
        parser.add_argument("--environment-type", choices=[choice[0] for choice in StagingServerProfile.EnvironmentType.choices], default=StagingServerProfile.EnvironmentType.LOCAL_REHEARSAL)
        parser.add_argument("--domain", default="staging.example.invalid")
        parser.add_argument("--host", default="staging-host-placeholder")
        parser.add_argument("--repo", default="https://github.com/example/first-principal-fund.git")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")
        profile = create_staging_server_profile(
            actor,
            {
                "name": options["name"],
                "environment_type": options["environment_type"],
                "status": StagingServerProfile.Status.READY_FOR_REHEARSAL,
                "staging_domain_placeholder": options["domain"],
                "server_host_redacted": options["host"],
                "github_repo_url_redacted": options["repo"],
                "branch_name": "main",
                "notes": "Created by create_staging_server_profile command.",
            },
        )
        payload = {"reference": profile.profile_reference, "name": profile.name, "status": profile.status, "external_users_allowed": profile.external_users_allowed}
        self.stdout.write(json.dumps(payload, indent=2) if options["format"] == "json" else f"{profile.profile_reference}: {profile.get_status_display()}")
