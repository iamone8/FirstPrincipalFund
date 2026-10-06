import csv
import hashlib
import json
import zipfile
from decimal import Decimal
from io import StringIO
from pathlib import Path
from uuid import uuid4

from django.apps import apps
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.http import FileResponse
from django.utils import timezone

from accounts.models import MemberProfile

from .models import (
    AuditLog,
    Currency,
    ExportPack,
    ExportPackDecision,
    ExportPackItem,
    ExportPolicySetting,
    Fund,
    LedgerTransaction,
    MemberAccount,
    MemberAnnualSummary,
    MemberMonthlySnapshot,
    MonthlyValuation,
    ReportingPeriod,
    YearEndChecklist,
)
from .operations import ensure_operations_directories


ZERO_MONEY = Decimal("0.00")
ZERO_UNITS = Decimal("0.000000")
ONE_UNIT_PRICE = Decimal("1.000000")

ACCOUNTANT_PACK_SECTIONS = [
    "members",
    "member_annual_summaries",
    "contributions",
    "withdrawals",
    "distributions",
    "loans",
    "investments",
    "portfolio_performance",
    "monthly_close",
    "bank_reconciliation",
    "ledger",
    "evidence_index",
]

AUDITOR_PACK_SECTIONS = ACCOUNTANT_PACK_SECTIONS + [
    "governance",
    "audit_logs",
    "security",
    "operations",
]

MEMBER_PACK_SECTIONS = [
    "member_annual_summary",
    "member_contributions",
    "member_withdrawals",
    "member_distributions",
    "member_loans",
    "member_statements",
]


def user_role_name(user):
    if not getattr(user, "is_authenticated", False):
        return None
    try:
        return user.profile.role.name
    except Exception:
        return None


def is_founder_admin(user):
    return bool(getattr(user, "is_authenticated", False) and (user.is_superuser or user_role_name(user) == "Founder Admin"))


def is_treasurer(user):
    return user_role_name(user) == "Treasurer"


def is_secretary(user):
    return user_role_name(user) == "Secretary"


def is_auditor(user):
    return user_role_name(user) == "Auditor"


def is_member_user(user):
    return user_role_name(user) in {"Founder Member", "Read-Only Member"}


def can_view_reporting(user):
    return bool(is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user))


def can_manage_reporting_periods(user):
    return is_founder_admin(user)


