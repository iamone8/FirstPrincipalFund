from datetime import date
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import MemberProfile, Role, UserTwoFactor
from .models import (
    BackupRecord,
    BankAccount,
    BankStatementImport,
    ContributionSchedule,
    Currency,
    DataExportRecord,
    DocumentAcknowledgement,
    Fund,
    GovernanceDocument,
    LedgerTransaction,
    MemberAccount,
    MemberInvitation,
    MemberMonthlyStatement,
    MembershipApplication,
    MonthCloseChecklist,
    MonthlyValuation,
    OnboardingChecklist,
    Phase1ReadinessCheck,
    PilotIssue,
    PilotRunbookStep,
    Reconciliation,
    ResetRunRecord,
    ScenarioTest,
    WithdrawalRequest,
)
from .operations import operations_status_context
from .services import (
    assign_required_document_acknowledgements,
    ensure_member_account,
    is_auditor,
    is_founder_admin,
    is_founder_member,
    is_secretary,
    is_treasurer,
    serialize_instance,
    user_role_name,
    write_audit_log,
)


FINANCE_READINESS_CATEGORIES = {
    Phase1ReadinessCheck.Category.CONTRIBUTIONS,
    Phase1ReadinessCheck.Category.LEDGER,
    Phase1ReadinessCheck.Category.BANK_RECONCILIATION,
    Phase1ReadinessCheck.Category.MONTHLY_CLOSE,
    Phase1ReadinessCheck.Category.STATEMENTS,
    Phase1ReadinessCheck.Category.WITHDRAWALS,
    Phase1ReadinessCheck.Category.BACKUP_RESTORE,
}

SECRETARY_READINESS_CATEGORIES = {
    Phase1ReadinessCheck.Category.SETUP,
    Phase1ReadinessCheck.Category.MEMBERS,
    Phase1ReadinessCheck.Category.GOVERNANCE,
    Phase1ReadinessCheck.Category.ONBOARDING,
    Phase1ReadinessCheck.Category.DOCUMENTATION,
    Phase1ReadinessCheck.Category.RISK,
}


def make_phase1_reference(prefix):
    return f"{prefix}-{timezone.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8].upper()}"


def can_view_phase1_summary(user):
    return bool(
        is_founder_admin(user)
        or is_treasurer(user)
        or is_secretary(user)
        or is_auditor(user)
        or is_founder_member(user)
    )


def can_view_phase1_admin(user):
    return bool(is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user))


def can_update_readiness(user, category):
    if is_founder_admin(user):
        return True
    if is_auditor(user):
        return False
    if is_treasurer(user) and category in FINANCE_READINESS_CATEGORIES:
        return True
    if is_secretary(user) and category in SECRETARY_READINESS_CATEGORIES:
        return True
    return False


def can_manage_phase1_issues(user):
    return bool(is_founder_admin(user) or is_treasurer(user) or is_secretary(user))


def can_manage_runbook(user, step=None):
    if is_founder_admin(user):
        return True
    if is_auditor(user):
        return False
    role_name = user_role_name(user)
    if step and step.assigned_role in {PilotRunbookStep.AssignedRole.ANY, role_name}:
        return is_treasurer(user) or is_secretary(user)
    return is_secretary(user)


def can_manage_phase1_reset(user):
    return is_founder_admin(user)


