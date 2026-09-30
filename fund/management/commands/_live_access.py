import json

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management.base import BaseCommand, CommandError

from fund import live_access as live
from fund.local_access_windows import require_local_access_window_view
from fund.management.commands._operations import get_actor
from fund.models import BackupRecord, CloudflareAccessEvidence, LiveAccessVerificationRun, LocalAccessWindow, LocalHostingProfile


class LiveCommand(BaseCommand):
    operation = "status"

    def add_arguments(self, parser):
        parser.add_argument("--actor-email", default=live.FOUNDER_EMAIL)
        parser.add_argument("--format", choices=["text", "json"], default="text")
        if self.operation in {"status", "preflight", "create_verification", "shutdown", "backup"}:
            parser.add_argument("--window", required=self.operation != "status")
        if self.operation == "create_window":
            parser.add_argument("--profile")
        if self.operation == "create_verification":
            parser.add_argument("--access-evidence")
        if self.operation == "preflight":
            parser.add_argument("--fail-on-error", action="store_true")
        if self.operation in {"record", "complete", "signoff"}:
            parser.add_argument("--run", required=True)
        if self.operation in {"record", "signoff", "complete"}:
            parser.add_argument("--confirmed-by-operator", action="store_true")
        if self.operation == "complete":
            parser.add_argument("--failed-check", choices=[code for code, item in live.CHECKS.items() if item[0] == "live"],
                                help="Append an operator-observed failure after closure and complete as failed; never marks unreached checks passed.")
        if self.operation == "record":
            parser.add_argument("--check", choices=list(live.CHECKS), required=True)
            parser.add_argument("--result", choices=["passed", "failed"], required=True)
        if self.operation == "backup":
            parser.add_argument("--backup", required=True)
            parser.add_argument("--phase", choices=["pre_window", "post_window"], required=True)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if not actor or not actor.is_active:
            raise CommandError("Active operator account not found.")
        try:
            require_local_access_window_view(actor)
            window = None
            if options.get("window"):
                window = LocalAccessWindow.objects.filter(window_reference=options["window"], founder_pilot=True).first()
                if not window:
                    raise CommandError("Founder pilot window not found.")
            run = None
            if options.get("run"):
                run = LiveAccessVerificationRun.objects.filter(reference=options["run"]).first()
                if not run:
                    raise CommandError("Verification run not found.")
            if self.operation == "status":
                window = window or LocalAccessWindow.objects.filter(founder_pilot=True).first()
                run = LiveAccessVerificationRun.objects.filter(window=window).first() if window else None
                payload = {"window": window.window_reference if window else None,
                    "window_status": window.status if window else None,
                    "verification": run.reference if run else None, "verification_status": run.status if run else "not_started",
                    "recorded_checks": dict(run.checks.values_list("code", "passed")) if run else {},
                    "required_checks": list(live.CHECKS), "tunnel_started_by_app": False,
                    "pilot_signed_off": bool(run and hasattr(run, "signoff"))}
            elif self.operation == "create_window":
                profile = None
                if options.get("profile"):
                    profile = LocalHostingProfile.objects.filter(profile_reference=options["profile"]).first()
                    if not profile:
                        raise CommandError("Hosting profile not found.")
                window = live.create_founder_pilot_window(actor, profile)
                payload = {"window": window.window_reference, "status": window.status, "approved_or_opened_by_command": False}
            elif self.operation == "preflight":
                preflight = live.run_live_access_preflight(window, actor)
                payload = {"reference": preflight.run_reference, **preflight.checks_json["live_pilot"]}
            elif self.operation == "shutdown":
                window = live.begin_pilot_shutdown(window, actor)
                payload = {"window": window.window_reference, "status": window.status, "tunnel_stopped_by_app": False}
            elif self.operation == "backup":
                record = BackupRecord.objects.filter(backup_reference=options["backup"]).first()
                if not record:
                    raise CommandError("Backup record not found.")
                evidence = live.record_pilot_backup(window, actor, record, options["phase"])
                payload = {"reference": evidence.evidence_reference, "phase": evidence.phase}
            elif self.operation == "create_verification":
                if options.get("access_evidence"):
                    evidence = CloudflareAccessEvidence.objects.filter(evidence_reference=options["access_evidence"]).first()
                    if not evidence:
                        raise CommandError("Access evidence not found.")
                    live.attach_pilot_access_evidence(window, actor, evidence)
                run = live.create_live_access_verification(window, actor)
                payload = {"reference": run.reference, "status": run.status}
            elif self.operation == "record":
                check = live.record_live_access_check(run, actor, options["check"], options["result"] == "passed", options["confirmed_by_operator"])
                payload = {"check": check.code, "passed": check.passed, "recorded_at": check.recorded_at}
            elif self.operation == "complete":
                run = live.complete_live_access_verification(run, actor, failed_check=options["failed_check"],
                                                           confirmed_by_operator=options["confirmed_by_operator"])
                payload = {"reference": run.reference, "status": run.status}
            else:
                signoff = live.create_founder_pilot_signoff(run, actor, options["confirmed_by_operator"])
                payload = {"reference": signoff.reference, "signed_at": signoff.signed_at}
            self.stdout.write(json.dumps(payload, indent=2, default=str))
            if self.operation == "preflight" and options["fail_on_error"] and payload["status"] != "passed":
                raise CommandError("Founder pilot preflight blocked; no risk bypass is permitted.")
        except (ValidationError, PermissionDenied) as exc:
            raise CommandError("; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)) from exc
