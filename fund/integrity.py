import csv
from datetime import timedelta
from io import StringIO
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone

from accounts.models import AccountLockout, LoginAttempt, MemberProfile, Role, SecurityPolicySetting, UserTwoFactor
from .models import (
    AuditLog,
    BackupRecord,
    BankStatementLine,
    ContributionSchedule,
    DistributionDeclaration,
    ExportPack,
    Fund,
    GovernanceDecision,
    IntegrityCategory,
    IntegrityCheckDefinition,
    IntegrityIssue,
    IntegrityIssueDecision,
    IntegrityPolicySetting,
    IntegrityRun,
    IntegritySeverity,
    InvestmentAsset,
    InvestmentHolding,
    InvestmentRiskCheck,
    InvestmentTransaction,
    InvestmentValuation,
    LedgerTransaction,
    LoanAccount,
    LoanArrearsRecord,
    LoanRepaymentSchedule,
    MemberAccount,
    MemberMonthlyStatement,
    MonthlyValuation,
    NotificationEventLog,
    NotificationMessage,
    PortfolioPerformancePeriod,
    Reconciliation,
    ReportingPeriod,
    WithdrawalExecution,
)


FINANCE_INTEGRITY_CATEGORIES = {
    IntegrityCategory.LEDGER,
    IntegrityCategory.MEMBERS,
    IntegrityCategory.CONTRIBUTIONS,
    IntegrityCategory.BANK_RECONCILIATION,
    IntegrityCategory.MONTHLY_CLOSE,
    IntegrityCategory.STATEMENTS,
    IntegrityCategory.WITHDRAWALS,
    IntegrityCategory.WITHDRAWAL_EXECUTIONS,
    IntegrityCategory.BACKUPS_OPERATIONS,
    IntegrityCategory.INVESTMENTS,
    IntegrityCategory.INVESTMENT_RISK,
    IntegrityCategory.PERFORMANCE,
    IntegrityCategory.LOANS,
    IntegrityCategory.LOAN_CONTROLS,
    IntegrityCategory.DISTRIBUTIONS,
    IntegrityCategory.REPORTING_EXPORTS,
}

SECRETARY_INTEGRITY_CATEGORIES = {
    IntegrityCategory.MEMBERS,
    IntegrityCategory.GOVERNANCE,
    IntegrityCategory.ONBOARDING,
    IntegrityCategory.NOTIFICATIONS,
    IntegrityCategory.OTHER,
}

ACTIVE_BLOCKING_STATUSES = {
    IntegrityIssue.Status.OPEN,
    IntegrityIssue.Status.IN_REVIEW,
    IntegrityIssue.Status.DEFERRED,
}

WORKFLOW_BLOCK_POLICY_FIELDS = {
    "month_close": "block_month_close_on_critical_integrity_issue",
    "statement_publication": "block_statement_publication_on_critical_integrity_issue",
    "withdrawal_execution": "block_withdrawal_execution_on_critical_integrity_issue",
    "loan_disbursement": "block_loan_disbursement_on_critical_integrity_issue",
    "distribution_posting": "block_distribution_posting_on_critical_integrity_issue",
    "investment_posting": "block_investment_posting_on_critical_integrity_issue",
}


def integrity_reference(prefix):
    return f"{prefix}-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}"


def user_role_name(user):
    if not getattr(user, "is_authenticated", False):
        return None
    try:
        return user.profile.role.name
    except (AttributeError, MemberProfile.DoesNotExist):
        return None


def is_integrity_founder_admin(user):
    return bool(getattr(user, "is_authenticated", False) and (user.is_superuser or user_role_name(user) == "Founder Admin"))


def is_integrity_treasurer(user):
    return user_role_name(user) == "Treasurer"


def is_integrity_secretary(user):
    return user_role_name(user) == "Secretary"


def is_integrity_auditor(user):
    return user_role_name(user) == "Auditor"


def is_integrity_loans_officer(user):
    return user_role_name(user) == "Loans Officer"


def is_integrity_investment_officer(user):
    return user_role_name(user) == "Investment Officer"


def can_view_integrity(user):
    return (
        is_integrity_founder_admin(user)
        or is_integrity_treasurer(user)
        or is_integrity_secretary(user)
        or is_integrity_auditor(user)
        or is_integrity_loans_officer(user)
        or is_integrity_investment_officer(user)
    )


def can_run_integrity(user):
    return is_integrity_founder_admin(user) or is_integrity_treasurer(user) or is_integrity_secretary(user) or is_integrity_loans_officer(user) or is_integrity_investment_officer(user)


def can_edit_integrity_policy(user):
    return is_integrity_founder_admin(user)


def can_toggle_integrity_check(user):
    return is_integrity_founder_admin(user)


def can_export_integrity_reports(user):
    return can_view_integrity(user)


def can_manage_integrity_issue(user, issue=None):
    if is_integrity_auditor(user):
        return False
    if is_integrity_founder_admin(user):
        return True
    category = getattr(issue, "category", None)
    if is_integrity_treasurer(user):
        return category in FINANCE_INTEGRITY_CATEGORIES or category is None
    if is_integrity_secretary(user):
        return category in SECRETARY_INTEGRITY_CATEGORIES or category is None
    if is_integrity_loans_officer(user):
        return category in {IntegrityCategory.LOANS, IntegrityCategory.LOAN_CONTROLS} or category is None
    if is_integrity_investment_officer(user):
        return category in {IntegrityCategory.INVESTMENTS, IntegrityCategory.INVESTMENT_RISK, IntegrityCategory.PERFORMANCE} or category is None
    return False


def _issue_owner_users(role_name):
    if not role_name or role_name == "None":
        return []
    return list(
        get_user_model()
        .objects.filter(is_active=True, profile__role__name=role_name)
        .select_related("profile__role")
        .order_by("id")[:5]
    )


def _first_issue_owner(role_name):
    users = _issue_owner_users(role_name)
    return users[0] if users else None


def _object_identity(obj):
    if obj is None:
        return "", "", ""
    return obj.__class__.__name__, str(getattr(obj, "pk", "")), str(obj)


def _audit(action, instance, actor=None, reason=None, before_state=None, after_state=None, request=None):
    try:
        AuditLog.objects.create(
            actor=actor if getattr(actor, "is_authenticated", False) else None,
            action=action,
            model_name=instance.__class__.__name__,
            object_id=str(getattr(instance, "pk", "")),
            before_state=before_state,
            after_state=after_state,
            reason=reason,
            ip_address=getattr(request, "META", {}).get("REMOTE_ADDR") if request else None,
            user_agent=getattr(request, "META", {}).get("HTTP_USER_AGENT", "") if request else "",
        )
    except Exception:
        pass


def _decision(issue, decision_type, actor=None, run=None, previous_status=None, new_status=None, previous_severity=None, new_severity=None, reason="", notes="", governance_decision=None):
    return IntegrityIssueDecision.objects.create(
        integrity_issue=issue,
        integrity_run=run,
        decision_type=decision_type,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        previous_status=previous_status,
        new_status=new_status,
        previous_severity=previous_severity,
        new_severity=new_severity,
        reason=reason or "",
        notes=notes or "",
        linked_governance_decision=governance_decision,
    )


