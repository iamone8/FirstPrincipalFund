import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import StagingBackupRestoreDrill, StagingDeploymentRehearsal, StagingServerProfile
from fund.staging_activation import (
    create_staging_backup_restore_drill,
    create_staging_deployment_rehearsal,
    create_staging_server_profile,
    run_staging_backup_restore_drill,
    seed_staging_rehearsal_steps,
)


class Command(BaseCommand):
    help = "Create and run a non-destructive staging backup/restore drill record."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--backup-source", default="latest-local-backup-placeholder")
        parser.add_argument("--restore-target", default="disposable-local-restore-target")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")
        profile = StagingServerProfile.objects.first() or create_staging_server_profile(actor, {"name": "Local VPS Rehearsal", "environment_type": StagingServerProfile.EnvironmentType.LOCAL_REHEARSAL})
        rehearsal = StagingDeploymentRehearsal.objects.filter(staging_server_profile=profile).first()
        if rehearsal is None:
            rehearsal = create_staging_deployment_rehearsal(actor, profile, {"title": "Backup Restore Drill Rehearsal"})
            seed_staging_rehearsal_steps(rehearsal, actor=actor)
        drill = create_staging_backup_restore_drill(
            actor,
            rehearsal,
            {"backup_source": options["backup_source"], "restore_target": options["restore_target"], "drill_mode": StagingBackupRestoreDrill.DrillMode.PLAN_ONLY},
        )
        drill = run_staging_backup_restore_drill(drill, actor=actor)
        payload = {"reference": drill.drill_reference, "status": drill.status, "destructive": drill.destructive_restore_used, "summary": drill.overall_summary}
        self.stdout.write(json.dumps(payload, indent=2, default=str) if options["format"] == "json" else f"{drill.drill_reference}: {drill.get_status_display()} destructive={drill.destructive_restore_used}")