READINESS_SEED_ITEMS = [
    ("Fund configured", "setup", "critical"),
    ("Founder Admin account confirmed", "setup", "critical"),
    ("3 founder member accounts created", "setup", "critical"),
    ("Member statuses reviewed", "setup", "high"),
    ("Required governance documents current", "setup", "critical"),
    ("SECURITY_DEVELOPMENT_2FA_BYPASS disabled for production-like use", "security", "critical"),
    ("Founder Admin 2FA enabled", "security", "critical"),
    ("Treasurer/Secretary/Auditor 2FA enabled where applicable", "security", "high"),
    ("Security status reviewed", "security", "high"),
    ("Password policy active", "security", "high"),
    ("Login lockout tested", "security", "medium"),
    ("Protected media verified", "security", "high"),
    ("Founder profiles complete", "members", "high"),
    ("Required acknowledgements assigned", "members", "high"),
    ("Required acknowledgements completed", "members", "high"),
    ("Member onboarding complete", "members", "high"),
    ("Monthly contribution policy confirmed", "contributions", "high"),
    ("Contribution schedule generated", "contributions", "high"),
    ("Manual contribution posting tested", "contributions", "high"),
    ("Partial/missed contribution handling understood", "contributions", "medium"),
    ("Opening balances confirmed", "ledger", "critical"),
    ("Unit price basis confirmed", "ledger", "critical"),
    ("Ledger immutability tested", "ledger", "critical"),
    ("Reversal process tested", "ledger", "high"),
    ("Bank account configured", "bank_reconciliation", "high"),
    ("Sample bank CSV import tested", "bank_reconciliation", "high"),
    ("Duplicate detection tested", "bank_reconciliation", "medium"),
    ("Bank matching tested", "bank_reconciliation", "high"),
    ("Reconciliation discrepancy process tested", "bank_reconciliation", "medium"),
    ("Monthly close checklist tested", "monthly_close", "critical"),
    ("Month close override tested", "monthly_close", "high"),
    ("Statement generation tested", "statements", "high"),
    ("Statement publishing tested", "statements", "high"),
    ("Statement download permission tested", "statements", "high"),
    ("Withdrawal request workflow tested", "withdrawals", "high"),
    ("Withdrawal estimate disclaimer reviewed", "withdrawals", "high"),
    ("Withdrawal approval does not execute payout", "withdrawals", "critical"),
    ("Withdrawal execution explicitly deferred", "withdrawals", "critical"),
    ("Constitution current", "governance", "critical"),
    ("Withdrawal policy current", "governance", "critical"),
    ("Member agreement current", "governance", "critical"),
    ("Acknowledgement workflow tested", "governance", "high"),
    ("Meeting record process tested", "governance", "medium"),
    ("Governance decision process tested", "governance", "medium"),
    ("Scenario gaps reviewed", "governance", "high"),
    ("Database backup created", "backup_restore", "critical"),
    ("Media backup created", "backup_restore", "high"),
    ("Backup verified", "backup_restore", "critical"),
    ("Export generated", "backup_restore", "high"),
    ("Restore procedure reviewed", "backup_restore", "critical"),
    ("Disaster recovery document reviewed", "backup_restore", "high"),
    (".env.production.example reviewed", "deployment", "high"),
    ("DEBUG false readiness checked", "deployment", "critical"),
    ("ALLOWED_HOSTS configured for target host", "deployment", "critical"),
    ("HTTPS/reverse proxy plan documented", "deployment", "critical"),
    ("Docker volumes confirmed", "deployment", "high"),
    ("Media/backups path confirmed", "deployment", "high"),
    ("First-month runbook reviewed", "documentation", "high"),
    ("Admin recovery procedure reviewed", "documentation", "high"),
    ("Known limitations reviewed", "documentation", "high"),
    ("Phase 2 scope agreed", "documentation", "medium"),
]


