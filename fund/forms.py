from decimal import Decimal

from django import forms
from django.contrib.auth import get_user_model
from django.db import models
from django.utils import timezone

from accounts.models import MemberProfile
from .models import (
    AcceptanceTestEvidence,
    AcceptanceTestPack,
    BackupRecord,
    BankAccount,
    BankStatementLine,
    ContributionSchedule,
    Currency,
    DataExportRecord,
    DistributionDeclaration,
    DistributionEntitlement,
    DistributionPaymentEvidence,
    DistributionPolicySetting,
    ExportPack,
    ExportPolicySetting,
    GovernanceDecision,
    GovernanceDocument,
    IntegrityCategory,
    IntegrityCheckDefinition,
    IntegrityIssue,
    IntegrityPolicySetting,
    IntegrityRun,
    InvestmentAsset,
    InvestmentPolicyException,
    InvestmentPolicySetting,
    InvestmentRiskPolicy,
    InvestmentRiskReview,
    InvestmentTransaction,
    InvestmentValuation,
    LedgerTransaction,
    LoanAccount,
    LoanArrearsRecord,
    LoanApplication,
    LoanCollectionNote,
    LoanDisbursementEvidence,
    LoanGuarantor,
    LoanGuarantorExposure,
    LoanPolicySetting,
    LoanProduct,
    LoanReminderRecord,
    LoanRepayment,
    LoanRepaymentSchedule,
    LoanRestructureRequest,
    LoanWriteOffRequest,
    CloudflareAccessEvidence,
    LocalAccessWindow,
    LocalAccessWindowAllowedUser,
    LocalAccessWindowBackupEvidence,
    LocalAccessWindowIncident,
    LocalAccessWindowNotification,
    LocalAccessWindowPreflightRun,
    LocalHostingProfile,
    MemberInvitation,
    MemberMonthlyStatement,
    MembershipApplication,
    MembershipPolicySetting,
    MeetingRecord,
    MonthlyValuation,
    NOTIFICATION_EVENT_TYPE_CHOICES,
    NotificationPolicySetting,
    NotificationPreference,
    NotificationTemplate,
    OnboardingChecklist,
    Phase1ReadinessCheck,
    PilotIssue,
    PilotRunbookStep,
    PortfolioPerformancePeriod,
    PilotSignoffPack,
    ProductionPreflightCheck,
    ProductionSimulationPolicy,
    ProductionSimulationRun,
    ReadinessBlockerClosureItem,
    ReadinessBlockerClosurePlan,
    ReadinessGoNoGoApproval,
    SourceHandoffSnapshot,
    StagingBackupRestoreDrill,
    StagingDeploymentApproval,
    StagingDeploymentRehearsal,
    StagingRemoteEnvironmentCheck,
    StagingServerProfile,
    StagingSmokeTestRun,
    StagingDeploymentDryRun,
    StagingEnvironmentProfile,
    StagingReadinessBlocker,
    StagingReadinessPack,
    Reconciliation,
    ReportingPeriod,
    OperationalSignoffChecklist,
    RemediationEvidence,
    RemediationException,
    RemediationPlan,
    RemediationPlanIssue,
    RemediationPolicySetting,
    RemediationReview,
    RemediationTask,
    RestoreTestRecord,
    ScenarioTest,
    GoNoGoDecision,
    WithdrawalExecution,
    WithdrawalPaymentEvidence,
    WithdrawalPolicySetting,
    WithdrawalRequest,
    YearEndChecklist,
)


class BackupCreateForm(forms.Form):
    backup_type = forms.ChoiceField(
        choices=[
            (BackupRecord.BackupType.DATABASE, "Database"),
            (BackupRecord.BackupType.MEDIA, "Media"),
            (BackupRecord.BackupType.FULL, "Full"),
        ]
    )
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class DataExportCreateForm(forms.Form):
    export_type = forms.ChoiceField(choices=DataExportRecord.ExportType.choices)
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        role_name = None
        try:
            role_name = user.profile.role.name
        except AttributeError:
            pass
        if role_name == "Treasurer":
            finance_types = {
                DataExportRecord.ExportType.LEDGER,
                DataExportRecord.ExportType.CONTRIBUTIONS,
                DataExportRecord.ExportType.BANK_RECONCILIATION,
                DataExportRecord.ExportType.MONTHLY_CLOSE,
                DataExportRecord.ExportType.STATEMENTS,
                DataExportRecord.ExportType.WITHDRAWALS,
            }
            self.fields["export_type"].choices = [
                choice for choice in self.fields["export_type"].choices if choice[0] in finance_types
            ]
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class ReportingPeriodForm(forms.ModelForm):
    class Meta:
        model = ReportingPeriod
        fields = ["period_type", "title", "start_date", "end_date", "reporting_basis", "base_currency", "notes", "disclaimer_text"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "end_date": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "notes": forms.Textarea(attrs={"rows": 3, "class": "form-control"}),
            "disclaimer_text": forms.Textarea(attrs={"rows": 4, "class": "form-control"}),
        }

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        if fund is not None:
            self.fields["base_currency"].initial = fund.base_currency
        for field in self.fields.values():
            css_class = field.widget.attrs.get("class", "")
            if "form-control" not in css_class:
                field.widget.attrs["class"] = f"{css_class} form-control".strip()