def _safe_integrity_notification(event_type, recipient_user=None, actor=None, context=None, related_object=None, priority=None):
    try:
        from .services import queue_created_notification

        if recipient_user is None and related_object is not None:
            role_name = getattr(related_object, "assigned_role", None)
            recipient_user = _first_issue_owner(role_name)
        if recipient_user is None:
            recipient_user = _first_issue_owner("Founder Admin")
        if recipient_user is None:
            return None
        from .models import NotificationMessage as MessageModel

        return queue_created_notification(
            event_type=event_type,
            recipient_user=recipient_user,
            context=context or {},
            related_object=related_object,
            actor=actor,
            priority=priority or MessageModel.Priority.HIGH,
        )
    except Exception as exc:
        try:
            NotificationEventLog.objects.create(
                event_reference=integrity_reference("FPF-NOTIF-EVT"),
                event_type=event_type,
                status=NotificationEventLog.Status.FAILED,
                actor=actor if getattr(actor, "is_authenticated", False) else None,
                recipient_user=recipient_user,
                details=str(exc),
                related_object_type=related_object.__class__.__name__ if related_object else "",
                related_object_id=str(getattr(related_object, "pk", "")) if related_object else "",
            )
        except Exception:
            pass
        return None


def get_integrity_policy(fund=None):
    from .pilot_read_only import read_default_or_create
    policy, _ = read_default_or_create(IntegrityPolicySetting, fund=fund)
    return policy


@transaction.atomic
def update_integrity_policy(policy, actor, **data):
    if not can_edit_integrity_policy(actor):
        raise PermissionDenied("Only Founder Admin can edit integrity policy.")
    before = {
        field.name: getattr(policy, field.name)
        for field in policy._meta.fields
        if field.name not in {"id", "created_at", "updated_at"}
    }
    for field, value in data.items():
        if hasattr(policy, field):
            setattr(policy, field, value)
    policy.updated_by = actor
    policy.save()
    _audit("integrity policy updated", policy, actor=actor, before_state=before)
    return policy


@transaction.atomic
def toggle_integrity_check_definition(definition, actor, enabled=None):
    if not can_toggle_integrity_check(actor):
        raise PermissionDenied("Only Founder Admin can enable or disable integrity checks.")
    definition = IntegrityCheckDefinition.objects.select_for_update().get(pk=definition.pk)
    before = {"enabled": definition.enabled}
    definition.enabled = (not definition.enabled) if enabled is None else bool(enabled)
    definition.save(update_fields=["enabled", "updated_at"])
    _audit("integrity check toggled", definition, actor=actor, before_state=before, after_state={"enabled": definition.enabled})
    return definition


INTEGRITY_CHECK_SEED_DATA = [
    ("ledger.posted_without_reference", "Posted ledger transaction missing reference", IntegrityCategory.LEDGER, IntegritySeverity.HIGH, "Posted ledger entries must retain a transaction reference.", "Treasurer", "Use the ledger correction workflow; do not edit posted transactions."),
    ("ledger.contribution_without_member_account", "Contribution ledger entry missing member account", IntegrityCategory.LEDGER, IntegritySeverity.CRITICAL, "Posted contribution ledger entries should be linked to a member account.", "Treasurer", "Investigate the contribution posting and raise a controlled reversal/correction if required."),
    ("members.active_without_member_account", "Active member missing member account", IntegrityCategory.MEMBERS, IntegritySeverity.HIGH, "Active members should have a member account for the fund.", "Founder Admin", "Use member onboarding/account setup workflow."),
    ("contributions.paid_without_ledger", "Paid contribution schedule missing ledger link", IntegrityCategory.CONTRIBUTIONS, IntegritySeverity.CRITICAL, "Paid schedules must be linked to posted contribution ledger activity.", "Treasurer", "Open the contribution schedule and link/post using the contribution workflow."),
    ("contributions.overdue_pending", "Pending contribution schedule overdue", IntegrityCategory.CONTRIBUTIONS, IntegritySeverity.WARNING, "Pending contribution schedules past due need operational review.", "Treasurer", "Mark missed, waive, or record payment through the contribution workflow."),
    ("bank.unreconciled_line", "Unmatched bank line", IntegrityCategory.BANK_RECONCILIATION, IntegritySeverity.WARNING, "Imported bank lines should be matched, ignored, or marked duplicate.", "Treasurer", "Use the bank reconciliation matching screens."),
    ("bank.reconciliation_discrepancy", "Bank reconciliation discrepancy", IntegrityCategory.BANK_RECONCILIATION, IntegritySeverity.HIGH, "Reconciliation records with differences need review before close.", "Treasurer", "Resolve or document the discrepancy in the bank module."),
    ("monthly_close.closed_without_snapshots", "Closed monthly valuation missing member snapshots", IntegrityCategory.MONTHLY_CLOSE, IntegritySeverity.CRITICAL, "Closed monthly valuations must have member snapshots.", "Treasurer", "Reopen or regenerate snapshots through the monthly close workflow."),
    ("monthly_close.closed_without_checklist_review", "Closed month missing completed checklist", IntegrityCategory.MONTHLY_CLOSE, IntegritySeverity.HIGH, "Closed months should have completed checklist evidence.", "Treasurer", "Review the month-close checklist."),
    ("statements.missing_for_closed_month", "Closed month missing member statements", IntegrityCategory.STATEMENTS, IntegritySeverity.HIGH, "Closed member snapshots should have generated/published statements.", "Treasurer", "Generate statements from the statement workflow."),
    ("statements.published_without_pdf", "Published statement missing PDF", IntegrityCategory.STATEMENTS, IntegritySeverity.CRITICAL, "Published statements must retain a protected PDF file.", "Treasurer", "Void and regenerate through statement controls if needed."),
    ("withdrawals.approved_without_execution", "Approved withdrawal request missing execution record", IntegrityCategory.WITHDRAWALS, IntegritySeverity.WARNING, "Approved withdrawal requests should progress to execution or remain documented.", "Treasurer", "Use the withdrawal execution workflow."),
    ("withdrawal_execution.completed_without_evidence", "Completed withdrawal execution missing verified evidence", IntegrityCategory.WITHDRAWAL_EXECUTIONS, IntegritySeverity.CRITICAL, "Completed withdrawal executions need verified payment evidence.", "Treasurer", "Upload and verify evidence or reverse through the execution workflow."),
    ("governance.accepted_risk_without_governance", "Accepted critical risk missing governance link", IntegrityCategory.GOVERNANCE, IntegritySeverity.CRITICAL, "Policy requires critical accepted risk to reference governance evidence.", "Secretary", "Attach an approved governance decision to the accepted-risk record."),
    ("onboarding.application_approved_without_profile", "Approved application missing active member profile", IntegrityCategory.ONBOARDING, IntegritySeverity.HIGH, "Approved onboarding applications should be converted or tracked.", "Secretary", "Use the onboarding conversion/checklist workflow."),
    ("security.privileged_without_2fa", "Privileged user missing enabled 2FA", IntegrityCategory.SECURITY, IntegritySeverity.CRITICAL, "Privileged roles should have active TOTP 2FA unless development bypass is documented.", "Founder Admin", "Complete 2FA setup or document a development-only exception."),
    ("security.active_lockout", "Active account lockout", IntegrityCategory.SECURITY, IntegritySeverity.WARNING, "Active lockouts should be reviewed for suspicious activity.", "Founder Admin", "Review security events and unlock only through the security workflow."),
    ("backups_operations.stale_backup", "Stale or missing verified backup", IntegrityCategory.BACKUPS_OPERATIONS, IntegritySeverity.CRITICAL, "Verified backups must stay within the configured freshness window.", "Founder Admin", "Run and verify a backup through Operations."),
    ("investments.active_without_valuation", "Active investment asset missing approved valuation", IntegrityCategory.INVESTMENTS, IntegritySeverity.HIGH, "Active assets require approved internal valuations.", "Investment Officer", "Create/review an investment valuation."),
    ("investments.posted_transaction_without_ledger", "Posted investment transaction missing ledger link", IntegrityCategory.INVESTMENTS, IntegritySeverity.CRITICAL, "Posted investment transactions must have immutable ledger postings.", "Investment Officer", "Investigate posting and correct through reversal workflow."),
    ("investment_risk.open_critical_breach", "Open critical investment risk breach", IntegrityCategory.INVESTMENT_RISK, IntegritySeverity.CRITICAL, "Critical investment risk checks may block policy-controlled workflows.", "Investment Officer", "Resolve or approve an exception through investment risk controls."),
    ("performance.published_with_warnings", "Published performance period with open warnings", IntegrityCategory.PERFORMANCE, IntegritySeverity.WARNING, "Performance reports should disclose or resolve data warnings before publication.", "Treasurer", "Review performance data warnings."),
    ("notifications.failed_notifications", "Failed notification messages", IntegrityCategory.NOTIFICATIONS, IntegritySeverity.WARNING, "Failed notifications should be retried or cancelled.", "Founder Admin", "Use the notification outbox workflow."),
    ("loans.active_without_schedule", "Active loan account missing repayment schedule", IntegrityCategory.LOANS, IntegritySeverity.CRITICAL, "Active loan accounts require repayment schedules.", "Loans Officer", "Generate the loan repayment schedule."),
    ("loans.active_without_disbursement_ledger", "Active loan account missing disbursement ledger", IntegrityCategory.LOANS, IntegritySeverity.CRITICAL, "Active loans should be explicitly posted to the ledger.", "Loans Officer", "Post disbursement through loan controls."),
    ("loan_controls.overdue_without_arrears", "Overdue loan schedule missing arrears record", IntegrityCategory.LOAN_CONTROLS, IntegritySeverity.HIGH, "Overdue schedule rows should have arrears records.", "Loans Officer", "Run loan arrears detection."),
    ("distributions.posted_without_ledger", "Posted distribution missing ledger link", IntegrityCategory.DISTRIBUTIONS, IntegritySeverity.CRITICAL, "Posted distribution declarations must link to posted ledger entries.", "Treasurer", "Investigate and correct through distribution posting/reversal workflow."),
    ("reporting_exports.completed_pack_missing_manifest", "Completed export pack missing manifest", IntegrityCategory.REPORTING_EXPORTS, IntegritySeverity.HIGH, "Completed export packs must include a manifest/disclaimer.", "Founder Admin", "Regenerate the export pack from Reporting."),
]


