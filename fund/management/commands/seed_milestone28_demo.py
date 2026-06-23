from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import StagingReadinessBlocker, StagingReadinessPack
from fund.staging_readiness import (
    check_large_static_asset_decision,
    create_or_update_readiness_blocker,
    create_source_handoff_snapshot,
    create_staging_readiness_pack,
    generate_staging_readiness_pack,
    scan_staging_readiness_blockers,
)


class Command(BaseCommand):
    help = "Seed Milestone 28 staging readiness demo records."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--generate-archive", action="store_true")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        try:
            call_command("seed_milestone27_demo", actor_email=options["actor_email"], verbosity=0)
        except Exception:
            pass
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user not found.")
        snapshot = create_source_handoff_snapshot(actor=actor, notes="Seeded by seed_milestone28_demo.")
        scan = scan_staging_readiness_blockers(actor=actor)
        demo_blocker, blocker_created = create_or_update_readiness_blocker(
            blocker_reference="FPF-READY-DEMO-BLOCKER",
            source=StagingReadinessBlocker.Source.OTHER,
            title="Demo readiness blocker for local review",
            description="Seeded blocker used to test the resolve, accept-risk, and defer workflow.",
            severity=StagingReadinessBlocker.Severity.WARNING,
            remediation_plan="Review the demo blocker and resolve it through the Staging Readiness Center.",
            actor=actor,
            notes="Seeded by seed_milestone28_demo.",
        )
        check_large_static_asset_decision(actor=actor, decision="keep_in_git", reason="Demo decision: keep login background video in Git for now and revisit compression/LFS before real staging.")
        pack = StagingReadinessPack.objects.filter(title="Milestone 28 Demo Staging Readiness Pack").first()
        if pack is None:
            pack = create_staging_readiness_pack(actor, title="Milestone 28 Demo Staging Readiness Pack", notes="Seeded by seed_milestone28_demo.")
        pack = generate_staging_readiness_pack(pack, actor=actor, generate_archive=options["generate_archive"])
        self.stdout.write(
            self.style.SUCCESS(
                f"Milestone 28 demo seeded. Snapshot={snapshot.snapshot_reference}; demo_blocker_created={blocker_created}; open_critical={scan['open_critical_count']}; pack={pack.pack_reference}; archive={'yes' if pack.evidence_archive else 'no'}."
            )
        )
