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
    help = "Generate a protected staging activation evidence archive."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")
        profile = StagingServerProfile.objects.first() or create_staging_server_profile(actor, {"name": "Local VPS Rehearsal", "environment_type": StagingServerProfile.EnvironmentType.LOCAL_REHEARSAL})
        rehearsal = StagingDeploymentRehearsal.objects.first()
        if rehearsal is None:
            rehearsal = create_staging_deployment_rehearsal(actor, profile, {"title": "Archive Generation Rehearsal"})
            seed_staging_rehearsal_steps(rehearsal, actor=actor)
            run_staging_deployment_rehearsal(rehearsal, actor=actor)
        generate_staging_deployment_evidence_archive(rehearsal, actor=actor)
        payload = {"reference": rehearsal.rehearsal_reference, "filename": rehearsal.evidence_archive_filename, "checksum": rehearsal.evidence_archive_checksum_sha256, "size": rehearsal.evidence_archive_size_bytes}
        self.stdout.write(json.dumps(payload, indent=2, default=str) if options["format"] == "json" else f"{rehearsal.evidence_archive_filename}: {rehearsal.evidence_archive_checksum_sha256}")