@transaction.atomic
def seed_integrity_check_definitions(actor=None):
    definitions = []
    for code, name, category, severity, description, owner_role, remediation in INTEGRITY_CHECK_SEED_DATA:
        definition, _ = IntegrityCheckDefinition.objects.update_or_create(
            check_code=code,
            defaults={
                "name": name,
                "category": category,
                "default_severity": severity,
                "description": description,
                "owner_role": owner_role,
                "remediation_hint": remediation,
                "documentation_url": "docs/data-quality-and-integrity-center.md",
            },
        )
        definitions.append(definition)
    if actor:
        _audit("integrity checks seeded", definitions[0] if definitions else IntegrityCheckDefinition(), actor=actor, after_state={"count": len(definitions)})
    return definitions


@transaction.atomic
def create_integrity_run(run_type=IntegrityRun.RunType.FULL, fund=None, actor=None, parameters=None):
    if actor is not None and not can_run_integrity(actor):
        raise PermissionDenied("You do not have permission to run integrity checks.")
    run = IntegrityRun.objects.create(
        run_reference=integrity_reference("FPF-INT-RUN"),
        fund=fund,
        run_type=run_type,
        status=IntegrityRun.Status.RUNNING,
        started_by=actor if getattr(actor, "is_authenticated", False) else None,
        started_at=timezone.now(),
        parameters=parameters or {},
    )
    _audit("integrity run started", run, actor=actor, after_state={"run_type": run_type, "fund": str(fund) if fund else "Global"})
    return run


@transaction.atomic
def complete_integrity_run(run, summary=None):
    run = IntegrityRun.objects.select_for_update().get(pk=run.pk)
    status = IntegrityRun.Status.COMPLETED
    if run.warning_checks or run.high_checks or run.critical_checks or run.open_issues_created or run.open_issues_updated:
        status = IntegrityRun.Status.COMPLETED_WITH_WARNINGS
    run.status = status
    run.completed_at = timezone.now()
    run.summary = summary or run.summary or "Integrity run completed."
    run.save(
        update_fields=[
            "status",
            "completed_at",
            "summary",
            "total_checks",
            "passed_checks",
            "warning_checks",
            "high_checks",
            "critical_checks",
            "failed_checks",
            "open_issues_created",
            "open_issues_updated",
            "updated_at",
        ]
    )
    _audit("integrity run completed", run, actor=run.started_by, after_state={"status": run.status, "summary": run.summary})
    return run


@transaction.atomic
def fail_integrity_run(run, error_message):
    run = IntegrityRun.objects.select_for_update().get(pk=run.pk)
    run.status = IntegrityRun.Status.FAILED
    run.error_message = str(error_message)
    run.completed_at = timezone.now()
    run.save(update_fields=["status", "error_message", "completed_at", "updated_at"])
    _audit("integrity run failed", run, actor=run.started_by, reason=str(error_message))
    policy = get_integrity_policy(run.fund)
    if policy.notify_on_failed_integrity_run:
        _safe_integrity_notification(
            "integrity_run_failed",
            actor=run.started_by,
            related_object=run,
            context={"run_reference": run.run_reference, "error_message": str(error_message)},
        )
    return run


