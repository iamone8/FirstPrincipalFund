from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import StagingDeploymentDryRun
from fund.staging_deployment import generate_staging_evidence_archive


class Command(BaseCommand):
    help = "Generate a protected staging evidence archive for a dry run."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--dry-run", default="", help="Dry-run reference, for example FPF-STAGE-RUN-...")
        parser.add_argument("--latest", action="store_true", help="Use the latest staging dry run.")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user not found.")
        if options["latest"]:
            dry_run = StagingDeploymentDryRun.objects.order_by("-created_at").first()
            if dry_run is None:
                raise CommandError("No staging dry run exists.")
        else:
            if not options["dry_run"]:
                raise CommandError("Provide --dry-run FPF-STAGE-RUN-... or use --latest.")
            try:
                dry_run = StagingDeploymentDryRun.objects.get(dry_run_reference=options["dry_run"])
            except StagingDeploymentDryRun.DoesNotExist as exc:
                raise CommandError("Dry run not found.") from exc
        artifact = generate_staging_evidence_archive(dry_run, actor=actor)
        self.stdout.write(self.style.SUCCESS(f"Generated {artifact.artifact_reference}: {artifact.filename}"))
