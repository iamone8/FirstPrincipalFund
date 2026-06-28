from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import (
    StagingBackupRestoreDrill,
    StagingDeploymentApproval,
    StagingDeploymentRehearsal,
    StagingRemoteEnvironmentCheck,
    StagingServerProfile,
    StagingSmokeTestRun,
)
from fund.staging_activation import (
    approve_staging_deployment_with_conditions,
    create_staging_backup_restore_drill,
    create_staging_deployment_approval,
    create_staging_deployment_rehearsal,
    create_staging_remote_environment_check,
    create_staging_server_profile,
    create_staging_smoke_test_run,
    generate_staging_deployment_evidence_archive,
    run_staging_backup_restore_drill,
    run_staging_deployment_rehearsal,
    run_staging_remote_environment_check,
    run_staging_smoke_tests,
    seed_staging_rehearsal_steps,
    submit_staging_deployment_approval,
)


class Command(BaseCommand):
    help = "Seed Milestone 30 staging activation demo data."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--generate-archive", action="store_true")
        parser.add_argument("--approve-conditional", action="store_true")

    def handle(self, *args, **options):
        call_command("seed_milestone29_demo", actor_email=options["actor_email"], verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")

        profile = StagingServerProfile.objects.filter(name="Milestone 30 Local VPS Rehearsal").first()
        if profile is None:
            profile = create_staging_server_profile(
                actor,
                {
                    "name": "Milestone 30 Local VPS Rehearsal",
                    "environment_type": StagingServerProfile.EnvironmentType.LOCAL_REHEARSAL,
                    "status": StagingServerProfile.Status.READY_FOR_REHEARSAL,
                    "staging_domain_placeholder": "staging.example.invalid",
                    "server_host_redacted": "staging-host-placeholder",
                    "ssh_user_redacted": "deploy",
                    "github_repo_url_redacted": "https://github.com/example/first-principal-fund.git",
                    "branch_name": "main",
                    "database_mode": StagingServerProfile.DatabaseMode.LOCAL_REHEARSAL,
                    "backup_mode": StagingServerProfile.BackupMode.LOCAL_VOLUME,
                    "smtp_mode": StagingServerProfile.SmtpMode.SANDBOX,
                    "notes": "Seeded by seed_milestone30_demo.",
                },
            )

        rehearsal = StagingDeploymentRehearsal.objects.filter(title="Milestone 30 Local Staging Activation Rehearsal").first()
        if rehearsal is None:
            rehearsal = create_staging_deployment_rehearsal(
                actor,
                profile,
                {"title": "Milestone 30 Local Staging Activation Rehearsal", "mode": StagingDeploymentRehearsal.Mode.LOCAL_REHEARSAL},
            )
            seed_staging_rehearsal_steps(rehearsal, actor=actor)
        rehearsal = run_staging_deployment_rehearsal(rehearsal, actor=actor)

        remote_check = StagingRemoteEnvironmentCheck.objects.filter(rehearsal=rehearsal).first()
        if remote_check is None:
            remote_check = create_staging_remote_environment_check(actor, profile, {"rehearsal": rehearsal, "check_mode": StagingRemoteEnvironmentCheck.CheckMode.PLAN_ONLY})
        run_staging_remote_environment_check(remote_check, actor=actor)

        smoke = StagingSmokeTestRun.objects.filter(rehearsal=rehearsal).first()
        if smoke is None:
            smoke = create_staging_smoke_test_run(actor, rehearsal, {"base_url": "http://localhost:8000", "run_mode": StagingSmokeTestRun.RunMode.LOCAL})
        run_staging_smoke_tests(smoke, actor=actor)

        drill = StagingBackupRestoreDrill.objects.filter(rehearsal=rehearsal).first()
        if drill is None:
            drill = create_staging_backup_restore_drill(
                actor,
                rehearsal,
                {"backup_source": "latest-local-demo-backup", "restore_target": "disposable-local-restore-target", "drill_mode": StagingBackupRestoreDrill.DrillMode.PLAN_ONLY},
            )
        run_staging_backup_restore_drill(drill, actor=actor)

        approval = StagingDeploymentApproval.objects.filter(title="Milestone 30 Staging Activation Approval").first()
        if approval is None:
            approval = create_staging_deployment_approval(actor, rehearsal, {"title": "Milestone 30 Staging Activation Approval"})
        if approval.status == StagingDeploymentApproval.Status.DRAFT:
            submit_staging_deployment_approval(approval, actor)
        if options["approve_conditional"] and approval.status == StagingDeploymentApproval.Status.SUBMITTED:
            approve_staging_deployment_with_conditions(approval, actor, "Local rehearsal only. No production deployment and no external users.")

        if options["generate_archive"]:
            rehearsal = generate_staging_deployment_evidence_archive(rehearsal, actor=actor)

        self.stdout.write(
            f"Milestone 30 demo seeded. profile={profile.profile_reference}; rehearsal={rehearsal.rehearsal_reference}; "
            f"remote={remote_check.check_reference}; smoke={smoke.smoke_reference}; drill={drill.drill_reference}; "
            f"approval={approval.approval_reference}; archive={'yes' if rehearsal.evidence_archive else 'no'}."
        )