@transaction.atomic
def create_or_update_integrity_issue(
    *,
    check_definition,
    title,
    description="",
    severity=None,
    category=None,
    fund=None,
    run=None,
    related_object=None,
    related_reference="",
    evidence_summary="",
    suggested_resolution="",
    duplicate_key=None,
    actor=None,
):
    severity = severity or check_definition.default_severity
    category = category or check_definition.category
    related_type, related_id, related_label = _object_identity(related_object)
    duplicate_key = duplicate_key or f"{check_definition.check_code}:{related_type}:{related_id or related_reference or title}"
    owner_role = check_definition.owner_role or get_integrity_policy(fund).default_issue_owner_role
    assigned_to = _first_issue_owner(owner_role)
    now = timezone.now()
    active_statuses = [
        IntegrityIssue.Status.OPEN,
        IntegrityIssue.Status.IN_REVIEW,
        IntegrityIssue.Status.DEFERRED,
    ]
    issue = (
        IntegrityIssue.objects.select_for_update()
        .filter(duplicate_key=duplicate_key, status__in=active_statuses)
        .order_by("-last_seen_at")
        .first()
    )
    if issue:
        before = {"status": issue.status, "severity": issue.severity, "occurrence_count": issue.occurrence_count}
        previous_severity = issue.severity
        issue.integrity_run = run
        issue.check_definition = check_definition
        issue.fund = fund
        issue.category = category
        issue.severity = severity
        issue.title = title
        issue.description = description
        issue.last_seen_at = now
        issue.occurrence_count += 1
        issue.related_object_type = related_type or issue.related_object_type
        issue.related_object_id = related_id or issue.related_object_id
        issue.related_reference = related_reference or related_label or issue.related_reference
        issue.evidence_summary = evidence_summary
        issue.suggested_resolution = suggested_resolution or check_definition.remediation_hint
        if owner_role:
            issue.assigned_role = owner_role
        if assigned_to and issue.assigned_to_id is None:
            issue.assigned_to = assigned_to
        issue.save()
        _decision(
            issue,
            IntegrityIssueDecision.DecisionType.UPDATED,
            actor=actor,
            run=run,
            previous_status=before["status"],
            new_status=issue.status,
            previous_severity=previous_severity,
            new_severity=issue.severity,
            notes="Issue seen again during integrity scan.",
        )
        _audit("integrity issue updated", issue, actor=actor, before_state=before, after_state={"occurrence_count": issue.occurrence_count, "severity": issue.severity})
        return issue, False

    issue = IntegrityIssue.objects.create(
        issue_reference=integrity_reference("FPF-INT-ISSUE"),
        integrity_run=run,
        check_definition=check_definition,
        fund=fund,
        category=category,
        severity=severity,
        status=IntegrityIssue.Status.OPEN,
        title=title,
        description=description,
        related_object_type=related_type,
        related_object_id=related_id,
        related_reference=related_reference or related_label,
        evidence_summary=evidence_summary,
        suggested_resolution=suggested_resolution or check_definition.remediation_hint,
        duplicate_key=duplicate_key,
        assigned_role=owner_role,
        assigned_to=assigned_to,
    )
    _decision(
        issue,
        IntegrityIssueDecision.DecisionType.CREATED,
        actor=actor,
        run=run,
        new_status=issue.status,
        new_severity=issue.severity,
        notes="Issue created by integrity scan.",
    )
    _audit("integrity issue created", issue, actor=actor, after_state={"severity": issue.severity, "status": issue.status})
    policy = get_integrity_policy(fund)
    if severity == IntegritySeverity.CRITICAL and policy.notify_on_critical_issue:
        _safe_integrity_notification(
            "integrity_critical_issue",
            recipient_user=assigned_to,
            actor=actor,
            related_object=issue,
            context={"issue_reference": issue.issue_reference, "title": issue.title, "severity": issue.get_severity_display()},
        )
    return issue, True


def _require_issue_manage(actor, issue):
    if not can_manage_integrity_issue(actor, issue):
        raise PermissionDenied("You do not have permission to update this integrity issue.")


@transaction.atomic
def resolve_integrity_issue(issue, actor, notes):
    _require_issue_manage(actor, issue)
    if not (notes or "").strip():
        raise ValidationError("Resolving an integrity issue requires notes.")
    issue = IntegrityIssue.objects.select_for_update().get(pk=issue.pk)
    before = {"status": issue.status}
    previous_status = issue.status
    issue.status = IntegrityIssue.Status.RESOLVED
    issue.resolved_by = actor
    issue.resolved_at = timezone.now()
    issue.resolution_notes = notes
    issue.save(update_fields=["status", "resolved_by", "resolved_at", "resolution_notes", "updated_at"])
    _decision(issue, IntegrityIssueDecision.DecisionType.RESOLVED, actor=actor, previous_status=previous_status, new_status=issue.status, notes=notes)
    _audit("integrity issue resolved", issue, actor=actor, before_state=before, after_state={"status": issue.status})
    _safe_integrity_notification("integrity_issue_resolved", recipient_user=issue.assigned_to, actor=actor, related_object=issue, context={"issue_reference": issue.issue_reference})
    return issue


@transaction.atomic
def accept_integrity_issue_risk(issue, actor, reason, governance_decision=None):
    _require_issue_manage(actor, issue)
    if not (reason or "").strip():
        raise ValidationError("Accepting integrity risk requires a reason.")
    issue = IntegrityIssue.objects.select_for_update().get(pk=issue.pk)
    policy = get_integrity_policy(issue.fund)
    if issue.severity == IntegritySeverity.CRITICAL:
        if policy.require_founder_admin_to_accept_critical_issue and not is_integrity_founder_admin(actor):
            raise PermissionDenied("Founder Admin is required to accept critical integrity risk.")
        if policy.require_governance_decision_for_accepted_critical_issue and governance_decision is None:
            raise ValidationError("Critical accepted risk requires a linked governance decision.")
    previous_status = issue.status
    issue.status = IntegrityIssue.Status.ACCEPTED_RISK
    issue.accepted_by = actor
    issue.accepted_at = timezone.now()
    issue.acceptance_reason = reason
    issue.linked_governance_decision = governance_decision
    issue.save(update_fields=["status", "accepted_by", "accepted_at", "acceptance_reason", "linked_governance_decision", "updated_at"])
    _decision(
        issue,
        IntegrityIssueDecision.DecisionType.ACCEPTED_RISK,
        actor=actor,
        previous_status=previous_status,
        new_status=issue.status,
        reason=reason,
        governance_decision=governance_decision,
    )
    if governance_decision:
        _decision(issue, IntegrityIssueDecision.DecisionType.GOVERNANCE_LINKED, actor=actor, reason=reason, governance_decision=governance_decision)
    _audit("integrity risk accepted", issue, actor=actor, reason=reason, after_state={"status": issue.status})
    _safe_integrity_notification("integrity_risk_accepted", recipient_user=issue.assigned_to, actor=actor, related_object=issue, context={"issue_reference": issue.issue_reference})
    return issue


