from dataclasses import dataclass

from django.core.exceptions import FieldError
from django.db.models import Q
from django.urls import NoReverseMatch, reverse

from .acceptance import can_view_acceptance
from .deployment_hardening import can_view_deployment_hardening
from .integrity import can_view_integrity
from .local_access_windows import can_view_local_access_windows
from .operations import can_view_operations
from .production_simulation import can_view_production_simulation
from .readiness_closure import can_view_readiness_closure
from .remediation import can_view_remediation
from .reporting import can_view_reporting
from .staging_activation import can_view_staging_activation
from .staging_deployment import can_view_staging_deployment
from .staging_readiness import can_view_staging_readiness
from .models import (
    AcceptanceTestCase,
    AcceptanceTestPack,
    BankStatementImport,
    BankStatementLine,
    ContributionSchedule,
    DistributionDeclaration,
    DistributionEntitlement,
    ExportPack,
    Fund,
    GovernanceDecision,
    GovernanceDocument,
    IntegrityIssue,
    IntegrityRun,
    InvestmentAsset,
    InvestmentTransaction,
    LedgerTransaction,
    CloudflareAccessEvidence,
    LocalAccessWindow,
    LiveAccessVerificationRun,
    ThreeUserPilotRun,
    LocalAccessWindowBackupEvidence,
    LocalAccessWindowDecision,
    LocalAccessWindowIncident,
    LocalAccessWindowPreflightRun,
    LocalHostingProfile,
    LoanAccount,
    LoanApplication,
    MemberAccount,
    MemberAnnualSummary,
    MemberInvitation,
    MemberMonthlyStatement,
    MembershipApplication,
    GoNoGoDecision,
    PilotSignoffPack,
    ProductionPreflightCheck,
    ProductionPreflightItem,
    ProductionSimulationCheck,
    ProductionSimulationRun,
    ReadinessBlockerClosureItem,
    ReadinessBlockerClosurePlan,
    ReadinessGoNoGoApproval,
    RemediationPlan,
    RemediationTask,
    ReportingPeriod,
    SimulationEvidenceArchive,
    SourceHandoffSnapshot,
    StagingBackupRestoreDrill,
    StagingDeploymentApproval,
    StagingDeploymentDryRun,
    StagingDeploymentRehearsal,
    StagingDeploymentRehearsalStep,
    StagingDeploymentStep,
    StagingEnvironmentProfile,
    StagingRemoteEnvironmentCheck,
    StagingReadinessBlocker,
    StagingReadinessPack,
    StagingReleaseArtifact,
    StagingServerProfile,
    StagingSmokeTestRun,
    WithdrawalRequest,
)
from .services import (
    can_view_all_contributions,
    can_view_all_financials,
    can_view_all_governance,
    can_view_all_statements,
    can_view_all_withdrawals,
    can_view_bank_records,
    can_view_distributions,
    can_view_investments,
    can_view_loans,
    can_view_membership_applications,
    visible_governance_documents_for_user,
)


@dataclass
class SearchResult:
    title: str
    module: str
    description: str
    url: str


def _profile(user):
    try:
        return user.profile
    except Exception:
        return None


def _safe_reverse(route_name, args=None):
    try:
        return reverse(route_name, args=args or [])
    except NoReverseMatch:
        return ""


def _search_queryset(queryset, query, fields):
    if not query:
        return queryset.none()
    results = queryset.none()
    for field in fields:
        try:
            results = results | queryset.filter(**{f"{field}__icontains": query})
        except (FieldError, ValueError):
            continue
    return results.distinct()


def _append(results, queryset, query, fields, module, title_func, description_func, route_name, args_func=None, limit=5):
    for obj in _search_queryset(queryset, query, fields)[:limit]:
        url = _safe_reverse(route_name, args=args_func(obj) if args_func else [obj.pk])
        if not url:
            continue
        results.append(
            SearchResult(
                title=str(title_func(obj)),
                module=module,
                description=str(description_func(obj)),
                url=url,
            )
        )


