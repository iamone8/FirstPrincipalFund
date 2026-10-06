import csv
import hashlib
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from calendar import monthrange
from datetime import date, datetime, timedelta
from io import StringIO
from string import Formatter
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.db.models import F, Max, Q, Sum
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import MemberProfile, Role
from .models import (
    ApplicationDecision,
    AuditLog,
    BackupRecord,
    BankAccount,
    BankStatementImport,
    BankStatementLine,
    ContributionSchedule,
    Currency,
    DocumentAcknowledgement,
    DistributionDecision,
    DistributionDeclaration,
    DistributionEntitlement,
    DistributionPaymentEvidence,
    DistributionPolicySetting,
    Fund,
    GovernanceDecision,
    GovernanceDocument,
    InvestmentAsset,
    InvestmentDecision,
    InvestmentHolding,
    InvestmentMonthlySnapshot,
    InvestmentPolicyException,
    InvestmentPolicySetting,
    InvestmentRiskCheck,
    InvestmentRiskPolicy,
    InvestmentRiskReview,
    InvestmentTransaction,
    InvestmentValuation,
    LedgerTransaction,
    LoanAccount,
    LoanAccountDecision,
    LoanArrearsRecord,
    LoanApplication,
    LoanApplicationDecision,
    LoanCollectionNote,
    LoanControlDecision,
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
    MemberAccount,
    MemberInvitation,
    MemberMonthlyStatement,
    MemberMonthlySnapshot,
    MembershipApplication,
    MembershipPolicySetting,
    MeetingRecord,
    MonthCloseChecklist,
    MonthlyValuation,
    NotificationEventLog,
    NotificationMessage,
    NotificationPolicySetting,
    NotificationPreference,
    NotificationTemplate,
    OnboardingChecklist,
    AssetPerformanceRecord,
    MemberPerformanceSummary,
    PerformanceDataWarning,
    PerformanceReportDecision,
    PortfolioPerformancePeriod,
    Reconciliation,
    ScenarioTest,
    UnitTransaction,
    WithdrawalDecision,
    WithdrawalExecution,
    WithdrawalExecutionDecision,
    WithdrawalPaymentEvidence,
    WithdrawalPolicySetting,
    WithdrawalRequest,
)


MONEY_QUANT = Decimal("0.01")
UNIT_QUANT = Decimal("0.000001")
INITIAL_UNIT_PRICE = Decimal("1.000000")


def quantize_money(value):
    return Decimal(value).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def quantize_units(value):
    return Decimal(value).quantize(UNIT_QUANT, rounding=ROUND_HALF_UP)


def make_transaction_reference(prefix="FPF"):
    return f"{prefix}-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}"


def user_role_name(user):
    if not user or not user.is_authenticated:
        return None
    try:
        return user.profile.role.name
    except (AttributeError, MemberProfile.DoesNotExist):
        return None


def is_founder_admin(user):
    return bool(user and user.is_authenticated and (user.is_superuser or user_role_name(user) == "Founder Admin"))


def is_treasurer(user):
    return user_role_name(user) == "Treasurer"


def is_auditor(user):
    return user_role_name(user) == "Auditor"


def is_founder_member(user):
    return user_role_name(user) == "Founder Member"


def is_secretary(user):
    return user_role_name(user) == "Secretary"


def is_loans_officer(user):
    return user_role_name(user) == "Loans Officer"


def can_view_all_financials(user):
    return is_founder_admin(user) or is_treasurer(user) or is_auditor(user)


def can_view_all_contributions(user):
    return is_founder_admin(user) or is_treasurer(user) or is_auditor(user) or is_secretary(user)


def can_manage_contributions(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_view_contribution_reports(user):
    return can_view_all_contributions(user)


def can_view_bank_records(user):
    return is_founder_admin(user) or is_treasurer(user) or is_auditor(user)


def can_manage_bank_records(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_override_reconciliation(user):
    return is_founder_admin(user)


def can_view_month_close(user):
    return is_founder_admin(user) or is_treasurer(user) or is_auditor(user)


def can_prepare_month_close(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_close_month(user):
    return is_founder_admin(user)


def can_view_all_statements(user):
    return is_founder_admin(user) or is_treasurer(user) or is_auditor(user)


def can_manage_statements(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_publish_statements(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_void_statements(user):
    return is_founder_admin(user)


def can_view_all_withdrawals(user):
    return is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user)


def can_review_withdrawals(user):
    return is_founder_admin(user) or is_treasurer(user) or is_secretary(user)


def can_financially_review_withdrawals(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_approve_withdrawals(user):
    return is_founder_admin(user)


def can_edit_withdrawal_policy(user):
    return is_founder_admin(user)


def can_view_all_withdrawal_executions(user):
    return is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user)


def can_prepare_withdrawal_execution(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_review_withdrawal_execution(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_approve_withdrawal_execution(user):
    return is_founder_admin(user)


def can_execute_withdrawal_execution(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_upload_withdrawal_payment_evidence(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_verify_withdrawal_payment_evidence(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_reverse_withdrawal_execution(user):
    return is_founder_admin(user)


def can_edit_withdrawal_execution_policy(user):
    return is_founder_admin(user)


def can_view_distributions(user):
    return is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user)


def can_create_distribution_declarations(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_review_distributions(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_approve_distributions(user):
    return is_founder_admin(user)


def can_calculate_distribution_entitlements(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_post_distribution_declarations(user):
    return is_founder_admin(user)


def can_upload_distribution_payment_evidence(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_verify_distribution_payment_evidence(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_complete_distribution_declarations(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_reverse_distribution_declarations(user):
    return is_founder_admin(user)


def can_edit_distribution_policy(user):
    return is_founder_admin(user)


def can_export_distributions(user):
    return is_founder_admin(user) or is_treasurer(user) or is_auditor(user)


def can_view_investments(user):
    return is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user)


def can_manage_investments(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_review_investments(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_approve_investments(user):
    return is_founder_admin(user)


def can_post_investments(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_reverse_investments(user):
    return is_founder_admin(user)


def can_view_loans(user):
    return (
        is_founder_admin(user)
        or is_treasurer(user)
        or is_secretary(user)
        or is_auditor(user)
        or is_loans_officer(user)
    )


def can_manage_loan_products(user):
    return is_founder_admin(user)


def can_edit_loan_policy(user):
    return is_founder_admin(user)


def can_review_loans(user):
    return is_founder_admin(user) or is_treasurer(user) or is_loans_officer(user)


def can_approve_loans(user):
    return is_founder_admin(user)


def can_verify_loan_evidence(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_post_loan_disbursements(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_post_loan_repayments(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_reverse_loans(user):
    return is_founder_admin(user)


def can_export_loans(user):
    return can_view_loans(user)


def can_edit_investment_policy(user):
    return is_founder_admin(user)


def can_view_investment_risk(user):
    return is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user)


def can_run_investment_risk_reviews(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_approve_investment_risk_reviews(user):
    return is_founder_admin(user)


def can_manage_investment_risk_policy(user):
    return is_founder_admin(user)


def can_request_investment_policy_exceptions(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_approve_investment_policy_exceptions(user):
    return is_founder_admin(user)


def can_resolve_investment_risks(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_accept_investment_risks(user):
    return is_founder_admin(user)


def can_view_performance(user):
    return is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user)


def can_manage_performance(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_review_performance(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_publish_performance(user):
    return is_founder_admin(user)


def can_export_performance(user):
    return is_founder_admin(user) or is_treasurer(user) or is_auditor(user)


def can_view_notifications(user):
    return is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user)


def can_manage_notifications(user):
    return is_founder_admin(user)


def can_edit_notification_templates(user):
    return is_founder_admin(user)


def can_edit_notification_policy(user):
    return is_founder_admin(user)


def can_export_notifications(user):
    return is_founder_admin(user) or is_treasurer(user) or is_auditor(user)


def can_view_governance(user):
    return bool(user and user.is_authenticated)


def can_view_all_governance(user):
    return is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user)


def can_upload_governance_documents(user):
    return is_founder_admin(user) or is_secretary(user)


def can_approve_governance(user):
    return is_founder_admin(user)


def can_create_governance_records(user):
    return is_founder_admin(user) or is_treasurer(user) or is_secretary(user)


def can_create_meeting_records(user):
    return is_founder_admin(user) or is_secretary(user)


def can_generate_document_acknowledgements(user):
    return is_founder_admin(user) or is_secretary(user)


def can_view_governance_reports(user):
    return can_view_all_governance(user)


def can_create_member_invitations(user):
    if is_founder_admin(user):
        return True
    if not is_secretary(user):
        return False
    fund = Fund.objects.first()
    policy = MembershipPolicySetting.objects.filter(fund=fund).first() if fund else None
    return bool(policy.allow_secretary_to_create_draft_invites if policy else True)


def can_send_member_invitations(user):
    return is_founder_admin(user)


def can_cancel_member_invitations(user):
    return is_founder_admin(user)


def can_view_membership_applications(user):
    if is_founder_admin(user) or is_secretary(user) or is_auditor(user):
        return True
    if is_treasurer(user):
        fund = Fund.objects.first()
        policy = MembershipPolicySetting.objects.filter(fund=fund).first() if fund else None
        return bool(policy.allow_treasurer_to_view_applications if policy else True)
    return False


def can_request_membership_application_info(user):
    return is_founder_admin(user) or is_secretary(user)


def can_approve_membership_applications(user):
    return is_founder_admin(user)


def can_manage_onboarding_checklists(user):
    return is_founder_admin(user) or is_secretary(user)


def can_view_onboarding_reports(user):
    return can_view_membership_applications(user)


def can_edit_membership_policy(user):
    return is_founder_admin(user)


def can_create_transactions(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_post_transaction(user, ledger_transaction):
    if is_founder_admin(user):
        return True
    if is_treasurer(user):
        return ledger_transaction.transaction_type in {
            LedgerTransaction.TransactionType.CONTRIBUTION,
            LedgerTransaction.TransactionType.EXPENSE,
            LedgerTransaction.TransactionType.INVESTMENT_PURCHASE,
            LedgerTransaction.TransactionType.INVESTMENT_SALE,
            LedgerTransaction.TransactionType.INVESTMENT_INCOME,
            LedgerTransaction.TransactionType.INVESTMENT_FEE,
            LedgerTransaction.TransactionType.LOAN_DISBURSEMENT,
            LedgerTransaction.TransactionType.LOAN_REPAYMENT,
            LedgerTransaction.TransactionType.LOAN_INTEREST,
        }
    return False


def can_reverse_transaction(user, ledger_transaction):
    return is_founder_admin(user) or is_treasurer(user)


def serialize_instance(instance):
    data = {}
    for field in instance._meta.concrete_fields:
        value = getattr(instance, field.attname)
        if isinstance(value, Decimal):
            value = str(value)
        elif hasattr(value, "isoformat"):
            value = value.isoformat()
        elif value is not None:
            value = str(value)
        data[field.attname] = value
    return data


def write_audit_log(action, instance, actor=None, before_state=None, after_state=None, reason=None, request=None):
    ip_address = None
    user_agent = ""
    if request is not None:
        ip_address = request.META.get("REMOTE_ADDR")
        user_agent = request.META.get("HTTP_USER_AGENT", "")
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        model_name=instance.__class__.__name__,
        object_id=str(instance.pk),
        before_state=before_state,
        after_state=after_state if after_state is not None else serialize_instance(instance),
        ip_address=ip_address,
        user_agent=user_agent,
        reason=reason,
    )


def notification_reference(prefix="FPF-NOTIF"):
    return f"{prefix}-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}"


def notification_app_url(path="/"):
    base_url = getattr(settings, "APP_BASE_URL", "http://localhost:8000").rstrip("/")
    return f"{base_url}{path if str(path).startswith('/') else '/' + str(path)}"


def _related_object_data(related_object):
    if related_object is None:
        return "", "", ""
    related_type = related_object._meta.label
    related_id = str(related_object.pk)
    related_reference = ""
    for attr in [
        "statement_reference",
        "request_reference",
        "execution_reference",
        "invitation_token",
        "period_reference",
        "backup_reference",
        "valuation_reference",
        "review_reference",
        "check_reference",
        "application_reference",
        "loan_reference",
        "repayment_reference",
        "declaration_reference",
        "entitlement_reference",
        "evidence_reference",
        "title",
        "name",
    ]:
        if hasattr(related_object, attr):
            value = getattr(related_object, attr)
            if value:
                related_reference = str(value)
                break
    return related_type, related_id, related_reference


def _recipient_name(user=None, fallback=""):
    if user is not None:
        return user.get_full_name() or user.email
    return fallback or ""


def get_notification_policy(fund=None):
    policy = None
    if fund is not None:
        policy = NotificationPolicySetting.objects.filter(fund=fund).first()
    if policy is None:
        policy = NotificationPolicySetting.objects.filter(fund__isnull=True).first()
    if policy is not None:
        return policy
    from .pilot_read_only import is_external_read_only
    if is_external_read_only():
        return NotificationPolicySetting(fund=fund, default_from_email=settings.DEFAULT_FROM_EMAIL,
                                         development_email_mode=settings.DEBUG)
    return NotificationPolicySetting.objects.create(
        fund=fund,
        default_from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@firstprincipalfund.local"),
        development_email_mode=getattr(settings, "DEBUG", True),
    )


def get_active_notification_template(event_type, channel="email"):
    return (
        NotificationTemplate.objects.filter(
            event_type=event_type,
            template_type=channel,
            status=NotificationTemplate.Status.ACTIVE,
        )
        .order_by("-is_system_default", "-updated_at")
        .first()
    )


def _render_safe_template(value, context):
    context = context or {}
    formatter = Formatter()
    for _, field_name, _, _ in formatter.parse(value or ""):
        if not field_name:
            continue
        if "." in field_name or "[" in field_name or "]" in field_name:
            raise ValidationError(f"Unsupported notification template variable: {field_name}")
        if field_name not in context:
            raise ValidationError(f"Missing notification template variable: {field_name}")
    try:
        return (value or "").format(**context)
    except (KeyError, IndexError, ValueError) as exc:
        raise ValidationError(f"Notification template rendering failed: {exc}") from exc


def render_notification_template(template, context):
    if template.status != NotificationTemplate.Status.ACTIVE:
        raise ValidationError("Only active notification templates can be rendered.")
    safe_context = {
        key: "" if value is None else str(value)
        for key, value in (context or {}).items()
    }
    return {
        "subject": _render_safe_template(template.subject_template, safe_context),
        "body_text": _render_safe_template(template.body_text_template, safe_context),
        "body_html": _render_safe_template(template.body_html_template, safe_context) if template.body_html_template else "",
    }


def _notification_security_critical(event_type):
    return event_type in {
        "password_reset",
        "account_security",
        "two_factor_enabled",
        "two_factor_reset",
        "login_lockout",
    }


def _notification_policy_allows(policy, event_type):
    policy_flags = {
        "member_invitation": "send_invitation_emails",
        "password_reset": "send_password_reset_emails",
        "statement_published": "send_statement_published_emails",
        "withdrawal_request_submitted": "send_withdrawal_status_emails",
        "withdrawal_request_status_changed": "send_withdrawal_status_emails",
        "withdrawal_execution_status_changed": "send_withdrawal_status_emails",
        "payment_evidence_required": "send_withdrawal_status_emails",
        "governance_acknowledgement_required": "send_governance_acknowledgement_reminders",
        "governance_acknowledgement_overdue": "send_governance_acknowledgement_reminders",
        "onboarding_application_submitted": "send_onboarding_status_emails",
        "onboarding_application_status_changed": "send_onboarding_status_emails",
        "account_security": "send_security_alerts",
        "two_factor_enabled": "send_security_alerts",
        "two_factor_reset": "send_security_alerts",
        "login_lockout": "send_security_alerts",
        "backup_failed": "send_backup_alerts",
        "backup_stale": "send_backup_alerts",
        "operations_warning": "send_backup_alerts",
    }
    flag_name = policy_flags.get(event_type)
    return True if flag_name is None else getattr(policy, flag_name, True)


def _notification_preference_allows(user, event_type, channel):
    if user is None or _notification_security_critical(event_type):
        return True
    preference = NotificationPreference.objects.filter(user=user, event_type=event_type).first()
    if preference is None:
        return True
    if channel == NotificationMessage.Channel.EMAIL:
        return preference.email_enabled
    if channel == NotificationMessage.Channel.IN_APP:
        return preference.in_app_enabled
    return True


def create_event_log(
    *,
    event_type,
    status,
    actor=None,
    recipient_user=None,
    recipient_email="",
    related_object=None,
    message=None,
    details="",
):
    related_type, related_id, _ = _related_object_data(related_object)
    return NotificationEventLog.objects.create(
        event_reference=notification_reference("FPF-NOTIF-EVT"),
        event_type=event_type,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        recipient_user=recipient_user,
        recipient_email=recipient_email or getattr(recipient_user, "email", "") or "",
        related_object_type=related_type,
        related_object_id=related_id,
        status=status,
        message=message,
        details=details or "",
    )


def suppress_duplicate_notification(event_type, recipient_email, related_object=None):
    policy = get_notification_policy()
    if not recipient_email:
        return False
    related_type, related_id, _ = _related_object_data(related_object)
    since = timezone.now() - timedelta(minutes=policy.suppress_duplicate_event_within_minutes)
    queryset = NotificationMessage.objects.filter(
        event_type=event_type,
        recipient_email__iexact=recipient_email,
        created_at__gte=since,
    ).exclude(status__in=[NotificationMessage.Status.FAILED, NotificationMessage.Status.CANCELLED])
    if related_object is not None:
        queryset = queryset.filter(related_object_type=related_type, related_object_id=related_id)
    return queryset.exists()


def create_notification_message(
    event_type,
    recipient_user=None,
    recipient_email=None,
    context=None,
    related_object=None,
    priority="normal",
    actor=None,
    channel="email",
    scheduled_for=None,
):
    recipient_email = recipient_email or getattr(recipient_user, "email", "") or ""
    recipient_name = _recipient_name(recipient_user)
    policy = get_notification_policy(getattr(related_object, "fund", None))
    related_type, related_id, related_reference = _related_object_data(related_object)
    context = {
        "app_url": notification_app_url("/"),
        "recipient_name": recipient_name or recipient_email,
        "recipient_email": recipient_email,
        "related_reference": related_reference,
        **(context or {}),
    }

    if not _notification_preference_allows(recipient_user, event_type, channel):
        message = NotificationMessage.objects.create(
            message_reference=notification_reference("FPF-NOTIF-MSG"),
            event_type=event_type,
            channel=channel,
            recipient_user=recipient_user,
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            subject="Notification skipped by preference",
            body_text="Notification skipped by user preference.",
            status=NotificationMessage.Status.SKIPPED,
            priority=priority,
            related_object_type=related_type,
            related_object_id=related_id,
            related_reference=related_reference,
            failure_reason="User notification preference disabled this channel.",
            max_retries=policy.max_email_retries,
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
        )
        create_event_log(event_type=event_type, status=NotificationEventLog.Status.SKIPPED, actor=actor, recipient_user=recipient_user, recipient_email=recipient_email, related_object=related_object, message=message, details=message.failure_reason)
        write_audit_log("notification message created", message, actor=actor, reason="Skipped by preference")
        return message

    if not _notification_policy_allows(policy, event_type):
        message = NotificationMessage.objects.create(
            message_reference=notification_reference("FPF-NOTIF-MSG"),
            event_type=event_type,
            channel=channel,
            recipient_user=recipient_user,
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            subject="Notification skipped by policy",
            body_text="Notification skipped by notification policy.",
            status=NotificationMessage.Status.SKIPPED,
            priority=priority,
            related_object_type=related_type,
            related_object_id=related_id,
            related_reference=related_reference,
            failure_reason="Notification policy disabled this event type.",
            max_retries=policy.max_email_retries,
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
        )
        create_event_log(event_type=event_type, status=NotificationEventLog.Status.SKIPPED, actor=actor, recipient_user=recipient_user, recipient_email=recipient_email, related_object=related_object, message=message, details=message.failure_reason)
        write_audit_log("notification skipped by policy", message, actor=actor, reason=message.failure_reason)
        return message

    if suppress_duplicate_notification(event_type, recipient_email, related_object=related_object):
        message = NotificationMessage.objects.create(
            message_reference=notification_reference("FPF-NOTIF-MSG"),
            event_type=event_type,
            channel=channel,
            recipient_user=recipient_user,
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            subject="Duplicate notification suppressed",
            body_text="A duplicate notification was suppressed.",
            status=NotificationMessage.Status.SKIPPED,
            priority=priority,
            related_object_type=related_type,
            related_object_id=related_id,
            related_reference=related_reference,
            failure_reason="Duplicate notification suppressed.",
            max_retries=policy.max_email_retries,
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
        )
        create_event_log(event_type=event_type, status=NotificationEventLog.Status.SUPPRESSED_DUPLICATE, actor=actor, recipient_user=recipient_user, recipient_email=recipient_email, related_object=related_object, message=message, details=message.failure_reason)
        write_audit_log("duplicate notification suppressed", message, actor=actor, reason=message.failure_reason)
        return message

    template = get_active_notification_template(event_type, channel=channel)
    if template is None:
        create_event_log(event_type=event_type, status=NotificationEventLog.Status.FAILED, actor=actor, recipient_user=recipient_user, recipient_email=recipient_email, related_object=related_object, details="No active notification template found.")
        raise ValidationError(f"No active {channel} notification template exists for {event_type}.")
    if channel == NotificationMessage.Channel.EMAIL and not recipient_email:
        raise ValidationError("Email notifications require a recipient email address.")
    rendered = render_notification_template(template, context)
    message = NotificationMessage.objects.create(
        message_reference=notification_reference("FPF-NOTIF-MSG"),
        template=template,
        event_type=event_type,
        channel=channel,
        recipient_user=recipient_user,
        recipient_email=recipient_email,
        recipient_name=recipient_name,
        subject=rendered["subject"],
        body_text=rendered["body_text"],
        body_html=rendered["body_html"],
        status=NotificationMessage.Status.DRAFT,
        priority=priority,
        related_object_type=related_type,
        related_object_id=related_id,
        related_reference=related_reference,
        scheduled_for=scheduled_for,
        max_retries=policy.max_email_retries,
        created_by=actor if getattr(actor, "is_authenticated", False) else None,
    )
    create_event_log(event_type=event_type, status=NotificationEventLog.Status.GENERATED, actor=actor, recipient_user=recipient_user, recipient_email=recipient_email, related_object=related_object, message=message)
    write_audit_log("notification message created", message, actor=actor)
    return message


@transaction.atomic
def queue_notification_message(message, actor=None):
    message = NotificationMessage.objects.select_for_update().get(pk=message.pk)
    if message.status == NotificationMessage.Status.SKIPPED:
        return message
    if message.status not in {NotificationMessage.Status.DRAFT, NotificationMessage.Status.FAILED}:
        raise ValidationError("Only draft or failed notifications can be queued.")
    before_state = serialize_instance(message)
    message.status = NotificationMessage.Status.QUEUED
    message.queued_at = timezone.now()
    message.failure_reason = ""
    message.save(update_fields=["status", "queued_at", "failure_reason", "updated_at"])
    create_event_log(event_type=message.event_type, status=NotificationEventLog.Status.QUEUED, actor=actor, recipient_user=message.recipient_user, recipient_email=message.recipient_email, message=message, details="Notification queued.")
    write_audit_log("notification queued", message, actor=actor, before_state=before_state)
    return message


@transaction.atomic
def send_notification_message(message, actor=None):
    message = NotificationMessage.objects.select_for_update().get(pk=message.pk)
    if message.status not in {NotificationMessage.Status.QUEUED, NotificationMessage.Status.FAILED}:
        raise ValidationError("Only queued or failed notifications can be sent.")
    if message.scheduled_for and message.scheduled_for > timezone.now():
        return message
    policy = get_notification_policy()
    before_state = serialize_instance(message)
    try:
        if not policy.email_sending_enabled and message.channel == NotificationMessage.Channel.EMAIL:
            message.status = NotificationMessage.Status.SKIPPED
            message.failure_reason = "Email sending is disabled by notification policy."
            message.save(update_fields=["status", "failure_reason", "updated_at"])
            create_event_log(event_type=message.event_type, status=NotificationEventLog.Status.SKIPPED, actor=actor, recipient_user=message.recipient_user, recipient_email=message.recipient_email, message=message, details=message.failure_reason)
            write_audit_log("notification skipped", message, actor=actor, before_state=before_state, reason=message.failure_reason)
            return message
        message.status = NotificationMessage.Status.SENDING
        message.save(update_fields=["status", "updated_at"])
        if message.channel == NotificationMessage.Channel.EMAIL:
            email = EmailMultiAlternatives(
                subject=message.subject,
                body=message.body_text,
                from_email=policy.default_from_email or getattr(settings, "DEFAULT_FROM_EMAIL", None),
                to=[message.recipient_email],
            )
            if message.body_html:
                email.attach_alternative(message.body_html, "text/html")
            sent_count = email.send(fail_silently=False)
            if sent_count < 1:
                raise RuntimeError("Django email backend returned zero sent messages.")
        message.status = NotificationMessage.Status.SENT
        message.sent_at = timezone.now()
        message.failure_reason = ""
        message.save(update_fields=["status", "sent_at", "failure_reason", "updated_at"])
        create_event_log(event_type=message.event_type, status=NotificationEventLog.Status.SENT, actor=actor, recipient_user=message.recipient_user, recipient_email=message.recipient_email, message=message, details="Notification sent.")
        write_audit_log("notification sent", message, actor=actor, before_state=before_state)
    except Exception as exc:
        message.status = NotificationMessage.Status.FAILED
        message.failed_at = timezone.now()
        message.failure_reason = str(exc)
        message.save(update_fields=["status", "failed_at", "failure_reason", "updated_at"])
        create_event_log(event_type=message.event_type, status=NotificationEventLog.Status.FAILED, actor=actor, recipient_user=message.recipient_user, recipient_email=message.recipient_email, message=message, details=str(exc))
        write_audit_log("notification failed", message, actor=actor, before_state=before_state, reason=str(exc))
    return message


def send_queued_notifications(limit=100, actor=None):
    due = NotificationMessage.objects.filter(
        status=NotificationMessage.Status.QUEUED,
    ).filter(Q(scheduled_for__isnull=True) | Q(scheduled_for__lte=timezone.now())).order_by("-priority", "scheduled_for", "created_at")[:limit]
    return [send_notification_message(message, actor=actor) for message in due]


def retry_failed_notifications(limit=100, actor=None):
    failed = NotificationMessage.objects.filter(
        status=NotificationMessage.Status.FAILED,
        retry_count__lt=F("max_retries"),
    ).order_by("failed_at", "created_at")[:limit]
    retried = []
    for message in failed:
        before_state = serialize_instance(message)
        message.retry_count += 1
        message.status = NotificationMessage.Status.QUEUED
        message.queued_at = timezone.now()
        message.save(update_fields=["retry_count", "status", "queued_at", "updated_at"])
        write_audit_log("notification retried", message, actor=actor, before_state=before_state)
        retried.append(send_notification_message(message, actor=actor))
    return retried


@transaction.atomic
def cancel_notification_message(message, actor, reason):
    if not can_manage_notifications(actor):
        raise PermissionDenied("Only a Founder Admin can cancel notification messages.")
    if not (reason or "").strip():
        raise ValidationError("Cancelling a notification requires a reason.")
    message = NotificationMessage.objects.select_for_update().get(pk=message.pk)
    if message.status in {NotificationMessage.Status.SENT, NotificationMessage.Status.CANCELLED}:
        raise ValidationError("Sent or already-cancelled notifications cannot be cancelled.")
    before_state = serialize_instance(message)
    message.status = NotificationMessage.Status.CANCELLED
    message.cancelled_at = timezone.now()
    message.failure_reason = reason
    message.save(update_fields=["status", "cancelled_at", "failure_reason", "updated_at"])
    create_event_log(event_type=message.event_type, status=NotificationEventLog.Status.CANCELLED, actor=actor, recipient_user=message.recipient_user, recipient_email=message.recipient_email, message=message, details=reason)
    write_audit_log("notification cancelled", message, actor=actor, before_state=before_state, reason=reason)
    return message


def queue_created_notification(**kwargs):
    message = create_notification_message(**kwargs)
    if message.status == NotificationMessage.Status.DRAFT:
        return queue_notification_message(message, actor=kwargs.get("actor"))
    return message


def _safe_notification(log_event_type, log_related_object, event_actor, func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except Exception as exc:
        try:
            create_event_log(event_type=log_event_type, status=NotificationEventLog.Status.FAILED, actor=event_actor, related_object=log_related_object, details=str(exc))
        except Exception:
            pass
        return None


def notify_member_invitation(invitation, actor=None):
    return queue_created_notification(
        event_type="member_invitation",
        recipient_email=invitation.email,
        context={
            "full_name": invitation.full_name,
            "invitation_url": notification_app_url(f"/join/{invitation.invitation_token}/"),
            "fund_name": invitation.fund.name,
        },
        related_object=invitation,
        actor=actor,
        priority=NotificationMessage.Priority.HIGH,
    )


def notify_statement_published(statement, actor=None):
    return queue_created_notification(
        event_type="statement_published",
        recipient_user=statement.member.user,
        context={
            "statement_reference": statement.statement_reference,
            "period": f"{statement.year}-{statement.month:02d}",
            "statement_url": notification_app_url(f"/my/statements/{statement.pk}/"),
        },
        related_object=statement,
        actor=actor,
    )


def notify_withdrawal_request_status(withdrawal_request, actor=None):
    event_type = "withdrawal_request_submitted" if withdrawal_request.status == WithdrawalRequest.Status.SUBMITTED else "withdrawal_request_status_changed"
    return queue_created_notification(
        event_type=event_type,
        recipient_user=withdrawal_request.member.user,
        context={
            "request_reference": withdrawal_request.request_reference,
            "status": withdrawal_request.get_status_display(),
            "withdrawal_url": notification_app_url(f"/my/withdrawals/{withdrawal_request.pk}/"),
        },
        related_object=withdrawal_request,
        actor=actor,
    )


def notify_withdrawal_execution_status(execution, actor=None):
    return queue_created_notification(
        event_type="withdrawal_execution_status_changed",
        recipient_user=execution.member.user,
        context={
            "execution_reference": execution.execution_reference,
            "status": execution.get_status_display(),
            "execution_url": notification_app_url(f"/my/withdrawal-executions/{execution.pk}/"),
        },
        related_object=execution,
        actor=actor,
    )


def notify_governance_acknowledgement_required(acknowledgement, actor=None):
    event_type = "governance_acknowledgement_overdue" if acknowledgement.status == DocumentAcknowledgement.Status.OVERDUE else "governance_acknowledgement_required"
    return queue_created_notification(
        event_type=event_type,
        recipient_user=acknowledgement.member.user,
        context={
            "document_title": acknowledgement.document.title,
            "due_date": acknowledgement.due_date or "Not set",
            "acknowledgement_url": notification_app_url("/my/acknowledgements/"),
        },
        related_object=acknowledgement,
        actor=actor,
    )


def notify_onboarding_application_status(application, actor=None):
    event_type = "onboarding_application_submitted" if application.status == MembershipApplication.Status.SUBMITTED else "onboarding_application_status_changed"
    return queue_created_notification(
        event_type=event_type,
        recipient_user=application.applicant_user,
        recipient_email=application.email,
        context={
            "application_name": application.full_name,
            "status": application.get_status_display(),
            "application_url": notification_app_url("/my/application/"),
        },
        related_object=application,
        actor=actor,
    )


def notify_security_event(user, event_type, actor=None, context=None):
    return queue_created_notification(
        event_type=event_type,
        recipient_user=user,
        context={
            "security_url": notification_app_url("/security/"),
            **(context or {}),
        },
        actor=actor,
        priority=NotificationMessage.Priority.URGENT,
    )


def _admin_alert_recipient():
    policy = get_notification_policy()
    if policy.admin_alert_email:
        return None, policy.admin_alert_email
    admin = get_user_model().objects.filter(is_superuser=True).first()
    if admin is None:
        try:
            admin = get_user_model().objects.get(email="founder.admin@firstprincipalfund.local")
        except get_user_model().DoesNotExist:
            admin = None
    return admin, getattr(admin, "email", policy.default_from_email)


def notify_backup_or_operations_warning(event_type, context=None, actor=None):
    user, email = _admin_alert_recipient()
    return queue_created_notification(
        event_type=event_type,
        recipient_user=user,
        recipient_email=email,
        context={
            "operations_url": notification_app_url("/operations/"),
            "warning": (context or {}).get("warning", "Operations attention required."),
            **(context or {}),
        },
        actor=actor,
        priority=NotificationMessage.Priority.HIGH,
    )


def notify_investment_valuation_required(asset, actor=None):
    user, email = _admin_alert_recipient()
    return queue_created_notification(
        event_type="investment_valuation_required",
        recipient_user=user,
        recipient_email=email,
        context={
            "asset_name": asset.name,
            "investment_url": notification_app_url(f"/investments/assets/{asset.pk}/"),
        },
        related_object=asset,
        actor=actor,
    )


def notify_investment_risk_review_required(review_or_fund, actor=None):
    user, email = _admin_alert_recipient()
    fund_name = getattr(review_or_fund, "name", None) or getattr(getattr(review_or_fund, "fund", None), "name", "First Principal Fund")
    return queue_created_notification(
        event_type="investment_risk_review_required",
        recipient_user=user,
        recipient_email=email,
        context={
            "fund_name": fund_name,
            "risk_url": notification_app_url("/investments/risk/"),
        },
        related_object=review_or_fund if hasattr(review_or_fund, "_meta") else None,
        actor=actor,
    )


def notify_performance_report_published(period, actor=None):
    messages = []
    summaries = MemberPerformanceSummary.objects.filter(performance_period=period, member_visible=True).select_related("member__user")
    for summary in summaries:
        messages.append(
            queue_created_notification(
                event_type="performance_report_published",
                recipient_user=summary.member.user,
                context={
                    "period_reference": period.period_reference,
                    "period": f"{period.start_date} to {period.end_date}",
                    "performance_url": notification_app_url(f"/my/performance/{summary.pk}/"),
                },
                related_object=period,
                actor=actor,
            )
        )
    return messages


def notify_loan_application_status(application, actor=None):
    event_type = (
        "loan_application_submitted"
        if application.status == LoanApplication.Status.SUBMITTED
        else "loan_application_status_changed"
    )
    return queue_created_notification(
        event_type=event_type,
        recipient_user=application.applicant_user,
        context={
            "application_reference": application.application_reference,
            "status": application.get_status_display(),
            "loan_url": notification_app_url(f"/my/loans/applications/{application.pk}/"),
        },
        related_object=application,
        actor=actor,
    )


def notify_loan_guarantor_request(guarantor, actor=None):
    return queue_created_notification(
        event_type="loan_guarantor_request",
        recipient_user=guarantor.guarantor_user,
        context={
            "application_reference": guarantor.loan_application.application_reference,
            "applicant_name": guarantor.loan_application.applicant_user.get_full_name()
            or guarantor.loan_application.applicant_user.email,
            "guarantee_url": notification_app_url("/my/loan-guarantees/"),
        },
        related_object=guarantor,
        actor=actor,
        priority=NotificationMessage.Priority.HIGH,
    )


def notify_loan_guarantor_status(guarantor, actor=None):
    return queue_created_notification(
        event_type="loan_guarantor_status_changed",
        recipient_user=guarantor.loan_application.applicant_user,
        context={
            "application_reference": guarantor.loan_application.application_reference,
            "guarantor_name": guarantor.guarantor_user.get_full_name() or guarantor.guarantor_user.email,
            "status": guarantor.get_status_display(),
            "loan_url": notification_app_url(f"/my/loans/applications/{guarantor.loan_application.pk}/"),
        },
        related_object=guarantor,
        actor=actor,
    )


def notify_loan_account_created(account, actor=None):
    return queue_created_notification(
        event_type="loan_account_created",
        recipient_user=account.user,
        context={
            "loan_reference": account.loan_reference,
            "status": account.get_status_display(),
            "loan_url": notification_app_url(f"/my/loans/accounts/{account.pk}/"),
        },
        related_object=account,
        actor=actor,
    )


def notify_loan_disbursement_posted(account, actor=None):
    return queue_created_notification(
        event_type="loan_disbursement_posted",
        recipient_user=account.user,
        context={
            "loan_reference": account.loan_reference,
            "amount": f"{account.currency.code} {account.principal_amount}",
            "loan_url": notification_app_url(f"/my/loans/accounts/{account.pk}/"),
        },
        related_object=account,
        actor=actor,
    )


def notify_loan_repayment_posted(repayment, actor=None):
    return queue_created_notification(
        event_type="loan_repayment_posted",
        recipient_user=repayment.loan_account.user,
        context={
            "repayment_reference": repayment.repayment_reference,
            "amount": f"{repayment.currency.code} {repayment.amount}",
            "loan_url": notification_app_url(f"/my/loans/accounts/{repayment.loan_account.pk}/"),
        },
        related_object=repayment,
        actor=actor,
    )


def _loan_reference(prefix):
    return make_transaction_reference(prefix)


def _add_months(value, months):
    year = value.year + ((value.month - 1 + months) // 12)
    month = ((value.month - 1 + months) % 12) + 1
    day = min(value.day, monthrange(year, month)[1])
    return date(year, month, day)


def _loan_application_decision(application, decision_type, actor=None, previous_status="", reason="", notes=""):
    return LoanApplicationDecision.objects.create(
        loan_application=application,
        decision_type=decision_type,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        previous_status=previous_status or "",
        new_status=application.status,
        reason=reason or "",
        notes=notes or "",
    )


def _loan_account_decision(account, decision_type, actor=None, previous_status="", reason="", notes=""):
    return LoanAccountDecision.objects.create(
        loan_account=account,
        decision_type=decision_type,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        previous_status=previous_status or "",
        new_status=account.status,
        reason=reason or "",
        notes=notes or "",
    )


def _member_latest_value(member, fund):
    snapshot = (
        MemberMonthlySnapshot.objects.filter(member=member, fund=fund)
        .select_related("monthly_valuation")
        .filter(monthly_valuation__close_status=MonthlyValuation.CloseStatus.CLOSED)
        .order_by("-year", "-month")
        .first()
    )
    if snapshot:
        return quantize_money(snapshot.closing_value)
    account = MemberAccount.objects.filter(member=member, fund=fund).first()
    return quantize_money(account.current_value_base if account else Decimal("0.00"))


def _loan_required_guarantors(application):
    product_required = application.loan_product.minimum_guarantors if application.loan_product.requires_guarantors else 0
    policy = get_active_loan_policy(application.fund)
    policy_required = policy.minimum_guarantors if policy.require_guarantors else 0
    return max(product_required, policy_required)


def _loan_has_recent_backup(fund):
    since = timezone.now() - timedelta(days=7)
    return BackupRecord.objects.filter(
        status__in=[
            BackupRecord.Status.COMPLETED,
            BackupRecord.Status.VERIFIED,
            BackupRecord.Status.RESTORED_TESTED,
        ],
        created_at__gte=since,
    ).exists()


def get_active_loan_policy(fund):
    from .pilot_read_only import read_default_or_create
    policy, created = read_default_or_create(LoanPolicySetting, fund=fund)
    if created:
        write_audit_log("loan policy created", policy)
    return policy


@transaction.atomic
def create_loan_product(*, fund, actor, **data):
    if not can_manage_loan_products(actor):
        raise PermissionDenied("Only a Founder Admin can create loan products.")
    product = LoanProduct.objects.create(
        product_reference=data.pop("product_reference", _loan_reference("FPF-LPROD")),
        fund=fund,
        created_by=actor,
        **data,
    )
    write_audit_log("loan product created", product, actor=actor)
    return product


@transaction.atomic
def create_loan_application(*, member, actor, loan_product, requested_amount, currency=None, requested_term_months=None, proposed_purpose="", repayment_source="", existing_obligations="", request=None):
    if member.status != MemberProfile.Status.ACTIVE:
        raise ValidationError("Only active members can apply for loans.")
    if actor != member.user and not can_review_loans(actor):
        raise PermissionDenied("Members can only create their own loan applications.")
    if loan_product.status != LoanProduct.Status.ACTIVE:
        raise ValidationError("Only active loan products can be used for applications.")
    requested_amount = quantize_money(requested_amount)
    requested_term_months = requested_term_months or loan_product.maximum_term_months
    if requested_amount < loan_product.minimum_amount or requested_amount > loan_product.maximum_amount:
        raise ValidationError("Requested amount is outside the product amount range.")
    if requested_term_months < loan_product.minimum_term_months or requested_term_months > loan_product.maximum_term_months:
        raise ValidationError("Requested term is outside the product term range.")
    application = LoanApplication.objects.create(
        application_reference=_loan_reference("FPF-LAPP"),
        fund=loan_product.fund,
        applicant_member=member,
        applicant_user=member.user,
        loan_product=loan_product,
        requested_amount=requested_amount,
        currency=currency or loan_product.currency,
        requested_term_months=requested_term_months,
        proposed_purpose=proposed_purpose,
        repayment_source=repayment_source,
        existing_obligations=existing_obligations,
    )
    _loan_application_decision(application, LoanApplicationDecision.DecisionType.CREATED, actor=actor)
    write_audit_log("loan application created", application, actor=actor, request=request)
    return application


@transaction.atomic
def check_loan_application_eligibility(application, actor=None, request=None):
    application = LoanApplication.objects.select_for_update().select_related("fund", "applicant_member", "loan_product").get(pk=application.pk)
    policy = get_active_loan_policy(application.fund)
    issues = []
    warnings = []
    if not policy.allow_loans:
        issues.append("Loan applications are disabled by policy.")
    if application.loan_product.status != LoanProduct.Status.ACTIVE:
        issues.append("Loan product is not active.")
    if application.requested_amount < application.loan_product.minimum_amount or application.requested_amount > application.loan_product.maximum_amount:
        issues.append("Requested amount is outside the product range.")
    if application.requested_term_months < application.loan_product.minimum_term_months or application.requested_term_months > application.loan_product.maximum_term_months:
        issues.append("Requested term is outside the product range.")
    active_loan_count = LoanAccount.objects.filter(
        member=application.applicant_member,
        fund=application.fund,
        status__in=[
            LoanAccount.Status.APPROVED_NOT_DISBURSED,
            LoanAccount.Status.PENDING_DISBURSEMENT_EVIDENCE,
            LoanAccount.Status.ACTIVE,
        ],
    ).count()
    if active_loan_count >= policy.maximum_active_loans_per_member:
        issues.append("Member already has the maximum allowed active loans.")
    member_value = _member_latest_value(application.applicant_member, application.fund)
    percent_cap = quantize_money(member_value * policy.maximum_loan_amount_percent_of_member_value / Decimal("100.0000"))
    caps = [cap for cap in [percent_cap, policy.maximum_loan_amount_absolute] if cap is not None and cap > Decimal("0.00")]
    if caps and application.requested_amount > min(caps):
        warnings.append("Requested amount exceeds the policy lending cap and requires manual review.")
    if application.applicant_member.date_joined_fund and policy.minimum_membership_months:
        minimum_date = application.applicant_member.date_joined_fund + timedelta(days=policy.minimum_membership_months * 30)
        if timezone.localdate() < minimum_date:
            warnings.append("Member has not yet reached the minimum membership period.")
    if policy.require_no_overdue_contributions and ContributionSchedule.objects.filter(
        member=application.applicant_member,
        fund=application.fund,
        status__in=[ContributionSchedule.Status.MISSED, ContributionSchedule.Status.PARTIAL],
    ).exists():
        warnings.append("Member has overdue or partial contribution schedules.")
    if policy.require_current_governance_acknowledgements and DocumentAcknowledgement.objects.filter(
        member=application.applicant_member,
        status__in=[DocumentAcknowledgement.Status.PENDING, DocumentAcknowledgement.Status.OVERDUE],
    ).exists():
        warnings.append("Member has pending governance acknowledgements.")

    before_state = serialize_instance(application)
    if issues:
        application.eligibility_status = LoanApplication.EligibilityStatus.INELIGIBLE
    elif warnings:
        application.eligibility_status = LoanApplication.EligibilityStatus.MANUAL_REVIEW_REQUIRED
    else:
        application.eligibility_status = LoanApplication.EligibilityStatus.ELIGIBLE
    application.eligibility_summary = "\n".join(issues + warnings) or "Eligible under current policy checks."
    application.save(update_fields=["eligibility_status", "eligibility_summary", "updated_at"])
    _loan_application_decision(
        application,
        LoanApplicationDecision.DecisionType.ELIGIBILITY_CHECKED,
        actor=actor,
        notes=application.eligibility_summary,
    )
    write_audit_log("loan application eligibility checked", application, actor=actor, before_state=before_state, request=request)
    return application


@transaction.atomic
def submit_loan_application(application, actor, request=None):
    application = LoanApplication.objects.select_for_update().get(pk=application.pk)
    if actor != application.applicant_user and not can_review_loans(actor):
        raise PermissionDenied("Only the applicant can submit this loan application.")
    if application.status not in {LoanApplication.Status.DRAFT, LoanApplication.Status.INFO_REQUESTED}:
        raise ValidationError("Only draft or information-requested applications can be submitted.")
    previous_status = application.status
    application = check_loan_application_eligibility(application, actor=actor, request=request)
    if application.eligibility_status == LoanApplication.EligibilityStatus.INELIGIBLE:
        raise ValidationError(application.eligibility_summary)
    before_state = serialize_instance(application)
    application.status = LoanApplication.Status.SUBMITTED
    application.submitted_at = timezone.now()
    application.save(update_fields=["status", "submitted_at", "updated_at"])
    _loan_application_decision(application, LoanApplicationDecision.DecisionType.SUBMITTED, actor=actor, previous_status=previous_status)
    write_audit_log("loan application submitted", application, actor=actor, before_state=before_state, request=request)
    _safe_notification("loan_application_submitted", application, actor, notify_loan_application_status, application, actor=actor)
    return application


@transaction.atomic
def request_loan_application_info(application, actor, reason, request=None):
    if not can_review_loans(actor):
        raise PermissionDenied("You do not have permission to request loan information.")
    if not (reason or "").strip():
        raise ValidationError("A reason is required.")
    application = LoanApplication.objects.select_for_update().get(pk=application.pk)
    previous_status = application.status
    before_state = serialize_instance(application)
    application.status = LoanApplication.Status.INFO_REQUESTED
    application.admin_notes = f"{application.admin_notes}\n{reason}".strip()
    application.save(update_fields=["status", "admin_notes", "updated_at"])
    _loan_application_decision(application, LoanApplicationDecision.DecisionType.INFO_REQUESTED, actor=actor, previous_status=previous_status, reason=reason)
    write_audit_log("loan application information requested", application, actor=actor, before_state=before_state, reason=reason, request=request)
    _safe_notification("loan_application_status_changed", application, actor, notify_loan_application_status, application, actor=actor)
    return application


@transaction.atomic
def add_loan_guarantor(application, *, guarantor_member, actor, guaranteed_amount=None, guarantee_percent=None, notes="", request=None):
    application = LoanApplication.objects.select_for_update().get(pk=application.pk)
    if actor != application.applicant_user and not can_review_loans(actor):
        raise PermissionDenied("You do not have permission to add guarantors.")
    if guarantor_member == application.applicant_member:
        raise ValidationError("An applicant cannot guarantee their own loan.")
    if guarantor_member.status != MemberProfile.Status.ACTIVE:
        raise ValidationError("Only active members can be guarantors.")
    guarantor, created = LoanGuarantor.objects.update_or_create(
        loan_application=application,
        guarantor_member=guarantor_member,
        defaults={
            "guarantor_user": guarantor_member.user,
            "status": LoanGuarantor.Status.INVITED,
            "guaranteed_amount": quantize_money(guaranteed_amount) if guaranteed_amount else None,
            "guarantee_percent": guarantee_percent,
            "requested_by": actor,
            "notes": notes,
        },
    )
    if application.status in {LoanApplication.Status.SUBMITTED, LoanApplication.Status.UNDER_REVIEW}:
        application.status = LoanApplication.Status.GUARANTOR_REVIEW
        application.save(update_fields=["status", "updated_at"])
    _loan_application_decision(application, LoanApplicationDecision.DecisionType.GUARANTOR_REQUESTED, actor=actor, notes=notes)
    write_audit_log("loan guarantor requested", guarantor, actor=actor, request=request)
    _safe_notification("loan_guarantor_request", guarantor, actor, notify_loan_guarantor_request, guarantor, actor=actor)
    return guarantor


@transaction.atomic
def accept_loan_guarantee(guarantor, actor, acceptance_text="", request=None):
    guarantor = LoanGuarantor.objects.select_for_update().select_related("loan_application").get(pk=guarantor.pk)
    if actor != guarantor.guarantor_user:
        raise PermissionDenied("Only the invited guarantor can accept this guarantee.")
    if guarantor.status != LoanGuarantor.Status.INVITED:
        raise ValidationError("Only invited guarantees can be accepted.")
    before_state = serialize_instance(guarantor)
    guarantor.status = LoanGuarantor.Status.ACCEPTED
    guarantor.acceptance_text = acceptance_text
    guarantor.accepted_at = timezone.now()
    guarantor.save(update_fields=["status", "acceptance_text", "accepted_at", "updated_at"])
    _loan_application_decision(guarantor.loan_application, LoanApplicationDecision.DecisionType.GUARANTOR_ACCEPTED, actor=actor, notes=acceptance_text)
    write_audit_log("loan guarantee accepted", guarantor, actor=actor, before_state=before_state, request=request)
    _safe_notification("loan_guarantor_status_changed", guarantor, actor, notify_loan_guarantor_status, guarantor, actor=actor)
    return guarantor


@transaction.atomic
def decline_loan_guarantee(guarantor, actor, decline_reason="", request=None):
    guarantor = LoanGuarantor.objects.select_for_update().select_related("loan_application").get(pk=guarantor.pk)
    if actor != guarantor.guarantor_user:
        raise PermissionDenied("Only the invited guarantor can decline this guarantee.")
    if guarantor.status != LoanGuarantor.Status.INVITED:
        raise ValidationError("Only invited guarantees can be declined.")
    before_state = serialize_instance(guarantor)
    guarantor.status = LoanGuarantor.Status.DECLINED
    guarantor.decline_reason = decline_reason
    guarantor.declined_at = timezone.now()
    guarantor.save(update_fields=["status", "decline_reason", "declined_at", "updated_at"])
    _loan_application_decision(guarantor.loan_application, LoanApplicationDecision.DecisionType.GUARANTOR_DECLINED, actor=actor, reason=decline_reason)
    write_audit_log("loan guarantee declined", guarantor, actor=actor, before_state=before_state, reason=decline_reason, request=request)
    _safe_notification("loan_guarantor_status_changed", guarantor, actor, notify_loan_guarantor_status, guarantor, actor=actor)
    return guarantor


@transaction.atomic
def review_loan_application(application, actor, notes="", request=None):
    if not can_review_loans(actor):
        raise PermissionDenied("You do not have permission to review loan applications.")
    application = LoanApplication.objects.select_for_update().get(pk=application.pk)
    if application.status not in {LoanApplication.Status.SUBMITTED, LoanApplication.Status.GUARANTOR_REVIEW, LoanApplication.Status.INFO_REQUESTED}:
        raise ValidationError("This loan application cannot be moved into review.")
    previous_status = application.status
    before_state = serialize_instance(application)
    application.status = LoanApplication.Status.UNDER_REVIEW
    application.reviewed_by = actor
    application.reviewed_at = timezone.now()
    if notes:
        application.admin_notes = f"{application.admin_notes}\n{notes}".strip()
    application.save(update_fields=["status", "reviewed_by", "reviewed_at", "admin_notes", "updated_at"])
    _loan_application_decision(application, LoanApplicationDecision.DecisionType.REVIEWED, actor=actor, previous_status=previous_status, notes=notes)
    write_audit_log("loan application reviewed", application, actor=actor, before_state=before_state, request=request)
    return application


@transaction.atomic
def approve_loan_application(application, actor, reason="", request=None):
    if not can_approve_loans(actor):
        raise PermissionDenied("Only a Founder Admin can approve loan applications.")
    application = LoanApplication.objects.select_for_update().select_related("loan_product").get(pk=application.pk)
    if application.status not in {LoanApplication.Status.SUBMITTED, LoanApplication.Status.UNDER_REVIEW, LoanApplication.Status.GUARANTOR_REVIEW}:
        raise ValidationError("This loan application cannot be approved.")
    application = check_loan_application_eligibility(application, actor=actor, request=request)
    if application.eligibility_status == LoanApplication.EligibilityStatus.INELIGIBLE:
        raise ValidationError(application.eligibility_summary)
    required_guarantors = _loan_required_guarantors(application)
    accepted_guarantors = application.guarantors.filter(status=LoanGuarantor.Status.ACCEPTED).count()
    if accepted_guarantors < required_guarantors:
        raise ValidationError(f"{required_guarantors} accepted guarantor(s) are required before approval.")
    previous_status = application.status
    before_state = serialize_instance(application)
    application.status = LoanApplication.Status.APPROVED
    application.approved_by = actor
    application.approved_at = timezone.now()
    application.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    _loan_application_decision(application, LoanApplicationDecision.DecisionType.APPROVED, actor=actor, previous_status=previous_status, reason=reason)
    write_audit_log("loan application approved", application, actor=actor, before_state=before_state, reason=reason, request=request)
    _safe_notification("loan_application_status_changed", application, actor, notify_loan_application_status, application, actor=actor)
    return application


@transaction.atomic
def reject_loan_application(application, actor, reason, request=None):
    if not can_approve_loans(actor):
        raise PermissionDenied("Only a Founder Admin can reject loan applications.")
    if not (reason or "").strip():
        raise ValidationError("A rejection reason is required.")
    application = LoanApplication.objects.select_for_update().get(pk=application.pk)
    if application.status in {LoanApplication.Status.APPROVED, LoanApplication.Status.CONVERTED_TO_LOAN}:
        raise ValidationError("Approved or converted loan applications cannot be rejected.")
    previous_status = application.status
    before_state = serialize_instance(application)
    application.status = LoanApplication.Status.REJECTED
    application.rejected_by = actor
    application.rejected_at = timezone.now()
    application.rejection_reason = reason
    application.save(update_fields=["status", "rejected_by", "rejected_at", "rejection_reason", "updated_at"])
    _loan_application_decision(application, LoanApplicationDecision.DecisionType.REJECTED, actor=actor, previous_status=previous_status, reason=reason)
    write_audit_log("loan application rejected", application, actor=actor, before_state=before_state, reason=reason, request=request)
    _safe_notification("loan_application_status_changed", application, actor, notify_loan_application_status, application, actor=actor)
    return application


@transaction.atomic
def withdraw_loan_application(application, actor, reason="", request=None):
    application = LoanApplication.objects.select_for_update().get(pk=application.pk)
    if actor != application.applicant_user and not can_review_loans(actor):
        raise PermissionDenied("Only the applicant or loan reviewers can withdraw this application.")
    if application.status in {LoanApplication.Status.APPROVED, LoanApplication.Status.CONVERTED_TO_LOAN, LoanApplication.Status.REJECTED}:
        raise ValidationError("This loan application can no longer be withdrawn.")
    previous_status = application.status
    before_state = serialize_instance(application)
    application.status = LoanApplication.Status.WITHDRAWN
    application.withdrawn_at = timezone.now()
    application.save(update_fields=["status", "withdrawn_at", "updated_at"])
    _loan_application_decision(application, LoanApplicationDecision.DecisionType.WITHDRAWN, actor=actor, previous_status=previous_status, reason=reason)
    write_audit_log("loan application withdrawn", application, actor=actor, before_state=before_state, reason=reason, request=request)
    _safe_notification("loan_application_status_changed", application, actor, notify_loan_application_status, application, actor=actor)
    return application


def _loan_total_interest(principal, rate_percent, term_months, interest_method):
    principal = quantize_money(principal)
    rate_percent = Decimal(rate_percent or "0.0000")
    if interest_method == LoanPolicySetting.InterestMethod.NONE or rate_percent <= Decimal("0.0000"):
        return Decimal("0.00")
    return quantize_money(principal * rate_percent / Decimal("100.0000") * Decimal(term_months) / Decimal("12"))


@transaction.atomic
def convert_application_to_loan_account(application, actor, notes="", request=None):
    if not can_approve_loans(actor):
        raise PermissionDenied("Only a Founder Admin can convert applications to loan accounts.")
    application = LoanApplication.objects.select_for_update().select_related("loan_product", "currency").get(pk=application.pk)
    if application.status != LoanApplication.Status.APPROVED:
        raise ValidationError("Only approved loan applications can be converted.")
    existing = LoanAccount.objects.filter(loan_application=application).first()
    if existing:
        return existing
    policy = get_active_loan_policy(application.fund)
    product = application.loan_product
    interest_method = product.interest_method or policy.interest_method
    interest_rate = product.interest_rate_percent if product.interest_rate_percent else policy.default_interest_rate_percent
    if not policy.interest_enabled:
        interest_method = LoanPolicySetting.InterestMethod.NONE
        interest_rate = Decimal("0.0000")
    total_interest = _loan_total_interest(application.requested_amount, interest_rate, application.requested_term_months, interest_method)
    total_repayable = quantize_money(application.requested_amount + total_interest)
    status = (
        LoanAccount.Status.PENDING_DISBURSEMENT_EVIDENCE
        if policy.require_disbursement_evidence_before_posting
        else LoanAccount.Status.APPROVED_NOT_DISBURSED
    )
    account = LoanAccount.objects.create(
        loan_reference=_loan_reference("FPF-LOAN"),
        fund=application.fund,
        member=application.applicant_member,
        user=application.applicant_user,
        loan_application=application,
        loan_product=product,
        status=status,
        principal_amount=application.requested_amount,
        currency=application.currency,
        interest_rate_percent=interest_rate,
        interest_method=interest_method,
        term_months=application.requested_term_months,
        repayment_frequency=product.repayment_frequency or policy.repayment_frequency,
        total_interest_amount=total_interest,
        total_repayable_amount=total_repayable,
        outstanding_principal=application.requested_amount,
        outstanding_interest=total_interest,
        outstanding_total=total_repayable,
        created_by=actor,
        approved_by=application.approved_by or actor,
        approved_at=application.approved_at or timezone.now(),
        notes=notes,
    )
    previous_status = application.status
    application.status = LoanApplication.Status.CONVERTED_TO_LOAN
    application.save(update_fields=["status", "updated_at"])
    _loan_application_decision(application, LoanApplicationDecision.DecisionType.CONVERTED_TO_LOAN, actor=actor, previous_status=previous_status, notes=notes)
    _loan_account_decision(account, LoanAccountDecision.DecisionType.CREATED, actor=actor, notes=notes)
    write_audit_log("loan account created", account, actor=actor, request=request)
    _safe_notification("loan_account_created", account, actor, notify_loan_account_created, account, actor=actor)
    return account


def calculate_loan_repayment_schedule(account, start_date=None):
    start_date = start_date or account.disbursement_date or timezone.localdate()
    periods = account.term_months if account.repayment_frequency == LoanPolicySetting.RepaymentFrequency.MONTHLY else max(1, account.term_months * 4)
    principal_remaining = account.principal_amount
    flat_interest_total = _loan_total_interest(
        account.principal_amount,
        account.interest_rate_percent,
        account.term_months,
        account.interest_method,
    )
    rows = []
    for number in range(1, periods + 1):
        if account.repayment_frequency == LoanPolicySetting.RepaymentFrequency.WEEKLY:
            due_date = start_date + timedelta(days=7 * number)
            period_rate = account.interest_rate_percent / Decimal("100.0000") / Decimal("52")
        else:
            due_date = _add_months(start_date, number)
            period_rate = account.interest_rate_percent / Decimal("100.0000") / Decimal("12")
        if number == periods:
            principal_due = quantize_money(principal_remaining)
        else:
            principal_due = quantize_money(account.principal_amount / Decimal(periods))
            principal_remaining = quantize_money(principal_remaining - principal_due)
        if account.interest_method == LoanPolicySetting.InterestMethod.REDUCING_BALANCE:
            interest_due = quantize_money((principal_remaining + principal_due) * period_rate)
        elif account.interest_method == LoanPolicySetting.InterestMethod.FLAT:
            interest_due = quantize_money(flat_interest_total / Decimal(periods))
        else:
            interest_due = Decimal("0.00")
        rows.append(
            {
                "installment_number": number,
                "due_date": due_date,
                "principal_due": principal_due,
                "interest_due": interest_due,
                "total_due": quantize_money(principal_due + interest_due),
            }
        )
    return rows


@transaction.atomic
def generate_loan_repayment_schedule(account, actor=None, request=None):
    account = LoanAccount.objects.select_for_update().get(pk=account.pk)
    existing = list(account.repayment_schedules.order_by("installment_number"))
    if existing:
        return existing
    rows = calculate_loan_repayment_schedule(account)
    schedules = [
        LoanRepaymentSchedule.objects.create(loan_account=account, **row)
        for row in rows
    ]
    total_interest = quantize_money(sum((row["interest_due"] for row in rows), Decimal("0.00")))
    if total_interest != account.total_interest_amount:
        account.total_interest_amount = total_interest
        account.total_repayable_amount = quantize_money(account.principal_amount + total_interest)
        account.outstanding_interest = total_interest
        account.outstanding_total = quantize_money(account.outstanding_principal + account.outstanding_interest)
        account.save()
    _loan_account_decision(account, LoanAccountDecision.DecisionType.SCHEDULE_GENERATED, actor=actor, notes=f"{len(schedules)} installments generated.")
    write_audit_log("loan repayment schedule generated", account, actor=actor, request=request)
    return schedules


@transaction.atomic
def upload_loan_disbursement_evidence(account, actor, **data):
    if not can_post_loan_disbursements(actor):
        raise PermissionDenied("You do not have permission to upload loan disbursement evidence.")
    account = LoanAccount.objects.select_for_update().get(pk=account.pk)
    evidence = LoanDisbursementEvidence.objects.create(
        loan_account=account,
        uploaded_by=actor,
        **data,
    )
    if evidence.file:
        evidence.file.open("rb")
        evidence.file_hash = hashlib.sha256(evidence.file.read()).hexdigest()
        evidence.file.close()
        evidence.save(update_fields=["file_hash"])
    _loan_account_decision(account, LoanAccountDecision.DecisionType.EVIDENCE_UPLOADED, actor=actor, notes=evidence.notes)
    write_audit_log("loan disbursement evidence uploaded", evidence, actor=actor)
    return evidence


@transaction.atomic
def verify_loan_disbursement_evidence(evidence, actor, notes="", request=None):
    if not can_verify_loan_evidence(actor):
        raise PermissionDenied("You do not have permission to verify loan evidence.")
    evidence = LoanDisbursementEvidence.objects.select_for_update().select_related("loan_account").get(pk=evidence.pk)
    if evidence.verification_status != LoanDisbursementEvidence.VerificationStatus.PENDING:
        raise ValidationError("Only pending evidence can be verified.")
    before_state = serialize_instance(evidence)
    evidence.verification_status = LoanDisbursementEvidence.VerificationStatus.VERIFIED
    evidence.verified_by = actor
    evidence.verified_at = timezone.now()
    if notes:
        evidence.notes = f"{evidence.notes}\n{notes}".strip()
    evidence.save()
    _loan_account_decision(evidence.loan_account, LoanAccountDecision.DecisionType.EVIDENCE_VERIFIED, actor=actor, notes=notes)
    write_audit_log("loan disbursement evidence verified", evidence, actor=actor, before_state=before_state, request=request)
    return evidence


@transaction.atomic
def reject_loan_disbursement_evidence(evidence, actor, reason, request=None):
    if not can_verify_loan_evidence(actor):
        raise PermissionDenied("You do not have permission to reject loan evidence.")
    if not (reason or "").strip():
        raise ValidationError("A rejection reason is required.")
    evidence = LoanDisbursementEvidence.objects.select_for_update().select_related("loan_account").get(pk=evidence.pk)
    if evidence.verification_status != LoanDisbursementEvidence.VerificationStatus.PENDING:
        raise ValidationError("Only pending evidence can be rejected.")
    before_state = serialize_instance(evidence)
    evidence.verification_status = LoanDisbursementEvidence.VerificationStatus.REJECTED
    evidence.verified_by = actor
    evidence.verified_at = timezone.now()
    evidence.rejection_reason = reason
    evidence.save()
    _loan_account_decision(evidence.loan_account, LoanAccountDecision.DecisionType.NOTE_ADDED, actor=actor, reason=reason, notes="Evidence rejected.")
    write_audit_log("loan disbursement evidence rejected", evidence, actor=actor, before_state=before_state, reason=reason, request=request)
    return evidence


@transaction.atomic
def post_loan_disbursement(account, actor, evidence=None, request=None):
    if not can_post_loan_disbursements(actor):
        raise PermissionDenied("You do not have permission to post loan disbursements.")
    account = LoanAccount.objects.select_for_update().select_related("fund", "currency", "member").get(pk=account.pk)
    if account.status not in {LoanAccount.Status.APPROVED_NOT_DISBURSED, LoanAccount.Status.PENDING_DISBURSEMENT_EVIDENCE}:
        raise ValidationError("This loan account is not ready for disbursement posting.")
    if account.linked_disbursement_ledger_transaction_id:
        raise ValidationError("Loan disbursement is already posted.")
    from .integrity import ensure_integrity_allows_workflow

    ensure_integrity_allows_workflow(account.fund, "loan_disbursement", actor)
    policy = get_active_loan_policy(account.fund)
    verified_evidence = None
    if evidence:
        verified_evidence = LoanDisbursementEvidence.objects.filter(pk=evidence.pk, loan_account=account).first()
    if verified_evidence is None:
        verified_evidence = account.disbursement_evidence.filter(
            verification_status=LoanDisbursementEvidence.VerificationStatus.VERIFIED,
            amount=account.principal_amount,
        ).first()
    if policy.require_disbursement_evidence_before_posting and verified_evidence is None:
        raise ValidationError("Verified disbursement evidence is required before posting.")
    if policy.require_backup_before_disbursement_posting and not _loan_has_recent_backup(account.fund):
        raise ValidationError("A recent completed or verified backup is required before posting disbursement.")
    previous_status = account.status
    ledger = create_draft_transaction(
        fund=account.fund,
        transaction_type=LedgerTransaction.TransactionType.LOAN_DISBURSEMENT,
        transaction_date=verified_evidence.disbursement_date if verified_evidence else timezone.localdate(),
        description=f"Manual/off-system loan disbursement for {account.loan_reference}",
        original_amount=account.principal_amount,
        original_currency=account.currency,
        base_amount=account.principal_amount,
        base_currency=account.fund.base_currency,
        direction=LedgerTransaction.Direction.OUTFLOW,
        created_by=actor,
        member=account.member,
        notes="Loan disbursement recorded manually/off-system. No money is sent by this application.",
        transaction_reference=_loan_reference("FPF-LDISB"),
        request=request,
    )
    ledger = post_transaction(ledger, approved_by=actor, request=request)
    before_state = serialize_instance(account)
    account.status = LoanAccount.Status.ACTIVE
    account.linked_disbursement_ledger_transaction = ledger
    account.disbursement_date = ledger.transaction_date
    account.disbursed_by = actor
    account.disbursed_at = timezone.now()
    account.maturity_date = _add_months(account.disbursement_date, account.term_months)
    account.save()
    generate_loan_repayment_schedule(account, actor=actor, request=request)
    _loan_account_decision(account, LoanAccountDecision.DecisionType.DISBURSEMENT_POSTED, actor=actor, previous_status=previous_status)
    write_audit_log("loan disbursement posted", account, actor=actor, before_state=before_state, request=request)
    _safe_notification("loan_disbursement_posted", account, actor, notify_loan_disbursement_posted, account, actor=actor)
    return account


@transaction.atomic
def create_loan_repayment(account, *, actor, amount, repayment_date=None, repayment_schedule=None, source=None, notes="", request=None):
    if not can_post_loan_repayments(actor):
        raise PermissionDenied("You do not have permission to record loan repayments.")
    account = LoanAccount.objects.select_for_update().get(pk=account.pk)
    if account.status not in {LoanAccount.Status.ACTIVE, LoanAccount.Status.REPAID}:
        raise ValidationError("Repayments can only be recorded against active loan accounts.")
    amount = quantize_money(amount)
    if amount <= Decimal("0.00"):
        raise ValidationError("Repayment amount must be positive.")
    interest_component = min(amount, account.outstanding_interest)
    principal_component = quantize_money(amount - interest_component)
    repayment = LoanRepayment.objects.create(
        repayment_reference=_loan_reference("FPF-LPAY"),
        loan_account=account,
        repayment_schedule=repayment_schedule,
        member=account.member,
        amount=amount,
        currency=account.currency,
        repayment_date=repayment_date or timezone.localdate(),
        principal_component=principal_component,
        interest_component=interest_component,
        source=source or LoanRepayment.Source.MANUAL,
        received_by=actor,
        notes=notes,
    )
    write_audit_log("loan repayment created", repayment, actor=actor, request=request)
    return repayment


def _apply_repayment_to_schedule(repayment, sign=1):
    schedule = repayment.repayment_schedule
    if schedule is None:
        return
    schedule.principal_paid = quantize_money(schedule.principal_paid + (repayment.principal_component * sign))
    schedule.interest_paid = quantize_money(schedule.interest_paid + (repayment.interest_component * sign))
    schedule.total_paid = quantize_money(schedule.total_paid + (repayment.amount * sign))
    if schedule.total_paid >= schedule.total_due:
        schedule.status = LoanRepaymentSchedule.Status.PAID
        schedule.paid_at = timezone.now()
    elif schedule.total_paid > Decimal("0.00"):
        schedule.status = LoanRepaymentSchedule.Status.PARTIALLY_PAID
        schedule.paid_at = None
    elif schedule.due_date < timezone.localdate():
        schedule.status = LoanRepaymentSchedule.Status.OVERDUE
        schedule.paid_at = None
    else:
        schedule.status = LoanRepaymentSchedule.Status.SCHEDULED
        schedule.paid_at = None
    schedule.save(update_fields=["principal_paid", "interest_paid", "total_paid", "status", "paid_at", "updated_at"])


@transaction.atomic
def recalculate_loan_balance(account, actor=None, request=None):
    account = LoanAccount.objects.select_for_update().get(pk=account.pk)
    repayments = LoanRepayment.objects.filter(loan_account=account, status=LoanRepayment.Status.POSTED)
    principal_paid = repayments.aggregate(total=Sum("principal_component")).get("total") or Decimal("0.00")
    interest_paid = repayments.aggregate(total=Sum("interest_component")).get("total") or Decimal("0.00")
    total_paid = repayments.aggregate(total=Sum("amount")).get("total") or Decimal("0.00")
    posted_writeoffs = LoanWriteOffRequest.objects.filter(loan_account=account, status=LoanWriteOffRequest.Status.POSTED)
    principal_written_off = posted_writeoffs.aggregate(total=Sum("requested_principal_writeoff")).get("total") or Decimal("0.00")
    interest_written_off = posted_writeoffs.aggregate(total=Sum("requested_interest_writeoff")).get("total") or Decimal("0.00")
    previous_status = account.status
    before_state = serialize_instance(account)
    account.total_repaid_amount = quantize_money(total_paid)
    account.outstanding_principal = quantize_money(max(Decimal("0.00"), account.principal_amount - principal_paid - principal_written_off))
    account.outstanding_interest = quantize_money(max(Decimal("0.00"), account.total_interest_amount - interest_paid - interest_written_off))
    account.outstanding_total = quantize_money(account.outstanding_principal + account.outstanding_interest)
    if account.status == LoanAccount.Status.ACTIVE and account.outstanding_total <= Decimal("0.00"):
        account.status = LoanAccount.Status.REPAID
    elif account.status == LoanAccount.Status.REPAID and account.outstanding_total > Decimal("0.00"):
        account.status = LoanAccount.Status.ACTIVE
    account.save()
    if previous_status != account.status:
        _loan_account_decision(account, LoanAccountDecision.DecisionType.LOAN_REPAID, actor=actor, previous_status=previous_status)
    write_audit_log("loan balance recalculated", account, actor=actor, before_state=before_state, request=request)
    return account


@transaction.atomic
def post_loan_repayment(repayment, actor, request=None):
    if not can_post_loan_repayments(actor):
        raise PermissionDenied("You do not have permission to post loan repayments.")
    repayment = LoanRepayment.objects.select_for_update().select_related("loan_account__fund", "currency", "member").get(pk=repayment.pk)
    if repayment.status != LoanRepayment.Status.DRAFT:
        raise ValidationError("Only draft loan repayments can be posted.")
    ledger = create_draft_transaction(
        fund=repayment.loan_account.fund,
        transaction_type=LedgerTransaction.TransactionType.LOAN_REPAYMENT,
        transaction_date=repayment.repayment_date,
        description=f"Manual/off-system loan repayment for {repayment.loan_account.loan_reference}",
        original_amount=repayment.amount,
        original_currency=repayment.currency,
        base_amount=repayment.amount,
        base_currency=repayment.loan_account.fund.base_currency,
        direction=LedgerTransaction.Direction.INFLOW,
        created_by=actor,
        member=repayment.member,
        notes=repayment.notes,
        transaction_reference=_loan_reference("FPF-LREPAY"),
        request=request,
    )
    ledger = post_transaction(ledger, approved_by=actor, request=request)
    before_state = serialize_instance(repayment)
    repayment.status = LoanRepayment.Status.POSTED
    repayment.linked_ledger_transaction = ledger
    repayment.posted_by = actor
    repayment.posted_at = timezone.now()
    repayment.save(update_fields=["status", "linked_ledger_transaction", "posted_by", "posted_at", "updated_at"])
    _apply_repayment_to_schedule(repayment, sign=1)
    account = recalculate_loan_balance(repayment.loan_account, actor=actor, request=request)
    _loan_account_decision(account, LoanAccountDecision.DecisionType.REPAYMENT_POSTED, actor=actor, notes=repayment.repayment_reference)
    write_audit_log("loan repayment posted", repayment, actor=actor, before_state=before_state, request=request)
    _safe_notification("loan_repayment_posted", repayment, actor, notify_loan_repayment_posted, repayment, actor=actor)
    return repayment


@transaction.atomic
def reverse_loan_repayment(repayment, actor, reason, request=None):
    if not can_reverse_loans(actor):
        raise PermissionDenied("Only a Founder Admin can reverse loan repayments.")
    if not (reason or "").strip():
        raise ValidationError("A reversal reason is required.")
    repayment = LoanRepayment.objects.select_for_update().select_related("loan_account").get(pk=repayment.pk)
    if repayment.status != LoanRepayment.Status.POSTED:
        raise ValidationError("Only posted repayments can be reversed.")
    before_state = serialize_instance(repayment)
    reversal = None
    if repayment.linked_ledger_transaction:
        reversal = reverse_transaction(repayment.linked_ledger_transaction, reversed_by=actor, reason=reason, request=request)
    repayment.status = LoanRepayment.Status.REVERSED
    repayment.linked_reversal_transaction = reversal
    repayment.reversed_by = actor
    repayment.reversed_at = timezone.now()
    repayment.reversal_reason = reason
    repayment.save(update_fields=["status", "linked_reversal_transaction", "reversed_by", "reversed_at", "reversal_reason", "updated_at"])
    _apply_repayment_to_schedule(repayment, sign=-1)
    account = recalculate_loan_balance(repayment.loan_account, actor=actor, request=request)
    _loan_account_decision(account, LoanAccountDecision.DecisionType.REPAYMENT_REVERSED, actor=actor, reason=reason, notes=repayment.repayment_reference)
    write_audit_log("loan repayment reversed", repayment, actor=actor, before_state=before_state, reason=reason, request=request)
    return repayment


@transaction.atomic
def reverse_loan_account(account, actor, reason, request=None):
    if not can_reverse_loans(actor):
        raise PermissionDenied("Only a Founder Admin can reverse loan accounts.")
    if not (reason or "").strip():
        raise ValidationError("A reversal reason is required.")
    account = LoanAccount.objects.select_for_update().get(pk=account.pk)
    if account.status == LoanAccount.Status.REVERSED:
        raise ValidationError("This loan account is already reversed.")
    for repayment in account.repayments.filter(status=LoanRepayment.Status.POSTED).order_by("-posted_at"):
        reverse_loan_repayment(repayment, actor, reason, request=request)
    reversal = None
    if account.linked_disbursement_ledger_transaction:
        reversal = reverse_transaction(account.linked_disbursement_ledger_transaction, reversed_by=actor, reason=reason, request=request)
    previous_status = account.status
    before_state = serialize_instance(account)
    account.status = LoanAccount.Status.REVERSED
    account.linked_reversal_ledger_transaction = reversal
    account.reversed_by = actor
    account.reversed_at = timezone.now()
    account.reversal_reason = reason
    account.save()
    _loan_account_decision(account, LoanAccountDecision.DecisionType.LOAN_REVERSED, actor=actor, previous_status=previous_status, reason=reason)
    write_audit_log("loan account reversed", account, actor=actor, before_state=before_state, reason=reason, request=request)
    return account


def reconcile_loan_accounts(fund=None):
    queryset = LoanAccount.objects.all()
    if fund is not None:
        queryset = queryset.filter(fund=fund)
    today = timezone.localdate()
    issues = []
    for account in queryset.select_related("member__user", "fund"):
        expected_total = quantize_money(account.principal_amount + account.total_interest_amount - account.total_repaid_amount)
        if account.outstanding_total != expected_total and account.status != LoanAccount.Status.REVERSED:
            issues.append(
                {
                    "loan_reference": account.loan_reference,
                    "issue": "balance_mismatch",
                    "expected": expected_total,
                    "actual": account.outstanding_total,
                }
            )
        overdue = account.repayment_schedules.filter(
            due_date__lt=today,
            status__in=[LoanRepaymentSchedule.Status.SCHEDULED, LoanRepaymentSchedule.Status.PARTIALLY_PAID],
        )
        overdue_rows = list(overdue)
        for schedule in overdue_rows:
            schedule.status = LoanRepaymentSchedule.Status.OVERDUE
            schedule.save(update_fields=["status", "updated_at"])
        if overdue_rows:
            issues.append(
                {
                    "loan_reference": account.loan_reference,
                    "issue": "overdue_repayments",
                    "count": len(overdue_rows),
                }
            )
        if account.status == LoanAccount.Status.ACTIVE and not account.repayment_schedules.exists():
            issues.append({"loan_reference": account.loan_reference, "issue": "missing_repayment_schedule"})
    return issues


def can_view_loan_account(user, account):
    return can_view_loans(user) or (getattr(user, "is_authenticated", False) and account.user_id == user.id)


def can_view_loan_application(user, application):
    return can_view_loans(user) or (getattr(user, "is_authenticated", False) and application.applicant_user_id == user.id)


def can_view_loan_guarantee(user, guarantor):
    return (
        can_view_loans(user)
        or (getattr(user, "is_authenticated", False) and guarantor.guarantor_user_id == user.id)
        or (getattr(user, "is_authenticated", False) and guarantor.loan_application.applicant_user_id == user.id)
    )


def protected_loan_evidence_download(evidence, user):
    if not can_view_loan_account(user, evidence.loan_account):
        raise PermissionDenied("You do not have permission to download this loan evidence.")
    return evidence.file


def member_loan_statement_summary(member, fund):
    policy = get_active_loan_policy(fund)
    if not policy.loan_statement_member_visible:
        return []
    accounts = LoanAccount.objects.filter(
        member=member,
        fund=fund,
        status__in=[LoanAccount.Status.ACTIVE, LoanAccount.Status.REPAID, LoanAccount.Status.APPROVED_NOT_DISBURSED, LoanAccount.Status.PENDING_DISBURSEMENT_EVIDENCE],
    ).select_related("currency")
    summaries = []
    for account in accounts:
        arrears_total = Decimal("0.00")
        active_restructure = None
        active_writeoff = None
        if policy.include_arrears_in_member_statement:
            arrears_total = quantize_money(
                account.arrears_records.filter(
                    status__in=[
                        LoanArrearsRecord.Status.OPEN,
                        LoanArrearsRecord.Status.PARTIALLY_RESOLVED,
                        LoanArrearsRecord.Status.ACCEPTED_RISK,
                    ]
                ).aggregate(total=Sum("total_overdue")).get("total")
                or Decimal("0.00")
            )
            active_restructure = (
                account.restructure_requests.exclude(
                    status__in=[
                        LoanRestructureRequest.Status.REJECTED,
                        LoanRestructureRequest.Status.CANCELLED,
                    ]
                )
                .order_by("-created_at")
                .first()
            )
            active_writeoff = (
                account.writeoff_requests.exclude(
                    status__in=[
                        LoanWriteOffRequest.Status.REJECTED,
                        LoanWriteOffRequest.Status.CANCELLED,
                    ]
                )
                .order_by("-created_at")
                .first()
            )
        next_due = (
            account.repayment_schedules.filter(
                status__in=[
                    LoanRepaymentSchedule.Status.SCHEDULED,
                    LoanRepaymentSchedule.Status.PARTIALLY_PAID,
                    LoanRepaymentSchedule.Status.OVERDUE,
                ]
            )
            .order_by("due_date", "installment_number")
            .first()
        )
        summaries.append(
            {
                "loan_reference": account.loan_reference,
                "status": account.get_status_display(),
                "principal_amount": account.principal_amount,
                "outstanding_total": account.outstanding_total,
                "currency": account.currency,
                "arrears_total": arrears_total,
                "next_due_date": next_due.due_date if next_due else None,
                "next_due_amount": quantize_money((next_due.total_due - next_due.total_paid) if next_due else Decimal("0.00")),
                "restructure_status": active_restructure.get_status_display() if active_restructure else "",
                "writeoff_status": active_writeoff.get_status_display() if active_writeoff else "",
            }
        )
    return summaries


def get_active_loan_risk_policy(fund):
    return get_active_loan_policy(fund)


def _loan_control_reference(prefix):
    return make_transaction_reference(prefix)


def _loan_control_decision(
    loan_account,
    decision_type,
    actor=None,
    *,
    arrears_record=None,
    restructure_request=None,
    writeoff_request=None,
    previous_status="",
    new_status="",
    reason="",
    notes="",
    governance_decision=None,
):
    return LoanControlDecision.objects.create(
        loan_account=loan_account,
        arrears_record=arrears_record,
        restructure_request=restructure_request,
        writeoff_request=writeoff_request,
        decision_type=decision_type,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        previous_status=previous_status or "",
        new_status=new_status or "",
        reason=reason or "",
        notes=notes or "",
        linked_governance_decision=governance_decision,
    )


def _arrears_stage_and_severity(days_overdue, policy):
    if days_overdue <= 0:
        return LoanArrearsRecord.ArrearsStage.CURRENT, LoanArrearsRecord.Severity.INFO
    if days_overdue <= policy.grace_period_days:
        return LoanArrearsRecord.ArrearsStage.GRACE_PERIOD, LoanArrearsRecord.Severity.INFO
    if days_overdue >= policy.default_watch_after_days_overdue:
        stage = LoanArrearsRecord.ArrearsStage.DEFAULT_WATCH
    elif days_overdue > 90:
        stage = LoanArrearsRecord.ArrearsStage.OVER_NINETY_DAYS
    elif days_overdue > 60:
        stage = LoanArrearsRecord.ArrearsStage.SIXTY_ONE_TO_NINETY_DAYS
    elif days_overdue > 30:
        stage = LoanArrearsRecord.ArrearsStage.THIRTY_ONE_TO_SIXTY_DAYS
    else:
        stage = LoanArrearsRecord.ArrearsStage.ONE_TO_THIRTY_DAYS
    if days_overdue >= policy.critical_after_days_overdue:
        severity = LoanArrearsRecord.Severity.CRITICAL
    elif days_overdue >= policy.high_risk_after_days_overdue:
        severity = LoanArrearsRecord.Severity.HIGH
    elif days_overdue >= policy.warning_after_days_overdue:
        severity = LoanArrearsRecord.Severity.WARNING
    else:
        severity = LoanArrearsRecord.Severity.INFO
    return stage, severity


@transaction.atomic
def create_or_update_loan_arrears_record(loan_account, schedule, as_of_date, actor=None):
    loan_account = LoanAccount.objects.select_for_update().get(pk=loan_account.pk)
    schedule = LoanRepaymentSchedule.objects.select_for_update().get(pk=schedule.pk) if schedule else None
    policy = get_active_loan_risk_policy(loan_account.fund)
    as_of_date = as_of_date or timezone.localdate()
    due_date = schedule.due_date if schedule else as_of_date
    days_overdue = max(0, (as_of_date - due_date).days)
    principal_overdue = quantize_money(max(Decimal("0.00"), (schedule.principal_due if schedule else Decimal("0.00")) - (schedule.principal_paid if schedule else Decimal("0.00"))))
    interest_overdue = quantize_money(max(Decimal("0.00"), (schedule.interest_due if schedule else Decimal("0.00")) - (schedule.interest_paid if schedule else Decimal("0.00"))))
    total_overdue = quantize_money(principal_overdue + interest_overdue)
    stage, severity = _arrears_stage_and_severity(days_overdue, policy)
    existing = LoanArrearsRecord.objects.filter(
        loan_account=loan_account,
        repayment_schedule=schedule,
        status__in=[
            LoanArrearsRecord.Status.OPEN,
            LoanArrearsRecord.Status.PARTIALLY_RESOLVED,
            LoanArrearsRecord.Status.ACCEPTED_RISK,
        ],
    ).first()
    if existing:
        before_state = serialize_instance(existing)
        previous_status = existing.status
        existing.severity = severity
        existing.arrears_stage = stage
        existing.latest_missed_due_date = due_date
        existing.days_overdue = days_overdue
        existing.principal_overdue = principal_overdue
        existing.interest_overdue = interest_overdue
        existing.total_overdue = total_overdue
        existing.total_outstanding_at_detection = loan_account.outstanding_total
        if total_overdue <= Decimal("0.00"):
            existing.status = LoanArrearsRecord.Status.RESOLVED
            existing.resolved_at = timezone.now()
            existing.resolved_by = actor if getattr(actor, "is_authenticated", False) else None
            existing.resolution_notes = "Resolved by arrears detection because schedule is fully paid."
        elif existing.status == LoanArrearsRecord.Status.OPEN and total_overdue < (schedule.total_due if schedule else total_overdue):
            existing.status = LoanArrearsRecord.Status.PARTIALLY_RESOLVED
        existing.save()
        decision_type = LoanControlDecision.DecisionType.ARREARS_UPDATED
        write_audit_log("loan arrears updated", existing, actor=actor, before_state=before_state)
    else:
        existing = LoanArrearsRecord.objects.create(
            arrears_reference=_loan_control_reference("FPF-LARR"),
            loan_account=loan_account,
            member=loan_account.member,
            fund=loan_account.fund,
            status=LoanArrearsRecord.Status.OPEN if total_overdue > Decimal("0.00") else LoanArrearsRecord.Status.RESOLVED,
            severity=severity,
            arrears_stage=stage,
            first_missed_due_date=due_date,
            latest_missed_due_date=due_date,
            days_overdue=days_overdue,
            principal_overdue=principal_overdue,
            interest_overdue=interest_overdue,
            total_overdue=total_overdue,
            total_outstanding_at_detection=loan_account.outstanding_total,
            repayment_schedule=schedule,
        )
        previous_status = ""
        decision_type = LoanControlDecision.DecisionType.ARREARS_DETECTED
        write_audit_log("loan arrears detected", existing, actor=actor)
    _loan_control_decision(
        loan_account,
        decision_type,
        actor=actor,
        arrears_record=existing,
        previous_status=previous_status,
        new_status=existing.status,
        notes=f"{days_overdue} day(s) overdue; {loan_account.currency.code} {total_overdue}.",
    )
    _safe_notification("loan_arrears_detected", existing, actor, queue_created_notification, event_type="loan_arrears_detected", recipient_user=loan_account.user, context={"loan_reference": loan_account.loan_reference, "days_overdue": days_overdue, "amount": f"{loan_account.currency.code} {total_overdue}", "loan_url": notification_app_url(f"/my/loans/accounts/{loan_account.pk}/")}, related_object=existing, actor=actor)
    return existing


def detect_loan_arrears(fund=None, as_of_date=None, actor=None):
    as_of_date = as_of_date or timezone.localdate()
    fund_qs = Fund.objects.filter(pk=fund.pk) if fund is not None else Fund.objects.all()
    created_or_updated = []
    resolved = []
    for fund_obj in fund_qs:
        policy = get_active_loan_risk_policy(fund_obj)
        if not policy.arrears_detection_enabled:
            continue
        schedules = LoanRepaymentSchedule.objects.filter(
            loan_account__fund=fund_obj,
            loan_account__status__in=[LoanAccount.Status.ACTIVE, LoanAccount.Status.REPAID, LoanAccount.Status.DEFAULTED],
            due_date__lt=as_of_date - timedelta(days=policy.grace_period_days),
        ).exclude(status__in=[LoanRepaymentSchedule.Status.PAID, LoanRepaymentSchedule.Status.CANCELLED, LoanRepaymentSchedule.Status.WAIVED])
        for schedule in schedules.select_related("loan_account__member", "loan_account__fund"):
            if schedule.total_paid < schedule.total_due:
                created_or_updated.append(create_or_update_loan_arrears_record(schedule.loan_account, schedule, as_of_date, actor=actor))
        open_records = LoanArrearsRecord.objects.filter(
            fund=fund_obj,
            status__in=[LoanArrearsRecord.Status.OPEN, LoanArrearsRecord.Status.PARTIALLY_RESOLVED],
            repayment_schedule__isnull=False,
        ).select_related("repayment_schedule", "loan_account")
        for record in open_records:
            if record.repayment_schedule.total_paid >= record.repayment_schedule.total_due:
                resolved.append(resolve_loan_arrears(record, actor, "Resolved by arrears detection because schedule is fully paid."))
    return {"records": created_or_updated, "resolved": resolved}


@transaction.atomic
def resolve_loan_arrears(arrears_record, actor, notes):
    if not can_review_loans(actor):
        raise PermissionDenied("You do not have permission to resolve loan arrears.")
    if not (notes or "").strip():
        raise ValidationError("Resolution notes are required.")
    arrears_record = LoanArrearsRecord.objects.select_for_update().get(pk=arrears_record.pk)
    previous_status = arrears_record.status
    before_state = serialize_instance(arrears_record)
    arrears_record.status = LoanArrearsRecord.Status.RESOLVED
    arrears_record.resolution_notes = notes
    arrears_record.resolved_at = timezone.now()
    arrears_record.resolved_by = actor
    arrears_record.last_reviewed_at = timezone.now()
    arrears_record.reviewed_by = actor
    arrears_record.save()
    _loan_control_decision(arrears_record.loan_account, LoanControlDecision.DecisionType.ARREARS_RESOLVED, actor=actor, arrears_record=arrears_record, previous_status=previous_status, new_status=arrears_record.status, reason=notes)
    write_audit_log("loan arrears resolved", arrears_record, actor=actor, before_state=before_state, reason=notes)
    return arrears_record


@transaction.atomic
def accept_loan_arrears_risk(arrears_record, actor, reason, governance_decision=None):
    if not can_approve_loans(actor):
        raise PermissionDenied("Only a Founder Admin can accept loan arrears risk.")
    if not (reason or "").strip():
        raise ValidationError("A reason is required to accept arrears risk.")
    arrears_record = LoanArrearsRecord.objects.select_for_update().get(pk=arrears_record.pk)
    previous_status = arrears_record.status
    before_state = serialize_instance(arrears_record)
    arrears_record.status = LoanArrearsRecord.Status.ACCEPTED_RISK
    arrears_record.linked_governance_decision = governance_decision
    arrears_record.last_reviewed_at = timezone.now()
    arrears_record.reviewed_by = actor
    arrears_record.notes = f"{arrears_record.notes}\nAccepted risk: {reason}".strip()
    arrears_record.save()
    _loan_control_decision(arrears_record.loan_account, LoanControlDecision.DecisionType.ARREARS_ACCEPTED_RISK, actor=actor, arrears_record=arrears_record, previous_status=previous_status, new_status=arrears_record.status, reason=reason, governance_decision=governance_decision)
    write_audit_log("loan arrears risk accepted", arrears_record, actor=actor, before_state=before_state, reason=reason)
    return arrears_record


@transaction.atomic
def calculate_guarantor_exposure(loan_account, actor=None):
    loan_account = LoanAccount.objects.select_for_update().get(pk=loan_account.pk)
    overdue_total = LoanArrearsRecord.objects.filter(
        loan_account=loan_account,
        status__in=[LoanArrearsRecord.Status.OPEN, LoanArrearsRecord.Status.PARTIALLY_RESOLVED, LoanArrearsRecord.Status.ACCEPTED_RISK],
    ).aggregate(total=Sum("total_overdue")).get("total") or Decimal("0.00")
    exposures = []
    guarantors = LoanGuarantor.objects.filter(
        loan_application=loan_account.loan_application,
        status=LoanGuarantor.Status.ACCEPTED,
    ).select_related("guarantor_member", "guarantor_user")
    for guarantor in guarantors:
        guaranteed_amount = guarantor.guaranteed_amount
        if guaranteed_amount is None and guarantor.guarantee_percent is not None:
            guaranteed_amount = quantize_money(loan_account.principal_amount * guarantor.guarantee_percent / Decimal("100.0000"))
        guaranteed_amount = guaranteed_amount or loan_account.principal_amount
        current_exposure = quantize_money(min(guaranteed_amount, loan_account.outstanding_total))
        status = LoanGuarantorExposure.Status.ACTIVE
        if current_exposure <= Decimal("0.00"):
            status = LoanGuarantorExposure.Status.RELEASED
        elif current_exposure < guaranteed_amount:
            status = LoanGuarantorExposure.Status.REDUCED
        exposure, created = LoanGuarantorExposure.objects.get_or_create(
            loan_account=loan_account,
            guarantor=guarantor,
            defaults={
                "exposure_reference": _loan_control_reference("FPF-LGEXP"),
                "guarantor_member": guarantor.guarantor_member,
                "borrower_member": loan_account.member,
                "fund": loan_account.fund,
                "guaranteed_amount": quantize_money(guaranteed_amount),
                "exposure_percent": guarantor.guarantee_percent,
            },
        )
        before_state = serialize_instance(exposure)
        exposure.guarantor_member = guarantor.guarantor_member
        exposure.borrower_member = loan_account.member
        exposure.fund = loan_account.fund
        exposure.guaranteed_amount = quantize_money(guaranteed_amount)
        exposure.exposure_percent = guarantor.guarantee_percent
        exposure.current_exposure_amount = current_exposure
        exposure.borrower_outstanding_balance = loan_account.outstanding_total
        exposure.borrower_total_overdue = quantize_money(overdue_total)
        exposure.status = status
        exposure.last_calculated_at = timezone.now()
        if status == LoanGuarantorExposure.Status.RELEASED and exposure.released_at is None:
            exposure.released_at = timezone.now()
            exposure.released_by = actor if getattr(actor, "is_authenticated", False) else None
            exposure.release_reason = "Exposure reduced to zero by loan balance."
        exposure.save()
        write_audit_log("loan guarantor exposure calculated", exposure, actor=actor, before_state=None if created else before_state)
        _loan_control_decision(loan_account, LoanControlDecision.DecisionType.GUARANTOR_EXPOSURE_CALCULATED, actor=actor, notes=f"{guarantor.guarantor_user.email}: {current_exposure}")
        exposures.append(exposure)
    return exposures


def recalculate_all_guarantor_exposures(fund=None, actor=None):
    queryset = LoanAccount.objects.exclude(status__in=[LoanAccount.Status.CANCELLED, LoanAccount.Status.REVERSED])
    if fund is not None:
        queryset = queryset.filter(fund=fund)
    exposures = []
    for account in queryset:
        exposures.extend(calculate_guarantor_exposure(account, actor=actor))
    return exposures


@transaction.atomic
def _create_loan_reminder(loan_account, reminder_type, scheduled_for, actor=None, schedule=None, notes="", event_type=None):
    policy = get_active_loan_risk_policy(loan_account.fund)
    since = timezone.now() - timedelta(days=max(1, policy.overdue_reminder_frequency_days))
    duplicate = LoanReminderRecord.objects.filter(
        loan_account=loan_account,
        repayment_schedule=schedule,
        reminder_type=reminder_type,
        created_at__gte=since,
    ).first()
    if duplicate:
        return duplicate
    reminder = LoanReminderRecord.objects.create(
        reminder_reference=_loan_control_reference("FPF-LREM"),
        loan_account=loan_account,
        repayment_schedule=schedule,
        member=loan_account.member,
        reminder_type=reminder_type,
        scheduled_for=scheduled_for,
        generated_by=actor if getattr(actor, "is_authenticated", False) else None,
        notes=notes,
    )
    try:
        message = queue_created_notification(
            event_type=event_type or "loan_repayment_due",
            recipient_user=loan_account.user,
            context={
                "loan_reference": loan_account.loan_reference,
                "due_date": schedule.due_date if schedule else "",
                "amount": f"{loan_account.currency.code} {schedule.total_due - schedule.total_paid if schedule else loan_account.outstanding_total}",
                "loan_url": notification_app_url(f"/my/loans/accounts/{loan_account.pk}/"),
            },
            related_object=reminder,
            actor=actor,
        )
        reminder.notification_message = message
        reminder.status = LoanReminderRecord.Status.QUEUED if message and message.status == NotificationMessage.Status.QUEUED else LoanReminderRecord.Status.SKIPPED
    except Exception as exc:
        reminder.status = LoanReminderRecord.Status.FAILED
        reminder.notes = f"{reminder.notes}\nNotification failed: {exc}".strip()
    reminder.save()
    _loan_control_decision(loan_account, LoanControlDecision.DecisionType.REMINDER_GENERATED, actor=actor, notes=reminder.get_reminder_type_display())
    write_audit_log("loan reminder generated", reminder, actor=actor)
    return reminder


def generate_loan_repayment_reminders(as_of_date=None, actor=None):
    as_of_date = as_of_date or timezone.localdate()
    generated = []
    for account in LoanAccount.objects.filter(status=LoanAccount.Status.ACTIVE).select_related("fund", "currency", "user", "member"):
        policy = get_active_loan_risk_policy(account.fund)
        due_from = as_of_date
        due_to = as_of_date + timedelta(days=policy.reminder_days_before_due)
        if policy.send_repayment_due_reminders:
            for schedule in account.repayment_schedules.filter(due_date__range=(due_from, due_to)).exclude(status__in=[LoanRepaymentSchedule.Status.PAID, LoanRepaymentSchedule.Status.CANCELLED, LoanRepaymentSchedule.Status.WAIVED]):
                reminder_type = LoanReminderRecord.ReminderType.DUE_TODAY if schedule.due_date == as_of_date else LoanReminderRecord.ReminderType.UPCOMING_DUE
                generated.append(_create_loan_reminder(account, reminder_type, timezone.now(), actor=actor, schedule=schedule, event_type="loan_repayment_due"))
        if policy.send_overdue_reminders:
            for schedule in account.repayment_schedules.filter(due_date__lt=as_of_date).exclude(status__in=[LoanRepaymentSchedule.Status.PAID, LoanRepaymentSchedule.Status.CANCELLED, LoanRepaymentSchedule.Status.WAIVED]):
                if schedule.total_paid < schedule.total_due:
                    generated.append(_create_loan_reminder(account, LoanReminderRecord.ReminderType.OVERDUE, timezone.now(), actor=actor, schedule=schedule, event_type="loan_repayment_overdue"))
    return generated


@transaction.atomic
def create_loan_collection_note(loan_account, actor, data):
    if not can_review_loans(actor):
        raise PermissionDenied("You do not have permission to create loan collection notes.")
    if not (data.get("note_text") or "").strip():
        raise ValidationError("Collection note text is required.")
    note = LoanCollectionNote.objects.create(
        note_reference=_loan_control_reference("FPF-LNOTE"),
        loan_account=loan_account,
        member=loan_account.member,
        created_by=actor,
        **data,
    )
    _loan_control_decision(loan_account, LoanControlDecision.DecisionType.COLLECTION_NOTE_ADDED, actor=actor, notes=note.get_note_type_display())
    write_audit_log("loan collection note added", note, actor=actor)
    if note.visibility == LoanCollectionNote.Visibility.MEMBER_VISIBLE:
        _safe_notification("loan_collection_note_member_visible", note, actor, queue_created_notification, event_type="loan_collection_note_member_visible", recipient_user=loan_account.user, context={"loan_reference": loan_account.loan_reference, "loan_url": notification_app_url(f"/my/loans/accounts/{loan_account.pk}/")}, related_object=note, actor=actor)
    return note


@transaction.atomic
def create_loan_restructure_request(loan_account, actor, data):
    if actor != loan_account.user and not can_review_loans(actor):
        raise PermissionDenied("You can only request restructures for your own loan.")
    if not (data.get("reason") or "").strip():
        raise ValidationError("A restructure reason is required.")
    restructure = LoanRestructureRequest.objects.create(
        restructure_reference=_loan_control_reference("FPF-LREST"),
        loan_account=loan_account,
        member=loan_account.member,
        fund=loan_account.fund,
        current_outstanding_principal=loan_account.outstanding_principal,
        current_outstanding_interest=loan_account.outstanding_interest,
        current_outstanding_total=loan_account.outstanding_total,
        **data,
    )
    _loan_control_decision(loan_account, LoanControlDecision.DecisionType.RESTRUCTURE_REQUESTED, actor=actor, restructure_request=restructure, new_status=restructure.status, reason=restructure.reason)
    write_audit_log("loan restructure requested", restructure, actor=actor)
    return restructure


@transaction.atomic
def submit_loan_restructure_request(request, actor):
    restructure = LoanRestructureRequest.objects.select_for_update().get(pk=request.pk)
    if actor != restructure.loan_account.user and not can_review_loans(actor):
        raise PermissionDenied("You cannot submit this restructure request.")
    if restructure.status != LoanRestructureRequest.Status.DRAFT:
        raise ValidationError("Only draft restructure requests can be submitted.")
    previous_status = restructure.status
    restructure.status = LoanRestructureRequest.Status.SUBMITTED
    restructure.save(update_fields=["status", "updated_at"])
    _loan_control_decision(restructure.loan_account, LoanControlDecision.DecisionType.RESTRUCTURE_REQUESTED, actor=actor, restructure_request=restructure, previous_status=previous_status, new_status=restructure.status)
    write_audit_log("loan restructure submitted", restructure, actor=actor)
    _safe_notification("loan_restructure_status_changed", restructure, actor, queue_created_notification, event_type="loan_restructure_status_changed", recipient_user=restructure.loan_account.user, context={"loan_reference": restructure.loan_account.loan_reference, "status": restructure.get_status_display(), "loan_url": notification_app_url(f"/my/loans/accounts/{restructure.loan_account.pk}/")}, related_object=restructure, actor=actor)
    return restructure


@transaction.atomic
def approve_loan_restructure_request(request, actor, reason=None, governance_decision=None):
    if not can_approve_loans(actor):
        raise PermissionDenied("Only a Founder Admin can approve restructures.")
    restructure = LoanRestructureRequest.objects.select_for_update().get(pk=request.pk)
    policy = get_active_loan_risk_policy(restructure.fund)
    if policy.require_governance_for_restructure and governance_decision is None:
        raise ValidationError("A governance decision is required for restructure approval.")
    if restructure.status not in {LoanRestructureRequest.Status.SUBMITTED, LoanRestructureRequest.Status.UNDER_REVIEW}:
        raise ValidationError("This restructure request cannot be approved.")
    previous_status = restructure.status
    before_state = serialize_instance(restructure)
    restructure.status = LoanRestructureRequest.Status.APPROVED
    restructure.reviewed_by = actor
    restructure.reviewed_at = timezone.now()
    restructure.approved_by = actor
    restructure.approved_at = timezone.now()
    restructure.linked_governance_decision = governance_decision
    restructure.save()
    _loan_control_decision(restructure.loan_account, LoanControlDecision.DecisionType.RESTRUCTURE_APPROVED, actor=actor, restructure_request=restructure, previous_status=previous_status, new_status=restructure.status, reason=reason or "", governance_decision=governance_decision)
    write_audit_log("loan restructure approved", restructure, actor=actor, before_state=before_state, reason=reason)
    _safe_notification("loan_restructure_status_changed", restructure, actor, queue_created_notification, event_type="loan_restructure_status_changed", recipient_user=restructure.loan_account.user, context={"loan_reference": restructure.loan_account.loan_reference, "status": restructure.get_status_display(), "loan_url": notification_app_url(f"/my/loans/accounts/{restructure.loan_account.pk}/")}, related_object=restructure, actor=actor)
    return restructure


@transaction.atomic
def reject_loan_restructure_request(request, actor, reason):
    if not can_approve_loans(actor):
        raise PermissionDenied("Only a Founder Admin can reject restructures.")
    if not (reason or "").strip():
        raise ValidationError("A rejection reason is required.")
    restructure = LoanRestructureRequest.objects.select_for_update().get(pk=request.pk)
    previous_status = restructure.status
    before_state = serialize_instance(restructure)
    restructure.status = LoanRestructureRequest.Status.REJECTED
    restructure.rejected_by = actor
    restructure.rejected_at = timezone.now()
    restructure.rejection_reason = reason
    restructure.save()
    _loan_control_decision(restructure.loan_account, LoanControlDecision.DecisionType.RESTRUCTURE_REJECTED, actor=actor, restructure_request=restructure, previous_status=previous_status, new_status=restructure.status, reason=reason)
    write_audit_log("loan restructure rejected", restructure, actor=actor, before_state=before_state, reason=reason)
    return restructure


@transaction.atomic
def implement_loan_restructure_request(request, actor, reason=None):
    if not can_approve_loans(actor):
        raise PermissionDenied("Only a Founder Admin can implement restructures.")
    restructure = LoanRestructureRequest.objects.select_for_update().select_related("loan_account").get(pk=request.pk)
    if restructure.status != LoanRestructureRequest.Status.APPROVED:
        raise ValidationError("Only approved restructure requests can be implemented.")
    account = recalculate_loan_balance(restructure.loan_account, actor=actor)
    effective_date = restructure.proposed_next_due_date or timezone.localdate()
    future_schedules = account.repayment_schedules.filter(due_date__gte=effective_date, total_paid=Decimal("0.00")).exclude(status__in=[LoanRepaymentSchedule.Status.PAID, LoanRepaymentSchedule.Status.CANCELLED, LoanRepaymentSchedule.Status.WAIVED])
    cancelled = future_schedules.update(status=LoanRepaymentSchedule.Status.CANCELLED, updated_at=timezone.now())
    term = restructure.proposed_term_months or max(1, cancelled or account.term_months)
    next_installment = (account.repayment_schedules.aggregate(max_number=Max("installment_number")).get("max_number") or 0) + 1
    principal_remaining = account.outstanding_principal
    interest_remaining = account.outstanding_interest
    created = []
    for index in range(int(term)):
        if index == int(term) - 1:
            principal_due = quantize_money(principal_remaining)
            interest_due = quantize_money(interest_remaining)
        else:
            principal_due = quantize_money(account.outstanding_principal / Decimal(term))
            interest_due = quantize_money(account.outstanding_interest / Decimal(term))
            principal_remaining = quantize_money(principal_remaining - principal_due)
            interest_remaining = quantize_money(interest_remaining - interest_due)
        due_date = effective_date if index == 0 else _add_months(effective_date, index)
        created.append(
            LoanRepaymentSchedule.objects.create(
                loan_account=account,
                installment_number=next_installment + index,
                due_date=due_date,
                principal_due=principal_due,
                interest_due=interest_due,
                total_due=quantize_money(principal_due + interest_due),
            )
        )
    previous_status = restructure.status
    before_state = serialize_instance(restructure)
    restructure.status = LoanRestructureRequest.Status.IMPLEMENTED
    restructure.implemented_by = actor
    restructure.implemented_at = timezone.now()
    restructure.impact_summary = f"Cancelled {cancelled} unpaid future schedule row(s); created {len(created)} replacement row(s)."
    restructure.save()
    if restructure.proposed_term_months:
        account.term_months = restructure.proposed_term_months
    if restructure.proposed_interest_rate_percent is not None and get_active_loan_risk_policy(account.fund).allow_interest_adjustment_on_restructure:
        account.interest_rate_percent = restructure.proposed_interest_rate_percent
    account.save()
    _loan_control_decision(account, LoanControlDecision.DecisionType.RESTRUCTURE_IMPLEMENTED, actor=actor, restructure_request=restructure, previous_status=previous_status, new_status=restructure.status, reason=reason or "", notes=restructure.impact_summary)
    write_audit_log("loan restructure implemented", restructure, actor=actor, before_state=before_state, reason=reason)
    _safe_notification("loan_restructure_status_changed", restructure, actor, queue_created_notification, event_type="loan_restructure_status_changed", recipient_user=account.user, context={"loan_reference": account.loan_reference, "status": restructure.get_status_display(), "loan_url": notification_app_url(f"/my/loans/accounts/{account.pk}/")}, related_object=restructure, actor=actor)
    return restructure


@transaction.atomic
def create_loan_writeoff_request(loan_account, actor, data):
    if not can_review_loans(actor):
        raise PermissionDenied("You do not have permission to request write-offs.")
    principal = quantize_money(data.get("requested_principal_writeoff") or Decimal("0.00"))
    interest = quantize_money(data.get("requested_interest_writeoff") or Decimal("0.00"))
    if data.get("writeoff_type") == LoanWriteOffRequest.WriteOffType.FULL:
        principal = loan_account.outstanding_principal
        interest = loan_account.outstanding_interest
    if principal < Decimal("0.00") or interest < Decimal("0.00") or principal + interest <= Decimal("0.00"):
        raise ValidationError("Write-off amount must be positive.")
    if principal > loan_account.outstanding_principal or interest > loan_account.outstanding_interest:
        raise ValidationError("Write-off cannot exceed current outstanding balance.")
    writeoff = LoanWriteOffRequest.objects.create(
        writeoff_reference=_loan_control_reference("FPF-LWOFF"),
        loan_account=loan_account,
        member=loan_account.member,
        fund=loan_account.fund,
        requested_principal_writeoff=principal,
        requested_interest_writeoff=interest,
        requested_total_writeoff=quantize_money(principal + interest),
        created_by=actor,
        **{key: value for key, value in data.items() if key not in {"requested_principal_writeoff", "requested_interest_writeoff", "requested_total_writeoff"}},
    )
    _loan_control_decision(loan_account, LoanControlDecision.DecisionType.WRITEOFF_REQUESTED, actor=actor, writeoff_request=writeoff, new_status=writeoff.status, reason=writeoff.reason)
    write_audit_log("loan write-off requested", writeoff, actor=actor)
    return writeoff


@transaction.atomic
def submit_loan_writeoff_request(request, actor):
    writeoff = LoanWriteOffRequest.objects.select_for_update().get(pk=request.pk)
    if not can_review_loans(actor):
        raise PermissionDenied("You do not have permission to submit write-offs.")
    if writeoff.status != LoanWriteOffRequest.Status.DRAFT:
        raise ValidationError("Only draft write-off requests can be submitted.")
    previous_status = writeoff.status
    writeoff.status = LoanWriteOffRequest.Status.SUBMITTED
    writeoff.save(update_fields=["status", "updated_at"])
    _loan_control_decision(writeoff.loan_account, LoanControlDecision.DecisionType.WRITEOFF_REQUESTED, actor=actor, writeoff_request=writeoff, previous_status=previous_status, new_status=writeoff.status)
    write_audit_log("loan write-off submitted", writeoff, actor=actor)
    return writeoff


@transaction.atomic
def approve_loan_writeoff_request(request, actor, reason=None, governance_decision=None):
    if not can_approve_loans(actor):
        raise PermissionDenied("Only a Founder Admin can approve write-offs.")
    writeoff = LoanWriteOffRequest.objects.select_for_update().get(pk=request.pk)
    policy = get_active_loan_risk_policy(writeoff.fund)
    if policy.require_governance_for_writeoff and governance_decision is None:
        raise ValidationError("A governance decision is required for write-off approval.")
    if writeoff.status not in {LoanWriteOffRequest.Status.SUBMITTED, LoanWriteOffRequest.Status.UNDER_REVIEW}:
        raise ValidationError("This write-off request cannot be approved.")
    previous_status = writeoff.status
    before_state = serialize_instance(writeoff)
    writeoff.status = LoanWriteOffRequest.Status.APPROVED
    writeoff.reviewed_by = actor
    writeoff.reviewed_at = timezone.now()
    writeoff.approved_by = actor
    writeoff.approved_at = timezone.now()
    writeoff.linked_governance_decision = governance_decision
    writeoff.save()
    _loan_control_decision(writeoff.loan_account, LoanControlDecision.DecisionType.WRITEOFF_APPROVED, actor=actor, writeoff_request=writeoff, previous_status=previous_status, new_status=writeoff.status, reason=reason or "", governance_decision=governance_decision)
    write_audit_log("loan write-off approved", writeoff, actor=actor, before_state=before_state, reason=reason)
    return writeoff


@transaction.atomic
def reject_loan_writeoff_request(request, actor, reason):
    if not can_approve_loans(actor):
        raise PermissionDenied("Only a Founder Admin can reject write-offs.")
    if not (reason or "").strip():
        raise ValidationError("A rejection reason is required.")
    writeoff = LoanWriteOffRequest.objects.select_for_update().get(pk=request.pk)
    previous_status = writeoff.status
    before_state = serialize_instance(writeoff)
    writeoff.status = LoanWriteOffRequest.Status.REJECTED
    writeoff.rejected_by = actor
    writeoff.rejected_at = timezone.now()
    writeoff.rejection_reason = reason
    writeoff.save()
    _loan_control_decision(writeoff.loan_account, LoanControlDecision.DecisionType.WRITEOFF_REJECTED, actor=actor, writeoff_request=writeoff, previous_status=previous_status, new_status=writeoff.status, reason=reason)
    write_audit_log("loan write-off rejected", writeoff, actor=actor, before_state=before_state, reason=reason)
    return writeoff


@transaction.atomic
def post_loan_writeoff(request, actor, reason=None):
    if not can_approve_loans(actor):
        raise PermissionDenied("Only a Founder Admin can post write-offs.")
    writeoff = LoanWriteOffRequest.objects.select_for_update().select_related("loan_account__fund", "loan_account__currency").get(pk=request.pk)
    if writeoff.status != LoanWriteOffRequest.Status.APPROVED:
        raise ValidationError("Only approved write-offs can be posted.")
    policy = get_active_loan_risk_policy(writeoff.fund)
    if policy.require_backup_before_writeoff_posting and not _loan_has_recent_backup(writeoff.fund):
        raise ValidationError("A recent completed or verified backup is required before posting write-off.")
    ledger = create_draft_transaction(
        fund=writeoff.fund,
        transaction_type=LedgerTransaction.TransactionType.LOAN_WRITE_OFF,
        transaction_date=timezone.localdate(),
        description=f"Loan write-off for {writeoff.loan_account.loan_reference}",
        original_amount=writeoff.requested_total_writeoff,
        original_currency=writeoff.loan_account.currency,
        base_amount=writeoff.requested_total_writeoff,
        base_currency=writeoff.fund.base_currency,
        direction=LedgerTransaction.Direction.NEUTRAL,
        created_by=actor,
        member=writeoff.member,
        notes=reason or writeoff.reason,
        transaction_reference=_loan_control_reference("FPF-LWOLED"),
    )
    ledger = post_transaction(ledger, approved_by=actor)
    previous_status = writeoff.status
    before_state = serialize_instance(writeoff)
    writeoff.status = LoanWriteOffRequest.Status.POSTED
    writeoff.posted_by = actor
    writeoff.posted_at = timezone.now()
    writeoff.linked_writeoff_ledger_transaction = ledger
    writeoff.save()
    account = recalculate_loan_balance(writeoff.loan_account, actor=actor)
    if account.outstanding_total <= Decimal("0.00"):
        account.status = LoanAccount.Status.WRITTEN_OFF
        account.save()
    _loan_control_decision(account, LoanControlDecision.DecisionType.WRITEOFF_POSTED, actor=actor, writeoff_request=writeoff, previous_status=previous_status, new_status=writeoff.status, reason=reason or "")
    write_audit_log("loan write-off posted", writeoff, actor=actor, before_state=before_state, reason=reason)
    return writeoff


@transaction.atomic
def reverse_loan_writeoff(request, actor, reason):
    if not can_reverse_loans(actor):
        raise PermissionDenied("Only a Founder Admin can reverse write-offs.")
    if not (reason or "").strip():
        raise ValidationError("A reversal reason is required.")
    writeoff = LoanWriteOffRequest.objects.select_for_update().select_related("loan_account").get(pk=request.pk)
    if writeoff.status != LoanWriteOffRequest.Status.POSTED:
        raise ValidationError("Only posted write-offs can be reversed.")
    reversal = reverse_transaction(writeoff.linked_writeoff_ledger_transaction, reversed_by=actor, reason=reason) if writeoff.linked_writeoff_ledger_transaction else None
    previous_status = writeoff.status
    before_state = serialize_instance(writeoff)
    writeoff.status = LoanWriteOffRequest.Status.REVERSED
    writeoff.linked_reversal_ledger_transaction = reversal
    writeoff.reversed_by = actor
    writeoff.reversed_at = timezone.now()
    writeoff.reversal_reason = reason
    writeoff.save()
    account = recalculate_loan_balance(writeoff.loan_account, actor=actor)
    if account.status == LoanAccount.Status.WRITTEN_OFF and account.outstanding_total > Decimal("0.00"):
        account.status = LoanAccount.Status.ACTIVE
        account.save()
    _loan_control_decision(account, LoanControlDecision.DecisionType.WRITEOFF_REVERSED, actor=actor, writeoff_request=writeoff, previous_status=previous_status, new_status=writeoff.status, reason=reason)
    write_audit_log("loan write-off reversed", writeoff, actor=actor, before_state=before_state, reason=reason)
    return writeoff


def reconcile_loan_arrears_and_exposure(fund=None):
    queryset = LoanAccount.objects.all()
    if fund is not None:
        queryset = queryset.filter(fund=fund)
    issues = []
    for account in queryset:
        overdue = account.repayment_schedules.filter(due_date__lt=timezone.localdate()).exclude(status__in=[LoanRepaymentSchedule.Status.PAID, LoanRepaymentSchedule.Status.CANCELLED, LoanRepaymentSchedule.Status.WAIVED])
        for schedule in overdue:
            has_arrears = LoanArrearsRecord.objects.filter(loan_account=account, repayment_schedule=schedule).exclude(status=LoanArrearsRecord.Status.RESOLVED).exists()
            if schedule.total_paid < schedule.total_due and not has_arrears:
                issues.append({"loan_reference": account.loan_reference, "issue": "overdue_schedule_without_arrears", "schedule": schedule.installment_number})
        for record in account.arrears_records.filter(status__in=[LoanArrearsRecord.Status.OPEN, LoanArrearsRecord.Status.PARTIALLY_RESOLVED]):
            if record.repayment_schedule and record.repayment_schedule.total_paid >= record.repayment_schedule.total_due:
                issues.append({"loan_reference": account.loan_reference, "issue": "arrears_for_paid_schedule", "arrears_reference": record.arrears_reference})
        expected_exposure = quantize_money(min(account.outstanding_total, account.principal_amount))
        for exposure in account.guarantor_exposures.exclude(status=LoanGuarantorExposure.Status.RELEASED):
            if exposure.current_exposure_amount > expected_exposure:
                issues.append({"loan_reference": account.loan_reference, "issue": "guarantor_exposure_exceeds_balance", "exposure_reference": exposure.exposure_reference})
        for restructure in account.restructure_requests.filter(status=LoanRestructureRequest.Status.APPROVED):
            issues.append({"loan_reference": account.loan_reference, "issue": "approved_restructure_not_implemented", "restructure_reference": restructure.restructure_reference})
        for writeoff in account.writeoff_requests.filter(status=LoanWriteOffRequest.Status.POSTED, linked_writeoff_ledger_transaction__isnull=True):
            issues.append({"loan_reference": account.loan_reference, "issue": "writeoff_posted_without_ledger", "writeoff_reference": writeoff.writeoff_reference})
        for reminder in account.reminder_records.filter(status=LoanReminderRecord.Status.QUEUED, notification_message__isnull=True):
            issues.append({"loan_reference": account.loan_reference, "issue": "reminder_without_notification", "reminder_reference": reminder.reminder_reference})
    return issues


def get_base_currency():
    return Currency.objects.get(code="GBP")


def ensure_member_account(member, fund, actor=None, request=None):
    account, created = MemberAccount.objects.get_or_create(
        member=member,
        fund=fund,
        defaults={
            "status": MemberAccount.Status.ACTIVE,
            "joined_at": timezone.localdate(),
        },
    )
    if created:
        write_audit_log("member account created", account, actor=actor, request=request)
    return account, created


def calculate_current_nav(fund):
    total = Decimal("0.00")
    transactions = LedgerTransaction.objects.filter(
        fund=fund,
        status__in=[LedgerTransaction.Status.POSTED, LedgerTransaction.Status.REVERSED],
    )
    for ledger_transaction in transactions:
        total += ledger_transaction.signed_base_amount()
    try:
        total += calculate_portfolio_value(fund)
    except Exception:
        pass
    return quantize_money(total)


def calculate_total_units(fund):
    total = (
        MemberAccount.objects.filter(fund=fund)
        .aggregate(total=Sum("total_units"))
        .get("total")
        or Decimal("0.000000")
    )
    return quantize_units(total)


def calculate_current_unit_price(fund):
    total_units = calculate_total_units(fund)
    if total_units == Decimal("0.000000"):
        return INITIAL_UNIT_PRICE
    nav = calculate_current_nav(fund)
    return quantize_units(nav / total_units)


def calculate_unit_price_with_total_units(fund, total_units):
    total_units = quantize_units(total_units)
    if total_units == Decimal("0.000000"):
        return INITIAL_UNIT_PRICE
    return quantize_units(calculate_current_nav(fund) / total_units)


def refresh_member_account_value(account):
    unit_price = calculate_current_unit_price(account.fund)
    account.current_value_base = quantize_money(account.total_units * unit_price)
    account.save(update_fields=["current_value_base", "updated_at"])
    return account


@transaction.atomic
def create_draft_transaction(
    *,
    fund,
    transaction_type,
    transaction_date,
    description,
    original_amount,
    original_currency,
    base_amount,
    base_currency,
    direction,
    created_by,
    member=None,
    exchange_rate_used=None,
    notes="",
    transaction_reference=None,
    supporting_document=None,
    request=None,
):
    if transaction_type == LedgerTransaction.TransactionType.ADJUSTMENT and not notes.strip():
        raise ValidationError("Adjustments require a reason in notes.")
    if Decimal(original_amount) < 0 or Decimal(base_amount) < 0:
        raise ValidationError("Ledger amounts must be positive; use direction for inflow or outflow.")
    if transaction_type == LedgerTransaction.TransactionType.CONTRIBUTION and member is None:
        raise ValidationError("Contribution transactions require a member.")
    if not transaction_reference:
        transaction_reference = make_transaction_reference()

    ledger_transaction = LedgerTransaction.objects.create(
        transaction_reference=transaction_reference,
        transaction_type=transaction_type,
        fund=fund,
        member=member,
        transaction_date=transaction_date,
        description=description,
        original_amount=quantize_money(original_amount),
        original_currency=original_currency,
        base_amount=quantize_money(base_amount),
        base_currency=base_currency,
        exchange_rate_used=exchange_rate_used,
        direction=direction,
        created_by=created_by,
        notes=notes,
        supporting_document=supporting_document,
    )
    write_audit_log("ledger transaction created", ledger_transaction, actor=created_by, request=request)
    return ledger_transaction


@transaction.atomic
def post_transaction(ledger_transaction, *, approved_by, request=None):
    ledger_transaction = LedgerTransaction.objects.select_for_update().get(pk=ledger_transaction.pk)
    if ledger_transaction.status != LedgerTransaction.Status.DRAFT:
        raise ValidationError("Only draft transactions can be posted.")
    if not can_post_transaction(approved_by, ledger_transaction):
        raise PermissionDenied("You do not have permission to post this transaction.")
    if ledger_transaction.transaction_type == LedgerTransaction.TransactionType.ADJUSTMENT and not ledger_transaction.notes.strip():
        raise ValidationError("Adjustments require a reason in notes.")

    pre_post_unit_price = calculate_current_unit_price(ledger_transaction.fund)
    before_state = serialize_instance(ledger_transaction)
    ledger_transaction.status = LedgerTransaction.Status.POSTED
    ledger_transaction.approved_by = approved_by
    ledger_transaction.posted_date = timezone.localdate()
    ledger_transaction.posted_at = timezone.now()
    ledger_transaction.save()
    write_audit_log(
        "ledger transaction posted",
        ledger_transaction,
        actor=approved_by,
        before_state=before_state,
        request=request,
    )

    if ledger_transaction.transaction_type == LedgerTransaction.TransactionType.CONTRIBUTION:
        issue_units_for_contribution(ledger_transaction, unit_price=pre_post_unit_price, actor=approved_by, request=request)

    return ledger_transaction


@transaction.atomic
def issue_units_for_contribution(ledger_transaction, *, unit_price=None, actor=None, request=None):
    if ledger_transaction.status != LedgerTransaction.Status.POSTED:
        raise ValidationError("Units can only be issued for posted contribution transactions.")
    if ledger_transaction.transaction_type != LedgerTransaction.TransactionType.CONTRIBUTION:
        raise ValidationError("Only contribution transactions issue units in Milestone 2.")
    if ledger_transaction.member is None:
        raise ValidationError("Contribution transactions require a member before units can be issued.")
    if UnitTransaction.objects.filter(ledger_transaction=ledger_transaction).exists():
        return ledger_transaction.unit_transactions.first()

    unit_price = quantize_units(unit_price or calculate_current_unit_price(ledger_transaction.fund))
    if unit_price <= Decimal("0.000000"):
        raise ValidationError("Unit price must be greater than zero.")
    units = quantize_units(ledger_transaction.base_amount / unit_price)
    account, _ = ensure_member_account(ledger_transaction.member, ledger_transaction.fund, actor=actor, request=request)
    before_state = serialize_instance(account)
    unit_transaction = UnitTransaction.objects.create(
        member=ledger_transaction.member,
        fund=ledger_transaction.fund,
        ledger_transaction=ledger_transaction,
        transaction_type=UnitTransaction.TransactionType.UNITS_ISSUED,
        unit_price=unit_price,
        units=units,
        value_base=ledger_transaction.base_amount,
        valuation_date=ledger_transaction.transaction_date,
    )
    write_audit_log("unit transaction created", unit_transaction, actor=actor, request=request)

    total_units_after = quantize_units(calculate_total_units(account.fund) + units)
    unit_price_after = calculate_unit_price_with_total_units(account.fund, total_units_after)
    account.total_units = quantize_units(account.total_units + units)
    account.total_contributions_base = quantize_money(account.total_contributions_base + ledger_transaction.base_amount)
    account.current_value_base = quantize_money(account.total_units * unit_price_after)
    account.save(update_fields=["total_units", "total_contributions_base", "current_value_base", "updated_at"])
    write_audit_log(
        "member account updated",
        account,
        actor=actor,
        before_state=before_state,
        request=request,
    )
    return unit_transaction


@transaction.atomic
def reverse_transaction(ledger_transaction, *, reversed_by, reason, request=None):
    ledger_transaction = LedgerTransaction.objects.select_for_update().get(pk=ledger_transaction.pk)
    if ledger_transaction.status != LedgerTransaction.Status.POSTED:
        raise ValidationError("Only posted transactions can be reversed.")
    if not reason.strip():
        raise ValidationError("A reversal reason is required.")
    if not can_reverse_transaction(reversed_by, ledger_transaction):
        raise PermissionDenied("You do not have permission to reverse this transaction.")

    reversal_direction = {
        LedgerTransaction.Direction.INFLOW: LedgerTransaction.Direction.OUTFLOW,
        LedgerTransaction.Direction.OUTFLOW: LedgerTransaction.Direction.INFLOW,
        LedgerTransaction.Direction.NEUTRAL: LedgerTransaction.Direction.NEUTRAL,
    }[ledger_transaction.direction]
    reversal = LedgerTransaction.objects.create(
        transaction_reference=make_transaction_reference("REV"),
        transaction_type=ledger_transaction.transaction_type,
        fund=ledger_transaction.fund,
        member=ledger_transaction.member,
        transaction_date=timezone.localdate(),
        posted_date=timezone.localdate(),
        description=f"Reversal of {ledger_transaction.transaction_reference}",
        original_amount=ledger_transaction.original_amount,
        original_currency=ledger_transaction.original_currency,
        base_amount=ledger_transaction.base_amount,
        base_currency=ledger_transaction.base_currency,
        exchange_rate_used=ledger_transaction.exchange_rate_used,
        direction=reversal_direction,
        status=LedgerTransaction.Status.POSTED,
        created_by=reversed_by,
        approved_by=reversed_by,
        posted_at=timezone.now(),
        reversal_of=ledger_transaction,
        notes=reason,
    )
    write_audit_log("ledger transaction created", reversal, actor=reversed_by, reason=reason, request=request)
    write_audit_log("ledger transaction posted", reversal, actor=reversed_by, reason=reason, request=request)

    if ledger_transaction.transaction_type == LedgerTransaction.TransactionType.CONTRIBUTION and ledger_transaction.member_id:
        original_units = ledger_transaction.unit_transactions.aggregate(total=Sum("units")).get("total") or Decimal("0.000000")
        if original_units:
            original_unit_transaction = ledger_transaction.unit_transactions.first()
            account, _ = ensure_member_account(ledger_transaction.member, ledger_transaction.fund, actor=reversed_by, request=request)
            before_state = serialize_instance(account)
            unit_adjustment = UnitTransaction.objects.create(
                member=ledger_transaction.member,
                fund=ledger_transaction.fund,
                ledger_transaction=reversal,
                transaction_type=UnitTransaction.TransactionType.UNITS_ADJUSTED,
                unit_price=original_unit_transaction.unit_price if original_unit_transaction else calculate_current_unit_price(ledger_transaction.fund),
                units=quantize_units(-original_units),
                value_base=quantize_money(-ledger_transaction.base_amount),
                valuation_date=timezone.localdate(),
            )
            write_audit_log("unit transaction created", unit_adjustment, actor=reversed_by, reason=reason, request=request)
            total_units_after = quantize_units(calculate_total_units(account.fund) - original_units)
            unit_price_after = calculate_unit_price_with_total_units(account.fund, total_units_after)
            account.total_units = quantize_units(account.total_units - original_units)
            account.total_contributions_base = quantize_money(account.total_contributions_base - ledger_transaction.base_amount)
            account.current_value_base = quantize_money(account.total_units * unit_price_after)
            account.save(update_fields=["total_units", "total_contributions_base", "current_value_base", "updated_at"])
            write_audit_log("member account updated", account, actor=reversed_by, before_state=before_state, reason=reason, request=request)

    before_state = serialize_instance(ledger_transaction)
    ledger_transaction.status = LedgerTransaction.Status.REVERSED
    ledger_transaction.reversed_by = reversed_by
    ledger_transaction.save(update_fields=["status", "reversed_by"])
    write_audit_log(
        "ledger transaction reversed",
        ledger_transaction,
        actor=reversed_by,
        before_state=before_state,
        reason=reason,
        request=request,
    )
    for schedule in ledger_transaction.contribution_schedules.all():
        recalculate_contribution_schedule_status(schedule, actor=reversed_by, request=request)
    return reversal


def create_contribution_transaction(
    *,
    fund,
    member,
    amount,
    transaction_date,
    created_by,
    description=None,
    transaction_reference=None,
    request=None,
):
    currency = fund.base_currency
    ledger_transaction = create_draft_transaction(
        fund=fund,
        member=member,
        transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION,
        transaction_date=transaction_date,
        description=description or f"Contribution from {member.user.get_full_name() or member.user.email}",
        original_amount=amount,
        original_currency=currency,
        base_amount=amount,
        base_currency=currency,
        direction=LedgerTransaction.Direction.INFLOW,
        created_by=created_by,
        transaction_reference=transaction_reference,
        request=request,
    )
    return post_transaction(ledger_transaction, approved_by=created_by, request=request)


def get_member_account_summary(member, fund):
    account, _ = ensure_member_account(member, fund)
    current_unit_price = calculate_current_unit_price(fund)
    current_value = quantize_money(account.total_units * current_unit_price)
    return {
        "account": account,
        "current_unit_price": current_unit_price,
        "current_value_base": current_value,
        "total_units": account.total_units,
        "total_contributions_base": account.total_contributions_base,
    }


def contribution_due_month(year, month):
    return date(int(year), int(month), 1)


def default_contribution_due_date(year, month):
    last_day = monthrange(int(year), int(month))[1]
    return date(int(year), int(month), min(28, last_day))


@transaction.atomic
def generate_schedule_for_member(member, fund, year, month, generated_by, request=None):
    if member.status != MemberProfile.Status.ACTIVE:
        return None, False
    due_month = contribution_due_month(year, month)
    schedule, created = ContributionSchedule.objects.get_or_create(
        member=member,
        fund=fund,
        due_month=due_month,
        defaults={
            "due_date": default_contribution_due_date(year, month),
            "expected_amount": quantize_money(fund.monthly_contribution_amount),
            "currency": fund.base_currency,
            "amount_outstanding": quantize_money(fund.monthly_contribution_amount),
            "generated_by": generated_by,
        },
    )
    if created:
        write_audit_log("contribution schedule generated", schedule, actor=generated_by, request=request)
    return schedule, created


@transaction.atomic
def generate_monthly_contribution_schedules(fund, year, month, generated_by, request=None):
    created = []
    existing = []
    for member in MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).select_related("user", "role"):
        schedule, was_created = generate_schedule_for_member(member, fund, year, month, generated_by, request=request)
        if schedule is None:
            continue
        if was_created:
            created.append(schedule)
        else:
            existing.append(schedule)
    write_audit_log(
        "bulk schedule generation",
        fund,
        actor=generated_by,
        reason=f"{year:04d}-{month:02d}: created {len(created)}, existing {len(existing)}",
        request=request,
    )
    return {"created": created, "existing": existing}


@transaction.atomic
def recalculate_contribution_schedule_status(schedule, actor=None, request=None):
    schedule = ContributionSchedule.objects.select_for_update().get(pk=schedule.pk)
    before_state = serialize_instance(schedule)
    linked_total = (
        schedule.linked_ledger_transactions.filter(
            transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION,
            status=LedgerTransaction.Status.POSTED,
            direction=LedgerTransaction.Direction.INFLOW,
            fund=schedule.fund,
            member=schedule.member,
        ).aggregate(total=Sum("base_amount"))["total"]
        or Decimal("0.00")
    )
    schedule.amount_paid = quantize_money(linked_total)
    outstanding = schedule.expected_amount - schedule.amount_paid
    schedule.amount_outstanding = quantize_money(outstanding if outstanding > Decimal("0.00") else Decimal("0.00"))

    if schedule.status not in {ContributionSchedule.Status.WAIVED, ContributionSchedule.Status.CANCELLED}:
        if schedule.amount_paid >= schedule.expected_amount:
            schedule.status = ContributionSchedule.Status.PAID
            schedule.paid_at = schedule.paid_at or timezone.now()
        elif schedule.amount_paid > Decimal("0.00"):
            schedule.status = ContributionSchedule.Status.PARTIAL
            schedule.paid_at = None
        else:
            schedule.status = ContributionSchedule.Status.PENDING
            schedule.paid_at = None

    schedule.save(update_fields=["amount_paid", "amount_outstanding", "status", "paid_at", "updated_at"])
    after_state = serialize_instance(schedule)
    if before_state != after_state:
        write_audit_log(
            "schedule status recalculated",
            schedule,
            actor=actor,
            before_state=before_state,
            after_state=after_state,
            request=request,
        )
    return schedule


@transaction.atomic
def link_contribution_to_schedule(ledger_transaction, schedule, actor=None, request=None):
    if ledger_transaction.status != LedgerTransaction.Status.POSTED:
        raise ValidationError("Only posted contribution transactions can be linked to schedules.")
    if ledger_transaction.transaction_type != LedgerTransaction.TransactionType.CONTRIBUTION:
        raise ValidationError("Only contribution transactions can be linked to contribution schedules.")
    if ledger_transaction.fund_id != schedule.fund_id:
        raise ValidationError("Ledger transaction fund does not match the schedule fund.")
    if ledger_transaction.member_id != schedule.member_id:
        raise ValidationError("Ledger transaction member does not match the schedule member.")
    schedule.linked_ledger_transactions.add(ledger_transaction)
    write_audit_log("ledger transaction linked to schedule", schedule, actor=actor, reason=ledger_transaction.transaction_reference, request=request)
    return recalculate_contribution_schedule_status(schedule, actor=actor, request=request)


@transaction.atomic
def record_contribution_from_schedule(schedule, *, amount, transaction_date, actor, description=None, request=None):
    if not can_manage_contributions(actor):
        raise PermissionDenied("You do not have permission to record contributions.")
    if schedule.status in {ContributionSchedule.Status.WAIVED, ContributionSchedule.Status.CANCELLED}:
        raise ValidationError("Cannot record payment for a waived or cancelled schedule.")
    ledger_transaction = create_contribution_transaction(
        fund=schedule.fund,
        member=schedule.member,
        amount=amount,
        transaction_date=transaction_date,
        created_by=actor,
        description=description or f"Monthly contribution for {schedule.due_month:%B %Y}",
        request=request,
    )
    schedule = link_contribution_to_schedule(ledger_transaction, schedule, actor=actor, request=request)
    write_audit_log("contribution recorded from schedule", schedule, actor=actor, reason=ledger_transaction.transaction_reference, request=request)
    return ledger_transaction, schedule


@transaction.atomic
def mark_overdue_schedules(fund, as_of_date, actor=None, request=None):
    marked = []
    candidates = ContributionSchedule.objects.select_for_update().filter(
        fund=fund,
        due_date__lt=as_of_date,
        status__in=[ContributionSchedule.Status.PENDING, ContributionSchedule.Status.PARTIAL],
    )
    for schedule in candidates:
        schedule = recalculate_contribution_schedule_status(schedule, actor=actor, request=request)
        if schedule.amount_paid < schedule.expected_amount and schedule.status in {
            ContributionSchedule.Status.PENDING,
            ContributionSchedule.Status.PARTIAL,
        }:
            before_state = serialize_instance(schedule)
            schedule.status = ContributionSchedule.Status.MISSED
            schedule.save(update_fields=["status", "updated_at"])
            write_audit_log(
                "schedule marked missed",
                schedule,
                actor=actor,
                before_state=before_state,
                reason=f"Marked missed as of {as_of_date.isoformat()}",
                request=request,
            )
            marked.append(schedule)
    return marked


@transaction.atomic
def waive_contribution_schedule(schedule, actor, reason, request=None):
    if not can_manage_contributions(actor):
        raise PermissionDenied("You do not have permission to waive contribution schedules.")
    if not reason.strip():
        raise ValidationError("Waiving a schedule requires a reason.")
    schedule = ContributionSchedule.objects.select_for_update().get(pk=schedule.pk)
    before_state = serialize_instance(schedule)
    schedule.status = ContributionSchedule.Status.WAIVED
    schedule.amount_outstanding = Decimal("0.00")
    schedule.notes = reason
    schedule.save(update_fields=["status", "amount_outstanding", "notes", "updated_at"])
    write_audit_log("schedule waived", schedule, actor=actor, before_state=before_state, reason=reason, request=request)
    return schedule


@transaction.atomic
def cancel_contribution_schedule(schedule, actor, reason, request=None):
    if not can_manage_contributions(actor):
        raise PermissionDenied("You do not have permission to cancel contribution schedules.")
    if not reason.strip():
        raise ValidationError("Cancelling a schedule requires a reason.")
    schedule = ContributionSchedule.objects.select_for_update().get(pk=schedule.pk)
    before_state = serialize_instance(schedule)
    schedule.status = ContributionSchedule.Status.CANCELLED
    schedule.amount_outstanding = Decimal("0.00")
    schedule.notes = reason
    schedule.save(update_fields=["status", "amount_outstanding", "notes", "updated_at"])
    write_audit_log("schedule cancelled", schedule, actor=actor, before_state=before_state, reason=reason, request=request)
    return schedule


def current_month_contribution_summary(fund, today=None, member=None):
    today = today or timezone.localdate()
    due_month = date(today.year, today.month, 1)
    schedules = ContributionSchedule.objects.filter(fund=fund, due_month=due_month)
    if member is not None:
        schedules = schedules.filter(member=member)
    expected = schedules.aggregate(total=Sum("expected_amount"))["total"] or Decimal("0.00")
    received = schedules.aggregate(total=Sum("amount_paid"))["total"] or Decimal("0.00")
    outstanding = schedules.aggregate(total=Sum("amount_outstanding"))["total"] or Decimal("0.00")
    paid_count = schedules.filter(status=ContributionSchedule.Status.PAID).count()
    partial_count = schedules.filter(status=ContributionSchedule.Status.PARTIAL).count()
    missed_count = schedules.filter(status=ContributionSchedule.Status.MISSED).count()
    total_count = schedules.count()
    compliance = Decimal("0.00")
    if total_count:
        compliance = (Decimal(paid_count) / Decimal(total_count) * Decimal("100.00")).quantize(MONEY_QUANT)
    return {
        "due_month": due_month,
        "expected": quantize_money(expected),
        "received": quantize_money(received),
        "outstanding": quantize_money(outstanding),
        "paid_count": paid_count,
        "partial_count": partial_count,
        "missed_count": missed_count,
        "total_count": total_count,
        "compliance": compliance,
        "schedules": schedules,
    }


BANK_DATE_FORMATS = [
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%m/%d/%Y",
]


def parse_bank_date(value):
    value = str(value or "").strip()
    if not value:
        raise ValidationError("Date is required.")
    for date_format in BANK_DATE_FORMATS:
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue
    raise ValidationError(f"Unsupported date format: {value}")


def parse_bank_amount(value):
    raw_value = str(value or "").strip()
    if not raw_value:
        raise ValidationError("Amount is required.")
    negative = raw_value.startswith("(") and raw_value.endswith(")")
    cleaned = (
        raw_value.replace("GBP", "")
        .replace("USD", "")
        .replace("£", "")
        .replace("$", "")
        .replace(",", "")
        .replace("(", "")
        .replace(")", "")
        .strip()
    )
    try:
        amount = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValidationError(f"Invalid amount: {raw_value}") from exc
    if negative:
        amount = -amount
    return quantize_money(amount)


def normalize_bank_text(value):
    return " ".join(str(value or "").strip().lower().split())


def compute_bank_line_hash(bank_account, transaction_date, amount, description, reference="", balance_after=None):
    parts = [
        str(bank_account.pk),
        transaction_date.isoformat(),
        str(quantize_money(amount)),
        normalize_bank_text(description),
        normalize_bank_text(reference),
        "" if balance_after is None else str(quantize_money(balance_after)),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def read_import_csv(import_batch):
    import_batch.import_file.open("rb")
    try:
        raw_content = import_batch.import_file.read()
    finally:
        import_batch.import_file.close()
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            content = raw_content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValidationError("CSV file could not be decoded.")
    reader = csv.DictReader(StringIO(content))
    headers = reader.fieldnames or []
    rows = [row for row in reader]
    return headers, rows


def parse_mapped_bank_row(bank_account, row, mapping):
    errors = []

    def mapped_value(key):
        column = mapping.get(key)
        if not column:
            return ""
        return row.get(column, "")

    try:
        transaction_date = parse_bank_date(mapped_value("transaction_date"))
    except ValidationError as exc:
        errors.extend(exc.messages)
        transaction_date = None

    try:
        amount = parse_bank_amount(mapped_value("amount"))
    except ValidationError as exc:
        errors.extend(exc.messages)
        amount = Decimal("0.00")

    description = str(mapped_value("description") or "").strip()
    if not description:
        errors.append("Description is required.")

    value_date = None
    if mapping.get("value_date") and mapped_value("value_date"):
        try:
            value_date = parse_bank_date(mapped_value("value_date"))
        except ValidationError as exc:
            errors.extend(exc.messages)

    balance_after = None
    if mapping.get("balance") and mapped_value("balance"):
        try:
            balance_after = parse_bank_amount(mapped_value("balance"))
        except ValidationError as exc:
            errors.extend(exc.messages)

    currency = bank_account.currency
    if mapping.get("currency") and mapped_value("currency"):
        currency_code = str(mapped_value("currency")).strip().upper()
        try:
            currency = Currency.objects.get(code=currency_code)
        except Currency.DoesNotExist:
            errors.append(f"Unknown currency: {currency_code}")

    reference = str(mapped_value("reference") or "").strip()
    if errors:
        return {"is_valid": False, "errors": errors, "raw_data": row}

    row_hash = compute_bank_line_hash(
        bank_account,
        transaction_date,
        amount,
        description,
        reference=reference,
        balance_after=balance_after,
    )
    return {
        "is_valid": True,
        "errors": [],
        "transaction_date": transaction_date,
        "value_date": value_date,
        "description": description,
        "reference": reference,
        "amount": amount,
        "currency": currency,
        "balance_after": balance_after,
        "row_hash": row_hash,
        "raw_data": row,
    }


def preview_bank_csv_import(import_batch, mapping):
    headers, source_rows = read_import_csv(import_batch)
    preview_rows = []
    seen_hashes = {}
    valid_rows = 0
    invalid_rows = 0
    duplicate_rows = 0
    for row_number, row in enumerate(source_rows, start=2):
        parsed = parse_mapped_bank_row(import_batch.bank_account, row, mapping)
        parsed["row_number"] = row_number
        parsed["is_duplicate"] = False
        parsed["duplicate_reason"] = ""
        if parsed["is_valid"]:
            valid_rows += 1
            existing = BankStatementLine.objects.filter(
                bank_account=import_batch.bank_account,
                row_hash=parsed["row_hash"],
            ).first()
            if existing:
                parsed["is_duplicate"] = True
                parsed["duplicate_reason"] = f"Existing line #{existing.pk}"
            elif parsed["row_hash"] in seen_hashes:
                parsed["is_duplicate"] = True
                parsed["duplicate_reason"] = f"Duplicate of preview row {seen_hashes[parsed['row_hash']]}"
            if parsed["is_duplicate"]:
                duplicate_rows += 1
            seen_hashes[parsed["row_hash"]] = row_number
        else:
            invalid_rows += 1
        preview_rows.append(parsed)

    return {
        "headers": headers,
        "rows": preview_rows,
        "total_rows": len(source_rows),
        "valid_rows": valid_rows,
        "invalid_rows": invalid_rows,
        "duplicate_rows": duplicate_rows,
    }


@transaction.atomic
def create_bank_account(*, fund, account_name, bank_name, account_type, account_number_masked, currency, actor, **kwargs):
    if not can_manage_bank_records(actor):
        raise PermissionDenied("You do not have permission to manage bank accounts.")
    bank_account = BankAccount.objects.create(
        fund=fund,
        account_name=account_name,
        bank_name=bank_name,
        account_type=account_type,
        account_number_masked=account_number_masked,
        currency=currency,
        sort_code=kwargs.get("sort_code", ""),
        iban=kwargs.get("iban", ""),
        opening_balance=quantize_money(kwargs.get("opening_balance", Decimal("0.00"))),
        current_balance=quantize_money(kwargs.get("current_balance", kwargs.get("opening_balance", Decimal("0.00")))),
        is_active=kwargs.get("is_active", True),
        notes=kwargs.get("notes", ""),
    )
    write_audit_log("bank account created", bank_account, actor=actor, request=kwargs.get("request"))
    return bank_account


@transaction.atomic
def create_bank_statement_import(*, bank_account, import_file, original_filename, imported_by, request=None, notes=""):
    if not can_manage_bank_records(imported_by):
        raise PermissionDenied("You do not have permission to upload bank CSV files.")
    import_batch = BankStatementImport.objects.create(
        bank_account=bank_account,
        import_file=import_file,
        original_filename=original_filename,
        imported_by=imported_by,
        detected_currency=bank_account.currency,
        notes=notes,
    )
    write_audit_log("CSV uploaded", import_batch, actor=imported_by, request=request)
    return import_batch


@transaction.atomic
def mark_bank_import_previewed(import_batch, actor=None, request=None):
    before_state = serialize_instance(import_batch)
    import_batch.status = BankStatementImport.Status.PREVIEWED
    import_batch.save(update_fields=["status", "updated_at"])
    write_audit_log("CSV previewed", import_batch, actor=actor, before_state=before_state, request=request)
    return import_batch


def update_import_match_counts(import_batch):
    lines = import_batch.lines.all()
    matched_rows = lines.filter(
        match_status__in=[
            BankStatementLine.MatchStatus.MATCHED_TO_LEDGER,
            BankStatementLine.MatchStatus.MATCHED_TO_SCHEDULE,
        ]
    ).count()
    unmatched_rows = lines.filter(match_status=BankStatementLine.MatchStatus.UNMATCHED).count()
    duplicate_rows = lines.filter(match_status=BankStatementLine.MatchStatus.DUPLICATE).count()
    import_batch.matched_rows = matched_rows
    import_batch.unmatched_rows = unmatched_rows
    import_batch.duplicate_rows = duplicate_rows
    if import_batch.status != BankStatementImport.Status.CANCELLED:
        if unmatched_rows == 0 and import_batch.imported_rows:
            import_batch.status = BankStatementImport.Status.FULLY_MATCHED
        elif matched_rows:
            import_batch.status = BankStatementImport.Status.PARTIALLY_MATCHED
        elif import_batch.imported_rows:
            import_batch.status = BankStatementImport.Status.IMPORTED
    import_batch.save(update_fields=["matched_rows", "unmatched_rows", "duplicate_rows", "status", "updated_at"])
    return import_batch


@transaction.atomic
def import_bank_csv_lines(import_batch, mapping, actor=None, request=None):
    if not can_manage_bank_records(actor):
        raise PermissionDenied("You do not have permission to import bank CSV files.")
    preview = preview_bank_csv_import(import_batch, mapping)
    created_lines = []
    seen_lines = {}
    skipped_rows = 0
    duplicate_rows = 0
    statement_dates = []
    latest_balance_line = None
    for parsed in preview["rows"]:
        if not parsed["is_valid"]:
            skipped_rows += 1
            continue
        duplicate_of = BankStatementLine.objects.filter(
            bank_account=import_batch.bank_account,
            row_hash=parsed["row_hash"],
        ).first()
        if duplicate_of is None:
            duplicate_of = seen_lines.get(parsed["row_hash"])
        match_status = BankStatementLine.MatchStatus.UNMATCHED
        if duplicate_of is not None:
            match_status = BankStatementLine.MatchStatus.DUPLICATE
            duplicate_rows += 1
        line = BankStatementLine.objects.create(
            import_batch=import_batch,
            bank_account=import_batch.bank_account,
            transaction_date=parsed["transaction_date"],
            value_date=parsed["value_date"],
            description=parsed["description"],
            reference=parsed["reference"],
            amount=parsed["amount"],
            currency=parsed["currency"],
            balance_after=parsed["balance_after"],
            raw_data=parsed["raw_data"],
            row_hash=parsed["row_hash"],
            duplicate_of=duplicate_of,
            match_status=match_status,
        )
        created_lines.append(line)
        seen_lines.setdefault(parsed["row_hash"], line)
        statement_dates.append(line.transaction_date)
        if line.balance_after is not None:
            latest_balance_line = line
        write_audit_log("bank statement line imported", line, actor=actor, request=request)
        if duplicate_of is not None:
            write_audit_log("duplicate detected", line, actor=actor, reason=f"Duplicate of line {duplicate_of.pk}", request=request)

    before_state = serialize_instance(import_batch)
    import_batch.total_rows = preview["total_rows"]
    import_batch.imported_rows = len(created_lines)
    import_batch.duplicate_rows = duplicate_rows
    import_batch.skipped_rows = skipped_rows
    import_batch.unmatched_rows = BankStatementLine.objects.filter(import_batch=import_batch, match_status=BankStatementLine.MatchStatus.UNMATCHED).count()
    import_batch.matched_rows = 0
    import_batch.status = BankStatementImport.Status.IMPORTED
    if statement_dates:
        import_batch.statement_start_date = min(statement_dates)
        import_batch.statement_end_date = max(statement_dates)
    import_batch.detected_currency = import_batch.bank_account.currency
    import_batch.save(
        update_fields=[
            "total_rows",
            "imported_rows",
            "duplicate_rows",
            "skipped_rows",
            "matched_rows",
            "unmatched_rows",
            "status",
            "statement_start_date",
            "statement_end_date",
            "detected_currency",
            "updated_at",
        ]
    )
    if latest_balance_line is not None:
        account_before = serialize_instance(import_batch.bank_account)
        import_batch.bank_account.current_balance = latest_balance_line.balance_after
        import_batch.bank_account.save(update_fields=["current_balance", "updated_at"])
        write_audit_log("bank account updated", import_batch.bank_account, actor=actor, before_state=account_before, request=request)
    write_audit_log("CSV imported", import_batch, actor=actor, before_state=before_state, request=request)
    return {"import_batch": import_batch, "created_lines": created_lines, "preview": preview}


def ledger_signed_amount(ledger_transaction):
    return quantize_money(ledger_transaction.signed_base_amount())


def find_ledger_match_suggestions(line, day_window=5):
    start_date = line.transaction_date - timedelta(days=day_window)
    end_date = line.transaction_date + timedelta(days=day_window)
    direction = LedgerTransaction.Direction.INFLOW if line.amount > 0 else LedgerTransaction.Direction.OUTFLOW
    candidates = LedgerTransaction.objects.filter(
        fund=line.bank_account.fund,
        status=LedgerTransaction.Status.POSTED,
        direction=direction,
        base_amount=abs(line.amount),
        transaction_date__range=(start_date, end_date),
    ).select_related("member__user", "base_currency")
    return candidates


def find_contribution_schedule_suggestions(line):
    if line.amount <= Decimal("0.00"):
        return ContributionSchedule.objects.none()
    due_start = date(line.transaction_date.year, line.transaction_date.month, 1)
    previous_month = due_start - timedelta(days=1)
    next_month_last = date(
        line.transaction_date.year,
        line.transaction_date.month,
        monthrange(line.transaction_date.year, line.transaction_date.month)[1],
    ) + timedelta(days=35)
    due_min = date(previous_month.year, previous_month.month, 1)
    due_max = date(next_month_last.year, next_month_last.month, 1)
    queryset = ContributionSchedule.objects.filter(
        fund=line.bank_account.fund,
        due_month__range=(due_min, due_max),
        status__in=[
            ContributionSchedule.Status.PENDING,
            ContributionSchedule.Status.PARTIAL,
            ContributionSchedule.Status.MISSED,
        ],
    ).select_related("member__user", "currency")
    amount_matches = queryset.filter(amount_outstanding=line.amount)
    if amount_matches.exists():
        return amount_matches
    return queryset.filter(expected_amount=line.amount)


def ensure_bank_line_matchable(line):
    if line.match_status != BankStatementLine.MatchStatus.UNMATCHED:
        raise ValidationError("Only unmatched bank lines can be matched.")


@transaction.atomic
def match_bank_line_to_ledger(line, ledger_transaction, actor, request=None):
    if not can_manage_bank_records(actor):
        raise PermissionDenied("You do not have permission to match bank lines.")
    line = BankStatementLine.objects.select_for_update().get(pk=line.pk)
    ensure_bank_line_matchable(line)
    if ledger_transaction.status != LedgerTransaction.Status.POSTED:
        raise ValidationError("Only posted ledger transactions can be matched.")
    if ledger_transaction.fund_id != line.bank_account.fund_id:
        raise ValidationError("Ledger transaction fund does not match the bank line fund.")
    if ledger_signed_amount(ledger_transaction) != line.amount:
        raise ValidationError("Ledger transaction amount and direction do not match the bank line amount.")
    before_state = serialize_instance(line)
    line.match_status = BankStatementLine.MatchStatus.MATCHED_TO_LEDGER
    line.matched_ledger_transaction = ledger_transaction
    line.matched_by = actor
    line.matched_at = timezone.now()
    line.save(update_fields=["match_status", "matched_ledger_transaction", "matched_by", "matched_at", "updated_at"])
    write_audit_log("bank line matched to ledger", line, actor=actor, before_state=before_state, reason=ledger_transaction.transaction_reference, request=request)
    update_import_match_counts(line.import_batch)
    return line


@transaction.atomic
def create_contribution_from_bank_line(line, schedule, actor, request=None):
    if not can_manage_bank_records(actor):
        raise PermissionDenied("You do not have permission to create contributions from bank lines.")
    line = BankStatementLine.objects.select_for_update().get(pk=line.pk)
    ensure_bank_line_matchable(line)
    if line.amount <= Decimal("0.00"):
        raise ValidationError("Only positive bank lines can create contribution payments.")
    if schedule.fund_id != line.bank_account.fund_id:
        raise ValidationError("Contribution schedule fund does not match the bank line fund.")
    description = f"Bank CSV contribution for {schedule.due_month:%B %Y}: {line.description}"
    ledger_transaction, schedule = record_contribution_from_schedule(
        schedule,
        amount=line.amount,
        transaction_date=line.transaction_date,
        actor=actor,
        description=description,
        request=request,
    )
    before_state = serialize_instance(line)
    line.match_status = BankStatementLine.MatchStatus.MATCHED_TO_SCHEDULE
    line.matched_ledger_transaction = ledger_transaction
    line.matched_contribution_schedule = schedule
    line.matched_by = actor
    line.matched_at = timezone.now()
    line.save(
        update_fields=[
            "match_status",
            "matched_ledger_transaction",
            "matched_contribution_schedule",
            "matched_by",
            "matched_at",
            "updated_at",
        ]
    )
    write_audit_log("contribution created from bank line", ledger_transaction, actor=actor, reason=f"Bank line {line.pk}", request=request)
    write_audit_log("bank line matched to contribution schedule", line, actor=actor, before_state=before_state, reason=str(schedule.pk), request=request)
    update_import_match_counts(line.import_batch)
    return ledger_transaction, schedule, line


@transaction.atomic
def ignore_bank_line(line, actor, reason, request=None):
    if not can_manage_bank_records(actor):
        raise PermissionDenied("You do not have permission to ignore bank lines.")
    if not reason.strip():
        raise ValidationError("Ignoring a bank line requires a reason.")
    line = BankStatementLine.objects.select_for_update().get(pk=line.pk)
    ensure_bank_line_matchable(line)
    before_state = serialize_instance(line)
    line.match_status = BankStatementLine.MatchStatus.IGNORED
    line.notes = reason
    line.matched_by = actor
    line.matched_at = timezone.now()
    line.save(update_fields=["match_status", "notes", "matched_by", "matched_at", "updated_at"])
    write_audit_log("bank line ignored", line, actor=actor, before_state=before_state, reason=reason, request=request)
    update_import_match_counts(line.import_batch)
    return line


@transaction.atomic
def mark_bank_line_duplicate(line, duplicate_of, actor, reason="", request=None):
    if not can_manage_bank_records(actor):
        raise PermissionDenied("You do not have permission to mark duplicate bank lines.")
    line = BankStatementLine.objects.select_for_update().get(pk=line.pk)
    if line.pk == duplicate_of.pk:
        raise ValidationError("A bank line cannot be a duplicate of itself.")
    if line.bank_account_id != duplicate_of.bank_account_id:
        raise ValidationError("Duplicate bank lines must belong to the same bank account.")
    before_state = serialize_instance(line)
    line.match_status = BankStatementLine.MatchStatus.DUPLICATE
    line.duplicate_of = duplicate_of
    line.notes = reason
    line.matched_by = actor
    line.matched_at = timezone.now()
    line.save(update_fields=["match_status", "duplicate_of", "notes", "matched_by", "matched_at", "updated_at"])
    write_audit_log("bank line marked duplicate", line, actor=actor, before_state=before_state, reason=reason, request=request)
    update_import_match_counts(line.import_batch)
    return line


def reconciliation_period(year, month):
    start = date(int(year), int(month), 1)
    end = date(int(year), int(month), monthrange(int(year), int(month))[1])
    return start, end


def calculate_system_cash_balance(fund, period_end):
    total = Decimal("0.00")
    transactions = LedgerTransaction.objects.filter(
        fund=fund,
        status__in=[LedgerTransaction.Status.POSTED, LedgerTransaction.Status.REVERSED],
        transaction_date__lte=period_end,
    )
    for ledger_transaction in transactions:
        total += ledger_transaction.signed_base_amount()
    return quantize_money(total)


def infer_period_bank_balance(bank_account, period_start, period_end, latest=True):
    lines = BankStatementLine.objects.filter(
        bank_account=bank_account,
        transaction_date__range=(period_start, period_end),
        balance_after__isnull=False,
    ).order_by("transaction_date", "created_at")
    if not latest:
        line = lines.first()
    else:
        line = lines.last()
    return line.balance_after if line else None


@transaction.atomic
def create_or_update_reconciliation(
    *,
    fund,
    bank_account,
    year,
    month,
    actor,
    opening_bank_balance=None,
    closing_bank_balance=None,
    notes="",
    request=None,
):
    if not can_manage_bank_records(actor):
        raise PermissionDenied("You do not have permission to prepare reconciliations.")
    period_start, period_end = reconciliation_period(year, month)
    reconciliation, created = Reconciliation.objects.get_or_create(
        bank_account=bank_account,
        year=year,
        month=month,
        defaults={
            "fund": fund,
            "period_start": period_start,
            "period_end": period_end,
            "prepared_by": actor,
            "prepared_at": timezone.now(),
            "status": Reconciliation.Status.IN_PROGRESS,
        },
    )
    if not created and reconciliation.status == Reconciliation.Status.LOCKED:
        raise ValidationError("Locked reconciliations cannot be edited.")
    before_state = None if created else serialize_instance(reconciliation)
    reconciliation.fund = fund
    reconciliation.period_start = period_start
    reconciliation.period_end = period_end
    reconciliation.opening_bank_balance = (
        quantize_money(opening_bank_balance)
        if opening_bank_balance is not None
        else infer_period_bank_balance(bank_account, period_start, period_end, latest=False)
    )
    reconciliation.closing_bank_balance = (
        quantize_money(closing_bank_balance)
        if closing_bank_balance is not None
        else infer_period_bank_balance(bank_account, period_start, period_end, latest=True)
    )
    reconciliation.system_cash_balance = calculate_system_cash_balance(fund, period_end)
    closing_for_difference = reconciliation.closing_bank_balance or Decimal("0.00")
    reconciliation.difference = quantize_money(closing_for_difference - reconciliation.system_cash_balance)
    reconciliation.notes = notes
    reconciliation.prepared_by = actor
    reconciliation.prepared_at = timezone.now()
    if reconciliation.status == Reconciliation.Status.NOT_STARTED:
        reconciliation.status = Reconciliation.Status.IN_PROGRESS
    reconciliation.save()
    write_audit_log(
        "reconciliation created" if created else "reconciliation status changed",
        reconciliation,
        actor=actor,
        before_state=before_state,
        request=request,
    )
    return reconciliation


@transaction.atomic
def mark_reconciliation_discrepancy(reconciliation, actor, reason, request=None):
    if not can_manage_bank_records(actor):
        raise PermissionDenied("You do not have permission to update reconciliations.")
    if reconciliation.status == Reconciliation.Status.LOCKED:
        raise ValidationError("Locked reconciliations cannot be edited.")
    if not reason.strip():
        raise ValidationError("A discrepancy reason is required.")
    before_state = serialize_instance(reconciliation)
    reconciliation.status = Reconciliation.Status.DISCREPANCY
    reconciliation.notes = reason
    reconciliation.prepared_by = actor
    reconciliation.prepared_at = timezone.now()
    reconciliation.save(update_fields=["status", "notes", "prepared_by", "prepared_at", "updated_at"])
    write_audit_log("reconciliation status changed", reconciliation, actor=actor, before_state=before_state, reason=reason, request=request)
    return reconciliation


@transaction.atomic
def mark_reconciliation_reconciled(reconciliation, actor, reason="", request=None):
    if not can_manage_bank_records(actor):
        raise PermissionDenied("You do not have permission to reconcile.")
    if reconciliation.status == Reconciliation.Status.LOCKED:
        raise ValidationError("Locked reconciliations cannot be edited.")
    before_state = serialize_instance(reconciliation)
    if reconciliation.difference != Decimal("0.00"):
        if not can_override_reconciliation(actor):
            raise ValidationError("Only a Founder Admin can reconcile a non-zero difference.")
        if not reason.strip():
            raise ValidationError("Reconciling a non-zero difference requires an override reason.")
        write_audit_log("reconciliation discrepancy override", reconciliation, actor=actor, before_state=before_state, reason=reason, request=request)
    reconciliation.status = Reconciliation.Status.RECONCILED
    reconciliation.reviewed_by = actor
    reconciliation.reviewed_at = timezone.now()
    if reason.strip():
        reconciliation.notes = reason
    reconciliation.save(update_fields=["status", "reviewed_by", "reviewed_at", "notes", "updated_at"])
    write_audit_log("reconciliation marked reconciled", reconciliation, actor=actor, before_state=before_state, reason=reason, request=request)
    return reconciliation


@transaction.atomic
def lock_reconciliation(reconciliation, actor, reason, request=None):
    if not is_founder_admin(actor):
        raise PermissionDenied("Only a Founder Admin can lock reconciliations.")
    if not reason.strip():
        raise ValidationError("Locking a reconciliation requires a reason.")
    before_state = serialize_instance(reconciliation)
    reconciliation.status = Reconciliation.Status.LOCKED
    reconciliation.notes = reason
    reconciliation.reviewed_by = actor
    reconciliation.reviewed_at = timezone.now()
    reconciliation.save(update_fields=["status", "notes", "reviewed_by", "reviewed_at", "updated_at"])
    write_audit_log("reconciliation locked", reconciliation, actor=actor, before_state=before_state, reason=reason, request=request)
    return reconciliation


@transaction.atomic
def unlock_reconciliation(reconciliation, actor, reason, request=None):
    if not is_founder_admin(actor):
        raise PermissionDenied("Only a Founder Admin can unlock reconciliations.")
    if not reason.strip():
        raise ValidationError("Unlocking a reconciliation requires a reason.")
    before_state = serialize_instance(reconciliation)
    reconciliation.status = Reconciliation.Status.IN_PROGRESS
    reconciliation.notes = reason
    reconciliation._allow_locked_update = True
    reconciliation.save(update_fields=["status", "notes", "updated_at"])
    write_audit_log("reconciliation unlocked", reconciliation, actor=actor, before_state=before_state, reason=reason, request=request)
    return reconciliation


def reconciliation_summary(reconciliation):
    lines = BankStatementLine.objects.filter(
        bank_account=reconciliation.bank_account,
        transaction_date__range=(reconciliation.period_start, reconciliation.period_end),
    )
    return {
        "line_count": lines.count(),
        "matched_count": lines.filter(
            match_status__in=[
                BankStatementLine.MatchStatus.MATCHED_TO_LEDGER,
                BankStatementLine.MatchStatus.MATCHED_TO_SCHEDULE,
            ]
        ).count(),
        "unmatched_count": lines.filter(match_status=BankStatementLine.MatchStatus.UNMATCHED).count(),
        "ignored_count": lines.filter(match_status=BankStatementLine.MatchStatus.IGNORED).count(),
        "duplicate_count": lines.filter(match_status=BankStatementLine.MatchStatus.DUPLICATE).count(),
        "lines": lines.select_related("currency", "matched_ledger_transaction", "matched_contribution_schedule"),
    }


def get_month_period(year, month):
    start = date(int(year), int(month), 1)
    end = date(int(year), int(month), monthrange(int(year), int(month))[1])
    return start, end


def get_latest_closed_valuation(fund):
    return MonthlyValuation.objects.filter(
        fund=fund,
        close_status=MonthlyValuation.CloseStatus.CLOSED,
    ).order_by("-year", "-month").first()


def get_current_official_unit_price(fund):
    latest = get_latest_closed_valuation(fund)
    if latest:
        return latest.closing_unit_price
    return INITIAL_UNIT_PRICE


def _statement_reference(snapshot, version):
    membership_number = "".join(
        char if char.isalnum() or char in {"-", "_"} else "-"
        for char in snapshot.member.membership_number
    )
    return f"FPF-STMT-{snapshot.year}{snapshot.month:02d}-{membership_number}-S{snapshot.pk}-V{version}"


def _copy_statement_values(statement, snapshot):
    valuation = snapshot.monthly_valuation
    statement.member = snapshot.member
    statement.fund = snapshot.fund
    statement.monthly_valuation = valuation
    statement.member_snapshot = snapshot
    statement.year = snapshot.year
    statement.month = snapshot.month
    statement.opening_units = snapshot.opening_units
    statement.units_issued = snapshot.units_issued
    statement.units_redeemed = snapshot.units_redeemed
    statement.closing_units = snapshot.closing_units
    statement.opening_value = snapshot.opening_value
    statement.contributions = snapshot.contributions
    statement.expenses_allocated = snapshot.expenses_allocated
    statement.income_allocated = snapshot.income_allocated
    statement.adjustments_allocated = snapshot.adjustments_allocated
    statement.closing_value = snapshot.closing_value
    statement.unit_price = snapshot.unit_price
    statement.fund_opening_nav = valuation.opening_nav
    statement.fund_closing_nav = valuation.closing_nav
    statement.fund_total_contributions = valuation.total_contributions
    statement.fund_total_expenses = valuation.total_expenses
    statement.fund_total_income = valuation.total_income
    statement.fund_total_adjustments = valuation.total_adjustments
    statement.fund_total_units = valuation.closing_units
    statement.contribution_status_summary = snapshot.contribution_status_summary
    distribution_summary = member_distribution_statement_summary(snapshot.member, valuation)
    statement.distribution_gross_amount = distribution_summary["gross"]
    statement.distribution_adjustment_amount = distribution_summary["adjustment"]
    statement.distribution_net_amount = distribution_summary["net"]
    statement.distribution_paid_amount = distribution_summary["paid"]
    statement.distribution_outstanding_amount = distribution_summary["outstanding"]
    statement.distribution_payment_status_summary = distribution_summary["status_summary"]
    statement.distribution_tax_note = distribution_summary["tax_note"]
    return statement


def get_statement_context(statement):
    currency = statement.fund.base_currency
    loan_summaries = member_loan_statement_summary(statement.member, statement.fund)
    return {
        "statement": statement,
        "fund": statement.fund,
        "member": statement.member,
        "currency": currency,
        "period": f"{statement.year}-{statement.month:02d}",
        "member_summary": {
            "opening_units": statement.opening_units,
            "units_issued": statement.units_issued,
            "units_redeemed": statement.units_redeemed,
            "closing_units": statement.closing_units,
            "opening_value": statement.opening_value,
            "contributions": statement.contributions,
            "expenses_allocated": statement.expenses_allocated,
            "income_allocated": statement.income_allocated,
            "adjustments_allocated": statement.adjustments_allocated,
            "closing_value": statement.closing_value,
            "unit_price": statement.unit_price,
        },
        "fund_summary": {
            "opening_nav": statement.fund_opening_nav,
            "closing_nav": statement.fund_closing_nav,
            "total_contributions": statement.fund_total_contributions,
            "total_expenses": statement.fund_total_expenses,
            "total_income": statement.fund_total_income,
            "total_adjustments": statement.fund_total_adjustments,
            "total_units": statement.fund_total_units,
            "close_status": statement.monthly_valuation.get_close_status_display(),
            "valuation_id": statement.monthly_valuation_id,
        },
        "loan_summaries": loan_summaries,
        "distribution_summary": {
            "gross": statement.distribution_gross_amount,
            "adjustment": statement.distribution_adjustment_amount,
            "net": statement.distribution_net_amount,
            "paid": statement.distribution_paid_amount,
            "outstanding": statement.distribution_outstanding_amount,
            "payment_status": statement.distribution_payment_status_summary,
            "tax_note": statement.distribution_tax_note,
        },
        "disclaimer": (
            "First Principal Fund is a private member savings club system. "
            "This statement is based on internal records and the approved monthly valuation "
            "for the period shown. Values are not guaranteed returns and may change if a "
            "closed period is formally reopened and restated. Member distribution information "
            "is not tax or legal advice and does not determine whether a payment is legally a dividend."
        ),
    }


def _pdf_escape(value):
    text = str(value)
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _pdf_money(currency, value):
    return f"{currency.code} {Decimal(value):,.2f}"


def _pdf_units(value):
    return f"{Decimal(value):,.6f}"


def _statement_pdf_lines(statement):
    context = get_statement_context(statement)
    currency = context["currency"]
    member = context["member"]
    user = member.user
    name = user.get_full_name() or user.email
    generated_date = statement.generated_at.strftime("%Y-%m-%d %H:%M") if statement.generated_at else "Not generated"
    published_date = statement.published_at.strftime("%Y-%m-%d %H:%M") if statement.published_at else "Not published"
    lines = [
        ("First Principal Fund", 18),
        ("Member Monthly Statement", 14),
        (f"Statement reference: {statement.statement_reference}", 10),
        (f"Statement period: {statement.year}-{statement.month:02d}", 10),
        (f"Generated: {generated_date}", 10),
        (f"Published: {published_date}", 10),
        ("", 8),
        ("Member", 12),
        (f"Name: {name}", 10),
        (f"Membership number: {member.membership_number}", 10),
        (f"Currency: {currency.code}", 10),
        ("", 8),
        ("Member financial summary", 12),
        (f"Opening units: {_pdf_units(statement.opening_units)}", 10),
        (f"Units issued: {_pdf_units(statement.units_issued)}", 10),
        (f"Units redeemed: {_pdf_units(statement.units_redeemed)}", 10),
        (f"Closing units: {_pdf_units(statement.closing_units)}", 10),
        (f"Opening value: {_pdf_money(currency, statement.opening_value)}", 10),
        (f"Contributions this month: {_pdf_money(currency, statement.contributions)}", 10),
        (f"Expenses allocated: {_pdf_money(currency, statement.expenses_allocated)}", 10),
        (f"Income allocated: {_pdf_money(currency, statement.income_allocated)}", 10),
        (f"Adjustments allocated: {_pdf_money(currency, statement.adjustments_allocated)}", 10),
        (f"Closing value: {_pdf_money(currency, statement.closing_value)}", 10),
        (f"Official unit price: {currency.code} {Decimal(statement.unit_price):,.6f}", 10),
        ("", 8),
        ("Fund summary", 12),
        (f"Fund opening NAV: {_pdf_money(currency, statement.fund_opening_nav)}", 10),
        (f"Fund closing NAV: {_pdf_money(currency, statement.fund_closing_nav)}", 10),
        (f"Fund total contributions: {_pdf_money(currency, statement.fund_total_contributions)}", 10),
        (f"Fund total expenses: {_pdf_money(currency, statement.fund_total_expenses)}", 10),
        (f"Fund total income: {_pdf_money(currency, statement.fund_total_income)}", 10),
        (f"Fund total adjustments: {_pdf_money(currency, statement.fund_total_adjustments)}", 10),
        (f"Total fund units: {_pdf_units(statement.fund_total_units)}", 10),
        (f"Month close status: {statement.monthly_valuation.get_close_status_display()}", 10),
        (f"Monthly valuation id: {statement.monthly_valuation_id}", 10),
        ("", 8),
        ("Contribution status", 12),
        (statement.contribution_status_summary or "No contribution schedule summary available.", 10),
        ("", 8),
        ("Member distribution summary", 12),
        (f"Gross amount: {_pdf_money(currency, statement.distribution_gross_amount)}", 10),
        (f"Adjustments: {_pdf_money(currency, statement.distribution_adjustment_amount)}", 10),
        (f"Net amount: {_pdf_money(currency, statement.distribution_net_amount)}", 10),
        (f"Paid amount: {_pdf_money(currency, statement.distribution_paid_amount)}", 10),
        (f"Outstanding amount: {_pdf_money(currency, statement.distribution_outstanding_amount)}", 10),
        (f"Payment status: {statement.distribution_payment_status_summary or 'No member distribution entitlement in this period.'}", 10),
        ("Distribution notes: this system records member distributions/profit allocations only and does not provide tax or legal advice.", 9),
        ("", 8),
    ]
    loan_summaries = context.get("loan_summaries", [])
    if loan_summaries:
        lines.extend(
            [
                ("Loan summary", 12),
                ("Loan figures are manually recorded/off-system and shown from loan account records.", 9),
            ]
        )
        for summary in loan_summaries[:5]:
            controls = []
            if summary.get("arrears_total"):
                controls.append(f"arrears {_pdf_money(summary['currency'], summary['arrears_total'])}")
            if summary.get("next_due_date"):
                controls.append(f"next due {summary['next_due_date']} {_pdf_money(summary['currency'], summary['next_due_amount'])}")
            if summary.get("restructure_status"):
                controls.append(f"restructure {summary['restructure_status']}")
            if summary.get("writeoff_status"):
                controls.append(f"write-off {summary['writeoff_status']}")
            control_text = f" | {' | '.join(controls)}" if controls else ""
            lines.append(
                (
                    f"{summary['loan_reference']}: {summary['status']} | principal {_pdf_money(summary['currency'], summary['principal_amount'])} | outstanding {_pdf_money(summary['currency'], summary['outstanding_total'])}{control_text}",
                    9,
                )
            )
        lines.append(("", 8))
    lines.extend(
        [
        ("Notes", 12),
        (context["disclaimer"], 9),
        ("", 8),
        ("Generated by system | Page 1", 9),
        ]
    )
    return lines


def build_statement_pdf_bytes(statement):
    commands = [
        "q",
        "0.94 0.95 0.99 rg",
        "0 742 612 70 re f",
        "Q",
    ]
    y = 785
    for text, size in _statement_pdf_lines(statement):
        if not text:
            y -= 10
            continue
        safe = _pdf_escape(text)
        commands.append(f"BT /F1 {size} Tf 50 {y} Td ({safe}) Tj ET")
        y -= max(size + 4, 12)
        if y < 45:
            break
    content = "\n".join(commands).encode("latin-1", errors="replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n" + content + b"\nendstream",
    ]
    pdf = b"%PDF-1.4\n"
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += f"{index} 0 obj\n".encode("ascii") + obj + b"\nendobj\n"
    xref_offset = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n".encode("ascii")
    pdf += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        pdf += f"{offset:010d} 00000 n \n".encode("ascii")
    pdf += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode("ascii")
    return pdf


def save_statement_pdf(statement, actor=None, request=None):
    if statement.status == MemberMonthlyStatement.Status.PUBLISHED and statement.pdf_file:
        raise ValidationError("Published statement PDFs cannot be overwritten.")
    pdf_bytes = build_statement_pdf_bytes(statement)
    filename = f"{statement.statement_reference}.pdf"
    statement.pdf_file.save(filename, ContentFile(pdf_bytes), save=False)
    statement.save(update_fields=["pdf_file", "updated_at"])
    write_audit_log("PDF generated", statement, actor=actor, request=request)
    return statement


def _active_statement_for_snapshot(snapshot):
    return (
        MemberMonthlyStatement.objects.filter(member_snapshot=snapshot)
        .exclude(status=MemberMonthlyStatement.Status.VOIDED)
        .order_by("-statement_version", "-created_at")
        .first()
    )


def _next_statement_version(snapshot):
    current = (
        MemberMonthlyStatement.objects.filter(member_snapshot=snapshot)
        .aggregate(max_version=Max("statement_version"))
        .get("max_version")
        or 0
    )
    return current + 1


def generate_statement_for_member_snapshot(snapshot, actor, reason=None, request=None):
    try:
        with transaction.atomic():
            if not can_manage_statements(actor):
                raise PermissionDenied("You do not have permission to generate member statements.")
            snapshot = (
                MemberMonthlySnapshot.objects.select_related(
                    "member__user",
                    "fund__base_currency",
                    "monthly_valuation",
                )
                .select_for_update()
                .get(pk=snapshot.pk)
            )
            if snapshot.monthly_valuation.close_status != MonthlyValuation.CloseStatus.CLOSED:
                raise ValidationError("Statements can only be generated for closed monthly valuations.")
            existing = _active_statement_for_snapshot(snapshot)
            if existing and existing.status == MemberMonthlyStatement.Status.PUBLISHED:
                raise ValidationError("Published statements cannot be silently overwritten. Regenerate with a reason.")
            if existing:
                statement = existing
                before_state = serialize_instance(statement)
            else:
                version = _next_statement_version(snapshot)
                statement = MemberMonthlyStatement(
                    statement_reference=_statement_reference(snapshot, version),
                    statement_version=version,
                )
                before_state = None
            _copy_statement_values(statement, snapshot)
            statement.status = MemberMonthlyStatement.Status.GENERATED
            statement.generated_by = actor
            statement.generated_at = timezone.now()
            if reason:
                statement.notes = reason
            statement.save()
            save_statement_pdf(statement, actor=actor, request=request)
            write_audit_log(
                "statement generated",
                statement,
                actor=actor,
                before_state=before_state,
                reason=reason,
                request=request,
            )
            return statement
    except Exception as exc:
        write_audit_log("statement generation failed", snapshot, actor=actor, reason=str(exc), request=request)
        raise


def generate_statements_for_month(monthly_valuation, actor, request=None):
    if not can_manage_statements(actor):
        raise PermissionDenied("You do not have permission to generate member statements.")
    monthly_valuation = MonthlyValuation.objects.select_related("fund").get(pk=monthly_valuation.pk)
    if monthly_valuation.close_status != MonthlyValuation.CloseStatus.CLOSED:
        raise ValidationError("Statements can only be generated for a closed monthly valuation.")
    statements = []
    for snapshot in monthly_valuation.member_snapshots.select_related("member__user", "fund__base_currency", "monthly_valuation"):
        statements.append(generate_statement_for_member_snapshot(snapshot, actor, request=request))
    write_audit_log(
        "monthly batch statements generated",
        monthly_valuation,
        actor=actor,
        reason=f"{len(statements)} statement(s)",
        request=request,
    )
    return statements


def publish_statement(statement, actor, request=None):
    try:
        with transaction.atomic():
            if not can_publish_statements(actor):
                raise PermissionDenied("You do not have permission to publish member statements.")
            statement = (
                MemberMonthlyStatement.objects.select_for_update()
                .select_related("fund__base_currency", "member__user", "monthly_valuation")
                .get(pk=statement.pk)
            )
            if statement.status == MemberMonthlyStatement.Status.VOIDED:
                raise ValidationError("Voided statements cannot be published.")
            if statement.monthly_valuation.close_status != MonthlyValuation.CloseStatus.CLOSED:
                raise ValidationError("Statements can only be published for closed monthly valuations.")
            if statement.status == MemberMonthlyStatement.Status.PUBLISHED:
                return statement
            from .integrity import ensure_integrity_allows_workflow

            ensure_integrity_allows_workflow(statement.fund, "statement_publication", actor)
            if not statement.pdf_file:
                save_statement_pdf(statement, actor=actor, request=request)
            before_state = serialize_instance(statement)
            statement.status = MemberMonthlyStatement.Status.PUBLISHED
            statement.published_by = actor
            statement.published_at = timezone.now()
            statement.save(update_fields=["status", "published_by", "published_at", "updated_at"])
            write_audit_log("statement published", statement, actor=actor, before_state=before_state, request=request)
            _safe_notification("statement_published", statement, actor, notify_statement_published, statement, actor=actor)
            return statement
    except Exception as exc:
        try:
            failed_statement = MemberMonthlyStatement.objects.get(pk=statement.pk)
        except MemberMonthlyStatement.DoesNotExist:
            failed_statement = statement
        write_audit_log("statement publish failed", failed_statement, actor=actor, reason=str(exc), request=request)
        raise


def publish_statements_for_month(monthly_valuation, actor, request=None):
    if not can_publish_statements(actor):
        raise PermissionDenied("You do not have permission to publish member statements.")
    monthly_valuation = MonthlyValuation.objects.get(pk=monthly_valuation.pk)
    published = []
    statements = MemberMonthlyStatement.objects.filter(monthly_valuation=monthly_valuation).exclude(
        status=MemberMonthlyStatement.Status.VOIDED
    )
    for statement in statements.select_related("fund__base_currency", "member__user", "monthly_valuation"):
        published.append(publish_statement(statement, actor, request=request))
    write_audit_log(
        "monthly batch statements published",
        monthly_valuation,
        actor=actor,
        reason=f"{len(published)} statement(s)",
        request=request,
    )
    return published


def void_statement(statement, actor, reason, request=None):
    if not can_void_statements(actor):
        raise PermissionDenied("Only a Founder Admin can void member statements.")
    if not (reason or "").strip():
        raise ValidationError("Voiding a statement requires a reason.")
    with transaction.atomic():
        statement = MemberMonthlyStatement.objects.select_for_update().get(pk=statement.pk)
        if statement.status == MemberMonthlyStatement.Status.VOIDED:
            return statement
        before_state = serialize_instance(statement)
        statement.status = MemberMonthlyStatement.Status.VOIDED
        statement.voided_by = actor
        statement.voided_at = timezone.now()
        statement.void_reason = reason
        statement.save(update_fields=["status", "voided_by", "voided_at", "void_reason", "updated_at"])
        write_audit_log("statement voided", statement, actor=actor, before_state=before_state, reason=reason, request=request)
        return statement


def regenerate_statement(statement, actor, reason, request=None):
    if not can_void_statements(actor):
        raise PermissionDenied("Only a Founder Admin can regenerate member statements.")
    if not (reason or "").strip():
        raise ValidationError("Regenerating a statement requires a reason.")
    old_statement = MemberMonthlyStatement.objects.select_related("member_snapshot").get(pk=statement.pk)
    if old_statement.monthly_valuation.close_status != MonthlyValuation.CloseStatus.CLOSED:
        raise ValidationError("Statements can only be regenerated after the month is closed.")
    void_statement(old_statement, actor, reason, request=request)
    new_statement = generate_statement_for_member_snapshot(old_statement.member_snapshot, actor, reason=reason, request=request)
    write_audit_log(
        "statement regenerated",
        new_statement,
        actor=actor,
        reason=f"Regenerated from {old_statement.statement_reference}: {reason}",
        request=request,
    )
    return new_statement


def get_member_statement_history(member, fund):
    return MemberMonthlyStatement.objects.filter(member=member, fund=fund).select_related(
        "fund__base_currency",
        "monthly_valuation",
        "member_snapshot",
    )


def get_withdrawal_policy(fund):
    from .pilot_read_only import read_default_or_create
    policy, _ = read_default_or_create(WithdrawalPolicySetting, fund=fund)
    return policy


def update_withdrawal_policy(policy, actor, request=None, **updates):
    if not can_edit_withdrawal_policy(actor):
        raise PermissionDenied("Only a Founder Admin can edit withdrawal policy settings.")
    before_state = serialize_instance(policy)
    for field_name, value in updates.items():
        if hasattr(policy, field_name):
            setattr(policy, field_name, value)
    policy.save()
    write_audit_log(
        "withdrawal policy setting changed",
        policy,
        actor=actor,
        before_state=before_state,
        request=request,
    )
    return policy


def get_latest_withdrawal_basis(member, fund):
    valuation = get_latest_closed_valuation(fund)
    snapshot = None
    if valuation is not None:
        snapshot = valuation.member_snapshots.filter(member=member).select_related("monthly_valuation", "fund").first()
    return {
        "valuation": valuation,
        "snapshot": snapshot,
    }


def _percentage_to_decimal(value):
    if value is None or value == "":
        return None
    return Decimal(value).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _withdrawal_request_reference():
    return f"FPF-WDR-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}"


def calculate_withdrawal_estimate(member, fund, request_type, requested_amount=None, requested_percentage=None):
    policy = get_withdrawal_policy(fund)
    requested_amount = quantize_money(requested_amount) if requested_amount not in {None, ""} else None
    requested_percentage = _percentage_to_decimal(requested_percentage)
    if request_type == WithdrawalRequest.RequestType.PARTIAL_WITHDRAWAL and not policy.allow_partial_withdrawals:
        raise ValidationError("Partial withdrawals are disabled by the withdrawal policy.")
    if request_type == WithdrawalRequest.RequestType.EMERGENCY_WITHDRAWAL and not policy.allow_emergency_withdrawals:
        raise ValidationError("Emergency withdrawals are disabled by the withdrawal policy.")
    if request_type == WithdrawalRequest.RequestType.PARTIAL_WITHDRAWAL:
        if requested_amount is None and requested_percentage is None:
            raise ValidationError("Partial withdrawals require a requested amount or percentage.")
        if requested_amount is not None and requested_amount < policy.minimum_partial_withdrawal_amount:
            raise ValidationError("Requested amount is below the minimum partial withdrawal amount.")
        if requested_percentage is not None and requested_percentage > policy.maximum_partial_withdrawal_percentage:
            raise ValidationError("Requested percentage exceeds the withdrawal policy maximum.")

    basis = get_latest_withdrawal_basis(member, fund)
    valuation = basis["valuation"]
    snapshot = basis["snapshot"]
    earliest_payout_date = timezone.localdate() + timedelta(days=policy.default_notice_period_days)
    expiry_date = earliest_payout_date + timedelta(days=policy.maximum_payout_delay_days)
    if valuation is None or snapshot is None:
        return {
            "latest_closed_valuation": valuation,
            "member_snapshot": snapshot,
            "valuation_year": valuation.year if valuation else None,
            "valuation_month": valuation.month if valuation else None,
            "unit_price_used": valuation.closing_unit_price if valuation else None,
            "member_units_at_valuation": None,
            "member_value_at_valuation": None,
            "estimated_payout": None,
            "estimated_payout_notes": "No closed valuation/snapshot is available for this member. Manual review is required.",
            "liquidity_status": WithdrawalRequest.LiquidityStatus.MANUAL_REVIEW_REQUIRED,
            "notice_period_days": policy.default_notice_period_days,
            "earliest_payout_date": earliest_payout_date,
            "expiry_date": expiry_date,
        }

    member_value = quantize_money(snapshot.closing_value)
    if request_type == WithdrawalRequest.RequestType.TEST_SCENARIO:
        estimated_payout = Decimal("0.00")
        notes = "Test scenario only. This request is not treated as a real withdrawal."
    elif request_type in {WithdrawalRequest.RequestType.FULL_EXIT, WithdrawalRequest.RequestType.EMERGENCY_WITHDRAWAL}:
        estimated_payout = member_value
        notes = "Estimated payout is based on the member value in the latest closed monthly snapshot."
    elif requested_percentage is not None:
        estimated_payout = quantize_money(member_value * requested_percentage / Decimal("100.0000"))
        if estimated_payout > member_value:
            estimated_payout = member_value
        notes = "Partial estimate uses the requested percentage of the latest closed snapshot value."
    else:
        estimated_payout = min(requested_amount, member_value)
        notes = "Partial estimate uses the requested amount, capped at the latest closed snapshot value."

    return {
        "latest_closed_valuation": valuation,
        "member_snapshot": snapshot,
        "valuation_year": valuation.year,
        "valuation_month": valuation.month,
        "unit_price_used": snapshot.unit_price,
        "member_units_at_valuation": snapshot.closing_units,
        "member_value_at_valuation": member_value,
        "estimated_payout": quantize_money(estimated_payout),
        "estimated_payout_notes": notes,
        "liquidity_status": WithdrawalRequest.LiquidityStatus.NOT_CHECKED,
        "notice_period_days": policy.default_notice_period_days,
        "earliest_payout_date": earliest_payout_date,
        "expiry_date": expiry_date,
    }


def _apply_withdrawal_estimate(withdrawal_request, estimate):
    for field_name, value in estimate.items():
        setattr(withdrawal_request, field_name, value)
    return withdrawal_request


def _withdrawal_decision(withdrawal_request, decision_type, actor, previous_status, new_status, reason="", notes=""):
    return WithdrawalDecision.objects.create(
        withdrawal_request=withdrawal_request,
        decision_type=decision_type,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        previous_status=previous_status or "",
        new_status=new_status or "",
        reason=reason or "",
        notes=notes or "",
    )


def _change_withdrawal_status(withdrawal_request, *, actor, new_status, decision_type, reason="", notes="", request=None, required_reason=False):
    if required_reason and not (reason or "").strip():
        raise ValidationError("A reason is required for this withdrawal action.")
    before_state = serialize_instance(withdrawal_request)
    previous_status = withdrawal_request.status
    withdrawal_request.status = new_status
    now = timezone.now()
    update_fields = ["status", "updated_at"]
    if new_status == WithdrawalRequest.Status.SUBMITTED:
        withdrawal_request.submitted_at = withdrawal_request.submitted_at or now
        update_fields.append("submitted_at")
    elif new_status == WithdrawalRequest.Status.UNDER_REVIEW:
        withdrawal_request.reviewed_by = actor
        withdrawal_request.reviewed_at = now
        update_fields.extend(["reviewed_by", "reviewed_at"])
    elif new_status == WithdrawalRequest.Status.APPROVED:
        withdrawal_request.approved_by = actor
        withdrawal_request.approved_at = now
        update_fields.extend(["approved_by", "approved_at"])
    elif new_status == WithdrawalRequest.Status.REJECTED:
        withdrawal_request.rejected_by = actor
        withdrawal_request.rejected_at = now
        update_fields.extend(["rejected_by", "rejected_at"])
    elif new_status in {WithdrawalRequest.Status.CANCELLED_BY_MEMBER, WithdrawalRequest.Status.CANCELLED_BY_ADMIN}:
        withdrawal_request.cancelled_by = actor
        withdrawal_request.cancelled_at = now
        update_fields.extend(["cancelled_by", "cancelled_at"])
    withdrawal_request.save(update_fields=update_fields)
    _withdrawal_decision(
        withdrawal_request,
        decision_type,
        actor,
        previous_status,
        new_status,
        reason=reason,
        notes=notes,
    )
    action_map = {
        WithdrawalDecision.DecisionType.SUBMITTED: "withdrawal request submitted",
        WithdrawalDecision.DecisionType.REVIEWED: "withdrawal status changed",
        WithdrawalDecision.DecisionType.INFO_REQUESTED: "withdrawal info requested",
        WithdrawalDecision.DecisionType.APPROVED: "withdrawal request approved",
        WithdrawalDecision.DecisionType.REJECTED: "withdrawal request rejected",
        WithdrawalDecision.DecisionType.CANCELLED: "withdrawal request cancelled by admin"
        if new_status == WithdrawalRequest.Status.CANCELLED_BY_ADMIN
        else "withdrawal request cancelled by member",
        WithdrawalDecision.DecisionType.EXPIRED: "withdrawal request expired",
        WithdrawalDecision.DecisionType.PAYOUT_PENDING_MARKED: "withdrawal request marked payout pending",
    }
    action = action_map.get(decision_type, "withdrawal status changed")
    write_audit_log(action, withdrawal_request, actor=actor, before_state=before_state, reason=reason, request=request)
    if action != "withdrawal status changed":
        write_audit_log("withdrawal status changed", withdrawal_request, actor=actor, before_state=before_state, reason=reason, request=request)
    _safe_notification("withdrawal_request_status_changed", withdrawal_request, actor, notify_withdrawal_request_status, withdrawal_request, actor=actor)
    return withdrawal_request


def _assert_withdrawal_owner_or_privileged(member, actor):
    if actor is None or not getattr(actor, "is_authenticated", False):
        return
    if can_view_all_withdrawals(actor):
        return
    try:
        actor_profile = actor.profile
    except MemberProfile.DoesNotExist as exc:
        raise PermissionDenied("A member profile is required.") from exc
    if actor_profile.pk != member.pk:
        raise PermissionDenied("Members can only create withdrawal requests for themselves.")


@transaction.atomic
def create_withdrawal_request(member, fund, request_type, reason, requested_amount=None, requested_percentage=None, actor=None, member_notes="", request=None):
    _assert_withdrawal_owner_or_privileged(member, actor)
    estimate = calculate_withdrawal_estimate(member, fund, request_type, requested_amount, requested_percentage)
    withdrawal_request = WithdrawalRequest(
        member=member,
        fund=fund,
        request_reference=_withdrawal_request_reference(),
        request_type=request_type,
        status=WithdrawalRequest.Status.DRAFT,
        requested_amount=quantize_money(requested_amount) if requested_amount not in {None, ""} else None,
        requested_percentage=_percentage_to_decimal(requested_percentage),
        reason=reason,
        member_notes=member_notes,
    )
    _apply_withdrawal_estimate(withdrawal_request, estimate)
    withdrawal_request.save()
    write_audit_log("withdrawal request created", withdrawal_request, actor=actor, request=request)
    write_audit_log("withdrawal estimate calculated", withdrawal_request, actor=actor, request=request)
    return withdrawal_request


@transaction.atomic
def submit_withdrawal_request(withdrawal_request, actor, request=None):
    withdrawal_request = WithdrawalRequest.objects.select_for_update().get(pk=withdrawal_request.pk)
    profile = getattr(actor, "profile", None)
    if not can_view_all_withdrawals(actor) and withdrawal_request.member_id != getattr(profile, "id", None):
        raise PermissionDenied("You can only submit your own withdrawal requests.")
    if withdrawal_request.status not in {WithdrawalRequest.Status.DRAFT, WithdrawalRequest.Status.INFO_REQUESTED}:
        raise ValidationError("Only draft or info-requested withdrawal requests can be submitted.")
    return _change_withdrawal_status(
        withdrawal_request,
        actor=actor,
        new_status=WithdrawalRequest.Status.SUBMITTED,
        decision_type=WithdrawalDecision.DecisionType.SUBMITTED,
        request=request,
    )


@transaction.atomic
def refresh_withdrawal_estimate(withdrawal_request, actor, reason=None, request=None):
    if not can_financially_review_withdrawals(actor):
        raise PermissionDenied("You do not have permission to refresh withdrawal estimates.")
    withdrawal_request = WithdrawalRequest.objects.select_for_update().get(pk=withdrawal_request.pk)
    before_state = serialize_instance(withdrawal_request)
    old_values = {
        "latest_closed_valuation_id": withdrawal_request.latest_closed_valuation_id,
        "member_snapshot_id": withdrawal_request.member_snapshot_id,
        "member_value_at_valuation": withdrawal_request.member_value_at_valuation,
        "estimated_payout": withdrawal_request.estimated_payout,
        "unit_price_used": withdrawal_request.unit_price_used,
    }
    estimate = calculate_withdrawal_estimate(
        withdrawal_request.member,
        withdrawal_request.fund,
        withdrawal_request.request_type,
        withdrawal_request.requested_amount,
        withdrawal_request.requested_percentage,
    )
    _apply_withdrawal_estimate(withdrawal_request, estimate)
    new_values = {
        "latest_closed_valuation_id": withdrawal_request.latest_closed_valuation_id,
        "member_snapshot_id": withdrawal_request.member_snapshot_id,
        "member_value_at_valuation": withdrawal_request.member_value_at_valuation,
        "estimated_payout": withdrawal_request.estimated_payout,
        "unit_price_used": withdrawal_request.unit_price_used,
    }
    if old_values != new_values and not (reason or "").strip():
        raise ValidationError("A reason is required when refreshed withdrawal estimate values change.")
    withdrawal_request.save()
    _withdrawal_decision(
        withdrawal_request,
        WithdrawalDecision.DecisionType.ESTIMATE_REFRESHED,
        actor,
        withdrawal_request.status,
        withdrawal_request.status,
        reason=reason or "",
        notes="Withdrawal estimate refreshed.",
    )
    write_audit_log(
        "withdrawal estimate refreshed",
        withdrawal_request,
        actor=actor,
        before_state=before_state,
        reason=reason,
        request=request,
    )
    return withdrawal_request


@transaction.atomic
def mark_withdrawal_under_review(withdrawal_request, actor, liquidity_status=None, notes="", request=None):
    if not can_financially_review_withdrawals(actor):
        raise PermissionDenied("You do not have permission to mark withdrawal requests under review.")
    withdrawal_request = WithdrawalRequest.objects.select_for_update().get(pk=withdrawal_request.pk)
    if withdrawal_request.status != WithdrawalRequest.Status.SUBMITTED:
        raise ValidationError("Only submitted withdrawal requests can move under review.")
    if liquidity_status:
        withdrawal_request.liquidity_status = liquidity_status
        if notes:
            withdrawal_request.admin_notes = notes
        withdrawal_request.save(update_fields=["liquidity_status", "admin_notes", "updated_at"])
    return _change_withdrawal_status(
        withdrawal_request,
        actor=actor,
        new_status=WithdrawalRequest.Status.UNDER_REVIEW,
        decision_type=WithdrawalDecision.DecisionType.REVIEWED,
        notes=notes,
        request=request,
    )


@transaction.atomic
def request_withdrawal_info(withdrawal_request, actor, reason, request=None):
    if not can_review_withdrawals(actor):
        raise PermissionDenied("You do not have permission to request withdrawal information.")
    withdrawal_request = WithdrawalRequest.objects.select_for_update().get(pk=withdrawal_request.pk)
    if withdrawal_request.status != WithdrawalRequest.Status.UNDER_REVIEW:
        raise ValidationError("More information can only be requested while a withdrawal is under review.")
    return _change_withdrawal_status(
        withdrawal_request,
        actor=actor,
        new_status=WithdrawalRequest.Status.INFO_REQUESTED,
        decision_type=WithdrawalDecision.DecisionType.INFO_REQUESTED,
        reason=reason,
        request=request,
        required_reason=True,
    )


@transaction.atomic
def approve_withdrawal_request(withdrawal_request, actor, reason, request=None):
    if not can_approve_withdrawals(actor):
        raise PermissionDenied("Only a Founder Admin can approve withdrawal requests.")
    withdrawal_request = WithdrawalRequest.objects.select_for_update().get(pk=withdrawal_request.pk)
    if withdrawal_request.status != WithdrawalRequest.Status.UNDER_REVIEW:
        raise ValidationError("Only withdrawal requests under review can be approved.")
    return _change_withdrawal_status(
        withdrawal_request,
        actor=actor,
        new_status=WithdrawalRequest.Status.APPROVED,
        decision_type=WithdrawalDecision.DecisionType.APPROVED,
        reason=reason,
        request=request,
        required_reason=True,
    )


@transaction.atomic
def reject_withdrawal_request(withdrawal_request, actor, reason, request=None):
    if not can_approve_withdrawals(actor):
        raise PermissionDenied("Only a Founder Admin can reject withdrawal requests.")
    withdrawal_request = WithdrawalRequest.objects.select_for_update().get(pk=withdrawal_request.pk)
    if withdrawal_request.status != WithdrawalRequest.Status.UNDER_REVIEW:
        raise ValidationError("Only withdrawal requests under review can be rejected.")
    return _change_withdrawal_status(
        withdrawal_request,
        actor=actor,
        new_status=WithdrawalRequest.Status.REJECTED,
        decision_type=WithdrawalDecision.DecisionType.REJECTED,
        reason=reason,
        request=request,
        required_reason=True,
    )


@transaction.atomic
def cancel_withdrawal_request(withdrawal_request, actor, reason, request=None):
    if not (reason or "").strip():
        raise ValidationError("Cancelling a withdrawal request requires a reason.")
    policy = get_withdrawal_policy(withdrawal_request.fund)
    withdrawal_request = WithdrawalRequest.objects.select_for_update().get(pk=withdrawal_request.pk)
    profile = getattr(actor, "profile", None)
    if withdrawal_request.member_id == getattr(profile, "id", None) and not can_view_all_withdrawals(actor):
        if not policy.allow_member_cancellation:
            raise PermissionDenied("Member cancellation is disabled by the withdrawal policy.")
        if withdrawal_request.status not in {WithdrawalRequest.Status.DRAFT, WithdrawalRequest.Status.SUBMITTED}:
            raise ValidationError("Members can only cancel draft or submitted withdrawal requests.")
        return _change_withdrawal_status(
            withdrawal_request,
            actor=actor,
            new_status=WithdrawalRequest.Status.CANCELLED_BY_MEMBER,
            decision_type=WithdrawalDecision.DecisionType.CANCELLED,
            reason=reason,
            request=request,
        )
    if not can_approve_withdrawals(actor):
        raise PermissionDenied("Only a Founder Admin can cancel another member's withdrawal request.")
    if withdrawal_request.status not in {WithdrawalRequest.Status.SUBMITTED, WithdrawalRequest.Status.UNDER_REVIEW, WithdrawalRequest.Status.INFO_REQUESTED}:
        raise ValidationError("Only active withdrawal requests can be cancelled by admin.")
    return _change_withdrawal_status(
        withdrawal_request,
        actor=actor,
        new_status=WithdrawalRequest.Status.CANCELLED_BY_ADMIN,
        decision_type=WithdrawalDecision.DecisionType.CANCELLED,
        reason=reason,
        request=request,
    )


@transaction.atomic
def mark_withdrawal_payout_pending(withdrawal_request, actor, reason, request=None):
    if not can_approve_withdrawals(actor):
        raise PermissionDenied("Only a Founder Admin can mark withdrawals payout pending.")
    withdrawal_request = WithdrawalRequest.objects.select_for_update().get(pk=withdrawal_request.pk)
    if withdrawal_request.status != WithdrawalRequest.Status.APPROVED:
        raise ValidationError("Only approved withdrawal requests can move to payout pending.")
    return _change_withdrawal_status(
        withdrawal_request,
        actor=actor,
        new_status=WithdrawalRequest.Status.PAYOUT_PENDING,
        decision_type=WithdrawalDecision.DecisionType.PAYOUT_PENDING_MARKED,
        reason=reason,
        request=request,
        required_reason=True,
    )


@transaction.atomic
def expire_old_withdrawal_requests(as_of_date, actor=None, request=None):
    expired = []
    queryset = WithdrawalRequest.objects.select_for_update().filter(
        status__in=[
            WithdrawalRequest.Status.SUBMITTED,
            WithdrawalRequest.Status.UNDER_REVIEW,
            WithdrawalRequest.Status.INFO_REQUESTED,
        ],
        expiry_date__isnull=False,
        expiry_date__lte=as_of_date,
    )
    for withdrawal_request in queryset:
        expired.append(
            _change_withdrawal_status(
                withdrawal_request,
                actor=actor,
                new_status=WithdrawalRequest.Status.EXPIRED,
                decision_type=WithdrawalDecision.DecisionType.EXPIRED,
                reason=f"Expired as of {as_of_date}",
                request=request,
            )
        )
    return expired


def get_member_withdrawal_history(member, fund):
    return WithdrawalRequest.objects.filter(member=member, fund=fund).select_related(
        "latest_closed_valuation",
        "member_snapshot",
        "fund__base_currency",
    )


WITHDRAWAL_EXECUTION_ACTIVE_STATUSES = {
    WithdrawalExecution.Status.DRAFT,
    WithdrawalExecution.Status.PENDING_FINAL_REVIEW,
    WithdrawalExecution.Status.APPROVED_FOR_EXECUTION,
    WithdrawalExecution.Status.EXECUTED,
    WithdrawalExecution.Status.PAYMENT_RECORDED,
    WithdrawalExecution.Status.COMPLETED,
}


def _withdrawal_execution_reference():
    return f"FPF-WEX-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}"


def _withdrawal_ledger_reference():
    return f"FPF-WDL-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}"


def _is_approved_governance_decision(decision):
    return bool(
        decision
        and decision.status in {
            GovernanceDecision.Status.APPROVED,
            GovernanceDecision.Status.IMPLEMENTED,
        }
    )


def _execution_decision(
    execution,
    decision_type,
    actor,
    previous_status,
    new_status,
    reason="",
    notes="",
    linked_governance_decision=None,
):
    return WithdrawalExecutionDecision.objects.create(
        execution=execution,
        decision_type=decision_type,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        previous_status=previous_status or "",
        new_status=new_status or "",
        reason=reason or "",
        notes=notes or "",
        linked_governance_decision=linked_governance_decision,
    )


def _set_execution_status(
    execution,
    *,
    actor,
    new_status,
    decision_type,
    reason="",
    notes="",
    linked_governance_decision=None,
    update_fields=None,
    request=None,
):
    before_state = serialize_instance(execution)
    previous_status = execution.status
    execution.status = new_status
    now = timezone.now()
    fields = set(update_fields or [])
    fields.update({"status", "updated_at"})
    if new_status == WithdrawalExecution.Status.PENDING_FINAL_REVIEW:
        execution.reviewed_by = actor
        execution.reviewed_at = now
        fields.update({"reviewed_by", "reviewed_at"})
    elif new_status == WithdrawalExecution.Status.APPROVED_FOR_EXECUTION:
        execution.approved_by = actor
        execution.approved_at = now
        fields.update({"approved_by", "approved_at"})
    elif new_status == WithdrawalExecution.Status.EXECUTED:
        execution.executed_by = actor
        execution.executed_at = now
        fields.update({"executed_by", "executed_at"})
    elif new_status == WithdrawalExecution.Status.PAYMENT_RECORDED:
        execution.payment_recorded_by = actor
        execution.payment_recorded_at = now
        fields.update({"payment_recorded_by", "payment_recorded_at"})
    elif new_status == WithdrawalExecution.Status.COMPLETED:
        execution.completed_by = actor
        execution.completed_at = now
        fields.update({"completed_by", "completed_at"})
    elif new_status == WithdrawalExecution.Status.CANCELLED:
        execution.cancelled_by = actor
        execution.cancelled_at = now
        execution.cancellation_reason = reason
        fields.update({"cancelled_by", "cancelled_at", "cancellation_reason"})
    elif new_status == WithdrawalExecution.Status.REVERSED:
        execution.reversed_by = actor
        execution.reversed_at = now
        execution.reversal_reason = reason
        fields.update({"reversed_by", "reversed_at", "reversal_reason"})
    if linked_governance_decision is not None:
        execution.linked_governance_decision = linked_governance_decision
        fields.add("linked_governance_decision")
    execution._allow_execution_update = True
    execution.save(update_fields=list(fields))
    _execution_decision(
        execution,
        decision_type,
        actor,
        previous_status,
        new_status,
        reason=reason,
        notes=notes,
        linked_governance_decision=linked_governance_decision,
    )
    write_audit_log(
        f"withdrawal execution {decision_type.replace('_', ' ')}",
        execution,
        actor=actor,
        before_state=before_state,
        reason=reason,
        request=request,
    )
    _safe_notification("withdrawal_execution_status_changed", execution, actor, notify_withdrawal_execution_status, execution, actor=actor)
    return execution


def _hash_uploaded_file(file_obj):
    if not file_obj:
        return ""
    position = None
    if hasattr(file_obj, "tell"):
        try:
            position = file_obj.tell()
        except (OSError, ValueError):
            position = None
    if hasattr(file_obj, "seek"):
        try:
            file_obj.seek(0)
        except (OSError, ValueError):
            pass
    digest = hashlib.sha256()
    if hasattr(file_obj, "chunks"):
        for chunk in file_obj.chunks():
            digest.update(chunk)
    else:
        data = file_obj.read()
        digest.update(data.encode("utf-8") if isinstance(data, str) else data)
    if hasattr(file_obj, "seek"):
        try:
            file_obj.seek(position or 0)
        except (OSError, ValueError):
            pass
    return digest.hexdigest()


def _member_has_unpaid_contributions(member, fund):
    return ContributionSchedule.objects.filter(
        member=member,
        fund=fund,
        amount_outstanding__gt=Decimal("0.00"),
        status__in=[
            ContributionSchedule.Status.PENDING,
            ContributionSchedule.Status.PARTIAL,
            ContributionSchedule.Status.MISSED,
        ],
    ).exists()


def _latest_backup_available():
    return BackupRecord.objects.filter(
        status__in=[
            BackupRecord.Status.COMPLETED,
            BackupRecord.Status.VERIFIED,
            BackupRecord.Status.RESTORED_TESTED,
        ],
        backup_type__in=[
            BackupRecord.BackupType.DATABASE,
            BackupRecord.BackupType.FULL,
        ],
    ).exists()


def get_withdrawal_execution_basis(
    withdrawal_request,
    *,
    valuation_basis=WithdrawalExecution.ValuationBasis.LATEST_CLOSED_MONTH,
    monthly_valuation=None,
    linked_governance_decision=None,
    actor=None,
):
    policy = get_withdrawal_policy(withdrawal_request.fund)
    valuation = None
    snapshot = None
    notes = []

    if valuation_basis == WithdrawalExecution.ValuationBasis.LATEST_CLOSED_MONTH:
        valuation = get_latest_closed_valuation(withdrawal_request.fund)
        notes.append("Execution basis uses the latest closed monthly valuation.")
    elif valuation_basis == WithdrawalExecution.ValuationBasis.SPECIFIC_CLOSED_MONTH:
        if monthly_valuation is None:
            raise ValidationError("Select a closed monthly valuation for the execution basis.")
        valuation = monthly_valuation
        notes.append("Execution basis uses a selected closed monthly valuation.")
    elif valuation_basis == WithdrawalExecution.ValuationBasis.GOVERNANCE_APPROVED_MANUAL:
        if policy.require_governance_decision_for_manual_basis and not _is_approved_governance_decision(linked_governance_decision):
            raise ValidationError("Manual valuation basis requires an approved governance decision.")
        if not is_founder_admin(actor):
            raise PermissionDenied("Only a Founder Admin can prepare a manual valuation basis.")
        valuation = monthly_valuation or withdrawal_request.latest_closed_valuation or get_latest_closed_valuation(withdrawal_request.fund)
        notes.append("Execution basis uses a governance-approved manual basis.")
    else:
        raise ValidationError("Unknown withdrawal execution valuation basis.")

    if valuation is not None:
        if valuation.fund_id != withdrawal_request.fund_id:
            raise ValidationError("Selected valuation does not belong to this fund.")
        if (
            valuation.close_status != MonthlyValuation.CloseStatus.CLOSED
            and not (
                valuation_basis == WithdrawalExecution.ValuationBasis.GOVERNANCE_APPROVED_MANUAL
                and policy.allow_execution_against_reopened_month
            )
        ):
            raise ValidationError("Withdrawal execution must use a closed valuation unless a policy-approved manual basis applies.")
        snapshot = valuation.member_snapshots.filter(member=withdrawal_request.member).first()

    if snapshot is None and valuation_basis != WithdrawalExecution.ValuationBasis.GOVERNANCE_APPROVED_MANUAL:
        raise ValidationError("No closed member snapshot is available for this withdrawal execution.")

    account, _ = ensure_member_account(withdrawal_request.member, withdrawal_request.fund, actor=actor)
    unit_price = Decimal("0.000000")
    units_before = Decimal("0.000000")
    member_value = Decimal("0.00")
    valuation_date = timezone.localdate()
    if snapshot is not None:
        unit_price = snapshot.unit_price
        units_before = snapshot.closing_units
        member_value = snapshot.closing_value
        valuation_date = valuation.period_end
    elif valuation is not None:
        unit_price = valuation.closing_unit_price
        units_before = account.total_units
        member_value = quantize_money(units_before * unit_price)
        valuation_date = valuation.period_end
    else:
        unit_price = withdrawal_request.unit_price_used or calculate_current_unit_price(withdrawal_request.fund)
        units_before = account.total_units
        member_value = quantize_money(units_before * unit_price)

    return {
        "monthly_valuation": valuation,
        "member_snapshot": snapshot,
        "unit_price": quantize_units(unit_price),
        "units_before": quantize_units(units_before),
        "member_value": quantize_money(member_value),
        "valuation_date": valuation_date,
        "notes": " ".join(notes),
    }


def calculate_final_withdrawal_execution(
    withdrawal_request,
    *,
    valuation_basis=WithdrawalExecution.ValuationBasis.LATEST_CLOSED_MONTH,
    monthly_valuation=None,
    units_to_redeem=None,
    fees_or_penalties=Decimal("0.00"),
    linked_governance_decision=None,
    actor=None,
):
    policy = get_withdrawal_policy(withdrawal_request.fund)
    basis = get_withdrawal_execution_basis(
        withdrawal_request,
        valuation_basis=valuation_basis,
        monthly_valuation=monthly_valuation,
        linked_governance_decision=linked_governance_decision,
        actor=actor,
    )
    unit_price = basis["unit_price"]
    units_before = basis["units_before"]
    fees = quantize_money(fees_or_penalties or Decimal("0.00"))
    if unit_price <= Decimal("0.000000"):
        raise ValidationError("Execution unit price must be greater than zero.")

    if units_to_redeem in {None, ""}:
        if withdrawal_request.request_type in {
            WithdrawalRequest.RequestType.FULL_EXIT,
            WithdrawalRequest.RequestType.EMERGENCY_WITHDRAWAL,
        }:
            units_to_redeem = units_before
        elif withdrawal_request.requested_percentage is not None:
            units_to_redeem = units_before * withdrawal_request.requested_percentage / Decimal("100.0000")
        elif withdrawal_request.requested_amount is not None:
            units_to_redeem = withdrawal_request.requested_amount / unit_price
        elif withdrawal_request.estimated_payout is not None:
            units_to_redeem = withdrawal_request.estimated_payout / unit_price
        else:
            units_to_redeem = units_before

    units_to_redeem = quantize_units(units_to_redeem)
    if units_to_redeem <= Decimal("0.000000"):
        raise ValidationError("Units to redeem must be greater than zero.")
    if units_to_redeem < policy.minimum_units_to_redeem:
        raise ValidationError("Units to redeem are below the withdrawal execution policy minimum.")
    if units_to_redeem > units_before:
        units_to_redeem = units_before
    if not policy.allow_partial_unit_redemption and units_to_redeem != units_before:
        raise ValidationError("Partial unit redemption is disabled by withdrawal execution policy.")

    gross = quantize_money(units_to_redeem * unit_price)
    if fees > gross:
        raise ValidationError("Fees or penalties cannot exceed the gross redemption amount.")
    net = quantize_money(gross - fees)
    units_after = quantize_units(units_before - units_to_redeem)
    if units_after < Decimal("0.000000"):
        raise ValidationError("Withdrawal execution would create negative units.")

    return {
        **basis,
        "units_to_redeem": units_to_redeem,
        "units_after": units_after,
        "gross_redemption_amount": gross,
        "fees_or_penalties": fees,
        "net_payout_amount": net,
        "base_currency_amount": net,
    }


def validate_withdrawal_execution_preconditions(execution, *, actor=None, raise_exception=False):
    policy = get_withdrawal_policy(execution.fund)
    failures = []
    if not policy.allow_withdrawal_execution:
        failures.append("Withdrawal execution is disabled by policy.")
    if execution.withdrawal_request.status not in {
        WithdrawalRequest.Status.APPROVED,
        WithdrawalRequest.Status.PAYOUT_PENDING,
    }:
        failures.append("Withdrawal request must be approved or payout pending before execution.")
    duplicate_active = WithdrawalExecution.objects.filter(
        withdrawal_request=execution.withdrawal_request,
        status__in=WITHDRAWAL_EXECUTION_ACTIVE_STATUSES,
    ).exclude(pk=execution.pk)
    if duplicate_active.exists():
        failures.append("Another active execution already exists for this withdrawal request.")
    if execution.units_to_redeem <= Decimal("0.000000"):
        failures.append("Units to redeem must be greater than zero.")
    if execution.units_after < Decimal("0.000000"):
        failures.append("Execution cannot leave negative units.")
    account, _ = ensure_member_account(execution.member, execution.fund, actor=actor)
    if account.total_units - execution.units_to_redeem < Decimal("0.000000"):
        failures.append("Live member account does not have enough units for this redemption.")
    if (
        execution.monthly_valuation_id
        and execution.monthly_valuation.close_status != MonthlyValuation.CloseStatus.CLOSED
        and not policy.allow_execution_against_reopened_month
    ):
        failures.append("Selected valuation is not closed.")
    if policy.block_execution_if_member_has_unpaid_contributions and _member_has_unpaid_contributions(execution.member, execution.fund):
        failures.append("Member has unpaid contribution schedules.")
    if policy.block_execution_if_latest_statement_unpublished and execution.member_snapshot_id:
        has_published = MemberMonthlyStatement.objects.filter(
            member_snapshot=execution.member_snapshot,
            status=MemberMonthlyStatement.Status.PUBLISHED,
        ).exists()
        if not has_published:
            failures.append("Latest statement for the execution snapshot is not published.")
    if policy.require_backup_before_execution and not _latest_backup_available():
        failures.append("No completed or verified database/full backup is available before execution.")
    if (
        policy.max_days_between_approval_and_execution
        and execution.approved_at
        and timezone.now() - execution.approved_at > timedelta(days=policy.max_days_between_approval_and_execution)
    ):
        failures.append("Execution approval is older than the policy maximum execution window.")
    if failures and raise_exception:
        raise ValidationError(" ".join(failures))
    return failures


@transaction.atomic
def create_withdrawal_execution(
    withdrawal_request,
    actor,
    *,
    execution_type=None,
    valuation_basis=WithdrawalExecution.ValuationBasis.LATEST_CLOSED_MONTH,
    monthly_valuation=None,
    units_to_redeem=None,
    fees_or_penalties=Decimal("0.00"),
    calculation_notes="",
    notes="",
    linked_governance_decision=None,
    request=None,
):
    if not can_prepare_withdrawal_execution(actor):
        raise PermissionDenied("You do not have permission to prepare withdrawal executions.")
    withdrawal_request = WithdrawalRequest.objects.select_for_update().select_related("fund__base_currency", "member__user").get(pk=withdrawal_request.pk)
    if withdrawal_request.status not in {WithdrawalRequest.Status.APPROVED, WithdrawalRequest.Status.PAYOUT_PENDING}:
        raise ValidationError("Only approved or payout-pending withdrawal requests can be prepared for execution.")
    if WithdrawalExecution.objects.filter(withdrawal_request=withdrawal_request, status__in=WITHDRAWAL_EXECUTION_ACTIVE_STATUSES).exists():
        raise ValidationError("An active execution already exists for this withdrawal request.")

    calculation = calculate_final_withdrawal_execution(
        withdrawal_request,
        valuation_basis=valuation_basis,
        monthly_valuation=monthly_valuation,
        units_to_redeem=units_to_redeem,
        fees_or_penalties=fees_or_penalties,
        linked_governance_decision=linked_governance_decision,
        actor=actor,
    )
    request_type_map = {
        WithdrawalRequest.RequestType.FULL_EXIT: WithdrawalExecution.ExecutionType.FULL_EXIT,
        WithdrawalRequest.RequestType.PARTIAL_WITHDRAWAL: WithdrawalExecution.ExecutionType.PARTIAL_WITHDRAWAL,
        WithdrawalRequest.RequestType.EMERGENCY_WITHDRAWAL: WithdrawalExecution.ExecutionType.EMERGENCY_WITHDRAWAL,
        WithdrawalRequest.RequestType.TEST_SCENARIO: WithdrawalExecution.ExecutionType.CORRECTION,
    }
    execution = WithdrawalExecution.objects.create(
        execution_reference=_withdrawal_execution_reference(),
        withdrawal_request=withdrawal_request,
        fund=withdrawal_request.fund,
        member=withdrawal_request.member,
        execution_type=execution_type or request_type_map.get(withdrawal_request.request_type, WithdrawalExecution.ExecutionType.CORRECTION),
        valuation_basis=valuation_basis,
        valuation_date=calculation["valuation_date"],
        monthly_valuation=calculation["monthly_valuation"],
        member_snapshot=calculation["member_snapshot"],
        unit_price=calculation["unit_price"],
        units_before=calculation["units_before"],
        units_to_redeem=calculation["units_to_redeem"],
        units_after=calculation["units_after"],
        gross_redemption_amount=calculation["gross_redemption_amount"],
        fees_or_penalties=calculation["fees_or_penalties"],
        net_payout_amount=calculation["net_payout_amount"],
        currency=withdrawal_request.fund.base_currency,
        base_currency_amount=calculation["base_currency_amount"],
        calculation_notes=calculation_notes or calculation["notes"],
        requested_by=withdrawal_request.member.user,
        prepared_by=actor,
        prepared_at=timezone.now(),
        linked_governance_decision=linked_governance_decision,
        notes=notes,
    )
    _execution_decision(
        execution,
        WithdrawalExecutionDecision.DecisionType.CREATED,
        actor,
        "",
        execution.status,
        notes=notes or calculation["notes"],
        linked_governance_decision=linked_governance_decision,
    )
    write_audit_log("withdrawal execution created", execution, actor=actor, request=request)
    return execution


@transaction.atomic
def refresh_withdrawal_execution_calculation(
    execution,
    actor,
    *,
    reason,
    units_to_redeem=None,
    fees_or_penalties=None,
    monthly_valuation=None,
    linked_governance_decision=None,
    request=None,
):
    if not can_prepare_withdrawal_execution(actor):
        raise PermissionDenied("You do not have permission to refresh withdrawal execution calculations.")
    if not (reason or "").strip():
        raise ValidationError("A reason is required to refresh a withdrawal execution calculation.")
    execution = WithdrawalExecution.objects.select_for_update().select_related("withdrawal_request", "fund__base_currency", "member").get(pk=execution.pk)
    if execution.status not in {
        WithdrawalExecution.Status.DRAFT,
        WithdrawalExecution.Status.PENDING_FINAL_REVIEW,
        WithdrawalExecution.Status.APPROVED_FOR_EXECUTION,
    }:
        raise ValidationError("Only unexecuted withdrawal executions can be recalculated.")
    calculation = calculate_final_withdrawal_execution(
        execution.withdrawal_request,
        valuation_basis=execution.valuation_basis,
        monthly_valuation=monthly_valuation or execution.monthly_valuation,
        units_to_redeem=units_to_redeem if units_to_redeem not in {None, ""} else execution.units_to_redeem,
        fees_or_penalties=fees_or_penalties if fees_or_penalties is not None else execution.fees_or_penalties,
        linked_governance_decision=linked_governance_decision or execution.linked_governance_decision,
        actor=actor,
    )
    before_state = serialize_instance(execution)
    for field_name in [
        "valuation_date",
        "monthly_valuation",
        "member_snapshot",
        "unit_price",
        "units_before",
        "units_to_redeem",
        "units_after",
        "gross_redemption_amount",
        "fees_or_penalties",
        "net_payout_amount",
        "base_currency_amount",
    ]:
        setattr(execution, field_name, calculation[field_name])
    execution.calculation_notes = calculation["notes"]
    if linked_governance_decision is not None:
        execution.linked_governance_decision = linked_governance_decision
    execution._allow_execution_update = True
    execution.save()
    _execution_decision(
        execution,
        WithdrawalExecutionDecision.DecisionType.PREPARED,
        actor,
        execution.status,
        execution.status,
        reason=reason,
        notes="Calculation refreshed.",
        linked_governance_decision=linked_governance_decision,
    )
    write_audit_log("withdrawal execution calculation refreshed", execution, actor=actor, before_state=before_state, reason=reason, request=request)
    return execution


@transaction.atomic
def review_withdrawal_execution(execution, actor, notes="", request=None):
    if not can_review_withdrawal_execution(actor):
        raise PermissionDenied("You do not have permission to review withdrawal executions.")
    execution = WithdrawalExecution.objects.select_for_update().get(pk=execution.pk)
    if execution.status != WithdrawalExecution.Status.DRAFT:
        raise ValidationError("Only draft withdrawal executions can be reviewed.")
    return _set_execution_status(
        execution,
        actor=actor,
        new_status=WithdrawalExecution.Status.PENDING_FINAL_REVIEW,
        decision_type=WithdrawalExecutionDecision.DecisionType.REVIEWED,
        notes=notes,
        request=request,
    )


@transaction.atomic
def approve_withdrawal_execution(execution, actor, reason, linked_governance_decision=None, request=None):
    if not can_approve_withdrawal_execution(actor):
        raise PermissionDenied("Only a Founder Admin can approve withdrawal execution.")
    if not (reason or "").strip():
        raise ValidationError("A reason is required to approve withdrawal execution.")
    execution = WithdrawalExecution.objects.select_for_update().get(pk=execution.pk)
    policy = get_withdrawal_policy(execution.fund)
    expected_statuses = {WithdrawalExecution.Status.PENDING_FINAL_REVIEW}
    if not policy.require_treasurer_review_before_execution:
        expected_statuses.add(WithdrawalExecution.Status.DRAFT)
    if execution.status not in expected_statuses:
        raise ValidationError("Withdrawal execution must complete required review before approval.")
    validate_withdrawal_execution_preconditions(execution, actor=actor, raise_exception=True)
    return _set_execution_status(
        execution,
        actor=actor,
        new_status=WithdrawalExecution.Status.APPROVED_FOR_EXECUTION,
        decision_type=WithdrawalExecutionDecision.DecisionType.APPROVED_FOR_EXECUTION,
        reason=reason,
        linked_governance_decision=linked_governance_decision,
        request=request,
    )


def _post_withdrawal_execution_ledger(execution, actor, request=None):
    ledger_transaction = create_draft_transaction(
        fund=execution.fund,
        transaction_type=LedgerTransaction.TransactionType.WITHDRAWAL,
        transaction_date=timezone.localdate(),
        description=f"Withdrawal execution {execution.execution_reference} for {execution.member.user.email}",
        original_amount=execution.net_payout_amount,
        original_currency=execution.currency,
        base_amount=execution.base_currency_amount,
        base_currency=execution.fund.base_currency,
        direction=LedgerTransaction.Direction.OUTFLOW,
        created_by=actor,
        member=execution.member,
        exchange_rate_used=execution.exchange_rate,
        notes=execution.calculation_notes,
        transaction_reference=_withdrawal_ledger_reference(),
        request=request,
    )
    before_state = serialize_instance(ledger_transaction)
    ledger_transaction.status = LedgerTransaction.Status.POSTED
    ledger_transaction.approved_by = actor
    ledger_transaction.posted_date = timezone.localdate()
    ledger_transaction.posted_at = timezone.now()
    ledger_transaction.save()
    write_audit_log("ledger transaction posted", ledger_transaction, actor=actor, before_state=before_state, request=request)
    return ledger_transaction


@transaction.atomic
def execute_withdrawal_redemption(execution, actor, reason, request=None):
    if not can_execute_withdrawal_execution(actor):
        raise PermissionDenied("You do not have permission to execute withdrawal redemptions.")
    if not (reason or "").strip():
        raise ValidationError("A reason is required to execute withdrawal redemption.")
    execution = WithdrawalExecution.objects.select_for_update().select_related("withdrawal_request", "fund__base_currency", "member__user").get(pk=execution.pk)
    policy = get_withdrawal_policy(execution.fund)
    if policy.require_founder_admin_execution_approval and execution.status != WithdrawalExecution.Status.APPROVED_FOR_EXECUTION:
        raise ValidationError("Withdrawal execution requires Founder Admin approval before execution.")
    if not policy.require_founder_admin_execution_approval and execution.status not in {
        WithdrawalExecution.Status.PENDING_FINAL_REVIEW,
        WithdrawalExecution.Status.APPROVED_FOR_EXECUTION,
    }:
        raise ValidationError("Withdrawal execution must be reviewed or approved before execution.")
    validate_withdrawal_execution_preconditions(execution, actor=actor, raise_exception=True)
    if execution.linked_ledger_transaction_id:
        raise ValidationError("This withdrawal execution already has a linked ledger transaction.")
    from .integrity import ensure_integrity_allows_workflow

    ensure_integrity_allows_workflow(execution.fund, "withdrawal_execution", actor)

    account, _ = ensure_member_account(execution.member, execution.fund, actor=actor, request=request)
    before_account = serialize_instance(account)
    ledger_transaction = _post_withdrawal_execution_ledger(execution, actor, request=request)
    UnitTransaction.objects.create(
        member=execution.member,
        fund=execution.fund,
        ledger_transaction=ledger_transaction,
        transaction_type=UnitTransaction.TransactionType.UNITS_REDEEMED,
        unit_price=execution.unit_price,
        units=quantize_units(-execution.units_to_redeem),
        value_base=quantize_money(-execution.gross_redemption_amount),
        valuation_date=timezone.localdate(),
    )
    write_audit_log("unit transaction created", ledger_transaction.unit_transactions.first(), actor=actor, reason=execution.execution_reference, request=request)

    total_units_after = quantize_units(calculate_total_units(execution.fund) - execution.units_to_redeem)
    unit_price_after = calculate_unit_price_with_total_units(execution.fund, total_units_after)
    account.total_units = quantize_units(account.total_units - execution.units_to_redeem)
    account.current_value_base = quantize_money(account.total_units * unit_price_after)
    if account.total_units == Decimal("0.000000") and execution.execution_type == WithdrawalExecution.ExecutionType.FULL_EXIT:
        account.status = MemberAccount.Status.WITHDRAWN
        account.withdrawn_at = timezone.localdate()
        account.save(update_fields=["total_units", "current_value_base", "status", "withdrawn_at", "updated_at"])
    else:
        account.save(update_fields=["total_units", "current_value_base", "updated_at"])
    write_audit_log("member account updated", account, actor=actor, before_state=before_account, reason=execution.execution_reference, request=request)

    execution.linked_ledger_transaction = ledger_transaction
    execution._allow_execution_update = True
    execution.save(update_fields=["linked_ledger_transaction", "updated_at"])
    execution = _set_execution_status(
        execution,
        actor=actor,
        new_status=WithdrawalExecution.Status.EXECUTED,
        decision_type=WithdrawalExecutionDecision.DecisionType.EXECUTED,
        reason=reason,
        update_fields=["linked_ledger_transaction"],
        request=request,
    )
    _safe_notification(
        "payment_evidence_required",
        execution,
        actor,
        queue_created_notification,
        event_type="payment_evidence_required",
        recipient_user=execution.member.user,
        context={
            "execution_reference": execution.execution_reference,
            "execution_url": notification_app_url(f"/my/withdrawal-executions/{execution.pk}/"),
        },
        related_object=execution,
        actor=actor,
        priority=NotificationMessage.Priority.HIGH,
    )
    return execution


@transaction.atomic
def upload_withdrawal_payment_evidence(
    execution,
    actor,
    *,
    evidence_type,
    amount,
    currency,
    payment_date,
    bank_reference="",
    payee_name="",
    payee_account_reference="",
    file=None,
    notes="",
    request=None,
):
    if not can_upload_withdrawal_payment_evidence(actor):
        raise PermissionDenied("You do not have permission to upload withdrawal payment evidence.")
    execution = WithdrawalExecution.objects.select_for_update().get(pk=execution.pk)
    if execution.status not in {WithdrawalExecution.Status.EXECUTED, WithdrawalExecution.Status.PAYMENT_RECORDED}:
        raise ValidationError("Payment evidence can only be uploaded after execution.")
    evidence = WithdrawalPaymentEvidence.objects.create(
        execution=execution,
        evidence_type=evidence_type,
        file=file,
        file_hash=_hash_uploaded_file(file),
        amount=quantize_money(amount),
        currency=currency,
        payment_date=payment_date,
        bank_reference=bank_reference or "",
        payee_name=payee_name or "",
        payee_account_reference=payee_account_reference or "",
        uploaded_by=actor,
        notes=notes or "",
    )
    _execution_decision(
        execution,
        WithdrawalExecutionDecision.DecisionType.PAYMENT_EVIDENCE_UPLOADED,
        actor,
        execution.status,
        WithdrawalExecution.Status.PAYMENT_RECORDED,
        notes=f"Evidence {evidence.get_evidence_type_display()} uploaded.",
    )
    write_audit_log("withdrawal payment evidence uploaded", evidence, actor=actor, request=request)
    if execution.status == WithdrawalExecution.Status.EXECUTED:
        _set_execution_status(
            execution,
            actor=actor,
            new_status=WithdrawalExecution.Status.PAYMENT_RECORDED,
            decision_type=WithdrawalExecutionDecision.DecisionType.PAYMENT_EVIDENCE_UPLOADED,
            notes="Payment evidence recorded.",
            request=request,
        )
    return evidence


@transaction.atomic
def verify_withdrawal_payment_evidence(evidence, actor, notes="", request=None):
    if not can_verify_withdrawal_payment_evidence(actor):
        raise PermissionDenied("You do not have permission to verify withdrawal payment evidence.")
    evidence = WithdrawalPaymentEvidence.objects.select_for_update().select_related("execution").get(pk=evidence.pk)
    if evidence.verification_status != WithdrawalPaymentEvidence.VerificationStatus.PENDING:
        raise ValidationError("Only pending evidence can be verified.")
    if evidence.amount != evidence.execution.net_payout_amount:
        raise ValidationError("Payment evidence amount must match the execution net payout amount.")
    before_state = serialize_instance(evidence)
    evidence.verification_status = WithdrawalPaymentEvidence.VerificationStatus.VERIFIED
    evidence.verified_by = actor
    evidence.verified_at = timezone.now()
    evidence.notes = notes or evidence.notes
    evidence._allow_evidence_update = True
    evidence.save(update_fields=["verification_status", "verified_by", "verified_at", "notes"])
    _execution_decision(
        evidence.execution,
        WithdrawalExecutionDecision.DecisionType.PAYMENT_EVIDENCE_VERIFIED,
        actor,
        evidence.execution.status,
        evidence.execution.status,
        notes=notes,
    )
    write_audit_log("withdrawal payment evidence verified", evidence, actor=actor, before_state=before_state, request=request)
    return evidence


@transaction.atomic
def reject_withdrawal_payment_evidence(evidence, actor, reason, request=None):
    if not can_verify_withdrawal_payment_evidence(actor):
        raise PermissionDenied("You do not have permission to reject withdrawal payment evidence.")
    if not (reason or "").strip():
        raise ValidationError("A rejection reason is required.")
    evidence = WithdrawalPaymentEvidence.objects.select_for_update().select_related("execution").get(pk=evidence.pk)
    if evidence.verification_status != WithdrawalPaymentEvidence.VerificationStatus.PENDING:
        raise ValidationError("Only pending evidence can be rejected.")
    before_state = serialize_instance(evidence)
    evidence.verification_status = WithdrawalPaymentEvidence.VerificationStatus.REJECTED
    evidence.verified_by = actor
    evidence.verified_at = timezone.now()
    evidence.rejection_reason = reason
    evidence._allow_evidence_update = True
    evidence.save(update_fields=["verification_status", "verified_by", "verified_at", "rejection_reason"])
    _execution_decision(
        evidence.execution,
        WithdrawalExecutionDecision.DecisionType.NOTE_ADDED,
        actor,
        evidence.execution.status,
        evidence.execution.status,
        reason=reason,
        notes="Payment evidence rejected.",
    )
    write_audit_log("withdrawal payment evidence rejected", evidence, actor=actor, before_state=before_state, reason=reason, request=request)
    return evidence


@transaction.atomic
def complete_withdrawal_execution(execution, actor, reason, request=None):
    if not can_execute_withdrawal_execution(actor):
        raise PermissionDenied("You do not have permission to complete withdrawal executions.")
    if not (reason or "").strip():
        raise ValidationError("A reason is required to complete withdrawal execution.")
    execution = WithdrawalExecution.objects.select_for_update().select_related("withdrawal_request").get(pk=execution.pk)
    if execution.status not in {WithdrawalExecution.Status.EXECUTED, WithdrawalExecution.Status.PAYMENT_RECORDED}:
        raise ValidationError("Only executed withdrawal executions can be completed.")
    policy = get_withdrawal_policy(execution.fund)
    if policy.require_payment_evidence_before_completion and not execution.payment_evidence.filter(
        verification_status=WithdrawalPaymentEvidence.VerificationStatus.VERIFIED
    ).exists():
        raise ValidationError("Verified payment evidence is required before completion.")
    from .integrity import ensure_integrity_allows_workflow

    ensure_integrity_allows_workflow(execution.fund, "withdrawal_execution", actor)
    execution = _set_execution_status(
        execution,
        actor=actor,
        new_status=WithdrawalExecution.Status.COMPLETED,
        decision_type=WithdrawalExecutionDecision.DecisionType.COMPLETED,
        reason=reason,
        request=request,
    )
    withdrawal_request = execution.withdrawal_request
    if withdrawal_request.status != WithdrawalRequest.Status.PAID_PLACEHOLDER:
        before_request = serialize_instance(withdrawal_request)
        previous_status = withdrawal_request.status
        withdrawal_request.status = WithdrawalRequest.Status.PAID_PLACEHOLDER
        withdrawal_request.save(update_fields=["status", "updated_at"])
        _withdrawal_decision(
            withdrawal_request,
            WithdrawalDecision.DecisionType.NOTE_ADDED,
            actor,
            previous_status,
            withdrawal_request.status,
            reason=reason,
            notes=f"Completed by execution {execution.execution_reference}.",
        )
        write_audit_log("withdrawal request marked paid placeholder", withdrawal_request, actor=actor, before_state=before_request, reason=reason, request=request)
    return execution


@transaction.atomic
def cancel_withdrawal_execution(execution, actor, reason, request=None):
    if not can_approve_withdrawal_execution(actor):
        raise PermissionDenied("Only a Founder Admin can cancel withdrawal executions.")
    if not (reason or "").strip():
        raise ValidationError("A reason is required to cancel withdrawal execution.")
    execution = WithdrawalExecution.objects.select_for_update().get(pk=execution.pk)
    if execution.status not in {
        WithdrawalExecution.Status.DRAFT,
        WithdrawalExecution.Status.PENDING_FINAL_REVIEW,
        WithdrawalExecution.Status.APPROVED_FOR_EXECUTION,
    }:
        raise ValidationError("Executed withdrawal executions cannot be cancelled; use reversal.")
    return _set_execution_status(
        execution,
        actor=actor,
        new_status=WithdrawalExecution.Status.CANCELLED,
        decision_type=WithdrawalExecutionDecision.DecisionType.CANCELLED,
        reason=reason,
        request=request,
    )


@transaction.atomic
def reverse_withdrawal_execution(execution, actor, reason, linked_governance_decision=None, request=None):
    if not can_reverse_withdrawal_execution(actor):
        raise PermissionDenied("Only a Founder Admin can reverse withdrawal executions.")
    if not (reason or "").strip():
        raise ValidationError("A reason is required to reverse withdrawal execution.")
    execution = WithdrawalExecution.objects.select_for_update().select_related("fund", "member").get(pk=execution.pk)
    if execution.status not in {
        WithdrawalExecution.Status.EXECUTED,
        WithdrawalExecution.Status.PAYMENT_RECORDED,
        WithdrawalExecution.Status.COMPLETED,
    }:
        raise ValidationError("Only executed, payment-recorded, or completed withdrawal executions can be reversed.")
    policy = get_withdrawal_policy(execution.fund)
    if policy.require_governance_decision_for_reversal and not _is_approved_governance_decision(linked_governance_decision or execution.linked_governance_decision):
        raise ValidationError("Reversal requires an approved governance decision.")
    if not execution.linked_ledger_transaction_id:
        raise ValidationError("Cannot reverse an execution without a linked ledger transaction.")

    _execution_decision(
        execution,
        WithdrawalExecutionDecision.DecisionType.REVERSAL_REQUESTED,
        actor,
        execution.status,
        execution.status,
        reason=reason,
        linked_governance_decision=linked_governance_decision,
    )
    reversal = reverse_transaction(execution.linked_ledger_transaction, reversed_by=actor, reason=reason, request=request)
    execution.linked_ledger_transaction = LedgerTransaction.objects.get(pk=execution.linked_ledger_transaction_id)
    original_units = abs(
        execution.linked_ledger_transaction.unit_transactions.aggregate(total=Sum("units")).get("total")
        or Decimal("0.000000")
    )
    if original_units:
        account, _ = ensure_member_account(execution.member, execution.fund, actor=actor, request=request)
        before_account = serialize_instance(account)
        UnitTransaction.objects.create(
            member=execution.member,
            fund=execution.fund,
            ledger_transaction=reversal,
            transaction_type=UnitTransaction.TransactionType.UNITS_ADJUSTED,
            unit_price=execution.unit_price,
            units=quantize_units(original_units),
            value_base=execution.gross_redemption_amount,
            valuation_date=timezone.localdate(),
        )
        write_audit_log("unit transaction created", reversal.unit_transactions.first(), actor=actor, reason=reason, request=request)
        total_units_after = quantize_units(calculate_total_units(execution.fund) + original_units)
        unit_price_after = calculate_unit_price_with_total_units(execution.fund, total_units_after)
        account.total_units = quantize_units(account.total_units + original_units)
        account.current_value_base = quantize_money(account.total_units * unit_price_after)
        if account.status == MemberAccount.Status.WITHDRAWN:
            account.status = MemberAccount.Status.ACTIVE
            account.withdrawn_at = None
            account.save(update_fields=["total_units", "current_value_base", "status", "withdrawn_at", "updated_at"])
        else:
            account.save(update_fields=["total_units", "current_value_base", "updated_at"])
        write_audit_log("member account updated", account, actor=actor, before_state=before_account, reason=reason, request=request)

    execution.linked_reversal_transaction = reversal
    execution._allow_execution_update = True
    execution.save(update_fields=["linked_reversal_transaction", "updated_at"])
    return _set_execution_status(
        execution,
        actor=actor,
        new_status=WithdrawalExecution.Status.REVERSED,
        decision_type=WithdrawalExecutionDecision.DecisionType.REVERSED,
        reason=reason,
        linked_governance_decision=linked_governance_decision,
        update_fields=["linked_reversal_transaction"],
        request=request,
    )


def protected_withdrawal_evidence_download(evidence, user):
    execution = evidence.execution
    if can_view_all_withdrawal_executions(user):
        return evidence.file
    profile = getattr(user, "profile", None)
    if profile and execution.member_id == profile.id and execution.status in {
        WithdrawalExecution.Status.PAYMENT_RECORDED,
        WithdrawalExecution.Status.COMPLETED,
        WithdrawalExecution.Status.REVERSED,
    }:
        return evidence.file
    raise PermissionDenied("You do not have permission to download this withdrawal payment evidence.")


def withdrawal_execution_register(fund, report="register"):
    executions = WithdrawalExecution.objects.filter(fund=fund).select_related(
        "withdrawal_request",
        "member__user",
        "fund__base_currency",
        "monthly_valuation",
        "linked_ledger_transaction",
        "linked_reversal_transaction",
    )
    if report == "pending":
        executions = executions.filter(
            status__in=[
                WithdrawalExecution.Status.DRAFT,
                WithdrawalExecution.Status.PENDING_FINAL_REVIEW,
                WithdrawalExecution.Status.APPROVED_FOR_EXECUTION,
                WithdrawalExecution.Status.EXECUTED,
                WithdrawalExecution.Status.PAYMENT_RECORDED,
            ]
        )
    elif report == "completed":
        executions = executions.filter(status=WithdrawalExecution.Status.COMPLETED)
    elif report == "reversed":
        executions = executions.filter(status=WithdrawalExecution.Status.REVERSED)
    elif report == "manual_basis":
        executions = executions.filter(valuation_basis=WithdrawalExecution.ValuationBasis.GOVERNANCE_APPROVED_MANUAL)
    return executions


def reconcile_withdrawal_executions():
    issues = []
    for execution in WithdrawalExecution.objects.select_related("fund", "member", "linked_ledger_transaction", "linked_reversal_transaction"):
        if execution.status in {
            WithdrawalExecution.Status.EXECUTED,
            WithdrawalExecution.Status.PAYMENT_RECORDED,
            WithdrawalExecution.Status.COMPLETED,
            WithdrawalExecution.Status.REVERSED,
        } and not execution.linked_ledger_transaction_id:
            issues.append((execution.execution_reference, "Executed status without linked ledger transaction."))
        if execution.linked_ledger_transaction_id and not execution.linked_ledger_transaction.unit_transactions.exists():
            issues.append((execution.execution_reference, "Linked ledger transaction has no unit transaction."))
        if execution.status == WithdrawalExecution.Status.COMPLETED and not execution.payment_evidence.filter(
            verification_status=WithdrawalPaymentEvidence.VerificationStatus.VERIFIED
        ).exists():
            issues.append((execution.execution_reference, "Completed execution has no verified payment evidence."))
        if execution.status == WithdrawalExecution.Status.REVERSED and not execution.linked_reversal_transaction_id:
            issues.append((execution.execution_reference, "Reversed execution has no linked reversal transaction."))
        if execution.units_after < Decimal("0.000000"):
            issues.append((execution.execution_reference, "Execution records negative units after redemption."))
    return issues


def _distribution_reference(prefix="FPF-DIST"):
    return make_transaction_reference(prefix)


def _distribution_decision(
    declaration,
    decision_type,
    actor=None,
    previous_status="",
    new_status="",
    reason="",
    notes="",
    entitlement=None,
    payment_evidence=None,
    linked_governance_decision=None,
):
    return DistributionDecision.objects.create(
        distribution_declaration=declaration,
        entitlement=entitlement,
        payment_evidence=payment_evidence,
        decision_type=decision_type,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        previous_status=previous_status or "",
        new_status=new_status or declaration.status,
        reason=reason or "",
        notes=notes or "",
        linked_governance_decision=linked_governance_decision,
    )


def _safe_distribution_notification(event_type, related_object, actor, recipient_user=None, context=None, priority=None):
    def _queue():
        return queue_created_notification(
            event_type=event_type,
            recipient_user=recipient_user,
            context=context or {},
            related_object=related_object,
            actor=actor,
            priority=priority or NotificationMessage.Priority.NORMAL,
        )

    return _safe_notification(event_type, related_object, actor, _queue)


def get_distribution_policy(fund):
    from .pilot_read_only import read_default_or_create
    policy, created = read_default_or_create(DistributionPolicySetting, fund=fund)
    if created:
        write_audit_log("distribution policy created", policy)
    return policy


@transaction.atomic
def update_distribution_policy(policy, actor, request=None, **updates):
    if not can_edit_distribution_policy(actor):
        raise PermissionDenied("Only a Founder Admin can edit distribution policy settings.")
    before_state = serialize_instance(policy)
    for field_name, value in updates.items():
        if hasattr(policy, field_name):
            setattr(policy, field_name, value)
    policy.updated_by = actor
    policy.save()
    write_audit_log("distribution policy updated", policy, actor=actor, before_state=before_state, request=request)
    return policy


def _latest_distribution_valuation(fund):
    return MonthlyValuation.objects.filter(
        fund=fund,
        close_status=MonthlyValuation.CloseStatus.CLOSED,
    ).order_by("-year", "-month").first()


@transaction.atomic
def create_distribution_declaration(fund, actor, data, request=None):
    if not can_create_distribution_declarations(actor):
        raise PermissionDenied("You do not have permission to create distribution declarations.")
    policy = get_distribution_policy(fund)
    payload = dict(data or {})
    monthly_valuation = payload.get("monthly_valuation")
    if monthly_valuation is None and policy.require_closed_monthly_valuation:
        monthly_valuation = _latest_distribution_valuation(fund)
    declaration = DistributionDeclaration.objects.create(
        declaration_reference=payload.get("declaration_reference") or _distribution_reference(),
        fund=fund,
        title=payload.get("title") or "Member distribution",
        distribution_type=payload.get("distribution_type") or DistributionDeclaration.DistributionType.MEMBER_DISTRIBUTION,
        source_basis=payload.get("source_basis") or DistributionDeclaration.SourceBasis.CLOSED_MONTHLY_VALUATION,
        monthly_valuation=monthly_valuation,
        eligibility_date=payload.get("eligibility_date") or (monthly_valuation.period_end if monthly_valuation else timezone.localdate()),
        declaration_date=payload.get("declaration_date") or timezone.localdate(),
        total_distribution_amount=quantize_money(payload.get("total_distribution_amount") or Decimal("0.00")),
        currency=payload.get("currency") or fund.base_currency,
        entitlement_basis=payload.get("entitlement_basis") or policy.entitlement_basis,
        per_member_fixed_amount=payload.get("per_member_fixed_amount") or None,
        calculation_notes=payload.get("calculation_notes") or "",
        tax_note=payload.get("tax_note") or policy.default_tax_note,
        linked_governance_decision=payload.get("linked_governance_decision"),
        created_by=actor,
        notes=payload.get("notes") or "",
    )
    _distribution_decision(declaration, DistributionDecision.DecisionType.CREATED, actor=actor)
    write_audit_log("distribution declaration created", declaration, actor=actor, request=request)
    return declaration


def _change_distribution_status(
    declaration,
    *,
    actor,
    new_status,
    decision_type,
    reason="",
    notes="",
    request=None,
    linked_governance_decision=None,
    required_reason=False,
):
    if required_reason and not (reason or "").strip():
        raise ValidationError("A reason is required for this distribution action.")
    before_state = serialize_instance(declaration)
    previous_status = declaration.status
    now = timezone.now()
    declaration.status = new_status
    update_fields = ["status", "updated_at"]
    if new_status == DistributionDeclaration.Status.UNDER_REVIEW:
        declaration.reviewed_by = actor
        declaration.reviewed_at = now
        update_fields.extend(["reviewed_by", "reviewed_at"])
    elif new_status == DistributionDeclaration.Status.APPROVED:
        declaration.approved_by = actor
        declaration.approved_at = now
        if linked_governance_decision is not None:
            declaration.linked_governance_decision = linked_governance_decision
            update_fields.append("linked_governance_decision")
        update_fields.extend(["approved_by", "approved_at"])
    elif new_status == DistributionDeclaration.Status.COMPLETED:
        declaration.completed_by = actor
        declaration.completed_at = now
        update_fields.extend(["completed_by", "completed_at"])
    elif new_status == DistributionDeclaration.Status.CANCELLED:
        declaration.cancelled_by = actor
        declaration.cancelled_at = now
        declaration.cancellation_reason = reason
        update_fields.extend(["cancelled_by", "cancelled_at", "cancellation_reason"])
    elif new_status == DistributionDeclaration.Status.REVERSED:
        declaration.reversed_by = actor
        declaration.reversed_at = now
        declaration.reversal_reason = reason
        if linked_governance_decision is not None:
            declaration.linked_governance_decision = linked_governance_decision
            update_fields.append("linked_governance_decision")
        update_fields.extend(["reversed_by", "reversed_at", "reversal_reason"])
    declaration._allow_distribution_update = True
    declaration.save(update_fields=update_fields)
    _distribution_decision(
        declaration,
        decision_type,
        actor=actor,
        previous_status=previous_status,
        new_status=new_status,
        reason=reason,
        notes=notes,
        linked_governance_decision=linked_governance_decision,
    )
    write_audit_log(
        f"distribution declaration {str(decision_type).replace('_', ' ')}",
        declaration,
        actor=actor,
        before_state=before_state,
        reason=reason,
        request=request,
    )
    return declaration


@transaction.atomic
def submit_distribution_declaration(declaration, actor, request=None):
    declaration = DistributionDeclaration.objects.select_for_update().get(pk=declaration.pk)
    if not can_create_distribution_declarations(actor):
        raise PermissionDenied("You do not have permission to submit distribution declarations.")
    policy = get_distribution_policy(declaration.fund)
    if not policy.allow_distributions:
        raise ValidationError("Member distributions are disabled by policy.")
    if declaration.status != DistributionDeclaration.Status.DRAFT:
        raise ValidationError("Only draft distribution declarations can be submitted.")
    return _change_distribution_status(
        declaration,
        actor=actor,
        new_status=DistributionDeclaration.Status.SUBMITTED,
        decision_type=DistributionDecision.DecisionType.SUBMITTED,
        request=request,
    )


@transaction.atomic
def review_distribution_declaration(declaration, actor, notes=None, request=None):
    declaration = DistributionDeclaration.objects.select_for_update().get(pk=declaration.pk)
    if not can_review_distributions(actor):
        raise PermissionDenied("You do not have permission to review distribution declarations.")
    if declaration.status != DistributionDeclaration.Status.SUBMITTED:
        raise ValidationError("Only submitted distribution declarations can move under review.")
    return _change_distribution_status(
        declaration,
        actor=actor,
        new_status=DistributionDeclaration.Status.UNDER_REVIEW,
        decision_type=DistributionDecision.DecisionType.REVIEWED,
        notes=notes or "",
        request=request,
    )


def validate_distribution_preconditions(declaration, actor=None):
    policy = get_distribution_policy(declaration.fund)
    failures = []
    warnings = []
    if not policy.allow_distributions:
        failures.append("Member distributions are disabled by policy.")
    if policy.require_governance_decision and not declaration.linked_governance_decision_id:
        failures.append("A governance decision must be linked before approval/posting.")
    if policy.require_closed_monthly_valuation:
        if declaration.monthly_valuation_id is None:
            failures.append("A closed monthly valuation is required.")
        elif declaration.monthly_valuation.close_status != MonthlyValuation.CloseStatus.CLOSED:
            failures.append("The linked monthly valuation must be closed.")
    if declaration.source_basis == DistributionDeclaration.SourceBasis.LOAN_INTEREST_INCOME and not policy.allow_distribution_from_loan_interest:
        failures.append("Loan-interest distributions are disabled by policy.")
    if declaration.source_basis == DistributionDeclaration.SourceBasis.INVESTMENT_INCOME and not policy.allow_distribution_from_investment_income:
        failures.append("Investment-income distributions are disabled by policy.")
    if declaration.source_basis == DistributionDeclaration.SourceBasis.GENERAL_SURPLUS and not policy.allow_distribution_from_general_surplus:
        failures.append("General-surplus distributions are disabled by policy.")
    if policy.require_backup_before_posting and not _loan_has_recent_backup(declaration.fund):
        failures.append("A recent completed or verified backup is required before posting.")
    if not policy.allow_distribution_when_investment_risk_critical:
        critical_investment = InvestmentRiskCheck.objects.filter(
            fund=declaration.fund,
            severity=InvestmentRiskCheck.Severity.CRITICAL,
            status__in=[InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED],
        ).exists()
        if critical_investment:
            failures.append("Critical investment risk is open and policy blocks distribution.")
    if not policy.allow_distribution_when_loan_arrears_critical:
        critical_arrears = LoanArrearsRecord.objects.filter(
            fund=declaration.fund,
            severity=LoanArrearsRecord.Severity.CRITICAL,
            status__in=[
                LoanArrearsRecord.Status.OPEN,
                LoanArrearsRecord.Status.PARTIALLY_RESOLVED,
                LoanArrearsRecord.Status.ACCEPTED_RISK,
            ],
        ).exists()
        if critical_arrears:
            failures.append("Critical loan arrears are open and policy blocks distribution.")
    if policy.require_published_statements_before_distribution and declaration.monthly_valuation_id:
        snapshot_count = declaration.monthly_valuation.member_snapshots.count()
        published_count = MemberMonthlyStatement.objects.filter(
            monthly_valuation=declaration.monthly_valuation,
            status=MemberMonthlyStatement.Status.PUBLISHED,
        ).count()
        if snapshot_count and published_count < snapshot_count:
            failures.append("All member statements for the valuation must be published before distribution.")
    if not policy.allow_distribution_if_member_has_overdue_contributions:
        overdue = ContributionSchedule.objects.filter(
            fund=declaration.fund,
            due_month__lt=timezone.localdate().replace(day=1),
            status__in=[
                ContributionSchedule.Status.PENDING,
                ContributionSchedule.Status.PARTIAL,
                ContributionSchedule.Status.MISSED,
            ],
        ).exists()
        if overdue:
            failures.append("Policy blocks distributions while members have overdue contributions.")
    if not policy.allow_distribution_if_member_has_active_loan_arrears:
        active_arrears = LoanArrearsRecord.objects.filter(
            fund=declaration.fund,
            status__in=[
                LoanArrearsRecord.Status.OPEN,
                LoanArrearsRecord.Status.PARTIALLY_RESOLVED,
                LoanArrearsRecord.Status.ACCEPTED_RISK,
            ],
        ).exists()
        if active_arrears:
            failures.append("Policy blocks distributions while members have active loan arrears.")
    current_nav = calculate_current_nav(declaration.fund)
    if declaration.total_distribution_amount > current_nav:
        warnings.append("Distribution amount exceeds current posted NAV/cash estimate.")
    if declaration.total_distribution_amount == Decimal("0.00"):
        warnings.append("Distribution amount is zero.")
    return {"failures": failures, "warnings": warnings, "can_continue": not failures}


@transaction.atomic
def approve_distribution_declaration(declaration, actor, reason=None, governance_decision=None, request=None):
    if not can_approve_distributions(actor):
        raise PermissionDenied("Only a Founder Admin can approve distribution declarations.")
    declaration = (
        DistributionDeclaration.objects.select_for_update(of=("self",))
        .select_related("fund", "monthly_valuation")
        .get(pk=declaration.pk)
    )
    policy = get_distribution_policy(declaration.fund)
    if policy.require_founder_admin_approval and not is_founder_admin(actor):
        raise PermissionDenied("Founder Admin approval is required.")
    if declaration.status not in {DistributionDeclaration.Status.SUBMITTED, DistributionDeclaration.Status.UNDER_REVIEW}:
        raise ValidationError("Only submitted or under-review declarations can be approved.")
    if governance_decision is not None:
        declaration.linked_governance_decision = governance_decision
        declaration._allow_distribution_update = True
        declaration.save(update_fields=["linked_governance_decision", "updated_at"])
    checks = validate_distribution_preconditions(declaration, actor=actor)
    if checks["failures"]:
        raise ValidationError(" ".join(checks["failures"]))
    declaration = _change_distribution_status(
        declaration,
        actor=actor,
        new_status=DistributionDeclaration.Status.APPROVED,
        decision_type=DistributionDecision.DecisionType.APPROVED,
        reason=reason or "",
        linked_governance_decision=governance_decision,
        request=request,
    )
    if declaration.created_by_id:
        _safe_distribution_notification(
            "distribution_declaration_approved",
            declaration,
            actor,
            recipient_user=declaration.created_by,
            context={
                "declaration_reference": declaration.declaration_reference,
                "status": declaration.get_status_display(),
                "distribution_url": notification_app_url(f"/distributions/declarations/{declaration.pk}/"),
            },
        )
    return declaration


def _distribution_entitlement_reference(declaration, member):
    member_ref = member.membership_number or f"M{member.pk}"
    return f"{declaration.declaration_reference}-{member_ref}"


def _eligible_distribution_accounts(fund):
    return (
        MemberAccount.objects.filter(
            fund=fund,
            status=MemberAccount.Status.ACTIVE,
            member__status=MemberProfile.Status.ACTIVE,
        )
        .select_related("member__user", "member__role")
        .order_by("member__membership_number", "member__user__email")
    )


def _entitlement_amounts(total_amount, weights):
    total_amount = quantize_money(total_amount)
    total_weight = sum((weight for _, weight in weights), Decimal("0.000000"))
    if total_weight <= Decimal("0.000000"):
        return []
    rows = []
    remaining = total_amount
    for index, (member, weight) in enumerate(weights):
        if index == len(weights) - 1:
            amount = remaining
        else:
            amount = quantize_money(total_amount * weight / total_weight)
            remaining = quantize_money(remaining - amount)
        percent = Decimal("0.000000") if total_weight == Decimal("0.000000") else (weight / total_weight).quantize(UNIT_QUANT, rounding=ROUND_HALF_UP)
        rows.append((member, percent, amount))
    return rows


@transaction.atomic
def calculate_distribution_entitlements(declaration, actor=None, request=None):
    if actor is not None and not can_calculate_distribution_entitlements(actor):
        raise PermissionDenied("You do not have permission to calculate distribution entitlements.")
    declaration = (
        DistributionDeclaration.objects.select_for_update(of=("self",))
        .select_related("fund__base_currency", "currency", "monthly_valuation")
        .get(pk=declaration.pk)
    )
    if declaration.status in {
        DistributionDeclaration.Status.POSTED,
        DistributionDeclaration.Status.PAYMENT_IN_PROGRESS,
        DistributionDeclaration.Status.COMPLETED,
        DistributionDeclaration.Status.REVERSED,
        DistributionDeclaration.Status.CANCELLED,
    }:
        raise ValidationError("Posted, completed, reversed, or cancelled declarations cannot be recalculated.")
    warnings = []
    if declaration.entitlement_basis == DistributionPolicySetting.EntitlementBasis.MANUAL:
        warnings.append("Manual entitlement basis requires explicit entitlement adjustments before posting.")
        entitlements = list(declaration.entitlements.all())
    else:
        existing_unposted = declaration.entitlements.exclude(
            status__in=[
                DistributionEntitlement.Status.POSTED,
                DistributionEntitlement.Status.PAID,
                DistributionEntitlement.Status.REVERSED,
            ]
        )
        if DistributionDecision.objects.filter(entitlement__in=existing_unposted).exists():
            for entitlement in existing_unposted:
                entitlement.status = DistributionEntitlement.Status.CANCELLED
                entitlement.payment_status = DistributionEntitlement.PaymentStatus.NOT_REQUIRED
                entitlement._allow_entitlement_update = True
                entitlement.save(update_fields=["status", "payment_status", "updated_at"])
        else:
            existing_unposted.delete()
        accounts = list(_eligible_distribution_accounts(declaration.fund))
        snapshots = {}
        if declaration.monthly_valuation_id:
            snapshots = {
                snapshot.member_id: snapshot
                for snapshot in declaration.monthly_valuation.member_snapshots.select_related("member__user")
            }
        weights = []
        values = {}
        if declaration.entitlement_basis == DistributionPolicySetting.EntitlementBasis.UNITS_HELD:
            if not declaration.monthly_valuation_id:
                raise ValidationError("Units-held calculation requires a closed monthly valuation.")
            for account in accounts:
                snapshot = snapshots.get(account.member_id)
                if snapshot is None:
                    warnings.append(f"No closed snapshot for {account.member.user.email}; member excluded.")
                    continue
                if snapshot.closing_units <= Decimal("0.000000"):
                    warnings.append(f"{account.member.user.email} has zero units; member excluded.")
                    continue
                weights.append((account.member, snapshot.closing_units))
                values[account.member_id] = snapshot
        elif declaration.entitlement_basis == DistributionPolicySetting.EntitlementBasis.MEMBER_VALUE:
            if not declaration.monthly_valuation_id:
                raise ValidationError("Member-value calculation requires a closed monthly valuation.")
            for account in accounts:
                snapshot = snapshots.get(account.member_id)
                if snapshot is None:
                    warnings.append(f"No closed snapshot for {account.member.user.email}; member excluded.")
                    continue
                if snapshot.closing_value <= Decimal("0.00"):
                    warnings.append(f"{account.member.user.email} has zero member value; member excluded.")
                    continue
                weights.append((account.member, snapshot.closing_value))
                values[account.member_id] = snapshot
        elif declaration.entitlement_basis == DistributionPolicySetting.EntitlementBasis.EQUAL_PER_MEMBER:
            for account in accounts:
                weights.append((account.member, Decimal("1.000000")))
                values[account.member_id] = snapshots.get(account.member_id)
        elif declaration.entitlement_basis == DistributionPolicySetting.EntitlementBasis.FIXED_AMOUNT_PER_MEMBER:
            if declaration.per_member_fixed_amount is None:
                raise ValidationError("Fixed amount per member is required.")
            for account in accounts:
                weights.append((account.member, Decimal("1.000000")))
                values[account.member_id] = snapshots.get(account.member_id)
        if not weights:
            raise ValidationError("No eligible members were available for entitlement calculation.")
        if declaration.entitlement_basis == DistributionPolicySetting.EntitlementBasis.FIXED_AMOUNT_PER_MEMBER:
            fixed_total = quantize_money(declaration.per_member_fixed_amount * len(weights))
            if fixed_total != declaration.total_distribution_amount:
                warnings.append("Fixed per-member entitlements do not match the declared total.")
            rows = [
                (member, Decimal("0.000000"), quantize_money(declaration.per_member_fixed_amount))
                for member, _weight in weights
            ]
        else:
            rows = _entitlement_amounts(declaration.total_distribution_amount, weights)
        entitlements = []
        for member, percent, amount in rows:
            snapshot = values.get(member.pk)
            entitlement_reference = _distribution_entitlement_reference(declaration, member)
            entitlement = declaration.entitlements.filter(member=member).first()
            if entitlement is None:
                entitlement = DistributionEntitlement(
                    entitlement_reference=entitlement_reference,
                    distribution_declaration=declaration,
                    member=member,
                )
            entitlement.user = member.user
            entitlement.status = DistributionEntitlement.Status.CALCULATED
            entitlement.eligibility_units = snapshot.closing_units if snapshot else Decimal("0.000000")
            entitlement.eligibility_member_value = snapshot.closing_value if snapshot else Decimal("0.00")
            entitlement.entitlement_percent = percent
            entitlement.gross_amount = amount
            entitlement.adjustment_amount = Decimal("0.00")
            entitlement.net_amount = amount
            entitlement.currency = declaration.currency
            entitlement.tax_note = declaration.tax_note
            entitlement.calculation_basis = declaration.get_entitlement_basis_display()
            entitlement.payment_status = DistributionEntitlement.PaymentStatus.PENDING
            entitlement.paid_amount = Decimal("0.00")
            entitlement.outstanding_amount = amount
            entitlement.linked_member_snapshot = snapshot
            entitlement.linked_payment_evidence = None
            entitlement.linked_ledger_transaction = None
            entitlement.linked_reversal_transaction = None
            entitlement._allow_entitlement_update = True
            entitlement.save()
            entitlements.append(entitlement)
    previous_status = declaration.status
    before_state = serialize_instance(declaration)
    declaration.status = DistributionDeclaration.Status.ENTITLEMENT_CALCULATED
    note = "Entitlements calculated."
    if warnings:
        note = f"{note} Warnings: {'; '.join(warnings)}"
    declaration.calculation_notes = "\n".join([declaration.calculation_notes, note]).strip()
    declaration._allow_distribution_update = True
    declaration.save(update_fields=["status", "calculation_notes", "updated_at"])
    _distribution_decision(
        declaration,
        DistributionDecision.DecisionType.ENTITLEMENT_CALCULATED,
        actor=actor,
        previous_status=previous_status,
        new_status=declaration.status,
        notes=note,
    )
    write_audit_log("distribution entitlements calculated", declaration, actor=actor, before_state=before_state, reason=note, request=request)
    for entitlement in entitlements:
        if entitlement.user_id:
            _safe_distribution_notification(
                "distribution_entitlement_calculated",
                entitlement,
                actor,
                recipient_user=entitlement.user,
                context={
                    "declaration_reference": declaration.declaration_reference,
                    "amount": f"{entitlement.currency.code} {entitlement.net_amount}",
                    "distribution_url": notification_app_url(f"/my/distributions/{entitlement.pk}/"),
                },
            )
    return {"entitlements": entitlements, "warnings": warnings}


def recalculate_draft_distribution_entitlements(declaration, actor=None, request=None):
    return calculate_distribution_entitlements(declaration, actor=actor, request=request)


@transaction.atomic
def adjust_distribution_entitlement(entitlement, actor, adjustment_amount, reason, request=None):
    if not can_calculate_distribution_entitlements(actor):
        raise PermissionDenied("You do not have permission to adjust distribution entitlements.")
    if not (reason or "").strip():
        raise ValidationError("A reason is required to adjust an entitlement.")
    entitlement = DistributionEntitlement.objects.select_for_update().select_related("distribution_declaration").get(pk=entitlement.pk)
    if entitlement.status in {DistributionEntitlement.Status.POSTED, DistributionEntitlement.Status.PAID, DistributionEntitlement.Status.REVERSED}:
        raise ValidationError("Posted or reversed entitlements cannot be adjusted.")
    before_state = serialize_instance(entitlement)
    adjustment_amount = quantize_money(adjustment_amount)
    net_amount = quantize_money(entitlement.gross_amount + adjustment_amount)
    if net_amount < Decimal("0.00"):
        raise ValidationError("Adjustment would make the entitlement negative.")
    entitlement.adjustment_amount = adjustment_amount
    entitlement.net_amount = net_amount
    entitlement.outstanding_amount = quantize_money(net_amount - entitlement.paid_amount)
    entitlement.status = DistributionEntitlement.Status.CALCULATED
    entitlement._allow_entitlement_update = True
    entitlement.save(update_fields=["adjustment_amount", "net_amount", "outstanding_amount", "status", "updated_at"])
    _distribution_decision(
        entitlement.distribution_declaration,
        DistributionDecision.DecisionType.ENTITLEMENT_ADJUSTED,
        actor=actor,
        previous_status=before_state.get("status", ""),
        new_status=entitlement.status,
        reason=reason,
        entitlement=entitlement,
    )
    write_audit_log("distribution entitlement adjusted", entitlement, actor=actor, before_state=before_state, reason=reason, request=request)
    return entitlement


def _distribution_total_net(declaration):
    return quantize_money(declaration.entitlements.aggregate(total=Sum("net_amount")).get("total") or Decimal("0.00"))


@transaction.atomic
def post_distribution_declaration(declaration, actor, reason=None, request=None):
    if not can_post_distribution_declarations(actor):
        raise PermissionDenied("Only a Founder Admin can post distribution declarations.")
    declaration = DistributionDeclaration.objects.select_for_update().select_related("fund__base_currency", "currency").get(pk=declaration.pk)
    if declaration.status != DistributionDeclaration.Status.ENTITLEMENT_CALCULATED:
        raise ValidationError("Entitlements must be calculated before posting.")
    checks = validate_distribution_preconditions(declaration, actor=actor)
    if checks["failures"]:
        raise ValidationError(" ".join(checks["failures"]))
    if declaration.linked_ledger_transaction_id:
        raise ValidationError("This distribution declaration is already linked to a ledger transaction.")
    from .integrity import ensure_integrity_allows_workflow

    ensure_integrity_allows_workflow(declaration.fund, "distribution_posting", actor)
    total_net = _distribution_total_net(declaration)
    if total_net <= Decimal("0.00"):
        raise ValidationError("Distribution posting requires a positive entitlement total.")
    if total_net != declaration.total_distribution_amount:
        checks["warnings"].append("Entitlement net total differs from declared total; posting net entitlement total.")
    ledger = create_draft_transaction(
        fund=declaration.fund,
        transaction_type=LedgerTransaction.TransactionType.MEMBER_DISTRIBUTION,
        transaction_date=declaration.declaration_date,
        description=f"Member distribution {declaration.declaration_reference}",
        original_amount=total_net,
        original_currency=declaration.currency,
        base_amount=total_net,
        base_currency=declaration.fund.base_currency,
        direction=LedgerTransaction.Direction.OUTFLOW,
        created_by=actor,
        notes=reason or declaration.notes or "Member distribution posted through Milestone 20 workflow.",
        transaction_reference=_distribution_reference("FPF-DISTLED"),
        request=request,
    )
    ledger = post_transaction(ledger, approved_by=actor, request=request)
    before_state = serialize_instance(declaration)
    previous_status = declaration.status
    declaration.status = DistributionDeclaration.Status.POSTED
    declaration.posted_by = actor
    declaration.posted_at = timezone.now()
    declaration.linked_ledger_transaction = ledger
    declaration._allow_distribution_update = True
    declaration.save(update_fields=["status", "posted_by", "posted_at", "linked_ledger_transaction", "updated_at"])
    for entitlement in declaration.entitlements.all():
        entitlement.status = DistributionEntitlement.Status.PAYMENT_PENDING
        entitlement.payment_status = DistributionEntitlement.PaymentStatus.PENDING
        entitlement.linked_ledger_transaction = ledger
        entitlement._allow_entitlement_update = True
        entitlement.save(update_fields=["status", "payment_status", "linked_ledger_transaction", "updated_at"])
    _distribution_decision(
        declaration,
        DistributionDecision.DecisionType.POSTED,
        actor=actor,
        previous_status=previous_status,
        new_status=declaration.status,
        reason=reason or "",
        notes="; ".join(checks["warnings"]),
    )
    write_audit_log("distribution declaration posted", declaration, actor=actor, before_state=before_state, reason=reason, request=request)
    for entitlement in declaration.entitlements.select_related("user", "currency"):
        if entitlement.user_id:
            _safe_distribution_notification(
                "distribution_payment_evidence_required",
                entitlement,
                actor,
                recipient_user=entitlement.user,
                context={
                    "declaration_reference": declaration.declaration_reference,
                    "amount": f"{entitlement.currency.code} {entitlement.net_amount}",
                    "distribution_url": notification_app_url(f"/my/distributions/{entitlement.pk}/"),
                },
            )
    return declaration


def _file_sha256(file_obj):
    if not file_obj:
        return ""
    hasher = hashlib.sha256()
    position = None
    try:
        position = file_obj.tell()
    except Exception:
        position = None
    chunks = file_obj.chunks() if hasattr(file_obj, "chunks") else iter(lambda: file_obj.read(8192), b"")
    for chunk in chunks:
        if not chunk:
            break
        hasher.update(chunk)
    try:
        if position is not None:
            file_obj.seek(position)
        else:
            file_obj.seek(0)
    except Exception:
        pass
    return hasher.hexdigest()


@transaction.atomic
def upload_distribution_payment_evidence(declaration, actor, file=None, evidence_data=None, entitlement=None, request=None):
    if not can_upload_distribution_payment_evidence(actor):
        raise PermissionDenied("You do not have permission to upload distribution payment evidence.")
    declaration = DistributionDeclaration.objects.select_for_update().select_related("fund__base_currency", "currency").get(pk=declaration.pk)
    data = dict(evidence_data or {})
    entitlement = entitlement or data.pop("entitlement", None)
    if entitlement is not None and entitlement.distribution_declaration_id != declaration.pk:
        raise ValidationError("Payment evidence entitlement must belong to the declaration.")
    evidence_file = file or data.pop("file", None)
    evidence = DistributionPaymentEvidence.objects.create(
        evidence_reference=data.pop("evidence_reference", _distribution_reference("FPF-DISTEV")),
        distribution_declaration=declaration,
        entitlement=entitlement,
        member=data.pop("member", None) or (entitlement.member if entitlement is not None else None),
        evidence_type=data.pop("evidence_type", DistributionPaymentEvidence.EvidenceType.INTERNAL_PAYMENT_NOTE),
        file=evidence_file,
        file_hash=_file_sha256(evidence_file),
        amount=quantize_money(data.pop("amount", Decimal("0.00"))),
        currency=data.pop("currency", declaration.currency),
        payment_date=data.pop("payment_date", timezone.localdate()),
        bank_reference=data.pop("bank_reference", ""),
        payee_name=data.pop("payee_name", ""),
        payee_account_reference=data.pop("payee_account_reference", ""),
        uploaded_by=actor,
        notes=data.pop("notes", ""),
    )
    previous_status = declaration.status
    if declaration.status == DistributionDeclaration.Status.POSTED:
        declaration.status = DistributionDeclaration.Status.PAYMENT_IN_PROGRESS
        declaration._allow_distribution_update = True
        declaration.save(update_fields=["status", "updated_at"])
    _distribution_decision(
        declaration,
        DistributionDecision.DecisionType.PAYMENT_EVIDENCE_UPLOADED,
        actor=actor,
        previous_status=previous_status,
        new_status=declaration.status,
        payment_evidence=evidence,
    )
    write_audit_log("distribution payment evidence uploaded", evidence, actor=actor, request=request)
    return evidence


@transaction.atomic
def verify_distribution_payment_evidence(evidence, actor, reason=None, request=None):
    if not can_verify_distribution_payment_evidence(actor):
        raise PermissionDenied("You do not have permission to verify distribution payment evidence.")
    evidence = DistributionPaymentEvidence.objects.select_for_update().select_related("distribution_declaration").get(pk=evidence.pk)
    if evidence.verification_status != DistributionPaymentEvidence.VerificationStatus.PENDING:
        raise ValidationError("Only pending payment evidence can be verified.")
    before_state = serialize_instance(evidence)
    evidence.verification_status = DistributionPaymentEvidence.VerificationStatus.VERIFIED
    evidence.verified_by = actor
    evidence.verified_at = timezone.now()
    evidence._allow_evidence_update = True
    evidence.save(update_fields=["verification_status", "verified_by", "verified_at"])
    _distribution_decision(
        evidence.distribution_declaration,
        DistributionDecision.DecisionType.PAYMENT_EVIDENCE_VERIFIED,
        actor=actor,
        previous_status=DistributionPaymentEvidence.VerificationStatus.PENDING,
        new_status=evidence.verification_status,
        reason=reason or "",
        payment_evidence=evidence,
    )
    write_audit_log("distribution payment evidence verified", evidence, actor=actor, before_state=before_state, reason=reason, request=request)
    return evidence


@transaction.atomic
def reject_distribution_payment_evidence(evidence, actor, reason, request=None):
    if not can_verify_distribution_payment_evidence(actor):
        raise PermissionDenied("You do not have permission to reject distribution payment evidence.")
    if not (reason or "").strip():
        raise ValidationError("A rejection reason is required.")
    evidence = DistributionPaymentEvidence.objects.select_for_update().select_related("distribution_declaration").get(pk=evidence.pk)
    if evidence.verification_status != DistributionPaymentEvidence.VerificationStatus.PENDING:
        raise ValidationError("Only pending payment evidence can be rejected.")
    before_state = serialize_instance(evidence)
    evidence.verification_status = DistributionPaymentEvidence.VerificationStatus.REJECTED
    evidence.rejection_reason = reason
    evidence.verified_by = actor
    evidence.verified_at = timezone.now()
    evidence._allow_evidence_update = True
    evidence.save(update_fields=["verification_status", "rejection_reason", "verified_by", "verified_at"])
    _distribution_decision(
        evidence.distribution_declaration,
        DistributionDecision.DecisionType.PAYMENT_EVIDENCE_REJECTED,
        actor=actor,
        previous_status=DistributionPaymentEvidence.VerificationStatus.PENDING,
        new_status=evidence.verification_status,
        reason=reason,
        payment_evidence=evidence,
    )
    write_audit_log("distribution payment evidence rejected", evidence, actor=actor, before_state=before_state, reason=reason, request=request)
    return evidence


@transaction.atomic
def mark_distribution_entitlement_paid(entitlement, actor, amount=None, evidence=None, reason=None, request=None):
    if not can_upload_distribution_payment_evidence(actor):
        raise PermissionDenied("You do not have permission to mark distribution entitlements paid.")
    entitlement = (
        DistributionEntitlement.objects.select_for_update(of=("self",))
        .select_related("distribution_declaration", "currency", "user")
        .get(pk=entitlement.pk)
    )
    policy = get_distribution_policy(entitlement.distribution_declaration.fund)
    if entitlement.status not in {DistributionEntitlement.Status.PAYMENT_PENDING, DistributionEntitlement.Status.PARTIALLY_PAID, DistributionEntitlement.Status.POSTED}:
        raise ValidationError("Only payment-pending or partially-paid entitlements can be marked paid.")
    amount = quantize_money(amount if amount is not None else entitlement.outstanding_amount)
    if amount <= Decimal("0.00"):
        raise ValidationError("Paid amount must be positive.")
    if amount > entitlement.outstanding_amount:
        raise ValidationError("Paid amount cannot exceed the outstanding entitlement amount.")
    if amount < entitlement.outstanding_amount and not policy.allow_partial_member_payment:
        raise ValidationError("Partial member payments are disabled by distribution policy.")
    if evidence is not None:
        evidence = DistributionPaymentEvidence.objects.get(pk=evidence.pk)
        if evidence.distribution_declaration_id != entitlement.distribution_declaration_id:
            raise ValidationError("Evidence must belong to the same distribution declaration.")
        if evidence.verification_status != DistributionPaymentEvidence.VerificationStatus.VERIFIED:
            raise ValidationError("Payment evidence must be verified before marking entitlement paid.")
    before_state = serialize_instance(entitlement)
    previous_status = entitlement.status
    entitlement.paid_amount = quantize_money(entitlement.paid_amount + amount)
    entitlement.outstanding_amount = quantize_money(entitlement.net_amount - entitlement.paid_amount)
    if entitlement.outstanding_amount == Decimal("0.00"):
        entitlement.status = DistributionEntitlement.Status.PAID
        entitlement.payment_status = DistributionEntitlement.PaymentStatus.PAID
    else:
        entitlement.status = DistributionEntitlement.Status.PARTIALLY_PAID
        entitlement.payment_status = DistributionEntitlement.PaymentStatus.PARTIALLY_PAID
    if evidence is not None:
        entitlement.linked_payment_evidence = evidence
    entitlement._allow_entitlement_update = True
    entitlement.save(update_fields=["paid_amount", "outstanding_amount", "status", "payment_status", "linked_payment_evidence", "updated_at"])
    _distribution_decision(
        entitlement.distribution_declaration,
        DistributionDecision.DecisionType.PAYMENT_MARKED_PAID,
        actor=actor,
        previous_status=previous_status,
        new_status=entitlement.status,
        reason=reason or "",
        entitlement=entitlement,
        payment_evidence=evidence,
    )
    write_audit_log("distribution entitlement marked paid", entitlement, actor=actor, before_state=before_state, reason=reason, request=request)
    if entitlement.user_id:
        _safe_distribution_notification(
            "distribution_entitlement_paid",
            entitlement,
            actor,
            recipient_user=entitlement.user,
            context={
                "declaration_reference": entitlement.distribution_declaration.declaration_reference,
                "amount": f"{entitlement.currency.code} {amount}",
                "distribution_url": notification_app_url(f"/my/distributions/{entitlement.pk}/"),
            },
        )
    return entitlement


@transaction.atomic
def complete_distribution_declaration(declaration, actor, reason=None, request=None):
    if not can_complete_distribution_declarations(actor):
        raise PermissionDenied("You do not have permission to complete distribution declarations.")
    declaration = DistributionDeclaration.objects.select_for_update().select_related("fund").get(pk=declaration.pk)
    if declaration.status not in {DistributionDeclaration.Status.POSTED, DistributionDeclaration.Status.PAYMENT_IN_PROGRESS}:
        raise ValidationError("Only posted or payment-in-progress declarations can be completed.")
    unpaid = declaration.entitlements.exclude(payment_status=DistributionEntitlement.PaymentStatus.PAID)
    if unpaid.exists():
        raise ValidationError("All distribution entitlements must be paid before completion.")
    policy = get_distribution_policy(declaration.fund)
    if policy.require_payment_evidence_before_completion:
        verified_evidence = declaration.payment_evidence.filter(verification_status=DistributionPaymentEvidence.VerificationStatus.VERIFIED).exists()
        if not verified_evidence:
            raise ValidationError("Verified payment evidence is required before completion.")
    declaration = _change_distribution_status(
        declaration,
        actor=actor,
        new_status=DistributionDeclaration.Status.COMPLETED,
        decision_type=DistributionDecision.DecisionType.COMPLETED,
        reason=reason or "",
        request=request,
    )
    _safe_distribution_notification(
        "distribution_completed",
        declaration,
        actor,
        recipient_user=declaration.created_by,
        context={
            "declaration_reference": declaration.declaration_reference,
            "status": declaration.get_status_display(),
            "distribution_url": notification_app_url(f"/distributions/declarations/{declaration.pk}/"),
        },
    )
    return declaration


@transaction.atomic
def cancel_distribution_declaration(declaration, actor, reason, request=None):
    if not can_approve_distributions(actor):
        raise PermissionDenied("Only a Founder Admin can cancel distribution declarations.")
    if not (reason or "").strip():
        raise ValidationError("A cancellation reason is required.")
    declaration = DistributionDeclaration.objects.select_for_update().get(pk=declaration.pk)
    if declaration.status in {
        DistributionDeclaration.Status.POSTED,
        DistributionDeclaration.Status.PAYMENT_IN_PROGRESS,
        DistributionDeclaration.Status.COMPLETED,
        DistributionDeclaration.Status.REVERSED,
    }:
        raise ValidationError("Posted distributions cannot be cancelled; use reversal.")
    for entitlement in declaration.entitlements.exclude(status=DistributionEntitlement.Status.CANCELLED):
        entitlement.status = DistributionEntitlement.Status.CANCELLED
        entitlement.payment_status = DistributionEntitlement.PaymentStatus.NOT_REQUIRED
        entitlement._allow_entitlement_update = True
        entitlement.save(update_fields=["status", "payment_status", "updated_at"])
    return _change_distribution_status(
        declaration,
        actor=actor,
        new_status=DistributionDeclaration.Status.CANCELLED,
        decision_type=DistributionDecision.DecisionType.CANCELLED,
        reason=reason,
        request=request,
    )


@transaction.atomic
def reverse_distribution_declaration(declaration, actor, reason, governance_decision=None, request=None):
    if not can_reverse_distribution_declarations(actor):
        raise PermissionDenied("Only a Founder Admin can reverse distribution declarations.")
    if not (reason or "").strip():
        raise ValidationError("A reversal reason is required.")
    declaration = DistributionDeclaration.objects.select_for_update().select_related("fund").get(pk=declaration.pk)
    if declaration.status not in {
        DistributionDeclaration.Status.POSTED,
        DistributionDeclaration.Status.PAYMENT_IN_PROGRESS,
        DistributionDeclaration.Status.COMPLETED,
    }:
        raise ValidationError("Only posted, payment-in-progress, or completed distributions can be reversed.")
    policy = get_distribution_policy(declaration.fund)
    if policy.require_governance_decision and governance_decision is None and declaration.linked_governance_decision_id is None:
        raise ValidationError("A governance decision is required to reverse this distribution.")
    _distribution_decision(
        declaration,
        DistributionDecision.DecisionType.REVERSAL_REQUESTED,
        actor=actor,
        previous_status=declaration.status,
        new_status=declaration.status,
        reason=reason,
        linked_governance_decision=governance_decision,
    )
    reversal = None
    if declaration.linked_ledger_transaction_id:
        reversal = reverse_transaction(declaration.linked_ledger_transaction, reversed_by=actor, reason=reason, request=request)
    before_state = serialize_instance(declaration)
    previous_status = declaration.status
    declaration.status = DistributionDeclaration.Status.REVERSED
    declaration.linked_reversal_ledger_transaction = reversal
    declaration.reversed_by = actor
    declaration.reversed_at = timezone.now()
    declaration.reversal_reason = reason
    if governance_decision is not None:
        declaration.linked_governance_decision = governance_decision
    declaration._allow_distribution_update = True
    declaration.save(update_fields=["status", "linked_reversal_ledger_transaction", "reversed_by", "reversed_at", "reversal_reason", "linked_governance_decision", "updated_at"])
    for entitlement in declaration.entitlements.all():
        entitlement.status = DistributionEntitlement.Status.REVERSED
        entitlement.payment_status = DistributionEntitlement.PaymentStatus.REVERSED
        entitlement.linked_reversal_transaction = reversal
        entitlement._allow_entitlement_update = True
        entitlement.save(update_fields=["status", "payment_status", "linked_reversal_transaction", "updated_at"])
    _distribution_decision(
        declaration,
        DistributionDecision.DecisionType.REVERSED,
        actor=actor,
        previous_status=previous_status,
        new_status=declaration.status,
        reason=reason,
        linked_governance_decision=governance_decision,
    )
    write_audit_log("distribution declaration reversed", declaration, actor=actor, before_state=before_state, reason=reason, request=request)
    for entitlement in declaration.entitlements.select_related("user"):
        if entitlement.user_id:
            _safe_distribution_notification(
                "distribution_reversed",
                entitlement,
                actor,
                recipient_user=entitlement.user,
                context={
                    "declaration_reference": declaration.declaration_reference,
                    "distribution_url": notification_app_url(f"/my/distributions/{entitlement.pk}/"),
                },
            )
    return declaration


def protected_distribution_evidence_download(evidence, user):
    if can_view_distributions(user):
        write_audit_log("distribution evidence downloaded", evidence, actor=user)
        return evidence
    profile = None
    try:
        profile = user.profile
    except (AttributeError, MemberProfile.DoesNotExist):
        profile = None
    policy = get_distribution_policy(evidence.distribution_declaration.fund)
    if policy.member_visible and profile is not None and evidence.member_id == profile.pk:
        write_audit_log("distribution evidence downloaded by member", evidence, actor=user)
        return evidence
    raise PermissionDenied("You do not have permission to download this distribution payment evidence.")


def member_distribution_statement_summary(member, monthly_valuation):
    entitlements = DistributionEntitlement.objects.filter(
        member=member,
        distribution_declaration__fund=monthly_valuation.fund,
        distribution_declaration__eligibility_date__range=(monthly_valuation.period_start, monthly_valuation.period_end),
        distribution_declaration__status__in=[
            DistributionDeclaration.Status.POSTED,
            DistributionDeclaration.Status.PAYMENT_IN_PROGRESS,
            DistributionDeclaration.Status.COMPLETED,
            DistributionDeclaration.Status.REVERSED,
        ],
    )
    gross = quantize_money(entitlements.aggregate(total=Sum("gross_amount")).get("total") or Decimal("0.00"))
    adjustment = quantize_money(entitlements.aggregate(total=Sum("adjustment_amount")).get("total") or Decimal("0.00"))
    net = quantize_money(entitlements.aggregate(total=Sum("net_amount")).get("total") or Decimal("0.00"))
    paid = quantize_money(entitlements.aggregate(total=Sum("paid_amount")).get("total") or Decimal("0.00"))
    outstanding = quantize_money(entitlements.aggregate(total=Sum("outstanding_amount")).get("total") or Decimal("0.00"))
    statuses = sorted({entitlement.get_payment_status_display() for entitlement in entitlements})
    tax_notes = sorted({entitlement.tax_note for entitlement in entitlements if entitlement.tax_note})
    return {
        "gross": gross,
        "adjustment": adjustment,
        "net": net,
        "paid": paid,
        "outstanding": outstanding,
        "status_summary": ", ".join(statuses) if statuses else "No member distribution entitlement in this period.",
        "tax_note": " ".join(tax_notes) if tax_notes else "Member distributions are recorded for information only. This system does not provide tax advice.",
    }


def reconcile_distribution_declarations(fund=None):
    declarations = DistributionDeclaration.objects.all()
    if fund is not None:
        declarations = declarations.filter(fund=fund)
    issues = []
    for declaration in declarations.select_related("fund", "linked_ledger_transaction", "linked_reversal_ledger_transaction"):
        entitlement_count = declaration.entitlements.count()
        entitlement_total = _distribution_total_net(declaration)
        if declaration.status == DistributionDeclaration.Status.ENTITLEMENT_CALCULATED and entitlement_count == 0:
            issues.append({"declaration": declaration.declaration_reference, "issue": "calculated_without_entitlements"})
        if entitlement_count and entitlement_total != declaration.total_distribution_amount:
            issues.append({"declaration": declaration.declaration_reference, "issue": "entitlement_total_differs_from_declared_total", "total": str(entitlement_total)})
        if declaration.status in {
            DistributionDeclaration.Status.POSTED,
            DistributionDeclaration.Status.PAYMENT_IN_PROGRESS,
            DistributionDeclaration.Status.COMPLETED,
        } and declaration.linked_ledger_transaction_id is None:
            issues.append({"declaration": declaration.declaration_reference, "issue": "posted_without_ledger_transaction"})
        policy = get_distribution_policy(declaration.fund)
        if declaration.status == DistributionDeclaration.Status.COMPLETED and policy.require_payment_evidence_before_completion and not declaration.payment_evidence.filter(verification_status=DistributionPaymentEvidence.VerificationStatus.VERIFIED).exists():
            issues.append({"declaration": declaration.declaration_reference, "issue": "completed_without_verified_payment_evidence"})
        for entitlement in declaration.entitlements.select_related("member").all():
            if entitlement.payment_status in {DistributionEntitlement.PaymentStatus.PAID, DistributionEntitlement.PaymentStatus.PARTIALLY_PAID} and not entitlement.linked_payment_evidence_id:
                issues.append({"declaration": declaration.declaration_reference, "entitlement": entitlement.entitlement_reference, "issue": "paid_entitlement_without_linked_evidence"})
            if entitlement.paid_amount > entitlement.net_amount or entitlement.outstanding_amount < Decimal("0.00"):
                issues.append({"declaration": declaration.declaration_reference, "entitlement": entitlement.entitlement_reference, "issue": "negative_or_overpaid_entitlement"})
            if entitlement.member.status != MemberProfile.Status.ACTIVE and declaration.status not in {DistributionDeclaration.Status.CANCELLED, DistributionDeclaration.Status.REVERSED}:
                issues.append({"declaration": declaration.declaration_reference, "entitlement": entitlement.entitlement_reference, "issue": "member_visible_entitlement_for_non_active_member"})
        if declaration.status == DistributionDeclaration.Status.REVERSED and declaration.linked_reversal_ledger_transaction_id is None:
            issues.append({"declaration": declaration.declaration_reference, "issue": "reversed_without_reversal_ledger"})
    return issues


GOVERNANCE_MULTIPLE_CURRENT_TYPES = {
    GovernanceDocument.DocumentType.MEETING_MINUTES,
    GovernanceDocument.DocumentType.RESOLUTION,
}

SCENARIO_TEMPLATE_FIXTURES = [
    ("Member misses one monthly payment", ScenarioTest.ScenarioType.MISSED_PAYMENT, "A member misses one scheduled contribution.", "Contribution schedule should move to missed or remain outstanding for review.", ScenarioTest.RiskRating.MEDIUM),
    ("Member misses two monthly payments", ScenarioTest.ScenarioType.MISSED_PAYMENT, "A member misses two consecutive scheduled contributions.", "Rules should define notice, escalation, and membership impact.", ScenarioTest.RiskRating.HIGH),
    ("Member wants to withdraw after 3 months", ScenarioTest.ScenarioType.MEMBER_EXIT, "A member asks to exit shortly after joining.", "Withdrawal estimate should use latest closed snapshot and policy notice periods.", ScenarioTest.RiskRating.MEDIUM),
    ("Member wants immediate withdrawal", ScenarioTest.ScenarioType.EMERGENCY_WITHDRAWAL, "A member requests immediate emergency liquidity.", "Emergency request should be logged, reviewed, and approved only by allowed roles.", ScenarioTest.RiskRating.HIGH),
    ("Member wants to pause contributions", ScenarioTest.ScenarioType.PAUSE_CONTRIBUTION, "A member asks to pause scheduled contributions.", "Policy should define whether pauses are allowed and how missed schedules are handled.", ScenarioTest.RiskRating.MEDIUM),
    ("Member wants to contribute extra", ScenarioTest.ScenarioType.EXTRA_CONTRIBUTION, "A member wants to contribute above the standard monthly amount.", "Rules should define whether extra contributions are permitted and how units are issued.", ScenarioTest.RiskRating.MEDIUM),
    ("Member dies or becomes unreachable", ScenarioTest.ScenarioType.MEMBER_DEATH_OR_INCAPACITY, "A member dies or cannot be contacted.", "Constitution should define authority, nominee evidence, and withdrawal handling.", ScenarioTest.RiskRating.CRITICAL),
    ("Two members want to continue but one wants out", ScenarioTest.ScenarioType.MEMBER_EXIT, "One founder exits while remaining founders continue.", "Rules should define exit valuation, liquidity timing, and decision evidence.", ScenarioTest.RiskRating.HIGH),
    ("Group wants to admit a fourth member", ScenarioTest.ScenarioType.ADMIT_NEW_MEMBER, "Existing founders want to admit a new member.", "Constitution should define admission approval, starting units, and acknowledgements.", ScenarioTest.RiskRating.MEDIUM),
    ("Fund has a loss", ScenarioTest.ScenarioType.FUND_LOSS, "The fund valuation falls below contributed capital.", "Member statements and withdrawal estimates should reflect closed valuation data.", ScenarioTest.RiskRating.HIGH),
    ("Fund has a profit", ScenarioTest.ScenarioType.FUND_PROFIT, "The fund valuation increases above contributed capital.", "Rules should define profit treatment and statement disclosure.", ScenarioTest.RiskRating.MEDIUM),
    ("Website balance differs from bank statement", ScenarioTest.ScenarioType.BANK_DIFFERENCE, "System cash differs from imported bank statement balance.", "Reconciliation should show difference and require override evidence if accepted.", ScenarioTest.RiskRating.HIGH),
    ("Bank CSV import has unmatched transaction", ScenarioTest.ScenarioType.BANK_DIFFERENCE, "Imported bank CSV includes an unmatched line.", "Line should remain unmatched until explicitly matched, ignored, or marked duplicate.", ScenarioTest.RiskRating.MEDIUM),
    ("Admin records contribution incorrectly and needs correction", ScenarioTest.ScenarioType.OTHER, "A posted contribution is wrong.", "Correction should use reversal transactions and audit logs, not edits to posted ledger history.", ScenarioTest.RiskRating.HIGH),
    ("Monthly close has checklist failure", ScenarioTest.ScenarioType.MONTH_REOPEN, "Month close checklist has unresolved warnings.", "Founder Admin override should require reason and audit evidence.", ScenarioTest.RiskRating.HIGH),
    ("Statement PDF has wrong value", ScenarioTest.ScenarioType.STATEMENT_ERROR, "A generated or published statement contains an incorrect value.", "Published statement should be voided/regenerated with reason after closed data is corrected.", ScenarioTest.RiskRating.HIGH),
    ("Withdrawal estimate changes after month reopen", ScenarioTest.ScenarioType.EMERGENCY_WITHDRAWAL, "A reopened month changes the closed snapshot used for a withdrawal estimate.", "Estimate refresh should require permission, reason, and audit trail.", ScenarioTest.RiskRating.HIGH),
]


def governance_file_hash(file_obj):
    if file_obj is None:
        return ""
    position = None
    if hasattr(file_obj, "tell"):
        try:
            position = file_obj.tell()
        except (OSError, ValueError):
            position = None
    if hasattr(file_obj, "seek"):
        try:
            file_obj.seek(0)
        except (OSError, ValueError):
            pass
    digest = hashlib.sha256()
    if hasattr(file_obj, "chunks"):
        for chunk in file_obj.chunks():
            digest.update(chunk)
    else:
        data = file_obj.read()
        digest.update(data.encode("utf-8") if isinstance(data, str) else data)
    if hasattr(file_obj, "seek"):
        try:
            file_obj.seek(position or 0)
        except (OSError, ValueError):
            pass
    return digest.hexdigest()


def visible_governance_documents_for_user(user):
    queryset = GovernanceDocument.objects.select_related("uploaded_by", "approved_by", "supersedes")
    if can_view_all_governance(user):
        return queryset
    if not getattr(user, "is_authenticated", False):
        return queryset.none()
    visibility = [GovernanceDocument.Visibility.ALL_MEMBERS]
    if user_role_name(user) == "Founder Member":
        visibility.append(GovernanceDocument.Visibility.FOUNDERS_ONLY)
    return queryset.filter(
        status__in=[GovernanceDocument.Status.APPROVED, GovernanceDocument.Status.CURRENT],
        visibility__in=visibility,
    )


def can_view_governance_document(user, document):
    if can_view_all_governance(user):
        return True
    if document.status not in {GovernanceDocument.Status.APPROVED, GovernanceDocument.Status.CURRENT}:
        return False
    if document.visibility == GovernanceDocument.Visibility.ALL_MEMBERS:
        return bool(user and user.is_authenticated)
    if document.visibility == GovernanceDocument.Visibility.FOUNDERS_ONLY:
        return user_role_name(user) == "Founder Member"
    return False


@transaction.atomic
def upload_governance_document(
    *,
    title,
    document_type,
    version,
    file,
    uploaded_by,
    summary="",
    effective_date=None,
    visibility=GovernanceDocument.Visibility.ADMINS_ONLY,
    requires_acknowledgement=False,
    acknowledgement_due_days=None,
    notes="",
    supersedes=None,
    request=None,
):
    if not can_upload_governance_documents(uploaded_by):
        raise PermissionDenied("You do not have permission to upload governance documents.")
    document = GovernanceDocument(
        title=title,
        document_type=document_type,
        version=version,
        file=file,
        file_hash=governance_file_hash(file),
        summary=summary,
        effective_date=effective_date,
        uploaded_by=uploaded_by,
        visibility=visibility,
        requires_acknowledgement=requires_acknowledgement,
        acknowledgement_due_days=acknowledgement_due_days,
        notes=notes,
        supersedes=supersedes,
    )
    document.save()
    write_audit_log("document uploaded", document, actor=uploaded_by, request=request)
    return document


def _allow_governance_update(instance):
    instance._allow_governance_update = True
    return instance


@transaction.atomic
def approve_governance_document(document, actor, reason=None, request=None):
    if not can_approve_governance(actor):
        raise PermissionDenied("Only a Founder Admin can approve governance documents.")
    document = GovernanceDocument.objects.select_for_update().get(pk=document.pk)
    before_state = serialize_instance(document)
    previous_current = None
    if document.document_type not in GOVERNANCE_MULTIPLE_CURRENT_TYPES:
        previous_current = (
            GovernanceDocument.objects.select_for_update()
            .filter(document_type=document.document_type, is_current=True)
            .exclude(pk=document.pk)
            .first()
        )
        if previous_current is not None:
            previous_before = serialize_instance(previous_current)
            previous_current.status = GovernanceDocument.Status.SUPERSEDED
            previous_current.is_current = False
            _allow_governance_update(previous_current).save(update_fields=["status", "is_current", "updated_at"])
            write_audit_log(
                "document superseded",
                previous_current,
                actor=actor,
                before_state=previous_before,
                reason=reason or f"Superseded by {document.title} v{document.version}",
                request=request,
            )
            if document.supersedes_id is None:
                document.supersedes = previous_current

    document.status = GovernanceDocument.Status.CURRENT
    document.is_current = True
    document.approved_by = actor
    document.approved_date = timezone.localdate()
    document.effective_date = document.effective_date or timezone.localdate()
    _allow_governance_update(document).save(
        update_fields=[
            "status",
            "is_current",
            "approved_by",
            "approved_date",
            "effective_date",
            "supersedes",
            "updated_at",
        ]
    )
    write_audit_log("document approved", document, actor=actor, before_state=before_state, reason=reason, request=request)
    if document.requires_acknowledgement:
        generate_acknowledgements_for_document(document, actor)
    return document


@transaction.atomic
def supersede_governance_document(old_document, new_document, actor, reason, request=None):
    if not can_approve_governance(actor):
        raise PermissionDenied("Only a Founder Admin can supersede governance documents.")
    if not (reason or "").strip():
        raise ValidationError("Superseding a governance document requires a reason.")
    old_document = GovernanceDocument.objects.select_for_update().get(pk=old_document.pk)
    new_document = GovernanceDocument.objects.select_for_update().get(pk=new_document.pk)
    if old_document.pk == new_document.pk:
        raise ValidationError("A governance document cannot supersede itself.")
    if old_document.document_type != new_document.document_type:
        raise ValidationError("A replacement document must use the same document type.")
    new_document.supersedes = old_document
    _allow_governance_update(new_document).save(update_fields=["supersedes", "updated_at"])
    return approve_governance_document(new_document, actor, reason=reason, request=request)


@transaction.atomic
def archive_governance_document(document, actor, reason, request=None):
    if not can_approve_governance(actor):
        raise PermissionDenied("Only a Founder Admin can archive governance documents.")
    if not (reason or "").strip():
        raise ValidationError("Archiving a governance document requires a reason.")
    document = GovernanceDocument.objects.select_for_update().get(pk=document.pk)
    before_state = serialize_instance(document)
    document.status = GovernanceDocument.Status.ARCHIVED
    document.is_current = False
    _allow_governance_update(document).save(update_fields=["status", "is_current", "updated_at"])
    write_audit_log("document archived", document, actor=actor, before_state=before_state, reason=reason, request=request)
    return document


@transaction.atomic
def generate_acknowledgements_for_document(document, actor):
    if actor is not None and not can_generate_document_acknowledgements(actor):
        raise PermissionDenied("You do not have permission to generate document acknowledgements.")
    document = GovernanceDocument.objects.select_for_update().get(pk=document.pk)
    if not document.requires_acknowledgement:
        return []
    due_date = None
    if document.acknowledgement_due_days is not None:
        due_date = timezone.localdate() + timedelta(days=document.acknowledgement_due_days)
    acknowledgements = []
    for member in MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).select_related("user", "role"):
        acknowledgement, created = DocumentAcknowledgement.objects.get_or_create(
            document=document,
            member=member,
            defaults={"due_date": due_date},
        )
        acknowledgements.append(acknowledgement)
        if created:
            write_audit_log("acknowledgement generated", acknowledgement, actor=actor, reason=document.title)
            _safe_notification(
                "governance_acknowledgement_required",
                acknowledgement,
                actor,
                notify_governance_acknowledgement_required,
                acknowledgement,
                actor=actor,
            )
    return acknowledgements


@transaction.atomic
def acknowledge_document(acknowledgement, actor, acknowledgement_text="", request=None):
    acknowledgement = DocumentAcknowledgement.objects.select_for_update().select_related("member__user", "document").get(pk=acknowledgement.pk)
    try:
        actor_profile = actor.profile
    except MemberProfile.DoesNotExist as exc:
        raise PermissionDenied("A member profile is required to acknowledge documents.") from exc
    if acknowledgement.member_id != actor_profile.id:
        raise PermissionDenied("Members can only acknowledge their own document requirements.")
    if acknowledgement.status not in {DocumentAcknowledgement.Status.PENDING, DocumentAcknowledgement.Status.OVERDUE}:
        raise ValidationError("Only pending or overdue document acknowledgements can be completed.")
    before_state = serialize_instance(acknowledgement)
    acknowledgement.status = DocumentAcknowledgement.Status.ACKNOWLEDGED
    acknowledgement.acknowledged_at = timezone.now()
    acknowledgement.acknowledgement_text = acknowledgement_text or f"I acknowledge {acknowledgement.document.title} version {acknowledgement.document.version}."
    if request is not None:
        acknowledgement.ip_address = request.META.get("REMOTE_ADDR")
        acknowledgement.user_agent = request.META.get("HTTP_USER_AGENT", "")
    acknowledgement.save(
        update_fields=[
            "status",
            "acknowledged_at",
            "acknowledgement_text",
            "ip_address",
            "user_agent",
            "updated_at",
        ]
    )
    write_audit_log("acknowledgement completed", acknowledgement, actor=actor, before_state=before_state, request=request)
    return acknowledgement


@transaction.atomic
def waive_acknowledgement(acknowledgement, actor, reason, request=None):
    if not can_approve_governance(actor):
        raise PermissionDenied("Only a Founder Admin can waive document acknowledgements.")
    if not (reason or "").strip():
        raise ValidationError("Waiving an acknowledgement requires a reason.")
    acknowledgement = DocumentAcknowledgement.objects.select_for_update().get(pk=acknowledgement.pk)
    if acknowledgement.status == DocumentAcknowledgement.Status.ACKNOWLEDGED:
        raise ValidationError("Acknowledged document requirements cannot be waived.")
    before_state = serialize_instance(acknowledgement)
    acknowledgement.status = DocumentAcknowledgement.Status.WAIVED
    acknowledgement.waived_by = actor
    acknowledgement.waived_at = timezone.now()
    acknowledgement.waiver_reason = reason
    acknowledgement.save(update_fields=["status", "waived_by", "waived_at", "waiver_reason", "updated_at"])
    write_audit_log("acknowledgement waived", acknowledgement, actor=actor, before_state=before_state, reason=reason, request=request)
    return acknowledgement


@transaction.atomic
def mark_overdue_acknowledgements(as_of_date):
    marked = []
    acknowledgements = DocumentAcknowledgement.objects.select_for_update().filter(
        status=DocumentAcknowledgement.Status.PENDING,
        due_date__isnull=False,
        due_date__lt=as_of_date,
    )
    for acknowledgement in acknowledgements:
        before_state = serialize_instance(acknowledgement)
        acknowledgement.status = DocumentAcknowledgement.Status.OVERDUE
        acknowledgement.save(update_fields=["status", "updated_at"])
        write_audit_log("acknowledgement marked overdue", acknowledgement, before_state=before_state, reason=f"Overdue as of {as_of_date}")
        marked.append(acknowledgement)
    return marked


@transaction.atomic
def create_governance_decision(
    *,
    title,
    decision_type,
    description,
    proposed_by,
    rationale="",
    voting_method=GovernanceDecision.VotingMethod.NO_VOTE_REQUIRED,
    votes_for=None,
    votes_against=None,
    abstentions=None,
    meeting_reference="",
    linked_document=None,
    linked_withdrawal_request=None,
    linked_reconciliation=None,
    linked_monthly_valuation=None,
    linked_statement=None,
    status=GovernanceDecision.Status.PROPOSED,
    request=None,
):
    if not can_create_governance_records(proposed_by):
        raise PermissionDenied("You do not have permission to create governance decisions.")
    decision = GovernanceDecision.objects.create(
        title=title,
        decision_type=decision_type,
        status=status,
        description=description,
        rationale=rationale,
        proposed_by=proposed_by,
        voting_method=voting_method,
        votes_for=votes_for,
        votes_against=votes_against,
        abstentions=abstentions,
        meeting_reference=meeting_reference,
        linked_document=linked_document,
        linked_withdrawal_request=linked_withdrawal_request,
        linked_reconciliation=linked_reconciliation,
        linked_monthly_valuation=linked_monthly_valuation,
        linked_statement=linked_statement,
    )
    write_audit_log("governance decision created", decision, actor=proposed_by, request=request)
    return decision


@transaction.atomic
def approve_governance_decision(decision, actor, reason=None, request=None):
    if not can_approve_governance(actor):
        raise PermissionDenied("Only a Founder Admin can approve governance decisions.")
    decision = GovernanceDecision.objects.select_for_update().get(pk=decision.pk)
    if decision.status not in {GovernanceDecision.Status.DRAFT, GovernanceDecision.Status.PROPOSED}:
        raise ValidationError("Only draft or proposed decisions can be approved.")
    before_state = serialize_instance(decision)
    decision.status = GovernanceDecision.Status.APPROVED
    decision.approved_by = actor
    decision.decision_date = timezone.localdate()
    decision.implementation_notes = reason or decision.implementation_notes
    decision.save(update_fields=["status", "approved_by", "decision_date", "implementation_notes", "updated_at"])
    write_audit_log("governance decision approved", decision, actor=actor, before_state=before_state, reason=reason, request=request)
    return decision


@transaction.atomic
def reject_governance_decision(decision, actor, reason, request=None):
    if not can_approve_governance(actor):
        raise PermissionDenied("Only a Founder Admin can reject governance decisions.")
    if not (reason or "").strip():
        raise ValidationError("Rejecting a governance decision requires a reason.")
    decision = GovernanceDecision.objects.select_for_update().get(pk=decision.pk)
    if decision.status not in {GovernanceDecision.Status.DRAFT, GovernanceDecision.Status.PROPOSED}:
        raise ValidationError("Only draft or proposed decisions can be rejected.")
    before_state = serialize_instance(decision)
    decision.status = GovernanceDecision.Status.REJECTED
    decision.approved_by = actor
    decision.decision_date = timezone.localdate()
    decision.implementation_notes = reason
    decision.save(update_fields=["status", "approved_by", "decision_date", "implementation_notes", "updated_at"])
    write_audit_log("governance decision rejected", decision, actor=actor, before_state=before_state, reason=reason, request=request)
    return decision


@transaction.atomic
def implement_governance_decision(decision, actor, notes=None, request=None):
    if not can_approve_governance(actor):
        raise PermissionDenied("Only a Founder Admin can implement governance decisions.")
    decision = GovernanceDecision.objects.select_for_update().get(pk=decision.pk)
    if decision.status != GovernanceDecision.Status.APPROVED:
        raise ValidationError("Only approved governance decisions can be marked implemented.")
    before_state = serialize_instance(decision)
    decision.status = GovernanceDecision.Status.IMPLEMENTED
    decision.implementation_notes = notes or decision.implementation_notes
    _allow_governance_update(decision).save(update_fields=["status", "implementation_notes", "updated_at"])
    write_audit_log("governance decision implemented", decision, actor=actor, before_state=before_state, reason=notes, request=request)
    return decision


@transaction.atomic
def create_meeting_record(
    *,
    title,
    meeting_type,
    meeting_date,
    recorded_by,
    location_or_platform="",
    attendees=None,
    apologies="",
    agenda="",
    minutes="",
    decisions_summary="",
    chaired_by=None,
    linked_documents=None,
    linked_decisions=None,
    request=None,
):
    if not can_create_meeting_records(recorded_by):
        raise PermissionDenied("You do not have permission to create meeting records.")
    meeting = MeetingRecord.objects.create(
        title=title,
        meeting_type=meeting_type,
        meeting_date=meeting_date,
        location_or_platform=location_or_platform,
        apologies=apologies,
        agenda=agenda,
        minutes=minutes,
        decisions_summary=decisions_summary,
        chaired_by=chaired_by,
        recorded_by=recorded_by,
    )
    if attendees:
        meeting.attendees.set(attendees)
    if linked_documents:
        meeting.linked_documents.set(linked_documents)
    if linked_decisions:
        meeting.linked_decisions.set(linked_decisions)
    write_audit_log("meeting record created", meeting, actor=recorded_by, request=request)
    return meeting


@transaction.atomic
def approve_meeting_record(meeting, actor, request=None):
    if not can_approve_governance(actor):
        raise PermissionDenied("Only a Founder Admin can approve meeting records.")
    meeting = MeetingRecord.objects.select_for_update().get(pk=meeting.pk)
    if meeting.status != MeetingRecord.Status.DRAFT:
        raise ValidationError("Only draft meeting records can be approved.")
    before_state = serialize_instance(meeting)
    meeting.status = MeetingRecord.Status.APPROVED
    meeting.save(update_fields=["status", "updated_at"])
    write_audit_log("meeting record approved", meeting, actor=actor, before_state=before_state, request=request)
    return meeting


@transaction.atomic
def create_scenario_test(
    *,
    title,
    scenario_type,
    description,
    created_by,
    expected_rule_outcome="",
    actual_decision="",
    gaps_found="",
    risk_rating=ScenarioTest.RiskRating.LOW,
    status=ScenarioTest.Status.OPEN,
    constitution_update_required=False,
    policy_update_required=False,
    linked_document=None,
    linked_decision=None,
    request=None,
):
    if created_by is not None and not can_create_governance_records(created_by):
        raise PermissionDenied("You do not have permission to create scenario tests.")
    scenario = ScenarioTest.objects.create(
        title=title,
        scenario_type=scenario_type,
        description=description,
        expected_rule_outcome=expected_rule_outcome,
        actual_decision=actual_decision,
        gaps_found=gaps_found,
        risk_rating=risk_rating,
        status=status,
        constitution_update_required=constitution_update_required,
        policy_update_required=policy_update_required,
        linked_document=linked_document,
        linked_decision=linked_decision,
        created_by=created_by,
    )
    write_audit_log("scenario test created", scenario, actor=created_by, request=request)
    return scenario


@transaction.atomic
def resolve_scenario_test(scenario, actor, decision, notes=None, request=None):
    if not can_approve_governance(actor):
        raise PermissionDenied("Only a Founder Admin can resolve scenario tests.")
    scenario = ScenarioTest.objects.select_for_update().get(pk=scenario.pk)
    if scenario.status in {ScenarioTest.Status.RESOLVED, ScenarioTest.Status.ACCEPTED_RISK, ScenarioTest.Status.REJECTED}:
        raise ValidationError("Scenario test is already closed.")
    before_state = serialize_instance(scenario)
    scenario.status = ScenarioTest.Status.RESOLVED
    scenario.reviewed_by = actor
    scenario.reviewed_at = timezone.now()
    scenario.resolved_at = timezone.now()
    if isinstance(decision, GovernanceDecision):
        scenario.linked_decision = decision
        scenario.actual_decision = decision.title
    else:
        scenario.actual_decision = str(decision)
    if notes:
        scenario.gaps_found = notes
    scenario.save(
        update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at",
            "resolved_at",
            "linked_decision",
            "actual_decision",
            "gaps_found",
        ]
    )
    write_audit_log("scenario test resolved", scenario, actor=actor, before_state=before_state, reason=notes, request=request)
    return scenario


@transaction.atomic
def seed_scenario_templates(actor=None):
    if actor is not None and not can_create_governance_records(actor):
        raise PermissionDenied("You do not have permission to seed scenario templates.")
    created = []
    existing = []
    for title, scenario_type, description, expected_rule_outcome, risk_rating in SCENARIO_TEMPLATE_FIXTURES:
        scenario, was_created = ScenarioTest.objects.get_or_create(
            title=title,
            defaults={
                "scenario_type": scenario_type,
                "description": description,
                "expected_rule_outcome": expected_rule_outcome,
                "risk_rating": risk_rating,
                "created_by": actor if getattr(actor, "is_authenticated", False) else None,
            },
        )
        if was_created:
            created.append(scenario)
            write_audit_log("scenario test created", scenario, actor=actor, reason="Seeded governance scenario template")
        else:
            existing.append(scenario)
    return {"created": created, "existing": existing}


def get_membership_policy(fund=None):
    fund = fund or Fund.objects.first()
    if fund is None:
        return None
    from .pilot_read_only import read_default_or_create
    policy, _ = read_default_or_create(MembershipPolicySetting, fund=fund)
    return policy


def _role_for_name(name):
    role, _ = Role.objects.get_or_create(
        name=name,
        defaults={
            "slug": slugify(name),
            "is_privileged": name in {"Founder Admin", "Treasurer", "Secretary", "Auditor"},
            "is_future_ready": name in {"Loans Officer", "Investment Officer"},
        },
    )
    return role


def _unique_username(email):
    User = get_user_model()
    base = slugify(email.split("@", 1)[0]) or "member"
    username = base
    counter = 1
    while User.objects.filter(username=username).exists():
        counter += 1
        username = f"{base}{counter}"
    return username


def _split_full_name(full_name):
    parts = (full_name or "").strip().split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def _next_membership_number():
    highest = 0
    for value in MemberProfile.objects.exclude(membership_number__isnull=True).exclude(membership_number="").values_list("membership_number", flat=True):
        digits = "".join(ch for ch in value if ch.isdigit())
        if digits:
            highest = max(highest, int(digits))
    return f"FPF-{highest + 1:03d}"


def _record_application_decision(application, decision_type, actor, previous_status, new_status, reason="", notes=""):
    return ApplicationDecision.objects.create(
        application=application,
        decision_type=decision_type,
        actor=actor,
        previous_status=previous_status,
        new_status=new_status,
        reason=reason or "",
        notes=notes or "",
    )


def _allow_application_status_update(application):
    application._allow_application_status_update = True
    return application


def _set_application_status(application, new_status, actor, decision_type, reason="", notes="", request=None, update_fields=None):
    previous_status = application.status
    application.status = new_status
    _allow_application_status_update(application).save(update_fields=(update_fields or []) + ["status", "updated_at"])
    decision = _record_application_decision(
        application,
        decision_type=decision_type,
        actor=actor,
        previous_status=previous_status,
        new_status=new_status,
        reason=reason,
        notes=notes,
    )
    write_audit_log(f"application {decision_type.replace('_', ' ')}", application, actor=actor, before_state={"status": previous_status}, reason=reason, request=request)
    _safe_notification("onboarding_application_status_changed", application, actor, notify_onboarding_application_status, application, actor=actor)
    return decision


@transaction.atomic
def create_member_invitation(*, email, full_name, invited_by, fund, intended_role="Founder Member", message="", expires_at=None, status=MemberInvitation.Status.DRAFT, request=None):
    if not can_create_member_invitations(invited_by):
        raise PermissionDenied("You do not have permission to create member invitations.")
    policy = get_membership_policy(fund)
    if is_secretary(invited_by) and not is_founder_admin(invited_by):
        if status != MemberInvitation.Status.DRAFT or intended_role != (intended_role or "Founder Member"):
            status = MemberInvitation.Status.DRAFT
    expires_at = expires_at or timezone.now() + timedelta(days=policy.invitation_expiry_days if policy else 14)
    invitation = MemberInvitation.objects.create(
        email=email,
        full_name=full_name,
        invited_by=invited_by,
        fund=fund,
        intended_role=intended_role,
        message=message,
        expires_at=expires_at,
        status=status,
    )
    write_audit_log("invitation created", invitation, actor=invited_by, request=request)
    return invitation


@transaction.atomic
def send_member_invitation_placeholder(invitation, actor, request=None):
    if not can_send_member_invitations(actor):
        raise PermissionDenied("Only a Founder Admin can send member invitations.")
    invitation = MemberInvitation.objects.select_for_update().get(pk=invitation.pk)
    if invitation.status not in {MemberInvitation.Status.DRAFT, MemberInvitation.Status.SENT}:
        raise ValidationError("Only draft invitations can be sent.")
    if invitation.expires_at < timezone.now():
        before_state = serialize_instance(invitation)
        invitation.status = MemberInvitation.Status.EXPIRED
        invitation.save(update_fields=["status", "updated_at"])
        write_audit_log("invitation expired", invitation, actor=actor, before_state=before_state, request=request)
        raise ValidationError("This invitation has expired.")
    before_state = serialize_instance(invitation)
    invitation.status = MemberInvitation.Status.SENT
    invitation.sent_at = invitation.sent_at or timezone.now()
    invitation.save(update_fields=["status", "sent_at", "updated_at"])
    write_audit_log("invitation marked sent", invitation, actor=actor, before_state=before_state, request=request)
    _safe_notification("member_invitation", invitation, actor, notify_member_invitation, invitation, actor=actor)
    return invitation


@transaction.atomic
def cancel_member_invitation(invitation, actor, reason, request=None):
    if not can_cancel_member_invitations(actor):
        raise PermissionDenied("Only a Founder Admin can cancel member invitations.")
    if not (reason or "").strip():
        raise ValidationError("Cancelling an invitation requires a reason.")
    invitation = MemberInvitation.objects.select_for_update().get(pk=invitation.pk)
    if invitation.status == MemberInvitation.Status.ACCEPTED:
        raise ValidationError("Accepted invitations cannot be cancelled.")
    if invitation.status == MemberInvitation.Status.CANCELLED:
        return invitation
    before_state = serialize_instance(invitation)
    invitation.status = MemberInvitation.Status.CANCELLED
    invitation.cancelled_at = timezone.now()
    invitation.cancelled_by = actor
    invitation.cancellation_reason = reason
    invitation.save(update_fields=["status", "cancelled_at", "cancelled_by", "cancellation_reason", "updated_at"])
    write_audit_log("invitation cancelled", invitation, actor=actor, before_state=before_state, reason=reason, request=request)
    return invitation


def _create_or_update_applicant_user(invitation, applicant_data):
    User = get_user_model()
    email = invitation.email.lower()
    user = User.objects.filter(email=email).first()
    first_name, last_name = _split_full_name(applicant_data.get("full_name") or invitation.full_name)
    password = applicant_data.get("password") or applicant_data.get("password1")
    if user is None:
        user = User.objects.create_user(
            email=email,
            password=password or None,
            username=_unique_username(email),
            first_name=first_name,
            last_name=last_name,
            is_active=True,
        )
        if not password:
            user.set_unusable_password()
            user.save(update_fields=["password"])
    else:
        changed = []
        if first_name and user.first_name != first_name:
            user.first_name = first_name
            changed.append("first_name")
        if last_name and user.last_name != last_name:
            user.last_name = last_name
            changed.append("last_name")
        if password:
            user.set_password(password)
            changed.append("password")
        if changed:
            user.save(update_fields=changed)
    return user


@transaction.atomic
def create_membership_application_from_invitation(invitation, applicant_data, request=None):
    if invitation.status != MemberInvitation.Status.SENT:
        raise ValidationError("This invitation is not available for application.")
    if invitation.expires_at < timezone.now():
        before_state = serialize_instance(invitation)
        invitation.status = MemberInvitation.Status.EXPIRED
        invitation.save(update_fields=["status", "updated_at"])
        write_audit_log("invitation expired", invitation, before_state=before_state, request=request)
        raise ValidationError("This invitation has expired.")
    user = _create_or_update_applicant_user(invitation, applicant_data)
    role = _role_for_name(invitation.intended_role)
    currency = get_base_currency()
    profile, _ = MemberProfile.objects.get_or_create(
        user=user,
        defaults={
            "role": role,
            "status": MemberProfile.Status.APPLICANT,
            "phone": applicant_data.get("phone", ""),
            "address": applicant_data.get("address", ""),
            "default_currency": currency,
        },
    )
    profile.role = role
    profile.status = MemberProfile.Status.APPLICANT
    profile.phone = applicant_data.get("phone", profile.phone)
    profile.address = applicant_data.get("address", profile.address)
    profile.default_currency = profile.default_currency or currency
    profile.next_of_kin = applicant_data.get("next_of_kin_name", profile.next_of_kin)
    profile.nominee_beneficiary = applicant_data.get("nominated_beneficiary_name", profile.nominee_beneficiary)
    profile.save(update_fields=["role", "status", "phone", "address", "default_currency", "next_of_kin", "nominee_beneficiary", "updated_at"])
    application, created = MembershipApplication.objects.get_or_create(
        invitation=invitation,
        defaults={
            "applicant_user": user,
            "fund": invitation.fund,
            "full_name": applicant_data.get("full_name") or invitation.full_name,
            "email": invitation.email,
            "phone": applicant_data.get("phone", ""),
            "address": applicant_data.get("address", ""),
            "employer": applicant_data.get("employer", ""),
            "occupation_or_designation": applicant_data.get("occupation_or_designation", ""),
            "professional_background": applicant_data.get("professional_background", ""),
            "source_of_funds": applicant_data.get("source_of_funds", ""),
            "reason_for_joining": applicant_data.get("reason_for_joining", ""),
            "next_of_kin_name": applicant_data.get("next_of_kin_name", ""),
            "next_of_kin_relationship": applicant_data.get("next_of_kin_relationship", ""),
            "next_of_kin_contact": applicant_data.get("next_of_kin_contact", ""),
            "nominated_beneficiary_name": applicant_data.get("nominated_beneficiary_name", ""),
            "nominated_beneficiary_relationship": applicant_data.get("nominated_beneficiary_relationship", ""),
            "nominated_beneficiary_contact": applicant_data.get("nominated_beneficiary_contact", ""),
            "requested_shares": applicant_data.get("requested_shares"),
            "intended_monthly_contribution": applicant_data.get("intended_monthly_contribution"),
        },
    )
    if not created:
        for field in [
            "full_name",
            "phone",
            "address",
            "employer",
            "occupation_or_designation",
            "professional_background",
            "source_of_funds",
            "reason_for_joining",
            "next_of_kin_name",
            "next_of_kin_relationship",
            "next_of_kin_contact",
            "nominated_beneficiary_name",
            "nominated_beneficiary_relationship",
            "nominated_beneficiary_contact",
            "requested_shares",
            "intended_monthly_contribution",
        ]:
            if field in applicant_data and applicant_data.get(field) not in {None, ""}:
                setattr(application, field, applicant_data[field])
        application.applicant_user = user
        application.save()
    before_state = serialize_instance(invitation)
    invitation.status = MemberInvitation.Status.ACCEPTED
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["status", "accepted_at", "updated_at"])
    write_audit_log("invitation accepted", invitation, actor=user, before_state=before_state, request=request)
    if created:
        write_audit_log("application created", application, actor=user, request=request)
    return application


def accept_member_invitation(token, applicant_data, request=None):
    invitation = MemberInvitation.objects.filter(invitation_token=token).select_related("fund").first()
    if invitation is None:
        raise ValidationError("Invitation link is invalid.")
    if invitation.status == MemberInvitation.Status.CANCELLED:
        raise ValidationError("This invitation has been cancelled.")
    if invitation.status == MemberInvitation.Status.EXPIRED or invitation.expires_at < timezone.now():
        if invitation.status != MemberInvitation.Status.EXPIRED:
            before_state = serialize_instance(invitation)
            invitation.status = MemberInvitation.Status.EXPIRED
            invitation.save(update_fields=["status", "updated_at"])
            write_audit_log("invitation expired", invitation, before_state=before_state, request=request)
        raise ValidationError("This invitation has expired.")
    return create_membership_application_from_invitation(invitation, applicant_data, request=request)


@transaction.atomic
def submit_membership_application(application, actor, request=None):
    application = MembershipApplication.objects.select_for_update().get(pk=application.pk)
    if application.applicant_user_id != actor.id and not can_request_membership_application_info(actor):
        raise PermissionDenied("You can only submit your own application.")
    if application.status not in {MembershipApplication.Status.DRAFT, MembershipApplication.Status.INFO_REQUESTED}:
        raise ValidationError("Only draft or info-requested applications can be submitted.")
    application.submitted_at = timezone.now()
    application.save(update_fields=["submitted_at", "updated_at"])
    _set_application_status(
        application,
        MembershipApplication.Status.SUBMITTED,
        actor,
        ApplicationDecision.DecisionType.SUBMITTED,
        request=request,
    )
    if application.applicant_user_id:
        profile = MemberProfile.objects.filter(user=application.applicant_user).first()
        if profile:
            profile.status = MemberProfile.Status.PENDING_APPROVAL
            profile.save(update_fields=["status", "updated_at"])
    return application


@transaction.atomic
def request_application_info(application, actor, reason, request=None):
    if not can_request_membership_application_info(actor):
        raise PermissionDenied("You do not have permission to request application information.")
    if not (reason or "").strip():
        raise ValidationError("Requesting more information requires a reason.")
    application = MembershipApplication.objects.select_for_update().get(pk=application.pk)
    application.reviewed_by = actor
    application.reviewed_at = timezone.now()
    application.save(update_fields=["reviewed_by", "reviewed_at", "updated_at"])
    _set_application_status(
        application,
        MembershipApplication.Status.INFO_REQUESTED,
        actor,
        ApplicationDecision.DecisionType.INFO_REQUESTED,
        reason=reason,
        request=request,
    )
    return application


@transaction.atomic
def approve_membership_application(application, actor, reason, request=None):
    if not can_approve_membership_applications(actor):
        raise PermissionDenied("Only a Founder Admin can approve membership applications.")
    application = MembershipApplication.objects.select_for_update().get(pk=application.pk)
    policy = get_membership_policy(application.fund)
    if policy and policy.require_source_of_funds and not application.source_of_funds.strip():
        raise ValidationError("Source of funds is required before approval.")
    if application.status not in {
        MembershipApplication.Status.SUBMITTED,
        MembershipApplication.Status.UNDER_REVIEW,
        MembershipApplication.Status.INFO_REQUESTED,
    }:
        raise ValidationError("Only submitted or reviewed applications can be approved.")
    application.reviewed_by = actor
    application.reviewed_at = timezone.now()
    application.approved_by = actor
    application.approved_at = timezone.now()
    application.admin_notes = (application.admin_notes + "\n" + reason).strip() if reason else application.admin_notes
    application.save(update_fields=["reviewed_by", "reviewed_at", "approved_by", "approved_at", "admin_notes", "updated_at"])
    _set_application_status(
        application,
        MembershipApplication.Status.APPROVED,
        actor,
        ApplicationDecision.DecisionType.APPROVED,
        reason=reason,
        request=request,
    )
    if application.applicant_user_id:
        profile = MemberProfile.objects.filter(user=application.applicant_user).first()
        if profile:
            profile.status = MemberProfile.Status.APPROVED_NOT_ONBOARDED
            profile.save(update_fields=["status", "updated_at"])
    return application


@transaction.atomic
def reject_membership_application(application, actor, reason, request=None):
    if not can_approve_membership_applications(actor):
        raise PermissionDenied("Only a Founder Admin can reject membership applications.")
    if not (reason or "").strip():
        raise ValidationError("Rejecting an application requires a reason.")
    application = MembershipApplication.objects.select_for_update().get(pk=application.pk)
    if application.status in {
        MembershipApplication.Status.REJECTED,
        MembershipApplication.Status.WITHDRAWN,
        MembershipApplication.Status.CONVERTED_TO_MEMBER,
    }:
        raise ValidationError("This application is already closed.")
    application.rejected_by = actor
    application.rejected_at = timezone.now()
    application.rejection_reason = reason
    application.save(update_fields=["rejected_by", "rejected_at", "rejection_reason", "updated_at"])
    _set_application_status(
        application,
        MembershipApplication.Status.REJECTED,
        actor,
        ApplicationDecision.DecisionType.REJECTED,
        reason=reason,
        request=request,
    )
    if application.applicant_user_id:
        profile = MemberProfile.objects.filter(user=application.applicant_user).first()
        if profile:
            profile.status = MemberProfile.Status.REJECTED
            profile.save(update_fields=["status", "updated_at"])
    return application


@transaction.atomic
def withdraw_membership_application(application, actor, reason, request=None):
    if not (reason or "").strip():
        raise ValidationError("Withdrawing an application requires a reason.")
    application = MembershipApplication.objects.select_for_update().get(pk=application.pk)
    if application.applicant_user_id != actor.id and not can_request_membership_application_info(actor):
        raise PermissionDenied("You can only withdraw your own application.")
    if application.status in {
        MembershipApplication.Status.REJECTED,
        MembershipApplication.Status.WITHDRAWN,
        MembershipApplication.Status.CONVERTED_TO_MEMBER,
    }:
        raise ValidationError("This application is already closed.")
    _set_application_status(
        application,
        MembershipApplication.Status.WITHDRAWN,
        actor,
        ApplicationDecision.DecisionType.WITHDRAWN,
        reason=reason,
        request=request,
    )
    if application.applicant_user_id:
        profile = MemberProfile.objects.filter(user=application.applicant_user).first()
        if profile:
            profile.status = MemberProfile.Status.WITHDRAWN
            profile.save(update_fields=["status", "updated_at"])
    return application


@transaction.atomic
def create_onboarding_checklist(member, fund, application=None, invitation=None, actor=None, request=None):
    checklist, created = OnboardingChecklist.objects.get_or_create(
        member=member,
        fund=fund,
        defaults={
            "application": application,
            "invitation": invitation,
        },
    )
    changed = []
    if application and checklist.application_id != application.id:
        checklist.application = application
        changed.append("application")
    if invitation and checklist.invitation_id != invitation.id:
        checklist.invitation = invitation
        changed.append("invitation")
    if changed:
        checklist.save(update_fields=changed + ["updated_at"])
    refresh_onboarding_checklist(checklist, actor=actor, request=request, log_action=False)
    if created:
        write_audit_log("onboarding checklist created", checklist, actor=actor, request=request)
    return checklist


def _required_acknowledgement_document_types(policy):
    document_types = []
    if not policy:
        return document_types
    if policy.require_member_agreement_acknowledgement:
        document_types.append(GovernanceDocument.DocumentType.MEMBER_AGREEMENT)
    if policy.require_constitution_acknowledgement:
        document_types.append(GovernanceDocument.DocumentType.CONSTITUTION)
    if policy.require_withdrawal_policy_acknowledgement:
        document_types.append(GovernanceDocument.DocumentType.WITHDRAWAL_POLICY)
    return document_types


@transaction.atomic
def assign_required_document_acknowledgements(member, actor):
    policy = get_membership_policy(Fund.objects.first())
    due_date = timezone.localdate() + timedelta(days=14)
    acknowledgements = []
    documents = GovernanceDocument.objects.filter(
        document_type__in=_required_acknowledgement_document_types(policy),
        is_current=True,
        requires_acknowledgement=True,
    )
    for document in documents:
        doc_due_date = due_date
        if document.acknowledgement_due_days is not None:
            doc_due_date = timezone.localdate() + timedelta(days=document.acknowledgement_due_days)
        acknowledgement, created = DocumentAcknowledgement.objects.get_or_create(
            document=document,
            member=member,
            defaults={"due_date": doc_due_date},
        )
        acknowledgements.append(acknowledgement)
        if created:
            write_audit_log("required acknowledgements assigned", acknowledgement, actor=actor, reason=document.title)
    return acknowledgements


@transaction.atomic
def convert_application_to_member(application, actor, request=None):
    if not can_approve_membership_applications(actor):
        raise PermissionDenied("Only a Founder Admin can convert approved applications.")
    application = MembershipApplication.objects.select_for_update().get(pk=application.pk)
    if application.status != MembershipApplication.Status.APPROVED:
        raise ValidationError("Only approved applications can be converted to members.")
    User = get_user_model()
    user = application.applicant_user or User.objects.filter(email=application.email).first()
    if user is None:
        first_name, last_name = _split_full_name(application.full_name)
        user = User.objects.create_user(
            email=application.email,
            password=None,
            username=_unique_username(application.email),
            first_name=first_name,
            last_name=last_name,
            is_active=True,
        )
        user.set_unusable_password()
        user.save(update_fields=["password"])
    role_name = application.invitation.intended_role if application.invitation_id else (get_membership_policy(application.fund).default_new_member_role if get_membership_policy(application.fund) else "Founder Member")
    role = _role_for_name(role_name)
    currency = get_base_currency()
    profile, _ = MemberProfile.objects.get_or_create(
        user=user,
        defaults={
            "membership_number": _next_membership_number(),
            "role": role,
            "phone": application.phone,
            "address": application.address,
            "next_of_kin": application.next_of_kin_name,
            "nominee_beneficiary": application.nominated_beneficiary_name,
            "date_joined_fund": timezone.localdate(),
            "status": MemberProfile.Status.APPROVED_NOT_ONBOARDED,
            "default_currency": currency,
        },
    )
    if not profile.membership_number:
        profile.membership_number = _next_membership_number()
    profile.role = role
    profile.phone = application.phone or profile.phone
    profile.address = application.address or profile.address
    profile.next_of_kin = application.next_of_kin_name or profile.next_of_kin
    profile.nominee_beneficiary = application.nominated_beneficiary_name or profile.nominee_beneficiary
    profile.date_joined_fund = profile.date_joined_fund or timezone.localdate()
    profile.status = MemberProfile.Status.APPROVED_NOT_ONBOARDED
    profile.default_currency = profile.default_currency or currency
    profile.save(update_fields=["membership_number", "role", "phone", "address", "next_of_kin", "nominee_beneficiary", "date_joined_fund", "status", "default_currency", "updated_at"])
    ensure_member_account(profile, application.fund, actor=actor, request=request)
    application.applicant_user = user
    application.converted_member = profile
    application.save(update_fields=["applicant_user", "converted_member", "updated_at"])
    assign_required_document_acknowledgements(profile, actor)
    checklist = create_onboarding_checklist(profile, application.fund, application=application, invitation=application.invitation, actor=actor, request=request)
    _set_application_status(
        application,
        MembershipApplication.Status.CONVERTED_TO_MEMBER,
        actor,
        ApplicationDecision.DecisionType.CONVERTED_TO_MEMBER,
        reason="Converted to member profile and member account.",
        request=request,
    )
    write_audit_log("application converted to member", application, actor=actor, request=request)
    refresh_onboarding_checklist(checklist, actor=actor, request=request)
    return profile


@transaction.atomic
def refresh_onboarding_checklist(checklist, actor=None, request=None, log_action=True):
    checklist = OnboardingChecklist.objects.select_for_update().select_related("member__user", "fund").get(pk=checklist.pk)
    member = checklist.member
    application = checklist.application
    required_documents = GovernanceDocument.objects.none()
    policy = get_membership_policy(checklist.fund)
    required_types = _required_acknowledgement_document_types(policy)
    if required_types:
        required_documents = GovernanceDocument.objects.filter(
            document_type__in=required_types,
            is_current=True,
            requires_acknowledgement=True,
        )
    required_acknowledgements = DocumentAcknowledgement.objects.filter(document__in=required_documents, member=member)
    required_count = required_documents.count()
    acknowledged_count = required_acknowledgements.filter(
        status__in=[DocumentAcknowledgement.Status.ACKNOWLEDGED, DocumentAcknowledgement.Status.WAIVED]
    ).count()
    before_state = serialize_instance(checklist)
    checklist.user_account_created = bool(member.user_id)
    checklist.profile_completed = bool(member.phone and member.address)
    checklist.source_of_funds_provided = bool(application and application.source_of_funds.strip())
    checklist.member_account_created = MemberAccount.objects.filter(member=member, fund=checklist.fund).exists()
    checklist.required_documents_assigned = required_count == 0 or required_acknowledgements.count() >= required_count
    checklist.required_documents_acknowledged = required_count == 0 or acknowledged_count >= required_count
    checklist.admin_review_completed = bool(application and application.status == MembershipApplication.Status.CONVERTED_TO_MEMBER)
    blockers = []
    checks = {
        "user account": checklist.user_account_created,
        "profile details": checklist.profile_completed,
        "source of funds": checklist.source_of_funds_provided,
        "member account": checklist.member_account_created,
        "required documents assigned": checklist.required_documents_assigned,
        "required documents acknowledged": checklist.required_documents_acknowledged,
        "initial contribution schedule": checklist.initial_contribution_schedule_created,
        "admin review": checklist.admin_review_completed,
    }
    for label, passed in checks.items():
        if not passed:
            blockers.append(label)
    if checklist.completed_at:
        checklist.onboarding_status = OnboardingChecklist.Status.COMPLETE
    elif blockers:
        checklist.onboarding_status = OnboardingChecklist.Status.BLOCKED if checklist.admin_review_completed else OnboardingChecklist.Status.IN_PROGRESS
    else:
        checklist.onboarding_status = OnboardingChecklist.Status.IN_PROGRESS
    checklist.blockers = ", ".join(blockers)
    checklist.save(
        update_fields=[
            "user_account_created",
            "profile_completed",
            "source_of_funds_provided",
            "member_account_created",
            "required_documents_assigned",
            "required_documents_acknowledged",
            "admin_review_completed",
            "onboarding_status",
            "blockers",
            "updated_at",
        ]
    )
    if log_action:
        write_audit_log("onboarding checklist refreshed", checklist, actor=actor, before_state=before_state, request=request)
    return checklist


@transaction.atomic
def mark_onboarding_complete(checklist, actor, reason=None, request=None):
    if not can_manage_onboarding_checklists(actor):
        raise PermissionDenied("You do not have permission to complete onboarding checklists.")
    checklist = refresh_onboarding_checklist(checklist, actor=actor, request=request, log_action=False)
    if checklist.blockers:
        if not is_founder_admin(actor) or not (reason or "").strip():
            raise ValidationError("Onboarding cannot be completed until required checks pass.")
    before_state = serialize_instance(checklist)
    checklist.onboarding_status = OnboardingChecklist.Status.COMPLETE
    checklist.completed_by = actor
    checklist.completed_at = timezone.now()
    checklist.save(update_fields=["onboarding_status", "completed_by", "completed_at", "updated_at"])
    member = checklist.member
    member.status = MemberProfile.Status.ACTIVE
    member.save(update_fields=["status", "updated_at"])
    write_audit_log("onboarding checklist completed", checklist, actor=actor, before_state=before_state, reason=reason, request=request)
    return checklist


@transaction.atomic
def expire_old_invitations(as_of_date):
    as_of = timezone.make_aware(datetime.combine(as_of_date, datetime.max.time())) if isinstance(as_of_date, date) and not isinstance(as_of_date, datetime) else as_of_date
    expired = []
    invitations = MemberInvitation.objects.select_for_update().filter(
        status__in=[MemberInvitation.Status.DRAFT, MemberInvitation.Status.SENT],
        expires_at__lt=as_of,
    )
    for invitation in invitations:
        before_state = serialize_instance(invitation)
        invitation.status = MemberInvitation.Status.EXPIRED
        invitation.save(update_fields=["status", "updated_at"])
        write_audit_log("invitation expired", invitation, before_state=before_state, reason=f"Expired as of {as_of_date}")
        expired.append(invitation)
    return expired


@transaction.atomic
def update_membership_policy(policy, actor, request=None, **changes):
    if not can_edit_membership_policy(actor):
        raise PermissionDenied("Only a Founder Admin can edit membership policy settings.")
    before_state = serialize_instance(policy)
    for field, value in changes.items():
        if hasattr(policy, field):
            setattr(policy, field, value)
    policy.save()
    write_audit_log("membership policy setting changed", policy, actor=actor, before_state=before_state, request=request)
    return policy


INVESTMENT_QUANTITY_QUANT = Decimal("0.000001")


def quantize_investment_quantity(value):
    return Decimal(value).quantize(INVESTMENT_QUANTITY_QUANT, rounding=ROUND_HALF_UP)


def investment_file_hash(file_obj):
    if file_obj is None:
        return ""
    position = None
    if hasattr(file_obj, "tell"):
        try:
            position = file_obj.tell()
        except (OSError, ValueError):
            position = None
    if hasattr(file_obj, "seek"):
        try:
            file_obj.seek(0)
        except (OSError, ValueError):
            pass
    digest = hashlib.sha256()
    if hasattr(file_obj, "chunks"):
        for chunk in file_obj.chunks():
            digest.update(chunk)
    else:
        data = file_obj.read()
        digest.update(data.encode("utf-8") if isinstance(data, str) else data)
    if hasattr(file_obj, "seek"):
        try:
            file_obj.seek(position or 0)
        except (OSError, ValueError):
            pass
    return digest.hexdigest()


def get_investment_policy(fund):
    from .pilot_read_only import read_default_or_create
    policy, _ = read_default_or_create(InvestmentPolicySetting, fund=fund)
    return policy


def update_investment_policy(policy, actor, request=None, **updates):
    if not can_edit_investment_policy(actor):
        raise PermissionDenied("Only a Founder Admin can edit investment policy settings.")
    before_state = serialize_instance(policy)
    for field_name, value in updates.items():
        if hasattr(policy, field_name):
            setattr(policy, field_name, value)
    policy.save()
    write_audit_log("investment policy changed", policy, actor=actor, before_state=before_state, request=request)
    return policy


def investment_reference(prefix):
    return f"{prefix}-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}"


PERCENT_QUANT = Decimal("0.0001")
RISK_OPEN_STATUSES = [
    InvestmentRiskCheck.Status.OPEN,
    InvestmentRiskCheck.Status.ACKNOWLEDGED,
    InvestmentRiskCheck.Status.ACCEPTED_EXCEPTION,
]


def quantize_percent(value):
    return Decimal(value).quantize(PERCENT_QUANT, rounding=ROUND_HALF_UP)


def _percent(numerator, denominator):
    numerator = Decimal(numerator or Decimal("0.00"))
    denominator = Decimal(denominator or Decimal("0.00"))
    if denominator <= Decimal("0.00"):
        return Decimal("100.0000") if numerator > Decimal("0.00") else Decimal("0.0000")
    return quantize_percent((numerator / denominator) * Decimal("100"))


def _actor_can_run_risk(actor):
    return actor is None or can_run_investment_risk_reviews(actor)


def _risk_threshold_for_asset(policy, asset):
    mapping = {
        InvestmentAsset.RiskRating.LOW: policy.stale_valuation_days_low_risk,
        InvestmentAsset.RiskRating.MEDIUM: policy.stale_valuation_days_medium_risk,
        InvestmentAsset.RiskRating.HIGH: policy.stale_valuation_days_high_risk,
        InvestmentAsset.RiskRating.CRITICAL: policy.stale_valuation_days_critical_risk,
    }
    return mapping.get(asset.risk_rating, policy.stale_valuation_days_medium_risk)


def _latest_approved_investment_valuation(asset, as_of_date=None):
    valuations = InvestmentValuation.objects.filter(asset=asset, status=InvestmentValuation.Status.APPROVED)
    if as_of_date is not None:
        valuations = valuations.filter(valuation_date__lte=as_of_date)
    return valuations.order_by("-valuation_date", "-created_at").first()


def _active_investment_holdings(fund):
    return InvestmentHolding.objects.filter(
        fund=fund,
        status=InvestmentHolding.Status.ACTIVE,
        quantity__gt=Decimal("0.000000"),
    ).select_related("asset", "currency")


def _holding_value_as_of(holding, as_of_date=None):
    valuation = _latest_approved_investment_valuation(holding.asset, as_of_date=as_of_date)
    if valuation is not None:
        return quantize_money(valuation.base_currency_value)
    return quantize_money(holding.base_currency_value)


def get_active_investment_risk_policy(fund):
    policy = InvestmentRiskPolicy.objects.filter(fund=fund, status=InvestmentRiskPolicy.Status.ACTIVE).order_by("-effective_date", "-created_at").first()
    if policy is not None:
        return policy
    from .pilot_read_only import is_external_read_only
    if is_external_read_only():
        return InvestmentRiskPolicy(fund=fund, status=InvestmentRiskPolicy.Status.ACTIVE, effective_date=timezone.localdate())
    policy = InvestmentRiskPolicy.objects.create(
        fund=fund,
        policy_reference=investment_reference("FPF-INV-RISK-POL"),
        status=InvestmentRiskPolicy.Status.ACTIVE,
        effective_date=timezone.localdate(),
        notes="Default investment risk policy created by system.",
    )
    write_audit_log("investment risk policy created", policy)
    write_audit_log("investment risk policy activated", policy)
    return policy


@transaction.atomic
def activate_investment_risk_policy(policy, actor, reason=None):
    if not can_manage_investment_risk_policy(actor):
        raise PermissionDenied("Only a Founder Admin can activate investment risk policy.")
    policy = InvestmentRiskPolicy.objects.select_for_update().select_related("fund").get(pk=policy.pk)
    if policy.status == InvestmentRiskPolicy.Status.ACTIVE:
        return policy
    now = timezone.now()
    for active_policy in InvestmentRiskPolicy.objects.select_for_update().filter(
        fund=policy.fund,
        status=InvestmentRiskPolicy.Status.ACTIVE,
    ).exclude(pk=policy.pk):
        before_state = serialize_instance(active_policy)
        active_policy.status = InvestmentRiskPolicy.Status.SUPERSEDED
        active_policy.save(update_fields=["status", "updated_at"])
        write_audit_log(
            "investment risk policy superseded",
            active_policy,
            actor=actor,
            before_state=before_state,
            reason=reason,
        )
    before_state = serialize_instance(policy)
    policy.status = InvestmentRiskPolicy.Status.ACTIVE
    policy.approved_by = actor
    policy.approved_at = now
    policy.effective_date = policy.effective_date or timezone.localdate()
    policy.save(update_fields=["status", "approved_by", "approved_at", "effective_date", "updated_at"])
    write_audit_log("investment risk policy activated", policy, actor=actor, before_state=before_state, reason=reason)
    return policy


def calculate_investment_allocation(fund, as_of_date=None):
    holdings = list(_active_investment_holdings(fund))
    asset_values = []
    portfolio_value = Decimal("0.00")
    for holding in holdings:
        value = _holding_value_as_of(holding, as_of_date=as_of_date)
        portfolio_value += value
        asset_values.append((holding.asset, holding, value))
    portfolio_value = quantize_money(portfolio_value)
    rows = []
    for asset, holding, value in asset_values:
        rows.append(
            {
                "asset": asset,
                "holding": holding,
                "value": value,
                "allocation_percent": _percent(value, portfolio_value),
            }
        )
    largest = max((row["allocation_percent"] for row in rows), default=Decimal("0.0000"))
    return {
        "portfolio_value": portfolio_value,
        "assets": rows,
        "largest_single_asset_allocation_percent": largest,
        "cash_liquidity_percent": calculate_cash_liquidity_percent(fund, as_of_date=as_of_date),
    }


def calculate_single_asset_allocation(asset, fund, as_of_date=None):
    holding = InvestmentHolding.objects.filter(asset=asset, fund=fund).first()
    if holding is None:
        return Decimal("0.0000")
    portfolio_value = calculate_portfolio_value(fund, as_of_date=as_of_date)
    return _percent(_holding_value_as_of(holding, as_of_date=as_of_date), portfolio_value)


def _exposure_percent(fund, predicate, as_of_date=None):
    holdings = list(_active_investment_holdings(fund))
    total = Decimal("0.00")
    exposed = Decimal("0.00")
    for holding in holdings:
        value = _holding_value_as_of(holding, as_of_date=as_of_date)
        total += value
        if predicate(holding.asset):
            exposed += value
    return _percent(exposed, total)


def calculate_high_risk_exposure(fund, as_of_date=None):
    return _exposure_percent(
        fund,
        lambda asset: asset.risk_rating in {InvestmentAsset.RiskRating.HIGH, InvestmentAsset.RiskRating.CRITICAL},
        as_of_date=as_of_date,
    )


def calculate_illiquid_exposure(fund, as_of_date=None):
    return _exposure_percent(
        fund,
        lambda asset: asset.liquidity_profile in {InvestmentAsset.LiquidityProfile.LONG_TERM, InvestmentAsset.LiquidityProfile.ILLIQUID},
        as_of_date=as_of_date,
    )


def calculate_private_investment_exposure(fund, as_of_date=None):
    return _exposure_percent(
        fund,
        lambda asset: asset.asset_type == InvestmentAsset.AssetType.PRIVATE_INVESTMENT,
        as_of_date=as_of_date,
    )


def calculate_crypto_exposure(fund, as_of_date=None):
    return _exposure_percent(
        fund,
        lambda asset: asset.asset_type == InvestmentAsset.AssetType.CRYPTO,
        as_of_date=as_of_date,
    )


def calculate_cash_liquidity_percent(fund, as_of_date=None):
    portfolio_value = calculate_portfolio_value(fund, as_of_date=as_of_date)
    nav = calculate_current_nav(fund)
    cash = quantize_money(nav - portfolio_value)
    if cash < Decimal("0.00"):
        cash = Decimal("0.00")
    return _percent(cash, nav)


def detect_missing_approved_valuations(fund):
    missing = []
    for holding in _active_investment_holdings(fund):
        if _latest_approved_investment_valuation(holding.asset) is None:
            missing.append(holding)
    return missing


def detect_stale_investment_valuations(fund, as_of_date=None):
    as_of_date = as_of_date or timezone.localdate()
    policy = get_active_investment_risk_policy(fund)
    stale = []
    for holding in _active_investment_holdings(fund):
        valuation = _latest_approved_investment_valuation(holding.asset, as_of_date=as_of_date)
        if valuation is None:
            continue
        age_days = (as_of_date - valuation.valuation_date).days
        threshold_days = _risk_threshold_for_asset(policy, holding.asset)
        if age_days > threshold_days:
            stale.append(
                {
                    "holding": holding,
                    "asset": holding.asset,
                    "valuation": valuation,
                    "age_days": age_days,
                    "threshold_days": threshold_days,
                }
            )
    return stale


def detect_missing_governance_approvals(fund):
    assets = InvestmentAsset.objects.filter(
        fund=fund,
        status__in=[InvestmentAsset.Status.ACTIVE, InvestmentAsset.Status.WATCHLIST],
        risk_rating__in=[InvestmentAsset.RiskRating.HIGH, InvestmentAsset.RiskRating.CRITICAL],
    )
    missing = []
    for asset in assets:
        has_decision = asset.decisions.filter(
            linked_governance_decision__status__in=[
                GovernanceDecision.Status.APPROVED,
                GovernanceDecision.Status.IMPLEMENTED,
            ],
        ).exists()
        if not has_decision:
            missing.append(asset)
    return missing


def _risk_check_has_valid_exception(risk_check, as_of_date=None):
    as_of_date = as_of_date or timezone.localdate()
    return risk_check.policy_exceptions.filter(
        status=InvestmentPolicyException.Status.APPROVED,
    ).filter(Q(expiry_date__isnull=True) | Q(expiry_date__gte=as_of_date)).exists()


def _suppressed_risk_status(risk_check, as_of_date=None):
    if risk_check and _risk_check_has_valid_exception(risk_check, as_of_date=as_of_date):
        return InvestmentRiskCheck.Status.ACCEPTED_EXCEPTION
    return InvestmentRiskCheck.Status.OPEN


def _risk_breach_amount(calculated_value, threshold_value, lower_is_breach=False):
    if calculated_value is None or threshold_value is None:
        return None
    calculated = Decimal(calculated_value)
    threshold = Decimal(threshold_value)
    if lower_is_breach:
        return quantize_percent(max(threshold - calculated, Decimal("0.0000")))
    return quantize_percent(max(calculated - threshold, Decimal("0.0000")))


def _exposure_severity(calculated_value, threshold_value, critical_margin=Decimal("10.0000"), lower_is_breach=False):
    breach = _risk_breach_amount(calculated_value, threshold_value, lower_is_breach=lower_is_breach)
    if breach is None or breach <= Decimal("0.0000"):
        return InvestmentRiskCheck.Severity.INFO
    if not lower_is_breach and Decimal(threshold_value or Decimal("0.0000")) == Decimal("0.0000"):
        return InvestmentRiskCheck.Severity.CRITICAL
    return InvestmentRiskCheck.Severity.HIGH


def create_or_update_investment_risk_check(
    *,
    fund,
    check_type,
    severity,
    description,
    actor=None,
    asset=None,
    holding=None,
    investment_transaction=None,
    investment_valuation=None,
    monthly_valuation=None,
    review=None,
    calculated_value=None,
    threshold_value=None,
    breach_amount=None,
    linked_governance_decision=None,
    request=None,
):
    filters = {
        "fund": fund,
        "check_type": check_type,
        "asset": asset,
        "holding": holding,
        "investment_transaction": investment_transaction,
        "investment_valuation": investment_valuation,
        "monthly_valuation": monthly_valuation,
        "status__in": RISK_OPEN_STATUSES,
    }
    risk_check = InvestmentRiskCheck.objects.filter(**filters).order_by("-created_at").first()
    if risk_check is None:
        risk_check = InvestmentRiskCheck.objects.create(
            check_reference=investment_reference("FPF-INV-RISK"),
            fund=fund,
            asset=asset,
            holding=holding,
            investment_transaction=investment_transaction,
            investment_valuation=investment_valuation,
            monthly_valuation=monthly_valuation,
            check_type=check_type,
            severity=severity,
            status=InvestmentRiskCheck.Status.OPEN,
            description=description,
            calculated_value=calculated_value,
            threshold_value=threshold_value,
            breach_amount=breach_amount,
            linked_governance_decision=linked_governance_decision,
        )
        write_audit_log("risk check created", risk_check, actor=actor, request=request)
    else:
        before_state = serialize_instance(risk_check)
        risk_check.severity = severity
        risk_check.description = description
        risk_check.calculated_value = calculated_value
        risk_check.threshold_value = threshold_value
        risk_check.breach_amount = breach_amount
        risk_check.detected_at = timezone.now()
        if linked_governance_decision is not None:
            risk_check.linked_governance_decision = linked_governance_decision
        if risk_check.status == InvestmentRiskCheck.Status.ACCEPTED_EXCEPTION and not _risk_check_has_valid_exception(risk_check):
            risk_check.status = InvestmentRiskCheck.Status.OPEN
        risk_check.save()
        write_audit_log("risk check updated", risk_check, actor=actor, before_state=before_state, request=request)
    if review is not None:
        risk_check.reviews.add(review)
    return risk_check


def _record_exposure_check(fund, check_type, calculated, threshold, description, actor=None, review=None, request=None, lower_is_breach=False):
    if lower_is_breach:
        breached = Decimal(calculated) < Decimal(threshold)
    else:
        breached = Decimal(calculated) > Decimal(threshold)
    if not breached:
        return None
    severity = _exposure_severity(calculated, threshold, lower_is_breach=lower_is_breach)
    return create_or_update_investment_risk_check(
        fund=fund,
        check_type=check_type,
        severity=severity,
        description=description,
        actor=actor,
        review=review,
        calculated_value=calculated,
        threshold_value=threshold,
        breach_amount=_risk_breach_amount(calculated, threshold, lower_is_breach=lower_is_breach),
        request=request,
    )


def detect_investment_policy_breaches(fund, actor=None, review=None, as_of_date=None, investment_transaction=None, monthly_valuation=None, request=None):
    if not _actor_can_run_risk(actor):
        raise PermissionDenied("You do not have permission to run investment risk checks.")
    as_of_date = as_of_date or timezone.localdate()
    policy = get_active_investment_risk_policy(fund)
    checks = []
    allocation = calculate_investment_allocation(fund, as_of_date=as_of_date)
    for row in allocation["assets"]:
        if row["allocation_percent"] > policy.maximum_single_asset_allocation_percent:
            checks.append(
                create_or_update_investment_risk_check(
                    fund=fund,
                    asset=row["asset"],
                    holding=row["holding"],
                    check_type=InvestmentRiskCheck.CheckType.SINGLE_ASSET_CONCENTRATION,
                    severity=_exposure_severity(row["allocation_percent"], policy.maximum_single_asset_allocation_percent),
                    description=f"{row['asset'].name} allocation is {row['allocation_percent']}%, above the single-asset limit.",
                    actor=actor,
                    review=review,
                    calculated_value=row["allocation_percent"],
                    threshold_value=policy.maximum_single_asset_allocation_percent,
                    breach_amount=_risk_breach_amount(row["allocation_percent"], policy.maximum_single_asset_allocation_percent),
                    request=request,
                )
            )
    exposure_checks = [
        _record_exposure_check(
            fund,
            InvestmentRiskCheck.CheckType.HIGH_RISK_EXPOSURE,
            calculate_high_risk_exposure(fund, as_of_date=as_of_date),
            policy.maximum_high_risk_allocation_percent,
            "High-risk investment exposure exceeds the active risk policy limit.",
            actor=actor,
            review=review,
            request=request,
        ),
        _record_exposure_check(
            fund,
            InvestmentRiskCheck.CheckType.ILLIQUID_EXPOSURE,
            calculate_illiquid_exposure(fund, as_of_date=as_of_date),
            policy.maximum_illiquid_allocation_percent,
            "Illiquid or long-term investment exposure exceeds the active risk policy limit.",
            actor=actor,
            review=review,
            request=request,
        ),
        _record_exposure_check(
            fund,
            InvestmentRiskCheck.CheckType.CRYPTO_EXPOSURE,
            calculate_crypto_exposure(fund, as_of_date=as_of_date),
            policy.maximum_crypto_allocation_percent,
            "Crypto exposure exceeds the active risk policy limit.",
            actor=actor,
            review=review,
            request=request,
        ),
        _record_exposure_check(
            fund,
            InvestmentRiskCheck.CheckType.PRIVATE_INVESTMENT_EXPOSURE,
            calculate_private_investment_exposure(fund, as_of_date=as_of_date),
            policy.maximum_private_investment_allocation_percent,
            "Private investment exposure exceeds the active risk policy limit.",
            actor=actor,
            review=review,
            request=request,
        ),
        _record_exposure_check(
            fund,
            InvestmentRiskCheck.CheckType.MINIMUM_CASH_LIQUIDITY,
            calculate_cash_liquidity_percent(fund, as_of_date=as_of_date),
            policy.minimum_cash_liquidity_percent,
            "Estimated cash liquidity is below the active risk policy minimum.",
            actor=actor,
            review=review,
            request=request,
            lower_is_breach=True,
        ),
    ]
    checks.extend([check for check in exposure_checks if check is not None])
    for holding in detect_missing_approved_valuations(fund):
        checks.append(
            create_or_update_investment_risk_check(
                fund=fund,
                asset=holding.asset,
                holding=holding,
                check_type=InvestmentRiskCheck.CheckType.MISSING_VALUATION,
                severity=InvestmentRiskCheck.Severity.HIGH,
                description=f"{holding.asset.name} has an active holding but no approved valuation.",
                actor=actor,
                review=review,
                monthly_valuation=monthly_valuation,
                request=request,
            )
        )
    for item in detect_stale_investment_valuations(fund, as_of_date=as_of_date):
        severity = InvestmentRiskCheck.Severity.CRITICAL if item["asset"].risk_rating == InvestmentAsset.RiskRating.CRITICAL else InvestmentRiskCheck.Severity.HIGH
        if item["asset"].risk_rating == InvestmentAsset.RiskRating.LOW:
            severity = InvestmentRiskCheck.Severity.WARNING
        checks.append(
            create_or_update_investment_risk_check(
                fund=fund,
                asset=item["asset"],
                holding=item["holding"],
                investment_valuation=item["valuation"],
                check_type=InvestmentRiskCheck.CheckType.STALE_VALUATION,
                severity=severity,
                description=f"{item['asset'].name} latest approved valuation is {item['age_days']} days old.",
                actor=actor,
                review=review,
                monthly_valuation=monthly_valuation,
                calculated_value=Decimal(item["age_days"]),
                threshold_value=Decimal(item["threshold_days"]),
                breach_amount=Decimal(item["age_days"] - item["threshold_days"]),
                request=request,
            )
        )
    if policy.require_governance_approval_for_high_risk_assets:
        for asset in detect_missing_governance_approvals(fund):
            checks.append(
                create_or_update_investment_risk_check(
                    fund=fund,
                    asset=asset,
                    check_type=InvestmentRiskCheck.CheckType.MISSING_GOVERNANCE_APPROVAL,
                    severity=InvestmentRiskCheck.Severity.CRITICAL if asset.risk_rating == InvestmentAsset.RiskRating.CRITICAL else InvestmentRiskCheck.Severity.HIGH,
                    description=f"{asset.name} is high-risk or critical and lacks an approved governance decision on record.",
                    actor=actor,
                    review=review,
                    request=request,
                )
            )
    investment_policy = get_investment_policy(fund)
    if investment_policy.require_evidence_for_transactions:
        transactions = InvestmentTransaction.objects.filter(
            fund=fund,
            status__in=[InvestmentTransaction.Status.PENDING_REVIEW, InvestmentTransaction.Status.APPROVED, InvestmentTransaction.Status.POSTED],
            evidence_file="",
        ).select_related("asset")
        for transaction_item in transactions:
            checks.append(
                create_or_update_investment_risk_check(
                    fund=fund,
                    asset=transaction_item.asset,
                    investment_transaction=transaction_item,
                    check_type=InvestmentRiskCheck.CheckType.MISSING_EVIDENCE,
                    severity=InvestmentRiskCheck.Severity.HIGH,
                    description=f"{transaction_item.transaction_reference} is missing required transaction evidence.",
                    actor=actor,
                    review=review,
                    request=request,
                )
            )
    if investment_policy.require_evidence_for_valuations:
        valuations = InvestmentValuation.objects.filter(
            fund=fund,
            status__in=[InvestmentValuation.Status.PENDING_REVIEW, InvestmentValuation.Status.APPROVED],
            evidence_file="",
        ).select_related("asset")
        for valuation in valuations:
            checks.append(
                create_or_update_investment_risk_check(
                    fund=fund,
                    asset=valuation.asset,
                    investment_valuation=valuation,
                    check_type=InvestmentRiskCheck.CheckType.MISSING_EVIDENCE,
                    severity=InvestmentRiskCheck.Severity.HIGH,
                    description=f"{valuation.valuation_reference} is missing required valuation evidence.",
                    actor=actor,
                    review=review,
                    request=request,
                )
            )
    for holding in InvestmentHolding.objects.filter(fund=fund, quantity__lt=Decimal("0.000000")).select_related("asset"):
        checks.append(
            create_or_update_investment_risk_check(
                fund=fund,
                asset=holding.asset,
                holding=holding,
                check_type=InvestmentRiskCheck.CheckType.NEGATIVE_HOLDING,
                severity=InvestmentRiskCheck.Severity.CRITICAL,
                description=f"{holding.asset.name} has a negative holding quantity.",
                actor=actor,
                review=review,
                request=request,
            )
        )
    pending_transactions = InvestmentTransaction.objects.filter(
        fund=fund,
        status__in=[InvestmentTransaction.Status.DRAFT, InvestmentTransaction.Status.PENDING_REVIEW, InvestmentTransaction.Status.APPROVED],
    ).select_related("asset")
    if investment_transaction is not None:
        pending_transactions = pending_transactions.filter(pk=investment_transaction.pk)
    for transaction_item in pending_transactions:
        checks.append(
            create_or_update_investment_risk_check(
                fund=fund,
                asset=transaction_item.asset,
                investment_transaction=transaction_item,
                check_type=InvestmentRiskCheck.CheckType.UNPOSTED_TRANSACTION,
                severity=InvestmentRiskCheck.Severity.INFO,
                description=f"{transaction_item.transaction_reference} is not yet posted.",
                actor=actor,
                review=review,
                request=request,
            )
        )
    manual_valuations = InvestmentValuation.objects.filter(
        fund=fund,
        status=InvestmentValuation.Status.APPROVED,
        valuation_type__in=[InvestmentValuation.ValuationType.DIRECTOR_ESTIMATE, InvestmentValuation.ValuationType.OTHER],
    ).select_related("asset")
    for valuation in manual_valuations:
        checks.append(
            create_or_update_investment_risk_check(
                fund=fund,
                asset=valuation.asset,
                investment_valuation=valuation,
                check_type=InvestmentRiskCheck.CheckType.MANUAL_VALUATION_REVIEW,
                severity=InvestmentRiskCheck.Severity.WARNING,
                description=f"{valuation.valuation_reference} uses a manual valuation basis and should be reviewed.",
                actor=actor,
                review=review,
                request=request,
            )
        )
    if investment_transaction is not None and investment_transaction.transaction_type == InvestmentTransaction.TransactionType.BUY:
        current_allocation = calculate_single_asset_allocation(investment_transaction.asset, fund, as_of_date=as_of_date)
        portfolio_value = calculate_portfolio_value(fund, as_of_date=as_of_date)
        projected_asset_value = quantize_money((portfolio_value * current_allocation / Decimal("100")) + investment_transaction.base_currency_amount)
        projected_portfolio = quantize_money(portfolio_value + investment_transaction.base_currency_amount)
        projected_allocation = _percent(projected_asset_value, projected_portfolio)
        if projected_allocation > policy.maximum_single_asset_allocation_percent:
            checks.append(
                create_or_update_investment_risk_check(
                    fund=fund,
                    asset=investment_transaction.asset,
                    investment_transaction=investment_transaction,
                    check_type=InvestmentRiskCheck.CheckType.SINGLE_ASSET_CONCENTRATION,
                    severity=_exposure_severity(projected_allocation, policy.maximum_single_asset_allocation_percent),
                    description=f"Posting {investment_transaction.transaction_reference} would take {investment_transaction.asset.name} to {projected_allocation}% allocation.",
                    actor=actor,
                    review=review,
                    calculated_value=projected_allocation,
                    threshold_value=policy.maximum_single_asset_allocation_percent,
                    breach_amount=_risk_breach_amount(projected_allocation, policy.maximum_single_asset_allocation_percent),
                    request=request,
                )
            )
    return checks


def _active_risk_qs(fund):
    return InvestmentRiskCheck.objects.filter(
        fund=fund,
        status__in=[InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED],
    )


def unresolved_blocking_investment_risks(fund, monthly_valuation=None, investment_transaction=None):
    risks = _active_risk_qs(fund).filter(severity=InvestmentRiskCheck.Severity.CRITICAL)
    if monthly_valuation is not None:
        risks = risks.filter(Q(monthly_valuation=monthly_valuation) | Q(monthly_valuation__isnull=True))
    if investment_transaction is not None:
        risks = risks.filter(Q(investment_transaction=investment_transaction) | Q(investment_transaction__isnull=True))
    return [risk for risk in risks if not _risk_check_has_valid_exception(risk)]


@transaction.atomic
def run_investment_risk_review(fund, actor=None, review_type="ad_hoc", monthly_valuation=None, investment_transaction=None, as_of_date=None, request=None):
    if not _actor_can_run_risk(actor):
        raise PermissionDenied("You do not have permission to run investment risk reviews.")
    review = InvestmentRiskReview.objects.create(
        review_reference=investment_reference("FPF-INV-RISK-REV"),
        fund=fund,
        review_date=as_of_date or timezone.localdate(),
        review_type=review_type,
        status=InvestmentRiskReview.Status.RUNNING,
        reviewed_by=actor if getattr(actor, "is_authenticated", False) else None,
        started_at=timezone.now(),
        linked_monthly_valuation=monthly_valuation,
        linked_investment_transaction=investment_transaction,
    )
    try:
        checks = detect_investment_policy_breaches(
            fund,
            actor=actor,
            review=review,
            as_of_date=as_of_date,
            investment_transaction=investment_transaction,
            monthly_valuation=monthly_valuation,
            request=request,
        )
        open_checks = [
            check
            for check in set(checks)
            if check.status in {InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED}
            and not _risk_check_has_valid_exception(check, as_of_date=as_of_date)
        ]
        review.total_checks = len(set(checks))
        review.open_warnings = sum(1 for check in open_checks if check.severity == InvestmentRiskCheck.Severity.WARNING)
        review.open_high = sum(1 for check in open_checks if check.severity == InvestmentRiskCheck.Severity.HIGH)
        review.open_critical = sum(1 for check in open_checks if check.severity == InvestmentRiskCheck.Severity.CRITICAL)
        review.summary = (
            f"{review.total_checks} check(s), {review.open_warnings} warning(s), "
            f"{review.open_high} high risk(s), {review.open_critical} critical risk(s)."
        )
        review.status = InvestmentRiskReview.Status.COMPLETED
        review.completed_at = timezone.now()
        review.save()
        write_audit_log("investment risk review run", review, actor=actor, request=request)
        return review
    except Exception as exc:
        before_state = serialize_instance(review)
        review.status = InvestmentRiskReview.Status.FAILED
        review.summary = str(exc)
        review.completed_at = timezone.now()
        review.save(update_fields=["status", "summary", "completed_at", "updated_at"])
        write_audit_log("investment risk review failed", review, actor=actor, before_state=before_state, reason=str(exc), request=request)
        raise


@transaction.atomic
def approve_investment_risk_review(review, actor, reason=None, request=None):
    if not can_approve_investment_risk_reviews(actor):
        raise PermissionDenied("Only a Founder Admin can approve investment risk reviews.")
    review = InvestmentRiskReview.objects.select_for_update().get(pk=review.pk)
    if review.status != InvestmentRiskReview.Status.COMPLETED:
        raise ValidationError("Only completed investment risk reviews can be approved.")
    before_state = serialize_instance(review)
    review.status = InvestmentRiskReview.Status.APPROVED
    review.approved_by = actor
    review.approved_at = timezone.now()
    if reason:
        review.notes = reason
    review.save(update_fields=["status", "approved_by", "approved_at", "notes", "updated_at"])
    write_audit_log("investment risk review approved", review, actor=actor, before_state=before_state, reason=reason, request=request)
    return review


@transaction.atomic
def resolve_investment_risk_check(risk_check, actor, notes, request=None):
    if not can_resolve_investment_risks(actor):
        raise PermissionDenied("You do not have permission to resolve investment risk checks.")
    if not (notes or "").strip():
        raise ValidationError("Resolving an investment risk check requires notes.")
    risk_check = InvestmentRiskCheck.objects.select_for_update().get(pk=risk_check.pk)
    before_state = serialize_instance(risk_check)
    risk_check.status = InvestmentRiskCheck.Status.RESOLVED
    risk_check.resolved_by = actor
    risk_check.resolved_at = timezone.now()
    risk_check.resolution_notes = notes
    risk_check.save(update_fields=["status", "resolved_by", "resolved_at", "resolution_notes", "updated_at"])
    write_audit_log("risk check resolved", risk_check, actor=actor, before_state=before_state, reason=notes, request=request)
    return risk_check


def _exception_requires_governance(risk_check):
    policy = get_active_investment_risk_policy(risk_check.fund)
    if policy.require_governance_approval_for_policy_breach:
        return True
    if risk_check.check_type == InvestmentRiskCheck.CheckType.ILLIQUID_EXPOSURE:
        return policy.require_governance_approval_for_illiquid_assets
    if risk_check.check_type == InvestmentRiskCheck.CheckType.MISSING_GOVERNANCE_APPROVAL:
        return policy.require_governance_approval_for_high_risk_assets
    return False


def _validate_exception_governance(risk_check, governance_decision):
    if _exception_requires_governance(risk_check) and not _approved_governance(governance_decision):
        raise ValidationError("An approved governance decision is required for this policy exception.")


@transaction.atomic
def request_investment_policy_exception(risk_check, actor, reason, mitigation_plan, expiry_date=None, exception_type=None, governance_decision=None, request=None):
    if not can_request_investment_policy_exceptions(actor):
        raise PermissionDenied("You do not have permission to request investment policy exceptions.")
    if not (reason or "").strip():
        raise ValidationError("Requesting an exception requires a reason.")
    risk_check = InvestmentRiskCheck.objects.select_related("fund", "asset", "investment_transaction", "monthly_valuation").get(pk=risk_check.pk)
    exception = InvestmentPolicyException.objects.create(
        exception_reference=investment_reference("FPF-INV-RISK-EXC"),
        fund=risk_check.fund,
        risk_check=risk_check,
        asset=risk_check.asset,
        investment_transaction=risk_check.investment_transaction,
        monthly_valuation=risk_check.monthly_valuation,
        exception_type=exception_type or InvestmentPolicyException.ExceptionType.TEMPORARY_EXCEPTION,
        reason=reason,
        mitigation_plan=mitigation_plan,
        expiry_date=expiry_date,
        requested_by=actor,
        linked_governance_decision=governance_decision,
    )
    write_audit_log("policy exception requested", exception, actor=actor, reason=reason, request=request)
    return exception


@transaction.atomic
def approve_investment_policy_exception(exception, actor, reason=None, governance_decision=None, request=None):
    if not can_approve_investment_policy_exceptions(actor):
        raise PermissionDenied("Only a Founder Admin can approve investment policy exceptions.")
    exception = InvestmentPolicyException.objects.select_for_update().select_related("risk_check").get(pk=exception.pk)
    if exception.status != InvestmentPolicyException.Status.REQUESTED:
        raise ValidationError("Only requested investment policy exceptions can be approved.")
    governance_decision = governance_decision or exception.linked_governance_decision
    _validate_exception_governance(exception.risk_check, governance_decision)
    before_state = serialize_instance(exception)
    exception.status = InvestmentPolicyException.Status.APPROVED
    exception.approved_by = actor
    exception.approved_at = timezone.now()
    exception.linked_governance_decision = governance_decision
    exception.save(update_fields=["status", "approved_by", "approved_at", "linked_governance_decision", "updated_at"])
    risk_before = serialize_instance(exception.risk_check)
    exception.risk_check.status = InvestmentRiskCheck.Status.ACCEPTED_EXCEPTION
    exception.risk_check.accepted_by = actor
    exception.risk_check.accepted_at = timezone.now()
    exception.risk_check.acceptance_reason = reason or exception.reason
    exception.risk_check.linked_governance_decision = governance_decision
    exception.risk_check.save(update_fields=["status", "accepted_by", "accepted_at", "acceptance_reason", "linked_governance_decision", "updated_at"])
    write_audit_log("policy exception approved", exception, actor=actor, before_state=before_state, reason=reason, request=request)
    write_audit_log("risk check accepted as exception", exception.risk_check, actor=actor, before_state=risk_before, reason=reason or exception.reason, request=request)
    if governance_decision is not None:
        write_audit_log("governance decision linked to exception", exception, actor=actor, reason=str(governance_decision.pk), request=request)
    return exception


@transaction.atomic
def reject_investment_policy_exception(exception, actor, reason, request=None):
    if not can_approve_investment_policy_exceptions(actor):
        raise PermissionDenied("Only a Founder Admin can reject investment policy exceptions.")
    if not (reason or "").strip():
        raise ValidationError("Rejecting an exception requires a reason.")
    exception = InvestmentPolicyException.objects.select_for_update().get(pk=exception.pk)
    if exception.status != InvestmentPolicyException.Status.REQUESTED:
        raise ValidationError("Only requested investment policy exceptions can be rejected.")
    before_state = serialize_instance(exception)
    exception.status = InvestmentPolicyException.Status.REJECTED
    exception.rejected_by = actor
    exception.rejected_at = timezone.now()
    exception.rejection_reason = reason
    exception.save(update_fields=["status", "rejected_by", "rejected_at", "rejection_reason", "updated_at"])
    write_audit_log("policy exception rejected", exception, actor=actor, before_state=before_state, reason=reason, request=request)
    return exception


@transaction.atomic
def accept_investment_risk_exception(risk_check, actor, reason, governance_decision=None, expiry_date=None, request=None):
    if not can_accept_investment_risks(actor):
        raise PermissionDenied("Only a Founder Admin can accept investment risk exceptions.")
    if not (reason or "").strip():
        raise ValidationError("Accepting a risk exception requires a reason.")
    risk_check = InvestmentRiskCheck.objects.select_related("fund").get(pk=risk_check.pk)
    _validate_exception_governance(risk_check, governance_decision)
    exception = InvestmentPolicyException.objects.create(
        exception_reference=investment_reference("FPF-INV-RISK-EXC"),
        fund=risk_check.fund,
        risk_check=risk_check,
        asset=risk_check.asset,
        investment_transaction=risk_check.investment_transaction,
        monthly_valuation=risk_check.monthly_valuation,
        exception_type=InvestmentPolicyException.ExceptionType.GOVERNANCE_APPROVED_EXCEPTION if governance_decision else InvestmentPolicyException.ExceptionType.TEMPORARY_EXCEPTION,
        status=InvestmentPolicyException.Status.APPROVED,
        reason=reason,
        mitigation_plan="Accepted directly by Founder Admin.",
        expiry_date=expiry_date,
        requested_by=actor,
        approved_by=actor,
        approved_at=timezone.now(),
        linked_governance_decision=governance_decision,
    )
    risk_before = serialize_instance(risk_check)
    risk_check.status = InvestmentRiskCheck.Status.ACCEPTED_EXCEPTION
    risk_check.accepted_by = actor
    risk_check.accepted_at = timezone.now()
    risk_check.acceptance_reason = reason
    risk_check.linked_governance_decision = governance_decision
    risk_check.save(update_fields=["status", "accepted_by", "accepted_at", "acceptance_reason", "linked_governance_decision", "updated_at"])
    write_audit_log("risk check accepted as exception", risk_check, actor=actor, before_state=risk_before, reason=reason, request=request)
    write_audit_log("policy exception approved", exception, actor=actor, reason=reason, request=request)
    return exception


@transaction.atomic
def expire_investment_policy_exceptions(as_of_date):
    expired = []
    exceptions = InvestmentPolicyException.objects.select_for_update().filter(
        status=InvestmentPolicyException.Status.APPROVED,
        expiry_date__isnull=False,
        expiry_date__lt=as_of_date,
    ).select_related("risk_check")
    for exception in exceptions:
        before_state = serialize_instance(exception)
        exception.status = InvestmentPolicyException.Status.EXPIRED
        exception.save(update_fields=["status", "updated_at"])
        write_audit_log("policy exception expired", exception, before_state=before_state, reason=str(as_of_date))
        risk_check = exception.risk_check
        if risk_check.status == InvestmentRiskCheck.Status.ACCEPTED_EXCEPTION and not _risk_check_has_valid_exception(risk_check, as_of_date=as_of_date):
            risk_before = serialize_instance(risk_check)
            risk_check.status = InvestmentRiskCheck.Status.OPEN
            risk_check.save(update_fields=["status", "updated_at"])
            write_audit_log("risk check updated", risk_check, before_state=risk_before, reason="Accepted exception expired.")
        expired.append(exception)
    return expired


def _performance_decision(period, decision_type, actor=None, previous_status="", new_status="", reason="", notes=""):
    return PerformanceReportDecision.objects.create(
        performance_period=period,
        decision_type=decision_type,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        previous_status=previous_status or "",
        new_status=new_status or "",
        reason=reason or "",
        notes=notes or "",
    )


def _posted_ledger_transactions(fund, start_date, end_date):
    return LedgerTransaction.objects.filter(
        fund=fund,
        status=LedgerTransaction.Status.POSTED,
        transaction_date__range=(start_date, end_date),
    )


def _sum_signed_transactions(queryset):
    total = Decimal("0.00")
    for ledger_transaction in queryset:
        total += ledger_transaction.signed_base_amount()
    return quantize_money(total)


def _sum_abs_transactions(queryset):
    return quantize_money(abs(_sum_signed_transactions(queryset)))


def _performance_warning(period, warning_type, severity, message, linked_asset=None, linked_member=None, linked_monthly_valuation=None):
    return PerformanceDataWarning.objects.create(
        performance_period=period,
        warning_type=warning_type,
        severity=severity,
        message=message,
        linked_asset=linked_asset,
        linked_member=linked_member,
        linked_monthly_valuation=linked_monthly_valuation,
    )


def get_opening_closing_monthly_valuations(fund, start_date, end_date):
    closed = MonthlyValuation.objects.filter(
        fund=fund,
        close_status=MonthlyValuation.CloseStatus.CLOSED,
    )
    opening = closed.filter(period_end__lte=start_date).order_by("-period_end", "-created_at").first()
    closing = closed.filter(period_end__lte=end_date).order_by("-period_end", "-created_at").first()
    return opening, closing


def get_unit_price_return(fund, start_date, end_date):
    opening, closing = get_opening_closing_monthly_valuations(fund, start_date, end_date)
    if not opening or not closing or opening.closing_unit_price <= Decimal("0.000000"):
        return None, None, None
    return (
        opening.closing_unit_price,
        closing.closing_unit_price,
        quantize_percent(((closing.closing_unit_price - opening.closing_unit_price) / opening.closing_unit_price) * Decimal("100")),
    )


def _valuation_value_for_asset(asset, as_of_date):
    valuation = (
        InvestmentValuation.objects.filter(
            asset=asset,
            status=InvestmentValuation.Status.APPROVED,
            valuation_date__lte=as_of_date,
        )
        .order_by("-valuation_date", "-created_at")
        .first()
    )
    return valuation, quantize_money(valuation.base_currency_value) if valuation else Decimal("0.00")


def get_asset_opening_closing_values(asset, start_date, end_date, opening_monthly_valuation=None, closing_monthly_valuation=None):
    opening_snapshot = None
    closing_snapshot = None
    if opening_monthly_valuation is not None:
        opening_snapshot = InvestmentMonthlySnapshot.objects.filter(
            monthly_valuation=opening_monthly_valuation,
            asset=asset,
        ).select_related("valuation").first()
    if closing_monthly_valuation is not None:
        closing_snapshot = InvestmentMonthlySnapshot.objects.filter(
            monthly_valuation=closing_monthly_valuation,
            asset=asset,
        ).select_related("valuation").first()
    opening_valuation = opening_snapshot.valuation if opening_snapshot else None
    closing_valuation = closing_snapshot.valuation if closing_snapshot else None
    opening_value = quantize_money(opening_snapshot.base_currency_value) if opening_snapshot else Decimal("0.00")
    closing_value = quantize_money(closing_snapshot.base_currency_value) if closing_snapshot else Decimal("0.00")
    if opening_snapshot is None:
        opening_valuation, opening_value = _valuation_value_for_asset(asset, start_date)
    if closing_snapshot is None:
        closing_valuation, closing_value = _valuation_value_for_asset(asset, end_date)
    return {
        "opening_snapshot": opening_snapshot,
        "closing_snapshot": closing_snapshot,
        "opening_valuation": opening_valuation,
        "closing_valuation": closing_valuation,
        "opening_value": opening_value,
        "closing_value": closing_value,
    }


@transaction.atomic
def create_performance_period(fund, actor, period_type, start_date, end_date, notes=None, request=None):
    if not can_manage_performance(actor):
        raise PermissionDenied("You do not have permission to create performance periods.")
    period = PortfolioPerformancePeriod.objects.create(
        period_reference=investment_reference("FPF-PERF"),
        fund=fund,
        period_type=period_type,
        start_date=start_date,
        end_date=end_date,
        status=PortfolioPerformancePeriod.Status.DRAFT,
        notes=notes or "",
        created_by=actor,
    )
    _performance_decision(
        period,
        PerformanceReportDecision.DecisionType.CREATED,
        actor=actor,
        new_status=period.status,
        notes=notes or "",
    )
    write_audit_log("performance period created", period, actor=actor, request=request)
    return period


def _period_asset_queryset(period):
    asset_ids = set(
        InvestmentTransaction.objects.filter(
            fund=period.fund,
            transaction_date__range=(period.start_date, period.end_date),
        ).values_list("asset_id", flat=True)
    )
    asset_ids.update(
        InvestmentMonthlySnapshot.objects.filter(
            monthly_valuation__fund=period.fund,
            monthly_valuation__period_end__lte=period.end_date,
        ).values_list("asset_id", flat=True)
    )
    asset_ids.update(InvestmentHolding.objects.filter(fund=period.fund).values_list("asset_id", flat=True))
    return InvestmentAsset.objects.filter(fund=period.fund, pk__in=asset_ids).select_related("currency")


def calculate_asset_performance(period, asset, actor=None):
    opening_monthly, closing_monthly = get_opening_closing_monthly_valuations(period.fund, period.start_date, period.end_date)
    values = get_asset_opening_closing_values(asset, period.start_date, period.end_date, opening_monthly, closing_monthly)
    transactions = InvestmentTransaction.objects.filter(
        fund=period.fund,
        asset=asset,
        status=InvestmentTransaction.Status.POSTED,
        transaction_date__range=(period.start_date, period.end_date),
    )
    net_buys = quantize_money(transactions.filter(transaction_type=InvestmentTransaction.TransactionType.BUY).aggregate(total=Sum("base_currency_amount")).get("total") or Decimal("0.00"))
    net_sells = quantize_money(transactions.filter(transaction_type=InvestmentTransaction.TransactionType.SELL).aggregate(total=Sum("base_currency_amount")).get("total") or Decimal("0.00"))
    income = quantize_money(transactions.filter(transaction_type=InvestmentTransaction.TransactionType.INCOME).aggregate(total=Sum("base_currency_amount")).get("total") or Decimal("0.00"))
    fees = quantize_money(transactions.filter(transaction_type=InvestmentTransaction.TransactionType.FEE).aggregate(total=Sum("base_currency_amount")).get("total") or Decimal("0.00"))
    opening_value = values["opening_value"]
    closing_value = values["closing_value"]
    unrealised = quantize_money(closing_value - opening_value - net_buys + net_sells)
    total_return = quantize_money(unrealised + income - fees)
    invested_base = opening_value + net_buys
    simple_return = quantize_percent((total_return / invested_base) * Decimal("100")) if invested_base > Decimal("0.00") else Decimal("0.0000")
    data_quality = AssetPerformanceRecord.DataQuality.COMPLETE
    notes = ""
    if values["opening_snapshot"] is None or values["closing_snapshot"] is None:
        data_quality = AssetPerformanceRecord.DataQuality.ESTIMATED
        notes = "Approved valuation fallback used because a monthly investment snapshot was missing."
    if values["opening_valuation"] is None and opening_value == Decimal("0.00"):
        data_quality = AssetPerformanceRecord.DataQuality.MISSING_OPENING
        _performance_warning(
            period,
            PerformanceDataWarning.WarningType.MISSING_ASSET_OPENING_VALUATION,
            PerformanceDataWarning.Severity.WARNING,
            f"{asset.name} is missing an approved opening valuation.",
            linked_asset=asset,
        )
    if values["closing_valuation"] is None and closing_value == Decimal("0.00"):
        data_quality = AssetPerformanceRecord.DataQuality.MISSING_CLOSING
        _performance_warning(
            period,
            PerformanceDataWarning.WarningType.MISSING_ASSET_CLOSING_VALUATION,
            PerformanceDataWarning.Severity.WARNING,
            f"{asset.name} is missing an approved closing valuation.",
            linked_asset=asset,
        )
    record, _ = AssetPerformanceRecord.objects.update_or_create(
        performance_period=period,
        asset=asset,
        defaults={
            "opening_value": opening_value,
            "closing_value": closing_value,
            "net_buys": net_buys,
            "net_sells": net_sells,
            "income": income,
            "fees": fees,
            "realised_gain_loss": Decimal("0.00"),
            "unrealised_gain_loss": unrealised,
            "total_return_amount": total_return,
            "simple_return_percent": simple_return,
            "allocation_start_percent": _percent(opening_value, period.opening_nav),
            "allocation_end_percent": _percent(closing_value, period.closing_nav),
            "contribution_to_return_percent": _percent(total_return, period.total_return_amount) if period.total_return_amount != Decimal("0.00") else None,
            "valuation_start": values["opening_valuation"],
            "valuation_end": values["closing_valuation"],
            "holding_start_snapshot": values["opening_snapshot"],
            "holding_end_snapshot": values["closing_snapshot"],
            "data_quality": data_quality,
            "notes": notes,
        },
    )
    write_audit_log("asset performance calculated", record, actor=actor)
    return record


def _member_snapshot_for_valuation(member, valuation):
    if valuation is None:
        return None
    return MemberMonthlySnapshot.objects.filter(member=member, monthly_valuation=valuation).first()


def calculate_member_performance_summary(period, member, actor=None):
    opening_monthly, closing_monthly = get_opening_closing_monthly_valuations(period.fund, period.start_date, period.end_date)
    opening_snapshot = _member_snapshot_for_valuation(member, opening_monthly)
    closing_snapshot = _member_snapshot_for_valuation(member, closing_monthly)
    data_quality = MemberPerformanceSummary.DataQuality.COMPLETE
    if opening_snapshot is None or closing_snapshot is None:
        data_quality = MemberPerformanceSummary.DataQuality.MISSING_SNAPSHOT
        _performance_warning(
            period,
            PerformanceDataWarning.WarningType.MISSING_MEMBER_SNAPSHOT,
            PerformanceDataWarning.Severity.WARNING,
            f"{member} is missing an opening or closing member monthly snapshot.",
            linked_member=member,
        )
    ledger = _posted_ledger_transactions(period.fund, period.start_date, period.end_date).filter(member=member)
    contributions = quantize_money(ledger.filter(transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION).aggregate(total=Sum("base_amount")).get("total") or Decimal("0.00"))
    withdrawals = _sum_abs_transactions(ledger.filter(transaction_type=LedgerTransaction.TransactionType.WITHDRAWAL))
    opening_value = opening_snapshot.closing_value if opening_snapshot else Decimal("0.00")
    closing_value = closing_snapshot.closing_value if closing_snapshot else Decimal("0.00")
    opening_units = opening_snapshot.closing_units if opening_snapshot else Decimal("0.000000")
    closing_units = closing_snapshot.closing_units if closing_snapshot else Decimal("0.000000")
    cashflow = quantize_money(contributions - withdrawals)
    estimated_gain_loss = quantize_money(closing_value - opening_value - cashflow)
    summary, _ = MemberPerformanceSummary.objects.update_or_create(
        performance_period=period,
        member=member,
        defaults={
            "opening_units": opening_units,
            "closing_units": closing_units,
            "opening_value": opening_value,
            "closing_value": closing_value,
            "contributions": contributions,
            "withdrawals": withdrawals,
            "net_member_cashflow": cashflow,
            "estimated_member_gain_loss": estimated_gain_loss,
            "unit_price_start": period.unit_price_start or Decimal("1.000000"),
            "unit_price_end": period.unit_price_end or Decimal("1.000000"),
            "unit_price_return_percent": period.unit_price_return_percent or Decimal("0.0000"),
            "data_quality": data_quality,
            "member_visible": False,
            "notes": "Informational only. Not tax advice.",
        },
    )
    write_audit_log("member performance calculated", summary, actor=actor)
    return summary


def calculate_all_member_performance_summaries(period, actor=None):
    member_ids = set(MemberAccount.objects.filter(fund=period.fund).values_list("member_id", flat=True))
    member_ids.update(MemberMonthlySnapshot.objects.filter(fund=period.fund).values_list("member_id", flat=True))
    member_ids.update(LedgerTransaction.objects.filter(fund=period.fund, member__isnull=False).values_list("member_id", flat=True))
    summaries = []
    for member in MemberProfile.objects.filter(pk__in=member_ids).select_related("user", "role"):
        summaries.append(calculate_member_performance_summary(period, member, actor=actor))
    return summaries


def _performance_period_warning_scan(period, opening_monthly, closing_monthly):
    if opening_monthly is None:
        _performance_warning(
            period,
            PerformanceDataWarning.WarningType.MISSING_OPENING_MONTHLY_VALUATION,
            PerformanceDataWarning.Severity.CRITICAL,
            "No closed opening monthly valuation was available at or before the performance start date.",
        )
    if closing_monthly is None:
        _performance_warning(
            period,
            PerformanceDataWarning.WarningType.MISSING_CLOSING_MONTHLY_VALUATION,
            PerformanceDataWarning.Severity.CRITICAL,
            "No closed closing monthly valuation was available at or before the performance end date.",
        )
    unposted = InvestmentTransaction.objects.filter(
        fund=period.fund,
        transaction_date__range=(period.start_date, period.end_date),
        status__in=[InvestmentTransaction.Status.DRAFT, InvestmentTransaction.Status.PENDING_REVIEW, InvestmentTransaction.Status.APPROVED],
    ).count()
    if unposted:
        _performance_warning(
            period,
            PerformanceDataWarning.WarningType.UNPOSTED_INVESTMENT_TRANSACTIONS,
            PerformanceDataWarning.Severity.WARNING,
            f"{unposted} unposted investment transaction(s) exist in the reporting period.",
        )
    critical_risks = [
        risk
        for risk in _active_risk_qs(period.fund).filter(severity=InvestmentRiskCheck.Severity.CRITICAL)
        if not _risk_check_has_valid_exception(risk, as_of_date=period.end_date)
    ]
    if critical_risks:
        _performance_warning(
            period,
            PerformanceDataWarning.WarningType.UNRESOLVED_CRITICAL_INVESTMENT_RISK,
            PerformanceDataWarning.Severity.CRITICAL,
            f"{len(critical_risks)} unresolved critical investment risk(s) existed when the report was calculated.",
        )
    unpublished_statements = MemberMonthlyStatement.objects.filter(
        fund=period.fund,
        monthly_valuation__period_end__range=(period.start_date, period.end_date),
    ).exclude(status=MemberMonthlyStatement.Status.PUBLISHED).count()
    if unpublished_statements:
        _performance_warning(
            period,
            PerformanceDataWarning.WarningType.UNPUBLISHED_STATEMENTS,
            PerformanceDataWarning.Severity.INFO,
            f"{unpublished_statements} member statement(s) in the period are not published.",
        )
    reopened = MonthlyValuation.objects.filter(
        fund=period.fund,
        period_end__range=(period.start_date, period.end_date),
        close_status=MonthlyValuation.CloseStatus.REOPENED,
    ).first()
    if reopened:
        _performance_warning(
            period,
            PerformanceDataWarning.WarningType.REOPENED_MONTH_INVOLVED,
            PerformanceDataWarning.Severity.HIGH,
            "A reopened month exists in the reporting period.",
            linked_monthly_valuation=reopened,
        )


@transaction.atomic
def calculate_portfolio_performance(period, actor):
    if not can_manage_performance(actor):
        raise PermissionDenied("You do not have permission to calculate performance reports.")
    period = PortfolioPerformancePeriod.objects.select_for_update().select_related("fund").get(pk=period.pk)
    if period.status == PortfolioPerformancePeriod.Status.PUBLISHED:
        raise ValidationError("Published performance periods cannot be silently recalculated.")
    if period.status == PortfolioPerformancePeriod.Status.ARCHIVED:
        raise ValidationError("Archived performance periods cannot be recalculated.")
    before_state = serialize_instance(period)
    previous_status = period.status
    AssetPerformanceRecord.objects.filter(performance_period=period).delete()
    MemberPerformanceSummary.objects.filter(performance_period=period).delete()
    PerformanceDataWarning.objects.filter(performance_period=period).delete()
    opening_monthly, closing_monthly = get_opening_closing_monthly_valuations(period.fund, period.start_date, period.end_date)
    ledger = _posted_ledger_transactions(period.fund, period.start_date, period.end_date)
    net_contributions = quantize_money(ledger.filter(transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION).aggregate(total=Sum("base_amount")).get("total") or Decimal("0.00"))
    net_withdrawals = _sum_abs_transactions(ledger.filter(transaction_type=LedgerTransaction.TransactionType.WITHDRAWAL))
    investment_income = _sum_signed_transactions(ledger.filter(transaction_type=LedgerTransaction.TransactionType.INVESTMENT_INCOME))
    fees_and_expenses = _sum_abs_transactions(
        ledger.filter(
            transaction_type__in=[
                LedgerTransaction.TransactionType.INVESTMENT_FEE,
                LedgerTransaction.TransactionType.EXPENSE,
                LedgerTransaction.TransactionType.BANK_FEE,
            ]
        )
    )
    opening_nav = opening_monthly.closing_nav if opening_monthly else Decimal("0.00")
    closing_nav = closing_monthly.closing_nav if closing_monthly else Decimal("0.00")
    unrealised = Decimal("0.00")
    if closing_monthly is not None:
        unrealised = closing_monthly.investment_unrealised_gain_loss
    if opening_monthly is not None and closing_monthly is not None:
        unrealised = quantize_money(closing_monthly.investment_unrealised_gain_loss - opening_monthly.investment_unrealised_gain_loss)
    total_return = quantize_money(closing_nav - opening_nav - net_contributions + net_withdrawals)
    unit_start, unit_end, unit_return = get_unit_price_return(period.fund, period.start_date, period.end_date)
    period.opening_nav = quantize_money(opening_nav)
    period.closing_nav = quantize_money(closing_nav)
    period.net_contributions = net_contributions
    period.net_withdrawals = net_withdrawals
    period.investment_income = investment_income
    period.realised_gain_loss = Decimal("0.00")
    period.unrealised_gain_loss = quantize_money(unrealised)
    period.fees_and_expenses = fees_and_expenses
    period.total_return_amount = total_return
    period.simple_return_percent = quantize_percent((total_return / opening_nav) * Decimal("100")) if opening_nav > Decimal("0.00") else Decimal("0.0000")
    period.money_weighted_return_percent = None
    period.time_weighted_return_percent = None
    period.unit_price_start = unit_start
    period.unit_price_end = unit_end
    period.unit_price_return_percent = unit_return
    period.calculation_basis = PortfolioPerformancePeriod.CalculationBasis.LEDGER_AND_SNAPSHOTS
    period.status = PortfolioPerformancePeriod.Status.CALCULATED
    period.save()
    _performance_period_warning_scan(period, opening_monthly, closing_monthly)
    for asset in _period_asset_queryset(period):
        calculate_asset_performance(period, asset, actor=actor)
    calculate_all_member_performance_summaries(period, actor=actor)
    if InvestmentTransaction.objects.filter(
        fund=period.fund,
        status=InvestmentTransaction.Status.POSTED,
        transaction_type=InvestmentTransaction.TransactionType.SELL,
        transaction_date__range=(period.start_date, period.end_date),
    ).exists():
        _performance_warning(
            period,
            PerformanceDataWarning.WarningType.MANUAL_REVIEW_REQUIRED,
            PerformanceDataWarning.Severity.WARNING,
            "Realised gain/loss is conservatively set to zero where exact cost basis cannot be reliably derived.",
        )
    _performance_decision(
        period,
        PerformanceReportDecision.DecisionType.CALCULATED,
        actor=actor,
        previous_status=previous_status,
        new_status=period.status,
    )
    write_audit_log("performance period calculated", period, actor=actor, before_state=before_state)
    return period


@transaction.atomic
def review_performance_period(period, actor, notes=None, request=None):
    if not can_review_performance(actor):
        raise PermissionDenied("You do not have permission to review performance periods.")
    period = PortfolioPerformancePeriod.objects.select_for_update().get(pk=period.pk)
    if period.status != PortfolioPerformancePeriod.Status.CALCULATED:
        raise ValidationError("Only calculated performance periods can be reviewed.")
    before_state = serialize_instance(period)
    previous_status = period.status
    period.status = PortfolioPerformancePeriod.Status.REVIEWED
    period.reviewed_by = actor
    period.reviewed_at = timezone.now()
    if notes:
        period.notes = notes
    period.save(update_fields=["status", "reviewed_by", "reviewed_at", "notes", "updated_at"])
    _performance_decision(period, PerformanceReportDecision.DecisionType.REVIEWED, actor=actor, previous_status=previous_status, new_status=period.status, notes=notes or "")
    write_audit_log("performance period reviewed", period, actor=actor, before_state=before_state, reason=notes, request=request)
    return period


@transaction.atomic
def accept_performance_data_warning(warning, actor, reason, request=None):
    if not can_publish_performance(actor):
        raise PermissionDenied("Only a Founder Admin can accept critical performance warnings.")
    if not (reason or "").strip():
        raise ValidationError("Accepting a performance warning requires a reason.")
    warning = PerformanceDataWarning.objects.select_for_update().get(pk=warning.pk)
    before_state = serialize_instance(warning)
    warning.accepted_by = actor
    warning.accepted_at = timezone.now()
    warning.acceptance_reason = reason
    warning.save(update_fields=["accepted_by", "accepted_at", "acceptance_reason"])
    write_audit_log("critical data warning accepted", warning, actor=actor, before_state=before_state, reason=reason, request=request)
    return warning


@transaction.atomic
def publish_performance_period(period, actor, reason=None, accept_critical_warnings=False, request=None):
    if not can_publish_performance(actor):
        raise PermissionDenied("Only a Founder Admin can publish performance periods.")
    period = PortfolioPerformancePeriod.objects.select_for_update().get(pk=period.pk)
    if period.status != PortfolioPerformancePeriod.Status.REVIEWED:
        raise ValidationError("Only reviewed performance periods can be published.")
    critical_warnings = period.warnings.filter(severity=PerformanceDataWarning.Severity.CRITICAL, accepted_at__isnull=True)
    if critical_warnings.exists():
        if not accept_critical_warnings:
            raise ValidationError("Critical performance data warnings must be accepted before publication.")
        if not (reason or "").strip():
            raise ValidationError("Publishing with critical warnings requires a reason.")
        for warning in critical_warnings:
            warning.accepted_by = actor
            warning.accepted_at = timezone.now()
            warning.acceptance_reason = reason
            warning.save(update_fields=["accepted_by", "accepted_at", "acceptance_reason"])
            write_audit_log("critical data warning accepted", warning, actor=actor, reason=reason, request=request)
    before_state = serialize_instance(period)
    previous_status = period.status
    period.status = PortfolioPerformancePeriod.Status.PUBLISHED
    period.published_by = actor
    period.published_at = timezone.now()
    period.save(update_fields=["status", "published_by", "published_at", "updated_at"])
    MemberPerformanceSummary.objects.filter(performance_period=period).update(member_visible=True)
    _performance_decision(period, PerformanceReportDecision.DecisionType.PUBLISHED, actor=actor, previous_status=previous_status, new_status=period.status, reason=reason or "")
    write_audit_log("performance period published", period, actor=actor, before_state=before_state, reason=reason, request=request)
    _safe_notification("performance_report_published", period, actor, notify_performance_report_published, period, actor=actor)
    return period


@transaction.atomic
def archive_performance_period(period, actor, reason, request=None):
    if not can_publish_performance(actor):
        raise PermissionDenied("Only a Founder Admin can archive performance periods.")
    if not (reason or "").strip():
        raise ValidationError("Archiving a performance period requires a reason.")
    period = PortfolioPerformancePeriod.objects.select_for_update().get(pk=period.pk)
    if period.status == PortfolioPerformancePeriod.Status.ARCHIVED:
        return period
    before_state = serialize_instance(period)
    previous_status = period.status
    period.status = PortfolioPerformancePeriod.Status.ARCHIVED
    period.save(update_fields=["status", "updated_at"])
    MemberPerformanceSummary.objects.filter(performance_period=period).update(member_visible=False)
    _performance_decision(period, PerformanceReportDecision.DecisionType.ARCHIVED, actor=actor, previous_status=previous_status, new_status=period.status, reason=reason)
    write_audit_log("performance period archived", period, actor=actor, before_state=before_state, reason=reason, request=request)
    return period


def recalculate_draft_performance_period(period, actor, reason=None, request=None):
    if period.status == PortfolioPerformancePeriod.Status.PUBLISHED:
        raise ValidationError("Published performance periods cannot be silently recalculated.")
    if period.status == PortfolioPerformancePeriod.Status.ARCHIVED:
        raise ValidationError("Archived performance periods cannot be recalculated.")
    before_status = period.status
    period = calculate_portfolio_performance(period, actor)
    _performance_decision(period, PerformanceReportDecision.DecisionType.RECALCULATED, actor=actor, previous_status=before_status, new_status=period.status, reason=reason or "")
    write_audit_log("performance period recalculated", period, actor=actor, reason=reason, request=request)
    return period


def get_performance_data_quality_warnings(period):
    return period.warnings.select_related("linked_asset", "linked_member__user", "linked_monthly_valuation")


def _approved_governance(decision):
    return bool(decision and decision.status in {GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED})


def _investment_backup_available():
    return BackupRecord.objects.filter(
        status__in=[BackupRecord.Status.COMPLETED, BackupRecord.Status.VERIFIED, BackupRecord.Status.RESTORED_TESTED],
        backup_type__in=[BackupRecord.BackupType.DATABASE, BackupRecord.BackupType.FULL],
    ).exists()


def _investment_decision(
    *,
    decision_type,
    actor,
    asset=None,
    investment_transaction=None,
    investment_valuation=None,
    previous_status="",
    new_status="",
    reason="",
    notes="",
    linked_governance_decision=None,
):
    return InvestmentDecision.objects.create(
        decision_type=decision_type,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        asset=asset,
        investment_transaction=investment_transaction,
        investment_valuation=investment_valuation,
        previous_status=previous_status or "",
        new_status=new_status or "",
        reason=reason or "",
        notes=notes or "",
        linked_governance_decision=linked_governance_decision,
    )


@transaction.atomic
def create_investment_asset(
    *,
    fund,
    name,
    asset_type,
    currency,
    created_by,
    status=InvestmentAsset.Status.WATCHLIST,
    country="",
    institution_or_broker="",
    identifier="",
    risk_rating=InvestmentAsset.RiskRating.MEDIUM,
    liquidity_profile=InvestmentAsset.LiquidityProfile.MEDIUM_TERM,
    acquisition_date=None,
    description="",
    notes="",
    linked_governance_decision=None,
    request=None,
):
    if not can_manage_investments(created_by):
        raise PermissionDenied("You do not have permission to create investment assets.")
    policy = get_investment_policy(fund)
    if not policy.allow_investment_tracking:
        raise ValidationError("Investment tracking is disabled by policy.")
    if risk_rating in {InvestmentAsset.RiskRating.HIGH, InvestmentAsset.RiskRating.CRITICAL}:
        if policy.require_governance_decision_for_high_risk_assets and not _approved_governance(linked_governance_decision):
            raise ValidationError("High-risk investment assets require an approved governance decision.")
    asset = InvestmentAsset.objects.create(
        asset_reference=investment_reference("FPF-INV-AST"),
        fund=fund,
        name=name,
        asset_type=asset_type,
        status=status,
        currency=currency,
        country=country or None,
        institution_or_broker=institution_or_broker or None,
        identifier=identifier or None,
        risk_rating=risk_rating,
        liquidity_profile=liquidity_profile,
        acquisition_date=acquisition_date,
        description=description,
        notes=notes,
        created_by=created_by,
    )
    _investment_decision(
        decision_type=InvestmentDecision.DecisionType.ASSET_CREATED,
        actor=created_by,
        asset=asset,
        new_status=asset.status,
        notes=notes,
        linked_governance_decision=linked_governance_decision,
    )
    write_audit_log("investment asset created", asset, actor=created_by, request=request)
    if risk_rating in {InvestmentAsset.RiskRating.HIGH, InvestmentAsset.RiskRating.CRITICAL} and policy.high_risk_asset_warning_enabled:
        write_audit_log("high-risk asset created without governance decision warning", asset, actor=created_by, request=request)
    return asset


@transaction.atomic
def change_investment_asset_status(asset, actor, new_status, reason, request=None):
    if not can_manage_investments(actor):
        raise PermissionDenied("You do not have permission to change investment asset status.")
    if not (reason or "").strip():
        raise ValidationError("Changing asset status requires a reason.")
    asset = InvestmentAsset.objects.select_for_update().get(pk=asset.pk)
    before_state = serialize_instance(asset)
    previous_status = asset.status
    asset.status = new_status
    if new_status in {InvestmentAsset.Status.EXITED, InvestmentAsset.Status.WRITTEN_OFF}:
        asset.exit_date = asset.exit_date or timezone.localdate()
    asset.save(update_fields=["status", "exit_date", "updated_at"])
    _investment_decision(
        decision_type=InvestmentDecision.DecisionType.ASSET_STATUS_CHANGED,
        actor=actor,
        asset=asset,
        previous_status=previous_status,
        new_status=new_status,
        reason=reason,
    )
    write_audit_log("investment asset status changed", asset, actor=actor, before_state=before_state, reason=reason, request=request)
    return asset


def _ensure_holding(asset):
    holding, _ = InvestmentHolding.objects.get_or_create(
        asset=asset,
        defaults={
            "fund": asset.fund,
            "currency": asset.currency,
        },
    )
    return holding


@transaction.atomic
def create_investment_transaction(asset, actor, transaction_data, request=None):
    if not can_manage_investments(actor):
        raise PermissionDenied("You do not have permission to create investment transactions.")
    policy = get_investment_policy(asset.fund)
    if not policy.allow_investment_tracking:
        raise ValidationError("Investment tracking is disabled by policy.")
    if asset.status not in {InvestmentAsset.Status.ACTIVE, InvestmentAsset.Status.WATCHLIST}:
        raise ValidationError("Only active or watchlist assets can receive new investment transactions.")
    evidence_file = transaction_data.get("evidence_file")
    status = transaction_data.get("status", InvestmentTransaction.Status.DRAFT)
    if policy.require_evidence_for_transactions and not evidence_file and status != InvestmentTransaction.Status.DRAFT:
        raise ValidationError("Investment transaction evidence is required by policy.")
    gross_amount = quantize_money(transaction_data.get("gross_amount", Decimal("0.00")))
    fees = quantize_money(transaction_data.get("fees", Decimal("0.00")))
    transaction_type = transaction_data["transaction_type"]
    net_amount = transaction_data.get("net_amount")
    if net_amount in {None, ""}:
        net_amount = gross_amount + fees if transaction_type == InvestmentTransaction.TransactionType.BUY else max(gross_amount - fees, Decimal("0.00"))
    base_amount = transaction_data.get("base_currency_amount")
    if base_amount in {None, ""}:
        base_amount = net_amount
    investment_transaction = InvestmentTransaction.objects.create(
        transaction_reference=investment_reference("FPF-INV-TXN"),
        asset=asset,
        fund=asset.fund,
        transaction_type=transaction_type,
        status=status,
        transaction_date=transaction_data.get("transaction_date") or timezone.localdate(),
        units_or_quantity=quantize_investment_quantity(transaction_data["units_or_quantity"]) if transaction_data.get("units_or_quantity") not in {None, ""} else None,
        unit_price=quantize_units(transaction_data["unit_price"]) if transaction_data.get("unit_price") not in {None, ""} else None,
        gross_amount=gross_amount,
        fees=fees,
        net_amount=quantize_money(net_amount),
        currency=transaction_data.get("currency") or asset.currency,
        exchange_rate=transaction_data.get("exchange_rate"),
        base_currency_amount=quantize_money(base_amount),
        counterparty=transaction_data.get("counterparty") or None,
        source_bank_account=transaction_data.get("source_bank_account"),
        linked_bank_statement_line=transaction_data.get("linked_bank_statement_line"),
        linked_governance_decision=transaction_data.get("linked_governance_decision"),
        evidence_file=evidence_file,
        evidence_hash=investment_file_hash(evidence_file),
        prepared_by=actor,
        prepared_at=timezone.now(),
        notes=transaction_data.get("notes", ""),
    )
    _investment_decision(
        decision_type=InvestmentDecision.DecisionType.TRANSACTION_CREATED,
        actor=actor,
        asset=asset,
        investment_transaction=investment_transaction,
        new_status=investment_transaction.status,
        notes=investment_transaction.notes,
        linked_governance_decision=investment_transaction.linked_governance_decision,
    )
    write_audit_log("investment transaction created", investment_transaction, actor=actor, request=request)
    return investment_transaction


def _set_investment_transaction_status(investment_transaction, actor, new_status, decision_type, reason="", notes="", request=None):
    before_state = serialize_instance(investment_transaction)
    previous_status = investment_transaction.status
    investment_transaction.status = new_status
    now = timezone.now()
    fields = {"status", "updated_at"}
    if new_status == InvestmentTransaction.Status.PENDING_REVIEW:
        investment_transaction.reviewed_by = actor
        investment_transaction.reviewed_at = now
        fields.update({"reviewed_by", "reviewed_at"})
    elif new_status == InvestmentTransaction.Status.APPROVED:
        investment_transaction.approved_by = actor
        investment_transaction.approved_at = now
        fields.update({"approved_by", "approved_at"})
    elif new_status == InvestmentTransaction.Status.POSTED:
        investment_transaction.posted_by = actor
        investment_transaction.posted_at = now
        fields.update({"posted_by", "posted_at"})
    elif new_status == InvestmentTransaction.Status.REVERSED:
        investment_transaction.reversed_by = actor
        investment_transaction.reversed_at = now
        investment_transaction.reversal_reason = reason
        fields.update({"reversed_by", "reversed_at", "reversal_reason"})
    investment_transaction._allow_investment_update = True
    investment_transaction.save(update_fields=list(fields))
    _investment_decision(
        decision_type=decision_type,
        actor=actor,
        asset=investment_transaction.asset,
        investment_transaction=investment_transaction,
        previous_status=previous_status,
        new_status=new_status,
        reason=reason,
        notes=notes,
        linked_governance_decision=investment_transaction.linked_governance_decision,
    )
    write_audit_log(f"investment {decision_type.replace('_', ' ')}", investment_transaction, actor=actor, before_state=before_state, reason=reason, request=request)
    return investment_transaction


@transaction.atomic
def review_investment_transaction(investment_transaction, actor, notes=None, request=None):
    if not can_review_investments(actor):
        raise PermissionDenied("You do not have permission to review investment transactions.")
    investment_transaction = InvestmentTransaction.objects.select_for_update().get(pk=investment_transaction.pk)
    if investment_transaction.status != InvestmentTransaction.Status.DRAFT:
        raise ValidationError("Only draft investment transactions can be reviewed.")
    return _set_investment_transaction_status(
        investment_transaction,
        actor,
        InvestmentTransaction.Status.PENDING_REVIEW,
        InvestmentDecision.DecisionType.TRANSACTION_REVIEWED,
        notes=notes or "",
        request=request,
    )


@transaction.atomic
def approve_investment_transaction(investment_transaction, actor, reason=None, request=None):
    if not can_approve_investments(actor):
        raise PermissionDenied("Only a Founder Admin can approve investment transactions.")
    investment_transaction = InvestmentTransaction.objects.select_for_update().get(pk=investment_transaction.pk)
    policy = get_investment_policy(investment_transaction.fund)
    if investment_transaction.status != InvestmentTransaction.Status.PENDING_REVIEW:
        if policy.require_treasurer_review_before_posting:
            raise ValidationError("Investment transaction must be reviewed before approval.")
        if investment_transaction.status != InvestmentTransaction.Status.DRAFT:
            raise ValidationError("Only reviewed or draft investment transactions can be approved.")
    return _set_investment_transaction_status(
        investment_transaction,
        actor,
        InvestmentTransaction.Status.APPROVED,
        InvestmentDecision.DecisionType.TRANSACTION_APPROVED,
        reason=reason or "",
        request=request,
    )


def _investment_ledger_type_and_direction(investment_transaction):
    mapping = {
        InvestmentTransaction.TransactionType.BUY: (LedgerTransaction.TransactionType.INVESTMENT_PURCHASE, LedgerTransaction.Direction.OUTFLOW),
        InvestmentTransaction.TransactionType.SELL: (LedgerTransaction.TransactionType.INVESTMENT_SALE, LedgerTransaction.Direction.INFLOW),
        InvestmentTransaction.TransactionType.INCOME: (LedgerTransaction.TransactionType.INVESTMENT_INCOME, LedgerTransaction.Direction.INFLOW),
        InvestmentTransaction.TransactionType.FEE: (LedgerTransaction.TransactionType.INVESTMENT_FEE, LedgerTransaction.Direction.OUTFLOW),
        InvestmentTransaction.TransactionType.WRITE_DOWN: (LedgerTransaction.TransactionType.VALUATION_ADJUSTMENT, LedgerTransaction.Direction.OUTFLOW),
        InvestmentTransaction.TransactionType.WRITE_OFF: (LedgerTransaction.TransactionType.VALUATION_ADJUSTMENT, LedgerTransaction.Direction.OUTFLOW),
        InvestmentTransaction.TransactionType.TRANSFER: (LedgerTransaction.TransactionType.TRANSFER_OUT, LedgerTransaction.Direction.NEUTRAL),
        InvestmentTransaction.TransactionType.CORRECTION: (LedgerTransaction.TransactionType.ADJUSTMENT, LedgerTransaction.Direction.NEUTRAL),
    }
    return mapping.get(investment_transaction.transaction_type, (LedgerTransaction.TransactionType.VALUATION_ADJUSTMENT, LedgerTransaction.Direction.NEUTRAL))


def _post_investment_ledger(investment_transaction, actor, request=None):
    ledger_type, direction = _investment_ledger_type_and_direction(investment_transaction)
    ledger_transaction = create_draft_transaction(
        fund=investment_transaction.fund,
        transaction_type=ledger_type,
        transaction_date=investment_transaction.transaction_date,
        description=f"Investment {investment_transaction.get_transaction_type_display()} - {investment_transaction.asset.name}",
        original_amount=investment_transaction.net_amount,
        original_currency=investment_transaction.currency,
        base_amount=investment_transaction.base_currency_amount,
        base_currency=investment_transaction.fund.base_currency,
        direction=direction,
        created_by=actor,
        exchange_rate_used=investment_transaction.exchange_rate,
        notes=investment_transaction.notes or investment_transaction.transaction_reference,
        supporting_document=investment_transaction.evidence_file,
        request=request,
    )
    return post_transaction(ledger_transaction, approved_by=actor, request=request)


@transaction.atomic
def update_investment_holding_from_transaction(investment_transaction, actor, reverse=False, request=None):
    holding = InvestmentHolding.objects.select_for_update().filter(asset=investment_transaction.asset).first()
    if holding is None:
        holding = _ensure_holding(investment_transaction.asset)
    before_state = serialize_instance(holding)
    quantity = quantize_investment_quantity(investment_transaction.units_or_quantity or Decimal("1.000000"))
    amount = quantize_money(investment_transaction.base_currency_amount)
    sign = Decimal("-1") if reverse else Decimal("1")
    transaction_type = investment_transaction.transaction_type
    if transaction_type == InvestmentTransaction.TransactionType.BUY:
        holding.quantity = quantize_investment_quantity(holding.quantity + (quantity * sign))
        holding.total_cost = quantize_money(holding.total_cost + (amount * sign))
        holding.current_value = quantize_money(max(holding.current_value + (amount * sign), Decimal("0.00")))
        holding.base_currency_value = holding.current_value
    elif transaction_type == InvestmentTransaction.TransactionType.SELL:
        if not reverse and quantity > holding.quantity:
            raise ValidationError("Cannot sell more investment quantity than the current holding.")
        holding.quantity = quantize_investment_quantity(holding.quantity - (quantity * sign))
        cost_delta = quantize_money(holding.average_cost * quantity)
        holding.total_cost = quantize_money(holding.total_cost - (cost_delta * sign))
        holding.current_value = quantize_money(max(holding.current_value - (cost_delta * sign), Decimal("0.00")))
        holding.base_currency_value = holding.current_value
    elif transaction_type in {InvestmentTransaction.TransactionType.WRITE_DOWN, InvestmentTransaction.TransactionType.WRITE_OFF}:
        holding.current_value = quantize_money(max(holding.current_value - (amount * sign), Decimal("0.00")))
        holding.base_currency_value = holding.current_value
        if transaction_type == InvestmentTransaction.TransactionType.WRITE_OFF and not reverse:
            holding.status = InvestmentHolding.Status.WRITTEN_OFF
    if holding.quantity < Decimal("0.000000"):
        raise ValidationError("Investment holding quantity cannot become negative.")
    holding.average_cost = quantize_units(holding.total_cost / holding.quantity) if holding.quantity > Decimal("0.000000") else Decimal("0.000000")
    if holding.quantity == Decimal("0.000000") and transaction_type == InvestmentTransaction.TransactionType.SELL and not reverse:
        holding.status = InvestmentHolding.Status.EXITED
    elif holding.status == InvestmentHolding.Status.EXITED and holding.quantity > Decimal("0.000000"):
        holding.status = InvestmentHolding.Status.ACTIVE
    holding.save()
    _investment_decision(
        decision_type=InvestmentDecision.DecisionType.HOLDING_UPDATED,
        actor=actor,
        asset=investment_transaction.asset,
        investment_transaction=investment_transaction,
        notes="Holding updated from investment transaction.",
    )
    write_audit_log("investment holding updated", holding, actor=actor, before_state=before_state, reason=investment_transaction.transaction_reference, request=request)
    return holding


def post_investment_transaction(investment_transaction, actor, reason=None, request=None):
    if not can_post_investments(actor):
        raise PermissionDenied("You do not have permission to post investment transactions.")
    investment_transaction = InvestmentTransaction.objects.select_related("asset", "fund__base_currency").get(pk=investment_transaction.pk)
    policy = get_investment_policy(investment_transaction.fund)
    risk_policy = get_active_investment_risk_policy(investment_transaction.fund)
    if policy.require_founder_admin_approval_for_posting and investment_transaction.status != InvestmentTransaction.Status.APPROVED:
        raise ValidationError("Investment transaction requires Founder Admin approval before posting.")
    if policy.require_backup_before_investment_posting and not _investment_backup_available():
        raise ValidationError("A completed or verified database/full backup is required before investment posting.")
    if policy.require_evidence_for_transactions and not investment_transaction.evidence_file:
        raise ValidationError("Investment transaction evidence is required before posting.")
    from .integrity import ensure_integrity_allows_workflow

    ensure_integrity_allows_workflow(investment_transaction.fund, "investment_posting", actor)
    if risk_policy.require_risk_review_before_posting:
        run_investment_risk_review(
            investment_transaction.fund,
            actor=actor,
            review_type=InvestmentRiskReview.ReviewType.PRE_POSTING,
            investment_transaction=investment_transaction,
            as_of_date=investment_transaction.transaction_date,
            request=request,
        )
        blocking_risks = unresolved_blocking_investment_risks(
            investment_transaction.fund,
            investment_transaction=investment_transaction,
        )
        if risk_policy.block_investment_posting_on_critical_breach and blocking_risks:
            write_audit_log(
                "transaction posting blocked by risk policy",
                investment_transaction,
                actor=actor,
                reason=f"{len(blocking_risks)} unresolved critical investment risk(s).",
                request=request,
            )
            raise ValidationError("Investment posting blocked by unresolved critical investment risk.")
    if investment_transaction.linked_ledger_transaction_id:
        raise ValidationError("Investment transaction is already linked to a ledger transaction.")
    if investment_transaction.transaction_type == InvestmentTransaction.TransactionType.SELL:
        holding = _ensure_holding(investment_transaction.asset)
        quantity = quantize_investment_quantity(investment_transaction.units_or_quantity or Decimal("1.000000"))
        if quantity > holding.quantity:
            raise ValidationError("Cannot sell more investment quantity than the current holding.")
    with transaction.atomic():
        investment_transaction = InvestmentTransaction.objects.select_for_update().select_related("asset", "fund__base_currency").get(pk=investment_transaction.pk)
        if investment_transaction.linked_ledger_transaction_id:
            raise ValidationError("Investment transaction is already linked to a ledger transaction.")
        ledger_transaction = _post_investment_ledger(investment_transaction, actor, request=request)
        investment_transaction.linked_ledger_transaction = ledger_transaction
        investment_transaction._allow_investment_update = True
        investment_transaction.save(update_fields=["linked_ledger_transaction", "updated_at"])
        update_investment_holding_from_transaction(investment_transaction, actor, request=request)
        return _set_investment_transaction_status(
            investment_transaction,
            actor,
            InvestmentTransaction.Status.POSTED,
            InvestmentDecision.DecisionType.TRANSACTION_POSTED,
            reason=reason or "",
            request=request,
        )


@transaction.atomic
def reverse_investment_transaction(investment_transaction, actor, reason, governance_decision=None, request=None):
    if not can_reverse_investments(actor):
        raise PermissionDenied("Only a Founder Admin can reverse investment transactions.")
    if not (reason or "").strip():
        raise ValidationError("Reversing an investment transaction requires a reason.")
    investment_transaction = InvestmentTransaction.objects.select_for_update().select_related("asset").get(pk=investment_transaction.pk)
    if investment_transaction.status != InvestmentTransaction.Status.POSTED:
        raise ValidationError("Only posted investment transactions can be reversed.")
    if not investment_transaction.linked_ledger_transaction_id:
        raise ValidationError("Cannot reverse an investment transaction without a linked ledger transaction.")
    reversal = reverse_transaction(investment_transaction.linked_ledger_transaction, reversed_by=actor, reason=reason, request=request)
    update_investment_holding_from_transaction(investment_transaction, actor, reverse=True, request=request)
    if governance_decision is not None:
        investment_transaction.linked_governance_decision = governance_decision
    investment_transaction.linked_reversal_transaction = reversal
    investment_transaction._allow_investment_update = True
    investment_transaction.save(update_fields=["linked_governance_decision", "linked_reversal_transaction", "updated_at"])
    return _set_investment_transaction_status(
        investment_transaction,
        actor,
        InvestmentTransaction.Status.REVERSED,
        InvestmentDecision.DecisionType.TRANSACTION_REVERSED,
        reason=reason,
        notes="Correction reversal created.",
        request=request,
    )


@transaction.atomic
def create_investment_valuation(asset, actor, valuation_data, request=None):
    if not can_manage_investments(actor):
        raise PermissionDenied("You do not have permission to create investment valuations.")
    policy = get_investment_policy(asset.fund)
    if not policy.allow_manual_valuations and valuation_data.get("valuation_type") in {
        InvestmentValuation.ValuationType.DIRECTOR_ESTIMATE,
        InvestmentValuation.ValuationType.OTHER,
    }:
        raise ValidationError("Manual investment valuations are disabled by policy.")
    evidence_file = valuation_data.get("evidence_file")
    status = valuation_data.get("status", InvestmentValuation.Status.DRAFT)
    if policy.require_evidence_for_valuations and not evidence_file and status != InvestmentValuation.Status.DRAFT:
        raise ValidationError("Investment valuation evidence is required by policy.")
    gross_value = quantize_money(valuation_data.get("gross_value", Decimal("0.00")))
    base_value = valuation_data.get("base_currency_value")
    if base_value in {None, ""}:
        base_value = gross_value
    valuation = InvestmentValuation.objects.create(
        valuation_reference=investment_reference("FPF-INV-VAL"),
        asset=asset,
        fund=asset.fund,
        valuation_date=valuation_data.get("valuation_date") or timezone.localdate(),
        valuation_type=valuation_data["valuation_type"],
        status=status,
        quantity=quantize_investment_quantity(valuation_data["quantity"]) if valuation_data.get("quantity") not in {None, ""} else None,
        price_per_unit=quantize_units(valuation_data["price_per_unit"]) if valuation_data.get("price_per_unit") not in {None, ""} else None,
        gross_value=gross_value,
        currency=valuation_data.get("currency") or asset.currency,
        exchange_rate=valuation_data.get("exchange_rate"),
        base_currency_value=quantize_money(base_value),
        valuation_source=valuation_data.get("valuation_source", ""),
        evidence_file=evidence_file,
        evidence_hash=investment_file_hash(evidence_file),
        confidence_level=valuation_data.get("confidence_level") or policy.default_valuation_confidence_level,
        valuation_notes=valuation_data.get("valuation_notes", ""),
        prepared_by=actor,
        prepared_at=timezone.now(),
        linked_governance_decision=valuation_data.get("linked_governance_decision"),
    )
    _investment_decision(
        decision_type=InvestmentDecision.DecisionType.VALUATION_CREATED,
        actor=actor,
        asset=asset,
        investment_valuation=valuation,
        new_status=valuation.status,
        notes=valuation.valuation_notes,
        linked_governance_decision=valuation.linked_governance_decision,
    )
    write_audit_log("investment valuation created", valuation, actor=actor, request=request)
    if valuation.valuation_type in {InvestmentValuation.ValuationType.DIRECTOR_ESTIMATE, InvestmentValuation.ValuationType.OTHER}:
        write_audit_log("manual valuation used", valuation, actor=actor, request=request)
    return valuation


def _set_investment_valuation_status(valuation, actor, new_status, decision_type, reason="", notes="", request=None):
    before_state = serialize_instance(valuation)
    previous_status = valuation.status
    valuation.status = new_status
    now = timezone.now()
    fields = {"status", "updated_at"}
    if new_status == InvestmentValuation.Status.PENDING_REVIEW:
        valuation.reviewed_by = actor
        valuation.reviewed_at = now
        fields.update({"reviewed_by", "reviewed_at"})
    elif new_status == InvestmentValuation.Status.APPROVED:
        valuation.approved_by = actor
        valuation.approved_at = now
        fields.update({"approved_by", "approved_at"})
    elif new_status == InvestmentValuation.Status.REJECTED:
        valuation.rejected_by = actor
        valuation.rejected_at = now
        valuation.rejection_reason = reason
        fields.update({"rejected_by", "rejected_at", "rejection_reason"})
    valuation._allow_investment_update = True
    valuation.save(update_fields=list(fields))
    _investment_decision(
        decision_type=decision_type,
        actor=actor,
        asset=valuation.asset,
        investment_valuation=valuation,
        previous_status=previous_status,
        new_status=new_status,
        reason=reason,
        notes=notes,
        linked_governance_decision=valuation.linked_governance_decision,
    )
    write_audit_log(f"investment {decision_type.replace('_', ' ')}", valuation, actor=actor, before_state=before_state, reason=reason, request=request)
    return valuation


@transaction.atomic
def review_investment_valuation(valuation, actor, notes=None, request=None):
    if not can_review_investments(actor):
        raise PermissionDenied("You do not have permission to review investment valuations.")
    valuation = InvestmentValuation.objects.select_for_update().get(pk=valuation.pk)
    if valuation.status != InvestmentValuation.Status.DRAFT:
        raise ValidationError("Only draft investment valuations can be reviewed.")
    return _set_investment_valuation_status(
        valuation,
        actor,
        InvestmentValuation.Status.PENDING_REVIEW,
        InvestmentDecision.DecisionType.VALUATION_REVIEWED,
        notes=notes or "",
        request=request,
    )


@transaction.atomic
def update_investment_holding_from_valuation(valuation, actor, request=None):
    holding = _ensure_holding(valuation.asset)
    holding = InvestmentHolding.objects.select_for_update().get(pk=holding.pk)
    before_state = serialize_instance(holding)
    holding.quantity = quantize_investment_quantity(valuation.quantity if valuation.quantity is not None else holding.quantity)
    holding.current_value = valuation.gross_value
    holding.base_currency_value = valuation.base_currency_value
    holding.last_valuation_date = valuation.valuation_date
    if valuation.valuation_type == InvestmentValuation.ValuationType.WRITE_OFF:
        holding.status = InvestmentHolding.Status.WRITTEN_OFF
    elif holding.quantity > Decimal("0.000000") and holding.status != InvestmentHolding.Status.WRITTEN_OFF:
        holding.status = InvestmentHolding.Status.ACTIVE
    holding.save()
    _investment_decision(
        decision_type=InvestmentDecision.DecisionType.HOLDING_UPDATED,
        actor=actor,
        asset=valuation.asset,
        investment_valuation=valuation,
        notes="Holding updated from approved valuation.",
    )
    write_audit_log("investment holding updated", holding, actor=actor, before_state=before_state, reason=valuation.valuation_reference, request=request)
    return holding


@transaction.atomic
def supersede_investment_valuation(old_valuation, new_valuation, actor, reason, request=None):
    old_valuation = InvestmentValuation.objects.select_for_update().get(pk=old_valuation.pk)
    if old_valuation.status != InvestmentValuation.Status.APPROVED:
        return old_valuation
    before_state = serialize_instance(old_valuation)
    previous_status = old_valuation.status
    old_valuation.status = InvestmentValuation.Status.SUPERSEDED
    old_valuation._allow_investment_update = True
    old_valuation.save(update_fields=["status", "updated_at"])
    _investment_decision(
        decision_type=InvestmentDecision.DecisionType.VALUATION_SUPERSEDED,
        actor=actor,
        asset=old_valuation.asset,
        investment_valuation=old_valuation,
        previous_status=previous_status,
        new_status=old_valuation.status,
        reason=reason,
        linked_governance_decision=new_valuation.linked_governance_decision,
    )
    write_audit_log("investment valuation superseded", old_valuation, actor=actor, before_state=before_state, reason=reason, request=request)
    return old_valuation


@transaction.atomic
def approve_investment_valuation(valuation, actor, reason=None, request=None):
    if not can_approve_investments(actor):
        raise PermissionDenied("Only a Founder Admin can approve investment valuations.")
    valuation = InvestmentValuation.objects.select_for_update().select_related("asset").get(pk=valuation.pk)
    policy = get_investment_policy(valuation.fund)
    if policy.require_evidence_for_valuations and not valuation.evidence_file:
        raise ValidationError("Investment valuation evidence is required before approval.")
    if valuation.status not in {InvestmentValuation.Status.PENDING_REVIEW, InvestmentValuation.Status.DRAFT}:
        raise ValidationError("Only draft or reviewed investment valuations can be approved.")
    for old in InvestmentValuation.objects.filter(asset=valuation.asset, status=InvestmentValuation.Status.APPROVED).exclude(pk=valuation.pk):
        supersede_investment_valuation(old, valuation, actor, "Superseded by newer approved valuation.", request=request)
    valuation = _set_investment_valuation_status(
        valuation,
        actor,
        InvestmentValuation.Status.APPROVED,
        InvestmentDecision.DecisionType.VALUATION_APPROVED,
        reason=reason or "",
        request=request,
    )
    update_investment_holding_from_valuation(valuation, actor, request=request)
    return valuation


@transaction.atomic
def reject_investment_valuation(valuation, actor, reason, request=None):
    if not can_approve_investments(actor):
        raise PermissionDenied("Only a Founder Admin can reject investment valuations.")
    if not (reason or "").strip():
        raise ValidationError("Rejecting an investment valuation requires a reason.")
    valuation = InvestmentValuation.objects.select_for_update().get(pk=valuation.pk)
    if valuation.status not in {InvestmentValuation.Status.DRAFT, InvestmentValuation.Status.PENDING_REVIEW}:
        raise ValidationError("Only draft or reviewed investment valuations can be rejected.")
    return _set_investment_valuation_status(
        valuation,
        actor,
        InvestmentValuation.Status.REJECTED,
        InvestmentDecision.DecisionType.VALUATION_REJECTED,
        reason=reason,
        request=request,
    )


def calculate_portfolio_value(fund, as_of_date=None):
    total = Decimal("0.00")
    holdings = InvestmentHolding.objects.filter(fund=fund).exclude(status=InvestmentHolding.Status.WRITTEN_OFF).select_related("asset")
    for holding in holdings:
        value = holding.base_currency_value
        if as_of_date is not None:
            valuation = (
                InvestmentValuation.objects.filter(asset=holding.asset, status=InvestmentValuation.Status.APPROVED, valuation_date__lte=as_of_date)
                .order_by("-valuation_date", "-created_at")
                .first()
            )
            if valuation:
                value = valuation.base_currency_value
        total += value
    return quantize_money(total)


def calculate_portfolio_unrealised_gain_loss(fund, as_of_date=None):
    total = Decimal("0.00")
    holdings = InvestmentHolding.objects.filter(fund=fund).exclude(status=InvestmentHolding.Status.WRITTEN_OFF).select_related("asset")
    for holding in holdings:
        value = holding.base_currency_value
        if as_of_date is not None:
            valuation = (
                InvestmentValuation.objects.filter(asset=holding.asset, status=InvestmentValuation.Status.APPROVED, valuation_date__lte=as_of_date)
                .order_by("-valuation_date", "-created_at")
                .first()
            )
            if valuation:
                value = valuation.base_currency_value
        total += Decimal(value) - Decimal(holding.total_cost)
    return quantize_money(total)


@transaction.atomic
def create_monthly_investment_snapshots(monthly_valuation, actor=None, request=None):
    if monthly_valuation.close_status == MonthlyValuation.CloseStatus.CLOSED and monthly_valuation.investment_snapshots.exists():
        return list(monthly_valuation.investment_snapshots.all())
    snapshots = []
    holdings = InvestmentHolding.objects.filter(fund=monthly_valuation.fund).select_related("asset", "currency")
    for holding in holdings:
        valuation = (
            InvestmentValuation.objects.filter(asset=holding.asset, status=InvestmentValuation.Status.APPROVED, valuation_date__lte=monthly_valuation.period_end)
            .order_by("-valuation_date", "-created_at")
            .first()
        )
        base_value = valuation.base_currency_value if valuation else holding.base_currency_value
        approved_value = valuation.gross_value if valuation else holding.current_value
        quantity = valuation.quantity if valuation and valuation.quantity is not None else holding.quantity
        defaults = {
            "holding": holding,
            "valuation": valuation,
            "quantity": quantize_investment_quantity(quantity),
            "cost_basis": holding.total_cost,
            "approved_value": quantize_money(approved_value),
            "currency": holding.currency,
            "base_currency_value": quantize_money(base_value),
            "unrealised_gain_loss": quantize_money(Decimal(base_value) - Decimal(holding.total_cost)),
            "snapshot_date": monthly_valuation.period_end,
        }
        snapshot, created = InvestmentMonthlySnapshot.objects.update_or_create(monthly_valuation=monthly_valuation, asset=holding.asset, defaults=defaults)
        snapshots.append(snapshot)
        if created:
            write_audit_log("monthly investment snapshot created", snapshot, actor=actor, request=request)
    return snapshots


def reconcile_investment_holdings(fund=None):
    issues = []
    holdings = InvestmentHolding.objects.select_related("asset")
    if fund is not None:
        holdings = holdings.filter(fund=fund)
    for holding in holdings:
        if holding.quantity < Decimal("0.000000"):
            issues.append((holding.asset.asset_reference, "Holding has negative quantity."))
        latest = InvestmentValuation.objects.filter(asset=holding.asset, status=InvestmentValuation.Status.APPROVED).order_by("-valuation_date", "-created_at").first()
        if holding.asset.status == InvestmentAsset.Status.ACTIVE and latest is None:
            issues.append((holding.asset.asset_reference, "Active asset has no approved valuation."))
        if latest and holding.base_currency_value != latest.base_currency_value:
            issues.append((holding.asset.asset_reference, "Latest approved valuation is not reflected in holding current value."))
    transactions = InvestmentTransaction.objects.select_related("asset", "linked_ledger_transaction", "linked_reversal_transaction")
    if fund is not None:
        transactions = transactions.filter(fund=fund)
    for investment_transaction in transactions:
        if investment_transaction.status == InvestmentTransaction.Status.POSTED and not investment_transaction.linked_ledger_transaction_id:
            issues.append((investment_transaction.transaction_reference, "Posted transaction has no linked ledger transaction."))
        if investment_transaction.status == InvestmentTransaction.Status.REVERSED and not investment_transaction.linked_reversal_transaction_id:
            issues.append((investment_transaction.transaction_reference, "Reversed transaction has no linked reversal ledger transaction."))
    snapshots = InvestmentMonthlySnapshot.objects.select_related("valuation", "asset", "monthly_valuation")
    if fund is not None:
        snapshots = snapshots.filter(monthly_valuation__fund=fund)
    for snapshot in snapshots:
        if snapshot.valuation and snapshot.base_currency_value != snapshot.valuation.base_currency_value:
            issues.append((snapshot.asset.asset_reference, "Monthly investment snapshot value does not match linked valuation."))
    return issues


def get_previous_closed_valuation(fund, period_start):
    return (
        MonthlyValuation.objects.filter(
            fund=fund,
            close_status=MonthlyValuation.CloseStatus.CLOSED,
            period_end__lt=period_start,
        )
        .order_by("-period_end")
        .first()
    )


def calculate_ledger_signed_total(queryset):
    total = Decimal("0.00")
    for ledger_transaction in queryset:
        total += ledger_transaction.signed_base_amount()
    return quantize_money(total)


def calculate_monthly_nav(fund, period_start, period_end):
    ledger_base = LedgerTransaction.objects.filter(
        fund=fund,
        status__in=[LedgerTransaction.Status.POSTED, LedgerTransaction.Status.REVERSED],
    )
    opening_investments = calculate_portfolio_value(fund, period_start - timedelta(days=1))
    closing_investments = calculate_portfolio_value(fund, period_end)
    investment_unrealised = calculate_portfolio_unrealised_gain_loss(fund, period_end)
    opening_nav = quantize_money(calculate_ledger_signed_total(ledger_base.filter(transaction_date__lt=period_start)) + opening_investments)
    closing_nav = quantize_money(calculate_ledger_signed_total(ledger_base.filter(transaction_date__lte=period_end)) + closing_investments)
    period_transactions = ledger_base.filter(transaction_date__range=(period_start, period_end))

    total_contributions = calculate_ledger_signed_total(
        period_transactions.filter(transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION)
    )
    total_expenses = abs(
        calculate_ledger_signed_total(
            period_transactions.filter(
                transaction_type__in=[
                    LedgerTransaction.TransactionType.EXPENSE,
                    LedgerTransaction.TransactionType.BANK_FEE,
                ]
            )
        )
    )
    total_income = calculate_ledger_signed_total(
        period_transactions.filter(transaction_type=LedgerTransaction.TransactionType.INTEREST_INCOME)
    )
    total_adjustments = calculate_ledger_signed_total(
        period_transactions.filter(
            transaction_type__in=[
                LedgerTransaction.TransactionType.ADJUSTMENT,
                LedgerTransaction.TransactionType.VALUATION_ADJUSTMENT,
                LedgerTransaction.TransactionType.TRANSFER_IN,
                LedgerTransaction.TransactionType.TRANSFER_OUT,
                LedgerTransaction.TransactionType.INVESTMENT_PURCHASE,
                LedgerTransaction.TransactionType.INVESTMENT_SALE,
            ]
        )
    )
    return {
        "opening_nav": opening_nav,
        "total_contributions": total_contributions,
        "total_expenses": quantize_money(total_expenses),
        "total_income": total_income,
        "total_adjustments": total_adjustments,
        "investment_portfolio_value": closing_investments,
        "investment_unrealised_gain_loss": investment_unrealised,
        "closing_nav": closing_nav,
    }


def calculate_monthly_unit_movements(fund, period_start, period_end, member=None):
    unit_transactions = UnitTransaction.objects.filter(fund=fund)
    if member is not None:
        unit_transactions = unit_transactions.filter(member=member)
    opening_units = (
        unit_transactions.filter(valuation_date__lt=period_start).aggregate(total=Sum("units")).get("total")
        or Decimal("0.000000")
    )
    period_units = (
        unit_transactions.filter(valuation_date__range=(period_start, period_end)).aggregate(total=Sum("units")).get("total")
        or Decimal("0.000000")
    )
    units_issued = (
        unit_transactions.filter(valuation_date__range=(period_start, period_end), units__gt=0)
        .aggregate(total=Sum("units"))
        .get("total")
        or Decimal("0.000000")
    )
    units_redeemed = abs(
        unit_transactions.filter(valuation_date__range=(period_start, period_end), units__lt=0)
        .aggregate(total=Sum("units"))
        .get("total")
        or Decimal("0.000000")
    )
    closing_units = Decimal(opening_units) + Decimal(period_units)
    return {
        "opening_units": quantize_units(opening_units),
        "units_issued": quantize_units(units_issued),
        "units_redeemed": quantize_units(units_redeemed),
        "closing_units": quantize_units(closing_units),
    }


def contribution_schedule_month_summary(fund, due_month):
    schedules = ContributionSchedule.objects.filter(fund=fund, due_month=due_month)
    return {
        "expected": quantize_money(schedules.aggregate(total=Sum("expected_amount")).get("total") or Decimal("0.00")),
        "received": quantize_money(schedules.aggregate(total=Sum("amount_paid")).get("total") or Decimal("0.00")),
        "outstanding": quantize_money(schedules.aggregate(total=Sum("amount_outstanding")).get("total") or Decimal("0.00")),
        "schedules": schedules,
    }


def reconciliation_status_for_month(fund, year, month):
    reconciliations = Reconciliation.objects.filter(fund=fund, year=year, month=month)
    if not reconciliations.exists():
        return "No reconciliation"
    parts = [
        f"{item.bank_account.account_name}: {item.get_status_display()} ({item.difference})"
        for item in reconciliations.select_related("bank_account")
    ]
    return "; ".join(parts)


@transaction.atomic
def prepare_monthly_valuation(fund, year, month, actor, request=None):
    if not can_prepare_month_close(actor):
        raise PermissionDenied("You do not have permission to prepare month close.")
    period_start, period_end = get_month_period(year, month)
    monthly_valuation = (
        MonthlyValuation.objects.filter(fund=fund, year=year, month=month)
        .exclude(close_status=MonthlyValuation.CloseStatus.CANCELLED)
        .first()
    )
    created = monthly_valuation is None
    if monthly_valuation is None:
        monthly_valuation = MonthlyValuation.objects.create(
            fund=fund,
            year=year,
            month=month,
            period_start=period_start,
            period_end=period_end,
            prepared_by=actor,
            prepared_at=timezone.now(),
        )
    elif monthly_valuation.close_status == MonthlyValuation.CloseStatus.CLOSED:
        raise ValidationError("Closed monthly valuations cannot be refreshed until reopened.")

    before_state = None if created else serialize_instance(monthly_valuation)
    nav = calculate_monthly_nav(fund, period_start, period_end)
    units = calculate_monthly_unit_movements(fund, period_start, period_end)
    previous_valuation = get_previous_closed_valuation(fund, period_start)
    opening_unit_price = previous_valuation.closing_unit_price if previous_valuation else INITIAL_UNIT_PRICE
    closing_unit_price = INITIAL_UNIT_PRICE
    if units["closing_units"] > Decimal("0.000000"):
        closing_unit_price = quantize_units(nav["closing_nav"] / units["closing_units"])
    contribution_summary = contribution_schedule_month_summary(fund, period_start)

    monthly_valuation.period_start = period_start
    monthly_valuation.period_end = period_end
    monthly_valuation.opening_nav = nav["opening_nav"]
    monthly_valuation.total_contributions = nav["total_contributions"]
    monthly_valuation.total_expenses = nav["total_expenses"]
    monthly_valuation.total_income = nav["total_income"]
    monthly_valuation.total_adjustments = nav["total_adjustments"]
    monthly_valuation.investment_portfolio_value = nav["investment_portfolio_value"]
    monthly_valuation.investment_unrealised_gain_loss = nav["investment_unrealised_gain_loss"]
    monthly_valuation.closing_nav = nav["closing_nav"]
    monthly_valuation.opening_units = units["opening_units"]
    monthly_valuation.units_issued = units["units_issued"]
    monthly_valuation.units_redeemed = units["units_redeemed"]
    monthly_valuation.closing_units = units["closing_units"]
    monthly_valuation.opening_unit_price = opening_unit_price
    monthly_valuation.closing_unit_price = closing_unit_price
    monthly_valuation.contribution_schedules_expected_total = contribution_summary["expected"]
    monthly_valuation.contribution_schedules_received_total = contribution_summary["received"]
    monthly_valuation.contribution_schedules_outstanding_total = contribution_summary["outstanding"]
    monthly_valuation.reconciliation_status_summary = reconciliation_status_for_month(fund, year, month)
    monthly_valuation.prepared_by = actor
    monthly_valuation.prepared_at = timezone.now()
    if monthly_valuation.close_status == MonthlyValuation.CloseStatus.READY_FOR_REVIEW:
        monthly_valuation.close_status = MonthlyValuation.CloseStatus.DRAFT
    monthly_valuation.save()

    create_monthly_investment_snapshots(monthly_valuation, actor=actor, request=request)
    calculate_member_monthly_snapshots(monthly_valuation, actor=actor, request=request)
    refresh_month_close_checklist(monthly_valuation, actor=actor, request=request)
    write_audit_log(
        "monthly valuation created" if created else "monthly valuation refreshed",
        monthly_valuation,
        actor=actor,
        before_state=before_state,
        request=request,
    )
    return monthly_valuation


def member_snapshot_queryset(fund, period_start, period_end):
    profile_ids = set(
        MemberAccount.objects.filter(fund=fund).values_list("member_id", flat=True)
    )
    profile_ids.update(
        UnitTransaction.objects.filter(fund=fund).values_list("member_id", flat=True)
    )
    profile_ids.update(
        ContributionSchedule.objects.filter(fund=fund, due_month=period_start).values_list("member_id", flat=True)
    )
    return MemberProfile.objects.filter(pk__in=profile_ids).select_related("user", "role").order_by("membership_number")


@transaction.atomic
def calculate_member_monthly_snapshots(monthly_valuation, actor=None, request=None):
    if monthly_valuation.close_status == MonthlyValuation.CloseStatus.CLOSED:
        raise ValidationError("Closed monthly valuation snapshots cannot be regenerated until reopened.")
    snapshots = []
    for member in member_snapshot_queryset(monthly_valuation.fund, monthly_valuation.period_start, monthly_valuation.period_end):
        units = calculate_monthly_unit_movements(monthly_valuation.fund, monthly_valuation.period_start, monthly_valuation.period_end, member=member)
        opening_value = quantize_money(units["opening_units"] * monthly_valuation.opening_unit_price)
        closing_value = quantize_money(units["closing_units"] * monthly_valuation.closing_unit_price)
        contributions = (
            LedgerTransaction.objects.filter(
                fund=monthly_valuation.fund,
                member=member,
                transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION,
                status__in=[LedgerTransaction.Status.POSTED, LedgerTransaction.Status.REVERSED],
                transaction_date__range=(monthly_valuation.period_start, monthly_valuation.period_end),
            ).aggregate(total=Sum("base_amount")).get("total")
            or Decimal("0.00")
        )
        schedule = ContributionSchedule.objects.filter(
            fund=monthly_valuation.fund,
            member=member,
            due_month=monthly_valuation.period_start,
        ).first()
        status_summary = schedule.get_status_display() if schedule else "Not scheduled"
        snapshot, _ = MemberMonthlySnapshot.objects.update_or_create(
            monthly_valuation=monthly_valuation,
            member=member,
            defaults={
                "fund": monthly_valuation.fund,
                "year": monthly_valuation.year,
                "month": monthly_valuation.month,
                "opening_units": units["opening_units"],
                "units_issued": units["units_issued"],
                "units_redeemed": units["units_redeemed"],
                "closing_units": units["closing_units"],
                "opening_value": opening_value,
                "contributions": quantize_money(contributions),
                "expenses_allocated": Decimal("0.00"),
                "income_allocated": Decimal("0.00"),
                "adjustments_allocated": Decimal("0.00"),
                "closing_value": closing_value,
                "unit_price": monthly_valuation.closing_unit_price,
                "contribution_status_summary": status_summary,
            },
        )
        snapshots.append(snapshot)
    write_audit_log(
        "member snapshots generated",
        monthly_valuation,
        actor=actor,
        reason=f"{len(snapshots)} snapshot(s)",
        request=request,
    )
    return snapshots


@transaction.atomic
def refresh_month_close_checklist(monthly_valuation, actor=None, request=None):
    checklist, _ = MonthCloseChecklist.objects.get_or_create(monthly_valuation=monthly_valuation)
    before_state = serialize_instance(checklist)
    schedules = ContributionSchedule.objects.filter(
        fund=monthly_valuation.fund,
        due_month=monthly_valuation.period_start,
    )
    active_members = MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).count()
    reviewed_statuses = [
        ContributionSchedule.Status.PAID,
        ContributionSchedule.Status.PARTIAL,
        ContributionSchedule.Status.MISSED,
        ContributionSchedule.Status.WAIVED,
        ContributionSchedule.Status.CANCELLED,
    ]
    partial_or_missed = schedules.filter(
        status__in=[ContributionSchedule.Status.PARTIAL, ContributionSchedule.Status.MISSED]
    )
    bank_lines = BankStatementLine.objects.filter(
        bank_account__fund=monthly_valuation.fund,
        transaction_date__range=(monthly_valuation.period_start, monthly_valuation.period_end),
    )
    bank_imports = BankStatementImport.objects.filter(
        bank_account__fund=monthly_valuation.fund,
        lines__transaction_date__range=(monthly_valuation.period_start, monthly_valuation.period_end),
    ).distinct()
    reconciliations = Reconciliation.objects.filter(
        fund=monthly_valuation.fund,
        year=monthly_valuation.year,
        month=monthly_valuation.month,
    )
    checklist.contribution_schedules_generated = active_members > 0 and schedules.count() >= active_members
    checklist.contribution_schedules_reviewed = schedules.exists() and not schedules.exclude(status__in=reviewed_statuses).exists()
    checklist.no_pending_contribution_schedules = not schedules.filter(status=ContributionSchedule.Status.PENDING).exists()
    checklist.missed_contributions_reviewed = not partial_or_missed.filter(notes__exact="").exists()
    checklist.bank_imports_reviewed = bank_imports.exists()
    checklist.reconciliation_exists = reconciliations.exists()
    checklist.reconciliation_reconciled = reconciliations.filter(
        status__in=[Reconciliation.Status.RECONCILED, Reconciliation.Status.LOCKED],
        difference=Decimal("0.00"),
    ).exists()
    checklist.no_unmatched_bank_lines = not bank_lines.filter(match_status=BankStatementLine.MatchStatus.UNMATCHED).exists()
    active_investment_holdings = InvestmentHolding.objects.filter(
        fund=monthly_valuation.fund,
        status=InvestmentHolding.Status.ACTIVE,
        quantity__gt=Decimal("0.000000"),
    ).select_related("asset")
    stale_investment_holdings = [
        holding.pk
        for holding in active_investment_holdings
        if not InvestmentValuation.objects.filter(
            asset=holding.asset,
            status=InvestmentValuation.Status.APPROVED,
            valuation_date__lte=monthly_valuation.period_end,
        ).exists()
    ]
    checklist.investments_reviewed = not active_investment_holdings.exists() or monthly_valuation.investment_snapshots.exists()
    checklist.active_investments_valued = not stale_investment_holdings
    open_risks = _active_risk_qs(monthly_valuation.fund)
    open_critical = [
        risk
        for risk in open_risks.filter(severity=InvestmentRiskCheck.Severity.CRITICAL)
        if not _risk_check_has_valid_exception(risk, as_of_date=monthly_valuation.period_end)
    ]
    checklist.investment_open_critical_risks = len(open_critical)
    checklist.investment_open_high_risks = open_risks.filter(severity=InvestmentRiskCheck.Severity.HIGH).count()
    checklist.investment_missing_valuations = open_risks.filter(check_type=InvestmentRiskCheck.CheckType.MISSING_VALUATION).count()
    checklist.investment_stale_valuations = open_risks.filter(check_type=InvestmentRiskCheck.CheckType.STALE_VALUATION).count()
    checklist.investment_unexpired_exceptions = InvestmentPolicyException.objects.filter(
        fund=monthly_valuation.fund,
        status=InvestmentPolicyException.Status.APPROVED,
    ).filter(Q(expiry_date__isnull=True) | Q(expiry_date__gte=monthly_valuation.period_end)).count()
    checklist.investment_accepted_risks = InvestmentRiskCheck.objects.filter(
        fund=monthly_valuation.fund,
        status=InvestmentRiskCheck.Status.ACCEPTED_EXCEPTION,
    ).count()
    active_loans = LoanAccount.objects.filter(fund=monthly_valuation.fund, status=LoanAccount.Status.ACTIVE)
    approved_not_disbursed = LoanAccount.objects.filter(
        fund=monthly_valuation.fund,
        status__in=[
            LoanAccount.Status.APPROVED_NOT_DISBURSED,
            LoanAccount.Status.PENDING_DISBURSEMENT_EVIDENCE,
        ],
    )
    due_schedules = LoanRepaymentSchedule.objects.filter(
        loan_account__fund=monthly_valuation.fund,
        due_date__lte=monthly_valuation.period_end,
        status__in=[
            LoanRepaymentSchedule.Status.SCHEDULED,
            LoanRepaymentSchedule.Status.PARTIALLY_PAID,
            LoanRepaymentSchedule.Status.OVERDUE,
        ],
    )
    overdue_schedules = due_schedules.filter(due_date__lt=timezone.localdate()).exclude(status=LoanRepaymentSchedule.Status.PAID)
    checklist.loan_active_count = active_loans.count()
    checklist.loan_approved_not_disbursed_count = approved_not_disbursed.count()
    checklist.loan_outstanding_total = quantize_money(active_loans.aggregate(total=Sum("outstanding_total")).get("total") or Decimal("0.00"))
    checklist.loan_repayments_due_count = due_schedules.count()
    checklist.loan_repayments_due_total = quantize_money(
        sum(
            (schedule.total_due - schedule.total_paid for schedule in due_schedules),
            Decimal("0.00"),
        )
    )
    checklist.loan_repayments_overdue_count = overdue_schedules.count()
    checklist.loan_unreconciled_activity_count = LoanRepayment.objects.filter(
        loan_account__fund=monthly_valuation.fund,
        status=LoanRepayment.Status.DRAFT,
        repayment_date__lte=monthly_valuation.period_end,
    ).count()
    active_arrears = LoanArrearsRecord.objects.filter(
        fund=monthly_valuation.fund,
        status__in=[
            LoanArrearsRecord.Status.OPEN,
            LoanArrearsRecord.Status.PARTIALLY_RESOLVED,
            LoanArrearsRecord.Status.ACCEPTED_RISK,
        ],
    )
    high_critical_arrears = active_arrears.filter(
        severity__in=[
            LoanArrearsRecord.Severity.HIGH,
            LoanArrearsRecord.Severity.CRITICAL,
        ]
    )
    pending_restructures = LoanRestructureRequest.objects.filter(
        fund=monthly_valuation.fund,
        status__in=[
            LoanRestructureRequest.Status.SUBMITTED,
            LoanRestructureRequest.Status.UNDER_REVIEW,
            LoanRestructureRequest.Status.APPROVED,
        ],
    )
    pending_writeoffs = LoanWriteOffRequest.objects.filter(
        fund=monthly_valuation.fund,
        status__in=[
            LoanWriteOffRequest.Status.SUBMITTED,
            LoanWriteOffRequest.Status.UNDER_REVIEW,
            LoanWriteOffRequest.Status.APPROVED,
        ],
    )
    active_exposures = LoanGuarantorExposure.objects.filter(
        fund=monthly_valuation.fund,
        status__in=[
            LoanGuarantorExposure.Status.ACTIVE,
            LoanGuarantorExposure.Status.REDUCED,
            LoanGuarantorExposure.Status.CALLED,
            LoanGuarantorExposure.Status.DISPUTED,
        ],
    )
    loan_risk_policy = get_active_loan_risk_policy(monthly_valuation.fund)
    checklist.loan_active_arrears_count = active_arrears.count()
    checklist.loan_high_critical_arrears_count = high_critical_arrears.count()
    checklist.loan_overdue_total = quantize_money(active_arrears.aggregate(total=Sum("total_overdue")).get("total") or Decimal("0.00"))
    checklist.loan_pending_restructure_count = pending_restructures.count()
    checklist.loan_pending_writeoff_count = pending_writeoffs.count()
    checklist.loan_guarantor_exposure_total = quantize_money(active_exposures.aggregate(total=Sum("current_exposure_amount")).get("total") or Decimal("0.00"))
    checklist.loan_no_blocking_critical_arrears = not (
        loan_risk_policy.block_month_close_on_critical_loan_arrears
        and active_arrears.filter(severity=LoanArrearsRecord.Severity.CRITICAL).exists()
    )
    period_distributions = DistributionDeclaration.objects.filter(
        fund=monthly_valuation.fund,
        eligibility_date__range=(monthly_valuation.period_start, monthly_valuation.period_end),
    )
    checklist.distribution_draft_or_approved_not_posted_count = period_distributions.filter(
        status__in=[
            DistributionDeclaration.Status.DRAFT,
            DistributionDeclaration.Status.SUBMITTED,
            DistributionDeclaration.Status.UNDER_REVIEW,
            DistributionDeclaration.Status.APPROVED,
            DistributionDeclaration.Status.ENTITLEMENT_CALCULATED,
        ],
    ).count()
    checklist.distribution_posted_not_completed_count = period_distributions.filter(
        status__in=[
            DistributionDeclaration.Status.POSTED,
            DistributionDeclaration.Status.PAYMENT_IN_PROGRESS,
        ],
    ).count()
    checklist.distribution_pending_payment_evidence_count = DistributionPaymentEvidence.objects.filter(
        distribution_declaration__in=period_distributions,
        verification_status=DistributionPaymentEvidence.VerificationStatus.PENDING,
    ).count()
    checklist.distribution_period_amount = quantize_money(
        period_distributions.filter(
            status__in=[
                DistributionDeclaration.Status.POSTED,
                DistributionDeclaration.Status.PAYMENT_IN_PROGRESS,
                DistributionDeclaration.Status.COMPLETED,
            ],
        ).aggregate(total=Sum("total_distribution_amount")).get("total")
        or Decimal("0.00")
    )
    checklist.distribution_reversed_count = period_distributions.filter(status=DistributionDeclaration.Status.REVERSED).count()
    policy_warning_count = 0
    for distribution in period_distributions.exclude(status__in=[DistributionDeclaration.Status.CANCELLED, DistributionDeclaration.Status.REVERSED]):
        checks = validate_distribution_preconditions(distribution, actor=actor)
        policy_warning_count += len(checks["warnings"]) + len(checks["failures"])
    checklist.distribution_policy_warning_count = policy_warning_count
    checklist.distribution_no_blocking_policy_warnings = policy_warning_count == 0
    has_active_investments = active_investment_holdings.exists()
    checklist.investment_risk_review_completed = (
        not has_active_investments
        or InvestmentRiskReview.objects.filter(
            fund=monthly_valuation.fund,
            review_type=InvestmentRiskReview.ReviewType.PRE_MONTH_CLOSE,
            status__in=[InvestmentRiskReview.Status.COMPLETED, InvestmentRiskReview.Status.APPROVED],
            linked_monthly_valuation=monthly_valuation,
        ).exists()
    )
    risk_policy = get_active_investment_risk_policy(monthly_valuation.fund)
    checklist.investment_no_blocking_critical_risks = not (
        risk_policy.block_month_close_on_critical_breach and open_critical
    )
    checklist.member_snapshots_generated = monthly_valuation.member_snapshots.exists()
    checklist.save()
    write_audit_log(
        "checklist generated/refreshed",
        checklist,
        actor=actor,
        before_state=before_state,
        request=request,
    )
    return checklist


@transaction.atomic
def mark_checklist_items_reviewed(monthly_valuation, actor, *, ledger_reviewed=False, audit_log_reviewed=False, notes="", request=None):
    if not can_prepare_month_close(actor):
        raise PermissionDenied("You do not have permission to review close checklist items.")
    if monthly_valuation.close_status == MonthlyValuation.CloseStatus.CLOSED:
        raise ValidationError("Closed month checklist cannot be edited until reopened.")
    checklist = refresh_month_close_checklist(monthly_valuation, actor=actor, request=request)
    before_state = serialize_instance(checklist)
    if ledger_reviewed:
        checklist.ledger_reviewed = True
    if audit_log_reviewed:
        checklist.audit_log_reviewed = True
    if notes:
        checklist.notes = notes
    checklist.save(update_fields=["ledger_reviewed", "audit_log_reviewed", "notes", "updated_at"])
    write_audit_log(
        "checklist item manually reviewed",
        checklist,
        actor=actor,
        before_state=before_state,
        reason=notes,
        request=request,
    )
    return checklist


@transaction.atomic
def mark_month_ready_for_review(monthly_valuation, actor, request=None):
    if not can_prepare_month_close(actor):
        raise PermissionDenied("You do not have permission to mark a month ready for review.")
    if monthly_valuation.close_status in {MonthlyValuation.CloseStatus.CLOSED, MonthlyValuation.CloseStatus.CANCELLED}:
        raise ValidationError("This monthly valuation cannot be marked ready for review.")
    checklist = refresh_month_close_checklist(monthly_valuation, actor=actor, request=request)
    if not checklist.is_clean:
        raise ValidationError("Checklist is not clean. Resolve warnings before marking ready for review.")
    before_state = serialize_instance(monthly_valuation)
    monthly_valuation.close_status = MonthlyValuation.CloseStatus.READY_FOR_REVIEW
    monthly_valuation.reviewed_by = actor
    monthly_valuation.reviewed_at = timezone.now()
    monthly_valuation.save(update_fields=["close_status", "reviewed_by", "reviewed_at", "updated_at"])
    write_audit_log("valuation marked ready for review", monthly_valuation, actor=actor, before_state=before_state, request=request)
    return monthly_valuation


def close_month(monthly_valuation, actor, reason=None, override=False, request=None):
    if not can_close_month(actor):
        raise PermissionDenied("Only a Founder Admin can close a month.")
    monthly_valuation = MonthlyValuation.objects.select_related("fund").get(pk=monthly_valuation.pk)
    if monthly_valuation.close_status == MonthlyValuation.CloseStatus.CLOSED:
        raise ValidationError("This month is already closed.")
    if monthly_valuation.close_status == MonthlyValuation.CloseStatus.CANCELLED:
        raise ValidationError("Cancelled monthly valuations cannot be closed.")
    from .integrity import ensure_integrity_allows_workflow

    ensure_integrity_allows_workflow(monthly_valuation.fund, "month_close", actor)
    active_investments = _active_investment_holdings(monthly_valuation.fund).exists()
    risk_policy = get_active_investment_risk_policy(monthly_valuation.fund)
    if active_investments:
        run_investment_risk_review(
            monthly_valuation.fund,
            actor=actor,
            review_type=InvestmentRiskReview.ReviewType.PRE_MONTH_CLOSE,
            monthly_valuation=monthly_valuation,
            as_of_date=monthly_valuation.period_end,
            request=request,
        )
    blocking_risks = unresolved_blocking_investment_risks(monthly_valuation.fund, monthly_valuation=monthly_valuation)
    if active_investments and risk_policy.block_month_close_on_critical_breach and blocking_risks:
        write_audit_log(
            "month close blocked by investment risk policy",
            monthly_valuation,
            actor=actor,
            reason=f"{len(blocking_risks)} unresolved critical investment risk(s).",
            request=request,
        )
        raise ValidationError("Month close blocked by unresolved critical investment risk.")
    with transaction.atomic():
        monthly_valuation = MonthlyValuation.objects.select_for_update().get(pk=monthly_valuation.pk)
        if monthly_valuation.close_status == MonthlyValuation.CloseStatus.CLOSED:
            raise ValidationError("This month is already closed.")
        if monthly_valuation.close_status == MonthlyValuation.CloseStatus.CANCELLED:
            raise ValidationError("Cancelled monthly valuations cannot be closed.")
        create_monthly_investment_snapshots(monthly_valuation, actor=actor, request=request)
        calculate_member_monthly_snapshots(monthly_valuation, actor=actor, request=request)
        checklist = refresh_month_close_checklist(monthly_valuation, actor=actor, request=request)
        if not checklist.is_clean:
            if not override:
                raise ValidationError("Checklist has failures. Founder Admin override with reason is required.")
            if not (reason or "").strip():
                raise ValidationError("Closing with checklist failures requires a reason.")
        before_state = serialize_instance(monthly_valuation)
        monthly_valuation.close_status = MonthlyValuation.CloseStatus.CLOSED
        monthly_valuation.approved_by = actor
        monthly_valuation.closed_at = timezone.now()
        monthly_valuation.approval_notes = reason or ""
        monthly_valuation.save(update_fields=["close_status", "approved_by", "closed_at", "approval_notes", "updated_at"])
        write_audit_log(
            "month closed with override" if override and not checklist.is_clean else "month closed",
            monthly_valuation,
            actor=actor,
            before_state=before_state,
            reason=reason,
            request=request,
        )
        return monthly_valuation


@transaction.atomic
def reopen_month(monthly_valuation, actor, reason, request=None):
    if not is_founder_admin(actor):
        raise PermissionDenied("Only a Founder Admin can reopen a closed month.")
    if not reason.strip():
        raise ValidationError("Reopening a month requires a reason.")
    monthly_valuation = MonthlyValuation.objects.select_for_update().get(pk=monthly_valuation.pk)
    if monthly_valuation.close_status != MonthlyValuation.CloseStatus.CLOSED:
        raise ValidationError("Only closed months can be reopened.")
    for statement in MemberMonthlyStatement.objects.filter(monthly_valuation=monthly_valuation).exclude(
        status=MemberMonthlyStatement.Status.VOIDED
    ):
        void_statement(statement, actor, f"Monthly valuation reopened: {reason}", request=request)
    before_state = serialize_instance(monthly_valuation)
    monthly_valuation.close_status = MonthlyValuation.CloseStatus.REOPENED
    monthly_valuation.reopened_at = timezone.now()
    monthly_valuation.close_notes = reason
    monthly_valuation.save(update_fields=["close_status", "reopened_at", "close_notes", "updated_at"])
    write_audit_log("month reopened", monthly_valuation, actor=actor, before_state=before_state, reason=reason, request=request)
    return monthly_valuation


@transaction.atomic
def cancel_monthly_valuation(monthly_valuation, actor, reason, request=None):
    if not is_founder_admin(actor):
        raise PermissionDenied("Only a Founder Admin can cancel a draft valuation.")
    if not reason.strip():
        raise ValidationError("Cancelling a monthly valuation requires a reason.")
    monthly_valuation = MonthlyValuation.objects.select_for_update().get(pk=monthly_valuation.pk)
    if monthly_valuation.close_status == MonthlyValuation.CloseStatus.CLOSED:
        raise ValidationError("Closed monthly valuations must be reopened before cancellation.")
    before_state = serialize_instance(monthly_valuation)
    monthly_valuation.close_status = MonthlyValuation.CloseStatus.CANCELLED
    monthly_valuation.close_notes = reason
    monthly_valuation.save(update_fields=["close_status", "close_notes", "updated_at"])
    write_audit_log("draft valuation cancelled", monthly_valuation, actor=actor, before_state=before_state, reason=reason, request=request)
    return monthly_valuation


from .operations import (  # noqa: E402,F401
    calculate_file_checksum,
    cleanup_old_backup_records,
    create_database_backup,
    create_data_export,
    create_full_backup,
    create_media_backup,
    create_restore_test_record,
    create_restore_verification_test,
    generate_export_file,
    mark_restore_test_failed,
    mark_restore_test_passed,
    operations_status_context,
    protected_backup_download,
    protected_export_download,
    verify_backup,
)

from .reporting import (  # noqa: E402,F401
    archive_export_pack,
    complete_year_end_checklist,
    create_all_member_annual_summaries,
    create_export_pack,
    create_member_annual_summary,
    create_reporting_period,
    create_year_end_checklist,
    finalise_reporting_period,
    generate_accountant_pack,
    generate_auditor_pack,
    generate_evidence_index,
    generate_export_pack,
    generate_member_pack,
    get_export_policy,
    prepare_reporting_period,
    protected_export_pack_download,
    reconcile_export_packs,
    refresh_year_end_checklist,
    review_reporting_period,
)