@transaction.atomic
def mark_integrity_issue_false_positive(issue, actor, notes):
    _require_issue_manage(actor, issue)
    if not (notes or "").strip():
        raise ValidationError("Marking false positive requires notes.")
    issue = IntegrityIssue.objects.select_for_update().get(pk=issue.pk)
    previous_status = issue.status
    issue.status = IntegrityIssue.Status.FALSE_POSITIVE
    issue.resolution_notes = notes
    issue.resolved_by = actor
    issue.resolved_at = timezone.now()
    issue.save(update_fields=["status", "resolution_notes", "resolved_by", "resolved_at", "updated_at"])
    _decision(issue, IntegrityIssueDecision.DecisionType.MARKED_FALSE_POSITIVE, actor=actor, previous_status=previous_status, new_status=issue.status, notes=notes)
    _audit("integrity issue false positive", issue, actor=actor, reason=notes)
    return issue


@transaction.atomic
def defer_integrity_issue(issue, actor, deferred_until, reason):
    _require_issue_manage(actor, issue)
    if not deferred_until:
        raise ValidationError("A deferred-until date is required.")
    if not (reason or "").strip():
        raise ValidationError("Deferring an integrity issue requires a reason.")
    issue = IntegrityIssue.objects.select_for_update().get(pk=issue.pk)
    previous_status = issue.status
    issue.status = IntegrityIssue.Status.DEFERRED
    issue.deferred_until = deferred_until
    issue.resolution_notes = reason
    issue.save(update_fields=["status", "deferred_until", "resolution_notes", "updated_at"])
    _decision(issue, IntegrityIssueDecision.DecisionType.DEFERRED, actor=actor, previous_status=previous_status, new_status=issue.status, reason=reason)
    _audit("integrity issue deferred", issue, actor=actor, reason=reason)
    return issue


@transaction.atomic
def assign_integrity_issue(issue, actor, assigned_to=None, assigned_role=None, notes=""):
    _require_issue_manage(actor, issue)
    issue = IntegrityIssue.objects.select_for_update().get(pk=issue.pk)
    previous_status = issue.status
    issue.assigned_to = assigned_to
    issue.assigned_role = assigned_role or issue.assigned_role
    if issue.status == IntegrityIssue.Status.OPEN:
        issue.status = IntegrityIssue.Status.IN_REVIEW
    issue.save(update_fields=["assigned_to", "assigned_role", "status", "updated_at"])
    _decision(issue, IntegrityIssueDecision.DecisionType.ASSIGNED, actor=actor, previous_status=previous_status, new_status=issue.status, notes=notes)
    _audit("integrity issue assigned", issue, actor=actor, after_state={"assigned_to": getattr(assigned_to, "email", ""), "assigned_role": issue.assigned_role})
    _safe_integrity_notification("integrity_issue_assigned", recipient_user=assigned_to, actor=actor, related_object=issue, context={"issue_reference": issue.issue_reference})
    return issue


@transaction.atomic
def reopen_integrity_issue(issue, actor, reason):
    _require_issue_manage(actor, issue)
    if not (reason or "").strip():
        raise ValidationError("Reopening an integrity issue requires a reason.")
    issue = IntegrityIssue.objects.select_for_update().get(pk=issue.pk)
    previous_status = issue.status
    issue.status = IntegrityIssue.Status.OPEN
    issue.resolved_at = None
    issue.resolved_by = None
    issue.accepted_at = None
    issue.accepted_by = None
    issue.deferred_until = None
    issue.save(update_fields=["status", "resolved_at", "resolved_by", "accepted_at", "accepted_by", "deferred_until", "updated_at"])
    _decision(issue, IntegrityIssueDecision.DecisionType.REOPENED, actor=actor, previous_status=previous_status, new_status=issue.status, reason=reason)
    _audit("integrity issue reopened", issue, actor=actor, reason=reason)
    return issue


def ensure_integrity_allows_workflow(fund, workflow, actor=None):
    policy = get_integrity_policy(fund)
    field_name = WORKFLOW_BLOCK_POLICY_FIELDS.get(workflow)
    if not field_name or not getattr(policy, field_name, False):
        return True
    blocking = IntegrityIssue.objects.filter(
        Q(fund=fund) | Q(fund__isnull=True),
        severity=IntegritySeverity.CRITICAL,
        status__in=ACTIVE_BLOCKING_STATUSES,
    ).order_by("issue_reference")
    if not blocking.exists():
        return True
    refs = ", ".join(blocking.values_list("issue_reference", flat=True)[:8])
    _safe_integrity_notification(
        "integrity_workflow_blocked",
        actor=actor,
        related_object=blocking.first(),
        context={"workflow": workflow, "issue_references": refs},
    )
    raise ValidationError(f"Workflow blocked by unresolved critical integrity issue(s): {refs}")


def _issue_for(definition, title, related_object=None, fund=None, run=None, severity=None, description="", evidence_summary="", suggested_resolution="", duplicate_key=None, actor=None):
    return create_or_update_integrity_issue(
        check_definition=definition,
        title=title,
        description=description or definition.description,
        severity=severity or definition.default_severity,
        category=definition.category,
        fund=fund,
        run=run,
        related_object=related_object,
        evidence_summary=evidence_summary,
        suggested_resolution=suggested_resolution or definition.remediation_hint,
        duplicate_key=duplicate_key,
        actor=actor,
    )


def _check_ledger_posted_without_reference(definition, run, fund, actor):
    qs = LedgerTransaction.objects.filter(status=LedgerTransaction.Status.POSTED).filter(Q(transaction_reference="") | Q(transaction_reference__isnull=True))
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Posted ledger transaction missing reference", tx, tx.fund, run, actor=actor) for tx in qs[:50]]


def _check_ledger_contribution_without_member_account(definition, run, fund, actor):
    qs = LedgerTransaction.objects.filter(status=LedgerTransaction.Status.POSTED, transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION, member__isnull=True)
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Posted contribution ledger entry missing member account", tx, tx.fund, run, actor=actor) for tx in qs[:50]]


def _check_members_active_without_member_account(definition, run, fund, actor):
    qs = MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).exclude(member_accounts__fund=fund if fund else None).distinct()
    if fund is None:
        qs = MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).annotate(account_count=Count("member_accounts")).filter(account_count=0)
    return [_issue_for(definition, "Active member missing member account", profile, fund, run, actor=actor) for profile in qs[:50]]


def _check_contributions_paid_without_ledger(definition, run, fund, actor):
    qs = ContributionSchedule.objects.filter(status=ContributionSchedule.Status.PAID, linked_ledger_transactions__isnull=True)
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Paid contribution schedule missing ledger link", schedule, schedule.fund, run, actor=actor) for schedule in qs.distinct()[:50]]


def _check_contributions_overdue_pending(definition, run, fund, actor):
    qs = ContributionSchedule.objects.filter(status=ContributionSchedule.Status.PENDING, due_date__lt=timezone.localdate())
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Pending contribution schedule overdue", schedule, schedule.fund, run, actor=actor) for schedule in qs[:50]]


def _check_bank_unreconciled_line(definition, run, fund, actor):
    qs = BankStatementLine.objects.filter(match_status=BankStatementLine.MatchStatus.UNMATCHED)
    if fund:
        qs = qs.filter(bank_account__fund=fund)
    return [_issue_for(definition, "Unmatched bank statement line", line, line.bank_account.fund, run, actor=actor) for line in qs.select_related("bank_account")[:50]]