def search_records(user, query, limit_per_group=5):
    query = (query or "").strip()
    if not query or not getattr(user, "is_authenticated", False):
        return []

    fund = Fund.objects.filter(name="First Principal Fund").first() or Fund.objects.first()
    profile = _profile(user)
    results = []

    if can_view_all_financials(user):
        _append(
            results,
            MemberAccount.objects.select_related("member__user", "fund").all(),
            query,
            ["member__membership_number", "member__user__email", "member__user__first_name", "member__user__last_name"],
            "Members",
            lambda obj: obj.member.user.get_full_name() or obj.member.user.email,
            lambda obj: f"{obj.member.user.email} - {obj.member.membership_number or 'No member number'} - {obj.get_status_display()}",
            "member_account_detail",
            limit=limit_per_group,
        )
    elif profile:
        _append(
            results,
            MemberAccount.objects.filter(member=profile),
            query,
            ["member__membership_number", "member__user__email", "member__user__first_name", "member__user__last_name"],
            "My Account",
            lambda obj: obj.member.user.get_full_name() or obj.member.user.email,
            lambda obj: f"{obj.member.user.email} - {obj.member.membership_number or 'No member number'} - {obj.get_status_display()}",
            "my_member_account",
            args_func=lambda obj: [],
            limit=limit_per_group,
        )

    ledger = LedgerTransaction.objects.filter(fund=fund) if fund else LedgerTransaction.objects.all()
    if not can_view_all_financials(user):
        ledger = ledger.filter(member=profile) if profile else ledger.none()
    _append(
        results,
        ledger,
        query,
        ["transaction_reference", "description", "notes"],
        "Ledger",
        lambda obj: obj.transaction_reference,
        lambda obj: f"{obj.get_transaction_type_display()} - {obj.get_status_display()}",
        "ledger_detail",
        limit=limit_per_group,
    )

    if can_view_all_contributions(user):
        contributions = ContributionSchedule.objects.filter(fund=fund) if fund else ContributionSchedule.objects.all()
        _append(
            results,
            contributions.select_related("member__user", "currency"),
            query,
            ["member__membership_number", "member__user__email", "status", "notes"],
            "Contributions",
            lambda obj: f"{obj.member.user.email} {obj.due_month:%Y-%m}",
            lambda obj: f"{obj.get_status_display()} - {obj.currency.code} {obj.expected_amount}",
            "contribution_schedule_detail",
            limit=limit_per_group,
        )
    elif profile:
        _append(
            results,
            ContributionSchedule.objects.filter(member=profile, fund=fund),
            query,
            ["status", "notes"],
            "My Contributions",
            lambda obj: f"{obj.due_month:%Y-%m} contribution",
            lambda obj: f"{obj.get_status_display()} - {obj.currency.code} {obj.expected_amount}",
            "my_contributions",
            args_func=lambda obj: [],
            limit=limit_per_group,
        )

    if can_view_bank_records(user):
        _append(
            results,
            BankStatementImport.objects.filter(bank_account__fund=fund) if fund else BankStatementImport.objects.all(),
            query,
            ["original_filename", "status", "notes"],
            "Bank",
            lambda obj: obj.original_filename,
            lambda obj: f"{obj.get_status_display()} - {obj.imported_rows} imported rows",
            "bank_import_detail",
            limit=limit_per_group,
        )
        _append(
            results,
            BankStatementLine.objects.filter(bank_account__fund=fund) if fund else BankStatementLine.objects.all(),
            query,
            ["reference", "description", "notes"],
            "Bank",
            lambda obj: obj.reference or obj.description,
            lambda obj: f"{obj.transaction_date} - {obj.get_match_status_display()}",
            "bank_line_detail",
            limit=limit_per_group,
        )

    if can_view_all_statements(user):
        statements = MemberMonthlyStatement.objects.filter(fund=fund) if fund else MemberMonthlyStatement.objects.all()
        statement_route = "statement_detail"
    elif profile:
        statements = MemberMonthlyStatement.objects.filter(member=profile, status=MemberMonthlyStatement.Status.PUBLISHED)
        statement_route = "my_statement_detail"
    else:
        statements = MemberMonthlyStatement.objects.none()
        statement_route = "statement_detail"
    _append(
        results,
        statements,
        query,
        ["statement_reference", "notes", "member__user__email"],
        "Statements",
        lambda obj: obj.statement_reference,
        lambda obj: f"{obj.year}-{obj.month:02d} - {obj.get_status_display()}",
        statement_route,
        limit=limit_per_group,
    )

    if can_view_all_withdrawals(user):
        withdrawals = WithdrawalRequest.objects.filter(fund=fund) if fund else WithdrawalRequest.objects.all()
        withdrawal_route = "withdrawal_detail"
    elif profile:
        withdrawals = WithdrawalRequest.objects.filter(member=profile, fund=fund)
        withdrawal_route = "my_withdrawal_detail"
    else:
        withdrawals = WithdrawalRequest.objects.none()
        withdrawal_route = "withdrawal_detail"
    _append(
        results,
        withdrawals,
        query,
        ["request_reference", "reason", "member__user__email"],
        "Withdrawals",
        lambda obj: obj.request_reference,
        lambda obj: obj.get_status_display(),
        withdrawal_route,
        limit=limit_per_group,
    )

    documents = visible_governance_documents_for_user(user)
    _append(
        results,
        documents,
        query,
        ["title", "version", "summary"],
        "Governance",
        lambda obj: obj.title,
        lambda obj: f"{obj.get_document_type_display()} {obj.version}",
        "governance_document_detail",
        limit=limit_per_group,
    )
    if can_view_all_governance(user):
        _append(
            results,
            GovernanceDecision.objects.all(),
            query,
            ["title", "description", "rationale", "meeting_reference"],
            "Governance",
            lambda obj: obj.title,
            lambda obj: obj.get_status_display(),
            "governance_decision_detail",
            limit=limit_per_group,
        )

    if can_view_membership_applications(user):
        _append(
            results,
            MemberInvitation.objects.filter(fund=fund) if fund else MemberInvitation.objects.all(),
            query,
            ["email", "full_name", "invitation_reference"],
            "Onboarding",
            lambda obj: obj.email,
            lambda obj: obj.get_status_display(),
            "member_invitation_detail",
            limit=limit_per_group,
        )
        _append(
            results,
            MembershipApplication.objects.filter(fund=fund) if fund else MembershipApplication.objects.all(),
            query,
            ["email", "full_name", "application_reference"],
            "Onboarding",
            lambda obj: obj.full_name,
            lambda obj: obj.get_status_display(),
            "application_detail",
            limit=limit_per_group,
        )
    elif profile:
        _append(
            results,
            MembershipApplication.objects.filter(applicant_user=user),
            query,
            ["email", "full_name", "application_reference"],
            "My Onboarding",
            lambda obj: obj.full_name,
            lambda obj: obj.get_status_display(),
            "my_application",
            args_func=lambda obj: [],
            limit=limit_per_group,
        )

    if can_view_investments(user):
        _append(results, InvestmentAsset.objects.filter(fund=fund), query, ["asset_reference", "name", "identifier"], "Investments", lambda obj: obj.name, lambda obj: obj.asset_reference, "investment_asset_detail", limit=limit_per_group)
        _append(results, InvestmentTransaction.objects.filter(fund=fund), query, ["transaction_reference", "description", "asset__name"], "Investments", lambda obj: obj.transaction_reference, lambda obj: obj.get_status_display(), "investment_transaction_detail", limit=limit_per_group)

    if can_view_loans(user):
        _append(results, LoanApplication.objects.filter(fund=fund), query, ["application_reference", "proposed_purpose", "applicant_user__email", "applicant_member__membership_number"], "Loans", lambda obj: obj.application_reference, lambda obj: obj.get_status_display(), "loan_application_detail", limit=limit_per_group)
        _append(results, LoanAccount.objects.filter(fund=fund), query, ["loan_reference", "member__user__email"], "Loans", lambda obj: obj.loan_reference, lambda obj: obj.get_status_display(), "loan_account_detail", limit=limit_per_group)
    elif profile:
        _append(results, LoanApplication.objects.filter(applicant_member=profile, fund=fund), query, ["application_reference", "proposed_purpose"], "My Loans", lambda obj: obj.application_reference, lambda obj: obj.get_status_display(), "my_loan_application_detail", limit=limit_per_group)
        _append(results, LoanAccount.objects.filter(member=profile, fund=fund), query, ["loan_reference"], "My Loans", lambda obj: obj.loan_reference, lambda obj: obj.get_status_display(), "my_loan_account_detail", limit=limit_per_group)

    if can_view_distributions(user):
        _append(results, DistributionDeclaration.objects.filter(fund=fund), query, ["declaration_reference", "title"], "Distributions", lambda obj: obj.title, lambda obj: obj.get_status_display(), "distribution_declaration_detail", limit=limit_per_group)
        _append(results, DistributionEntitlement.objects.filter(distribution_declaration__fund=fund), query, ["entitlement_reference", "member__user__email"], "Distributions", lambda obj: obj.entitlement_reference, lambda obj: obj.get_status_display(), "distribution_entitlement_detail", limit=limit_per_group)
    elif profile:
        _append(results, DistributionEntitlement.objects.filter(member=profile, distribution_declaration__fund=fund), query, ["entitlement_reference", "distribution_declaration__title"], "My Distributions", lambda obj: obj.entitlement_reference, lambda obj: obj.get_status_display(), "my_distribution_detail", limit=limit_per_group)

    if can_view_reporting(user):
        _append(results, ReportingPeriod.objects.filter(fund=fund), query, ["period_reference", "title"], "Reporting", lambda obj: obj.title, lambda obj: obj.get_status_display(), "reporting_period_detail", limit=limit_per_group)
        _append(results, ExportPack.objects.filter(fund=fund), query, ["pack_reference", "title"], "Reporting", lambda obj: obj.title, lambda obj: obj.get_status_display(), "reporting_export_pack_detail", limit=limit_per_group)
    elif profile:
        _append(results, MemberAnnualSummary.objects.filter(member=profile, member_visible=True), query, ["reporting_period__period_reference", "reporting_period__title", "data_quality_notes"], "My Reporting", lambda obj: obj.reporting_period.title, lambda obj: obj.get_data_quality_display(), "my_annual_summary_detail", limit=limit_per_group)

    if can_view_integrity(user):
        _append(results, IntegrityIssue.objects.all(), query, ["issue_reference", "title", "description"], "Integrity", lambda obj: obj.title, lambda obj: obj.issue_reference, "integrity_issue_detail", limit=limit_per_group)
        _append(results, IntegrityRun.objects.all(), query, ["run_reference", "summary"], "Integrity", lambda obj: obj.run_reference, lambda obj: obj.get_status_display(), "integrity_run_detail", limit=limit_per_group)

    if can_view_remediation(user):
        _append(results, RemediationPlan.objects.all(), query, ["plan_reference", "title", "description"], "Remediation", lambda obj: obj.title, lambda obj: obj.plan_reference, "remediation_plan_detail", limit=limit_per_group)
        _append(results, RemediationTask.objects.all(), query, ["task_reference", "title", "description"], "Remediation", lambda obj: obj.title, lambda obj: obj.task_reference, "remediation_task_detail", limit=limit_per_group)

    if can_view_acceptance(user):
        _append(results, AcceptanceTestPack.objects.all(), query, ["pack_reference", "title", "description"], "Acceptance", lambda obj: obj.title, lambda obj: obj.pack_reference, "acceptance_pack_detail", limit=limit_per_group)
        _append(results, AcceptanceTestCase.objects.all(), query, ["test_reference", "title", "description"], "Acceptance", lambda obj: obj.title, lambda obj: obj.test_reference, "acceptance_case_detail", limit=limit_per_group)

    if can_view_production_simulation(user):
        _append(results, ProductionSimulationRun.objects.all(), query, ["run_reference", "title", "overall_summary", "failure_summary"], "Production Simulation", lambda obj: obj.title, lambda obj: obj.run_reference, "production_simulation_run_detail", limit=limit_per_group)
        _append(results, ProductionSimulationCheck.objects.select_related("simulation_run"), query, ["check_reference", "title", "description", "actual_result"], "Production Simulation", lambda obj: obj.title, lambda obj: obj.check_reference, "production_simulation_check_detail", limit=limit_per_group)
        _append(results, PilotSignoffPack.objects.all(), query, ["pack_reference", "title", "owner_role", "reviewer_role"], "Pilot Sign-Off", lambda obj: obj.title, lambda obj: obj.pack_reference, "pilot_signoff_pack_detail", limit=limit_per_group)
        _append(results, SimulationEvidenceArchive.objects.all(), query, ["archive_reference", "title", "filename", "checksum_sha256"], "Simulation Evidence", lambda obj: obj.title, lambda obj: obj.archive_reference, "simulation_archive_detail", limit=limit_per_group)
        _append(results, GoNoGoDecision.objects.all(), query, ["decision_reference", "decision_title", "decision_summary", "blockers_summary"], "Go/No-Go", lambda obj: obj.decision_title, lambda obj: obj.decision_reference, "go_no_go_detail", limit=limit_per_group)

    if can_view_deployment_hardening(user):
        _append(results, ProductionPreflightCheck.objects.all(), query, ["check_reference", "overall_summary", "warning_summary", "failure_summary"], "Deployment Hardening", lambda obj: obj.check_reference, lambda obj: obj.get_status_display(), "production_preflight_detail", limit=limit_per_group)
        _append(results, ProductionPreflightItem.objects.select_related("preflight_check"), query, ["item_reference", "title", "actual_result", "remediation_hint"], "Deployment Hardening", lambda obj: obj.title, lambda obj: obj.item_reference, "production_preflight_detail", args_func=lambda obj: [obj.preflight_check_id], limit=limit_per_group)

    if can_view_staging_deployment(user):
        _append(results, StagingEnvironmentProfile.objects.all(), query, ["profile_reference", "name", "domain_placeholder", "notes"], "Staging Deployment", lambda obj: obj.name, lambda obj: obj.profile_reference, "staging_profile_detail", limit=limit_per_group)
        _append(results, StagingDeploymentDryRun.objects.all(), query, ["dry_run_reference", "title", "source_branch", "source_commit", "overall_summary", "failure_summary"], "Staging Deployment", lambda obj: obj.title, lambda obj: obj.get_status_display(), "staging_dry_run_detail", limit=limit_per_group)
        _append(results, StagingDeploymentStep.objects.select_related("dry_run"), query, ["step_reference", "title", "description", "actual_result", "remediation_hint"], "Staging Deployment", lambda obj: obj.title, lambda obj: obj.step_reference, "staging_step_detail", limit=limit_per_group)
        _append(results, StagingReleaseArtifact.objects.all(), query, ["artifact_reference", "title", "filename", "checksum_sha256"], "Staging Deployment", lambda obj: obj.title, lambda obj: obj.artifact_reference, "staging_artifact_detail", limit=limit_per_group)

    if can_view_staging_readiness(user):
        _append(results, StagingReadinessBlocker.objects.all(), query, ["blocker_reference", "title", "description", "remediation_plan", "remediation_result", "evidence_reference"], "Staging Readiness", lambda obj: obj.title, lambda obj: obj.blocker_reference, "staging_readiness_blocker_detail", limit=limit_per_group)
        _append(results, SourceHandoffSnapshot.objects.all(), query, ["snapshot_reference", "branch_name", "commit_hash", "source_handoff_summary"], "Staging Readiness", lambda obj: obj.snapshot_reference, lambda obj: obj.get_status_display(), "staging_readiness_source_handoff", args_func=lambda obj: [], limit=limit_per_group)
        _append(results, StagingReadinessPack.objects.all(), query, ["pack_reference", "title", "blocker_summary", "evidence_archive_filename"], "Staging Readiness", lambda obj: obj.title, lambda obj: obj.pack_reference, "staging_readiness_pack_detail", limit=limit_per_group)

    if can_view_readiness_closure(user):
        _append(results, ReadinessBlockerClosurePlan.objects.all(), query, ["plan_reference", "title", "notes", "evidence_archive_filename"], "Readiness Closure", lambda obj: obj.title, lambda obj: obj.plan_reference, "readiness_closure_plan_detail", limit=limit_per_group)
        _append(results, ReadinessBlockerClosureItem.objects.select_related("closure_plan", "blocker"), query, ["item_reference", "blocker_reference_snapshot", "proposed_action", "action_result", "accepted_risk_reason"], "Readiness Closure", lambda obj: obj.blocker_reference_snapshot, lambda obj: obj.item_reference, "readiness_closure_item_detail", limit=limit_per_group)
        _append(results, ReadinessGoNoGoApproval.objects.all(), query, ["approval_reference", "title", "conditions", "blockers_summary", "accepted_risks_summary"], "Readiness Go/No-Go", lambda obj: obj.title, lambda obj: obj.approval_reference, "readiness_go_no_go_detail", limit=limit_per_group)

    if can_view_staging_activation(user):
        _append(results, StagingServerProfile.objects.all(), query, ["profile_reference", "name", "domain_placeholder", "region", "notes"], "Staging Activation", lambda obj: obj.name, lambda obj: obj.profile_reference, "staging_server_profile_detail", limit=limit_per_group)
        _append(results, StagingDeploymentRehearsal.objects.all(), query, ["rehearsal_reference", "title", "target_branch", "target_commit", "overall_summary"], "Staging Activation", lambda obj: obj.title, lambda obj: obj.rehearsal_reference, "staging_rehearsal_detail", limit=limit_per_group)
        _append(results, StagingDeploymentRehearsalStep.objects.select_related("rehearsal"), query, ["step_reference", "title", "description", "actual_result", "remediation_hint"], "Staging Activation", lambda obj: obj.title, lambda obj: obj.step_reference, "staging_rehearsal_step_detail", limit=limit_per_group)
        _append(results, StagingRemoteEnvironmentCheck.objects.all(), query, ["check_reference", "overall_summary", "network_result", "ssh_plan_result"], "Staging Activation", lambda obj: obj.check_reference, lambda obj: obj.get_status_display(), "staging_remote_check_detail", limit=limit_per_group)
        _append(results, StagingSmokeTestRun.objects.all(), query, ["smoke_reference", "base_url", "overall_summary"], "Staging Activation", lambda obj: obj.smoke_reference, lambda obj: obj.get_status_display(), "staging_smoke_test_detail", limit=limit_per_group)
        _append(results, StagingBackupRestoreDrill.objects.all(), query, ["drill_reference", "backup_source", "restore_target", "overall_summary"], "Staging Activation", lambda obj: obj.drill_reference, lambda obj: obj.get_status_display(), "staging_backup_restore_detail", limit=limit_per_group)
        _append(results, StagingDeploymentApproval.objects.all(), query, ["approval_reference", "title", "conditions", "blockers_summary", "accepted_risks_summary"], "Staging Activation", lambda obj: obj.title, lambda obj: obj.approval_reference, "staging_approval_detail", limit=limit_per_group)

    if can_view_local_access_windows(user):
        _append(results, ThreeUserPilotRun.objects.select_related("window"), query, ["reference", "window__window_reference"], "Three-User Pilots", lambda obj: obj.reference, lambda obj: obj.get_status_display(), "three_user_pilot_detail", limit=limit_per_group)
        _append(results, LiveAccessVerificationRun.objects.select_related("window"), query, ["reference", "window__window_reference"], "Founder Live Verification", lambda obj: obj.reference, lambda obj: obj.get_status_display(), "live_access_detail", args_func=lambda obj: [obj.window_id], limit=limit_per_group)
        _append(results, LocalHostingProfile.objects.all(), query, ["profile_reference", "name", "hostname", "tunnel_name", "access_application_name", "notes"], "Local Access Windows", lambda obj: obj.name, lambda obj: obj.profile_reference, "local_access_profile_detail", limit=limit_per_group)
        _append(results, CloudflareAccessEvidence.objects.select_related("profile"), query, ["evidence_reference", "application_name", "application_domain", "policy_name", "evidence_notes"], "Local Access Windows", lambda obj: obj.application_name, lambda obj: obj.evidence_reference, "local_access_allowed_user_list", args_func=lambda obj: [], limit=limit_per_group)
        _append(results, LocalAccessWindow.objects.select_related("profile"), query, ["window_reference", "title", "notes"], "Local Access Windows", lambda obj: obj.title, lambda obj: obj.window_reference, "local_access_window_detail", limit=limit_per_group)
        _append(results, LocalAccessWindowPreflightRun.objects.select_related("window"), query, ["run_reference", "command_output"], "Local Access Windows", lambda obj: obj.run_reference, lambda obj: obj.get_status_display(), "local_access_preflight_list", args_func=lambda obj: [], limit=limit_per_group)
        _append(results, LocalAccessWindowBackupEvidence.objects.select_related("window"), query, ["evidence_reference", "backup_file_reference", "checksum", "notes"], "Local Access Windows", lambda obj: obj.evidence_reference, lambda obj: obj.get_phase_display(), "local_access_backup_list", args_func=lambda obj: [], limit=limit_per_group)
        _append(results, LocalAccessWindowIncident.objects.select_related("window"), query, ["incident_reference", "title", "description", "impact_summary", "action_taken"], "Local Access Windows", lambda obj: obj.title, lambda obj: obj.incident_reference, "local_access_incident_list", args_func=lambda obj: [], limit=limit_per_group)
        _append(results, LocalAccessWindowDecision.objects.select_related("window"), query, ["decision_reference", "rationale"], "Local Access Windows", lambda obj: obj.decision_reference, lambda obj: obj.get_decision_type_display(), "local_access_window_detail", args_func=lambda obj: [obj.window_id], limit=limit_per_group)

    if can_view_operations(user):
        _append(results, Fund.objects.all(), query, ["name"], "Operations", lambda obj: obj.name, lambda obj: "Operational fund record", "operations_dashboard", args_func=lambda obj: [], limit=1)

    return results[:80]