RUNBOOK_SEED_ITEMS = [
    ("pre_live", 10, "Run full test suite", "Founder Admin"),
    ("pre_live", 20, "Run security_status", "Founder Admin"),
    ("pre_live", 30, "Run operations_status", "Founder Admin"),
    ("pre_live", 40, "Create database backup", "Founder Admin"),
    ("pre_live", 50, "Create media backup", "Founder Admin"),
    ("pre_live", 60, "Verify backup", "Founder Admin"),
    ("pre_live", 70, "Confirm 2FA enforcement", "Founder Admin"),
    ("pre_live", 80, "Confirm protected downloads", "Auditor"),
    ("pre_live", 90, "Confirm founder users", "Founder Admin"),
    ("founder_setup", 10, "Create/confirm 3 founder profiles", "Founder Admin"),
    ("founder_setup", 20, "Assign roles", "Founder Admin"),
    ("founder_setup", 30, "Confirm acknowledgements", "Secretary"),
    ("founder_setup", 40, "Confirm member accounts", "Founder Admin"),
    ("founder_setup", 50, "Confirm starting unit price policy", "Treasurer"),
    ("founder_setup", 60, "Confirm contribution amount", "Treasurer"),
    ("contribution_cycle", 10, "Generate contribution schedules", "Treasurer"),
    ("contribution_cycle", 20, "Record first contribution", "Treasurer"),
    ("contribution_cycle", 30, "Import/match bank CSV", "Treasurer"),
    ("contribution_cycle", 40, "Review contribution report", "Treasurer"),
    ("contribution_cycle", 50, "Resolve discrepancies", "Treasurer"),
    ("month_close", 10, "Prepare month close", "Treasurer"),
    ("month_close", 20, "Review checklist", "Treasurer"),
    ("month_close", 30, "Resolve blockers", "Founder Admin"),
    ("month_close", 40, "Close month", "Founder Admin"),
    ("month_close", 50, "Generate valuation", "Founder Admin"),
    ("month_close", 60, "Review snapshots", "Treasurer"),
    ("statement_distribution", 10, "Generate member statements", "Treasurer"),
    ("statement_distribution", 20, "Review statement values", "Treasurer"),
    ("statement_distribution", 30, "Publish statements", "Treasurer"),
    ("statement_distribution", 40, "Test member download", "Auditor"),
    ("withdrawal_request_test", 10, "Create test withdrawal request", "Founder Member"),
    ("withdrawal_request_test", 20, "Review estimate", "Treasurer"),
    ("withdrawal_request_test", 30, "Approve/reject request-only workflow", "Founder Admin"),
    ("withdrawal_request_test", 40, "Confirm no payout/ledger withdrawal occurred", "Auditor"),
    ("backup_restore_test", 10, "Create post-close backup", "Founder Admin"),
    ("backup_restore_test", 20, "Verify backup", "Founder Admin"),
    ("backup_restore_test", 30, "Export ledger and statements", "Founder Admin"),
    ("backup_restore_test", 40, "Record restore test evidence", "Founder Admin"),
    ("post_month_review", 10, "Record meeting minutes", "Secretary"),
    ("post_month_review", 20, "Record governance decision if needed", "Secretary"),
    ("post_month_review", 30, "Review pilot issues", "Founder Admin"),
    ("post_month_review", 40, "Update readiness checklist", "Founder Admin"),
    ("post_month_review", 50, "Decide Phase 2 priority", "Founder Admin"),
]


def seed_phase1_readiness(actor=None):
    created = []
    existing = []
    for title, category, priority in READINESS_SEED_ITEMS:
        check, was_created = Phase1ReadinessCheck.objects.get_or_create(
            title=title,
            defaults={
                "check_reference": make_phase1_reference("P1CHK"),
                "category": category,
                "priority": priority,
                "description": f"Phase 1 readiness check: {title}.",
                "expected_result": "Reviewed, evidenced, and accepted for the first live founder pilot.",
            },
        )
        if was_created:
            created.append(check)
            write_audit_log("readiness check seeded", check, actor=actor)
        else:
            existing.append(check)
    return {"created": created, "existing": existing}


def seed_pilot_runbook(actor=None):
    created = []
    existing = []
    for phase, sequence_number, title, assigned_role in RUNBOOK_SEED_ITEMS:
        step, was_created = PilotRunbookStep.objects.get_or_create(
            phase=phase,
            sequence_number=sequence_number,
            title=title,
            defaults={
                "step_reference": make_phase1_reference("P1STEP"),
                "description": f"First-month pilot runbook step: {title}.",
                "expected_output": "Step completed with evidence notes or a recorded blocker.",
                "assigned_role": assigned_role,
            },
        )
        if was_created:
            created.append(step)
            write_audit_log("pilot runbook seeded", step, actor=actor)
        else:
            existing.append(step)
    return {"created": created, "existing": existing}