class ReportingActionForm(forms.Form):
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4, "class": "form-control"}))
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4, "class": "form-control"}))

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason

    def clean(self):
        cleaned_data = super().clean()
        if self.require_reason and not cleaned_data.get("reason", "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned_data


class ExportPackCreateForm(forms.Form):
    pack_type = forms.ChoiceField(choices=ExportPack.PackType.choices)
    title = forms.CharField(required=False)
    description = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    member = forms.ModelChoiceField(required=False, queryset=MemberProfile.objects.none(), help_text="Required for member packs.")
    includes_sensitive_evidence = forms.BooleanField(required=False)

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        if fund is not None:
            self.fields["member"].queryset = MemberProfile.objects.filter(member_accounts__fund=fund).distinct().order_by("membership_number")
        for field in self.fields.values():
            css_class = field.widget.attrs.get("class", "")
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            elif "form-control" not in css_class:
                field.widget.attrs["class"] = f"{css_class} form-control".strip()

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("pack_type") == ExportPack.PackType.MEMBER_PACK and not cleaned_data.get("member"):
            self.add_error("member", "A member is required for member export packs.")
        return cleaned_data


class ExportPolicyForm(forms.ModelForm):
    class Meta:
        model = ExportPolicySetting
        fields = [
            "allow_member_tax_summary",
            "allow_member_export_download",
            "allow_treasurer_finance_export_download",
            "allow_auditor_export_download",
            "include_sensitive_evidence_by_default",
            "include_audit_logs_in_auditor_pack",
            "include_security_logs_in_auditor_pack",
            "export_disclaimer_text",
            "member_summary_disclaimer_text",
        ]
        widgets = {
            "export_disclaimer_text": forms.Textarea(attrs={"rows": 4, "class": "form-control"}),
            "member_summary_disclaimer_text": forms.Textarea(attrs={"rows": 4, "class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css_class = field.widget.attrs.get("class", "")
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            elif "form-control" not in css_class:
                field.widget.attrs["class"] = f"{css_class} form-control".strip()


class IntegrityRunForm(forms.Form):
    run_type = forms.ChoiceField(
        choices=[choice for choice in IntegrityRun.RunType.choices if choice[0] != IntegrityRun.RunType.CUSTOM],
        initial=IntegrityRun.RunType.FULL,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["run_type"].widget.attrs["class"] = "form-control"


class IntegrityPolicyForm(forms.ModelForm):
    class Meta:
        model = IntegrityPolicySetting
        fields = [
            "integrity_checks_enabled",
            "auto_run_daily_checks",
            "block_month_close_on_critical_integrity_issue",
            "block_statement_publication_on_critical_integrity_issue",
            "block_distribution_posting_on_critical_integrity_issue",
            "block_withdrawal_execution_on_critical_integrity_issue",
            "block_investment_posting_on_critical_integrity_issue",
            "block_loan_disbursement_on_critical_integrity_issue",
            "require_founder_admin_to_accept_critical_issue",
            "require_governance_decision_for_accepted_critical_issue",
            "stale_check_warning_hours",
            "stale_check_critical_hours",
            "default_issue_owner_role",
            "notify_on_critical_issue",
            "notify_on_failed_integrity_run",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css_class = field.widget.attrs.get("class", "")
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            elif "form-control" not in css_class:
                field.widget.attrs["class"] = f"{css_class} form-control".strip()

    def clean(self):
        cleaned_data = super().clean()
        warning_hours = cleaned_data.get("stale_check_warning_hours")
        critical_hours = cleaned_data.get("stale_check_critical_hours")
        if warning_hours and critical_hours and critical_hours < warning_hours:
            self.add_error("stale_check_critical_hours", "Critical freshness hours must be greater than or equal to warning hours.")
        return cleaned_data


class IntegrityIssueActionForm(forms.Form):
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    deferred_until = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    assigned_to = forms.ModelChoiceField(required=False, queryset=MemberProfile.objects.none())
    assigned_role = forms.ChoiceField(required=False, choices=[("", "Keep current owner")] + IntegrityIssue._meta.get_field("assigned_role").choices)
    governance_decision = forms.ModelChoiceField(required=False, queryset=GovernanceDecision.objects.none())

    def __init__(self, *args, fund=None, require_notes=False, require_reason=False, require_deferred_until=False, require_governance=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_notes = require_notes
        self.require_reason = require_reason
        self.require_deferred_until = require_deferred_until
        self.require_governance = require_governance
        self.fields["assigned_to"].queryset = MemberProfile.objects.select_related("user", "role").filter(user__is_active=True).order_by("user__email")
        self.fields["governance_decision"].queryset = GovernanceDecision.objects.all().order_by("-decision_date", "-created_at")
        for field in self.fields.values():
            css_class = field.widget.attrs.get("class", "")
            if "form-control" not in css_class:
                field.widget.attrs["class"] = f"{css_class} form-control".strip()

    def clean(self):
        cleaned_data = super().clean()
        if self.require_notes and not (cleaned_data.get("notes") or "").strip():
            self.add_error("notes", "Notes are required.")
        if self.require_reason and not (cleaned_data.get("reason") or "").strip():
            self.add_error("reason", "A reason is required.")
        if self.require_deferred_until and not cleaned_data.get("deferred_until"):
            self.add_error("deferred_until", "A deferred-until date is required.")
        if self.require_governance and not cleaned_data.get("governance_decision"):
            self.add_error("governance_decision", "A governance decision is required.")
        return cleaned_data


class IntegrityIssueFilterForm(forms.Form):
    status = forms.ChoiceField(required=False, choices=[("", "Any status")] + list(IntegrityIssue.Status.choices))
    severity = forms.ChoiceField(required=False, choices=[("", "Any severity")] + list(IntegrityIssue._meta.get_field("severity").choices))
    category = forms.ChoiceField(required=False, choices=[("", "Any category")] + list(IntegrityCategory.choices))
    q = forms.CharField(required=False, label="Search")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class IntegrityReportForm(forms.Form):
    report_type = forms.ChoiceField(
        choices=[
            ("issues", "Issues"),
            ("runs", "Runs"),
            ("checks", "Checks"),
        ],
        initial="issues",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["report_type"].widget.attrs["class"] = "form-control"


def _style_fields(form):
    for field in form.fields.values():
        css_class = field.widget.attrs.get("class", "")
        if isinstance(field.widget, forms.CheckboxInput):
            field.widget.attrs["class"] = "form-check-input"
        elif "form-control" not in css_class:
            field.widget.attrs["class"] = f"{css_class} form-control".strip()


class RemediationPolicyForm(forms.ModelForm):
    class Meta:
        model = RemediationPolicySetting
        fields = [
            "remediation_enabled",
            "require_remediation_plan_for_high_issue",
            "require_remediation_plan_for_critical_issue",
            "require_evidence_for_resolution",
            "require_reviewer_signoff_for_high_issue",
            "require_founder_admin_signoff_for_critical_issue",
            "require_governance_decision_for_critical_signoff",
            "require_auditor_review_for_critical_issue",
            "allow_treasurer_to_close_finance_warning",
            "allow_secretary_to_close_governance_warning",
            "accepted_risk_expiry_days",
            "deferred_issue_max_days",
            "critical_issue_sla_days",
            "high_issue_sla_days",
            "warning_issue_sla_days",
            "block_pre_live_signoff_on_open_critical",
            "block_pre_live_signoff_on_open_high",
            "block_pre_live_signoff_on_expired_accepted_risk",
            "block_pre_live_signoff_on_overdue_deferred_issue",
            "require_latest_full_integrity_run_hours",
            "require_verified_backup_before_signoff",
            "notify_on_overdue_remediation",
            "notify_on_expired_exception",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class RemediationPlanForm(forms.ModelForm):
    class Meta:
        model = RemediationPlan
        fields = [
            "title",
            "description",
            "severity",
            "plan_type",
            "owner_user",
            "owner_role",
            "reviewer_user",
            "reviewer_role",
            "target_completion_date",
            "linked_governance_decision",
            "notes",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "target_completion_date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        users = get_user_model().objects.filter(is_active=True).order_by("email")
        self.fields["owner_user"].queryset = users
        self.fields["reviewer_user"].queryset = users
        self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.all().order_by("-decision_date", "-created_at")
        _style_fields(self)


class RemediationPlanActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    governance_decision = forms.ModelChoiceField(required=False, queryset=GovernanceDecision.objects.none())
    resolve_linked_issues = forms.BooleanField(required=False, help_text="Explicitly resolve linked integrity issues through the controlled integrity workflow.")

    def __init__(self, *args, require_reason=False, require_governance=False, show_resolve=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        self.require_governance = require_governance
        self.fields["governance_decision"].queryset = GovernanceDecision.objects.all().order_by("-decision_date", "-created_at")
        if not show_resolve:
            self.fields.pop("resolve_linked_issues")
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.require_reason and not (cleaned.get("reason") or "").strip():
            self.add_error("reason", "A reason is required.")
        if self.require_governance and not cleaned.get("governance_decision"):
            self.add_error("governance_decision", "A governance decision is required.")
        return cleaned


class RemediationIssueLinkForm(forms.Form):
    issue = forms.ModelChoiceField(queryset=IntegrityIssue.objects.none())
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        queryset = IntegrityIssue.objects.exclude(status__in=[IntegrityIssue.Status.RESOLVED, IntegrityIssue.Status.ARCHIVED]).order_by("-severity", "-detected_at")
        if fund is not None:
            queryset = queryset.filter(models.Q(fund=fund) | models.Q(fund__isnull=True))
        self.fields["issue"].queryset = queryset
        _style_fields(self)


class RemediationPlanIssueRemoveForm(forms.Form):
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class RemediationTaskForm(forms.ModelForm):
    class Meta:
        model = RemediationTask
        fields = [
            "integrity_issue",
            "title",
            "description",
            "task_type",
            "status",
            "priority",
            "assigned_to",
            "assigned_role",
            "due_date",
            "source_workflow_reference",
            "source_workflow_url",
            "notes",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "due_date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, plan=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assigned_to"].queryset = get_user_model().objects.filter(is_active=True).order_by("email")
        if plan is not None:
            issue_ids = plan.plan_issues.exclude(status=RemediationPlanIssue.Status.REMOVED).values_list("integrity_issue_id", flat=True)
            self.fields["integrity_issue"].queryset = IntegrityIssue.objects.filter(id__in=issue_ids).order_by("-detected_at")
        _style_fields(self)


class RemediationTaskActionForm(forms.Form):
    assigned_to = forms.ModelChoiceField(required=False, queryset=get_user_model().objects.none())
    assigned_role = forms.ChoiceField(required=False, choices=[("", "Keep current role")] + list(RemediationTask._meta.get_field("assigned_role").choices))
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        self.fields["assigned_to"].queryset = get_user_model().objects.filter(is_active=True).order_by("email")
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.require_reason and not (cleaned.get("reason") or "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned


class RemediationEvidenceForm(forms.ModelForm):
    class Meta:
        model = RemediationEvidence
        fields = [
            "remediation_task",
            "integrity_issue",
            "evidence_type",
            "file",
            "source_reference",
            "source_url",
            "title",
            "description",
            "notes",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, plan=None, **kwargs):
        super().__init__(*args, **kwargs)
        if plan is not None:
            self.fields["remediation_task"].queryset = plan.tasks.order_by("due_date", "title")
            issue_ids = plan.plan_issues.exclude(status=RemediationPlanIssue.Status.REMOVED).values_list("integrity_issue_id", flat=True)
            self.fields["integrity_issue"].queryset = IntegrityIssue.objects.filter(id__in=issue_ids)
        _style_fields(self)


class RemediationReviewForm(forms.Form):
    reviewer = forms.ModelChoiceField(queryset=get_user_model().objects.none())
    review_type = forms.ChoiceField(choices=RemediationReview.ReviewType.choices)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["reviewer"].queryset = get_user_model().objects.filter(is_active=True).order_by("email")
        _style_fields(self)


class RemediationExceptionForm(forms.ModelForm):
    class Meta:
        model = RemediationException
        fields = ["exception_type", "reason", "expires_at", "linked_governance_decision", "notes"]
        widgets = {
            "reason": forms.Textarea(attrs={"rows": 4}),
            "expires_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, require_governance=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_governance = require_governance
        self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.all().order_by("-decision_date", "-created_at")
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.require_governance and not cleaned.get("linked_governance_decision"):
            self.add_error("linked_governance_decision", "A governance decision is required.")
        return cleaned


class OperationalSignoffChecklistForm(forms.ModelForm):
    class Meta:
        model = OperationalSignoffChecklist
        fields = ["title", "checklist_type", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class RemediationReportForm(forms.Form):
    report_type = forms.ChoiceField(
        choices=[
            ("plans", "Remediation plan register"),
            ("tasks", "Remediation task register"),
            ("evidence", "Remediation evidence register"),
            ("reviews", "Remediation review register"),
            ("exceptions", "Remediation exception register"),
            ("overdue", "Overdue remediation report"),
            ("signoff", "Operational sign-off checklist report"),
            ("decisions", "Remediation decision timeline"),
        ],
        initial="plans",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class AcceptanceTestPackForm(forms.ModelForm):
    class Meta:
        model = AcceptanceTestPack
        fields = ["title", "description", "pack_type", "status", "notes"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class AcceptanceCaseActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.require_reason and not (cleaned.get("reason") or cleaned.get("notes") or "").strip():
            self.add_error("reason", "A reason or note is required.")
        return cleaned


class AcceptanceEvidenceForm(forms.ModelForm):
    class Meta:
        model = AcceptanceTestEvidence
        fields = ["evidence_type", "file", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class AcceptanceReportForm(forms.Form):
    report_type = forms.ChoiceField(
        choices=[
            ("packs", "Acceptance pack register"),
            ("cases", "Acceptance test case report"),
            ("runs", "Acceptance test run report"),
            ("failed", "Failed or blocked cases report"),
            ("evidence", "Acceptance evidence report"),
            ("route-matrix", "Route permission matrix report"),
            ("clean-pilot", "Clean pilot dataset run report"),
            ("operational-readiness", "Operational readiness report"),
        ],
        initial="packs",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class ProductionSimulationPolicyForm(forms.ModelForm):
    class Meta:
        model = ProductionSimulationPolicy
        exclude = ["fund", "updated_by", "created_at", "updated_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class ProductionSimulationRunForm(forms.ModelForm):
    class Meta:
        model = ProductionSimulationRun
        fields = ["title", "simulation_type", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class PilotSignoffPackForm(forms.ModelForm):
    class Meta:
        model = PilotSignoffPack
        fields = ["title", "pack_type", "owner_user", "owner_role", "reviewer_user", "reviewer_role", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class ProductionSimulationActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    governance_decision = forms.ModelChoiceField(required=False, queryset=GovernanceDecision.objects.none())

    def __init__(self, *args, require_reason=False, **kwargs):
        fund = kwargs.pop("fund", None)
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        decisions = GovernanceDecision.objects.all()
        if fund is not None:
            decisions = decisions.filter(fund=fund)
        self.fields["governance_decision"].queryset = decisions.order_by("-created_at")[:100]
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.require_reason and not (cleaned.get("reason") or cleaned.get("notes") or "").strip():
            self.add_error("reason", "A reason or note is required.")
        return cleaned


class GoNoGoDecisionForm(forms.ModelForm):
    class Meta:
        model = GoNoGoDecision
        fields = [
            "decision_title",
            "decision_summary",
            "go_live_scope",
            "conditions",
            "blockers_summary",
            "accepted_risks_summary",
            "linked_governance_decision",
            "expires_at",
            "notes",
        ]
        widgets = {
            "decision_summary": forms.Textarea(attrs={"rows": 4}),
            "conditions": forms.Textarea(attrs={"rows": 3}),
            "blockers_summary": forms.Textarea(attrs={"rows": 3}),
            "accepted_risks_summary": forms.Textarea(attrs={"rows": 3}),
            "expires_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        decisions = GovernanceDecision.objects.all()
        if fund is not None:
            decisions = decisions.filter(fund=fund)
        self.fields["linked_governance_decision"].queryset = decisions.order_by("-created_at")[:100]
        _style_fields(self)


class ProductionSimulationReportForm(forms.Form):
    report_type = forms.ChoiceField(
        choices=[
            ("runs", "Simulation run register"),
            ("checks", "Simulation check report"),
            ("signoff-packs", "Pilot sign-off pack register"),
            ("signoff-items", "Pilot sign-off item report"),
            ("archives", "Evidence archive register"),
            ("go-no-go", "Go/no-go decision register"),
            ("decisions", "Simulation decision timeline"),
        ],
        initial="runs",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class ProductionPreflightCheckForm(forms.ModelForm):
    class Meta:
        model = ProductionPreflightCheck
        fields = ["environment_name", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class ProductionPreflightActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.require_reason and not (cleaned.get("reason") or cleaned.get("notes") or "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned


class ProductionPreflightReportForm(forms.Form):
    report_type = forms.ChoiceField(
        choices=[
            ("runs", "Production preflight run register"),
            ("items", "Production preflight item report"),
            ("failed", "Failed production hardening items"),
            ("security", "Security settings readiness"),
            ("smtp", "SMTP readiness"),
            ("static-media", "Static/protected media readiness"),
            ("backup-restore", "Backup/restore readiness"),
            ("staging", "Staging dry-run summary"),
            ("decisions", "Production hardening decision timeline"),
        ],
        initial="runs",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class StagingEnvironmentProfileForm(forms.ModelForm):
    class Meta:
        model = StagingEnvironmentProfile
        fields = [
            "name",
            "environment_type",
            "status",
            "domain_placeholder",
            "allowed_hosts_preview",
            "csrf_trusted_origins_preview",
            "database_url_redacted",
            "email_backend_summary",
            "smtp_config_status",
            "protected_media_root_preview",
            "backup_root_preview",
            "static_root_preview",
            "media_root_preview",
            "reverse_proxy_type",
            "https_expected",
            "use_real_ssl",
            "use_smtp_sandbox",
            "use_disposable_database",
            "notes",
        ]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        for field in ["database_url_redacted", "allowed_hosts_preview", "csrf_trusted_origins_preview"]:
            value = cleaned.get(field) or ""
            if "password" in value.lower() and "***" not in value:
                self.add_error(field, "Store a redacted/summarised value only.")
        return cleaned


class StagingDeploymentDryRunForm(forms.ModelForm):
    class Meta:
        model = StagingDeploymentDryRun
        fields = ["staging_profile", "title", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["staging_profile"].queryset = StagingEnvironmentProfile.objects.exclude(
            status=StagingEnvironmentProfile.Status.ARCHIVED
        )
        _style_fields(self)


class StagingDeploymentActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.require_reason and not (cleaned.get("reason") or cleaned.get("notes") or "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned


class StagingDeploymentReportForm(forms.Form):
    report_type = forms.ChoiceField(
        choices=[
            ("dry-runs", "Staging dry-run register"),
            ("profiles", "Staging profile register"),
            ("steps", "Staging step report"),
            ("failed-steps", "Failed staging steps"),
            ("git-source", "Git source handoff report"),
            ("artifacts", "Staging artifact register"),
            ("decisions", "Staging decision timeline"),
        ],
        initial="dry-runs",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class SourceHandoffSnapshotForm(forms.Form):
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class StagingReadinessBlockerActionForm(forms.Form):
    remediation_result = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    evidence_reference = forms.CharField(required=False, max_length=255)
    expires_at = forms.DateTimeField(required=False, widget=forms.DateTimeInput(attrs={"type": "datetime-local"}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, action="resolve", **kwargs):
        super().__init__(*args, **kwargs)
        self.action = action
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.action == "resolve" and not (cleaned.get("remediation_result") or "").strip():
            self.add_error("remediation_result", "A remediation result is required.")
        if self.action in {"accept-risk", "defer"} and not (cleaned.get("reason") or "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned


class LargeStaticAssetDecisionForm(forms.Form):
    decision = forms.ChoiceField(
        choices=[
            ("keep_in_git", "Keep in Git for now"),
            ("compress_before_staging", "Compress before staging"),
            ("move_to_lfs_later", "Move to Git LFS later"),
            ("move_to_deployment_storage_later", "Move to deployment storage later"),
            ("external_storage_future_decision", "External storage future decision"),
        ]
    )
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class StagingReadinessPackForm(forms.ModelForm):
    class Meta:
        model = StagingReadinessPack
        fields = ["title", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class StagingReadinessPackActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.require_reason and not (cleaned.get("reason") or "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned


class StagingReadinessReportForm(forms.Form):
    report_type = forms.ChoiceField(
        choices=[
            ("blockers", "Blocker register"),
            ("open-critical", "Open critical blockers"),
            ("accepted-risks", "Accepted risk register"),
            ("source-snapshots", "Source handoff snapshots"),
            ("large-static-asset", "Large static asset decision"),
            ("packs", "Readiness pack register"),
            ("decisions", "Readiness decision timeline"),
        ],
        initial="blockers",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class ReadinessBlockerClosurePlanForm(forms.ModelForm):
    class Meta:
        model = ReadinessBlockerClosurePlan
        fields = ["title", "target_gate", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class ReadinessClosureItemActionForm(forms.Form):
    proposed_action = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    action_result = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    evidence_reference = forms.CharField(required=False, max_length=255)
    accepted_risk_reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    accepted_risk_expires_at = forms.DateTimeField(required=False, widget=forms.DateTimeInput(attrs={"type": "datetime-local"}))
    deferred_to_milestone = forms.CharField(required=False, max_length=80)
    not_applicable_reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, action="resolve", **kwargs):
        super().__init__(*args, **kwargs)
        self.action = action
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.action == "accept-risk":
            if not (cleaned.get("accepted_risk_reason") or "").strip():
                self.add_error("accepted_risk_reason", "Accepted risk requires a reason.")
            if not cleaned.get("accepted_risk_expires_at"):
                self.add_error("accepted_risk_expires_at", "Accepted risk requires an expiry.")
        if self.action == "defer":
            if not (cleaned.get("deferred_to_milestone") or "").strip():
                self.add_error("deferred_to_milestone", "Deferral requires a target milestone.")
            if not (cleaned.get("accepted_risk_reason") or "").strip():
                self.add_error("accepted_risk_reason", "Deferral requires a reason.")
        if self.action == "not-applicable" and not (cleaned.get("not_applicable_reason") or "").strip():
            self.add_error("not_applicable_reason", "Not-applicable handling requires a reason.")
        return cleaned


class ReadinessClosurePlanActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.require_reason and not (cleaned.get("reason") or "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned


class ReadinessGoNoGoApprovalForm(forms.ModelForm):
    class Meta:
        model = ReadinessGoNoGoApproval
        fields = ["title", "approval_scope", "closure_plan", "readiness_pack", "conditions", "blockers_summary", "accepted_risks_summary", "expires_at", "notes"]
        widgets = {
            "conditions": forms.Textarea(attrs={"rows": 4}),
            "blockers_summary": forms.Textarea(attrs={"rows": 4}),
            "accepted_risks_summary": forms.Textarea(attrs={"rows": 4}),
            "expires_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class ReadinessGoNoGoActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    conditions = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, action="submit", **kwargs):
        super().__init__(*args, **kwargs)
        self.action = action
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.action == "approve-conditional" and not (cleaned.get("conditions") or "").strip():
            self.add_error("conditions", "Conditional approval requires conditions.")
        if self.action == "reject" and not (cleaned.get("reason") or "").strip():
            self.add_error("reason", "Rejection requires a reason.")
        return cleaned


class ReadinessClosureReportForm(forms.Form):
    report_type = forms.ChoiceField(
        choices=[
            ("plans", "Closure plan register"),
            ("items", "Closure item report"),
            ("accepted-risks", "Accepted readiness risk report"),
            ("deferred", "Deferred readiness blocker report"),
            ("resolved", "Resolved blocker report"),
            ("go-no-go", "Readiness go/no-go approval report"),
            ("decisions", "Readiness closure decision timeline"),
        ],
        initial="plans",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class StagingServerProfileForm(forms.ModelForm):
    class Meta:
        model = StagingServerProfile
        fields = [
            "name",
            "environment_type",
            "status",
            "github_repo_url_redacted",
            "branch_name",
            "expected_commit_hash",
            "staging_domain_placeholder",
            "staging_base_url",
            "server_host_redacted",
            "ssh_user_redacted",
            "ssh_port",
            "remote_app_path",
            "reverse_proxy_type",
            "database_mode",
            "smtp_mode",
            "protected_media_mode",
            "backup_mode",
            "https_expected",
            "external_users_allowed",
            "notes",
        ]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        for field in ["github_repo_url_redacted", "server_host_redacted", "ssh_user_redacted", "remote_app_path", "notes"]:
            value = cleaned.get(field) or ""
            lowered = value.lower()
            if any(token in lowered for token in ["password=", "secret_key=", "token=", "private key", "database_url="]):
                self.add_error(field, "Store placeholders or redacted summaries only. Do not store secrets.")
        if cleaned.get("external_users_allowed"):
            self.add_error("external_users_allowed", "External users are not allowed during Milestone 30 staging activation.")
        return cleaned


class StagingDeploymentRehearsalForm(forms.ModelForm):
    class Meta:
        model = StagingDeploymentRehearsal
        fields = ["staging_server_profile", "title", "mode", "source_branch", "source_commit", "execute_remote", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["staging_server_profile"].queryset = StagingServerProfile.objects.exclude(
            status=StagingServerProfile.Status.ARCHIVED
        )
        _style_fields(self)


class StagingRemoteEnvironmentCheckForm(forms.ModelForm):
    class Meta:
        model = StagingRemoteEnvironmentCheck
        fields = ["staging_server_profile", "check_mode", "execute_remote", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["staging_server_profile"].queryset = StagingServerProfile.objects.exclude(
            status=StagingServerProfile.Status.ARCHIVED
        )
        _style_fields(self)


class StagingSmokeTestRunForm(forms.ModelForm):
    class Meta:
        model = StagingSmokeTestRun
        fields = ["rehearsal", "base_url", "run_mode", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rehearsal"].queryset = StagingDeploymentRehearsal.objects.select_related("staging_server_profile")
        _style_fields(self)


class StagingBackupRestoreDrillForm(forms.ModelForm):
    class Meta:
        model = StagingBackupRestoreDrill
        fields = [
            "rehearsal",
            "backup_reference",
            "restore_target",
            "drill_mode",
            "destructive_restore_used",
            "notes",
        ]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rehearsal"].queryset = StagingDeploymentRehearsal.objects.select_related("staging_server_profile")
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("destructive_restore_used"):
            self.add_error("destructive_restore_used", "Destructive restore is not allowed in Milestone 30.")
        return cleaned


class StagingDeploymentApprovalForm(forms.ModelForm):
    class Meta:
        model = StagingDeploymentApproval
        fields = [
            "rehearsal",
            "title",
            "approval_scope",
            "conditions",
            "blockers_summary",
            "accepted_risks_summary",
            "expires_at",
            "notes",
        ]
        widgets = {
            "conditions": forms.Textarea(attrs={"rows": 4}),
            "blockers_summary": forms.Textarea(attrs={"rows": 4}),
            "accepted_risks_summary": forms.Textarea(attrs={"rows": 4}),
            "expires_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rehearsal"].queryset = StagingDeploymentRehearsal.objects.select_related("staging_server_profile")
        _style_fields(self)


class StagingActivationActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    conditions = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, action="run", **kwargs):
        super().__init__(*args, **kwargs)
        self.action = action
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.action in {"reject"} and not (cleaned.get("reason") or "").strip():
            self.add_error("reason", "A reason is required.")
        if self.action in {"approve-conditional"} and not (cleaned.get("conditions") or "").strip():
            self.add_error("conditions", "Conditional approval requires conditions.")
        return cleaned


class StagingActivationReportForm(forms.Form):
    report_type = forms.ChoiceField(
        choices=[
            ("rehearsals", "Staging activation rehearsals"),
            ("profiles", "Staging server profiles"),
            ("steps", "Rehearsal steps"),
            ("failed_steps", "Failed rehearsal steps"),
            ("remote_checks", "Remote environment checks"),
            ("smoke_tests", "Smoke test runs"),
            ("backup_restore", "Backup/restore drills"),
            ("approvals", "Staging approvals"),
            ("decisions", "Decision timeline"),
        ],
        initial="rehearsals",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class LocalHostingProfileForm(forms.ModelForm):
    class Meta:
        model = LocalHostingProfile
        fields = [
            "name",
            "hostname",
            "local_service_url",
            "tunnel_name",
            "access_application_name",
            "access_method",
            "reverse_proxy_mode",
            "local_machine_label",
            "operating_system_label",
            "docker_mode",
            "database_mode",
            "protected_media_mode",
            "backup_mode",
            "is_active",
            "notes",
        ]
        widgets = {"notes": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class CloudflareAccessEvidenceForm(forms.ModelForm):
    class Meta:
        model = CloudflareAccessEvidence
        fields = [
            "profile",
            "application_name",
            "application_domain",
            "policy_name",
            "access_method",
            "approved_user_count",
            "exact_email_allowlist_confirmed",
            "wildcard_email_rule_confirmed_absent",
            "otp_required_confirmed",
            "session_duration",
            "evidence_file",
            "evidence_notes",
            "status",
        ]
        widgets = {"evidence_notes": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["profile"].queryset = LocalHostingProfile.objects.all()
        _style_fields(self)


class LocalAccessWindowForm(forms.ModelForm):
    class Meta:
        model = LocalAccessWindow
        fields = [
            "title",
            "profile",
            "planned_start_at",
            "planned_end_at",
            "mode",
            "cloudflare_access_evidence",
            "pre_window_backup_required",
            "post_window_backup_required",
            "emergency_shutdown_required",
            "notes",
        ]
        widgets = {
            "planned_start_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "planned_end_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["profile"].queryset = LocalHostingProfile.objects.all()
        self.fields["cloudflare_access_evidence"].queryset = CloudflareAccessEvidence.objects.select_related("profile")
        _style_fields(self)


class LocalAllowedUserForm(forms.ModelForm):
    class Meta:
        model = LocalAccessWindowAllowedUser
        fields = [
            "window",
            "user",
            "member",
            "email",
            "role",
            "status",
            "can_access_member_portal",
            "can_submit_requests",
            "can_download_statements",
            "notes",
        ]
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["window"].queryset = LocalAccessWindow.objects.all()
        self.fields["member"].queryset = MemberProfile.objects.select_related("user", "role")
        _style_fields(self)


class LocalBackupEvidenceForm(forms.ModelForm):
    class Meta:
        model = LocalAccessWindowBackupEvidence
        fields = ["window", "phase", "backup_record", "backup_file_reference", "checksum", "size_bytes", "status", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["window"].queryset = LocalAccessWindow.objects.all()
        self.fields["backup_record"].queryset = BackupRecord.objects.all()
        _style_fields(self)


class LocalNotificationForm(forms.ModelForm):
    class Meta:
        model = LocalAccessWindowNotification
        fields = ["window", "notification_type", "audience", "subject", "body", "status", "notes"]
        widgets = {"body": forms.Textarea(attrs={"rows": 5}), "notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["window"].queryset = LocalAccessWindow.objects.all()
        _style_fields(self)


class LocalIncidentForm(forms.ModelForm):
    class Meta:
        model = LocalAccessWindowIncident
        fields = ["window", "severity", "title", "description", "status", "impact_summary", "action_taken"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "impact_summary": forms.Textarea(attrs={"rows": 3}),
            "action_taken": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["window"].queryset = LocalAccessWindow.objects.all()
        _style_fields(self)


class LocalAccessWindowActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    confirm_tunnel_running = forms.BooleanField(required=False)
    confirm_tunnel_stopped = forms.BooleanField(required=False)
    incidents_reviewed = forms.BooleanField(required=False)

    def __init__(self, *args, action="", **kwargs):
        super().__init__(*args, **kwargs)
        self.action = action
        _style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if self.action in {"cancel"} and not (cleaned.get("reason") or "").strip():
            self.add_error("reason", "A reason is required.")
        if self.action == "open" and not cleaned.get("confirm_tunnel_running"):
            self.add_error("confirm_tunnel_running", "Manual tunnel running confirmation is required.")
        if self.action == "close" and not cleaned.get("confirm_tunnel_stopped"):
            self.add_error("confirm_tunnel_stopped", "Manual tunnel stopped confirmation is required.")
        if self.action == "close" and not cleaned.get("incidents_reviewed"):
            self.add_error("incidents_reviewed", "Incident review confirmation is required.")
        return cleaned


class LocalAccessWindowReportForm(forms.Form):
    report_type = forms.ChoiceField(
        choices=[
            ("windows", "Access windows"),
            ("profiles", "Local hosting profiles"),
            ("preflight", "Preflight runs"),
            ("incidents", "Incidents"),
            ("decisions", "Decision timeline"),
        ],
        initial="windows",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class RestoreTestActionForm(forms.Form):
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    error_message = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, require_error=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_error = require_error
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()
        if self.require_error and not cleaned_data.get("error_message", "").strip():
            self.add_error("error_message", "A failure reason is required.")
        return cleaned_data


class Phase1ReadinessCheckForm(forms.ModelForm):
    class Meta:
        model = Phase1ReadinessCheck
        fields = ["status", "actual_result", "evidence_notes", "owner", "linked_document", "linked_decision"]
        widgets = {
            "actual_result": forms.Textarea(attrs={"rows": 4, "class": "form-control"}),
            "evidence_notes": forms.Textarea(attrs={"rows": 4, "class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css_class = field.widget.attrs.get("class", "")
            if "form-control" not in css_class:
                field.widget.attrs["class"] = f"{css_class} form-control".strip()


class PilotRunbookStepForm(forms.ModelForm):
    class Meta:
        model = PilotRunbookStep
        fields = ["status", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4, "class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css_class = field.widget.attrs.get("class", "")
            if "form-control" not in css_class:
                field.widget.attrs["class"] = f"{css_class} form-control".strip()


class PilotIssueForm(forms.ModelForm):
    class Meta:
        model = PilotIssue
        fields = [
            "title",
            "issue_type",
            "severity",
            "status",
            "description",
            "impact",
            "proposed_resolution",
            "resolution_notes",
            "assigned_to",
            "linked_readiness_check",
            "linked_scenario_test",
            "linked_governance_decision",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4, "class": "form-control"}),
            "impact": forms.Textarea(attrs={"rows": 3, "class": "form-control"}),
            "proposed_resolution": forms.Textarea(attrs={"rows": 3, "class": "form-control"}),
            "resolution_notes": forms.Textarea(attrs={"rows": 3, "class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css_class = field.widget.attrs.get("class", "")
            if "form-control" not in css_class:
                field.widget.attrs["class"] = f"{css_class} form-control".strip()


class PrepareLivePilotForm(forms.Form):
    fund_name = forms.CharField(initial="First Principal Fund")
    keep_admin = forms.EmailField()
    confirm = forms.BooleanField(required=False)
    confirmation_text = forms.CharField(required=False, help_text="Type PREPARE LIVE PILOT to run a confirmed reset.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css_class = field.widget.attrs.get("class", "")
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            elif "form-control" not in css_class:
                field.widget.attrs["class"] = f"{css_class} form-control".strip()

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("confirm") and cleaned_data.get("confirmation_text") != "PREPARE LIVE PILOT":
            self.add_error("confirmation_text", "Exact confirmation text is required.")
        return cleaned_data


class FounderPilotSetupForm(forms.Form):
    fund_name = forms.CharField(initial="First Principal Fund")
    admin_email = forms.EmailField()
    founder_emails = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), help_text="Enter one founder email per line.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css_class = field.widget.attrs.get("class", "")
            if "form-control" not in css_class:
                field.widget.attrs["class"] = f"{css_class} form-control".strip()

    def clean_founder_emails(self):
        emails = [line.strip().lower() for line in self.cleaned_data["founder_emails"].splitlines() if line.strip()]
        if not emails:
            raise forms.ValidationError("At least two founder member emails are required.")
        return emails


class LedgerTransactionForm(forms.ModelForm):
    class Meta:
        model = LedgerTransaction
        fields = [
            "transaction_type",
            "member",
            "transaction_date",
            "description",
            "original_amount",
            "original_currency",
            "base_amount",
            "base_currency",
            "exchange_rate_used",
            "direction",
            "notes",
        ]
        widgets = {
            "transaction_date": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "description": forms.TextInput(attrs={"class": "form-control"}),
            "original_amount": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
            "base_amount": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
            "exchange_rate_used": forms.NumberInput(attrs={"class": "form-control", "step": "0.00000001"}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            if field_name not in {"transaction_date", "description", "original_amount", "base_amount", "exchange_rate_used", "notes"}:
                css_class = field.widget.attrs.get("class", "")
                field.widget.attrs["class"] = f"{css_class} form-control".strip()
        role_name = None
        try:
            role_name = user.profile.role.name
        except AttributeError:
            pass
        if role_name == "Treasurer":
            self.fields["transaction_type"].choices = [
                choice
                for choice in self.fields["transaction_type"].choices
                if choice[0] in {LedgerTransaction.TransactionType.CONTRIBUTION, LedgerTransaction.TransactionType.EXPENSE}
            ]

    def clean(self):
        cleaned_data = super().clean()
        transaction_type = cleaned_data.get("transaction_type")
        member = cleaned_data.get("member")
        notes = cleaned_data.get("notes", "")
        original_amount = cleaned_data.get("original_amount")
        base_amount = cleaned_data.get("base_amount")
        if transaction_type == LedgerTransaction.TransactionType.CONTRIBUTION and member is None:
            self.add_error("member", "Contribution transactions require a member.")
        if transaction_type == LedgerTransaction.TransactionType.ADJUSTMENT and not notes.strip():
            self.add_error("notes", "Adjustments require a reason in notes.")
        if original_amount is not None and original_amount < 0:
            self.add_error("original_amount", "Amount must be positive; use direction for inflow or outflow.")
        if base_amount is not None and base_amount < 0:
            self.add_error("base_amount", "Amount must be positive; use direction for inflow or outflow.")
        return cleaned_data


class LedgerFilterForm(forms.Form):
    transaction_type = forms.ChoiceField(required=False, choices=[("", "All types")] + list(LedgerTransaction.TransactionType.choices))
    status = forms.ChoiceField(required=False, choices=[("", "All statuses")] + list(LedgerTransaction.Status.choices))
    member = forms.CharField(required=False)
    date_from = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    currency = forms.CharField(required=False, max_length=3)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class ReversalForm(forms.Form):
    reason = forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}),
        min_length=5,
        label="Reversal reason",
    )


class ContributionScheduleFilterForm(forms.Form):
    year = forms.IntegerField(required=False, min_value=2000, max_value=2100)
    month = forms.IntegerField(required=False, min_value=1, max_value=12)
    member = forms.CharField(required=False)
    status = forms.ChoiceField(required=False, choices=[("", "All statuses")] + list(ContributionSchedule.Status.choices))
    paid_state = forms.ChoiceField(
        required=False,
        choices=[
            ("", "Paid or unpaid"),
            ("paid", "Paid"),
            ("unpaid", "Unpaid"),
            ("overdue", "Overdue"),
        ],
    )
    currency = forms.CharField(required=False, max_length=3)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class GenerateContributionSchedulesForm(forms.Form):
    year = forms.IntegerField(min_value=2000, max_value=2100)
    month = forms.IntegerField(min_value=1, max_value=12)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.localdate()
        self.fields["year"].initial = today.year
        self.fields["month"].initial = today.month
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class ContributionPaymentForm(forms.Form):
    amount = forms.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    transaction_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    description = forms.CharField(max_length=255)

    def __init__(self, *args, schedule=None, **kwargs):
        super().__init__(*args, **kwargs)
        if schedule is not None:
            self.fields["amount"].initial = schedule.amount_outstanding or schedule.expected_amount
            self.fields["description"].initial = f"Monthly contribution for {schedule.due_month:%B %Y}"
        self.fields["transaction_date"].initial = timezone.localdate()
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class LinkLedgerTransactionForm(forms.Form):
    ledger_transaction = forms.ModelChoiceField(queryset=LedgerTransaction.objects.none())

    def __init__(self, *args, schedule=None, **kwargs):
        super().__init__(*args, **kwargs)
        if schedule is not None:
            self.fields["ledger_transaction"].queryset = LedgerTransaction.objects.filter(
                fund=schedule.fund,
                member=schedule.member,
                transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION,
                status=LedgerTransaction.Status.POSTED,
            ).exclude(contribution_schedules=schedule)
        self.fields["ledger_transaction"].widget.attrs["class"] = "form-control"


class ScheduleReasonForm(forms.Form):
    reason = forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}),
        min_length=5,
    )


class BankAccountForm(forms.ModelForm):
    class Meta:
        model = BankAccount
        fields = [
            "account_name",
            "bank_name",
            "account_type",
            "account_number_masked",
            "sort_code",
            "iban",
            "currency",
            "opening_balance",
            "current_balance",
            "is_active",
            "notes",
        ]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            if field_name == "is_active":
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class BankCsvUploadForm(forms.Form):
    bank_account = forms.ModelChoiceField(queryset=BankAccount.objects.none())
    csv_file = forms.FileField()
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        if fund is not None:
            self.fields["bank_account"].queryset = BankAccount.objects.filter(fund=fund, is_active=True)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_csv_file(self):
        csv_file = self.cleaned_data["csv_file"]
        if not csv_file.name.lower().endswith(".csv"):
            raise forms.ValidationError("Upload a CSV file.")
        return csv_file


class CsvMappingForm(forms.Form):
    transaction_date = forms.ChoiceField()
    description = forms.ChoiceField()
    amount = forms.ChoiceField()
    reference = forms.ChoiceField(required=False)
    value_date = forms.ChoiceField(required=False)
    balance = forms.ChoiceField(required=False)
    currency = forms.ChoiceField(required=False)

    def __init__(self, *args, headers=None, **kwargs):
        super().__init__(*args, **kwargs)
        choices = [("", "Not mapped")] + [(header, header) for header in (headers or [])]
        for field_name, field in self.fields.items():
            field.choices = choices
            field.widget.attrs["class"] = "form-control"
            lower_names = {header.lower(): header for header in (headers or [])}
            defaults = {
                "transaction_date": ["date", "transaction date", "transaction_date"],
                "description": ["description", "details", "narrative"],
                "amount": ["amount", "transaction amount"],
                "reference": ["reference", "ref"],
                "value_date": ["value date", "value_date"],
                "balance": ["balance", "balance after"],
                "currency": ["currency"],
            }[field_name]
            for default in defaults:
                if default in lower_names:
                    field.initial = lower_names[default]
                    break

    def clean(self):
        cleaned_data = super().clean()
        for field_name in ["transaction_date", "description", "amount"]:
            if not cleaned_data.get(field_name):
                self.add_error(field_name, "This mapping is required.")
        return cleaned_data


class BankLineFilterForm(forms.Form):
    status = forms.ChoiceField(required=False, choices=[("", "All statuses")] + list(BankStatementLine.MatchStatus.choices))
    date_from = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    description = forms.CharField(required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class MatchLedgerForm(forms.Form):
    ledger_transaction = forms.ModelChoiceField(queryset=LedgerTransaction.objects.none())

    def __init__(self, *args, line=None, suggestions=None, **kwargs):
        super().__init__(*args, **kwargs)
        queryset = LedgerTransaction.objects.filter(status=LedgerTransaction.Status.POSTED)
        if line is not None:
            queryset = queryset.filter(fund=line.bank_account.fund)
        if suggestions is not None:
            queryset = queryset.filter(pk__in=[item.pk for item in suggestions])
        self.fields["ledger_transaction"].queryset = queryset.select_related("member__user", "base_currency")
        self.fields["ledger_transaction"].widget.attrs["class"] = "form-control"


class MatchScheduleForm(forms.Form):
    contribution_schedule = forms.ModelChoiceField(queryset=ContributionSchedule.objects.none())

    def __init__(self, *args, line=None, suggestions=None, **kwargs):
        super().__init__(*args, **kwargs)
        queryset = ContributionSchedule.objects.all()
        if line is not None:
            queryset = queryset.filter(fund=line.bank_account.fund)
        if suggestions is not None:
            queryset = queryset.filter(pk__in=[item.pk for item in suggestions])
        self.fields["contribution_schedule"].queryset = queryset.select_related("member__user", "currency")
        self.fields["contribution_schedule"].widget.attrs["class"] = "form-control"


class BankLineDuplicateForm(forms.Form):
    duplicate_of = forms.ModelChoiceField(queryset=BankStatementLine.objects.none())
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, line=None, **kwargs):
        super().__init__(*args, **kwargs)
        if line is not None:
            self.fields["duplicate_of"].queryset = BankStatementLine.objects.filter(bank_account=line.bank_account).exclude(pk=line.pk)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class ReconciliationForm(forms.Form):
    bank_account = forms.ModelChoiceField(queryset=BankAccount.objects.none())
    year = forms.IntegerField(min_value=2000, max_value=2100)
    month = forms.IntegerField(min_value=1, max_value=12)
    opening_bank_balance = forms.DecimalField(max_digits=14, decimal_places=2, required=False)
    closing_bank_balance = forms.DecimalField(max_digits=14, decimal_places=2, required=False)
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.localdate()
        self.fields["year"].initial = today.year
        self.fields["month"].initial = today.month
        if fund is not None:
            self.fields["bank_account"].queryset = BankAccount.objects.filter(fund=fund, is_active=True)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class ReconciliationActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}))

    def require_reason(self):
        reason = self.cleaned_data.get("reason", "")
        if not reason.strip():
            self.add_error("reason", "A reason is required.")
        return reason


class MonthlyValuationPrepareForm(forms.Form):
    year = forms.IntegerField(min_value=2000, max_value=2100)
    month = forms.IntegerField(min_value=1, max_value=12)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.localdate()
        self.fields["year"].initial = today.year
        self.fields["month"].initial = today.month
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class MonthCloseChecklistReviewForm(forms.Form):
    ledger_reviewed = forms.BooleanField(required=False)
    audit_log_reviewed = forms.BooleanField(required=False)
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, checklist=None, **kwargs):
        super().__init__(*args, **kwargs)
        if checklist is not None:
            self.fields["ledger_reviewed"].initial = checklist.ledger_reviewed
            self.fields["audit_log_reviewed"].initial = checklist.audit_log_reviewed
            self.fields["notes"].initial = checklist.notes
        self.fields["ledger_reviewed"].widget.attrs["class"] = "form-check-input"
        self.fields["audit_log_reviewed"].widget.attrs["class"] = "form-check-input"
        self.fields["notes"].widget.attrs["class"] = "form-control"


class MonthCloseActionForm(forms.Form):
    override = forms.BooleanField(required=False)
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}))

    def __init__(self, *args, show_override=False, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        if not show_override:
            self.fields.pop("override")
        else:
            self.fields["override"].widget.attrs["class"] = "form-check-input"

    def clean(self):
        cleaned_data = super().clean()
        if self.require_reason and not cleaned_data.get("reason", "").strip():
            self.add_error("reason", "A reason is required.")
        if cleaned_data.get("override") and not cleaned_data.get("reason", "").strip():
            self.add_error("reason", "Override requires a reason.")
        return cleaned_data


class StatementGenerateForm(forms.Form):
    monthly_valuation = forms.ModelChoiceField(queryset=MonthlyValuation.objects.none())

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        if fund is not None:
            self.fields["monthly_valuation"].queryset = MonthlyValuation.objects.filter(
                fund=fund,
                close_status=MonthlyValuation.CloseStatus.CLOSED,
            ).order_by("-year", "-month")
        self.fields["monthly_valuation"].widget.attrs["class"] = "form-control"


class StatementFilterForm(forms.Form):
    year = forms.IntegerField(required=False, min_value=2000, max_value=2100)
    month = forms.IntegerField(required=False, min_value=1, max_value=12)
    member = forms.CharField(required=False)
    status = forms.ChoiceField(required=False, choices=[("", "All statuses")] + list(MemberMonthlyStatement.Status.choices))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class StatementActionReasonForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}))

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason

    def clean(self):
        cleaned_data = super().clean()
        if self.require_reason and not cleaned_data.get("reason", "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned_data


class WithdrawalRequestForm(forms.Form):
    member = forms.ModelChoiceField(queryset=MemberProfile.objects.none(), required=False)
    request_type = forms.ChoiceField(choices=WithdrawalRequest.RequestType.choices)
    requested_amount = forms.DecimalField(max_digits=14, decimal_places=2, required=False, min_value=Decimal("0.00"))
    requested_percentage = forms.DecimalField(max_digits=7, decimal_places=4, required=False, min_value=Decimal("0.0000"), max_value=Decimal("100.0000"))
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))
    member_notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, fund=None, include_member=False, **kwargs):
        super().__init__(*args, **kwargs)
        if include_member:
            self.fields["member"].queryset = MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).select_related("user", "role")
            self.fields["member"].required = True
        else:
            self.fields.pop("member")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()
        request_type = cleaned_data.get("request_type")
        requested_amount = cleaned_data.get("requested_amount")
        requested_percentage = cleaned_data.get("requested_percentage")
        if request_type == WithdrawalRequest.RequestType.PARTIAL_WITHDRAWAL and requested_amount is None and requested_percentage is None:
            self.add_error("requested_amount", "Partial withdrawals require a requested amount or percentage.")
        return cleaned_data


class WithdrawalFilterForm(forms.Form):
    status = forms.ChoiceField(required=False, choices=[("", "All statuses")] + list(WithdrawalRequest.Status.choices))
    request_type = forms.ChoiceField(required=False, choices=[("", "All types")] + list(WithdrawalRequest.RequestType.choices))
    member = forms.CharField(required=False)
    date_from = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class WithdrawalActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}))
    liquidity_status = forms.ChoiceField(required=False, choices=[("", "No change")] + list(WithdrawalRequest.LiquidityStatus.choices))

    def __init__(self, *args, require_reason=False, show_liquidity=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        if not show_liquidity:
            self.fields.pop("liquidity_status")

    def clean(self):
        cleaned_data = super().clean()
        if self.require_reason and not cleaned_data.get("reason", "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned_data


class WithdrawalPolicyForm(forms.ModelForm):
    class Meta:
        model = WithdrawalPolicySetting
        fields = [
            "default_notice_period_days",
            "maximum_payout_delay_days",
            "allow_partial_withdrawals",
            "allow_emergency_withdrawals",
            "allow_member_cancellation",
            "require_admin_approval",
            "require_treasurer_review",
            "require_secretary_record",
            "minimum_partial_withdrawal_amount",
            "maximum_partial_withdrawal_percentage",
            "withdrawal_terms_text",
        ]
        widgets = {
            "withdrawal_terms_text": forms.Textarea(attrs={"rows": 5}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class WithdrawalExecutionCreateForm(forms.Form):
    execution_type = forms.ChoiceField(choices=WithdrawalExecution.ExecutionType.choices)
    valuation_basis = forms.ChoiceField(choices=WithdrawalExecution.ValuationBasis.choices)
    monthly_valuation = forms.ModelChoiceField(queryset=MonthlyValuation.objects.none(), required=False)
    units_to_redeem = forms.DecimalField(max_digits=20, decimal_places=6, required=False, min_value=Decimal("0.000000"))
    fees_or_penalties = forms.DecimalField(max_digits=14, decimal_places=2, required=False, min_value=Decimal("0.00"))
    linked_governance_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)
    calculation_notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, fund=None, withdrawal_request=None, **kwargs):
        super().__init__(*args, **kwargs)
        if withdrawal_request is not None:
            request_type_map = {
                WithdrawalRequest.RequestType.FULL_EXIT: WithdrawalExecution.ExecutionType.FULL_EXIT,
                WithdrawalRequest.RequestType.PARTIAL_WITHDRAWAL: WithdrawalExecution.ExecutionType.PARTIAL_WITHDRAWAL,
                WithdrawalRequest.RequestType.EMERGENCY_WITHDRAWAL: WithdrawalExecution.ExecutionType.EMERGENCY_WITHDRAWAL,
                WithdrawalRequest.RequestType.TEST_SCENARIO: WithdrawalExecution.ExecutionType.CORRECTION,
            }
            self.fields["execution_type"].initial = request_type_map.get(withdrawal_request.request_type)
            self.fields["units_to_redeem"].initial = withdrawal_request.member_units_at_valuation
        if fund is not None:
            self.fields["monthly_valuation"].queryset = MonthlyValuation.objects.filter(
                fund=fund,
                close_status=MonthlyValuation.CloseStatus.CLOSED,
            ).order_by("-year", "-month")
        self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.filter(
            status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
        ).order_by("-decision_date", "-created_at")
        self.fields["valuation_basis"].initial = WithdrawalExecution.ValuationBasis.LATEST_CLOSED_MONTH
        self.fields["fees_or_penalties"].initial = Decimal("0.00")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()
        basis = cleaned_data.get("valuation_basis")
        monthly_valuation = cleaned_data.get("monthly_valuation")
        governance_decision = cleaned_data.get("linked_governance_decision")
        if basis == WithdrawalExecution.ValuationBasis.SPECIFIC_CLOSED_MONTH and monthly_valuation is None:
            self.add_error("monthly_valuation", "Select the closed month used for this execution.")
        if basis == WithdrawalExecution.ValuationBasis.GOVERNANCE_APPROVED_MANUAL and governance_decision is None:
            self.add_error("linked_governance_decision", "Manual valuation basis requires a governance decision.")
        return cleaned_data


class WithdrawalExecutionActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}))
    linked_governance_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)

    def __init__(self, *args, require_reason=False, show_governance=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        if show_governance:
            self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.filter(
                status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
            ).order_by("-decision_date", "-created_at")
        else:
            self.fields.pop("linked_governance_decision")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()
        if self.require_reason and not cleaned_data.get("reason", "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned_data


class WithdrawalPaymentEvidenceForm(forms.ModelForm):
    class Meta:
        model = WithdrawalPaymentEvidence
        fields = [
            "evidence_type",
            "file",
            "amount",
            "currency",
            "payment_date",
            "bank_reference",
            "payee_name",
            "payee_account_reference",
            "notes",
        ]
        widgets = {
            "payment_date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, execution=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.execution = execution
        self.fields["currency"].queryset = Currency.objects.filter(is_active=True).order_by("code")
        if execution is not None and not self.is_bound:
            self.fields["amount"].initial = execution.net_payout_amount
            self.fields["currency"].initial = execution.currency
            self.fields["payment_date"].initial = timezone.localdate()
            self.fields["payee_name"].initial = execution.member.user.get_full_name() or execution.member.user.email
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_currency(self):
        currency = self.cleaned_data["currency"]
        if self.execution is not None and currency != self.execution.currency:
            raise forms.ValidationError("Evidence currency must match the withdrawal execution currency.")
        return currency


class WithdrawalExecutionPolicyForm(forms.ModelForm):
    class Meta:
        model = WithdrawalPolicySetting
        fields = [
            "allow_withdrawal_execution",
            "require_founder_admin_execution_approval",
            "require_treasurer_review_before_execution",
            "require_payment_evidence_before_completion",
            "require_governance_decision_for_manual_basis",
            "require_governance_decision_for_reversal",
            "allow_partial_unit_redemption",
            "minimum_units_to_redeem",
            "redemption_decimal_places",
            "allow_execution_against_reopened_month",
            "block_execution_if_member_has_unpaid_contributions",
            "block_execution_if_latest_statement_unpublished",
            "require_backup_before_execution",
            "max_days_between_approval_and_execution",
            "payment_evidence_required_types",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class GovernanceDocumentForm(forms.Form):
    title = forms.CharField(max_length=200)
    document_type = forms.ChoiceField(choices=GovernanceDocument.DocumentType.choices)
    version = forms.CharField(max_length=40)
    file = forms.FileField()
    summary = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    effective_date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    visibility = forms.ChoiceField(choices=GovernanceDocument.Visibility.choices)
    requires_acknowledgement = forms.BooleanField(required=False)
    acknowledgement_due_days = forms.IntegerField(required=False, min_value=0)
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, fixed_document_type=None, **kwargs):
        super().__init__(*args, **kwargs)
        if fixed_document_type:
            self.fields["document_type"].initial = fixed_document_type
            self.fields["document_type"].disabled = True
        for field_name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class GovernanceActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}))

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason

    def clean(self):
        cleaned_data = super().clean()
        if self.require_reason and not cleaned_data.get("reason", "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned_data


class DocumentAcknowledgementForm(forms.Form):
    acknowledgement_text = forms.CharField(widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}))


class GovernanceDecisionForm(forms.Form):
    title = forms.CharField(max_length=200)
    decision_type = forms.ChoiceField(choices=GovernanceDecision.DecisionType.choices)
    description = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))
    rationale = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    voting_method = forms.ChoiceField(choices=GovernanceDecision.VotingMethod.choices)
    votes_for = forms.IntegerField(required=False, min_value=0)
    votes_against = forms.IntegerField(required=False, min_value=0)
    abstentions = forms.IntegerField(required=False, min_value=0)
    meeting_reference = forms.CharField(required=False, max_length=160)
    linked_document = forms.ModelChoiceField(queryset=GovernanceDocument.objects.none(), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["linked_document"].queryset = GovernanceDocument.objects.order_by("document_type", "-created_at")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class MeetingRecordForm(forms.Form):
    title = forms.CharField(max_length=200)
    meeting_type = forms.ChoiceField(choices=MeetingRecord.MeetingType.choices)
    meeting_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    location_or_platform = forms.CharField(required=False, max_length=200)
    attendees = forms.ModelMultipleChoiceField(queryset=MemberProfile.objects.none(), required=False)
    apologies = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    agenda = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    minutes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 5}))
    decisions_summary = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    chaired_by = forms.ModelChoiceField(queryset=MemberProfile.objects.none(), required=False)
    linked_documents = forms.ModelMultipleChoiceField(queryset=GovernanceDocument.objects.none(), required=False)
    linked_decisions = forms.ModelMultipleChoiceField(queryset=GovernanceDecision.objects.none(), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        members = MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).select_related("user", "role")
        self.fields["attendees"].queryset = members
        self.fields["chaired_by"].queryset = members
        self.fields["linked_documents"].queryset = GovernanceDocument.objects.order_by("document_type", "-created_at")
        self.fields["linked_decisions"].queryset = GovernanceDecision.objects.order_by("-proposed_at")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class ScenarioTestForm(forms.Form):
    title = forms.CharField(max_length=200)
    scenario_type = forms.ChoiceField(choices=ScenarioTest.ScenarioType.choices)
    description = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))
    expected_rule_outcome = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    actual_decision = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    gaps_found = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    risk_rating = forms.ChoiceField(choices=ScenarioTest.RiskRating.choices)
    status = forms.ChoiceField(choices=ScenarioTest.Status.choices)
    constitution_update_required = forms.BooleanField(required=False)
    policy_update_required = forms.BooleanField(required=False)
    linked_document = forms.ModelChoiceField(queryset=GovernanceDocument.objects.none(), required=False)
    linked_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["linked_document"].queryset = GovernanceDocument.objects.order_by("document_type", "-created_at")
        self.fields["linked_decision"].queryset = GovernanceDecision.objects.order_by("-proposed_at")
        for field_name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class ScenarioResolveForm(forms.Form):
    linked_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)
    actual_decision = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["linked_decision"].queryset = GovernanceDecision.objects.order_by("-proposed_at")


class MemberInvitationForm(forms.Form):
    email = forms.EmailField()
    full_name = forms.CharField(max_length=160)
    intended_role = forms.ChoiceField(choices=MemberInvitation._meta.get_field("intended_role").choices)
    message = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    expires_at = forms.DateTimeField(required=False, widget=forms.DateTimeInput(attrs={"type": "datetime-local"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class InvitationAcceptForm(forms.Form):
    full_name = forms.CharField(max_length=160)
    phone = forms.CharField(max_length=40)
    address = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    employer = forms.CharField(required=False, max_length=160)
    occupation_or_designation = forms.CharField(required=False, max_length=160)
    professional_background = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))
    source_of_funds = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))
    reason_for_joining = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))
    next_of_kin_name = forms.CharField(required=False, max_length=160)
    next_of_kin_relationship = forms.CharField(required=False, max_length=80)
    next_of_kin_contact = forms.CharField(required=False, max_length=120)
    nominated_beneficiary_name = forms.CharField(required=False, max_length=160)
    nominated_beneficiary_relationship = forms.CharField(required=False, max_length=80)
    nominated_beneficiary_contact = forms.CharField(required=False, max_length=120)
    requested_shares = forms.DecimalField(required=False, max_digits=12, decimal_places=6, min_value=Decimal("0.000001"))
    intended_monthly_contribution = forms.DecimalField(required=False, max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    password1 = forms.CharField(widget=forms.PasswordInput)
    password2 = forms.CharField(widget=forms.PasswordInput)

    def __init__(self, *args, invitation=None, policy=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.invitation = invitation
        self.policy = policy
        if invitation is not None:
            self.fields["full_name"].initial = invitation.full_name
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_requested_shares(self):
        value = self.cleaned_data.get("requested_shares")
        if value is not None and self.policy is not None and value > self.policy.maximum_requested_shares:
            raise forms.ValidationError(f"Requested shares cannot exceed {self.policy.maximum_requested_shares}.")
        return value

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("password1") != cleaned_data.get("password2"):
            self.add_error("password2", "Passwords do not match.")
        cleaned_data["password"] = cleaned_data.get("password1")
        return cleaned_data


class ApplicationActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}))

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason

    def clean(self):
        cleaned_data = super().clean()
        if self.require_reason and not cleaned_data.get("reason", "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned_data


class OnboardingCompleteForm(ApplicationActionForm):
    pass


class MembershipPolicySettingForm(forms.ModelForm):
    class Meta:
        model = MembershipPolicySetting
        fields = [
            "invitation_expiry_days",
            "require_founder_admin_invite_approval",
            "require_source_of_funds",
            "require_member_agreement_acknowledgement",
            "require_constitution_acknowledgement",
            "require_withdrawal_policy_acknowledgement",
            "allow_secretary_to_create_draft_invites",
            "allow_treasurer_to_view_applications",
            "maximum_requested_shares",
            "default_new_member_role",
            "onboarding_terms_text",
        ]
        widgets = {
            "onboarding_terms_text": forms.Textarea(attrs={"rows": 5}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class InvestmentAssetForm(forms.Form):
    name = forms.CharField(max_length=200)
    asset_type = forms.ChoiceField(choices=InvestmentAsset.AssetType.choices)
    status = forms.ChoiceField(choices=InvestmentAsset.Status.choices, initial=InvestmentAsset.Status.WATCHLIST)
    currency = forms.ModelChoiceField(queryset=Currency.objects.none())
    country = forms.CharField(max_length=80, required=False)
    institution_or_broker = forms.CharField(max_length=160, required=False)
    identifier = forms.CharField(max_length=120, required=False)
    risk_rating = forms.ChoiceField(choices=InvestmentAsset.RiskRating.choices, initial=InvestmentAsset.RiskRating.MEDIUM)
    liquidity_profile = forms.ChoiceField(choices=InvestmentAsset.LiquidityProfile.choices, initial=InvestmentAsset.LiquidityProfile.MEDIUM_TERM)
    acquisition_date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    description = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    linked_governance_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fund = fund
        self.fields["currency"].queryset = Currency.objects.filter(is_active=True).order_by("code")
        if fund is not None and not self.is_bound:
            self.fields["currency"].initial = fund.base_currency
        self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.filter(
            status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
        ).order_by("-decision_date", "-created_at")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()
        risk_rating = cleaned_data.get("risk_rating")
        linked_decision = cleaned_data.get("linked_governance_decision")
        requires_governance = True
        if self.fund is not None:
            policy = InvestmentPolicySetting.objects.filter(fund=self.fund).first()
            if policy is not None:
                requires_governance = policy.require_governance_decision_for_high_risk_assets
        if requires_governance and risk_rating in {InvestmentAsset.RiskRating.HIGH, InvestmentAsset.RiskRating.CRITICAL} and linked_decision is None:
            self.add_error("linked_governance_decision", "High-risk investment assets require an approved governance decision.")
        return cleaned_data


class InvestmentAssetStatusForm(forms.Form):
    status = forms.ChoiceField(choices=InvestmentAsset.Status.choices)
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class InvestmentTransactionForm(forms.Form):
    transaction_type = forms.ChoiceField(choices=InvestmentTransaction.TransactionType.choices)
    transaction_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), initial=timezone.localdate)
    units_or_quantity = forms.DecimalField(max_digits=20, decimal_places=6, required=False, min_value=Decimal("0.000000"))
    unit_price = forms.DecimalField(max_digits=18, decimal_places=6, required=False, min_value=Decimal("0.000000"))
    gross_amount = forms.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.00"))
    fees = forms.DecimalField(max_digits=14, decimal_places=2, required=False, min_value=Decimal("0.00"), initial=Decimal("0.00"))
    net_amount = forms.DecimalField(max_digits=14, decimal_places=2, required=False, min_value=Decimal("0.00"))
    currency = forms.ModelChoiceField(queryset=Currency.objects.none())
    exchange_rate = forms.DecimalField(max_digits=18, decimal_places=8, required=False, min_value=Decimal("0.00000000"))
    base_currency_amount = forms.DecimalField(max_digits=14, decimal_places=2, required=False, min_value=Decimal("0.00"))
    counterparty = forms.CharField(max_length=160, required=False)
    source_bank_account = forms.ModelChoiceField(queryset=BankAccount.objects.none(), required=False)
    linked_bank_statement_line = forms.ModelChoiceField(queryset=BankStatementLine.objects.none(), required=False)
    linked_governance_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)
    evidence_file = forms.FileField(required=False)
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, fund=None, asset=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["currency"].queryset = Currency.objects.filter(is_active=True).order_by("code")
        if fund is not None:
            self.fields["source_bank_account"].queryset = BankAccount.objects.filter(fund=fund).order_by("account_name")
            self.fields["linked_bank_statement_line"].queryset = BankStatementLine.objects.filter(
                bank_account__fund=fund,
            ).order_by("-transaction_date", "-id")[:200]
        if asset is not None and not self.is_bound:
            self.fields["currency"].initial = asset.currency
        elif fund is not None and not self.is_bound:
            self.fields["currency"].initial = fund.base_currency
        self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.filter(
            status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
        ).order_by("-decision_date", "-created_at")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class InvestmentValuationForm(forms.Form):
    valuation_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), initial=timezone.localdate)
    valuation_type = forms.ChoiceField(choices=InvestmentValuation.ValuationType.choices)
    quantity = forms.DecimalField(max_digits=20, decimal_places=6, required=False, min_value=Decimal("0.000000"))
    price_per_unit = forms.DecimalField(max_digits=18, decimal_places=6, required=False, min_value=Decimal("0.000000"))
    gross_value = forms.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.00"))
    currency = forms.ModelChoiceField(queryset=Currency.objects.none())
    exchange_rate = forms.DecimalField(max_digits=18, decimal_places=8, required=False, min_value=Decimal("0.00000000"))
    base_currency_value = forms.DecimalField(max_digits=14, decimal_places=2, required=False, min_value=Decimal("0.00"))
    valuation_source = forms.CharField(max_length=200)
    evidence_file = forms.FileField(required=False)
    confidence_level = forms.ChoiceField(choices=InvestmentPolicySetting.ConfidenceLevel.choices, required=False)
    valuation_notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    linked_governance_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)

    def __init__(self, *args, fund=None, asset=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["currency"].queryset = Currency.objects.filter(is_active=True).order_by("code")
        if asset is not None and not self.is_bound:
            self.fields["currency"].initial = asset.currency
            try:
                self.fields["quantity"].initial = asset.holding.quantity
            except InvestmentAsset.holding.RelatedObjectDoesNotExist:
                pass
        elif fund is not None and not self.is_bound:
            self.fields["currency"].initial = fund.base_currency
        self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.filter(
            status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
        ).order_by("-decision_date", "-created_at")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class InvestmentActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    linked_governance_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)

    def __init__(self, *args, require_reason=False, show_governance=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        if show_governance:
            self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.filter(
                status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
            ).order_by("-decision_date", "-created_at")
        else:
            self.fields.pop("linked_governance_decision")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()
        if self.require_reason and not cleaned_data.get("reason", "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned_data


class InvestmentPolicyForm(forms.ModelForm):
    class Meta:
        model = InvestmentPolicySetting
        fields = [
            "allow_investment_tracking",
            "require_founder_admin_approval_for_posting",
            "require_treasurer_review_before_posting",
            "require_governance_decision_for_high_risk_assets",
            "require_evidence_for_transactions",
            "require_evidence_for_valuations",
            "require_backup_before_investment_posting",
            "allow_manual_valuations",
            "block_nav_use_of_unapproved_valuations",
            "default_valuation_confidence_level",
            "maximum_single_asset_allocation_percent",
            "high_risk_asset_warning_enabled",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class InvestmentRiskPolicyForm(forms.ModelForm):
    activation_reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    class Meta:
        model = InvestmentRiskPolicy
        fields = [
            "maximum_single_asset_allocation_percent",
            "maximum_high_risk_allocation_percent",
            "maximum_illiquid_allocation_percent",
            "maximum_crypto_allocation_percent",
            "maximum_private_investment_allocation_percent",
            "minimum_cash_liquidity_percent",
            "stale_valuation_days_low_risk",
            "stale_valuation_days_medium_risk",
            "stale_valuation_days_high_risk",
            "stale_valuation_days_critical_risk",
            "require_governance_approval_for_high_risk_assets",
            "require_governance_approval_for_policy_breach",
            "require_governance_approval_for_illiquid_assets",
            "block_month_close_on_critical_breach",
            "block_investment_posting_on_critical_breach",
            "warn_on_medium_breach",
            "require_risk_review_before_posting",
            "effective_date",
            "notes",
        ]
        widgets = {
            "effective_date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class InvestmentRiskReviewRunForm(forms.Form):
    review_type = forms.ChoiceField(
        choices=[
            (InvestmentRiskReview.ReviewType.AD_HOC, "Ad Hoc"),
            (InvestmentRiskReview.ReviewType.MONTHLY, "Monthly"),
            (InvestmentRiskReview.ReviewType.ANNUAL, "Annual"),
        ],
        initial=InvestmentRiskReview.ReviewType.AD_HOC,
    )
    review_date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class InvestmentRiskResolveForm(forms.Form):
    notes = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["notes"].widget.attrs["class"] = "form-control"


class InvestmentRiskAcceptForm(forms.Form):
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))
    linked_governance_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)
    expiry_date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.filter(
            status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
        ).order_by("-decision_date", "-created_at")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class PerformancePeriodForm(forms.Form):
    period_type = forms.ChoiceField(choices=PortfolioPerformancePeriod.PeriodType.choices)
    start_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    end_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get("start_date")
        end_date = cleaned_data.get("end_date")
        if start_date and end_date and end_date < start_date:
            self.add_error("end_date", "End date cannot be before start date.")
        return cleaned_data


class PerformanceActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    accept_critical_warnings = forms.BooleanField(required=False)

    def __init__(self, *args, require_reason=False, show_accept_critical=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        if not show_accept_critical:
            self.fields.pop("accept_critical_warnings")
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()
        if self.require_reason and not (cleaned_data.get("reason") or "").strip():
            self.add_error("reason", "A reason is required.")
        if cleaned_data.get("accept_critical_warnings") and not (cleaned_data.get("reason") or "").strip():
            self.add_error("reason", "Accepting critical warnings requires a reason.")
        return cleaned_data


class InvestmentPolicyExceptionForm(forms.Form):
    exception_type = forms.ChoiceField(choices=InvestmentPolicyException.ExceptionType.choices, initial=InvestmentPolicyException.ExceptionType.TEMPORARY_EXCEPTION)
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))
    mitigation_plan = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    expiry_date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    linked_governance_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.filter(
            status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
        ).order_by("-decision_date", "-created_at")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class InvestmentPolicyExceptionDecisionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    linked_governance_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.filter(
            status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
        ).order_by("-decision_date", "-created_at")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()
        if self.require_reason and not (cleaned_data.get("reason") or "").strip():
            self.add_error("reason", "A reason is required.")
        return cleaned_data


class NotificationTemplateForm(forms.ModelForm):
    class Meta:
        model = NotificationTemplate
        fields = [
            "name",
            "template_type",
            "event_type",
            "subject_template",
            "body_text_template",
            "body_html_template",
            "status",
            "is_system_default",
            "visible_to_members",
        ]
        widgets = {
            "body_text_template": forms.Textarea(attrs={"rows": 8}),
            "body_html_template": forms.Textarea(attrs={"rows": 8}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class NotificationPolicyForm(forms.ModelForm):
    class Meta:
        model = NotificationPolicySetting
        fields = [
            "email_sending_enabled",
            "development_email_mode",
            "default_from_email",
            "admin_alert_email",
            "send_invitation_emails",
            "send_password_reset_emails",
            "send_statement_published_emails",
            "send_withdrawal_status_emails",
            "send_governance_acknowledgement_reminders",
            "send_onboarding_status_emails",
            "send_security_alerts",
            "send_backup_alerts",
            "reminder_default_days_before_due",
            "overdue_reminder_frequency_days",
            "max_email_retries",
            "suppress_duplicate_event_within_minutes",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class NotificationActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_reason(self):
        reason = self.cleaned_data.get("reason", "")
        if self.require_reason and not reason.strip():
            raise forms.ValidationError("A reason is required.")
        return reason


class NotificationPreferenceForm(forms.ModelForm):
    event_type = forms.ChoiceField(choices=NOTIFICATION_EVENT_TYPE_CHOICES, widget=forms.HiddenInput)

    class Meta:
        model = NotificationPreference
        fields = ["event_type", "email_enabled", "in_app_enabled", "digest_enabled"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            elif not isinstance(field.widget, forms.HiddenInput):
                field.widget.attrs["class"] = "form-control"


def _style_form_fields(form):
    for field in form.fields.values():
        if isinstance(field.widget, forms.CheckboxInput):
            field.widget.attrs["class"] = "form-check-input"
        elif not isinstance(field.widget, forms.HiddenInput):
            field.widget.attrs["class"] = "form-control"


class DistributionPolicyForm(forms.ModelForm):
    class Meta:
        model = DistributionPolicySetting
        exclude = ["fund", "updated_by", "created_at", "updated_at"]
        widgets = {
            "default_tax_note": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_form_fields(self)


class DistributionDeclarationForm(forms.Form):
    title = forms.CharField(max_length=200)
    distribution_type = forms.ChoiceField(choices=DistributionDeclaration.DistributionType.choices)
    source_basis = forms.ChoiceField(choices=DistributionDeclaration.SourceBasis.choices)
    monthly_valuation = forms.ModelChoiceField(queryset=MonthlyValuation.objects.none(), required=False)
    eligibility_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    declaration_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), required=False)
    total_distribution_amount = forms.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.00"))
    currency = forms.ModelChoiceField(queryset=Currency.objects.none())
    entitlement_basis = forms.ChoiceField(choices=DistributionPolicySetting.EntitlementBasis.choices)
    per_member_fixed_amount = forms.DecimalField(max_digits=14, decimal_places=2, required=False, min_value=Decimal("0.00"))
    linked_governance_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)
    calculation_notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    tax_note = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, fund=None, policy=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fund = fund
        self.policy = policy
        if fund is not None:
            self.fields["monthly_valuation"].queryset = MonthlyValuation.objects.filter(
                fund=fund,
                close_status=MonthlyValuation.CloseStatus.CLOSED,
            ).order_by("-year", "-month")
            self.fields["currency"].queryset = Currency.objects.filter(is_active=True).order_by("code")
            self.fields["currency"].initial = fund.base_currency
            latest = self.fields["monthly_valuation"].queryset.first()
            if latest and not self.is_bound:
                self.fields["monthly_valuation"].initial = latest
                self.fields["eligibility_date"].initial = latest.period_end
        self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.filter(
            status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
        ).order_by("-decision_date", "-created_at")
        if policy is not None and not self.is_bound:
            self.fields["entitlement_basis"].initial = policy.entitlement_basis
            self.fields["tax_note"].initial = policy.default_tax_note
        if not self.is_bound:
            self.fields["distribution_type"].initial = DistributionDeclaration.DistributionType.MEMBER_DISTRIBUTION
            self.fields["source_basis"].initial = DistributionDeclaration.SourceBasis.CLOSED_MONTHLY_VALUATION
            self.fields["declaration_date"].initial = timezone.localdate()
        _style_form_fields(self)

    def clean(self):
        cleaned_data = super().clean()
        basis = cleaned_data.get("entitlement_basis")
        fixed_amount = cleaned_data.get("per_member_fixed_amount")
        monthly_valuation = cleaned_data.get("monthly_valuation")
        if basis in {
            DistributionPolicySetting.EntitlementBasis.UNITS_HELD,
            DistributionPolicySetting.EntitlementBasis.MEMBER_VALUE,
        } and monthly_valuation is None:
            self.add_error("monthly_valuation", "This entitlement basis requires a closed monthly valuation.")
        if basis == DistributionPolicySetting.EntitlementBasis.FIXED_AMOUNT_PER_MEMBER and fixed_amount is None:
            self.add_error("per_member_fixed_amount", "Fixed amount is required for this basis.")
        return cleaned_data


class DistributionActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    linked_governance_decision = forms.ModelChoiceField(queryset=GovernanceDecision.objects.none(), required=False)

    def __init__(self, *args, require_reason=False, show_governance=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        if show_governance:
            self.fields["linked_governance_decision"].queryset = GovernanceDecision.objects.filter(
                status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
            ).order_by("-decision_date", "-created_at")
        else:
            self.fields.pop("linked_governance_decision")
        _style_form_fields(self)

    def clean_reason(self):
        reason = self.cleaned_data.get("reason", "")
        if self.require_reason and not reason.strip():
            raise forms.ValidationError("A reason is required.")
        return reason


class DistributionEntitlementAdjustmentForm(forms.Form):
    adjustment_amount = forms.DecimalField(max_digits=14, decimal_places=2)
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_form_fields(self)


class DistributionPaymentEvidenceForm(forms.ModelForm):
    class Meta:
        model = DistributionPaymentEvidence
        fields = [
            "entitlement",
            "evidence_type",
            "file",
            "amount",
            "currency",
            "payment_date",
            "bank_reference",
            "payee_name",
            "payee_account_reference",
            "notes",
        ]
        widgets = {
            "payment_date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, declaration=None, entitlement=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.declaration = declaration
        self.entitlement = entitlement
        self.fields["currency"].queryset = Currency.objects.filter(is_active=True).order_by("code")
        if declaration is not None:
            self.fields["entitlement"].queryset = declaration.entitlements.select_related("member__user").order_by("member__membership_number")
            self.fields["currency"].initial = declaration.currency
        if entitlement is not None:
            self.fields["entitlement"].initial = entitlement
            self.fields["amount"].initial = entitlement.outstanding_amount
            self.fields["payee_name"].initial = entitlement.member.user.get_full_name() or entitlement.member.user.email
        if not self.initial.get("payment_date"):
            self.initial["payment_date"] = timezone.localdate()
        _style_form_fields(self)

    def clean_currency(self):
        currency = self.cleaned_data["currency"]
        if self.declaration is not None and currency != self.declaration.currency:
            raise forms.ValidationError("Evidence currency must match the declaration currency.")
        return currency


class DistributionMarkPaidForm(forms.Form):
    amount = forms.DecimalField(max_digits=14, decimal_places=2, required=False, min_value=Decimal("0.00"))
    evidence = forms.ModelChoiceField(queryset=DistributionPaymentEvidence.objects.none(), required=False)
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, entitlement=None, **kwargs):
        super().__init__(*args, **kwargs)
        if entitlement is not None:
            self.fields["amount"].initial = entitlement.outstanding_amount
            self.fields["evidence"].queryset = DistributionPaymentEvidence.objects.filter(
                distribution_declaration=entitlement.distribution_declaration,
                verification_status=DistributionPaymentEvidence.VerificationStatus.VERIFIED,
            ).order_by("-uploaded_at")
        _style_form_fields(self)


class LoanPolicyForm(forms.ModelForm):
    class Meta:
        model = LoanPolicySetting
        exclude = ["fund", "updated_by", "created_at", "updated_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_form_fields(self)


class LoanProductForm(forms.ModelForm):
    class Meta:
        model = LoanProduct
        fields = [
            "name",
            "status",
            "description",
            "minimum_amount",
            "maximum_amount",
            "currency",
            "interest_rate_percent",
            "interest_method",
            "minimum_term_months",
            "maximum_term_months",
            "repayment_frequency",
            "requires_guarantors",
            "minimum_guarantors",
            "requires_founder_admin_approval",
            "requires_treasurer_review",
            "notes",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        if fund is not None:
            self.fields["currency"].queryset = Currency.objects.filter(is_active=True)
        _style_form_fields(self)


class LoanApplicationForm(forms.ModelForm):
    class Meta:
        model = LoanApplication
        fields = [
            "loan_product",
            "requested_amount",
            "currency",
            "requested_term_months",
            "proposed_purpose",
            "repayment_source",
            "existing_obligations",
        ]
        widgets = {
            "proposed_purpose": forms.Textarea(attrs={"rows": 4}),
            "repayment_source": forms.Textarea(attrs={"rows": 3}),
            "existing_obligations": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        if fund is not None:
            self.fields["loan_product"].queryset = LoanProduct.objects.filter(fund=fund, status=LoanProduct.Status.ACTIVE)
            self.fields["currency"].queryset = Currency.objects.filter(is_active=True)
        _style_form_fields(self)


class LoanActionForm(forms.Form):
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, require_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_reason = require_reason
        _style_form_fields(self)

    def clean_reason(self):
        reason = self.cleaned_data.get("reason", "")
        if self.require_reason and not reason.strip():
            raise forms.ValidationError("A reason is required.")
        return reason


class LoanGovernanceActionForm(LoanActionForm):
    governance_decision = forms.ModelChoiceField(required=False, queryset=GovernanceDecision.objects.none())

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        if fund is not None:
            self.fields["governance_decision"].queryset = GovernanceDecision.objects.filter(fund=fund).order_by("-decision_date", "-created_at")
        _style_form_fields(self)


class LoanGuarantorForm(forms.ModelForm):
    class Meta:
        model = LoanGuarantor
        fields = ["guarantor_member", "guaranteed_amount", "guarantee_percent", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, application=None, **kwargs):
        super().__init__(*args, **kwargs)
        queryset = MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).select_related("user")
        if application is not None:
            queryset = queryset.exclude(pk=application.applicant_member_id)
        self.fields["guarantor_member"].queryset = queryset
        _style_form_fields(self)


class LoanGuaranteeResponseForm(forms.Form):
    acceptance_text = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))
    decline_reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, require_decline_reason=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_decline_reason = require_decline_reason
        _style_form_fields(self)

    def clean_decline_reason(self):
        reason = self.cleaned_data.get("decline_reason", "")
        if self.require_decline_reason and not reason.strip():
            raise forms.ValidationError("A decline reason is required.")
        return reason


class LoanDisbursementEvidenceForm(forms.ModelForm):
    class Meta:
        model = LoanDisbursementEvidence
        fields = [
            "evidence_type",
            "file",
            "amount",
            "currency",
            "disbursement_date",
            "bank_reference",
            "payee_name",
            "payee_account_reference",
            "notes",
        ]
        widgets = {
            "disbursement_date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, fund=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["currency"].queryset = Currency.objects.filter(is_active=True)
        if fund and not self.initial.get("currency"):
            self.initial["currency"] = fund.base_currency_id
        if not self.initial.get("disbursement_date"):
            self.initial["disbursement_date"] = timezone.localdate()
        _style_form_fields(self)


class LoanRepaymentForm(forms.ModelForm):
    class Meta:
        model = LoanRepayment
        fields = ["repayment_schedule", "amount", "repayment_date", "source", "notes"]
        widgets = {
            "repayment_date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, loan_account=None, **kwargs):
        super().__init__(*args, **kwargs)
        if loan_account is not None:
            self.fields["repayment_schedule"].queryset = LoanRepaymentSchedule.objects.filter(
                loan_account=loan_account,
                status__in=[
                    LoanRepaymentSchedule.Status.SCHEDULED,
                    LoanRepaymentSchedule.Status.PARTIALLY_PAID,
                    LoanRepaymentSchedule.Status.OVERDUE,
                ],
            )
        if not self.initial.get("repayment_date"):
            self.initial["repayment_date"] = timezone.localdate()
        _style_form_fields(self)


class LoanRiskPolicyForm(forms.ModelForm):
    class Meta:
        model = LoanPolicySetting
        fields = [
            "arrears_detection_enabled",
            "grace_period_days",
            "warning_after_days_overdue",
            "high_risk_after_days_overdue",
            "critical_after_days_overdue",
            "default_watch_after_days_overdue",
            "send_repayment_due_reminders",
            "reminder_days_before_due",
            "send_overdue_reminders",
            "overdue_reminder_frequency_days",
            "notify_guarantors_on_overdue",
            "require_governance_for_restructure",
            "require_founder_admin_for_restructure",
            "require_governance_for_writeoff",
            "require_founder_admin_for_writeoff",
            "allow_interest_adjustment_on_restructure",
            "allow_schedule_pause",
            "allow_partial_writeoff",
            "require_backup_before_writeoff_posting",
            "block_month_close_on_critical_loan_arrears",
            "include_arrears_in_member_statement",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_form_fields(self)


class LoanCollectionNoteForm(forms.ModelForm):
    class Meta:
        model = LoanCollectionNote
        fields = [
            "arrears_record",
            "note_type",
            "visibility",
            "contact_date",
            "promised_payment_date",
            "promised_payment_amount",
            "note_text",
        ]
        widgets = {
            "contact_date": forms.DateInput(attrs={"type": "date"}),
            "promised_payment_date": forms.DateInput(attrs={"type": "date"}),
            "note_text": forms.Textarea(attrs={"rows": 5}),
        }

    def __init__(self, *args, loan_account=None, **kwargs):
        super().__init__(*args, **kwargs)
        if loan_account is not None:
            self.fields["arrears_record"].queryset = LoanArrearsRecord.objects.filter(loan_account=loan_account).exclude(
                status=LoanArrearsRecord.Status.RESOLVED
            )
        _style_form_fields(self)


class LoanRestructureRequestForm(forms.ModelForm):
    class Meta:
        model = LoanRestructureRequest
        fields = [
            "request_type",
            "reason",
            "borrower_notes",
            "proposed_term_months",
            "proposed_next_due_date",
            "proposed_installment_amount",
            "proposed_interest_rate_percent",
            "proposed_notes",
        ]
        widgets = {
            "reason": forms.Textarea(attrs={"rows": 4}),
            "borrower_notes": forms.Textarea(attrs={"rows": 3}),
            "proposed_next_due_date": forms.DateInput(attrs={"type": "date"}),
            "proposed_notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_form_fields(self)


class LoanWriteOffRequestForm(forms.ModelForm):
    class Meta:
        model = LoanWriteOffRequest
        fields = [
            "writeoff_type",
            "requested_principal_writeoff",
            "requested_interest_writeoff",
            "reason",
            "evidence_summary",
        ]
        widgets = {
            "reason": forms.Textarea(attrs={"rows": 4}),
            "evidence_summary": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, allow_partial=True, **kwargs):
        super().__init__(*args, **kwargs)
        if not allow_partial:
            self.fields["writeoff_type"].choices = [
                choice
                for choice in self.fields["writeoff_type"].choices
                if choice[0] == LoanWriteOffRequest.WriteOffType.FULL
            ]
        _style_form_fields(self)


class LoanReminderFilterForm(forms.Form):
    status = forms.ChoiceField(required=False, choices=[("", "All statuses")] + list(LoanReminderRecord.Status.choices))
    reminder_type = forms.ChoiceField(required=False, choices=[("", "All types")] + list(LoanReminderRecord.ReminderType.choices))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_form_fields(self)
