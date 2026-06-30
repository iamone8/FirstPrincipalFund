from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import (
    CloudflareAccessEvidence,
    LocalAccessWindow,
    LocalAccessWindowBackupEvidence,
    LocalAccessWindowNotification,
    LocalHostingProfile,
)
from fund.local_access_windows import (
    add_allowed_user,
    create_backup_evidence,
    create_cloudflare_access_evidence,
    create_local_access_window,
    create_local_hosting_profile,
    create_notification,
    generate_local_access_window_archive,
    run_local_access_window_preflight,
)


class Command(BaseCommand):
    help = "Seed Milestone 31 local access window demo data."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--generate-archive", action="store_true")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")

        profile = LocalHostingProfile.objects.filter(name="Milestone 31 Local Cloudflare Window").first()
        if profile is None:
            profile = create_local_hosting_profile(
                actor,
                {
                    "name": "Milestone 31 Local Cloudflare Window",
                    "hostname": "portal.firstprincipalfund.co.uk",
                    "local_service_url": "http://localhost:8000",
                    "tunnel_name": "fpf-local-access-window",
                    "access_application_name": "First Principal Fund Portal",
                    "notes": "Seeded demo profile. No Cloudflare tokens or tunnel credentials are stored.",
                },
            )

        evidence = CloudflareAccessEvidence.objects.filter(profile=profile, application_domain=profile.hostname).first()
        if evidence is None:
            evidence = create_cloudflare_access_evidence(
                actor,
                profile,
                {
                    "approved_user_count": 3,
                    "exact_email_allowlist_confirmed": True,
                    "wildcard_email_rule_confirmed_absent": True,
                    "otp_required_confirmed": True,
                    "evidence_notes": "Manual Cloudflare Access evidence summary only.",
                },
            )

        window = LocalAccessWindow.objects.filter(title="Milestone 31 Demo Local Access Window").first()
        if window is None:
            window = create_local_access_window(
                actor,
                profile,
                {
                    "title": "Milestone 31 Demo Local Access Window",
                    "cloudflare_access_evidence": evidence,
                    "notes": "Demo window for local controlled online access.",
                },
            )

        User = get_user_model()
        for email in [
            "founder.admin@firstprincipalfund.local",
            "founder.member1@firstprincipalfund.local",
            "founder.member2@firstprincipalfund.local",
        ]:
            user = User.objects.filter(email=email).first()
            if user and not window.allowed_users.filter(email=email).exists():
                add_allowed_user(actor, window, user=user, email=email)

        if not window.backup_evidence.filter(phase=LocalAccessWindowBackupEvidence.Phase.PRE_WINDOW).exists():
            create_backup_evidence(actor, window, LocalAccessWindowBackupEvidence.Phase.PRE_WINDOW, {"backup_file_reference": "demo-pre-window-backup-reference"})
        if not window.notifications.exists():
            create_notification(actor, window, LocalAccessWindowNotification.NotificationType.WINDOW_OPENING, {"status": LocalAccessWindowNotification.Status.READY})

        preflight = window.preflight_runs.first() or run_local_access_window_preflight(window, actor=actor)
        archive = None
        if options["generate_archive"]:
            archive = generate_local_access_window_archive(window, actor=actor)

        self.stdout.write(
            f"Milestone 31 demo seeded. profile={profile.profile_reference}; evidence={evidence.evidence_reference}; "
            f"window={window.window_reference}; preflight={preflight.run_reference}; archive={archive.archive_reference if archive else 'no'}."
        )