def can_prepare_reporting_period(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_review_reporting_period(user):
    return is_founder_admin(user)


def can_update_export_policy(user):
    return is_founder_admin(user)


def can_prepare_member_summaries(user):
    return is_founder_admin(user) or is_treasurer(user)


def can_create_export_pack(user, pack_type, policy=None):
    if is_founder_admin(user):
        return True
    if is_auditor(user):
        return False
    if is_treasurer(user) and pack_type in {
        ExportPack.PackType.ACCOUNTANT_PACK,
        ExportPack.PackType.TAX_SUPPORTING_PACK,
        ExportPack.PackType.YEAR_END_PACK,
    }:
        return bool(policy is None or policy.allow_treasurer_finance_export_download)
    return False


def can_download_export_pack(user, export_pack):
    policy = get_export_policy(export_pack.fund)
    if is_founder_admin(user):
        return True
    if is_auditor(user) and policy.allow_auditor_export_download:
        return export_pack.pack_type in {
            ExportPack.PackType.AUDITOR_PACK,
            ExportPack.PackType.ACCOUNTANT_PACK,
            ExportPack.PackType.TAX_SUPPORTING_PACK,
            ExportPack.PackType.YEAR_END_PACK,
        }
    if is_treasurer(user) and policy.allow_treasurer_finance_export_download:
        return export_pack.pack_type in {
            ExportPack.PackType.ACCOUNTANT_PACK,
            ExportPack.PackType.TAX_SUPPORTING_PACK,
            ExportPack.PackType.YEAR_END_PACK,
        }
    if export_pack.pack_type == ExportPack.PackType.MEMBER_PACK and policy.allow_member_export_download:
        member_id = str((export_pack.filters or {}).get("member_id", ""))
        try:
            return str(user.profile.pk) == member_id
        except Exception:
            return False
    return False


def can_view_member_annual_summary(user, summary):
    if can_view_reporting(user):
        return True
    if not summary.member_visible:
        return False
    try:
        return summary.member_id == user.profile.pk
    except Exception:
        return False


def make_reporting_reference(prefix):
    return f"{prefix}-{timezone.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8].upper()}"


def reporting_pack_path(export_pack):
    _, export_root = ensure_operations_directories()
    report_root = export_root / "reporting_packs"
    report_root.mkdir(parents=True, exist_ok=True)
    return report_root / export_pack.filename


def calculate_file_checksum(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as file_obj:
        for chunk in iter(lambda: file_obj.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_reporting_audit(action, instance, actor=None, reason=None, before_state=None, after_state=None, request=None):
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        model_name=instance.__class__.__name__,
        object_id=str(instance.pk),
        before_state=before_state,
        after_state=after_state or {"object": str(instance), "status": getattr(instance, "status", "")},
        ip_address=request.META.get("REMOTE_ADDR") if request is not None else None,
        user_agent=request.META.get("HTTP_USER_AGENT", "") if request is not None else "",
        reason=reason,
    )


def create_export_decision(decision_type, actor=None, notes="", export_pack=None, reporting_period=None, member_summary=None, checklist=None, before_state=None, after_state=None):
    return ExportPackDecision.objects.create(
        export_pack=export_pack,
        reporting_period=reporting_period,
        member_summary=member_summary,
        checklist=checklist,
        decision_type=decision_type,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        decision_notes=notes or "",
        before_state=before_state,
        after_state=after_state,
    )


def _safe_notification(event_type, recipient, actor=None, context=None, related_object=None):
    if recipient is None:
        return None
    try:
        from .services import queue_created_notification

        return queue_created_notification(
            event_type=event_type,
            recipient_user=recipient,
            context=context or {},
            related_object=related_object,
            actor=actor,
        )
    except Exception as exc:
        target = Fund.objects.order_by("id").first() or recipient
        write_reporting_audit("notification failed during reporting workflow", target, actor=actor, reason=str(exc))
        return None


def get_export_policy(fund):
    from .pilot_read_only import read_default_or_create
    policy, _ = read_default_or_create(ExportPolicySetting, fund=fund)
    return policy


def create_reporting_period(fund, actor, **data):
    if not can_manage_reporting_periods(actor):
        raise PermissionDenied("Only Founder Admin can create reporting periods.")
    policy = get_export_policy(fund)
    base_currency = data.get("base_currency") or fund.base_currency
    disclaimer = data.get("disclaimer_text") or policy.export_disclaimer_text
    period = ReportingPeriod.objects.create(
        fund=fund,
        period_reference=data.get("period_reference") or make_reporting_reference("RPT"),
        period_type=data.get("period_type") or ReportingPeriod.PeriodType.ANNUAL,
        title=data.get("title") or f"{fund.name} reporting period",
        start_date=data["start_date"],
        end_date=data["end_date"],
        reporting_basis=data.get("reporting_basis") or ReportingPeriod.ReportingBasis.CASH,
        base_currency=base_currency,
        notes=data.get("notes") or "",
        disclaimer_text=disclaimer,
    )
    create_export_decision(ExportPackDecision.DecisionType.PERIOD_CREATED, actor=actor, reporting_period=period, notes=period.notes)
    write_reporting_audit("reporting period created", period, actor=actor, reason=period.notes)
    return period


def prepare_reporting_period(reporting_period, actor, notes=""):
    if not can_prepare_reporting_period(actor):
        raise PermissionDenied("You do not have permission to prepare reporting periods.")
    if reporting_period.status not in {ReportingPeriod.Status.DRAFT, ReportingPeriod.Status.REVIEWED}:
        raise ValidationError("Only draft or reviewed reporting periods can be prepared.")
    reporting_period._allow_reporting_update = True
    reporting_period.status = ReportingPeriod.Status.PREPARED
    reporting_period.prepared_by = actor
    reporting_period.prepared_at = timezone.now()
    if notes:
        reporting_period.notes = f"{reporting_period.notes}\n{notes}".strip()
    reporting_period.save(update_fields=["status", "prepared_by", "prepared_at", "notes", "updated_at"])
    create_export_decision(ExportPackDecision.DecisionType.PERIOD_PREPARED, actor=actor, reporting_period=reporting_period, notes=notes)
    write_reporting_audit("reporting period prepared", reporting_period, actor=actor, reason=notes)
    return reporting_period


def review_reporting_period(reporting_period, actor, notes=""):
    if not can_review_reporting_period(actor):
        raise PermissionDenied("Only Founder Admin can review reporting periods.")
    if reporting_period.status != ReportingPeriod.Status.PREPARED:
        raise ValidationError("Only prepared reporting periods can be reviewed.")
    reporting_period._allow_reporting_update = True
    reporting_period.status = ReportingPeriod.Status.REVIEWED
    reporting_period.reviewed_by = actor
    reporting_period.reviewed_at = timezone.now()
    if notes:
        reporting_period.notes = f"{reporting_period.notes}\n{notes}".strip()
    reporting_period.save(update_fields=["status", "reviewed_by", "reviewed_at", "notes", "updated_at"])
    create_export_decision(ExportPackDecision.DecisionType.PERIOD_REVIEWED, actor=actor, reporting_period=reporting_period, notes=notes)
    write_reporting_audit("reporting period reviewed", reporting_period, actor=actor, reason=notes)
    return reporting_period


def finalise_reporting_period(reporting_period, actor, reason):
    if not can_manage_reporting_periods(actor):
        raise PermissionDenied("Only Founder Admin can finalise reporting periods.")
    if not (reason or "").strip():
        raise ValidationError("A finalisation reason is required.")
    if reporting_period.status not in {ReportingPeriod.Status.PREPARED, ReportingPeriod.Status.REVIEWED}:
        raise ValidationError("Only prepared or reviewed reporting periods can be finalised.")
    reporting_period._allow_reporting_update = True
    reporting_period.status = ReportingPeriod.Status.FINALISED
    reporting_period.finalised_by = actor
    reporting_period.finalised_at = timezone.now()
    reporting_period.finalisation_reason = reason.strip()
    reporting_period.save(update_fields=["status", "finalised_by", "finalised_at", "finalisation_reason", "updated_at"])
    create_export_decision(ExportPackDecision.DecisionType.PERIOD_FINALISED, actor=actor, reporting_period=reporting_period, notes=reason)
    write_reporting_audit("reporting period finalised", reporting_period, actor=actor, reason=reason)
    return reporting_period


def create_year_end_checklist(reporting_period, actor=None):
    from .pilot_read_only import read_default_or_create
    checklist, created = read_default_or_create(YearEndChecklist,
        reporting_period=reporting_period,
        defaults={"checklist_reference": make_reporting_reference("YEC")},
    )
    if created:
        create_export_decision(ExportPackDecision.DecisionType.CHECKLIST_REFRESHED, actor=actor, reporting_period=reporting_period, checklist=checklist, notes="Checklist created.")
        write_reporting_audit("year-end checklist created", checklist, actor=actor)
    return checklist


def _exists(model_label, **filters):
    try:
        return apps.get_model(model_label).objects.filter(**filters).exists()
    except Exception:
        return False


def _count(model_label, **filters):
    try:
        return apps.get_model(model_label).objects.filter(**filters).count()
    except Exception:
        return 0


def refresh_year_end_checklist(checklist, actor=None):
    period = checklist.reporting_period
    issues = []

    pending_contributions = _count(
        "fund.ContributionSchedule",
        fund=period.fund,
        due_month__range=(period.start_date, period.end_date),
        status__in=["scheduled", "pending", "overdue"],
    )
    checklist.contributions_reviewed = pending_contributions == 0
    if pending_contributions:
        issues.append(f"{pending_contributions} contribution schedule(s) still open.")

    open_withdrawals = _count(
        "fund.WithdrawalRequest",
        fund=period.fund,
        created_at__date__range=(period.start_date, period.end_date),
        status__in=["submitted", "under_review", "approved"],
    )
    checklist.withdrawals_reviewed = open_withdrawals == 0
    if open_withdrawals:
        issues.append(f"{open_withdrawals} withdrawal request(s) still open.")

    open_distributions = _count(
        "fund.DistributionDeclaration",
        fund=period.fund,
        eligibility_date__range=(period.start_date, period.end_date),
        status__in=["draft", "submitted", "under_review", "approved", "calculated"],
    )
    checklist.distributions_reviewed = open_distributions == 0
    if open_distributions:
        issues.append(f"{open_distributions} distribution declaration(s) not completed.")

    open_loans = _count(
        "fund.LoanApplication",
        fund=period.fund,
        created_at__date__range=(period.start_date, period.end_date),
        status__in=["submitted", "under_review", "approved"],
    )
    checklist.loans_reviewed = open_loans == 0
    if open_loans:
        issues.append(f"{open_loans} loan application(s) still open.")

    open_investments = _count(
        "fund.InvestmentTransaction",
        fund=period.fund,
        transaction_date__range=(period.start_date, period.end_date),
        status__in=["draft", "submitted", "approved"],
    )
    checklist.investments_reviewed = open_investments == 0
    if open_investments:
        issues.append(f"{open_investments} investment transaction(s) not posted/reversed.")

    checklist.bank_reconciliations_reviewed = _exists(
        "fund.Reconciliation",
        fund=period.fund,
        period_start__lte=period.end_date,
        period_end__gte=period.start_date,
        status__in=["reconciled", "locked"],
    )
    if not checklist.bank_reconciliations_reviewed:
        issues.append("No reconciled or locked bank reconciliation found for the period.")

    monthly_valuations = MonthlyValuation.objects.filter(
        fund=period.fund,
        period_start__lte=period.end_date,
        period_end__gte=period.start_date,
    )
    checklist.monthly_closes_completed = monthly_valuations.exists() and not monthly_valuations.exclude(close_status=MonthlyValuation.CloseStatus.CLOSED).exists()
    if not checklist.monthly_closes_completed:
        issues.append("One or more monthly valuations are missing or not closed.")

    snapshot_count = MemberMonthlySnapshot.objects.filter(
        fund=period.fund,
        monthly_valuation__in=monthly_valuations.filter(close_status=MonthlyValuation.CloseStatus.CLOSED),
    ).count()
    statement_count = _count(
        "fund.MemberMonthlyStatement",
        reporting_month__fund=period.fund,
        reporting_month__period_start__lte=period.end_date,
        reporting_month__period_end__gte=period.start_date,
        status__in=["published", "downloaded"],
    )
    checklist.statements_published = snapshot_count == 0 or statement_count >= snapshot_count
    if not checklist.statements_published:
        issues.append("Some closed monthly snapshots do not have published statements.")

    checklist.governance_documents_current = _exists("fund.GovernanceDocument", status="published", visible_to_members=True)
    if not checklist.governance_documents_current:
        issues.append("No published member-visible governance document found.")

    checklist.audit_logs_exported = ExportPackItem.objects.filter(
        export_pack__reporting_period=period,
        section=ExportPackItem.Section.AUDIT_LOGS,
        export_pack__status__in=[ExportPack.Status.COMPLETED, ExportPack.Status.DOWNLOADED],
    ).exists()

    checklist.backups_verified = _exists("fund.BackupRecord", status__in=["verified", "restore_tested", "completed"])
    if not checklist.backups_verified:
        issues.append("No verified or restore-tested backup record found.")

    active_members = MemberAccount.objects.filter(fund=period.fund, status=MemberAccount.Status.ACTIVE).count()
    checklist.member_summaries_prepared = active_members == 0 or period.member_annual_summaries.count() >= active_members
    if not checklist.member_summaries_prepared:
        issues.append("Member annual summaries have not been prepared for all active members.")

    checklist.accountant_pack_generated = period.export_packs.filter(
        pack_type__in=[ExportPack.PackType.ACCOUNTANT_PACK, ExportPack.PackType.TAX_SUPPORTING_PACK, ExportPack.PackType.YEAR_END_PACK],
        status__in=[ExportPack.Status.COMPLETED, ExportPack.Status.DOWNLOADED],
    ).exists()
    if not checklist.accountant_pack_generated:
        issues.append("Accountant/tax-supporting export pack has not been generated.")

    checklist.auditor_pack_generated = period.export_packs.filter(
        pack_type=ExportPack.PackType.AUDITOR_PACK,
        status__in=[ExportPack.Status.COMPLETED, ExportPack.Status.DOWNLOADED],
    ).exists()
    if not checklist.auditor_pack_generated:
        issues.append("Auditor export pack has not been generated.")

    core_flags = [
        checklist.contributions_reviewed,
        checklist.withdrawals_reviewed,
        checklist.distributions_reviewed,
        checklist.loans_reviewed,
        checklist.investments_reviewed,
        checklist.bank_reconciliations_reviewed,
        checklist.monthly_closes_completed,
        checklist.statements_published,
        checklist.governance_documents_current,
        checklist.backups_verified,
        checklist.member_summaries_prepared,
        checklist.accountant_pack_generated,
        checklist.auditor_pack_generated,
    ]
    checklist.status = YearEndChecklist.Status.COMPLETED if all(core_flags) else YearEndChecklist.Status.BLOCKED
    checklist.open_issues_summary = "\n".join(issues)
    checklist.save()
    create_export_decision(
        ExportPackDecision.DecisionType.CHECKLIST_REFRESHED,
        actor=actor,
        reporting_period=period,
        checklist=checklist,
        notes=checklist.open_issues_summary or "No open issues.",
    )
    write_reporting_audit("year-end checklist refreshed", checklist, actor=actor, reason=checklist.open_issues_summary)
    return checklist


def complete_year_end_checklist(checklist, actor, notes=""):
    if not can_manage_reporting_periods(actor):
        raise PermissionDenied("Only Founder Admin can complete a year-end checklist.")
    checklist.status = YearEndChecklist.Status.COMPLETED
    checklist.completed_by = actor
    checklist.completed_at = timezone.now()
    if notes:
        checklist.notes = f"{checklist.notes}\n{notes}".strip()
    checklist.save(update_fields=["status", "completed_by", "completed_at", "notes", "updated_at"])
    create_export_decision(ExportPackDecision.DecisionType.CHECKLIST_COMPLETED, actor=actor, reporting_period=checklist.reporting_period, checklist=checklist, notes=notes)
    write_reporting_audit("year-end checklist completed", checklist, actor=actor, reason=notes)
    _safe_notification(
        "year_end_checklist_completed",
        actor,
        actor=actor,
        context={"checklist_reference": checklist.checklist_reference, "reporting_url": "/reporting/"},
        related_object=checklist,
    )
    return checklist


def _money_sum(queryset, field_name):
    value = queryset.aggregate(total=Sum(field_name)).get("total")
    return value or ZERO_MONEY


def _ledger_total(period, member, transaction_types, direction=None):
    qs = LedgerTransaction.objects.filter(
        fund=period.fund,
        member=member,
        transaction_date__range=(period.start_date, period.end_date),
        status=LedgerTransaction.Status.POSTED,
        transaction_type__in=transaction_types,
    )
    if direction:
        qs = qs.filter(direction=direction)
    return _money_sum(qs, "base_amount")


def create_member_annual_summary(reporting_period, member, actor=None):
    if actor is not None and not can_prepare_member_summaries(actor):
        raise PermissionDenied("You do not have permission to prepare member annual summaries.")
    policy = get_export_policy(reporting_period.fund)
    closed_snapshots = MemberMonthlySnapshot.objects.filter(
        fund=reporting_period.fund,
        member=member,
        monthly_valuation__close_status=MonthlyValuation.CloseStatus.CLOSED,
        monthly_valuation__period_start__lte=reporting_period.end_date,
        monthly_valuation__period_end__gte=reporting_period.start_date,
    ).select_related("monthly_valuation").order_by("monthly_valuation__period_start", "created_at")

    opening_snapshot = closed_snapshots.first()
    closing_snapshot = closed_snapshots.last()
    data_quality_notes = []
    data_quality = MemberAnnualSummary.DataQuality.COMPLETE
    if not opening_snapshot:
        data_quality = MemberAnnualSummary.DataQuality.INCOMPLETE
        data_quality_notes.append("No closed opening/source monthly snapshot found in the reporting period.")
    if not closing_snapshot:
        data_quality = MemberAnnualSummary.DataQuality.INCOMPLETE
        data_quality_notes.append("No closed closing/source monthly snapshot found in the reporting period.")

    contributions = _ledger_total(reporting_period, member, [LedgerTransaction.TransactionType.CONTRIBUTION])
    withdrawals = _ledger_total(reporting_period, member, [LedgerTransaction.TransactionType.WITHDRAWAL])
    distributions_declared = _ledger_total(reporting_period, member, [LedgerTransaction.TransactionType.MEMBER_DISTRIBUTION])
    loan_disbursements = _ledger_total(reporting_period, member, [LedgerTransaction.TransactionType.LOAN_DISBURSEMENT])
    loan_repayments = _ledger_total(
        reporting_period,
        member,
        [LedgerTransaction.TransactionType.LOAN_REPAYMENT, LedgerTransaction.TransactionType.LOAN_INTEREST],
    )

    loan_balance = ZERO_MONEY
    try:
        loan_balance = apps.get_model("fund.LoanAccount").objects.filter(fund=reporting_period.fund, member=member).aggregate(total=Sum("outstanding_total")).get("total") or ZERO_MONEY
    except Exception:
        data_quality = MemberAnnualSummary.DataQuality.WARNING if data_quality != MemberAnnualSummary.DataQuality.INCOMPLETE else data_quality
        data_quality_notes.append("Loan balance source could not be summarised from current records.")

    paid_distributions = ZERO_MONEY
    try:
        paid_distributions = apps.get_model("fund.DistributionEntitlement").objects.filter(
            declaration__fund=reporting_period.fund,
            member=member,
            declaration__eligibility_date__range=(reporting_period.start_date, reporting_period.end_date),
            status__in=["paid", "completed"],
        ).aggregate(total=Sum("net_amount")).get("total") or ZERO_MONEY
    except Exception:
        pass

    statement_count = _count(
        "fund.MemberMonthlyStatement",
        member=member,
        reporting_month__fund=reporting_period.fund,
        reporting_month__period_start__lte=reporting_period.end_date,
        reporting_month__period_end__gte=reporting_period.start_date,
        status__in=["published", "downloaded"],
    )
    ledger_count = LedgerTransaction.objects.filter(
        fund=reporting_period.fund,
        member=member,
        transaction_date__range=(reporting_period.start_date, reporting_period.end_date),
        status=LedgerTransaction.Status.POSTED,
    ).count()

    opening_value = opening_snapshot.opening_value if opening_snapshot else ZERO_MONEY
    closing_value = closing_snapshot.closing_value if closing_snapshot else ZERO_MONEY
    estimate = closing_value - opening_value - contributions + withdrawals - distributions_declared

    defaults = {
        "user": member.user,
        "currency": reporting_period.base_currency,
        "opening_units": opening_snapshot.opening_units if opening_snapshot else ZERO_UNITS,
        "closing_units": closing_snapshot.closing_units if closing_snapshot else ZERO_UNITS,
        "opening_unit_price": opening_snapshot.unit_price if opening_snapshot else ONE_UNIT_PRICE,
        "closing_unit_price": closing_snapshot.unit_price if closing_snapshot else ONE_UNIT_PRICE,
        "opening_value": opening_value,
        "closing_value": closing_value,
        "total_contributions": contributions,
        "total_withdrawal_redemptions": withdrawals,
        "total_distributions_declared": distributions_declared,
        "total_distributions_paid": paid_distributions,
        "total_loan_disbursements": loan_disbursements,
        "total_loan_repayments": loan_repayments,
        "outstanding_loan_balance": loan_balance,
        "estimated_gain_loss_info_only": estimate,
        "statement_count": statement_count,
        "source_snapshot_count": closed_snapshots.count(),
        "source_transaction_count": ledger_count,
        "disclaimer_text": policy.member_summary_disclaimer_text,
        "data_quality": data_quality,
        "data_quality_notes": "\n".join(data_quality_notes),
        "prepared_at": timezone.now(),
    }
    summary, created = MemberAnnualSummary.objects.get_or_create(
        reporting_period=reporting_period,
        member=member,
        defaults=defaults,
    )
    if not created:
        summary._allow_summary_update = True
        for field, value in defaults.items():
            setattr(summary, field, value)
        summary.save()
    create_export_decision(
        ExportPackDecision.DecisionType.SUMMARY_CREATED,
        actor=actor,
        reporting_period=reporting_period,
        member_summary=summary,
        notes="Member annual summary created or refreshed.",
    )
    write_reporting_audit("member annual summary created", summary, actor=actor)
    return summary


def create_all_member_annual_summaries(reporting_period, actor=None):
    members = MemberProfile.objects.filter(member_accounts__fund=reporting_period.fund, member_accounts__status=MemberAccount.Status.ACTIVE).distinct()
    return [create_member_annual_summary(reporting_period, member, actor=actor) for member in members]


def publish_member_annual_summary(summary, actor, notes=""):
    if not can_manage_reporting_periods(actor):
        raise PermissionDenied("Only Founder Admin can publish member annual summaries.")
    summary._allow_summary_update = True
    summary.member_visible = True
    summary.published_by = actor
    summary.published_at = timezone.now()
    summary.save(update_fields=["member_visible", "published_by", "published_at", "updated_at"])
    create_export_decision(ExportPackDecision.DecisionType.SUMMARY_PUBLISHED, actor=actor, reporting_period=summary.reporting_period, member_summary=summary, notes=notes)
    write_reporting_audit("member annual summary published", summary, actor=actor, reason=notes)
    _safe_notification(
        "member_annual_summary_published",
        summary.user,
        actor=actor,
        context={"summary_id": summary.pk, "reporting_period": summary.reporting_period.title, "summary_url": f"/reporting/my/summaries/{summary.pk}/"},
        related_object=summary,
    )
    return summary


def create_export_pack(reporting_period, actor, pack_type, title="", description="", included_sections=None, filters=None, includes_sensitive_evidence=None):
    policy = get_export_policy(reporting_period.fund)
    if not can_create_export_pack(actor, pack_type, policy=policy):
        raise PermissionDenied("You do not have permission to create this export pack.")
    include_sensitive = bool(policy.include_sensitive_evidence_by_default if includes_sensitive_evidence is None else includes_sensitive_evidence)
    if include_sensitive and not is_founder_admin(actor):
        raise PermissionDenied("Only Founder Admin can include sensitive evidence files in export packs.")
    reference = make_reporting_reference("PACK")
    filename = f"{reference}-{pack_type}.zip"
    pack = ExportPack.objects.create(
        reporting_period=reporting_period,
        fund=reporting_period.fund,
        pack_reference=reference,
        pack_type=pack_type,
        title=title or f"{reporting_period.title} {pack_type.replace('_', ' ')}",
        description=description or "",
        filename=filename,
        generated_by=actor if getattr(actor, "is_authenticated", False) else None,
        includes_sensitive_evidence=include_sensitive,
        included_sections=included_sections or [],
        filters=filters or {},
        disclaimer_text=policy.export_disclaimer_text,
    )
    create_export_decision(ExportPackDecision.DecisionType.PACK_CREATED, actor=actor, reporting_period=reporting_period, export_pack=pack)
    write_reporting_audit("export pack created", pack, actor=actor)
    return pack


def _stringify(value):
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return str(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _csv_bytes(rows):
    rows = list(rows)
    fieldnames = []
    for row in rows:
        for key in row.keys():
            if key not in fieldnames:
                fieldnames.append(key)
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames or ["message"], extrasaction="ignore")
    writer.writeheader()
    if rows:
        for row in rows:
            writer.writerow({key: _stringify(value) for key, value in row.items()})
    return buffer.getvalue().encode("utf-8"), len(rows)


def _record_pack_item(export_pack, item_type, section, title, filename, content, row_count=None, notes=""):
    ExportPackItem.objects.create(
        export_pack=export_pack,
        item_reference=make_reporting_reference("ITEM"),
        item_type=item_type,
        section=section,
        title=title,
        filename=filename,
        row_count=row_count,
        file_size_bytes=len(content),
        checksum_sha256=hashlib.sha256(content).hexdigest(),
        notes=notes,
    )


def _add_csv(archive, export_pack, section, filename, title, rows):
    content, row_count = _csv_bytes(rows)
    archive.writestr(filename, content)
    _record_pack_item(export_pack, ExportPackItem.ItemType.CSV, section, title, filename, content, row_count=row_count)
    return {"filename": filename, "title": title, "section": section, "row_count": row_count, "checksum_sha256": hashlib.sha256(content).hexdigest()}


def _add_text(archive, export_pack, section, filename, title, text, item_type=ExportPackItem.ItemType.README):
    content = text.encode("utf-8")
    archive.writestr(filename, content)
    _record_pack_item(export_pack, item_type, section, title, filename, content, row_count=None)
    return {"filename": filename, "title": title, "section": section, "row_count": None, "checksum_sha256": hashlib.sha256(content).hexdigest()}


def _model_rows(queryset, fields=None):
    model_fields = [field for field in queryset.model._meta.concrete_fields if not fields or field.name in fields or field.attname in fields]
    rows = []
    for obj in queryset.iterator():
        row = {}
        for field in model_fields:
            value = getattr(obj, field.attname)
            row[field.attname] = value
        rows.append(row)
    return rows


def _model(label):
    return apps.get_model(label)


def _filter_if_field(queryset, field_name, value):
    field_names = {field.name for field in queryset.model._meta.get_fields()}
    if field_name in field_names:
        return queryset.filter(**{field_name: value})
    return queryset


def _period_filter(queryset, period):
    model = queryset.model
    names = {field.name for field in model._meta.get_fields()}
    if "fund" in names:
        queryset = queryset.filter(fund=period.fund)
    date_filters = [
        ("transaction_date", "transaction_date__range"),
        ("eligibility_date", "eligibility_date__range"),
        ("valuation_date", "valuation_date__range"),
        ("repayment_date", "repayment_date__range"),
        ("period_start", "period_start__lte"),
        ("created_at", "created_at__date__range"),
    ]
    if "period_start" in names and "period_end" in names:
        return queryset.filter(period_start__lte=period.end_date, period_end__gte=period.start_date)
    for field_name, lookup in date_filters:
        if field_name in names:
            if lookup.endswith("__lte"):
                return queryset.filter(**{lookup: period.end_date})
            return queryset.filter(**{lookup: (period.start_date, period.end_date)})
    return queryset


def _rows_for(label, period=None, member=None, limit=None):
    try:
        queryset = _model(label).objects.all()
        if period is not None:
            queryset = _period_filter(queryset, period)
        if member is not None:
            names = {field.name for field in queryset.model._meta.get_fields()}
            if "member" in names:
                queryset = queryset.filter(member=member)
            elif "user" in names:
                queryset = queryset.filter(user=member.user)
            elif "member_profile" in names:
                queryset = queryset.filter(member_profile=member)
        if limit:
            queryset = queryset[:limit]
        return _model_rows(queryset)
    except Exception as exc:
        return [{"warning": f"{label} could not be exported", "detail": str(exc)}]


def _summary_rows(period, member=None):
    queryset = period.member_annual_summaries.select_related("member", "user", "currency")
    if member is not None:
        queryset = queryset.filter(member=member)
    rows = []
    for summary in queryset:
        rows.append(
            {
                "summary_id": summary.pk,
                "member_number": summary.member.membership_number,
                "member_email": summary.user.email if summary.user else "",
                "period": summary.reporting_period.title,
                "currency": summary.currency.code,
                "opening_units": summary.opening_units,
                "closing_units": summary.closing_units,
                "opening_value": summary.opening_value,
                "closing_value": summary.closing_value,
                "total_contributions": summary.total_contributions,
                "total_withdrawal_redemptions": summary.total_withdrawal_redemptions,
                "total_distributions_declared": summary.total_distributions_declared,
                "total_distributions_paid": summary.total_distributions_paid,
                "total_loan_disbursements": summary.total_loan_disbursements,
                "total_loan_repayments": summary.total_loan_repayments,
                "outstanding_loan_balance": summary.outstanding_loan_balance,
                "estimated_gain_loss_info_only": summary.estimated_gain_loss_info_only,
                "data_quality": summary.data_quality,
                "member_visible": summary.member_visible,
            }
        )
    return rows


def generate_evidence_index(reporting_period, include_sensitive=False, member=None):
    rows = []
    evidence_labels = [
        ("fund.WithdrawalPaymentEvidence", "withdrawal_evidence"),
        ("fund.DistributionPaymentEvidence", "distribution_evidence"),
        ("fund.LoanEvidence", "loan_evidence"),
        ("fund.InvestmentEvidence", "investment_evidence"),
        ("fund.GovernanceDocument", "governance_document"),
    ]
    for label, evidence_type in evidence_labels:
        try:
            model = _model(label)
        except LookupError:
            continue
        queryset = model.objects.all()
        if member is not None:
            names = {field.name for field in model._meta.get_fields()}
            if "member" in names:
                queryset = queryset.filter(member=member)
            elif "withdrawal_execution" in names:
                queryset = queryset.filter(withdrawal_execution__withdrawal_request__member=member)
            elif "loan_application" in names:
                queryset = queryset.filter(loan_application__member=member)
        for obj in queryset[:500]:
            rows.append(
                {
                    "evidence_type": evidence_type,
                    "object_id": obj.pk,
                    "reference": getattr(obj, "evidence_reference", getattr(obj, "document_reference", str(obj.pk))),
                    "title": getattr(obj, "title", getattr(obj, "description", str(obj)))[:200],
                    "file_included": "yes" if include_sensitive else "no",
                    "reason_file_excluded": "" if include_sensitive else "Sensitive evidence files are excluded by default; use protected source records if policy permits.",
                    "created_at": getattr(obj, "created_at", ""),
                }
            )
    return rows


def _build_readme(export_pack):
    return "\n".join(
        [
            export_pack.title,
            "=" * len(export_pack.title),
            "",
            export_pack.disclaimer_text,
            "",
            "This pack contains source-data extracts only. It does not calculate tax liability, provide tax advice, or file anything with a regulator.",
            f"Pack reference: {export_pack.pack_reference}",
            f"Reporting period: {export_pack.reporting_period.start_date} to {export_pack.reporting_period.end_date}",
            f"Generated at: {timezone.now().isoformat()}",
            "",
        ]
    )


def _manifest(export_pack, generated_items):
    return {
        "pack_reference": export_pack.pack_reference,
        "pack_type": export_pack.pack_type,
        "title": export_pack.title,
        "fund": export_pack.fund.name,
        "reporting_period": {
            "reference": export_pack.reporting_period.period_reference,
            "title": export_pack.reporting_period.title,
            "start_date": export_pack.reporting_period.start_date.isoformat(),
            "end_date": export_pack.reporting_period.end_date.isoformat(),
            "status": export_pack.reporting_period.status,
        },
        "generated_at": timezone.now().isoformat(),
        "generated_by": export_pack.generated_by.email if export_pack.generated_by else "",
        "includes_sensitive_evidence": export_pack.includes_sensitive_evidence,
        "filters": export_pack.filters or {},
        "disclaimer": export_pack.disclaimer_text,
        "items": generated_items,
    }


def _generate_common_finance_items(archive, export_pack, period, include_auditor=False):
    items = []
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.MEMBERS, "members.csv", "Members", _rows_for("accounts.MemberProfile")))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.MEMBERS, "member_annual_summaries.csv", "Member Annual Summaries", _summary_rows(period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.CONTRIBUTIONS, "contributions.csv", "Contributions", _rows_for("fund.ContributionSchedule", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.WITHDRAWALS, "withdrawal_requests.csv", "Withdrawal Requests", _rows_for("fund.WithdrawalRequest", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.WITHDRAWALS, "withdrawal_executions.csv", "Withdrawal Executions", _rows_for("fund.WithdrawalExecution", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.DISTRIBUTIONS, "distributions.csv", "Member Distributions", _rows_for("fund.DistributionDeclaration", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.DISTRIBUTIONS, "distribution_entitlements.csv", "Distribution Entitlements", _rows_for("fund.DistributionEntitlement", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.LOANS, "loan_accounts.csv", "Loan Accounts", _rows_for("fund.LoanAccount", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.LOANS, "loan_repayments.csv", "Loan Repayments", _rows_for("fund.LoanRepayment", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.LOANS, "loan_writeoffs.csv", "Loan Write-Offs", _rows_for("fund.LoanWriteOffRequest", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.INVESTMENTS, "investment_assets.csv", "Investment Assets", _rows_for("fund.InvestmentAsset", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.INVESTMENTS, "investment_transactions.csv", "Investment Transactions", _rows_for("fund.InvestmentTransaction", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.INVESTMENTS, "investment_valuations.csv", "Investment Valuations", _rows_for("fund.InvestmentValuation", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.INVESTMENTS, "portfolio_performance.csv", "Portfolio Performance", _rows_for("fund.PortfolioPerformancePeriod", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.MONTHLY_CLOSE, "monthly_valuations.csv", "Monthly Valuations", _rows_for("fund.MonthlyValuation", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.MONTHLY_CLOSE, "member_monthly_snapshots.csv", "Member Monthly Snapshots", _rows_for("fund.MemberMonthlySnapshot", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.STATEMENTS, "member_statement_index.csv", "Member Statement Index", _rows_for("fund.MemberMonthlyStatement", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.BANK_RECONCILIATION, "bank_reconciliations.csv", "Bank Reconciliations", _rows_for("fund.Reconciliation", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.LEDGER, "ledger_transactions.csv", "Ledger Transactions", _rows_for("fund.LedgerTransaction", period=period)))
    items.append(_add_csv(archive, export_pack, ExportPackItem.Section.EVIDENCE_INDEX, "evidence_index.csv", "Evidence Index", generate_evidence_index(period, include_sensitive=export_pack.includes_sensitive_evidence)))
    if include_auditor:
        policy = get_export_policy(period.fund)
        items.append(_add_csv(archive, export_pack, ExportPackItem.Section.GOVERNANCE, "governance_documents.csv", "Governance Documents", _rows_for("fund.GovernanceDocument", period=period)))
        items.append(_add_csv(archive, export_pack, ExportPackItem.Section.GOVERNANCE, "governance_decisions.csv", "Governance Decisions", _rows_for("fund.GovernanceDecision", period=period)))
        items.append(_add_csv(archive, export_pack, ExportPackItem.Section.GOVERNANCE, "document_acknowledgements.csv", "Document Acknowledgements", _rows_for("fund.DocumentAcknowledgement", period=period)))
        if policy.include_audit_logs_in_auditor_pack:
            items.append(_add_csv(archive, export_pack, ExportPackItem.Section.AUDIT_LOGS, "audit_logs.csv", "Audit Logs", _rows_for("fund.AuditLog", period=period)))
        if policy.include_security_logs_in_auditor_pack:
            items.append(_add_csv(archive, export_pack, ExportPackItem.Section.SECURITY, "login_attempts.csv", "Login Attempts", _rows_for("fund.LoginAttempt", period=period)))
            items.append(_add_csv(archive, export_pack, ExportPackItem.Section.SECURITY, "account_lockouts.csv", "Account Lockouts", _rows_for("fund.AccountLockout", period=period)))
        items.append(_add_csv(archive, export_pack, ExportPackItem.Section.OTHER, "backup_records.csv", "Backup Records", _rows_for("fund.BackupRecord", period=period)))
        items.append(_add_csv(archive, export_pack, ExportPackItem.Section.OTHER, "notification_event_logs.csv", "Notification Event Logs", _rows_for("fund.NotificationEventLog", period=period)))
    return items


def generate_accountant_pack(export_pack):
    period = export_pack.reporting_period
    generated_items = []
    path = reporting_pack_path(export_pack)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        generated_items.append(_add_text(archive, export_pack, ExportPackItem.Section.DISCLAIMER, "README.txt", "Readme and Disclaimer", _build_readme(export_pack)))
        generated_items.extend(_generate_common_finance_items(archive, export_pack, period, include_auditor=False))
        manifest_content = json.dumps(_manifest(export_pack, generated_items), indent=2, default=str).encode("utf-8")
        archive.writestr("manifest.json", manifest_content)
        _record_pack_item(export_pack, ExportPackItem.ItemType.MANIFEST, ExportPackItem.Section.MANIFEST, "Manifest", "manifest.json", manifest_content)
    return path


def generate_auditor_pack(export_pack):
    period = export_pack.reporting_period
    generated_items = []
    path = reporting_pack_path(export_pack)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        generated_items.append(_add_text(archive, export_pack, ExportPackItem.Section.DISCLAIMER, "README.txt", "Readme and Disclaimer", _build_readme(export_pack)))
        generated_items.extend(_generate_common_finance_items(archive, export_pack, period, include_auditor=True))
        manifest_content = json.dumps(_manifest(export_pack, generated_items), indent=2, default=str).encode("utf-8")
        archive.writestr("manifest.json", manifest_content)
        _record_pack_item(export_pack, ExportPackItem.ItemType.MANIFEST, ExportPackItem.Section.MANIFEST, "Manifest", "manifest.json", manifest_content)
    return path


def generate_member_pack(export_pack, member=None):
    period = export_pack.reporting_period
    member = member or MemberProfile.objects.get(pk=(export_pack.filters or {}).get("member_id"))
    generated_items = []
    path = reporting_pack_path(export_pack)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        generated_items.append(_add_text(archive, export_pack, ExportPackItem.Section.DISCLAIMER, "README.txt", "Readme and Disclaimer", _build_readme(export_pack)))
        generated_items.append(_add_csv(archive, export_pack, ExportPackItem.Section.MEMBERS, "member_annual_summary.csv", "Member Annual Summary", _summary_rows(period, member=member)))
        generated_items.append(_add_csv(archive, export_pack, ExportPackItem.Section.CONTRIBUTIONS, "member_contributions.csv", "Member Contributions", _rows_for("fund.ContributionSchedule", period=period, member=member)))
        generated_items.append(_add_csv(archive, export_pack, ExportPackItem.Section.WITHDRAWALS, "member_withdrawals.csv", "Member Withdrawals", _rows_for("fund.WithdrawalRequest", period=period, member=member)))
        generated_items.append(_add_csv(archive, export_pack, ExportPackItem.Section.DISTRIBUTIONS, "member_distributions.csv", "Member Distributions", _rows_for("fund.DistributionEntitlement", period=period, member=member)))
        generated_items.append(_add_csv(archive, export_pack, ExportPackItem.Section.LOANS, "member_loans.csv", "Member Loans", _rows_for("fund.LoanAccount", period=period, member=member)))
        generated_items.append(_add_csv(archive, export_pack, ExportPackItem.Section.LOANS, "member_loan_repayments.csv", "Member Loan Repayments", _rows_for("fund.LoanRepayment", period=period, member=member)))
        generated_items.append(_add_csv(archive, export_pack, ExportPackItem.Section.STATEMENTS, "member_statement_index.csv", "Member Statement Index", _rows_for("fund.MemberMonthlyStatement", period=period, member=member)))
        manifest_content = json.dumps(_manifest(export_pack, generated_items), indent=2, default=str).encode("utf-8")
        archive.writestr("manifest.json", manifest_content)
        _record_pack_item(export_pack, ExportPackItem.ItemType.MANIFEST, ExportPackItem.Section.MANIFEST, "Manifest", "manifest.json", manifest_content)
    return path


@transaction.atomic
def generate_export_pack(export_pack, actor=None):
    if actor is not None and not can_create_export_pack(actor, export_pack.pack_type, policy=get_export_policy(export_pack.fund)):
        raise PermissionDenied("You do not have permission to generate this export pack.")
    export_pack._allow_export_pack_update = True
    export_pack.status = ExportPack.Status.GENERATING
    export_pack.error_message = None
    export_pack.save(update_fields=["status", "error_message", "updated_at"])
    export_pack.items.all().delete()
    try:
        if export_pack.pack_type == ExportPack.PackType.MEMBER_PACK:
            path = generate_member_pack(export_pack)
        elif export_pack.pack_type == ExportPack.PackType.AUDITOR_PACK:
            path = generate_auditor_pack(export_pack)
        else:
            path = generate_accountant_pack(export_pack)
        export_pack._allow_export_pack_update = True
        export_pack.file = str(path)
        export_pack.file_size_bytes = path.stat().st_size
        export_pack.checksum_sha256 = calculate_file_checksum(path)
        export_pack.status = ExportPack.Status.COMPLETED
        export_pack.generated_by = actor if getattr(actor, "is_authenticated", False) else export_pack.generated_by
        export_pack.generated_at = timezone.now()
        export_pack.manifest = _manifest(export_pack, list(export_pack.items.values("filename", "title", "section", "row_count", "checksum_sha256")))
        export_pack.save(
            update_fields=[
                "file",
                "file_size_bytes",
                "checksum_sha256",
                "status",
                "generated_by",
                "generated_at",
                "manifest",
                "updated_at",
            ]
        )
        create_export_decision(ExportPackDecision.DecisionType.PACK_GENERATED, actor=actor, reporting_period=export_pack.reporting_period, export_pack=export_pack)
        write_reporting_audit("export pack generated", export_pack, actor=actor)
        _safe_notification(
            "export_pack_generated",
            export_pack.generated_by,
            actor=actor,
            context={"pack_reference": export_pack.pack_reference, "export_pack_url": f"/reporting/export-packs/{export_pack.pk}/"},
            related_object=export_pack,
        )
        return export_pack
    except Exception as exc:
        export_pack._allow_export_pack_update = True
        export_pack.status = ExportPack.Status.FAILED
        export_pack.error_message = str(exc)
        export_pack.save(update_fields=["status", "error_message", "updated_at"])
        create_export_decision(ExportPackDecision.DecisionType.PACK_FAILED, actor=actor, reporting_period=export_pack.reporting_period, export_pack=export_pack, notes=str(exc))
        write_reporting_audit("export pack failed", export_pack, actor=actor, reason=str(exc))
        _safe_notification(
            "export_pack_failed",
            export_pack.generated_by,
            actor=actor,
            context={"pack_reference": export_pack.pack_reference, "error": str(exc), "export_pack_url": f"/reporting/export-packs/{export_pack.pk}/"},
            related_object=export_pack,
        )
        raise


def protected_export_pack_download(export_pack, actor):
    if not can_download_export_pack(actor, export_pack):
        raise PermissionDenied("You do not have permission to download this export pack.")
    if export_pack.status not in {ExportPack.Status.COMPLETED, ExportPack.Status.DOWNLOADED}:
        raise ValidationError("Only completed export packs can be downloaded.")
    path = Path(export_pack.file or "")
    if not path.exists():
        raise ValidationError("Export pack file is missing.")
    from .pilot_read_only import is_external_read_only
    if is_external_read_only():
        write_reporting_audit("export pack downloaded during read-only pilot", export_pack, actor=actor)
        return path
    export_pack._allow_export_pack_update = True
    export_pack.status = ExportPack.Status.DOWNLOADED
    export_pack.downloaded_by = actor if getattr(actor, "is_authenticated", False) else export_pack.downloaded_by
    export_pack.downloaded_at = timezone.now()
    export_pack.save(update_fields=["status", "downloaded_by", "downloaded_at", "updated_at"])
    create_export_decision(ExportPackDecision.DecisionType.PACK_DOWNLOAD, actor=actor, reporting_period=export_pack.reporting_period, export_pack=export_pack)
    write_reporting_audit("export pack downloaded", export_pack, actor=actor)
    return path


def protected_export_pack_file_response(export_pack, actor):
    path = protected_export_pack_download(export_pack, actor)
    return FileResponse(open(path, "rb"), as_attachment=True, filename=export_pack.filename)


def archive_export_pack(export_pack, actor, reason=""):
    if not can_manage_reporting_periods(actor):
        raise PermissionDenied("Only Founder Admin can archive export packs.")
    export_pack._allow_export_pack_update = True
    export_pack.status = ExportPack.Status.ARCHIVED
    export_pack.save(update_fields=["status", "updated_at"])
    create_export_decision(ExportPackDecision.DecisionType.PACK_ARCHIVED, actor=actor, reporting_period=export_pack.reporting_period, export_pack=export_pack, notes=reason)
    write_reporting_audit("export pack archived", export_pack, actor=actor, reason=reason)
    return export_pack


def update_export_policy(policy, actor, **data):
    if not can_update_export_policy(actor):
        raise PermissionDenied("Only Founder Admin can update export policy.")
    before = {
        "allow_member_tax_summary": policy.allow_member_tax_summary,
        "allow_member_export_download": policy.allow_member_export_download,
        "allow_treasurer_finance_export_download": policy.allow_treasurer_finance_export_download,
        "allow_auditor_export_download": policy.allow_auditor_export_download,
        "include_sensitive_evidence_by_default": policy.include_sensitive_evidence_by_default,
        "include_audit_logs_in_auditor_pack": policy.include_audit_logs_in_auditor_pack,
        "include_security_logs_in_auditor_pack": policy.include_security_logs_in_auditor_pack,
    }
    for field, value in data.items():
        if hasattr(policy, field):
            setattr(policy, field, value)
    policy.updated_by = actor
    policy.save()
    after = {key: getattr(policy, key) for key in before}
    create_export_decision(ExportPackDecision.DecisionType.POLICY_UPDATED, actor=actor, notes="Export policy updated.", after_state=after, before_state=before)
    write_reporting_audit("export policy updated", policy, actor=actor, before_state=before, after_state=after)
    return policy


def reconcile_export_packs(reporting_period=None, fund=None):
    queryset = ExportPack.objects.all()
    if reporting_period is not None:
        queryset = queryset.filter(reporting_period=reporting_period)
    if fund is not None:
        queryset = queryset.filter(fund=fund)
    results = []
    for pack in queryset.order_by("-created_at"):
        issues = []
        if pack.status in {ExportPack.Status.COMPLETED, ExportPack.Status.DOWNLOADED}:
            path = Path(pack.file or "")
            if not path.exists():
                issues.append("file_missing")
            else:
                checksum = calculate_file_checksum(path)
                if pack.checksum_sha256 and checksum != pack.checksum_sha256:
                    issues.append("checksum_mismatch")
                if pack.file_size_bytes and path.stat().st_size != pack.file_size_bytes:
                    issues.append("file_size_mismatch")
        if not pack.items.exists() and pack.status in {ExportPack.Status.COMPLETED, ExportPack.Status.DOWNLOADED}:
            issues.append("manifest_items_missing")
        results.append({"pack": pack, "issues": issues, "ok": not issues})
        create_export_decision(
            ExportPackDecision.DecisionType.RECONCILIATION_CHECK,
            export_pack=pack,
            reporting_period=pack.reporting_period,
            notes=", ".join(issues) if issues else "OK",
        )
    return results