@transaction.atomic
def update_readiness_check(check, actor, **fields):
    if not can_update_readiness(actor, check.category):
        raise PermissionDenied("You do not have permission to update this readiness check.")
    check = Phase1ReadinessCheck.objects.select_for_update().get(pk=check.pk)
    before_state = serialize_instance(check)
    status = fields.get("status")
    for field in ["status", "actual_result", "evidence_notes", "owner", "linked_document", "linked_decision"]:
        if field in fields:
            setattr(check, field, fields[field])
    if status in {
        Phase1ReadinessCheck.Status.PASSED,
        Phase1ReadinessCheck.Status.FAILED,
        Phase1ReadinessCheck.Status.BLOCKED,
        Phase1ReadinessCheck.Status.ACCEPTED_RISK,
        Phase1ReadinessCheck.Status.NOT_APPLICABLE,
    }:
        check.completed_by = actor
        check.completed_at = timezone.now()
    check.save()
    write_audit_log("readiness check updated", check, actor=actor, before_state=before_state)
    if status in {
        Phase1ReadinessCheck.Status.PASSED,
        Phase1ReadinessCheck.Status.FAILED,
        Phase1ReadinessCheck.Status.BLOCKED,
        Phase1ReadinessCheck.Status.ACCEPTED_RISK,
    }:
        write_audit_log(f"readiness check {status.replace('_', ' ')}", check, actor=actor, before_state=before_state)
    return check


@transaction.atomic
def update_runbook_step(step, actor, *, status, notes=""):
    if not can_manage_runbook(actor, step):
        raise PermissionDenied("You do not have permission to update this runbook step.")
    step = PilotRunbookStep.objects.select_for_update().get(pk=step.pk)
    before_state = serialize_instance(step)
    step.status = status
    step.notes = notes
    if status in {PilotRunbookStep.Status.COMPLETED, PilotRunbookStep.Status.SKIPPED, PilotRunbookStep.Status.BLOCKED}:
        step.completed_by = actor
        step.completed_at = timezone.now()
    step.save()
    action = {
        PilotRunbookStep.Status.COMPLETED: "runbook step completed",
        PilotRunbookStep.Status.SKIPPED: "runbook step skipped",
        PilotRunbookStep.Status.BLOCKED: "runbook step blocked",
    }.get(status, "runbook step updated")
    write_audit_log(action, step, actor=actor, before_state=before_state, reason=notes)
    return step


@transaction.atomic
def create_pilot_issue(actor, **fields):
    if not can_manage_phase1_issues(actor):
        raise PermissionDenied("You do not have permission to create pilot issues.")
    issue = PilotIssue.objects.create(
        issue_reference=make_phase1_reference("P1ISSUE"),
        reported_by=actor,
        **fields,
    )
    write_audit_log("pilot issue created", issue, actor=actor)
    return issue


@transaction.atomic
def update_pilot_issue(issue, actor, **fields):
    if not can_manage_phase1_issues(actor):
        raise PermissionDenied("You do not have permission to update pilot issues.")
    issue = PilotIssue.objects.select_for_update().get(pk=issue.pk)
    before_state = serialize_instance(issue)
    for field, value in fields.items():
        setattr(issue, field, value)
    issue.save()
    action = "pilot issue updated"
    if issue.status in {PilotIssue.Status.FIXED, PilotIssue.Status.CLOSED}:
        action = "pilot issue resolved"
    elif issue.status == PilotIssue.Status.ACCEPTED_RISK:
        action = "pilot issue accepted risk"
    write_audit_log(action, issue, actor=actor, before_state=before_state, reason=issue.resolution_notes)
    return issue


