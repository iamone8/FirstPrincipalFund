import json

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils.dateparse import parse_datetime

from fund import three_user_pilot as pilot
from fund.local_access_windows import require_local_access_window_view
from fund.management.commands._operations import get_actor
from fund.models import BackupRecord, CloudflareAccessEvidence, LocalHostingProfile, ThreeUserPilotRun


class ThreeUserCommand(BaseCommand):
    operation = "status"

    def add_arguments(self, parser):
        parser.add_argument("--actor-email", default=pilot.live.FOUNDER_EMAIL)
        if self.operation == "create":
            for designation in ("founder", "user-a", "user-b"):
                parser.add_argument("--" + designation, required=True)
            parser.add_argument("--profile")
            parser.add_argument("--start")
            parser.add_argument("--end")
        else:
            parser.add_argument("--run", required=self.operation != "status")
        if self.operation in {"access", "check", "complete", "signoff"}:
            parser.add_argument("--confirmed-by-operator", action="store_true")
        if self.operation == "access":
            parser.add_argument("--access-evidence", required=True)
            parser.add_argument("--no-bypass", action="store_true")
            parser.add_argument("--separate-credentials", action="store_true")
        if self.operation == "check":
            parser.add_argument("--scope", choices=["shared", *pilot.DESIGNATIONS], required=True)
            parser.add_argument("--check", required=True)
            parser.add_argument("--result", choices=["passed", "failed"], required=True)
        if self.operation == "complete":
            parser.add_argument("--failed-scope", choices=["shared", *pilot.DESIGNATIONS])
            parser.add_argument("--failed-check")
        if self.operation == "backup":
            parser.add_argument("--backup", required=True)
            parser.add_argument("--phase", choices=["pre_window", "post_window"], required=True)
        if self.operation == "preflight":
            parser.add_argument("--fail-on-error", action="store_true")

    def find(self, model, **filters):
        try:
            return model.objects.get(**filters)
        except (model.DoesNotExist, model.MultipleObjectsReturned) as exc:
            raise CommandError(f"A unique existing {model._meta.verbose_name} is required.") from exc

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if not actor or not actor.is_active:
            raise CommandError("Active operator account not found.")
        try:
            require_local_access_window_view(actor)
            run = self.find(ThreeUserPilotRun, reference=options["run"]) if options.get("run") else None
            if self.operation == "create":
                users = {scope: self.find(get_user_model(), email__iexact=options[scope].strip()) for scope in pilot.DESIGNATIONS}
                dates = {}
                for key, field in (("start", "planned_start_at"), ("end", "planned_end_at")):
                    if options.get(key):
                        dates[field] = parse_datetime(options[key])
                        if not dates[field]:
                            raise CommandError("Use ISO-8601 dates with timezone offsets.")
                profile = self.find(LocalHostingProfile, profile_reference=options["profile"]) if options.get("profile") else None
                run = pilot.create_three_user_pilot(actor, users, profile=profile, **dates)
                payload = {"run": run.reference, "window": run.window.window_reference, "status": run.window.status,
                           "approved_or_opened": False, "tunnel_started": False}
            elif self.operation == "status":
                run = run or ThreeUserPilotRun.objects.first()
                payload = {"run": run.reference if run else None, "window": run.window.window_reference if run else None,
                    "window_status": run.window.status if run else None, "verification_status": run.status if run else None,
                    "read_only": bool(run and run.read_only), "dashboard_v2_enabled": bool(pilot.settings.FEATURE_MINIMAL_DASHBOARD_V2),
                    "participants": list(run.participants.values("user_id", "designation", "role_at_creation", "inclusion_status")) if run else [],
                    "checks": [{"scope": scope, "code": code, "phase": phase, "result": pilot.check_results(run).get((scope, code), "pending") if run else "pending"}
                               for scope, code, phase, _ in pilot.required_checks()],
                    "signed_off": bool(run and hasattr(run, "signoff")), "tunnel_controlled_by_app": False}
            elif self.operation == "access":
                evidence = self.find(CloudflareAccessEvidence, evidence_reference=options["access_evidence"])
                review = pilot.record_access_review(run, actor, evidence, confirmed_by_operator=options["confirmed_by_operator"],
                    no_bypass=options["no_bypass"], separate_credentials=options["separate_credentials"])
                payload = {"review_id": review.pk, "expires_at": review.expires_at}
            elif self.operation == "preflight":
                record = pilot.run_preflight(run.window, actor)
                payload = {"reference": record.run_reference, **record.checks_json["three_user_pilot"]}
            elif self.operation == "check":
                record = pilot.record_check(run, actor, options["scope"], options["check"], options["result"], options["confirmed_by_operator"])
                payload = {"scope": record.scope, "code": record.code, "result": record.result, "recorded_at": record.recorded_at}
            elif self.operation == "backup":
                record = self.find(BackupRecord, backup_reference=options["backup"])
                evidence = pilot.record_backup(run, actor, record, options["phase"])
                payload = {"evidence": evidence.evidence_reference, "phase": evidence.phase}
            elif self.operation == "shutdown":
                window = pilot.begin_shutdown(run.window, actor)
                payload = {"window": window.window_reference, "status": window.status, "tunnel_stopped_by_app": False}
            elif self.operation == "complete":
                run = pilot.complete_verification(run, actor, failed_scope=options["failed_scope"], failed_check=options["failed_check"],
                                                  confirmed_by_operator=options["confirmed_by_operator"])
                payload = {"run": run.reference, "status": run.status}
            else:
                record = pilot.create_signoff(run, actor, options["confirmed_by_operator"])
                payload = {"reference": record.reference, "signed_at": record.signed_at}
            self.stdout.write(json.dumps(payload, indent=2, default=str))
            if self.operation == "preflight" and options["fail_on_error"] and payload["status"] != "passed":
                raise CommandError("M33 preflight blocked; critical controls cannot be waived.")
        except (PermissionDenied, ValidationError) as exc:
            raise CommandError("; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)) from exc
