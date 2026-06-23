import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.text import slugify

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import StagingDeploymentStep, StagingEnvironmentProfile
from fund.staging_deployment import (
    create_staging_deployment_dry_run,
    generate_staging_evidence_archive,
    run_staging_deployment_dry_run,
)


class Command(BaseCommand):
    help = "Create and run a local staging deployment dry run."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--profile", default="Local Staging Dry Run")
        parser.add_argument("--title", default="")
        parser.add_argument("--fail-on-critical", action="store_true")
        parser.add_argument("--format", choices=["text", "json"], default="text")
        parser.add_argument("--generate-archive", action="store_true")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user not found.")
        existing_reference = StagingEnvironmentProfile.objects.filter(name=options["profile"]).values_list("profile_reference", flat=True).first()
        profile_reference = existing_reference or self._new_profile_reference(options["profile"])
        profile, _ = StagingEnvironmentProfile.objects.update_or_create(
            name=options["profile"],
            defaults={
                "profile_reference": profile_reference,
                "environment_type": StagingEnvironmentProfile.EnvironmentType.LOCAL_STAGING,
                "status": StagingEnvironmentProfile.Status.READY_FOR_VALIDATION,
                "domain_placeholder": "staging.example.com",
                "allowed_hosts_preview": "staging.example.com",
                "csrf_trusted_origins_preview": "https://staging.example.com",
                "database_url_redacted": "postgresql://fpf_user:***@db:5432/first_principal_fund_staging",
                "email_backend_summary": "SMTP sandbox placeholder",
                "smtp_config_status": StagingEnvironmentProfile.CheckStatus.PASSED,
                "protected_media_root_preview": "/app/media/protected",
                "backup_root_preview": "/app/backups",
                "static_root_preview": "/app/staticfiles",
                "media_root_preview": "/app/media",
                "created_by": actor,
                "notes": "Created or refreshed by staging_deployment_dry_run.",
            },
        )
        dry_run = create_staging_deployment_dry_run(actor, profile, {"title": options["title"] or f"Staging dry run for {profile.name}"})
        dry_run = run_staging_deployment_dry_run(dry_run, actor=actor)
        artifact = generate_staging_evidence_archive(dry_run, actor=actor) if options["generate_archive"] else None
        critical_failed = dry_run.steps.filter(status=StagingDeploymentStep.Status.FAILED, severity=StagingDeploymentStep.Severity.CRITICAL).count()
        payload = {
            "reference": dry_run.dry_run_reference,
            "status": dry_run.status,
            "critical_failed": critical_failed,
            "summary": dry_run.overall_summary,
            "artifact": artifact.artifact_reference if artifact else "",
        }
        if options["format"] == "json":
            self.stdout.write(json.dumps(payload, indent=2, default=str))
        else:
            self.stdout.write(f"{dry_run.dry_run_reference}: {dry_run.get_status_display()}")
            self.stdout.write(dry_run.overall_summary)
            if artifact:
                self.stdout.write(f"Evidence archive: {artifact.artifact_reference} ({artifact.filename})")
        if options["fail_on_critical"] and critical_failed:
            raise CommandError(f"Staging dry run has {critical_failed} critical failed step(s).")

    def _new_profile_reference(self, name):
        slug = slugify(name).upper().replace("-", "_")[:32] or "LOCAL"
        timestamp = timezone.now().strftime("%Y%m%d%H%M%S")
        return f"FPF-STAGE-PROFILE-{slug}-{timestamp}"