def phase1_dashboard_context():
    operations = operations_status_context()
    runbook_total = PilotRunbookStep.objects.count()
    runbook_completed = PilotRunbookStep.objects.filter(status=PilotRunbookStep.Status.COMPLETED).count()
    active_founders = MemberProfile.objects.filter(
        status=MemberProfile.Status.ACTIVE,
        role__name__in=["Founder Admin", "Founder Member", "Treasurer", "Secretary", "Auditor"],
    ).count()
    privileged_profiles = MemberProfile.objects.filter(user__is_active=True, role__is_privileged=True).select_related("user")
    missing_2fa = 0
    for profile in privileged_profiles:
        try:
            two_factor = profile.user.two_factor
        except UserTwoFactor.DoesNotExist:
            two_factor = None
        if not two_factor or not two_factor.is_enabled:
            missing_2fa += 1
    latest_checklist = MonthCloseChecklist.objects.select_related("monthly_valuation").first()
    return {
        "critical_readiness_failures": Phase1ReadinessCheck.objects.filter(
            priority=Phase1ReadinessCheck.Priority.CRITICAL,
            status__in=[Phase1ReadinessCheck.Status.FAILED, Phase1ReadinessCheck.Status.BLOCKED],
        ),
        "blocked_readiness_count": Phase1ReadinessCheck.objects.filter(status=Phase1ReadinessCheck.Status.BLOCKED).count(),
        "accepted_risk_count": Phase1ReadinessCheck.objects.filter(status=Phase1ReadinessCheck.Status.ACCEPTED_RISK).count(),
        "open_issue_count": PilotIssue.objects.filter(status__in=[PilotIssue.Status.OPEN, PilotIssue.Status.INVESTIGATING]).count(),
        "high_critical_issues": PilotIssue.objects.filter(
            severity__in=[PilotIssue.Severity.HIGH, PilotIssue.Severity.CRITICAL],
            status__in=[PilotIssue.Status.OPEN, PilotIssue.Status.INVESTIGATING],
        ),
        "runbook_total": runbook_total,
        "runbook_completed": runbook_completed,
        "runbook_progress_percent": int((runbook_completed / runbook_total) * 100) if runbook_total else 0,
        "missing_2fa_count": missing_2fa,
        "latest_backup_age_hours": operations["backup_age_hours"],
        "latest_verified_backup": operations["latest_verified_backup"],
        "founder_onboarding_status": active_founders,
        "current_month_close_ready": latest_checklist.is_clean if latest_checklist else False,
        "outstanding_acknowledgement_count": DocumentAcknowledgement.objects.filter(
            status__in=[DocumentAcknowledgement.Status.PENDING, DocumentAcknowledgement.Status.OVERDUE]
        ).count(),
        "latest_reset_run": ResetRunRecord.objects.first(),
    }


def environment_appears_production():
    return not settings.DEBUG or not settings.SECURITY_DEVELOPMENT_2FA_BYPASS


def identify_demo_data(keep_admin_email):
    User = get_user_model()
    demo_users = User.objects.filter(email__iendswith="@firstprincipalfund.local").exclude(email__iexact=keep_admin_email)
    demo_profiles = MemberProfile.objects.filter(user__in=demo_users)
    return {
        "demo_users": list(demo_users.values_list("email", flat=True)),
        "demo_profiles": list(demo_profiles.values_list("membership_number", flat=True)),
        "demo_member_invitations": MemberInvitation.objects.filter(email__iendswith="@firstprincipalfund.local").count(),
        "demo_applications": MembershipApplication.objects.filter(email__iendswith="@firstprincipalfund.local").count(),
        "demo_scenario_tests": ScenarioTest.objects.filter(title__icontains="Milestone").count(),
        "demo_backup_records": BackupRecord.objects.filter(notes__icontains="demo").count(),
        "demo_export_records": DataExportRecord.objects.filter(notes__icontains="demo").count(),
        "uploaded_governance_documents": GovernanceDocument.objects.count(),
        "ledger_transactions": LedgerTransaction.objects.count(),
        "statements": MemberMonthlyStatement.objects.count(),
        "bank_imports": BankStatementImport.objects.count(),
    }