def _check_bank_reconciliation_discrepancy(definition, run, fund, actor):
    qs = Reconciliation.objects.filter(status=Reconciliation.Status.DISCREPANCY)
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Bank reconciliation discrepancy", reconciliation, reconciliation.fund, run, actor=actor) for reconciliation in qs[:50]]


def _check_monthly_close_closed_without_snapshots(definition, run, fund, actor):
    qs = MonthlyValuation.objects.filter(close_status=MonthlyValuation.CloseStatus.CLOSED).annotate(snapshot_count=Count("member_snapshots")).filter(snapshot_count=0)
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Closed monthly valuation missing member snapshots", valuation, valuation.fund, run, actor=actor) for valuation in qs[:50]]


def _check_monthly_close_closed_without_checklist_review(definition, run, fund, actor):
    qs = MonthlyValuation.objects.filter(close_status=MonthlyValuation.CloseStatus.CLOSED).filter(
        Q(checklist__isnull=True)
        | Q(checklist__ledger_reviewed=False)
        | Q(checklist__audit_log_reviewed=False)
        | Q(checklist__member_snapshots_generated=False)
    )
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Closed month missing completed checklist", valuation, valuation.fund, run, actor=actor) for valuation in qs.distinct()[:50]]


def _check_statements_missing_for_closed_month(definition, run, fund, actor):
    qs = MonthlyValuation.objects.filter(close_status=MonthlyValuation.CloseStatus.CLOSED).annotate(
        snapshot_count=Count("member_snapshots", distinct=True),
        statement_count=Count("member_statements", filter=~Q(member_statements__status=MemberMonthlyStatement.Status.VOIDED), distinct=True),
    )
    if fund:
        qs = qs.filter(fund=fund)
    issues = []
    for valuation in qs[:50]:
        if valuation.snapshot_count > 0 and valuation.statement_count < valuation.snapshot_count:
            issues.append(_issue_for(definition, "Closed month missing member statements", valuation, valuation.fund, run, actor=actor))
    return issues


def _check_statements_published_without_pdf(definition, run, fund, actor):
    qs = MemberMonthlyStatement.objects.filter(status=MemberMonthlyStatement.Status.PUBLISHED).filter(Q(pdf_file="") | Q(pdf_file__isnull=True))
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Published statement missing PDF", statement, statement.fund, run, actor=actor) for statement in qs[:50]]


def _check_withdrawal_execution_completed_without_evidence(definition, run, fund, actor):
    qs = WithdrawalExecution.objects.filter(status=WithdrawalExecution.Status.COMPLETED).exclude(payment_evidence__verification_status="verified")
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Completed withdrawal execution missing verified evidence", execution, execution.fund, run, actor=actor) for execution in qs.distinct()[:50]]


def _check_investments_active_without_valuation(definition, run, fund, actor):
    qs = InvestmentAsset.objects.filter(status=InvestmentAsset.Status.ACTIVE).exclude(valuations__status=InvestmentValuation.Status.APPROVED)
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Active investment asset missing approved valuation", asset, asset.fund, run, actor=actor) for asset in qs.distinct()[:50]]


def _check_investments_posted_transaction_without_ledger(definition, run, fund, actor):
    qs = InvestmentTransaction.objects.filter(status=InvestmentTransaction.Status.POSTED, linked_ledger_transaction__isnull=True)
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Posted investment transaction missing ledger link", txn, txn.fund, run, actor=actor) for txn in qs[:50]]


def _check_investment_risk_open_critical_breach(definition, run, fund, actor):
    qs = InvestmentRiskCheck.objects.filter(status=InvestmentRiskCheck.Status.OPEN, severity=InvestmentRiskCheck.Severity.CRITICAL)
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Open critical investment risk breach", check, check.fund, run, actor=actor) for check in qs[:50]]


def _check_notifications_failed_notifications(definition, run, fund, actor):
    qs = NotificationMessage.objects.filter(status=NotificationMessage.Status.FAILED)
    return [_issue_for(definition, "Failed notification message", message, fund, run, actor=actor, duplicate_key=f"{definition.check_code}:{message.pk}") for message in qs[:50]]


def _check_security_privileged_without_2fa(definition, run, fund, actor):
    policy = SecurityPolicySetting.objects.first()
    if policy and not policy.require_2fa_for_privileged_roles:
        return []
    privileged_roles = Role.objects.filter(Q(is_privileged=True) | Q(name__in=["Founder Admin", "Treasurer", "Secretary", "Auditor", "Loans Officer", "Investment Officer"]))
    qs = get_user_model().objects.filter(is_active=True, profile__role__in=privileged_roles).filter(Q(two_factor__isnull=True) | Q(two_factor__is_enabled=False)).distinct()
    if getattr(settings, "SECURITY_DEVELOPMENT_2FA_BYPASS", False):
        qs = qs.exclude(is_superuser=True)
    return [_issue_for(definition, "Privileged user missing enabled 2FA", user, fund, run, actor=actor) for user in qs[:50]]


def _check_security_active_lockout(definition, run, fund, actor):
    qs = AccountLockout.objects.filter(locked_until__gt=timezone.now())
    return [_issue_for(definition, "Active account lockout", lockout, fund, run, actor=actor) for lockout in qs[:50]]


def _check_backups_operations_stale_backup(definition, run, fund, actor):
    policy = get_integrity_policy(fund)
    cutoff = timezone.now() - timedelta(hours=policy.stale_check_critical_hours)
    qs = BackupRecord.objects.filter(backup_type__in=[BackupRecord.BackupType.DATABASE, BackupRecord.BackupType.FULL], status__in=[BackupRecord.Status.VERIFIED, BackupRecord.Status.RESTORED_TESTED]).order_by("-verified_at", "-completed_at", "-created_at")
    latest = qs.first()
    if latest and (latest.verified_at or latest.completed_at or latest.created_at) >= cutoff:
        return []
    title = "Missing verified backup" if latest is None else "Stale verified backup"
    return [_issue_for(definition, title, latest, fund, run, actor=actor, duplicate_key=f"{definition.check_code}:global")]


def _check_loans_active_without_schedule(definition, run, fund, actor):
    qs = LoanAccount.objects.filter(status=LoanAccount.Status.ACTIVE).annotate(schedule_count=Count("repayment_schedules")).filter(schedule_count=0)
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Active loan account missing repayment schedule", loan, loan.fund, run, actor=actor) for loan in qs[:50]]


def _check_loans_active_without_disbursement_ledger(definition, run, fund, actor):
    qs = LoanAccount.objects.filter(status=LoanAccount.Status.ACTIVE, linked_disbursement_ledger_transaction__isnull=True)
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Active loan account missing disbursement ledger", loan, loan.fund, run, actor=actor) for loan in qs[:50]]


