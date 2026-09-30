from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render

from . import live_access as live
from . import local_access_windows as law
from .models import CloudflareAccessEvidence, LiveAccessVerificationRun, LocalAccessWindow


class PilotActionForm(forms.Form):
    action = forms.ChoiceField(choices=[(key, key) for key in (
        "verification", "access_evidence", "preflight", "approve", "open", "shutdown", "close",
        "complete", "complete_failed", "archive", "finalise", "signoff", "check")])
    code = forms.ChoiceField(choices=[("", "Select check")] + [(key, value[1]) for key, value in live.CHECKS.items()], required=False)
    result = forms.ChoiceField(choices=[("passed", "Passed"), ("failed", "Failed")], required=False)
    confirmed_by_operator = forms.BooleanField(required=False)
    evidence = forms.ModelChoiceField(queryset=CloudflareAccessEvidence.objects.none(), required=False)

    def __init__(self, *args, window, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["evidence"].queryset = CloudflareAccessEvidence.objects.filter(profile=window.profile, status="verified")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-check-input" if isinstance(field, forms.BooleanField) else "form-control"


@login_required
def verification_list(request):
    law.require_local_access_window_view(request.user)
    if request.method == "POST":
        law.require_local_access_window_manage(request.user)
        try:
            window = live.create_founder_pilot_window(request.user)
            return redirect("live_access_detail", pk=window.pk)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
    return render(request, "fund/live_access_list.html", {
        "page_title": "Founder Live Verification", "can_manage": law.can_manage_local_access_windows(request.user),
        "windows": LocalAccessWindow.objects.filter(founder_pilot=True).select_related("live_verification"),
    })


@login_required
def verification_detail(request, pk):
    law.require_local_access_window_view(request.user)
    window = get_object_or_404(LocalAccessWindow, pk=pk, founder_pilot=True)
    run = LiveAccessVerificationRun.objects.filter(window=window).first()
    form = PilotActionForm(request.POST or None, window=window)
    if request.method == "POST":
        law.require_local_access_window_manage(request.user)
        if form.is_valid():
            data = form.cleaned_data
            action, confirmed = data["action"], data["confirmed_by_operator"]
            try:
                if action in {"check", "complete", "complete_failed", "signoff"} and run is None:
                    raise ValidationError("Create a verification run first.")
                if action == "verification":
                    live.create_live_access_verification(window, request.user)
                elif action == "access_evidence":
                    if data["evidence"] is None:
                        raise ValidationError("Select verified Access evidence.")
                    live.attach_pilot_access_evidence(window, request.user, data["evidence"])
                elif action == "preflight":
                    result = live.run_live_access_preflight(window, request.user)
                    if result.status != "passed":
                        messages.warning(request, "Preflight blocked: " + ", ".join(result.checks_json["live_pilot"]["failed_checks"]))
                elif action == "approve":
                    law.approve_local_access_window(window, request.user)
                elif action == "open":
                    law.open_local_access_window(window, request.user, manual_tunnel_running_confirmed=confirmed)
                elif action == "shutdown":
                    live.begin_pilot_shutdown(window, request.user)
                elif action == "close":
                    law.close_local_access_window(window, request.user, manual_tunnel_stopped_confirmed=confirmed, incidents_reviewed=confirmed)
                elif action == "check":
                    if data["result"] not in {"passed", "failed"}:
                        raise ValidationError("Select the actual observed result.")
                    live.record_live_access_check(run, request.user, data["code"], data["result"] == "passed", confirmed)
                elif action == "complete":
                    live.complete_live_access_verification(run, request.user)
                elif action == "complete_failed":
                    live.complete_live_access_verification(run, request.user, failed_check=data["code"],
                                                           confirmed_by_operator=confirmed)
                elif action == "archive":
                    law.generate_local_access_window_archive(window, request.user)
                elif action == "finalise":
                    law.finalise_local_access_window(window, request.user)
                elif action == "signoff":
                    live.create_founder_pilot_signoff(run, request.user, confirmed)
                messages.success(request, "Operational record saved.")
                return redirect("live_access_detail", pk=pk)
            except ValidationError as exc:
                form.add_error(None, "; ".join(exc.messages))
    recorded = dict(run.checks.values_list("code", "passed")) if run else {}
    return render(request, "fund/live_access_detail.html", {
        "page_title": "Founder Pilot", "window": window, "run": run, "form": form,
        "checks": [{"code": key, "phase": item[0], "label": item[1],
                    "result": ("Passed" if recorded[key] else "Failed") if key in recorded
                    else ("Not recorded" if run and run.status != "pending" else "Pending operator")}
                   for key, item in live.CHECKS.items()],
        "preflight": window.preflight_runs.first(), "archives": window.evidence_archives.all(),
        "can_manage": law.can_manage_local_access_windows(request.user),
    })