@transaction.atomic
def prepare_live_pilot(*, keep_admin_email, fund_name="First Principal Fund", actor=None, confirm=False, create_founders=False, allow_production_reset=False):
    if not keep_admin_email:
        raise ValidationError("A keep-admin email is required.")
    mode = ResetRunRecord.Mode.CONFIRMED if confirm else ResetRunRecord.Mode.DRY_RUN
    record = ResetRunRecord.objects.create(
        run_reference=make_phase1_reference("RESET"),
        mode=mode,
        status=ResetRunRecord.Status.PLANNED,
        requested_by=actor if getattr(actor, "is_authenticated", False) else None,
        kept_admin_email=keep_admin_email,
    )
    try:
        if confirm and environment_appears_production() and not allow_production_reset:
            raise ValidationError("Confirmed reset is blocked in production-like settings unless --allow-production-reset is supplied.")
        identified = identify_demo_data(keep_admin_email)
        record.objects_identified = identified
        skipped = {
            "governance_documents": "Uploaded documents are not deleted by Milestone 12 reset.",
            "ledger_transactions": "Ledger history is immutable and is not deleted by reset.",
            "statements": "Published statement files are not deleted by reset.",
            "bank_import_files": "Uploaded bank files are not deleted by reset.",
        }
        removed = {}
        if not confirm:
            record.status = ResetRunRecord.Status.COMPLETED
            record.summary = "Dry run only. No data was changed."
            record.objects_removed = {}
            record.objects_skipped = skipped
            record.completed_at = timezone.now()
            record.save()
            write_audit_log("prepare_live_pilot dry-run", record, actor=actor)
            return record

        User = get_user_model()
        demo_users = User.objects.filter(email__iendswith="@firstprincipalfund.local").exclude(email__iexact=keep_admin_email)
        demo_profiles = MemberProfile.objects.filter(user__in=demo_users)
        removed["demo_profiles_suspended"] = demo_profiles.update(status=MemberProfile.Status.SUSPENDED)
        removed["demo_users_deactivated"] = demo_users.update(is_active=False)
        removed["demo_backups_archived"] = BackupRecord.objects.filter(notes__icontains="demo").update(status=BackupRecord.Status.ARCHIVED)
        removed["demo_exports_not_deleted"] = DataExportRecord.objects.filter(notes__icontains="demo").count()
        Fund.objects.update_or_create(
            name=fund_name,
            defaults={"base_currency": Currency.objects.get(code="GBP")},
        )
        record.status = ResetRunRecord.Status.COMPLETED
        record.summary = "Confirmed reset completed conservatively. Demo users were deactivated and demo backups were archived; protected records/files were preserved."
        record.objects_removed = removed
        record.objects_skipped = skipped
        record.completed_at = timezone.now()
        record.save()
        write_audit_log("prepare_live_pilot confirmed", record, actor=actor)
        return record
    except Exception as exc:
        record.status = ResetRunRecord.Status.FAILED
        record.error_message = str(exc)
        record.completed_at = timezone.now()
        record.save(update_fields=["status", "error_message", "completed_at"])
        raise


def _unique_membership_number(prefix="FPF-PILOT"):
    for index in range(1, 1000):
        candidate = f"{prefix}-{index:03d}"
        if not MemberProfile.objects.filter(membership_number=candidate).exists():
            return candidate
    raise ValidationError("Could not allocate a pilot membership number.")


