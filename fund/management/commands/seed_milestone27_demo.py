from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import StagingDeploymentDryRun, StagingDeploymentStep, StagingEnvironmentProfile, StagingReleaseArtifact
from fund.staging_deployment import seed_staging_deployment_steps


class Command(BaseCommand):
    help = "Seed Milestone 27 staging deployment demo records."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user not found.")
        profile, profile_created = StagingEnvironmentProfile.objects.update_or_create(
            name="Local Staging Dry Run",
            defaults={
                "profile_reference": "FPF-STAGE-PROFILE-LOCAL",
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
                "notes": "Seeded by seed_milestone27_demo.",
            },
        )
        dry_run, dry_created = StagingDeploymentDryRun.objects.update_or_create(
            dry_run_reference="FPF-STAGE-RUN-M27-DEMO",
            defaults={
                "staging_profile": profile,
                "title": "Milestone 27 Demo Staging Dry Run",
                "status": StagingDeploymentDryRun.Status.PASSED_WITH_WARNINGS,
                "source_branch": "main",
                "source_commit": "local",
                "source_remote_redacted": "https://github.com/example/FirstPrincipalFund.git",
                "started_by": actor,
                "started_at": timezone.now(),
                "completed_at": timezone.now(),
                "git_source_status": StagingDeploymentDryRun.CheckStatus.PASSED,
                "environment_status": StagingDeploymentDryRun.CheckStatus.PASSED,
                "production_settings_status": StagingDeploymentDryRun.CheckStatus.PASSED,
                "docker_build_status": StagingDeploymentDryRun.CheckStatus.WARNING,
                "collectstatic_status": StagingDeploymentDryRun.CheckStatus.PASSED,
                "migration_plan_status": StagingDeploymentDryRun.CheckStatus.PASSED,
                "healthcheck_status": StagingDeploymentDryRun.CheckStatus.PASSED,
                "smtp_sandbox_status": StagingDeploymentDryRun.CheckStatus.PASSED,
                "protected_media_status": StagingDeploymentDryRun.CheckStatus.PASSED,
                "backup_restore_drill_status": StagingDeploymentDryRun.CheckStatus.PASSED,
                "reverse_proxy_status": StagingDeploymentDryRun.CheckStatus.WARNING,
                "production_preflight_status": StagingDeploymentDryRun.CheckStatus.WARNING,
                "simulation_status": StagingDeploymentDryRun.CheckStatus.WARNING,
                "overall_summary": "Demo staging dry run seeded with warning evidence for later rehearsal.",
                "warning_summary": "Docker build and proxy review are manual in local demo.",
                "notes": "Seeded by seed_milestone27_demo.",
            },
        )
        seed_staging_deployment_steps(dry_run, actor=actor)
        warning_refs = {"STAGE-DOCKER-BUILD-PLAN", "STAGE-REVERSE-PROXY", "STAGE-PRODUCTION-PREFLIGHT", "STAGE-PRODUCTION-SIMULATION"}
        for step in dry_run.steps.all():
            step.status = StagingDeploymentStep.Status.WARNING if step.step_reference in warning_refs else StagingDeploymentStep.Status.PASSED
            step.actual_result = "Seeded demo evidence."
            step.checked_by = actor
            step.checked_at = timezone.now()
            step.save(update_fields=["status", "actual_result", "checked_by", "checked_at", "updated_at"])
        artifact, artifact_created = StagingReleaseArtifact.objects.update_or_create(
            artifact_reference="FPF-STAGE-ART-M27-DEMO",
            defaults={
                "dry_run": dry_run,
                "title": "Milestone 27 Demo Staging Evidence Metadata",
                "artifact_type": StagingReleaseArtifact.ArtifactType.STAGING_EVIDENCE_ARCHIVE,
                "status": StagingReleaseArtifact.Status.DRAFT,
                "filename": "not-generated-demo-metadata-only.zip",
                "generated_by": actor,
                "manifest": {"demo": True, "note": "Generate a real protected ZIP with generate_staging_artifact."},
                "notes": "Demo metadata only; no file is attached.",
            },
        )
        dry_run.evidence_archive = artifact
        dry_run.save(update_fields=["evidence_archive", "updated_at"])
        self.stdout.write(
            self.style.SUCCESS(
                f"Milestone 27 demo seeded. Profile created={profile_created}; dry run created={dry_created}; artifact created={artifact_created}."
            )
        )
