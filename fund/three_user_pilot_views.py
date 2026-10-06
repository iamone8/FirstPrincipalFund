from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from . import local_access_windows as law
from . import three_user_pilot as pilot
from .models import BackupRecord, CloudflareAccessEvidence, ThreeUserPilotRun


class PilotActionForm(forms.Form):
    action = forms.ChoiceField(choices=[(key, label) for key, label in (
        ("access", "Review Access evidence"), ("check", "Record observation"), ("backup", "Link verified backup"),
        ("preflight", "Run preflight"), ("approve", "Approve"), ("open", "Record manual opening"),
        ("shutdown", "Begin closing"), ("close", "Close"), ("complete", "Complete verification"),
        ("complete_failed", "Record late failure and complete"), ("archive", "Generate archive"),
        ("finalise", "Finalise"), ("signoff", "Sign off"))])
    observation = forms.ChoiceField(required=False, choices=[("", "Select observation")] +
        [(scope + ":" + code, scope + " / " + code) for scope, code, _, _ in pilot.required_checks()])
    result = forms.ChoiceField(required=False, choices=[("", "Select result"), ("passed", "Passed"), ("failed", "Failed")])
    evidence = forms.ModelChoiceField(queryset=CloudflareAccessEvidence.objects.none(), required=False)
    backup = forms.ModelChoiceField(queryset=BackupRecord.objects.none(), required=False)
    phase = forms.ChoiceField(required=False, choices=[("pre_window", "Pre-window"), ("post_window", "Post-window")])
    confirmed_by_operator = forms.BooleanField(required=False)
    no_bypass = forms.BooleanField(required=False)
    separate_credentials = forms.BooleanField(required=False)

    def __init__(self, *args, run, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["evidence"].queryset = CloudflareAccessEvidence.objects.filter(profile=run.window.profile, status="verified", approved_user_count=3)
        self.fields["backup"].queryset = BackupRecord.objects.filter(status__in=["verified", "restored_tested"], backup_type__in=["database", "full"])
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-check-input" if isinstance(field, forms.BooleanField) else "form-control"


@login_required
@require_GET
def pilot_list(request):
    law.require_local_access_window_view(request.user)
    return render(request, "fund/three_user_pilot_list.html", {
        "page_title": "Three-User Pilots", "runs": ThreeUserPilotRun.objects.select_related("window"),
    })


@login_required
@require_GET
def pilot_runbook(request):
    law.require_local_access_window_view(request.user)
    return render(request, "fund/three_user_pilot_runbook.html", {"page_title": "Three-User Pilot Runbook"})


@login_required
@require_http_methods(["GET", "POST"])
def pilot_detail(request, pk):
    law.require_local_access_window_view(request.user)
    run = get_object_or_404(ThreeUserPilotRun.objects.select_related("window"), pk=pk)
    window = run.window
    form = PilotActionForm(request.POST or None, run=run)
    if request.method == "POST":
        law.require_local_access_window_manage(request.user)
        if form.is_valid():
            data = form.cleaned_data
            action, confirmed = data["action"], data["confirmed_by_operator"]
            scope, _, code = data["observation"].partition(":")
            try:
                if action == "access":
                    if not data["evidence"]:
                        raise ValidationError("Select current Access evidence.")
                    pilot.record_access_review(run, request.user, data["evidence"], confirmed_by_operator=confirmed,
                        no_bypass=data["no_bypass"], separate_credentials=data["separate_credentials"])
                elif action == "check":
                    pilot.record_check(run, request.user, scope, code, data["result"], confirmed)
                elif action == "backup":
                    if not data["backup"]:
                        raise ValidationError("Select a verified backup record.")
                    pilot.record_backup(run, request.user, data["backup"], data["phase"])
                elif action == "preflight":
                    result = pilot.run_preflight(window, request.user)
                    if result.status != "passed":
                        messages.warning(request, "Preflight blocked: " + ", ".join(result.checks_json["three_user_pilot"]["failed_checks"]))
                elif action == "approve":
                    law.approve_local_access_window(window, request.user)
                elif action == "open":
                    law.open_local_access_window(window, request.user, manual_tunnel_running_confirmed=confirmed)
                elif action == "shutdown":
                    pilot.begin_shutdown(window, request.user)
                elif action == "close":
                    law.close_local_access_window(window, request.user, manual_tunnel_stopped_confirmed=confirmed, incidents_reviewed=confirmed)
                elif action in {"complete", "complete_failed"}:
                    pilot.complete_verification(run, request.user, failed_scope=scope if action == "complete_failed" else None,
                        failed_check=code if action == "complete_failed" else None, confirmed_by_operator=confirmed)
                elif action == "archive":
                    law.generate_local_access_window_archive(window, request.user)
                elif action == "finalise":
                    law.finalise_local_access_window(window, request.user)
                elif action == "signoff":
                    pilot.create_signoff(run, request.user, confirmed)
                messages.success(request, "Operational record saved.")
                return redirect("three_user_pilot_detail", pk=pk)
            except ValidationError as exc:
                form.add_error(None, "; ".join(exc.messages))
    results = pilot.check_results(run)
    participants = []
    for participant in run.participants.select_related("user__profile__role", "user__two_factor"):
        relevant = [(scope, code) for scope, code, _, _ in pilot.required_checks() if scope == participant.designation]
        participants.append({"record": participant, "totp_ready": pilot._totp_ready(participant.user),
            "passed": sum(results.get(key) == "passed" for key in relevant), "required": len(relevant)})
    return render(request, "fund/three_user_pilot_detail.html", {
        "page_title": "Three-User Pilot", "run": run, "window": window, "form": form,
        "participants": participants, "access_ready": pilot.access_ready(run),
        "dashboard_v2_enabled": settings.FEATURE_MINIMAL_DASHBOARD_V2,
        "checks": [{"scope": scope, "code": code, "phase": phase, "label": text, "result": results.get((scope, code), "pending")}
                   for scope, code, phase, text in pilot.required_checks()],
        "preflight": window.preflight_runs.first(), "archives": window.evidence_archives.all(),
        "can_manage": law.can_manage_local_access_windows(request.user) and not getattr(request, "external_pilot_read_only", False),
    })