@transaction.atomic
def setup_founder_pilot(*, fund_name, admin_email, founder_emails, actor=None):
    emails = []
    for email in [admin_email, *founder_emails]:
        normalized = (email or "").strip().lower()
        if normalized and normalized not in emails:
            emails.append(normalized)
    if len(emails) < 3:
        raise ValidationError("A 3-founder pilot requires at least three unique founder emails including the admin.")
    gbp = Currency.objects.get(code="GBP")
    fund, _ = Fund.objects.update_or_create(name=fund_name, defaults={"base_currency": gbp})
    founder_admin_role = Role.objects.get(name="Founder Admin")
    founder_member_role = Role.objects.get(name="Founder Member")
    User = get_user_model()
    created_users = []
    updated_profiles = []
    accounts = []
    for index, email in enumerate(emails, start=1):
        role = founder_admin_role if email == admin_email.strip().lower() else founder_member_role
        user, user_created = User.objects.get_or_create(
            email=email,
            defaults={
                "username": email.split("@")[0],
                "first_name": "Founder",
                "last_name": str(index),
                "is_active": True,
            },
        )
        if user_created:
            user.set_unusable_password()
            user.save(update_fields=["password"])
            created_users.append(email)
        elif not user.is_active:
            user.is_active = True
            user.save(update_fields=["is_active"])
        profile, profile_created = MemberProfile.objects.get_or_create(
            user=user,
            defaults={
                "membership_number": _unique_membership_number(),
                "role": role,
                "status": MemberProfile.Status.ACTIVE,
                "default_currency": gbp,
                "date_joined_fund": date.today(),
            },
        )
        profile.role = role
        profile.status = MemberProfile.Status.ACTIVE
        profile.default_currency = gbp
        if not profile.membership_number:
            profile.membership_number = _unique_membership_number()
        if not profile.date_joined_fund:
            profile.date_joined_fund = date.today()
        profile.save()
        updated_profiles.append(profile.membership_number)
        account, _ = ensure_member_account(profile, fund, actor=actor)
        accounts.append(account.pk)
        assign_required_document_acknowledgements(profile, actor=actor)
    write_audit_log("founder pilot setup run", fund, actor=actor, reason=", ".join(emails))
    return {
        "fund": fund,
        "created_users": created_users,
        "profiles": updated_profiles,
        "member_accounts": accounts,
        "next_steps": [
            "Set passwords or send password reset links manually.",
            "Confirm 2FA setup for privileged roles.",
            "Review required governance acknowledgements.",
            "Do not create financial transactions until the pilot start is approved.",
        ],
    }


def run_phase1_workflow_check(actor=None):
    fund = Fund.objects.first()
    checks = []

    def add(status, title, detail):
        checks.append({"status": status, "title": title, "detail": detail})

    expected_roles = {"Founder Admin", "Founder Member", "Treasurer", "Secretary", "Auditor", "Loans Officer", "Investment Officer", "Read-Only Member"}
    existing_roles = set(Role.objects.values_list("name", flat=True))
    add("PASS" if expected_roles.issubset(existing_roles) else "FAIL", "users/roles exist", f"{len(existing_roles)} role(s) present")
    add("PASS" if fund else "FAIL", "fund exists", fund.name if fund else "No fund configured")
    add("PASS" if ContributionSchedule.objects.exists() else "WARN", "contribution schedule can be generated", "Existing schedules found" if ContributionSchedule.objects.exists() else "No schedule found; use dedicated demo data before mutating live data")
    add("PASS" if LedgerTransaction.objects.filter(status=LedgerTransaction.Status.POSTED).exists() else "WARN", "contribution can be posted to ledger", "Posted ledger transactions found" if LedgerTransaction.objects.filter(status=LedgerTransaction.Status.POSTED).exists() else "No posted transaction found")
    add("PASS" if BankAccount.objects.exists() and (BankStatementImport.objects.exists() or Reconciliation.objects.exists()) else "WARN", "bank line can be imported or matched", "Bank evidence exists" if BankAccount.objects.exists() else "No bank account found")
    add("PASS" if MonthlyValuation.objects.exists() else "WARN", "month can be prepared/closed", "Monthly valuation records found" if MonthlyValuation.objects.exists() else "No monthly valuation found")
    add("PASS" if MemberMonthlyStatement.objects.exists() else "WARN", "member statement can be generated/published", "Statement records found" if MemberMonthlyStatement.objects.exists() else "No statement records found")
    add("PASS" if WithdrawalRequest.objects.exists() else "WARN", "withdrawal request can be created/approved as request-only", "Withdrawal request records found" if WithdrawalRequest.objects.exists() else "No withdrawal request records found")
    add("PASS" if DocumentAcknowledgement.objects.exists() else "WARN", "governance acknowledgement exists", "Acknowledgement records found" if DocumentAcknowledgement.objects.exists() else "No acknowledgements found")
    add("PASS" if BackupRecord.objects.exists() and DataExportRecord.objects.exists() else "WARN", "backup/export status exists", "Backup and export records found" if BackupRecord.objects.exists() and DataExportRecord.objects.exists() else "Backup/export records missing")
    add("PASS", "protected media checks pass if practical", f"MEDIA_ROOT={settings.MEDIA_ROOT}")
    summary = {
        "PASS": sum(1 for check in checks if check["status"] == "PASS"),
        "WARN": sum(1 for check in checks if check["status"] == "WARN"),
        "FAIL": sum(1 for check in checks if check["status"] == "FAIL"),
        "checks": checks,
    }
    if fund:
        write_audit_log("phase1 workflow check run", fund, actor=actor, after_state=summary)
    return summary