def _check_loan_controls_overdue_without_arrears(definition, run, fund, actor):
    qs = LoanRepaymentSchedule.objects.filter(status=LoanRepaymentSchedule.Status.OVERDUE).exclude(arrears_records__status__in=[LoanArrearsRecord.Status.OPEN, LoanArrearsRecord.Status.PARTIALLY_RESOLVED])
    if fund:
        qs = qs.filter(loan_account__fund=fund)
    return [_issue_for(definition, "Overdue loan schedule missing arrears record", schedule, schedule.loan_account.fund, run, actor=actor) for schedule in qs.select_related("loan_account")[:50]]


def _check_distributions_posted_without_ledger(definition, run, fund, actor):
    qs = DistributionDeclaration.objects.filter(status__in=[DistributionDeclaration.Status.POSTED, DistributionDeclaration.Status.PAYMENT_IN_PROGRESS, DistributionDeclaration.Status.COMPLETED], linked_ledger_transaction__isnull=True)
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Posted distribution missing ledger link", declaration, declaration.fund, run, actor=actor) for declaration in qs[:50]]


def _check_reporting_exports_completed_pack_missing_manifest(definition, run, fund, actor):
    qs = ExportPack.objects.filter(status__in=[ExportPack.Status.COMPLETED, ExportPack.Status.DOWNLOADED]).filter(Q(manifest__isnull=True) | Q(disclaimer_text=""))
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Completed export pack missing manifest/disclaimer", pack, pack.fund, run, actor=actor) for pack in qs[:50]]


def _check_performance_published_with_warnings(definition, run, fund, actor):
    qs = PortfolioPerformancePeriod.objects.filter(status=PortfolioPerformancePeriod.Status.PUBLISHED, warnings__isnull=False, warnings__accepted_at__isnull=True)
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Published performance period with unresolved warnings", period, period.fund, run, actor=actor) for period in qs.distinct()[:50]]


def _check_governance_accepted_risk_without_governance(definition, run, fund, actor):
    qs = IntegrityIssue.objects.filter(status=IntegrityIssue.Status.ACCEPTED_RISK, severity=IntegritySeverity.CRITICAL, linked_governance_decision__isnull=True)
    if fund:
        qs = qs.filter(Q(fund=fund) | Q(fund__isnull=True))
    return [_issue_for(definition, "Accepted critical risk missing governance link", issue, issue.fund or fund, run, actor=actor, duplicate_key=f"{definition.check_code}:{issue.issue_reference}") for issue in qs[:50]]


def _check_onboarding_application_approved_without_profile(definition, run, fund, actor):
    try:
        from .models import MembershipApplication
    except ImportError:
        return []
    qs = MembershipApplication.objects.filter(status=MembershipApplication.Status.APPROVED).filter(Q(converted_member__isnull=True) | ~Q(converted_member__status=MemberProfile.Status.ACTIVE))
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Approved application missing active member profile", application, application.fund, run, actor=actor) for application in qs[:50]]


def _check_withdrawals_approved_without_execution(definition, run, fund, actor):
    try:
        from .models import WithdrawalRequest
    except ImportError:
        return []
    qs = WithdrawalRequest.objects.filter(status="approved").annotate(execution_count=Count("executions")).filter(execution_count=0)
    if fund:
        qs = qs.filter(fund=fund)
    return [_issue_for(definition, "Approved withdrawal request missing execution record", request, request.fund, run, actor=actor) for request in qs[:50]]


CHECK_HANDLERS = {
    "ledger.posted_without_reference": _check_ledger_posted_without_reference,
    "ledger.contribution_without_member_account": _check_ledger_contribution_without_member_account,
    "members.active_without_member_account": _check_members_active_without_member_account,
    "contributions.paid_without_ledger": _check_contributions_paid_without_ledger,
    "contributions.overdue_pending": _check_contributions_overdue_pending,
    "bank.unreconciled_line": _check_bank_unreconciled_line,
    "bank.reconciliation_discrepancy": _check_bank_reconciliation_discrepancy,
    "monthly_close.closed_without_snapshots": _check_monthly_close_closed_without_snapshots,
    "monthly_close.closed_without_checklist_review": _check_monthly_close_closed_without_checklist_review,
    "statements.missing_for_closed_month": _check_statements_missing_for_closed_month,
    "statements.published_without_pdf": _check_statements_published_without_pdf,
    "withdrawals.approved_without_execution": _check_withdrawals_approved_without_execution,
    "withdrawal_execution.completed_without_evidence": _check_withdrawal_execution_completed_without_evidence,
    "governance.accepted_risk_without_governance": _check_governance_accepted_risk_without_governance,
    "onboarding.application_approved_without_profile": _check_onboarding_application_approved_without_profile,
    "security.privileged_without_2fa": _check_security_privileged_without_2fa,
    "security.active_lockout": _check_security_active_lockout,
    "backups_operations.stale_backup": _check_backups_operations_stale_backup,
    "investments.active_without_valuation": _check_investments_active_without_valuation,
    "investments.posted_transaction_without_ledger": _check_investments_posted_transaction_without_ledger,
    "investment_risk.open_critical_breach": _check_investment_risk_open_critical_breach,
    "performance.published_with_warnings": _check_performance_published_with_warnings,
    "notifications.failed_notifications": _check_notifications_failed_notifications,
    "loans.active_without_schedule": _check_loans_active_without_schedule,
    "loans.active_without_disbursement_ledger": _check_loans_active_without_disbursement_ledger,
    "loan_controls.overdue_without_arrears": _check_loan_controls_overdue_without_arrears,
    "distributions.posted_without_ledger": _check_distributions_posted_without_ledger,
    "reporting_exports.completed_pack_missing_manifest": _check_reporting_exports_completed_pack_missing_manifest,
}


def _increment_run_counts(run, definition, results):
    run.total_checks += 1
    created = sum(1 for _, was_created in results if was_created)
    updated = sum(1 for _, was_created in results if not was_created)
    run.open_issues_created += created
    run.open_issues_updated += updated
    if not results:
        run.passed_checks += 1
        return
    severity_order = {
        IntegritySeverity.INFO: 0,
        IntegritySeverity.WARNING: 1,
        IntegritySeverity.HIGH: 2,
        IntegritySeverity.CRITICAL: 3,
    }
    highest = max((issue.severity for issue, _ in results), key=lambda value: severity_order.get(value, 0))
    if highest == IntegritySeverity.CRITICAL:
        run.critical_checks += 1
    elif highest == IntegritySeverity.HIGH:
        run.high_checks += 1
    elif highest == IntegritySeverity.WARNING:
        run.warning_checks += 1
    else:
        run.passed_checks += 1


def _run_integrity_definitions(definitions, run, fund, actor):
    for definition in definitions:
        handler = CHECK_HANDLERS.get(definition.check_code)
        if handler is None:
            run.total_checks += 1
            run.passed_checks += 1
            continue
        try:
            results = handler(definition, run, fund, actor) or []
            _increment_run_counts(run, definition, results)
        except Exception as exc:
            run.total_checks += 1
            run.failed_checks += 1
            create_or_update_integrity_issue(
                check_definition=definition,
                title=f"Integrity check failed: {definition.name}",
                description=str(exc),
                severity=IntegritySeverity.HIGH,
                category=definition.category,
                fund=fund,
                run=run,
                duplicate_key=f"check-failed:{definition.check_code}",
                actor=actor,
            )
    run.save(
        update_fields=[
            "total_checks",
            "passed_checks",
            "warning_checks",
            "high_checks",
            "critical_checks",
            "failed_checks",
            "open_issues_created",
            "open_issues_updated",
            "updated_at",
        ]
    )
    return run


def run_full_integrity_check(fund=None, actor=None):
    seed_integrity_check_definitions(actor=actor)
    run = create_integrity_run(IntegrityRun.RunType.FULL, fund=fund, actor=actor)
    try:
        definitions = IntegrityCheckDefinition.objects.filter(enabled=True).order_by("category", "check_code")
        _run_integrity_definitions(definitions, run, fund, actor)
        return complete_integrity_run(run, summary=f"Ran {run.total_checks} integrity checks.")
    except Exception as exc:
        return fail_integrity_run(run, exc)


def run_category_integrity_check(category, fund=None, actor=None):
    seed_integrity_check_definitions(actor=actor)
    if category not in IntegrityCategory.values:
        raise ValidationError("Unknown integrity category.")
    run = create_integrity_run(category, fund=fund, actor=actor, parameters={"category": category})
    try:
        definitions = IntegrityCheckDefinition.objects.filter(enabled=True, category=category).order_by("check_code")
        _run_integrity_definitions(definitions, run, fund, actor)
        return complete_integrity_run(run, summary=f"Ran {run.total_checks} {category} integrity checks.")
    except Exception as exc:
        return fail_integrity_run(run, exc)


def get_integrity_dashboard_summary(fund=None):
    issue_qs = IntegrityIssue.objects.all()
    if fund:
        issue_qs = issue_qs.filter(Q(fund=fund) | Q(fund__isnull=True))
    active_qs = issue_qs.filter(status__in=ACTIVE_BLOCKING_STATUSES)
    latest_run = IntegrityRun.objects.filter(Q(fund=fund) | Q(fund__isnull=True)).order_by("-started_at").first() if fund else IntegrityRun.objects.order_by("-started_at").first()
    policy = get_integrity_policy(fund)
    stale_warning = False
    stale_critical = False
    if latest_run:
        age_hours = (timezone.now() - latest_run.started_at).total_seconds() / 3600
        stale_warning = age_hours > policy.stale_check_warning_hours
        stale_critical = age_hours > policy.stale_check_critical_hours
    else:
        stale_warning = True
        stale_critical = True
    return {
        "policy": policy,
        "latest_run": latest_run,
        "open_total": active_qs.count(),
        "open_info": active_qs.filter(severity=IntegritySeverity.INFO).count(),
        "open_warning": active_qs.filter(severity=IntegritySeverity.WARNING).count(),
        "open_high": active_qs.filter(severity=IntegritySeverity.HIGH).count(),
        "open_critical": active_qs.filter(severity=IntegritySeverity.CRITICAL).count(),
        "by_category": list(active_qs.values("category").annotate(count=Count("id")).order_by("category")),
        "stale_warning": stale_warning,
        "stale_critical": stale_critical,
        "failed_notifications": NotificationMessage.objects.filter(status=NotificationMessage.Status.FAILED).count(),
    }


def export_integrity_report(fund=None, filters=None, actor=None):
    if actor is not None and not can_export_integrity_reports(actor):
        raise PermissionDenied("You do not have permission to export integrity reports.")
    filters = filters or {}
    report_type = filters.get("report_type") or filters.get("report") or "issues"
    output = StringIO()
    writer = csv.writer(output)
    if report_type == "runs":
        writer.writerow(["Reference", "Fund", "Type", "Status", "Started", "Completed", "Checks", "Created", "Updated", "Summary"])
        qs = IntegrityRun.objects.all()
        if fund:
            qs = qs.filter(Q(fund=fund) | Q(fund__isnull=True))
        for run in qs.select_related("fund")[:1000]:
            writer.writerow([run.run_reference, run.fund.name if run.fund else "Global", run.get_run_type_display(), run.get_status_display(), run.started_at, run.completed_at, run.total_checks, run.open_issues_created, run.open_issues_updated, run.summary])
        filename = "integrity-runs.csv"
    elif report_type == "checks":
        writer.writerow(["Code", "Name", "Category", "Severity", "Enabled", "Owner Role", "Remediation"])
        for definition in IntegrityCheckDefinition.objects.order_by("category", "check_code"):
            writer.writerow([definition.check_code, definition.name, definition.get_category_display(), definition.get_default_severity_display(), definition.enabled, definition.owner_role, definition.remediation_hint])
        filename = "integrity-checks.csv"
    else:
        writer.writerow(["Reference", "Fund", "Category", "Severity", "Status", "Title", "Owner Role", "Assigned To", "Detected", "Last Seen", "Related", "Resolution", "Governance Decision"])
        qs = IntegrityIssue.objects.all()
        if fund:
            qs = qs.filter(Q(fund=fund) | Q(fund__isnull=True))
        status = filters.get("status")
        severity = filters.get("severity")
        category = filters.get("category")
        if status:
            qs = qs.filter(status=status)
        if severity:
            qs = qs.filter(severity=severity)
        if category:
            qs = qs.filter(category=category)
        for issue in qs.select_related("fund", "assigned_to", "linked_governance_decision")[:5000]:
            writer.writerow([
                issue.issue_reference,
                issue.fund.name if issue.fund else "Global",
                issue.get_category_display(),
                issue.get_severity_display(),
                issue.get_status_display(),
                issue.title,
                issue.assigned_role,
                issue.assigned_to.email if issue.assigned_to else "",
                issue.detected_at,
                issue.last_seen_at,
                issue.related_reference,
                issue.resolution_notes or issue.acceptance_reason,
                issue.linked_governance_decision.decision_reference if issue.linked_governance_decision else "",
            ])
        filename = "integrity-issues.csv"
    response = HttpResponse(output.getvalue(), content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    _audit("integrity report exported", fund or IntegrityCheckDefinition(), actor=actor, after_state={"report_type": report_type})
    return response


def reconcile_all(actor=None, fund=None):
    if actor is not None and not can_run_integrity(actor):
        raise PermissionDenied("You do not have permission to run reconciliation checks.")
    categories = [
        IntegrityCategory.LEDGER,
        IntegrityCategory.CONTRIBUTIONS,
        IntegrityCategory.BANK_RECONCILIATION,
        IntegrityCategory.MONTHLY_CLOSE,
        IntegrityCategory.STATEMENTS,
        IntegrityCategory.WITHDRAWAL_EXECUTIONS,
        IntegrityCategory.INVESTMENTS,
        IntegrityCategory.INVESTMENT_RISK,
        IntegrityCategory.LOANS,
        IntegrityCategory.LOAN_CONTROLS,
        IntegrityCategory.DISTRIBUTIONS,
        IntegrityCategory.REPORTING_EXPORTS,
    ]
    runs = [run_category_integrity_check(category, fund=fund, actor=actor) for category in categories]
    return {"runs": runs, "summary": get_integrity_dashboard_summary(fund)}