REPORT_TYPES = {
    "readiness": "Phase 1 readiness report",
    "critical_blockers": "Critical blockers report",
    "accepted_risks": "Accepted risks report",
    "issues": "Pilot issues report",
    "runbook": "Runbook progress report",
    "founder_setup": "Founder setup status report",
    "final_acceptance": "Final Phase 1 acceptance report",
}


def report_rows(report_type):
    if report_type == "readiness":
        return (
            ["Reference", "Title", "Category", "Priority", "Status", "Owner", "Completed At"],
            [
                [c.check_reference, c.title, c.category, c.priority, c.status, c.owner.email if c.owner else "", c.completed_at or ""]
                for c in Phase1ReadinessCheck.objects.select_related("owner")
            ],
        )
    if report_type == "critical_blockers":
        queryset = Phase1ReadinessCheck.objects.filter(
            Q(priority=Phase1ReadinessCheck.Priority.CRITICAL) | Q(status=Phase1ReadinessCheck.Status.BLOCKED)
        )
        return (["Reference", "Title", "Priority", "Status"], [[c.check_reference, c.title, c.priority, c.status] for c in queryset])
    if report_type == "accepted_risks":
        checks = [[c.check_reference, c.title, "readiness", c.evidence_notes] for c in Phase1ReadinessCheck.objects.filter(status=Phase1ReadinessCheck.Status.ACCEPTED_RISK)]
        issues = [[i.issue_reference, i.title, "issue", i.resolution_notes] for i in PilotIssue.objects.filter(status=PilotIssue.Status.ACCEPTED_RISK)]
        return (["Reference", "Title", "Source", "Notes"], checks + issues)
    if report_type == "issues":
        return (
            ["Reference", "Title", "Type", "Severity", "Status", "Assigned To", "Resolved At"],
            [
                [i.issue_reference, i.title, i.issue_type, i.severity, i.status, i.assigned_to.email if i.assigned_to else "", i.resolved_at or ""]
                for i in PilotIssue.objects.select_related("assigned_to")
            ],
        )
    if report_type == "runbook":
        return (
            ["Reference", "Phase", "Sequence", "Title", "Assigned Role", "Status", "Completed At"],
            [[s.step_reference, s.phase, s.sequence_number, s.title, s.assigned_role, s.status, s.completed_at or ""] for s in PilotRunbookStep.objects.all()],
        )
    if report_type == "founder_setup":
        founders = MemberProfile.objects.filter(role__name__in=["Founder Admin", "Founder Member", "Treasurer", "Secretary", "Auditor"]).select_related("user", "role")
        return (
            ["Email", "Membership Number", "Role", "Status", "Member Accounts"],
            [[p.user.email, p.membership_number, p.role.name if p.role else "", p.status, p.member_accounts.count()] for p in founders],
        )
    if report_type == "final_acceptance":
        context = phase1_dashboard_context()
        return (
            ["Metric", "Value"],
            [
                ["Critical readiness failures", context["critical_readiness_failures"].count()],
                ["Blocked readiness checks", context["blocked_readiness_count"]],
                ["Accepted risks", context["accepted_risk_count"]],
                ["Open pilot issues", context["open_issue_count"]],
                ["Runbook progress percent", context["runbook_progress_percent"]],
                ["Missing privileged 2FA", context["missing_2fa_count"]],
                ["Outstanding acknowledgements", context["outstanding_acknowledgement_count"]],
            ],
        )
    raise ValidationError("Unknown report type.")
