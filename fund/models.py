from decimal import Decimal
from datetime import timedelta
import secrets

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


INVITABLE_ROLE_CHOICES = [
    ("Founder Member", "Founder Member"),
    ("Read-Only Member", "Read-Only Member"),
    ("Treasurer", "Treasurer"),
    ("Secretary", "Secretary"),
    ("Auditor", "Auditor"),
    ("Loans Officer", "Loans Officer"),
    ("Investment Officer", "Investment Officer"),
]


NOTIFICATION_EVENT_TYPE_CHOICES = [
    ("member_invitation", "Member Invitation"),
    ("password_reset", "Password Reset"),
    ("account_security", "Account Security"),
    ("two_factor_enabled", "Two Factor Enabled"),
    ("two_factor_reset", "Two Factor Reset"),
    ("login_lockout", "Login Lockout"),
    ("contribution_due", "Contribution Due"),
    ("contribution_overdue", "Contribution Overdue"),
    ("bank_reconciliation_required", "Bank Reconciliation Required"),
    ("monthly_close_reminder", "Monthly Close Reminder"),
    ("statement_published", "Statement Published"),
    ("withdrawal_request_submitted", "Withdrawal Request Submitted"),
    ("withdrawal_request_status_changed", "Withdrawal Request Status Changed"),
    ("withdrawal_execution_status_changed", "Withdrawal Execution Status Changed"),
    ("payment_evidence_required", "Payment Evidence Required"),
    ("governance_acknowledgement_required", "Governance Acknowledgement Required"),
    ("governance_acknowledgement_overdue", "Governance Acknowledgement Overdue"),
    ("onboarding_application_submitted", "Onboarding Application Submitted"),
    ("onboarding_application_status_changed", "Onboarding Application Status Changed"),
    ("investment_valuation_required", "Investment Valuation Required"),
    ("investment_risk_review_required", "Investment Risk Review Required"),
    ("performance_report_published", "Performance Report Published"),
    ("loan_application_submitted", "Loan Application Submitted"),
    ("loan_application_status_changed", "Loan Application Status Changed"),
    ("loan_guarantor_request", "Loan Guarantor Request"),
    ("loan_guarantor_status_changed", "Loan Guarantor Status Changed"),
    ("loan_account_created", "Loan Account Created"),
    ("loan_disbursement_posted", "Loan Disbursement Posted"),
    ("loan_repayment_due", "Loan Repayment Due"),
    ("loan_repayment_posted", "Loan Repayment Posted"),
    ("loan_repayment_overdue", "Loan Repayment Overdue"),
    ("loan_arrears_detected", "Loan Arrears Detected"),
    ("loan_restructure_status_changed", "Loan Restructure Status Changed"),
    ("loan_writeoff_status_changed", "Loan Write-Off Status Changed"),
    ("loan_guarantor_exposure_notice", "Loan Guarantor Exposure Notice"),
    ("loan_collection_note_member_visible", "Loan Collection Note Member Visible"),
    ("distribution_declaration_approved", "Distribution Declaration Approved"),
    ("distribution_entitlement_calculated", "Distribution Entitlement Calculated"),
    ("distribution_payment_evidence_required", "Distribution Payment Evidence Required"),
    ("distribution_entitlement_paid", "Distribution Entitlement Paid"),
    ("distribution_completed", "Distribution Completed"),
    ("distribution_reversed", "Distribution Reversed"),
    ("member_annual_summary_published", "Member Annual Summary Published"),
    ("export_pack_generated", "Export Pack Generated"),
    ("export_pack_failed", "Export Pack Failed"),
    ("year_end_checklist_completed", "Year-End Checklist Completed"),
    ("integrity_critical_issue", "Integrity Critical Issue"),
    ("integrity_run_failed", "Integrity Run Failed"),
    ("integrity_stale_run_warning", "Integrity Stale Run Warning"),
    ("integrity_issue_assigned", "Integrity Issue Assigned"),
    ("integrity_issue_resolved", "Integrity Issue Resolved"),
    ("integrity_risk_accepted", "Integrity Risk Accepted"),
    ("integrity_workflow_blocked", "Integrity Workflow Blocked"),
    ("remediation_plan_assigned", "Remediation Plan Assigned"),
    ("remediation_task_assigned", "Remediation Task Assigned"),
    ("remediation_task_overdue", "Remediation Task Overdue"),
    ("critical_remediation_ready_for_review", "Critical Remediation Ready For Review"),
    ("remediation_plan_signed_off", "Remediation Plan Signed Off"),
    ("remediation_evidence_rejected", "Remediation Evidence Rejected"),
    ("remediation_exception_expiring", "Remediation Exception Expiring"),
    ("remediation_exception_expired", "Remediation Exception Expired"),
    ("pre_live_readiness_gate_failed", "Pre-Live Readiness Gate Failed"),
    ("operational_signoff_completed", "Operational Signoff Completed"),
    ("acceptance_pack_failed", "Acceptance Pack Failed"),
    ("critical_acceptance_case_failed", "Critical Acceptance Case Failed"),
    ("readiness_gate_failed", "Readiness Gate Failed"),
    ("clean_pilot_dataset_seeded", "Clean Pilot Dataset Seeded"),
    ("route_permission_check_failed", "Route Permission Check Failed"),
    ("acceptance_pack_passed", "Acceptance Pack Passed"),
    ("production_simulation_failed", "Production Simulation Failed"),
    ("production_simulation_check_failed", "Production Simulation Check Failed"),
    ("pilot_signoff_pack_ready", "Pilot Sign-Off Pack Ready"),
    ("pilot_signoff_pack_rejected", "Pilot Sign-Off Pack Rejected"),
    ("pilot_signoff_pack_signed_off", "Pilot Sign-Off Pack Signed Off"),
    ("simulation_evidence_archive_generated", "Simulation Evidence Archive Generated"),
    ("go_no_go_submitted", "Go/No-Go Submitted"),
    ("go_no_go_approved", "Go/No-Go Approved"),
    ("no_go_rejected", "No-Go Rejected"),
    ("conditional_go_approved", "Conditional Go Approved"),
    ("production_preflight_failed", "Production Preflight Failed"),
    ("production_preflight_warning", "Production Preflight Warning"),
    ("production_preflight_passed", "Production Preflight Passed"),
    ("staging_dry_run_failed", "Staging Dry Run Failed"),
    ("staging_dry_run_passed", "Staging Dry Run Passed"),
    ("staging_artifact_generated", "Staging Artifact Generated"),
    ("backup_failed", "Backup Failed"),
    ("backup_stale", "Backup Stale"),
    ("operations_warning", "Operations Warning"),
    ("general_notice", "General Notice"),
    ("other", "Other"),
]


def generate_invitation_token():
    return secrets.token_urlsafe(32)


class Currency(models.Model):
    code = models.CharField(max_length=3, unique=True)
    name = models.CharField(max_length=80)
    symbol = models.CharField(max_length=8)
    is_base_currency = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]
        verbose_name_plural = "currencies"

    def save(self, *args, **kwargs):
        self.code = self.code.upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} - {self.name}"


class Fund(models.Model):
    class MonthStatus(models.TextChoices):
        OPEN = "open", "Open"
        PREPARING_CLOSE = "preparing_close", "Preparing Close"
        CLOSED = "closed", "Closed"

    name = models.CharField(max_length=160, default="First Principal Fund")
    base_currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="funds")
    monthly_contribution_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("100.00"))
    phase = models.CharField(max_length=40, default="Phase 1")
    current_month_status = models.CharField(max_length=30, choices=MonthStatus.choices, default=MonthStatus.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class MemberAccount(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        WITHDRAWN = "withdrawn", "Withdrawn"

    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="member_accounts")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="member_accounts")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    total_units = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    total_contributions_base = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    current_value_base = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    joined_at = models.DateField(default=timezone.localdate)
    withdrawn_at = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["member__membership_number", "fund__name"]
        constraints = [
            models.UniqueConstraint(fields=["member", "fund"], name="unique_member_account_per_fund"),
        ]

    def __str__(self):
        return f"{self.member} - {self.fund}"


class LedgerTransaction(models.Model):
    class TransactionType(models.TextChoices):
        CONTRIBUTION = "contribution", "Contribution"
        EXPENSE = "expense", "Expense"
        INTEREST_INCOME = "interest_income", "Interest Income"
        ADJUSTMENT = "adjustment", "Adjustment"
        TRANSFER_IN = "transfer_in", "Transfer In"
        TRANSFER_OUT = "transfer_out", "Transfer Out"
        VALUATION_ADJUSTMENT = "valuation_adjustment", "Valuation Adjustment"
        WITHDRAWAL = "withdrawal", "Withdrawal"
        BANK_FEE = "bank_fee", "Bank Fee"
        INVESTMENT_PURCHASE = "investment_purchase", "Investment Purchase"
        INVESTMENT_SALE = "investment_sale", "Investment Sale"
        INVESTMENT_INCOME = "investment_income", "Investment Income"
        INVESTMENT_FEE = "investment_fee", "Investment Fee"
        LOAN_DISBURSEMENT = "loan_disbursement", "Loan Disbursement"
        LOAN_REPAYMENT = "loan_repayment", "Loan Repayment"
        LOAN_INTEREST = "loan_interest", "Loan Interest"
        LOAN_WRITE_OFF = "loan_write_off", "Loan Write-Off"
        MEMBER_DISTRIBUTION = "member_distribution", "Member Distribution"

    class Direction(models.TextChoices):
        INFLOW = "inflow", "Inflow"
        OUTFLOW = "outflow", "Outflow"
        NEUTRAL = "neutral", "Neutral"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        POSTED = "posted", "Posted"
        REVERSED = "reversed", "Reversed"

    transaction_reference = models.CharField(max_length=60, unique=True)
    transaction_type = models.CharField(max_length=40, choices=TransactionType.choices)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="ledger_transactions")
    member = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.PROTECT,
        related_name="ledger_transactions",
        null=True,
        blank=True,
    )
    transaction_date = models.DateField()
    posted_date = models.DateField(null=True, blank=True)
    description = models.CharField(max_length=255)
    original_amount = models.DecimalField(max_digits=14, decimal_places=2)
    original_currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="original_transactions")
    base_amount = models.DecimalField(max_digits=14, decimal_places=2)
    base_currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="base_transactions")
    exchange_rate_used = models.DecimalField(max_digits=18, decimal_places=8, null=True, blank=True)
    direction = models.CharField(max_length=20, choices=Direction.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_ledger_transactions")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_ledger_transactions",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    reversed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reversed_ledger_transactions",
        null=True,
        blank=True,
    )
    reversal_of = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="reversal_transactions",
        null=True,
        blank=True,
    )
    notes = models.TextField(blank=True)
    supporting_document = models.FileField(upload_to="supporting_documents/", null=True, blank=True)

    class Meta:
        ordering = ["-transaction_date", "-created_at"]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["transaction_type", "status"]),
            models.Index(fields=["transaction_date"]),
            models.Index(fields=["member", "status"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def clean(self):
        if self.transaction_type == self.TransactionType.ADJUSTMENT and not self.notes.strip():
            raise ValidationError({"notes": "Adjustments require a reason in notes."})
        if self.reversal_of_id and self.reversal_of_id == self.pk:
            raise ValidationError({"reversal_of": "A transaction cannot reverse itself."})

    def save(self, *args, **kwargs):
        self.clean()
        if not self._state.adding and hasattr(self, "_loaded_values"):
            original_status = self._loaded_values.get("status")
            if original_status in {self.Status.POSTED, self.Status.REVERSED}:
                changed_fields = {
                    field
                    for field, original_value in self._loaded_values.items()
                    if getattr(self, field) != original_value
                }
                allowed_reversal_fields = {"status", "reversed_by_id"}
                is_marking_reversed = original_status == self.Status.POSTED and self.status == self.Status.REVERSED
                if not is_marking_reversed or changed_fields - allowed_reversal_fields:
                    raise ValidationError("Posted ledger transactions are immutable and can only be reversed.")
        super().save(*args, **kwargs)
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def delete(self, *args, **kwargs):
        if self.status in {self.Status.POSTED, self.Status.REVERSED}:
            raise ValidationError("Posted ledger transactions cannot be deleted.")
        return super().delete(*args, **kwargs)

    def signed_base_amount(self):
        if self.direction == self.Direction.INFLOW:
            return self.base_amount
        if self.direction == self.Direction.OUTFLOW:
            return -self.base_amount
        return Decimal("0.00")

    def __str__(self):
        return f"{self.transaction_reference} - {self.get_transaction_type_display()}"


class UnitTransaction(models.Model):
    class TransactionType(models.TextChoices):
        UNITS_ISSUED = "units_issued", "Units Issued"
        UNITS_REDEEMED = "units_redeemed", "Units Redeemed"
        UNITS_ADJUSTED = "units_adjusted", "Units Adjusted"

    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="unit_transactions")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="unit_transactions")
    ledger_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="unit_transactions")
    transaction_type = models.CharField(max_length=30, choices=TransactionType.choices)
    unit_price = models.DecimalField(max_digits=18, decimal_places=6)
    units = models.DecimalField(max_digits=20, decimal_places=6)
    value_base = models.DecimalField(max_digits=14, decimal_places=2)
    valuation_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-valuation_date", "-created_at"]
        indexes = [
            models.Index(fields=["fund", "member"]),
            models.Index(fields=["ledger_transaction"]),
        ]

    def __str__(self):
        return f"{self.member} - {self.units} units"


class ContributionSchedule(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        PARTIAL = "partial", "Partial"
        MISSED = "missed", "Missed"
        WAIVED = "waived", "Waived"
        CANCELLED = "cancelled", "Cancelled"

    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="contribution_schedules")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="contribution_schedules")
    due_month = models.DateField()
    due_date = models.DateField()
    expected_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("100.00"))
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="contribution_schedules")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    amount_outstanding = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    linked_ledger_transactions = models.ManyToManyField(
        LedgerTransaction,
        blank=True,
        related_name="contribution_schedules",
    )
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="generated_contribution_schedules",
        null=True,
        blank=True,
    )
    generated_at = models.DateTimeField(default=timezone.now)
    paid_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-due_month", "member__membership_number"]
        constraints = [
            models.UniqueConstraint(fields=["member", "fund", "due_month"], name="unique_contribution_schedule_month"),
        ]
        indexes = [
            models.Index(fields=["fund", "due_month"]),
            models.Index(fields=["status", "due_date"]),
            models.Index(fields=["member", "status"]),
        ]

    def clean(self):
        if self.status in {self.Status.WAIVED, self.Status.CANCELLED} and not self.notes.strip():
            raise ValidationError({"notes": "Waived and cancelled schedules require a reason in notes."})

    @property
    def overpaid_amount(self):
        overpaid = self.amount_paid - self.expected_amount
        if overpaid > Decimal("0.00"):
            return overpaid
        return Decimal("0.00")

    def __str__(self):
        return f"{self.member} - {self.due_month:%Y-%m} - {self.get_status_display()}"


class BankAccount(models.Model):
    class AccountType(models.TextChoices):
        CURRENT = "current", "Current"
        SAVINGS = "savings", "Savings"
        RESERVE = "reserve", "Reserve"
        INVESTMENT_CASH = "investment_cash", "Investment Cash"
        OTHER = "other", "Other"

    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="bank_accounts")
    account_name = models.CharField(max_length=160)
    bank_name = models.CharField(max_length=160)
    account_type = models.CharField(max_length=30, choices=AccountType.choices, default=AccountType.CURRENT)
    account_number_masked = models.CharField(max_length=40)
    sort_code = models.CharField(max_length=20, blank=True)
    iban = models.CharField(max_length=40, blank=True)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="bank_accounts")
    opening_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    current_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fund__name", "account_name"]
        indexes = [
            models.Index(fields=["fund", "is_active"]),
            models.Index(fields=["account_type"]),
        ]

    def __str__(self):
        return f"{self.account_name} ({self.account_number_masked})"


class BankStatementImport(models.Model):
    class Status(models.TextChoices):
        UPLOADED = "uploaded", "Uploaded"
        PREVIEWED = "previewed", "Previewed"
        IMPORTED = "imported", "Imported"
        PARTIALLY_MATCHED = "partially_matched", "Partially Matched"
        FULLY_MATCHED = "fully_matched", "Fully Matched"
        CANCELLED = "cancelled", "Cancelled"

    bank_account = models.ForeignKey(BankAccount, on_delete=models.PROTECT, related_name="statement_imports")
    import_file = models.FileField(upload_to="bank_imports/")
    original_filename = models.CharField(max_length=255)
    import_date = models.DateTimeField(default=timezone.now)
    imported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bank_statement_imports")
    statement_start_date = models.DateField(null=True, blank=True)
    statement_end_date = models.DateField(null=True, blank=True)
    detected_currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="detected_statement_imports", null=True, blank=True)
    total_rows = models.PositiveIntegerField(default=0)
    imported_rows = models.PositiveIntegerField(default=0)
    duplicate_rows = models.PositiveIntegerField(default=0)
    skipped_rows = models.PositiveIntegerField(default=0)
    matched_rows = models.PositiveIntegerField(default=0)
    unmatched_rows = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.UPLOADED)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-import_date", "-created_at"]
        indexes = [
            models.Index(fields=["bank_account", "status"]),
            models.Index(fields=["import_date"]),
        ]

    def __str__(self):
        return f"{self.original_filename} - {self.get_status_display()}"


class BankStatementLine(models.Model):
    class MatchStatus(models.TextChoices):
        UNMATCHED = "unmatched", "Unmatched"
        MATCHED_TO_LEDGER = "matched_to_ledger", "Matched To Ledger"
        MATCHED_TO_SCHEDULE = "matched_to_schedule", "Matched To Schedule"
        IGNORED = "ignored", "Ignored"
        DUPLICATE = "duplicate", "Duplicate"

    import_batch = models.ForeignKey(BankStatementImport, on_delete=models.PROTECT, related_name="lines")
    bank_account = models.ForeignKey(BankAccount, on_delete=models.PROTECT, related_name="statement_lines")
    transaction_date = models.DateField()
    value_date = models.DateField(null=True, blank=True)
    description = models.CharField(max_length=255)
    reference = models.CharField(max_length=160, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="statement_lines")
    balance_after = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    raw_data = models.JSONField(null=True, blank=True)
    row_hash = models.CharField(max_length=64, db_index=True)
    duplicate_of = models.ForeignKey("self", on_delete=models.PROTECT, related_name="duplicates", null=True, blank=True)
    match_status = models.CharField(max_length=30, choices=MatchStatus.choices, default=MatchStatus.UNMATCHED)
    matched_ledger_transaction = models.ForeignKey(
        LedgerTransaction,
        on_delete=models.PROTECT,
        related_name="bank_statement_lines",
        null=True,
        blank=True,
    )
    matched_contribution_schedule = models.ForeignKey(
        ContributionSchedule,
        on_delete=models.PROTECT,
        related_name="bank_statement_lines",
        null=True,
        blank=True,
    )
    matched_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="matched_bank_lines", null=True, blank=True)
    matched_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-transaction_date", "-created_at"]
        indexes = [
            models.Index(fields=["bank_account", "transaction_date"]),
            models.Index(fields=["match_status"]),
            models.Index(fields=["row_hash"]),
        ]

    def __str__(self):
        return f"{self.transaction_date} {self.amount} {self.description}"


class Reconciliation(models.Model):
    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        IN_PROGRESS = "in_progress", "In Progress"
        RECONCILED = "reconciled", "Reconciled"
        DISCREPANCY = "discrepancy", "Discrepancy"
        LOCKED = "locked", "Locked"

    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="reconciliations")
    bank_account = models.ForeignKey(BankAccount, on_delete=models.PROTECT, related_name="reconciliations")
    year = models.PositiveIntegerField()
    month = models.PositiveIntegerField()
    period_start = models.DateField()
    period_end = models.DateField()
    opening_bank_balance = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    closing_bank_balance = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    system_cash_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    difference = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_STARTED)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="prepared_reconciliations", null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reviewed_reconciliations", null=True, blank=True)
    prepared_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year", "-month", "bank_account__account_name"]
        constraints = [
            models.UniqueConstraint(fields=["bank_account", "year", "month"], name="unique_reconciliation_bank_month"),
        ]
        indexes = [
            models.Index(fields=["fund", "year", "month"]),
            models.Index(fields=["status"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if (
            not self._state.adding
            and hasattr(self, "_loaded_values")
            and self._loaded_values.get("status") == self.Status.LOCKED
            and not getattr(self, "_allow_locked_update", False)
        ):
            raise ValidationError("Locked reconciliations cannot be edited until unlocked by a Founder Admin.")
        super().save(*args, **kwargs)
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.bank_account} - {self.year}-{self.month:02d} - {self.get_status_display()}"


class MonthlyValuation(models.Model):
    class CloseStatus(models.TextChoices):
        DRAFT = "draft", "Draft"
        READY_FOR_REVIEW = "ready_for_review", "Ready For Review"
        CLOSED = "closed", "Closed"
        REOPENED = "reopened", "Reopened"
        CANCELLED = "cancelled", "Cancelled"

    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="monthly_valuations")
    year = models.PositiveIntegerField()
    month = models.PositiveIntegerField()
    period_start = models.DateField()
    period_end = models.DateField()
    opening_nav = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_contributions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_expenses = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_income = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_adjustments = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    investment_portfolio_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    investment_unrealised_gain_loss = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    closing_nav = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    opening_units = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    units_issued = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    units_redeemed = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    closing_units = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    opening_unit_price = models.DecimalField(max_digits=18, decimal_places=6, default=Decimal("1.000000"))
    closing_unit_price = models.DecimalField(max_digits=18, decimal_places=6, default=Decimal("1.000000"))
    contribution_schedules_expected_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    contribution_schedules_received_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    contribution_schedules_outstanding_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    reconciliation_status_summary = models.CharField(max_length=255, blank=True)
    close_status = models.CharField(max_length=30, choices=CloseStatus.choices, default=CloseStatus.DRAFT)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="prepared_monthly_valuations", null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reviewed_monthly_valuations", null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="approved_monthly_valuations", null=True, blank=True)
    prepared_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    reopened_at = models.DateTimeField(null=True, blank=True)
    close_notes = models.TextField(blank=True)
    review_notes = models.TextField(blank=True)
    approval_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year", "-month", "fund__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["fund", "year", "month"],
                condition=~Q(close_status="cancelled"),
                name="unique_active_monthly_valuation",
            ),
        ]
        indexes = [
            models.Index(fields=["fund", "year", "month"]),
            models.Index(fields=["close_status"]),
        ]

    def __str__(self):
        return f"{self.fund} - {self.year}-{self.month:02d} - {self.get_close_status_display()}"


class MemberMonthlySnapshot(models.Model):
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="monthly_snapshots")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="member_monthly_snapshots")
    monthly_valuation = models.ForeignKey(MonthlyValuation, on_delete=models.PROTECT, related_name="member_snapshots")
    year = models.PositiveIntegerField()
    month = models.PositiveIntegerField()
    opening_units = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    units_issued = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    units_redeemed = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    closing_units = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    opening_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    contributions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    expenses_allocated = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    income_allocated = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    adjustments_allocated = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    closing_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    unit_price = models.DecimalField(max_digits=18, decimal_places=6, default=Decimal("1.000000"))
    contribution_status_summary = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["member__membership_number", "-year", "-month"]
        constraints = [
            models.UniqueConstraint(fields=["monthly_valuation", "member"], name="unique_snapshot_member_valuation"),
        ]
        indexes = [
            models.Index(fields=["fund", "year", "month"]),
            models.Index(fields=["member", "year", "month"]),
        ]

    def save(self, *args, **kwargs):
        if (
            not self._state.adding
            and self.monthly_valuation.close_status == MonthlyValuation.CloseStatus.CLOSED
            and not getattr(self, "_allow_closed_update", False)
        ):
            raise ValidationError("Closed monthly snapshots cannot be edited until the month is reopened.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.member} - {self.year}-{self.month:02d}"


class MemberMonthlyStatement(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        GENERATED = "generated", "Generated"
        PUBLISHED = "published", "Published"
        VOIDED = "voided", "Voided"

    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="monthly_statements")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="member_monthly_statements")
    monthly_valuation = models.ForeignKey(MonthlyValuation, on_delete=models.PROTECT, related_name="member_statements")
    member_snapshot = models.ForeignKey(MemberMonthlySnapshot, on_delete=models.PROTECT, related_name="statements")
    year = models.PositiveIntegerField()
    month = models.PositiveIntegerField()
    statement_reference = models.CharField(max_length=80, unique=True)
    statement_version = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    opening_units = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    units_issued = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    units_redeemed = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    closing_units = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    opening_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    contributions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    expenses_allocated = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    income_allocated = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    adjustments_allocated = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    closing_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    unit_price = models.DecimalField(max_digits=18, decimal_places=6, default=Decimal("1.000000"))
    fund_opening_nav = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    fund_closing_nav = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    fund_total_contributions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    fund_total_expenses = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    fund_total_income = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    fund_total_adjustments = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    fund_total_units = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    contribution_status_summary = models.CharField(max_length=255, blank=True)
    distribution_gross_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    distribution_adjustment_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    distribution_net_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    distribution_paid_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    distribution_outstanding_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    distribution_payment_status_summary = models.CharField(max_length=255, blank=True)
    distribution_tax_note = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    pdf_file = models.FileField(upload_to="member_statements/", null=True, blank=True)
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="generated_member_statements",
        null=True,
        blank=True,
    )
    generated_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="published_member_statements",
        null=True,
        blank=True,
    )
    published_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="voided_member_statements",
        null=True,
        blank=True,
    )
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year", "-month", "member__membership_number", "-statement_version"]
        constraints = [
            models.UniqueConstraint(fields=["member_snapshot", "statement_version"], name="unique_statement_snapshot_version"),
        ]
        indexes = [
            models.Index(fields=["fund", "year", "month"]),
            models.Index(fields=["member", "status"]),
            models.Index(fields=["status"]),
        ]

    def clean(self):
        if self.monthly_valuation_id and self.member_snapshot_id:
            if self.monthly_valuation_id != self.member_snapshot.monthly_valuation_id:
                raise ValidationError("Statement snapshot must belong to the selected monthly valuation.")
            if self.member_id != self.member_snapshot.member_id:
                raise ValidationError("Statement member must match the selected member snapshot.")
            if self.fund_id != self.member_snapshot.fund_id:
                raise ValidationError("Statement fund must match the selected member snapshot.")
        if (
            self.monthly_valuation_id
            and self.monthly_valuation.close_status != MonthlyValuation.CloseStatus.CLOSED
            and self.status != self.Status.VOIDED
        ):
            raise ValidationError("Statements can only be created from closed monthly valuations.")

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.statement_reference} - {self.get_status_display()}"


class InvestmentPolicySetting(models.Model):
    class ConfidenceLevel(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"

    fund = models.OneToOneField(Fund, on_delete=models.PROTECT, related_name="investment_policy")
    allow_investment_tracking = models.BooleanField(default=True)
    require_founder_admin_approval_for_posting = models.BooleanField(default=True)
    require_treasurer_review_before_posting = models.BooleanField(default=True)
    require_governance_decision_for_high_risk_assets = models.BooleanField(default=True)
    require_evidence_for_transactions = models.BooleanField(default=True)
    require_evidence_for_valuations = models.BooleanField(default=True)
    require_backup_before_investment_posting = models.BooleanField(default=True)
    allow_manual_valuations = models.BooleanField(default=True)
    block_nav_use_of_unapproved_valuations = models.BooleanField(default=True)
    default_valuation_confidence_level = models.CharField(max_length=20, choices=ConfidenceLevel.choices, default=ConfidenceLevel.MEDIUM)
    maximum_single_asset_allocation_percent = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True)
    high_risk_asset_warning_enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fund__name"]

    def clean(self):
        if self.maximum_single_asset_allocation_percent is not None and (
            self.maximum_single_asset_allocation_percent < Decimal("0.0000")
            or self.maximum_single_asset_allocation_percent > Decimal("100.0000")
        ):
            raise ValidationError({"maximum_single_asset_allocation_percent": "Allocation percent must be between 0 and 100."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Investment policy for {self.fund}"


class InvestmentAsset(models.Model):
    class AssetType(models.TextChoices):
        CASH_EQUIVALENT = "cash_equivalent", "Cash Equivalent"
        FIXED_DEPOSIT = "fixed_deposit", "Fixed Deposit"
        TREASURY_BILL = "treasury_bill", "Treasury Bill"
        BOND = "bond", "Bond"
        EQUITY = "equity", "Equity"
        FUND = "fund", "Fund"
        PROPERTY = "property", "Property"
        PRIVATE_INVESTMENT = "private_investment", "Private Investment"
        CRYPTO = "crypto", "Crypto"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        WATCHLIST = "watchlist", "Watchlist"
        ACTIVE = "active", "Active"
        EXITED = "exited", "Exited"
        SUSPENDED = "suspended", "Suspended"
        WRITTEN_OFF = "written_off", "Written Off"

    class RiskRating(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    class LiquidityProfile(models.TextChoices):
        INSTANT = "instant", "Instant"
        SHORT_TERM = "short_term", "Short Term"
        MEDIUM_TERM = "medium_term", "Medium Term"
        LONG_TERM = "long_term", "Long Term"
        ILLIQUID = "illiquid", "Illiquid"

    asset_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="investment_assets")
    name = models.CharField(max_length=200)
    asset_type = models.CharField(max_length=40, choices=AssetType.choices)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.WATCHLIST)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="investment_assets")
    country = models.CharField(max_length=80, null=True, blank=True)
    institution_or_broker = models.CharField(max_length=160, null=True, blank=True)
    identifier = models.CharField(max_length=120, null=True, blank=True)
    risk_rating = models.CharField(max_length=20, choices=RiskRating.choices, default=RiskRating.MEDIUM)
    liquidity_profile = models.CharField(max_length=30, choices=LiquidityProfile.choices, default=LiquidityProfile.MEDIUM_TERM)
    acquisition_date = models.DateField(null=True, blank=True)
    exit_date = models.DateField(null=True, blank=True)
    description = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_investment_assets", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["asset_type"]),
            models.Index(fields=["risk_rating"]),
        ]

    def __str__(self):
        return f"{self.asset_reference} - {self.name}"


class InvestmentTransaction(models.Model):
    class TransactionType(models.TextChoices):
        BUY = "buy", "Buy"
        SELL = "sell", "Sell"
        INCOME = "income", "Income"
        FEE = "fee", "Fee"
        REVALUATION = "revaluation", "Revaluation"
        WRITE_DOWN = "write_down", "Write Down"
        WRITE_OFF = "write_off", "Write Off"
        TRANSFER = "transfer", "Transfer"
        CORRECTION = "correction", "Correction"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING_REVIEW = "pending_review", "Pending Review"
        APPROVED = "approved", "Approved"
        POSTED = "posted", "Posted"
        CANCELLED = "cancelled", "Cancelled"
        REVERSED = "reversed", "Reversed"

    transaction_reference = models.CharField(max_length=80, unique=True)
    asset = models.ForeignKey(InvestmentAsset, on_delete=models.PROTECT, related_name="transactions")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="investment_transactions")
    transaction_type = models.CharField(max_length=30, choices=TransactionType.choices)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    transaction_date = models.DateField()
    units_or_quantity = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    unit_price = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    gross_amount = models.DecimalField(max_digits=14, decimal_places=2)
    fees = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    net_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="investment_transactions")
    exchange_rate = models.DecimalField(max_digits=18, decimal_places=8, null=True, blank=True)
    base_currency_amount = models.DecimalField(max_digits=14, decimal_places=2)
    counterparty = models.CharField(max_length=160, null=True, blank=True)
    source_bank_account = models.ForeignKey("BankAccount", on_delete=models.PROTECT, related_name="investment_transactions", null=True, blank=True)
    linked_bank_statement_line = models.ForeignKey("BankStatementLine", on_delete=models.PROTECT, related_name="investment_transactions", null=True, blank=True)
    linked_governance_decision = models.ForeignKey("GovernanceDecision", on_delete=models.PROTECT, related_name="investment_transactions", null=True, blank=True)
    linked_ledger_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="investment_transactions", null=True, blank=True)
    linked_reversal_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="investment_transaction_reversals", null=True, blank=True)
    evidence_file = models.FileField(upload_to="investment_transaction_evidence/", null=True, blank=True)
    evidence_hash = models.CharField(max_length=64, blank=True)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="prepared_investment_transactions", null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_investment_transactions", null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_investment_transactions", null=True, blank=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="posted_investment_transactions", null=True, blank=True)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reversed_investment_transactions", null=True, blank=True)
    prepared_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversal_reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-transaction_date", "-created_at"]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["asset", "status"]),
            models.Index(fields=["transaction_type", "status"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def clean(self):
        if self.asset_id and self.fund_id and self.asset.fund_id != self.fund_id:
            raise ValidationError({"fund": "Investment transaction fund must match the asset fund."})
        if self.gross_amount < Decimal("0.00"):
            raise ValidationError({"gross_amount": "Gross amount cannot be negative."})
        if self.fees < Decimal("0.00"):
            raise ValidationError({"fees": "Fees cannot be negative."})
        if self.net_amount < Decimal("0.00"):
            raise ValidationError({"net_amount": "Net amount cannot be negative."})
        if self.base_currency_amount < Decimal("0.00"):
            raise ValidationError({"base_currency_amount": "Base currency amount cannot be negative."})
        if self.units_or_quantity is not None and self.units_or_quantity < Decimal("0.000000"):
            raise ValidationError({"units_or_quantity": "Quantity cannot be negative."})

    def save(self, *args, **kwargs):
        self.clean()
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_investment_update", False):
            original_status = self._loaded_values.get("status")
            protected_statuses = {self.Status.POSTED, self.Status.REVERSED}
            financial_fields = {
                "asset_id",
                "fund_id",
                "transaction_type",
                "transaction_date",
                "units_or_quantity",
                "unit_price",
                "gross_amount",
                "fees",
                "net_amount",
                "currency_id",
                "exchange_rate",
                "base_currency_amount",
                "linked_ledger_transaction_id",
                "linked_reversal_transaction_id",
            }
            changed_fields = {
                field
                for field, original_value in self._loaded_values.items()
                if getattr(self, field) != original_value
            }
            if original_status in protected_statuses and changed_fields & financial_fields:
                raise ValidationError("Posted investment transactions are immutable; use reversal corrections.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_investment_update"):
            delattr(self, "_allow_investment_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.transaction_reference} - {self.get_transaction_type_display()}"


class InvestmentHolding(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        EXITED = "exited", "Exited"
        WRITTEN_OFF = "written_off", "Written Off"

    asset = models.OneToOneField(InvestmentAsset, on_delete=models.PROTECT, related_name="holding")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="investment_holdings")
    quantity = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    average_cost = models.DecimalField(max_digits=18, decimal_places=6, default=Decimal("0.000000"))
    total_cost = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    current_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="investment_holdings")
    base_currency_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    last_valuation_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["asset__name"]
        indexes = [
            models.Index(fields=["fund", "status"]),
        ]

    def clean(self):
        if self.quantity < Decimal("0.000000"):
            raise ValidationError({"quantity": "Investment holding quantity cannot be negative."})
        if self.asset_id and self.fund_id and self.asset.fund_id != self.fund_id:
            raise ValidationError({"fund": "Investment holding fund must match the asset fund."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.asset.name} - {self.quantity}"


class InvestmentValuation(models.Model):
    class ValuationType(models.TextChoices):
        MARKET_QUOTE = "market_quote", "Market Quote"
        BANK_STATEMENT = "bank_statement", "Bank Statement"
        BROKER_STATEMENT = "broker_statement", "Broker Statement"
        DIRECTOR_ESTIMATE = "director_estimate", "Director Estimate"
        INDEPENDENT_VALUATION = "independent_valuation", "Independent Valuation"
        COST_BASIS = "cost_basis", "Cost Basis"
        WRITE_DOWN = "write_down", "Write Down"
        WRITE_OFF = "write_off", "Write Off"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING_REVIEW = "pending_review", "Pending Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SUPERSEDED = "superseded", "Superseded"

    class ConfidenceLevel(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"

    valuation_reference = models.CharField(max_length=80, unique=True)
    asset = models.ForeignKey(InvestmentAsset, on_delete=models.PROTECT, related_name="valuations")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="investment_valuations")
    valuation_date = models.DateField()
    valuation_type = models.CharField(max_length=40, choices=ValuationType.choices)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    quantity = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    price_per_unit = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    gross_value = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="investment_valuations")
    exchange_rate = models.DecimalField(max_digits=18, decimal_places=8, null=True, blank=True)
    base_currency_value = models.DecimalField(max_digits=14, decimal_places=2)
    valuation_source = models.CharField(max_length=200)
    evidence_file = models.FileField(upload_to="investment_valuation_evidence/", null=True, blank=True)
    evidence_hash = models.CharField(max_length=64, blank=True)
    confidence_level = models.CharField(max_length=20, choices=ConfidenceLevel.choices, default=ConfidenceLevel.MEDIUM)
    valuation_notes = models.TextField(blank=True)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="prepared_investment_valuations", null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_investment_valuations", null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_investment_valuations", null=True, blank=True)
    prepared_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_investment_valuations", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey("GovernanceDecision", on_delete=models.PROTECT, related_name="investment_valuations", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-valuation_date", "-created_at"]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["asset", "status"]),
            models.Index(fields=["valuation_date"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def clean(self):
        if self.asset_id and self.fund_id and self.asset.fund_id != self.fund_id:
            raise ValidationError({"fund": "Investment valuation fund must match the asset fund."})
        if self.gross_value < Decimal("0.00"):
            raise ValidationError({"gross_value": "Valuation gross value cannot be negative."})
        if self.base_currency_value < Decimal("0.00"):
            raise ValidationError({"base_currency_value": "Valuation base value cannot be negative."})
        if self.quantity is not None and self.quantity < Decimal("0.000000"):
            raise ValidationError({"quantity": "Valuation quantity cannot be negative."})

    def save(self, *args, **kwargs):
        self.clean()
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_investment_update", False):
            original_status = self._loaded_values.get("status")
            financial_fields = {
                "asset_id",
                "fund_id",
                "valuation_date",
                "valuation_type",
                "quantity",
                "price_per_unit",
                "gross_value",
                "currency_id",
                "exchange_rate",
                "base_currency_value",
            }
            changed_fields = {
                field
                for field, original_value in self._loaded_values.items()
                if getattr(self, field) != original_value
            }
            if original_status in {self.Status.APPROVED, self.Status.SUPERSEDED} and changed_fields & financial_fields:
                raise ValidationError("Approved investment valuations cannot be silently edited.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_investment_update"):
            delattr(self, "_allow_investment_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.valuation_reference} - {self.asset.name}"


class InvestmentMonthlySnapshot(models.Model):
    monthly_valuation = models.ForeignKey(MonthlyValuation, on_delete=models.PROTECT, related_name="investment_snapshots")
    asset = models.ForeignKey(InvestmentAsset, on_delete=models.PROTECT, related_name="monthly_snapshots")
    holding = models.ForeignKey(InvestmentHolding, on_delete=models.PROTECT, related_name="monthly_snapshots")
    valuation = models.ForeignKey(InvestmentValuation, on_delete=models.PROTECT, related_name="monthly_snapshots", null=True, blank=True)
    quantity = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    cost_basis = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    approved_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="investment_monthly_snapshots")
    base_currency_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    unrealised_gain_loss = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    snapshot_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["monthly_valuation__year", "monthly_valuation__month", "asset__name"]
        constraints = [
            models.UniqueConstraint(fields=["monthly_valuation", "asset"], name="unique_investment_snapshot_asset_month"),
        ]
        indexes = [
            models.Index(fields=["asset", "snapshot_date"]),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding and self.monthly_valuation.close_status == MonthlyValuation.CloseStatus.CLOSED:
            raise ValidationError("Closed monthly investment snapshots cannot be edited.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.asset.name} - {self.monthly_valuation.year}-{self.monthly_valuation.month:02d}"


class InvestmentDecision(models.Model):
    class DecisionType(models.TextChoices):
        ASSET_CREATED = "asset_created", "Asset Created"
        ASSET_STATUS_CHANGED = "asset_status_changed", "Asset Status Changed"
        TRANSACTION_CREATED = "transaction_created", "Transaction Created"
        TRANSACTION_REVIEWED = "transaction_reviewed", "Transaction Reviewed"
        TRANSACTION_APPROVED = "transaction_approved", "Transaction Approved"
        TRANSACTION_POSTED = "transaction_posted", "Transaction Posted"
        TRANSACTION_REVERSED = "transaction_reversed", "Transaction Reversed"
        VALUATION_CREATED = "valuation_created", "Valuation Created"
        VALUATION_REVIEWED = "valuation_reviewed", "Valuation Reviewed"
        VALUATION_APPROVED = "valuation_approved", "Valuation Approved"
        VALUATION_REJECTED = "valuation_rejected", "Valuation Rejected"
        VALUATION_SUPERSEDED = "valuation_superseded", "Valuation Superseded"
        HOLDING_UPDATED = "holding_updated", "Holding Updated"
        NOTE_ADDED = "note_added", "Note Added"

    investment_transaction = models.ForeignKey(InvestmentTransaction, on_delete=models.PROTECT, related_name="decisions", null=True, blank=True)
    investment_valuation = models.ForeignKey(InvestmentValuation, on_delete=models.PROTECT, related_name="decisions", null=True, blank=True)
    asset = models.ForeignKey(InvestmentAsset, on_delete=models.PROTECT, related_name="decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=40, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="investment_decisions", null=True, blank=True)
    previous_status = models.CharField(max_length=40, blank=True)
    new_status = models.CharField(max_length=40, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey("GovernanceDecision", on_delete=models.PROTECT, related_name="investment_decisions", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["decision_type"]),
            models.Index(fields=["decision_date"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Investment decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def delete(self, *args, **kwargs):
        raise ValidationError("Investment decisions cannot be deleted.")

    def __str__(self):
        target = self.asset or self.investment_transaction or self.investment_valuation
        return f"{target} - {self.get_decision_type_display()}"


class InvestmentRiskPolicy(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        SUPERSEDED = "superseded", "Superseded"
        ARCHIVED = "archived", "Archived"

    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="investment_risk_policies")
    policy_reference = models.CharField(max_length=80, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    maximum_single_asset_allocation_percent = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal("35.0000"))
    maximum_high_risk_allocation_percent = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal("20.0000"))
    maximum_illiquid_allocation_percent = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal("30.0000"))
    maximum_crypto_allocation_percent = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal("0.0000"))
    maximum_private_investment_allocation_percent = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal("25.0000"))
    minimum_cash_liquidity_percent = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal("10.0000"))
    stale_valuation_days_low_risk = models.PositiveIntegerField(default=90)
    stale_valuation_days_medium_risk = models.PositiveIntegerField(default=60)
    stale_valuation_days_high_risk = models.PositiveIntegerField(default=30)
    stale_valuation_days_critical_risk = models.PositiveIntegerField(default=14)
    require_governance_approval_for_high_risk_assets = models.BooleanField(default=True)
    require_governance_approval_for_policy_breach = models.BooleanField(default=True)
    require_governance_approval_for_illiquid_assets = models.BooleanField(default=True)
    block_month_close_on_critical_breach = models.BooleanField(default=True)
    block_investment_posting_on_critical_breach = models.BooleanField(default=True)
    warn_on_medium_breach = models.BooleanField(default=True)
    require_risk_review_before_posting = models.BooleanField(default=True)
    effective_date = models.DateField(default=timezone.localdate)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_investment_risk_policies", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_investment_risk_policies", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-effective_date", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["fund"],
                condition=Q(status="active"),
                name="unique_active_investment_risk_policy_per_fund",
            ),
        ]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["effective_date"]),
        ]

    def clean(self):
        percent_fields = [
            "maximum_single_asset_allocation_percent",
            "maximum_high_risk_allocation_percent",
            "maximum_illiquid_allocation_percent",
            "maximum_crypto_allocation_percent",
            "maximum_private_investment_allocation_percent",
            "minimum_cash_liquidity_percent",
        ]
        errors = {}
        for field in percent_fields:
            value = getattr(self, field)
            if value < Decimal("0.0000") or value > Decimal("100.0000"):
                errors[field] = "Percent must be between 0 and 100."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.policy_reference} - {self.get_status_display()}"


class InvestmentRiskReview(models.Model):
    class ReviewType(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        PRE_POSTING = "pre_posting", "Pre-Posting"
        PRE_MONTH_CLOSE = "pre_month_close", "Pre-Month Close"
        AD_HOC = "ad_hoc", "Ad Hoc"
        ANNUAL = "annual", "Annual"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        APPROVED = "approved", "Approved"
        ARCHIVED = "archived", "Archived"

    review_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="investment_risk_reviews")
    review_date = models.DateField(default=timezone.localdate)
    review_type = models.CharField(max_length=30, choices=ReviewType.choices, default=ReviewType.AD_HOC)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="investment_risk_reviews_run", null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_investment_risk_reviews", null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    total_checks = models.PositiveIntegerField(default=0)
    open_warnings = models.PositiveIntegerField(default=0)
    open_high = models.PositiveIntegerField(default=0)
    open_critical = models.PositiveIntegerField(default=0)
    summary = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    linked_monthly_valuation = models.ForeignKey(MonthlyValuation, on_delete=models.PROTECT, related_name="investment_risk_reviews", null=True, blank=True)
    linked_governance_decision = models.ForeignKey("GovernanceDecision", on_delete=models.PROTECT, related_name="investment_risk_reviews", null=True, blank=True)
    linked_investment_transaction = models.ForeignKey(InvestmentTransaction, on_delete=models.PROTECT, related_name="risk_reviews", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-review_date", "-created_at"]
        indexes = [
            models.Index(fields=["fund", "review_type", "status"]),
            models.Index(fields=["review_date"]),
        ]

    def __str__(self):
        return f"{self.review_reference} - {self.get_review_type_display()}"


class InvestmentRiskCheck(models.Model):
    class CheckType(models.TextChoices):
        SINGLE_ASSET_CONCENTRATION = "single_asset_concentration", "Single Asset Concentration"
        HIGH_RISK_EXPOSURE = "high_risk_exposure", "High-Risk Exposure"
        ILLIQUID_EXPOSURE = "illiquid_exposure", "Illiquid Exposure"
        CRYPTO_EXPOSURE = "crypto_exposure", "Crypto Exposure"
        PRIVATE_INVESTMENT_EXPOSURE = "private_investment_exposure", "Private Investment Exposure"
        MINIMUM_CASH_LIQUIDITY = "minimum_cash_liquidity", "Minimum Cash Liquidity"
        STALE_VALUATION = "stale_valuation", "Stale Valuation"
        MISSING_VALUATION = "missing_valuation", "Missing Valuation"
        MISSING_GOVERNANCE_APPROVAL = "missing_governance_approval", "Missing Governance Approval"
        MISSING_EVIDENCE = "missing_evidence", "Missing Evidence"
        NEGATIVE_HOLDING = "negative_holding", "Negative Holding"
        UNPOSTED_TRANSACTION = "unposted_transaction", "Unposted Transaction"
        MANUAL_VALUATION_REVIEW = "manual_valuation_review", "Manual Valuation Review"
        POLICY_EXCEPTION = "policy_exception", "Policy Exception"
        OTHER = "other", "Other"

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ACKNOWLEDGED = "acknowledged", "Acknowledged"
        RESOLVED = "resolved", "Resolved"
        ACCEPTED_EXCEPTION = "accepted_exception", "Accepted Exception"
        FALSE_POSITIVE = "false_positive", "False Positive"

    check_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="investment_risk_checks")
    asset = models.ForeignKey(InvestmentAsset, on_delete=models.PROTECT, related_name="risk_checks", null=True, blank=True)
    holding = models.ForeignKey(InvestmentHolding, on_delete=models.PROTECT, related_name="risk_checks", null=True, blank=True)
    investment_transaction = models.ForeignKey(InvestmentTransaction, on_delete=models.PROTECT, related_name="risk_checks", null=True, blank=True)
    investment_valuation = models.ForeignKey(InvestmentValuation, on_delete=models.PROTECT, related_name="risk_checks", null=True, blank=True)
    monthly_valuation = models.ForeignKey(MonthlyValuation, on_delete=models.PROTECT, related_name="investment_risk_checks", null=True, blank=True)
    reviews = models.ManyToManyField(InvestmentRiskReview, related_name="checks", blank=True)
    check_type = models.CharField(max_length=50, choices=CheckType.choices)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.INFO)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.OPEN)
    description = models.TextField()
    calculated_value = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    threshold_value = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    breach_amount = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    detected_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="resolved_investment_risk_checks", null=True, blank=True)
    resolution_notes = models.TextField(blank=True)
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="accepted_investment_risk_checks", null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    acceptance_reason = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey("GovernanceDecision", on_delete=models.PROTECT, related_name="investment_risk_checks", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-detected_at", "-created_at"]
        indexes = [
            models.Index(fields=["fund", "status", "severity"]),
            models.Index(fields=["fund", "check_type"]),
            models.Index(fields=["asset", "check_type"]),
        ]

    def __str__(self):
        return f"{self.check_reference} - {self.get_check_type_display()}"


class InvestmentPolicyException(models.Model):
    class ExceptionType(models.TextChoices):
        TEMPORARY_EXCEPTION = "temporary_exception", "Temporary Exception"
        PERMANENT_EXCEPTION = "permanent_exception", "Permanent Exception"
        GOVERNANCE_APPROVED_EXCEPTION = "governance_approved_exception", "Governance-Approved Exception"
        FALSE_POSITIVE = "false_positive", "False Positive"
        OPERATIONAL_DELAY = "operational_delay", "Operational Delay"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"
        REVOKED = "revoked", "Revoked"

    exception_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="investment_policy_exceptions")
    risk_check = models.ForeignKey(InvestmentRiskCheck, on_delete=models.PROTECT, related_name="policy_exceptions")
    asset = models.ForeignKey(InvestmentAsset, on_delete=models.PROTECT, related_name="policy_exceptions", null=True, blank=True)
    investment_transaction = models.ForeignKey(InvestmentTransaction, on_delete=models.PROTECT, related_name="policy_exceptions", null=True, blank=True)
    monthly_valuation = models.ForeignKey(MonthlyValuation, on_delete=models.PROTECT, related_name="investment_policy_exceptions", null=True, blank=True)
    exception_type = models.CharField(max_length=40, choices=ExceptionType.choices, default=ExceptionType.TEMPORARY_EXCEPTION)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)
    reason = models.TextField()
    mitigation_plan = models.TextField(blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="requested_investment_policy_exceptions", null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_investment_policy_exceptions", null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_investment_policy_exceptions", null=True, blank=True)
    revoked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="revoked_investment_policy_exceptions", null=True, blank=True)
    requested_at = models.DateTimeField(default=timezone.now)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    revocation_reason = models.TextField(null=True, blank=True)
    linked_governance_decision = models.ForeignKey("GovernanceDecision", on_delete=models.PROTECT, related_name="investment_policy_exceptions", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["risk_check", "status"]),
            models.Index(fields=["expiry_date"]),
        ]

    def clean(self):
        if not (self.reason or "").strip():
            raise ValidationError({"reason": "Policy exceptions require a reason."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.exception_reference} - {self.get_status_display()}"


class PortfolioPerformancePeriod(models.Model):
    class PeriodType(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        QUARTERLY = "quarterly", "Quarterly"
        ANNUAL = "annual", "Annual"
        CUSTOM = "custom", "Custom"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        CALCULATED = "calculated", "Calculated"
        REVIEWED = "reviewed", "Reviewed"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    class CalculationBasis(models.TextChoices):
        MONTHLY_VALUATIONS = "monthly_valuations", "Monthly Valuations"
        APPROVED_INVESTMENT_SNAPSHOTS = "approved_investment_snapshots", "Approved Investment Snapshots"
        LEDGER_AND_SNAPSHOTS = "ledger_and_snapshots", "Ledger And Snapshots"
        MANUAL_REVIEW = "manual_review", "Manual Review"

    period_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="performance_periods")
    period_type = models.CharField(max_length=20, choices=PeriodType.choices)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    opening_nav = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    closing_nav = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    net_contributions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    net_withdrawals = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    investment_income = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    realised_gain_loss = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    unrealised_gain_loss = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    fees_and_expenses = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_return_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    simple_return_percent = models.DecimalField(max_digits=9, decimal_places=4, default=Decimal("0.0000"))
    money_weighted_return_percent = models.DecimalField(max_digits=9, decimal_places=4, null=True, blank=True)
    time_weighted_return_percent = models.DecimalField(max_digits=9, decimal_places=4, null=True, blank=True)
    unit_price_start = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    unit_price_end = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    unit_price_return_percent = models.DecimalField(max_digits=9, decimal_places=4, null=True, blank=True)
    calculation_basis = models.CharField(max_length=40, choices=CalculationBasis.choices, default=CalculationBasis.LEDGER_AND_SNAPSHOTS)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_performance_periods", null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="published_performance_periods", null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_performance_periods", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-end_date", "-created_at"]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["start_date", "end_date"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def clean(self):
        if self.end_date < self.start_date:
            raise ValidationError({"end_date": "End date cannot be before start date."})

    def save(self, *args, **kwargs):
        self.clean()
        if (
            not self._state.adding
            and hasattr(self, "_loaded_values")
            and self._loaded_values.get("status") == self.Status.PUBLISHED
            and not getattr(self, "_allow_performance_update", False)
        ):
            protected_fields = {
                "opening_nav",
                "closing_nav",
                "net_contributions",
                "net_withdrawals",
                "investment_income",
                "realised_gain_loss",
                "unrealised_gain_loss",
                "fees_and_expenses",
                "total_return_amount",
                "simple_return_percent",
                "money_weighted_return_percent",
                "time_weighted_return_percent",
                "unit_price_start",
                "unit_price_end",
                "unit_price_return_percent",
                "calculation_basis",
                "start_date",
                "end_date",
                "period_type",
            }
            changed_fields = {
                field
                for field, original_value in self._loaded_values.items()
                if getattr(self, field) != original_value
            }
            if changed_fields & protected_fields:
                raise ValidationError("Published performance periods cannot be silently recalculated or edited.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_performance_update"):
            delattr(self, "_allow_performance_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.period_reference} - {self.get_status_display()}"


class AssetPerformanceRecord(models.Model):
    class DataQuality(models.TextChoices):
        COMPLETE = "complete", "Complete"
        ESTIMATED = "estimated", "Estimated"
        MISSING_OPENING = "missing_opening", "Missing Opening"
        MISSING_CLOSING = "missing_closing", "Missing Closing"
        MISSING_VALUATION = "missing_valuation", "Missing Valuation"
        MANUAL_REVIEW_REQUIRED = "manual_review_required", "Manual Review Required"

    performance_period = models.ForeignKey(PortfolioPerformancePeriod, on_delete=models.PROTECT, related_name="asset_records")
    asset = models.ForeignKey(InvestmentAsset, on_delete=models.PROTECT, related_name="performance_records")
    opening_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    closing_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    net_buys = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    net_sells = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    income = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    fees = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    realised_gain_loss = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    unrealised_gain_loss = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_return_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    simple_return_percent = models.DecimalField(max_digits=9, decimal_places=4, default=Decimal("0.0000"))
    allocation_start_percent = models.DecimalField(max_digits=9, decimal_places=4, default=Decimal("0.0000"))
    allocation_end_percent = models.DecimalField(max_digits=9, decimal_places=4, default=Decimal("0.0000"))
    contribution_to_return_percent = models.DecimalField(max_digits=9, decimal_places=4, null=True, blank=True)
    valuation_start = models.ForeignKey(InvestmentValuation, on_delete=models.PROTECT, related_name="performance_opening_records", null=True, blank=True)
    valuation_end = models.ForeignKey(InvestmentValuation, on_delete=models.PROTECT, related_name="performance_closing_records", null=True, blank=True)
    holding_start_snapshot = models.ForeignKey(InvestmentMonthlySnapshot, on_delete=models.PROTECT, related_name="performance_opening_records", null=True, blank=True)
    holding_end_snapshot = models.ForeignKey(InvestmentMonthlySnapshot, on_delete=models.PROTECT, related_name="performance_closing_records", null=True, blank=True)
    data_quality = models.CharField(max_length=30, choices=DataQuality.choices, default=DataQuality.COMPLETE)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["asset__name"]
        constraints = [
            models.UniqueConstraint(fields=["performance_period", "asset"], name="unique_asset_performance_period_asset"),
        ]
        indexes = [
            models.Index(fields=["performance_period", "data_quality"]),
        ]

    def save(self, *args, **kwargs):
        if self.performance_period.status == PortfolioPerformancePeriod.Status.PUBLISHED and not getattr(self, "_allow_performance_update", False):
            raise ValidationError("Published asset performance records cannot be silently edited.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_performance_update"):
            delattr(self, "_allow_performance_update")

    def __str__(self):
        return f"{self.performance_period.period_reference} - {self.asset.name}"


class MemberPerformanceSummary(models.Model):
    class DataQuality(models.TextChoices):
        COMPLETE = "complete", "Complete"
        MISSING_SNAPSHOT = "missing_snapshot", "Missing Snapshot"
        MANUAL_REVIEW_REQUIRED = "manual_review_required", "Manual Review Required"

    performance_period = models.ForeignKey(PortfolioPerformancePeriod, on_delete=models.PROTECT, related_name="member_summaries")
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="performance_summaries")
    opening_units = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    closing_units = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    opening_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    closing_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    contributions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    withdrawals = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    net_member_cashflow = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    estimated_member_gain_loss = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    unit_price_start = models.DecimalField(max_digits=18, decimal_places=6, default=Decimal("1.000000"))
    unit_price_end = models.DecimalField(max_digits=18, decimal_places=6, default=Decimal("1.000000"))
    unit_price_return_percent = models.DecimalField(max_digits=9, decimal_places=4, default=Decimal("0.0000"))
    data_quality = models.CharField(max_length=30, choices=DataQuality.choices, default=DataQuality.COMPLETE)
    member_visible = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["member__membership_number"]
        constraints = [
            models.UniqueConstraint(fields=["performance_period", "member"], name="unique_member_performance_period_member"),
        ]
        indexes = [
            models.Index(fields=["member", "member_visible"]),
            models.Index(fields=["performance_period", "data_quality"]),
        ]

    def save(self, *args, **kwargs):
        if self.performance_period.status == PortfolioPerformancePeriod.Status.PUBLISHED and not getattr(self, "_allow_performance_update", False):
            raise ValidationError("Published member performance summaries cannot be silently edited.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_performance_update"):
            delattr(self, "_allow_performance_update")

    def __str__(self):
        return f"{self.performance_period.period_reference} - {self.member}"


class PerformanceReportDecision(models.Model):
    class DecisionType(models.TextChoices):
        CREATED = "created", "Created"
        CALCULATED = "calculated", "Calculated"
        REVIEWED = "reviewed", "Reviewed"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"
        RECALCULATED = "recalculated", "Recalculated"
        NOTE_ADDED = "note_added", "Note Added"

    performance_period = models.ForeignKey(PortfolioPerformancePeriod, on_delete=models.PROTECT, related_name="decisions")
    decision_type = models.CharField(max_length=30, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="performance_report_decisions", null=True, blank=True)
    previous_status = models.CharField(max_length=30, blank=True)
    new_status = models.CharField(max_length=30, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["decision_type"]),
            models.Index(fields=["decision_date"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Performance report decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def delete(self, *args, **kwargs):
        raise ValidationError("Performance report decisions cannot be deleted.")

    def __str__(self):
        return f"{self.performance_period.period_reference} - {self.get_decision_type_display()}"


class PerformanceDataWarning(models.Model):
    class WarningType(models.TextChoices):
        MISSING_OPENING_MONTHLY_VALUATION = "missing_opening_monthly_valuation", "Missing Opening Monthly Valuation"
        MISSING_CLOSING_MONTHLY_VALUATION = "missing_closing_monthly_valuation", "Missing Closing Monthly Valuation"
        MISSING_ASSET_OPENING_VALUATION = "missing_asset_opening_valuation", "Missing Asset Opening Valuation"
        MISSING_ASSET_CLOSING_VALUATION = "missing_asset_closing_valuation", "Missing Asset Closing Valuation"
        MISSING_MEMBER_SNAPSHOT = "missing_member_snapshot", "Missing Member Snapshot"
        STALE_INVESTMENT_VALUATION_USED = "stale_investment_valuation_used", "Stale Investment Valuation Used"
        UNPOSTED_INVESTMENT_TRANSACTIONS = "unposted_investment_transactions", "Unposted Investment Transactions"
        UNRESOLVED_CRITICAL_INVESTMENT_RISK = "unresolved_critical_investment_risk", "Unresolved Critical Investment Risk"
        UNPUBLISHED_STATEMENTS = "unpublished_statements", "Unpublished Statements"
        REOPENED_MONTH_INVOLVED = "reopened_month_involved", "Reopened Month Involved"
        MANUAL_REVIEW_REQUIRED = "manual_review_required", "Manual Review Required"

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    performance_period = models.ForeignKey(PortfolioPerformancePeriod, on_delete=models.PROTECT, related_name="warnings")
    warning_type = models.CharField(max_length=50, choices=WarningType.choices)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.WARNING)
    message = models.TextField()
    linked_asset = models.ForeignKey(InvestmentAsset, on_delete=models.PROTECT, related_name="performance_warnings", null=True, blank=True)
    linked_member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="performance_warnings", null=True, blank=True)
    linked_monthly_valuation = models.ForeignKey(MonthlyValuation, on_delete=models.PROTECT, related_name="performance_warnings", null=True, blank=True)
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="accepted_performance_warnings", null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    acceptance_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["performance_period", "severity"]),
            models.Index(fields=["warning_type"]),
        ]

    @property
    def is_accepted(self):
        return self.accepted_at is not None

    def __str__(self):
        return f"{self.performance_period.period_reference} - {self.get_warning_type_display()}"


class NotificationTemplate(models.Model):
    class TemplateType(models.TextChoices):
        EMAIL = "email", "Email"
        IN_APP = "in_app", "In App"
        SYSTEM = "system", "System"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    template_reference = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=160)
    template_type = models.CharField(max_length=20, choices=TemplateType.choices, default=TemplateType.EMAIL)
    event_type = models.CharField(max_length=60, choices=NOTIFICATION_EVENT_TYPE_CHOICES)
    subject_template = models.CharField(max_length=255)
    body_text_template = models.TextField()
    body_html_template = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    is_system_default = models.BooleanField(default=False)
    visible_to_members = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_notification_templates", null=True, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="updated_notification_templates", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["event_type", "template_type", "name"]
        indexes = [
            models.Index(fields=["event_type", "template_type", "status"]),
            models.Index(fields=["is_system_default"]),
        ]

    def __str__(self):
        return f"{self.template_reference} - {self.name}"


class NotificationMessage(models.Model):
    class Channel(models.TextChoices):
        EMAIL = "email", "Email"
        IN_APP = "in_app", "In App"
        SYSTEM = "system", "System"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        QUEUED = "queued", "Queued"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        SKIPPED = "skipped", "Skipped"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    message_reference = models.CharField(max_length=80, unique=True)
    template = models.ForeignKey(NotificationTemplate, on_delete=models.SET_NULL, related_name="messages", null=True, blank=True)
    event_type = models.CharField(max_length=60, choices=NOTIFICATION_EVENT_TYPE_CHOICES)
    channel = models.CharField(max_length=20, choices=Channel.choices, default=Channel.EMAIL)
    recipient_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="notification_messages", null=True, blank=True)
    recipient_email = models.EmailField(blank=True)
    recipient_name = models.CharField(max_length=160, blank=True)
    subject = models.CharField(max_length=255)
    body_text = models.TextField()
    body_html = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.NORMAL)
    related_object_type = models.CharField(max_length=120, blank=True)
    related_object_id = models.CharField(max_length=80, blank=True)
    related_reference = models.CharField(max_length=160, blank=True)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    queued_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    failure_reason = models.TextField(blank=True)
    retry_count = models.PositiveIntegerField(default=0)
    max_retries = models.PositiveIntegerField(default=3)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_notification_messages", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "scheduled_for"]),
            models.Index(fields=["event_type", "recipient_email"]),
            models.Index(fields=["related_object_type", "related_object_id"]),
        ]

    def __str__(self):
        return f"{self.message_reference} - {self.get_status_display()}"


class NotificationPreference(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_preferences")
    event_type = models.CharField(max_length=60, choices=NOTIFICATION_EVENT_TYPE_CHOICES)
    email_enabled = models.BooleanField(default=True)
    in_app_enabled = models.BooleanField(default=True)
    digest_enabled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["event_type"]
        constraints = [
            models.UniqueConstraint(fields=["user", "event_type"], name="unique_notification_preference_user_event"),
        ]

    def __str__(self):
        return f"{self.user} - {self.get_event_type_display()}"


class NotificationPolicySetting(models.Model):
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="notification_policies", null=True, blank=True)
    email_sending_enabled = models.BooleanField(default=True)
    development_email_mode = models.BooleanField(default=True)
    default_from_email = models.EmailField(default="no-reply@firstprincipalfund.local")
    admin_alert_email = models.EmailField(blank=True)
    send_invitation_emails = models.BooleanField(default=True)
    send_password_reset_emails = models.BooleanField(default=True)
    send_statement_published_emails = models.BooleanField(default=True)
    send_withdrawal_status_emails = models.BooleanField(default=True)
    send_governance_acknowledgement_reminders = models.BooleanField(default=True)
    send_onboarding_status_emails = models.BooleanField(default=True)
    send_security_alerts = models.BooleanField(default=True)
    send_backup_alerts = models.BooleanField(default=True)
    reminder_default_days_before_due = models.PositiveIntegerField(default=3)
    overdue_reminder_frequency_days = models.PositiveIntegerField(default=7)
    max_email_retries = models.PositiveIntegerField(default=3)
    suppress_duplicate_event_within_minutes = models.PositiveIntegerField(default=30)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fund__name", "id"]

    def __str__(self):
        return f"Notification policy - {self.fund or 'Global'}"


class NotificationEventLog(models.Model):
    class Status(models.TextChoices):
        GENERATED = "generated", "Generated"
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"
        SUPPRESSED_DUPLICATE = "suppressed_duplicate", "Suppressed Duplicate"
        CANCELLED = "cancelled", "Cancelled"

    event_reference = models.CharField(max_length=80, unique=True)
    event_type = models.CharField(max_length=60, choices=NOTIFICATION_EVENT_TYPE_CHOICES)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="notification_event_logs", null=True, blank=True)
    recipient_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="received_notification_event_logs", null=True, blank=True)
    recipient_email = models.EmailField(blank=True)
    related_object_type = models.CharField(max_length=120, blank=True)
    related_object_id = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.GENERATED)
    message = models.ForeignKey(NotificationMessage, on_delete=models.SET_NULL, related_name="event_logs", null=True, blank=True)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["event_type", "status"]),
            models.Index(fields=["recipient_email"]),
            models.Index(fields=["related_object_type", "related_object_id"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Notification event logs are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def delete(self, *args, **kwargs):
        raise ValidationError("Notification event logs cannot be deleted.")

    def __str__(self):
        return f"{self.event_reference} - {self.get_status_display()}"


class LoanPolicySetting(models.Model):
    class InterestMethod(models.TextChoices):
        NONE = "none", "None"
        FLAT = "flat", "Flat"
        REDUCING_BALANCE = "reducing_balance", "Reducing Balance"

    class RepaymentFrequency(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        WEEKLY = "weekly", "Weekly"
        CUSTOM = "custom", "Custom"

    fund = models.OneToOneField(Fund, on_delete=models.PROTECT, related_name="loan_policy")
    allow_loans = models.BooleanField(default=True)
    require_founder_admin_approval = models.BooleanField(default=True)
    require_treasurer_review = models.BooleanField(default=True)
    require_guarantors = models.BooleanField(default=True)
    minimum_guarantors = models.PositiveIntegerField(default=1)
    maximum_active_loans_per_member = models.PositiveIntegerField(default=1)
    maximum_loan_amount_percent_of_member_value = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal("50.0000"))
    maximum_loan_amount_absolute = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    minimum_membership_months = models.PositiveIntegerField(default=3)
    require_no_overdue_contributions = models.BooleanField(default=True)
    require_current_governance_acknowledgements = models.BooleanField(default=True)
    require_signed_loan_agreement = models.BooleanField(default=True)
    require_disbursement_evidence_before_posting = models.BooleanField(default=True)
    require_backup_before_disbursement_posting = models.BooleanField(default=True)
    interest_enabled = models.BooleanField(default=False)
    default_interest_rate_percent = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal("0.0000"))
    interest_method = models.CharField(max_length=30, choices=InterestMethod.choices, default=InterestMethod.NONE)
    default_term_months = models.PositiveIntegerField(default=6)
    repayment_frequency = models.CharField(max_length=20, choices=RepaymentFrequency.choices, default=RepaymentFrequency.MONTHLY)
    grace_period_days = models.PositiveIntegerField(default=0)
    allow_early_repayment = models.BooleanField(default=True)
    allow_partial_repayment = models.BooleanField(default=True)
    loan_statement_member_visible = models.BooleanField(default=True)
    arrears_detection_enabled = models.BooleanField(default=True)
    grace_period_days = models.PositiveIntegerField(default=0)
    warning_after_days_overdue = models.PositiveIntegerField(default=1)
    high_risk_after_days_overdue = models.PositiveIntegerField(default=30)
    critical_after_days_overdue = models.PositiveIntegerField(default=60)
    default_watch_after_days_overdue = models.PositiveIntegerField(default=90)
    send_repayment_due_reminders = models.BooleanField(default=True)
    reminder_days_before_due = models.PositiveIntegerField(default=3)
    send_overdue_reminders = models.BooleanField(default=True)
    overdue_reminder_frequency_days = models.PositiveIntegerField(default=7)
    notify_guarantors_on_overdue = models.BooleanField(default=False)
    require_governance_for_restructure = models.BooleanField(default=True)
    require_founder_admin_for_restructure = models.BooleanField(default=True)
    require_governance_for_writeoff = models.BooleanField(default=True)
    require_founder_admin_for_writeoff = models.BooleanField(default=True)
    allow_interest_adjustment_on_restructure = models.BooleanField(default=False)
    allow_schedule_pause = models.BooleanField(default=True)
    allow_partial_writeoff = models.BooleanField(default=True)
    require_backup_before_writeoff_posting = models.BooleanField(default=True)
    block_month_close_on_critical_loan_arrears = models.BooleanField(default=False)
    include_arrears_in_member_statement = models.BooleanField(default=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="updated_loan_policies", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fund__name"]

    def clean(self):
        if self.maximum_loan_amount_percent_of_member_value < Decimal("0.0000") or self.maximum_loan_amount_percent_of_member_value > Decimal("100.0000"):
            raise ValidationError({"maximum_loan_amount_percent_of_member_value": "Loan amount percent must be between 0 and 100."})
        if self.maximum_loan_amount_absolute is not None and self.maximum_loan_amount_absolute < Decimal("0.00"):
            raise ValidationError({"maximum_loan_amount_absolute": "Maximum loan amount cannot be negative."})
        if not self.interest_enabled:
            self.default_interest_rate_percent = Decimal("0.0000")
            self.interest_method = self.InterestMethod.NONE

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Loan policy for {self.fund}"


class LoanProduct(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        ARCHIVED = "archived", "Archived"

    product_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="loan_products")
    name = models.CharField(max_length=160)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    description = models.TextField(blank=True)
    minimum_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    maximum_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="loan_products")
    interest_rate_percent = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal("0.0000"))
    interest_method = models.CharField(max_length=30, choices=LoanPolicySetting.InterestMethod.choices, default=LoanPolicySetting.InterestMethod.NONE)
    minimum_term_months = models.PositiveIntegerField(default=1)
    maximum_term_months = models.PositiveIntegerField(default=6)
    repayment_frequency = models.CharField(max_length=20, choices=LoanPolicySetting.RepaymentFrequency.choices, default=LoanPolicySetting.RepaymentFrequency.MONTHLY)
    requires_guarantors = models.BooleanField(default=True)
    minimum_guarantors = models.PositiveIntegerField(default=1)
    requires_founder_admin_approval = models.BooleanField(default=True)
    requires_treasurer_review = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_loan_products", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["fund", "status"]),
        ]

    def clean(self):
        if self.minimum_amount < Decimal("0.00") or self.maximum_amount < Decimal("0.00"):
            raise ValidationError("Loan product amounts cannot be negative.")
        if self.maximum_amount < self.minimum_amount:
            raise ValidationError({"maximum_amount": "Maximum amount cannot be below minimum amount."})
        if self.maximum_term_months < self.minimum_term_months:
            raise ValidationError({"maximum_term_months": "Maximum term cannot be below minimum term."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.product_reference} - {self.name}"


class LoanApplication(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        INFO_REQUESTED = "info_requested", "Info Requested"
        GUARANTOR_REVIEW = "guarantor_review", "Guarantor Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"
        EXPIRED = "expired", "Expired"
        CONVERTED_TO_LOAN = "converted_to_loan", "Converted To Loan"

    class EligibilityStatus(models.TextChoices):
        NOT_CHECKED = "not_checked", "Not Checked"
        ELIGIBLE = "eligible", "Eligible"
        WARNING = "warning", "Warning"
        INELIGIBLE = "ineligible", "Ineligible"
        MANUAL_REVIEW_REQUIRED = "manual_review_required", "Manual Review Required"

    application_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="loan_applications")
    applicant_member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="loan_applications")
    applicant_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="loan_applications")
    loan_product = models.ForeignKey(LoanProduct, on_delete=models.PROTECT, related_name="loan_applications")
    requested_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="loan_applications")
    requested_term_months = models.PositiveIntegerField()
    proposed_purpose = models.TextField()
    repayment_source = models.TextField(blank=True)
    existing_obligations = models.TextField(blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    eligibility_status = models.CharField(max_length=30, choices=EligibilityStatus.choices, default=EligibilityStatus.NOT_CHECKED)
    eligibility_summary = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_loan_applications", null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_loan_applications", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_loan_applications", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    admin_notes = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["applicant_member", "status"]),
            models.Index(fields=["eligibility_status"]),
        ]

    def __str__(self):
        return f"{self.application_reference} - {self.get_status_display()}"


class LoanGuarantor(models.Model):
    class Status(models.TextChoices):
        INVITED = "invited", "Invited"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        WITHDRAWN = "withdrawn", "Withdrawn"
        REPLACED = "replaced", "Replaced"

    loan_application = models.ForeignKey(LoanApplication, on_delete=models.PROTECT, related_name="guarantors")
    guarantor_member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="loan_guarantees")
    guarantor_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="loan_guarantees")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.INVITED)
    guaranteed_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    guarantee_percent = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True)
    acceptance_text = models.TextField(blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    declined_at = models.DateTimeField(null=True, blank=True)
    decline_reason = models.TextField(blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="requested_loan_guarantees", null=True, blank=True)
    requested_at = models.DateTimeField(default=timezone.now)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["loan_application", "guarantor_member"], name="unique_loan_guarantor_per_application"),
        ]

    def __str__(self):
        return f"{self.loan_application.application_reference} - {self.guarantor_user.email}"


class LoanApplicationDecision(models.Model):
    class DecisionType(models.TextChoices):
        CREATED = "created", "Created"
        SUBMITTED = "submitted", "Submitted"
        ELIGIBILITY_CHECKED = "eligibility_checked", "Eligibility Checked"
        INFO_REQUESTED = "info_requested", "Info Requested"
        GUARANTOR_REQUESTED = "guarantor_requested", "Guarantor Requested"
        GUARANTOR_ACCEPTED = "guarantor_accepted", "Guarantor Accepted"
        GUARANTOR_DECLINED = "guarantor_declined", "Guarantor Declined"
        REVIEWED = "reviewed", "Reviewed"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"
        EXPIRED = "expired", "Expired"
        CONVERTED_TO_LOAN = "converted_to_loan", "Converted To Loan"
        NOTE_ADDED = "note_added", "Note Added"

    loan_application = models.ForeignKey(LoanApplication, on_delete=models.PROTECT, related_name="decisions")
    decision_type = models.CharField(max_length=40, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="loan_application_decisions", null=True, blank=True)
    previous_status = models.CharField(max_length=30, blank=True)
    new_status = models.CharField(max_length=30, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decision_date", "-created_at"]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Loan application decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Loan application decisions cannot be deleted.")

    def __str__(self):
        return f"{self.loan_application.application_reference} - {self.get_decision_type_display()}"


class LoanAccount(models.Model):
    class Status(models.TextChoices):
        APPROVED_NOT_DISBURSED = "approved_not_disbursed", "Approved Not Disbursed"
        PENDING_DISBURSEMENT_EVIDENCE = "pending_disbursement_evidence", "Pending Disbursement Evidence"
        ACTIVE = "active", "Active"
        REPAID = "repaid", "Repaid"
        CANCELLED = "cancelled", "Cancelled"
        DEFAULTED = "defaulted", "Defaulted"
        WRITTEN_OFF = "written_off", "Written Off"
        REVERSED = "reversed", "Reversed"

    loan_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="loan_accounts")
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="loan_accounts")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="loan_accounts")
    loan_application = models.OneToOneField(LoanApplication, on_delete=models.PROTECT, related_name="loan_account", null=True, blank=True)
    loan_product = models.ForeignKey(LoanProduct, on_delete=models.PROTECT, related_name="loan_accounts")
    status = models.CharField(max_length=40, choices=Status.choices, default=Status.APPROVED_NOT_DISBURSED)
    principal_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="loan_accounts")
    interest_rate_percent = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal("0.0000"))
    interest_method = models.CharField(max_length=30, choices=LoanPolicySetting.InterestMethod.choices, default=LoanPolicySetting.InterestMethod.NONE)
    term_months = models.PositiveIntegerField()
    repayment_frequency = models.CharField(max_length=20, choices=LoanPolicySetting.RepaymentFrequency.choices, default=LoanPolicySetting.RepaymentFrequency.MONTHLY)
    disbursement_date = models.DateField(null=True, blank=True)
    maturity_date = models.DateField(null=True, blank=True)
    total_interest_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_repayable_amount = models.DecimalField(max_digits=14, decimal_places=2)
    total_repaid_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    outstanding_principal = models.DecimalField(max_digits=14, decimal_places=2)
    outstanding_interest = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    outstanding_total = models.DecimalField(max_digits=14, decimal_places=2)
    linked_disbursement_ledger_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="loan_disbursements", null=True, blank=True)
    linked_reversal_ledger_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="loan_account_reversals", null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_loan_accounts", null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="loan_accounts_approved", null=True, blank=True)
    disbursed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="loan_accounts_disbursed", null=True, blank=True)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="loan_accounts_reversed", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    disbursed_at = models.DateTimeField(null=True, blank=True)
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversal_reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["member", "status"]),
        ]

    def __str__(self):
        return f"{self.loan_reference} - {self.get_status_display()}"


class LoanDisbursementEvidence(models.Model):
    class EvidenceType(models.TextChoices):
        BANK_TRANSFER_RECEIPT = "bank_transfer_receipt", "Bank Transfer Receipt"
        BANK_STATEMENT_LINE = "bank_statement_line", "Bank Statement Line"
        SIGNED_LOAN_AGREEMENT = "signed_loan_agreement", "Signed Loan Agreement"
        INTERNAL_DISBURSEMENT_NOTE = "internal_disbursement_note", "Internal Disbursement Note"
        OTHER = "other", "Other"

    class VerificationStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    loan_account = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name="disbursement_evidence")
    evidence_type = models.CharField(max_length=40, choices=EvidenceType.choices)
    file = models.FileField(upload_to="loan_disbursement_evidence/", null=True, blank=True)
    file_hash = models.CharField(max_length=64, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="loan_disbursement_evidence")
    disbursement_date = models.DateField()
    bank_reference = models.CharField(max_length=160, blank=True)
    payee_name = models.CharField(max_length=160, blank=True)
    payee_account_reference = models.CharField(max_length=80, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="uploaded_loan_disbursement_evidence", null=True, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="verified_loan_disbursement_evidence", null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verification_status = models.CharField(max_length=20, choices=VerificationStatus.choices, default=VerificationStatus.PENDING)
    rejection_reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return f"{self.loan_account.loan_reference} - {self.get_evidence_type_display()}"


class LoanRepaymentSchedule(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        PARTIALLY_PAID = "partially_paid", "Partially Paid"
        PAID = "paid", "Paid"
        OVERDUE = "overdue", "Overdue"
        WAIVED = "waived", "Waived"
        CANCELLED = "cancelled", "Cancelled"

    loan_account = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name="repayment_schedules")
    installment_number = models.PositiveIntegerField()
    due_date = models.DateField()
    principal_due = models.DecimalField(max_digits=14, decimal_places=2)
    interest_due = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_due = models.DecimalField(max_digits=14, decimal_places=2)
    principal_paid = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    interest_paid = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_paid = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["loan_account", "installment_number"]
        constraints = [
            models.UniqueConstraint(fields=["loan_account", "installment_number"], name="unique_loan_schedule_installment"),
        ]

    def __str__(self):
        return f"{self.loan_account.loan_reference} installment {self.installment_number}"


class LoanRepayment(models.Model):
    class Source(models.TextChoices):
        MANUAL = "manual", "Manual"
        BANK_MATCH = "bank_match", "Bank Match"
        CORRECTION = "correction", "Correction"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        POSTED = "posted", "Posted"
        REVERSED = "reversed", "Reversed"

    repayment_reference = models.CharField(max_length=80, unique=True)
    loan_account = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name="repayments")
    repayment_schedule = models.ForeignKey(LoanRepaymentSchedule, on_delete=models.PROTECT, related_name="repayments", null=True, blank=True)
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="loan_repayments")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="loan_repayments")
    repayment_date = models.DateField()
    principal_component = models.DecimalField(max_digits=14, decimal_places=2)
    interest_component = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    linked_bank_statement_line = models.ForeignKey(BankStatementLine, on_delete=models.PROTECT, related_name="loan_repayments", null=True, blank=True)
    linked_ledger_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="loan_repayments", null=True, blank=True)
    linked_reversal_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="loan_repayment_reversals", null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="received_loan_repayments", null=True, blank=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="posted_loan_repayments", null=True, blank=True)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reversed_loan_repayments", null=True, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversal_reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-repayment_date", "-created_at"]

    def __str__(self):
        return f"{self.repayment_reference} - {self.get_status_display()}"


class LoanAccountDecision(models.Model):
    class DecisionType(models.TextChoices):
        CREATED = "created", "Created"
        EVIDENCE_UPLOADED = "evidence_uploaded", "Evidence Uploaded"
        EVIDENCE_VERIFIED = "evidence_verified", "Evidence Verified"
        DISBURSEMENT_POSTED = "disbursement_posted", "Disbursement Posted"
        SCHEDULE_GENERATED = "schedule_generated", "Schedule Generated"
        REPAYMENT_POSTED = "repayment_posted", "Repayment Posted"
        REPAYMENT_REVERSED = "repayment_reversed", "Repayment Reversed"
        LOAN_REPAID = "loan_repaid", "Loan Repaid"
        LOAN_CANCELLED = "loan_cancelled", "Loan Cancelled"
        LOAN_REVERSED = "loan_reversed", "Loan Reversed"
        NOTE_ADDED = "note_added", "Note Added"

    loan_account = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name="decisions")
    decision_type = models.CharField(max_length=40, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="loan_account_decisions", null=True, blank=True)
    previous_status = models.CharField(max_length=40, blank=True)
    new_status = models.CharField(max_length=40, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decision_date", "-created_at"]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Loan account decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Loan account decisions cannot be deleted.")

    def __str__(self):
        return f"{self.loan_account.loan_reference} - {self.get_decision_type_display()}"


class LoanArrearsRecord(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        PARTIALLY_RESOLVED = "partially_resolved", "Partially Resolved"
        RESOLVED = "resolved", "Resolved"
        ACCEPTED_RISK = "accepted_risk", "Accepted Risk"
        WRITTEN_OFF = "written_off", "Written Off"

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    class ArrearsStage(models.TextChoices):
        CURRENT = "current", "Current"
        GRACE_PERIOD = "grace_period", "Grace Period"
        ONE_TO_THIRTY_DAYS = "one_to_thirty_days", "1-30 Days"
        THIRTY_ONE_TO_SIXTY_DAYS = "thirty_one_to_sixty_days", "31-60 Days"
        SIXTY_ONE_TO_NINETY_DAYS = "sixty_one_to_ninety_days", "61-90 Days"
        OVER_NINETY_DAYS = "over_ninety_days", "Over 90 Days"
        DEFAULT_WATCH = "default_watch", "Default Watch"

    arrears_reference = models.CharField(max_length=80, unique=True)
    loan_account = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name="arrears_records")
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="loan_arrears_records")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="loan_arrears_records")
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.OPEN)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.INFO)
    arrears_stage = models.CharField(max_length=40, choices=ArrearsStage.choices, default=ArrearsStage.CURRENT)
    first_missed_due_date = models.DateField()
    latest_missed_due_date = models.DateField(null=True, blank=True)
    days_overdue = models.PositiveIntegerField(default=0)
    principal_overdue = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    interest_overdue = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_overdue = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_outstanding_at_detection = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    repayment_schedule = models.ForeignKey(LoanRepaymentSchedule, on_delete=models.PROTECT, related_name="arrears_records", null=True, blank=True)
    detected_at = models.DateTimeField(default=timezone.now)
    last_reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_loan_arrears", null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="resolved_loan_arrears", null=True, blank=True)
    resolution_notes = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey("GovernanceDecision", on_delete=models.SET_NULL, related_name="loan_arrears_records", null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-days_overdue", "-detected_at"]
        indexes = [
            models.Index(fields=["fund", "status", "severity"]),
            models.Index(fields=["loan_account", "status"]),
            models.Index(fields=["repayment_schedule", "status"]),
        ]

    def __str__(self):
        return f"{self.arrears_reference} - {self.get_status_display()}"


class LoanGuarantorExposure(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        REDUCED = "reduced", "Reduced"
        RELEASED = "released", "Released"
        CALLED = "called", "Called"
        DISPUTED = "disputed", "Disputed"
        CANCELLED = "cancelled", "Cancelled"

    exposure_reference = models.CharField(max_length=80, unique=True)
    loan_account = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name="guarantor_exposures")
    guarantor = models.ForeignKey(LoanGuarantor, on_delete=models.PROTECT, related_name="exposures")
    guarantor_member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="guarantor_exposures")
    borrower_member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="borrower_guarantor_exposures")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="loan_guarantor_exposures")
    guaranteed_amount = models.DecimalField(max_digits=14, decimal_places=2)
    exposure_percent = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True)
    current_exposure_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    borrower_outstanding_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    borrower_total_overdue = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    last_calculated_at = models.DateTimeField(default=timezone.now)
    released_at = models.DateTimeField(null=True, blank=True)
    released_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="released_loan_guarantor_exposures", null=True, blank=True)
    release_reason = models.TextField(blank=True, null=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-current_exposure_amount", "guarantor_member__user__email"]
        constraints = [
            models.UniqueConstraint(fields=["loan_account", "guarantor"], name="unique_guarantor_exposure_per_loan"),
        ]

    def __str__(self):
        return f"{self.exposure_reference} - {self.get_status_display()}"


class LoanReminderRecord(models.Model):
    class ReminderType(models.TextChoices):
        UPCOMING_DUE = "upcoming_due", "Upcoming Due"
        DUE_TODAY = "due_today", "Due Today"
        OVERDUE = "overdue", "Overdue"
        ARREARS_REVIEW = "arrears_review", "Arrears Review"
        GUARANTOR_NOTICE = "guarantor_notice", "Guarantor Notice"
        RESTRUCTURE_REVIEW = "restructure_review", "Restructure Review"
        WRITE_OFF_REVIEW = "write_off_review", "Write-Off Review"

    class Status(models.TextChoices):
        GENERATED = "generated", "Generated"
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"
        CANCELLED = "cancelled", "Cancelled"

    reminder_reference = models.CharField(max_length=80, unique=True)
    loan_account = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name="reminder_records")
    repayment_schedule = models.ForeignKey(LoanRepaymentSchedule, on_delete=models.PROTECT, related_name="reminder_records", null=True, blank=True)
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="loan_reminder_records")
    reminder_type = models.CharField(max_length=40, choices=ReminderType.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.GENERATED)
    scheduled_for = models.DateTimeField()
    sent_at = models.DateTimeField(null=True, blank=True)
    notification_message = models.ForeignKey(NotificationMessage, on_delete=models.SET_NULL, related_name="loan_reminders", null=True, blank=True)
    generated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="generated_loan_reminders", null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-scheduled_for", "-created_at"]
        indexes = [
            models.Index(fields=["loan_account", "reminder_type", "scheduled_for"]),
            models.Index(fields=["status"]),
        ]

    def __str__(self):
        return f"{self.reminder_reference} - {self.get_reminder_type_display()}"


class LoanRestructureRequest(models.Model):
    class RequestType(models.TextChoices):
        EXTEND_TERM = "extend_term", "Extend Term"
        REDUCE_INSTALLMENT = "reduce_installment", "Reduce Installment"
        TEMPORARY_PAUSE = "temporary_pause", "Temporary Pause"
        INTEREST_ADJUSTMENT = "interest_adjustment", "Interest Adjustment"
        PAYMENT_PLAN = "payment_plan", "Payment Plan"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        IMPLEMENTED = "implemented", "Implemented"
        CANCELLED = "cancelled", "Cancelled"

    restructure_reference = models.CharField(max_length=80, unique=True)
    loan_account = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name="restructure_requests")
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="loan_restructure_requests")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="loan_restructure_requests")
    request_type = models.CharField(max_length=40, choices=RequestType.choices)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    reason = models.TextField()
    borrower_notes = models.TextField(blank=True)
    current_outstanding_principal = models.DecimalField(max_digits=14, decimal_places=2)
    current_outstanding_interest = models.DecimalField(max_digits=14, decimal_places=2)
    current_outstanding_total = models.DecimalField(max_digits=14, decimal_places=2)
    proposed_term_months = models.PositiveIntegerField(null=True, blank=True)
    proposed_next_due_date = models.DateField(null=True, blank=True)
    proposed_installment_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    proposed_interest_rate_percent = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True)
    proposed_notes = models.TextField(blank=True)
    impact_summary = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_loan_restructures", null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_loan_restructures", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_loan_restructures", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, null=True)
    implemented_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="implemented_loan_restructures", null=True, blank=True)
    implemented_at = models.DateTimeField(null=True, blank=True)
    linked_governance_decision = models.ForeignKey("GovernanceDecision", on_delete=models.SET_NULL, related_name="loan_restructures", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["loan_account", "status"]),
        ]

    def __str__(self):
        return f"{self.restructure_reference} - {self.get_status_display()}"


class LoanWriteOffRequest(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        POSTED = "posted", "Posted"
        REVERSED = "reversed", "Reversed"
        CANCELLED = "cancelled", "Cancelled"

    class WriteOffType(models.TextChoices):
        FULL = "full", "Full"
        PARTIAL_PRINCIPAL = "partial_principal", "Partial Principal"
        PARTIAL_INTEREST = "partial_interest", "Partial Interest"
        ADMINISTRATIVE_CORRECTION = "administrative_correction", "Administrative Correction"

    writeoff_reference = models.CharField(max_length=80, unique=True)
    loan_account = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name="writeoff_requests")
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="loan_writeoff_requests")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="loan_writeoff_requests")
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    writeoff_type = models.CharField(max_length=40, choices=WriteOffType.choices)
    requested_principal_writeoff = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    requested_interest_writeoff = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    requested_total_writeoff = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    reason = models.TextField()
    evidence_summary = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey("GovernanceDecision", on_delete=models.SET_NULL, related_name="loan_writeoffs", null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_loan_writeoffs", null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_loan_writeoffs", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_loan_writeoffs", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, null=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="posted_loan_writeoffs", null=True, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    linked_writeoff_ledger_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="loan_writeoffs", null=True, blank=True)
    linked_reversal_ledger_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="loan_writeoff_reversals", null=True, blank=True)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reversed_loan_writeoffs", null=True, blank=True)
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversal_reason = models.TextField(blank=True, null=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_loan_writeoffs", null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["loan_account", "status"]),
        ]

    def __str__(self):
        return f"{self.writeoff_reference} - {self.get_status_display()}"


class LoanCollectionNote(models.Model):
    class NoteType(models.TextChoices):
        BORROWER_CONTACT = "borrower_contact", "Borrower Contact"
        GUARANTOR_CONTACT = "guarantor_contact", "Guarantor Contact"
        INTERNAL_NOTE = "internal_note", "Internal Note"
        REPAYMENT_PROMISE = "repayment_promise", "Repayment Promise"
        DISPUTE = "dispute", "Dispute"
        HARDSHIP_NOTE = "hardship_note", "Hardship Note"
        GOVERNANCE_NOTE = "governance_note", "Governance Note"
        OTHER = "other", "Other"

    class Visibility(models.TextChoices):
        STAFF_ONLY = "staff_only", "Staff Only"
        AUDITOR_VISIBLE = "auditor_visible", "Auditor Visible"
        MEMBER_VISIBLE = "member_visible", "Member Visible"

    note_reference = models.CharField(max_length=80, unique=True)
    loan_account = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name="collection_notes")
    arrears_record = models.ForeignKey(LoanArrearsRecord, on_delete=models.PROTECT, related_name="collection_notes", null=True, blank=True)
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="loan_collection_notes")
    note_type = models.CharField(max_length=40, choices=NoteType.choices, default=NoteType.INTERNAL_NOTE)
    visibility = models.CharField(max_length=30, choices=Visibility.choices, default=Visibility.STAFF_ONLY)
    contact_date = models.DateField(null=True, blank=True)
    promised_payment_date = models.DateField(null=True, blank=True)
    promised_payment_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    note_text = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_loan_collection_notes", null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["loan_account", "visibility"]),
            models.Index(fields=["member", "visibility"]),
        ]

    def __str__(self):
        return f"{self.note_reference} - {self.get_note_type_display()}"


class LoanControlDecision(models.Model):
    class DecisionType(models.TextChoices):
        ARREARS_DETECTED = "arrears_detected", "Arrears Detected"
        ARREARS_UPDATED = "arrears_updated", "Arrears Updated"
        ARREARS_RESOLVED = "arrears_resolved", "Arrears Resolved"
        ARREARS_ACCEPTED_RISK = "arrears_accepted_risk", "Arrears Accepted As Risk"
        GUARANTOR_EXPOSURE_CALCULATED = "guarantor_exposure_calculated", "Guarantor Exposure Calculated"
        REMINDER_GENERATED = "reminder_generated", "Reminder Generated"
        COLLECTION_NOTE_ADDED = "collection_note_added", "Collection Note Added"
        RESTRUCTURE_REQUESTED = "restructure_requested", "Restructure Requested"
        RESTRUCTURE_APPROVED = "restructure_approved", "Restructure Approved"
        RESTRUCTURE_REJECTED = "restructure_rejected", "Restructure Rejected"
        RESTRUCTURE_IMPLEMENTED = "restructure_implemented", "Restructure Implemented"
        WRITEOFF_REQUESTED = "writeoff_requested", "Write-Off Requested"
        WRITEOFF_APPROVED = "writeoff_approved", "Write-Off Approved"
        WRITEOFF_REJECTED = "writeoff_rejected", "Write-Off Rejected"
        WRITEOFF_POSTED = "writeoff_posted", "Write-Off Posted"
        WRITEOFF_REVERSED = "writeoff_reversed", "Write-Off Reversed"

    loan_account = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name="control_decisions")
    arrears_record = models.ForeignKey(LoanArrearsRecord, on_delete=models.PROTECT, related_name="control_decisions", null=True, blank=True)
    restructure_request = models.ForeignKey(LoanRestructureRequest, on_delete=models.PROTECT, related_name="control_decisions", null=True, blank=True)
    writeoff_request = models.ForeignKey(LoanWriteOffRequest, on_delete=models.PROTECT, related_name="control_decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=60, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="loan_control_decisions", null=True, blank=True)
    previous_status = models.CharField(max_length=40, blank=True)
    new_status = models.CharField(max_length=40, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey("GovernanceDecision", on_delete=models.SET_NULL, related_name="loan_control_decisions", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decision_date", "-created_at"]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Loan control decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Loan control decisions cannot be deleted.")

    def __str__(self):
        return f"{self.loan_account.loan_reference} - {self.get_decision_type_display()}"


class WithdrawalPolicySetting(models.Model):
    fund = models.OneToOneField(Fund, on_delete=models.PROTECT, related_name="withdrawal_policy")
    default_notice_period_days = models.PositiveIntegerField(default=30)
    maximum_payout_delay_days = models.PositiveIntegerField(default=90)
    allow_partial_withdrawals = models.BooleanField(default=True)
    allow_emergency_withdrawals = models.BooleanField(default=True)
    allow_member_cancellation = models.BooleanField(default=True)
    require_admin_approval = models.BooleanField(default=True)
    require_treasurer_review = models.BooleanField(default=True)
    require_secretary_record = models.BooleanField(default=False)
    minimum_partial_withdrawal_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    maximum_partial_withdrawal_percentage = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal("100.0000"))
    withdrawal_terms_text = models.TextField(blank=True)
    allow_withdrawal_execution = models.BooleanField(default=True)
    require_founder_admin_execution_approval = models.BooleanField(default=True)
    require_treasurer_review_before_execution = models.BooleanField(default=True)
    require_payment_evidence_before_completion = models.BooleanField(default=True)
    require_governance_decision_for_manual_basis = models.BooleanField(default=True)
    require_governance_decision_for_reversal = models.BooleanField(default=True)
    allow_partial_unit_redemption = models.BooleanField(default=True)
    minimum_units_to_redeem = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000001"))
    redemption_decimal_places = models.PositiveSmallIntegerField(default=6)
    allow_execution_against_reopened_month = models.BooleanField(default=False)
    block_execution_if_member_has_unpaid_contributions = models.BooleanField(default=True)
    block_execution_if_latest_statement_unpublished = models.BooleanField(default=False)
    require_backup_before_execution = models.BooleanField(default=True)
    max_days_between_approval_and_execution = models.PositiveIntegerField(null=True, blank=True, default=30)
    payment_evidence_required_types = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fund__name"]

    def clean(self):
        if self.minimum_partial_withdrawal_amount < Decimal("0.00"):
            raise ValidationError({"minimum_partial_withdrawal_amount": "Minimum partial withdrawal amount cannot be negative."})
        if self.maximum_partial_withdrawal_percentage < Decimal("0.0000") or self.maximum_partial_withdrawal_percentage > Decimal("100.0000"):
            raise ValidationError({"maximum_partial_withdrawal_percentage": "Maximum partial withdrawal percentage must be between 0 and 100."})
        if self.minimum_units_to_redeem < Decimal("0.000000"):
            raise ValidationError({"minimum_units_to_redeem": "Minimum units to redeem cannot be negative."})
        if self.redemption_decimal_places > 6:
            raise ValidationError({"redemption_decimal_places": "Redemption decimal places cannot exceed 6 in Phase 2."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Withdrawal policy for {self.fund}"


class WithdrawalRequest(models.Model):
    class RequestType(models.TextChoices):
        FULL_EXIT = "full_exit", "Full Exit"
        PARTIAL_WITHDRAWAL = "partial_withdrawal", "Partial Withdrawal"
        EMERGENCY_WITHDRAWAL = "emergency_withdrawal", "Emergency Withdrawal"
        TEST_SCENARIO = "test_scenario", "Test Scenario"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        INFO_REQUESTED = "info_requested", "Info Requested"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED_BY_MEMBER = "cancelled_by_member", "Cancelled By Member"
        CANCELLED_BY_ADMIN = "cancelled_by_admin", "Cancelled By Admin"
        EXPIRED = "expired", "Expired"
        PAYOUT_PENDING = "payout_pending", "Payout Pending Placeholder"
        PAID_PLACEHOLDER = "paid_placeholder", "Paid Placeholder"

    class LiquidityStatus(models.TextChoices):
        NOT_CHECKED = "not_checked", "Not Checked"
        SUFFICIENT = "sufficient", "Sufficient"
        INSUFFICIENT = "insufficient", "Insufficient"
        DELAYED_POSSIBLE = "delayed_possible", "Delayed Possible"
        MANUAL_REVIEW_REQUIRED = "manual_review_required", "Manual Review Required"

    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="withdrawal_requests")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="withdrawal_requests")
    request_reference = models.CharField(max_length=80, unique=True)
    request_type = models.CharField(max_length=40, choices=RequestType.choices)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    requested_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    requested_percentage = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True)
    reason = models.TextField()
    member_notes = models.TextField(blank=True)
    admin_notes = models.TextField(blank=True)
    latest_closed_valuation = models.ForeignKey(
        MonthlyValuation,
        on_delete=models.PROTECT,
        related_name="withdrawal_requests",
        null=True,
        blank=True,
    )
    member_snapshot = models.ForeignKey(
        MemberMonthlySnapshot,
        on_delete=models.PROTECT,
        related_name="withdrawal_requests",
        null=True,
        blank=True,
    )
    valuation_year = models.PositiveIntegerField(null=True, blank=True)
    valuation_month = models.PositiveIntegerField(null=True, blank=True)
    unit_price_used = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    member_units_at_valuation = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    member_value_at_valuation = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    estimated_payout = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    estimated_payout_notes = models.TextField(blank=True)
    liquidity_status = models.CharField(max_length=40, choices=LiquidityStatus.choices, default=LiquidityStatus.NOT_CHECKED)
    notice_period_days = models.PositiveIntegerField(default=30)
    earliest_payout_date = models.DateField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reviewed_withdrawal_requests", null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="approved_withdrawal_requests", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="rejected_withdrawal_requests", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cancelled_withdrawal_requests", null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-submitted_at"]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["member", "status"]),
            models.Index(fields=["request_type"]),
            models.Index(fields=["expiry_date"]),
        ]

    def clean(self):
        if not self.reason.strip():
            raise ValidationError({"reason": "A withdrawal request reason is required."})
        if self.requested_amount is not None and self.requested_amount < Decimal("0.00"):
            raise ValidationError({"requested_amount": "Requested amount cannot be negative."})
        if self.requested_percentage is not None and (
            self.requested_percentage < Decimal("0.0000") or self.requested_percentage > Decimal("100.0000")
        ):
            raise ValidationError({"requested_percentage": "Requested percentage must be between 0 and 100."})
        if self.latest_closed_valuation_id and self.latest_closed_valuation.close_status != MonthlyValuation.CloseStatus.CLOSED:
            raise ValidationError({"latest_closed_valuation": "Withdrawal valuation basis must be a closed monthly valuation."})
        if self.member_snapshot_id:
            if self.latest_closed_valuation_id and self.member_snapshot.monthly_valuation_id != self.latest_closed_valuation_id:
                raise ValidationError({"member_snapshot": "Withdrawal snapshot must belong to the valuation basis."})
            if self.member_snapshot.member_id != self.member_id:
                raise ValidationError({"member_snapshot": "Withdrawal snapshot must belong to the requesting member."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.request_reference} - {self.get_status_display()}"


class WithdrawalDecision(models.Model):
    class DecisionType(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        INFO_REQUESTED = "info_requested", "Info Requested"
        REVIEWED = "reviewed", "Reviewed"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Expired"
        PAYOUT_PENDING_MARKED = "payout_pending_marked", "Payout Pending Marked"
        NOTE_ADDED = "note_added", "Note Added"
        ESTIMATE_REFRESHED = "estimate_refreshed", "Estimate Refreshed"

    withdrawal_request = models.ForeignKey(WithdrawalRequest, on_delete=models.PROTECT, related_name="decisions")
    decision_type = models.CharField(max_length=40, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="withdrawal_decisions", null=True, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    previous_status = models.CharField(max_length=30, blank=True)
    new_status = models.CharField(max_length=30, blank=True)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["decision_type"]),
            models.Index(fields=["decision_date"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Withdrawal decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def delete(self, *args, **kwargs):
        raise ValidationError("Withdrawal decisions cannot be deleted.")

    def __str__(self):
        return f"{self.withdrawal_request.request_reference} - {self.get_decision_type_display()}"


class WithdrawalExecution(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING_FINAL_REVIEW = "pending_final_review", "Pending Final Review"
        APPROVED_FOR_EXECUTION = "approved_for_execution", "Approved For Execution"
        EXECUTED = "executed", "Executed"
        PAYMENT_RECORDED = "payment_recorded", "Payment Recorded"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        REVERSED = "reversed", "Reversed"
        FAILED = "failed", "Failed"

    class ExecutionType(models.TextChoices):
        FULL_EXIT = "full_exit", "Full Exit"
        PARTIAL_WITHDRAWAL = "partial_withdrawal", "Partial Withdrawal"
        EMERGENCY_WITHDRAWAL = "emergency_withdrawal", "Emergency Withdrawal"
        CORRECTION = "correction", "Correction"

    class ValuationBasis(models.TextChoices):
        LATEST_CLOSED_MONTH = "latest_closed_month", "Latest Closed Month"
        SPECIFIC_CLOSED_MONTH = "specific_closed_month", "Specific Closed Month"
        GOVERNANCE_APPROVED_MANUAL = "governance_approved_manual", "Governance Approved Manual"

    execution_reference = models.CharField(max_length=80, unique=True)
    withdrawal_request = models.ForeignKey(WithdrawalRequest, on_delete=models.PROTECT, related_name="executions")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="withdrawal_executions")
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="withdrawal_executions")
    status = models.CharField(max_length=40, choices=Status.choices, default=Status.DRAFT)
    execution_type = models.CharField(max_length=40, choices=ExecutionType.choices)
    valuation_basis = models.CharField(max_length=40, choices=ValuationBasis.choices, default=ValuationBasis.LATEST_CLOSED_MONTH)
    valuation_date = models.DateField(null=True, blank=True)
    monthly_valuation = models.ForeignKey(
        MonthlyValuation,
        on_delete=models.PROTECT,
        related_name="withdrawal_executions",
        null=True,
        blank=True,
    )
    member_snapshot = models.ForeignKey(
        MemberMonthlySnapshot,
        on_delete=models.PROTECT,
        related_name="withdrawal_executions",
        null=True,
        blank=True,
    )
    unit_price = models.DecimalField(max_digits=18, decimal_places=6, default=Decimal("0.000000"))
    units_before = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    units_to_redeem = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    units_after = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    gross_redemption_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    fees_or_penalties = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    net_payout_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="withdrawal_executions")
    exchange_rate = models.DecimalField(max_digits=18, decimal_places=8, null=True, blank=True)
    base_currency_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    calculation_notes = models.TextField(blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="requested_withdrawal_executions", null=True, blank=True)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="prepared_withdrawal_executions", null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_withdrawal_executions", null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_withdrawal_executions", null=True, blank=True)
    executed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="executed_withdrawal_executions", null=True, blank=True)
    payment_recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="payment_recorded_withdrawal_executions", null=True, blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="completed_withdrawal_executions", null=True, blank=True)
    cancelled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="cancelled_withdrawal_executions", null=True, blank=True)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reversed_withdrawal_executions", null=True, blank=True)
    prepared_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    executed_at = models.DateTimeField(null=True, blank=True)
    payment_recorded_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    reversed_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True)
    reversal_reason = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey(
        "GovernanceDecision",
        on_delete=models.PROTECT,
        related_name="withdrawal_executions",
        null=True,
        blank=True,
    )
    linked_ledger_transaction = models.ForeignKey(
        LedgerTransaction,
        on_delete=models.PROTECT,
        related_name="withdrawal_executions",
        null=True,
        blank=True,
    )
    linked_reversal_transaction = models.ForeignKey(
        LedgerTransaction,
        on_delete=models.PROTECT,
        related_name="withdrawal_execution_reversals",
        null=True,
        blank=True,
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["withdrawal_request"],
                condition=~Q(status__in=["cancelled", "reversed", "failed"]),
                name="unique_active_execution_per_withdrawal_request",
            ),
        ]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["member", "status"]),
            models.Index(fields=["execution_reference"]),
            models.Index(fields=["valuation_basis"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def clean(self):
        if self.fund_id and self.withdrawal_request_id and self.fund_id != self.withdrawal_request.fund_id:
            raise ValidationError({"fund": "Execution fund must match the withdrawal request fund."})
        if self.member_id and self.withdrawal_request_id and self.member_id != self.withdrawal_request.member_id:
            raise ValidationError({"member": "Execution member must match the withdrawal request member."})
        if self.units_to_redeem < Decimal("0.000000"):
            raise ValidationError({"units_to_redeem": "Units to redeem cannot be negative."})
        if self.units_after < Decimal("0.000000"):
            raise ValidationError({"units_after": "Units after execution cannot be negative."})
        if self.fees_or_penalties < Decimal("0.00"):
            raise ValidationError({"fees_or_penalties": "Fees or penalties cannot be negative."})
        if self.fees_or_penalties > self.gross_redemption_amount:
            raise ValidationError({"fees_or_penalties": "Fees cannot exceed the gross redemption amount."})
        if self.monthly_valuation_id:
            if self.monthly_valuation.fund_id != self.fund_id:
                raise ValidationError({"monthly_valuation": "Valuation must belong to the execution fund."})
            if (
                self.monthly_valuation.close_status != MonthlyValuation.CloseStatus.CLOSED
                and self.valuation_basis != self.ValuationBasis.GOVERNANCE_APPROVED_MANUAL
            ):
                raise ValidationError({"monthly_valuation": "Withdrawal execution must use a closed monthly valuation."})
        if self.member_snapshot_id:
            if self.member_snapshot.member_id != self.member_id:
                raise ValidationError({"member_snapshot": "Snapshot must belong to the execution member."})
            if self.member_snapshot.fund_id != self.fund_id:
                raise ValidationError({"member_snapshot": "Snapshot must belong to the execution fund."})
            if self.monthly_valuation_id and self.member_snapshot.monthly_valuation_id != self.monthly_valuation_id:
                raise ValidationError({"member_snapshot": "Snapshot must belong to the selected valuation."})

    def save(self, *args, **kwargs):
        self.clean()
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_execution_update", False):
            original_status = self._loaded_values.get("status")
            changed_fields = {
                field
                for field, original_value in self._loaded_values.items()
                if getattr(self, field) != original_value
            }
            protected_statuses = {
                self.Status.EXECUTED,
                self.Status.PAYMENT_RECORDED,
                self.Status.COMPLETED,
                self.Status.REVERSED,
            }
            financial_fields = {
                "valuation_date",
                "monthly_valuation_id",
                "member_snapshot_id",
                "unit_price",
                "units_before",
                "units_to_redeem",
                "units_after",
                "gross_redemption_amount",
                "fees_or_penalties",
                "net_payout_amount",
                "currency_id",
                "exchange_rate",
                "base_currency_amount",
                "linked_ledger_transaction_id",
                "linked_reversal_transaction_id",
            }
            if original_status in protected_statuses and changed_fields & financial_fields:
                raise ValidationError("Executed withdrawal executions are immutable; use reversal corrections.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_execution_update"):
            delattr(self, "_allow_execution_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.execution_reference} - {self.get_status_display()}"


class WithdrawalPaymentEvidence(models.Model):
    class EvidenceType(models.TextChoices):
        BANK_TRANSFER_RECEIPT = "bank_transfer_receipt", "Bank Transfer Receipt"
        BANK_STATEMENT_LINE = "bank_statement_line", "Bank Statement Line"
        SIGNED_MEMBER_CONFIRMATION = "signed_member_confirmation", "Signed Member Confirmation"
        INTERNAL_PAYMENT_NOTE = "internal_payment_note", "Internal Payment Note"
        OTHER = "other", "Other"

    class VerificationStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    execution = models.ForeignKey(WithdrawalExecution, on_delete=models.PROTECT, related_name="payment_evidence")
    evidence_type = models.CharField(max_length=40, choices=EvidenceType.choices)
    file = models.FileField(upload_to="withdrawal_payment_evidence/", null=True, blank=True)
    file_hash = models.CharField(max_length=64, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="withdrawal_payment_evidence")
    payment_date = models.DateField()
    bank_reference = models.CharField(max_length=120, blank=True)
    payee_name = models.CharField(max_length=160, blank=True)
    payee_account_reference = models.CharField(max_length=80, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="uploaded_withdrawal_payment_evidence", null=True, blank=True)
    uploaded_at = models.DateTimeField(default=timezone.now)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="verified_withdrawal_payment_evidence", null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verification_status = models.CharField(max_length=20, choices=VerificationStatus.choices, default=VerificationStatus.PENDING)
    rejection_reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-uploaded_at"]
        indexes = [
            models.Index(fields=["execution", "verification_status"]),
            models.Index(fields=["evidence_type"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def clean(self):
        if self.amount < Decimal("0.00"):
            raise ValidationError({"amount": "Payment evidence amount cannot be negative."})
        if self.execution_id and self.currency_id and self.currency_id != self.execution.currency_id:
            raise ValidationError({"currency": "Payment evidence currency must match the execution currency."})

    def save(self, *args, **kwargs):
        self.clean()
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_evidence_update", False):
            original_status = self._loaded_values.get("verification_status")
            if original_status in {self.VerificationStatus.VERIFIED, self.VerificationStatus.REJECTED}:
                raise ValidationError("Verified or rejected payment evidence cannot be edited.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_evidence_update"):
            delattr(self, "_allow_evidence_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.execution.execution_reference} - {self.get_evidence_type_display()}"


class WithdrawalExecutionDecision(models.Model):
    class DecisionType(models.TextChoices):
        CREATED = "created", "Created"
        PREPARED = "prepared", "Prepared"
        REVIEWED = "reviewed", "Reviewed"
        APPROVED_FOR_EXECUTION = "approved_for_execution", "Approved For Execution"
        EXECUTED = "executed", "Executed"
        PAYMENT_EVIDENCE_UPLOADED = "payment_evidence_uploaded", "Payment Evidence Uploaded"
        PAYMENT_EVIDENCE_VERIFIED = "payment_evidence_verified", "Payment Evidence Verified"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        REVERSAL_REQUESTED = "reversal_requested", "Reversal Requested"
        REVERSED = "reversed", "Reversed"
        FAILED = "failed", "Failed"
        NOTE_ADDED = "note_added", "Note Added"

    execution = models.ForeignKey(WithdrawalExecution, on_delete=models.PROTECT, related_name="decisions")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="withdrawal_execution_decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=40, choices=DecisionType.choices)
    previous_status = models.CharField(max_length=40, blank=True)
    new_status = models.CharField(max_length=40, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey(
        "GovernanceDecision",
        on_delete=models.PROTECT,
        related_name="withdrawal_execution_decisions",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["decision_type"]),
            models.Index(fields=["decision_date"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Withdrawal execution decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def delete(self, *args, **kwargs):
        raise ValidationError("Withdrawal execution decisions cannot be deleted.")

    def __str__(self):
        return f"{self.execution.execution_reference} - {self.get_decision_type_display()}"


class DistributionPolicySetting(models.Model):
    class DistributionLabel(models.TextChoices):
        MEMBER_DISTRIBUTION = "member_distribution", "Member Distribution"
        PROFIT_ALLOCATION = "profit_allocation", "Profit Allocation"
        SURPLUS_DISTRIBUTION = "surplus_distribution", "Surplus Distribution"
        DIVIDEND = "dividend", "Dividend"
        OTHER = "other", "Other"

    class EntitlementBasis(models.TextChoices):
        UNITS_HELD = "units_held", "Units Held"
        MEMBER_VALUE = "member_value", "Member Value"
        EQUAL_PER_MEMBER = "equal_per_member", "Equal Per Member"
        FIXED_AMOUNT_PER_MEMBER = "fixed_amount_per_member", "Fixed Amount Per Member"
        MANUAL = "manual", "Manual"

    fund = models.OneToOneField(Fund, on_delete=models.PROTECT, related_name="distribution_policy")
    allow_distributions = models.BooleanField(default=False)
    distribution_label = models.CharField(max_length=40, choices=DistributionLabel.choices, default=DistributionLabel.MEMBER_DISTRIBUTION)
    require_founder_admin_approval = models.BooleanField(default=True)
    require_treasurer_review = models.BooleanField(default=True)
    require_governance_decision = models.BooleanField(default=True)
    require_closed_monthly_valuation = models.BooleanField(default=True)
    require_published_statements_before_distribution = models.BooleanField(default=False)
    require_backup_before_posting = models.BooleanField(default=True)
    require_payment_evidence_before_completion = models.BooleanField(default=True)
    allow_partial_member_payment = models.BooleanField(default=True)
    allow_distribution_from_unrealised_gains = models.BooleanField(default=False)
    allow_distribution_from_loan_interest = models.BooleanField(default=True)
    allow_distribution_from_investment_income = models.BooleanField(default=True)
    allow_distribution_from_general_surplus = models.BooleanField(default=True)
    allow_distribution_when_loan_arrears_critical = models.BooleanField(default=False)
    allow_distribution_when_investment_risk_critical = models.BooleanField(default=False)
    allow_distribution_if_member_has_overdue_contributions = models.BooleanField(default=False)
    allow_distribution_if_member_has_active_loan_arrears = models.BooleanField(default=False)
    entitlement_basis = models.CharField(max_length=40, choices=EntitlementBasis.choices, default=EntitlementBasis.UNITS_HELD)
    default_tax_note = models.TextField(blank=True)
    member_visible = models.BooleanField(default=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="updated_distribution_policies", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fund__name"]

    def __str__(self):
        return f"Distribution policy for {self.fund}"


class DistributionDeclaration(models.Model):
    class DistributionType(models.TextChoices):
        MEMBER_DISTRIBUTION = "member_distribution", "Member Distribution"
        PROFIT_ALLOCATION = "profit_allocation", "Profit Allocation"
        SURPLUS_DISTRIBUTION = "surplus_distribution", "Surplus Distribution"
        INVESTMENT_INCOME_DISTRIBUTION = "investment_income_distribution", "Investment Income Distribution"
        LOAN_INTEREST_DISTRIBUTION = "loan_interest_distribution", "Loan Interest Distribution"
        SPECIAL_DISTRIBUTION = "special_distribution", "Special Distribution"
        CORRECTION = "correction", "Correction"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        APPROVED = "approved", "Approved"
        ENTITLEMENT_CALCULATED = "entitlement_calculated", "Entitlement Calculated"
        POSTED = "posted", "Posted"
        PAYMENT_IN_PROGRESS = "payment_in_progress", "Payment In Progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        REVERSED = "reversed", "Reversed"

    class SourceBasis(models.TextChoices):
        CLOSED_MONTHLY_VALUATION = "closed_monthly_valuation", "Closed Monthly Valuation"
        INVESTMENT_INCOME = "investment_income", "Investment Income"
        LOAN_INTEREST_INCOME = "loan_interest_income", "Loan Interest Income"
        REALISED_GAIN = "realised_gain", "Realised Gain"
        GENERAL_SURPLUS = "general_surplus", "General Surplus"
        GOVERNANCE_MANUAL = "governance_manual", "Governance Manual"
        CORRECTION = "correction", "Correction"

    declaration_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="distribution_declarations")
    title = models.CharField(max_length=200)
    distribution_type = models.CharField(max_length=50, choices=DistributionType.choices, default=DistributionType.MEMBER_DISTRIBUTION)
    status = models.CharField(max_length=40, choices=Status.choices, default=Status.DRAFT)
    source_basis = models.CharField(max_length=40, choices=SourceBasis.choices, default=SourceBasis.CLOSED_MONTHLY_VALUATION)
    monthly_valuation = models.ForeignKey(MonthlyValuation, on_delete=models.PROTECT, related_name="distribution_declarations", null=True, blank=True)
    eligibility_date = models.DateField()
    declaration_date = models.DateField(default=timezone.localdate)
    total_distribution_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="distribution_declarations")
    entitlement_basis = models.CharField(max_length=40, choices=DistributionPolicySetting.EntitlementBasis.choices, default=DistributionPolicySetting.EntitlementBasis.UNITS_HELD)
    per_member_fixed_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    calculation_notes = models.TextField(blank=True)
    tax_note = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey("GovernanceDecision", on_delete=models.PROTECT, related_name="distribution_declarations", null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_distribution_declarations", null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_distribution_declarations", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="posted_distribution_declarations", null=True, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="completed_distribution_declarations", null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="cancelled_distribution_declarations", null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reversed_distribution_declarations", null=True, blank=True)
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversal_reason = models.TextField(blank=True)
    linked_ledger_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="distribution_declarations", null=True, blank=True)
    linked_reversal_ledger_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="distribution_declaration_reversals", null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_distribution_declarations", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["declaration_reference"]),
            models.Index(fields=["eligibility_date"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def clean(self):
        if self.total_distribution_amount < Decimal("0.00"):
            raise ValidationError({"total_distribution_amount": "Distribution amount cannot be negative."})
        if self.per_member_fixed_amount is not None and self.per_member_fixed_amount < Decimal("0.00"):
            raise ValidationError({"per_member_fixed_amount": "Fixed amount cannot be negative."})
        if self.monthly_valuation_id:
            if self.monthly_valuation.fund_id != self.fund_id:
                raise ValidationError({"monthly_valuation": "Monthly valuation must belong to the declaration fund."})
            if self.monthly_valuation.close_status != MonthlyValuation.CloseStatus.CLOSED:
                raise ValidationError({"monthly_valuation": "Distribution declarations must use a closed monthly valuation."})

    def save(self, *args, **kwargs):
        self.clean()
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_distribution_update", False):
            original_status = self._loaded_values.get("status")
            changed_fields = {
                field
                for field, original_value in self._loaded_values.items()
                if getattr(self, field) != original_value
            }
            protected_statuses = {
                self.Status.POSTED,
                self.Status.PAYMENT_IN_PROGRESS,
                self.Status.COMPLETED,
                self.Status.REVERSED,
            }
            financial_fields = {
                "source_basis",
                "monthly_valuation_id",
                "eligibility_date",
                "total_distribution_amount",
                "currency_id",
                "entitlement_basis",
                "per_member_fixed_amount",
                "linked_ledger_transaction_id",
                "linked_reversal_ledger_transaction_id",
            }
            if original_status in protected_statuses and changed_fields & financial_fields:
                raise ValidationError("Posted distribution declarations are immutable; use reversal corrections.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_distribution_update"):
            delattr(self, "_allow_distribution_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.declaration_reference} - {self.get_status_display()}"


class DistributionEntitlement(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        CALCULATED = "calculated", "Calculated"
        APPROVED = "approved", "Approved"
        POSTED = "posted", "Posted"
        PAYMENT_PENDING = "payment_pending", "Payment Pending"
        PARTIALLY_PAID = "partially_paid", "Partially Paid"
        PAID = "paid", "Paid"
        CANCELLED = "cancelled", "Cancelled"
        REVERSED = "reversed", "Reversed"

    class PaymentStatus(models.TextChoices):
        NOT_REQUIRED = "not_required", "Not Required"
        PENDING = "pending", "Pending"
        PARTIALLY_PAID = "partially_paid", "Partially Paid"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        REVERSED = "reversed", "Reversed"

    entitlement_reference = models.CharField(max_length=80, unique=True)
    distribution_declaration = models.ForeignKey(DistributionDeclaration, on_delete=models.PROTECT, related_name="entitlements")
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="distribution_entitlements")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="distribution_entitlements", null=True, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    eligibility_units = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal("0.000000"))
    eligibility_member_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    entitlement_percent = models.DecimalField(max_digits=10, decimal_places=6, default=Decimal("0.000000"))
    gross_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    adjustment_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    net_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="distribution_entitlements")
    tax_note = models.TextField(blank=True)
    calculation_basis = models.TextField(blank=True)
    payment_status = models.CharField(max_length=30, choices=PaymentStatus.choices, default=PaymentStatus.PENDING)
    paid_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    outstanding_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    linked_member_snapshot = models.ForeignKey(MemberMonthlySnapshot, on_delete=models.PROTECT, related_name="distribution_entitlements", null=True, blank=True)
    linked_payment_evidence = models.ForeignKey("DistributionPaymentEvidence", on_delete=models.PROTECT, related_name="linked_entitlements", null=True, blank=True)
    linked_ledger_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="distribution_entitlements", null=True, blank=True)
    linked_reversal_transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="distribution_entitlement_reversals", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["distribution_declaration", "member__membership_number"]
        constraints = [
            models.UniqueConstraint(fields=["distribution_declaration", "member"], name="unique_distribution_entitlement_member"),
        ]
        indexes = [
            models.Index(fields=["member", "status"]),
            models.Index(fields=["payment_status"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def clean(self):
        if self.gross_amount < Decimal("0.00") or self.net_amount < Decimal("0.00"):
            raise ValidationError("Distribution entitlement amounts cannot be negative.")
        if self.paid_amount < Decimal("0.00") or self.outstanding_amount < Decimal("0.00"):
            raise ValidationError("Distribution payment amounts cannot be negative.")
        if self.distribution_declaration_id and self.currency_id and self.currency_id != self.distribution_declaration.currency_id:
            raise ValidationError({"currency": "Entitlement currency must match the declaration currency."})

    def save(self, *args, **kwargs):
        self.clean()
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_entitlement_update", False):
            original_status = self._loaded_values.get("status")
            changed_fields = {
                field
                for field, original_value in self._loaded_values.items()
                if getattr(self, field) != original_value
            }
            if original_status in {self.Status.POSTED, self.Status.PAID, self.Status.REVERSED}:
                financial_fields = {
                    "eligibility_units",
                    "eligibility_member_value",
                    "entitlement_percent",
                    "gross_amount",
                    "adjustment_amount",
                    "net_amount",
                    "currency_id",
                    "linked_member_snapshot_id",
                    "linked_ledger_transaction_id",
                    "linked_reversal_transaction_id",
                }
                if changed_fields & financial_fields:
                    raise ValidationError("Posted distribution entitlements are immutable; use reversal corrections.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_entitlement_update"):
            delattr(self, "_allow_entitlement_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.entitlement_reference} - {self.member}"


class DistributionPaymentEvidence(models.Model):
    class EvidenceType(models.TextChoices):
        BANK_TRANSFER_RECEIPT = "bank_transfer_receipt", "Bank Transfer Receipt"
        BANK_STATEMENT_LINE = "bank_statement_line", "Bank Statement Line"
        SIGNED_MEMBER_CONFIRMATION = "signed_member_confirmation", "Signed Member Confirmation"
        INTERNAL_PAYMENT_NOTE = "internal_payment_note", "Internal Payment Note"
        BULK_PAYMENT_SUMMARY = "bulk_payment_summary", "Bulk Payment Summary"
        OTHER = "other", "Other"

    class VerificationStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    evidence_reference = models.CharField(max_length=80, unique=True)
    distribution_declaration = models.ForeignKey(DistributionDeclaration, on_delete=models.PROTECT, related_name="payment_evidence")
    entitlement = models.ForeignKey(DistributionEntitlement, on_delete=models.PROTECT, related_name="payment_evidence", null=True, blank=True)
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="distribution_payment_evidence", null=True, blank=True)
    evidence_type = models.CharField(max_length=40, choices=EvidenceType.choices)
    file = models.FileField(upload_to="distribution_payment_evidence/", null=True, blank=True)
    file_hash = models.CharField(max_length=64, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="distribution_payment_evidence")
    payment_date = models.DateField()
    bank_reference = models.CharField(max_length=120, blank=True)
    payee_name = models.CharField(max_length=160, blank=True)
    payee_account_reference = models.CharField(max_length=80, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="uploaded_distribution_payment_evidence", null=True, blank=True)
    uploaded_at = models.DateTimeField(default=timezone.now)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="verified_distribution_payment_evidence", null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verification_status = models.CharField(max_length=20, choices=VerificationStatus.choices, default=VerificationStatus.PENDING)
    rejection_reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-uploaded_at"]
        indexes = [
            models.Index(fields=["distribution_declaration", "verification_status"]),
            models.Index(fields=["entitlement", "verification_status"]),
            models.Index(fields=["evidence_reference"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def clean(self):
        if self.amount < Decimal("0.00"):
            raise ValidationError({"amount": "Payment evidence amount cannot be negative."})
        if self.distribution_declaration_id and self.currency_id and self.currency_id != self.distribution_declaration.currency_id:
            raise ValidationError({"currency": "Evidence currency must match the declaration currency."})
        if self.entitlement_id and self.distribution_declaration_id and self.entitlement.distribution_declaration_id != self.distribution_declaration_id:
            raise ValidationError({"entitlement": "Evidence entitlement must belong to the same declaration."})

    def save(self, *args, **kwargs):
        self.clean()
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_evidence_update", False):
            original_status = self._loaded_values.get("verification_status")
            if original_status in {self.VerificationStatus.VERIFIED, self.VerificationStatus.REJECTED}:
                raise ValidationError("Verified or rejected distribution payment evidence cannot be edited.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_evidence_update"):
            delattr(self, "_allow_evidence_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.evidence_reference} - {self.get_verification_status_display()}"


class DistributionDecision(models.Model):
    class DecisionType(models.TextChoices):
        CREATED = "created", "Created"
        SUBMITTED = "submitted", "Submitted"
        REVIEWED = "reviewed", "Reviewed"
        APPROVED = "approved", "Approved"
        ENTITLEMENT_CALCULATED = "entitlement_calculated", "Entitlement Calculated"
        ENTITLEMENT_ADJUSTED = "entitlement_adjusted", "Entitlement Adjusted"
        POSTED = "posted", "Posted"
        PAYMENT_EVIDENCE_UPLOADED = "payment_evidence_uploaded", "Payment Evidence Uploaded"
        PAYMENT_EVIDENCE_VERIFIED = "payment_evidence_verified", "Payment Evidence Verified"
        PAYMENT_EVIDENCE_REJECTED = "payment_evidence_rejected", "Payment Evidence Rejected"
        PAYMENT_MARKED_PAID = "payment_marked_paid", "Payment Marked Paid"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        REVERSAL_REQUESTED = "reversal_requested", "Reversal Requested"
        REVERSED = "reversed", "Reversed"
        NOTE_ADDED = "note_added", "Note Added"

    distribution_declaration = models.ForeignKey(DistributionDeclaration, on_delete=models.PROTECT, related_name="decisions")
    entitlement = models.ForeignKey(DistributionEntitlement, on_delete=models.PROTECT, related_name="decisions", null=True, blank=True)
    payment_evidence = models.ForeignKey(DistributionPaymentEvidence, on_delete=models.PROTECT, related_name="decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=40, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="distribution_decisions", null=True, blank=True)
    previous_status = models.CharField(max_length=40, blank=True)
    new_status = models.CharField(max_length=40, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey("GovernanceDecision", on_delete=models.PROTECT, related_name="distribution_decisions", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["decision_type"]),
            models.Index(fields=["decision_date"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Distribution decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def delete(self, *args, **kwargs):
        raise ValidationError("Distribution decisions cannot be deleted.")

    def __str__(self):
        return f"{self.distribution_declaration.declaration_reference} - {self.get_decision_type_display()}"


class GovernanceDocument(models.Model):
    class DocumentType(models.TextChoices):
        CONSTITUTION = "constitution", "Constitution"
        WITHDRAWAL_POLICY = "withdrawal_policy", "Withdrawal Policy"
        MEMBER_AGREEMENT = "member_agreement", "Member Agreement"
        CONTRIBUTION_POLICY = "contribution_policy", "Contribution Policy"
        BANK_RECONCILIATION_POLICY = "bank_reconciliation_policy", "Bank Reconciliation Policy"
        MONTHLY_CLOSE_POLICY = "monthly_close_policy", "Monthly Close Policy"
        STATEMENT_POLICY = "statement_policy", "Statement Policy"
        CODE_OF_CONDUCT = "code_of_conduct", "Code Of Conduct"
        MEETING_MINUTES = "meeting_minutes", "Meeting Minutes"
        RESOLUTION = "resolution", "Resolution"
        RISK_POLICY = "risk_policy", "Risk Policy"
        PRIVACY_POLICY = "privacy_policy", "Privacy Policy"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        UNDER_REVIEW = "under_review", "Under Review"
        APPROVED = "approved", "Approved"
        CURRENT = "current", "Current"
        SUPERSEDED = "superseded", "Superseded"
        ARCHIVED = "archived", "Archived"

    class Visibility(models.TextChoices):
        ADMINS_ONLY = "admins_only", "Admins Only"
        FOUNDERS_ONLY = "founders_only", "Founders Only"
        ALL_MEMBERS = "all_members", "All Members"
        AUDITORS_ONLY = "auditors_only", "Auditors Only"

    title = models.CharField(max_length=200)
    document_type = models.CharField(max_length=40, choices=DocumentType.choices)
    version = models.CharField(max_length=40)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    file = models.FileField(upload_to="governance_documents/")
    file_hash = models.CharField(max_length=64, blank=True)
    summary = models.TextField(blank=True)
    effective_date = models.DateField(null=True, blank=True)
    approved_date = models.DateField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="approved_governance_documents", null=True, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="uploaded_governance_documents")
    supersedes = models.ForeignKey("self", on_delete=models.PROTECT, related_name="superseded_by_documents", null=True, blank=True)
    is_current = models.BooleanField(default=False)
    visibility = models.CharField(max_length=30, choices=Visibility.choices, default=Visibility.ADMINS_ONLY)
    requires_acknowledgement = models.BooleanField(default=False)
    acknowledgement_due_days = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["document_type", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["document_type"],
                condition=Q(is_current=True) & ~Q(document_type__in=["meeting_minutes", "resolution"]),
                name="unique_current_governance_document_type",
            ),
        ]
        indexes = [
            models.Index(fields=["document_type", "status"]),
            models.Index(fields=["visibility"]),
            models.Index(fields=["is_current"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def clean(self):
        if self.is_current and self.status != self.Status.CURRENT:
            raise ValidationError({"is_current": "Current documents must use the current status."})
        if self.supersedes_id and self.supersedes_id == self.pk:
            raise ValidationError({"supersedes": "A document cannot supersede itself."})

    def save(self, *args, **kwargs):
        self.clean()
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_governance_update", False):
            original_status = self._loaded_values.get("status")
            if original_status in {self.Status.APPROVED, self.Status.CURRENT, self.Status.SUPERSEDED, self.Status.ARCHIVED}:
                changed_fields = {
                    field
                    for field, original_value in self._loaded_values.items()
                    if getattr(self, field) != original_value
                }
                if changed_fields:
                    raise ValidationError("Published/current governance documents cannot be silently overwritten.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_governance_update"):
            delattr(self, "_allow_governance_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def delete(self, *args, **kwargs):
        if self.status in {self.Status.APPROVED, self.Status.CURRENT, self.Status.SUPERSEDED, self.Status.ARCHIVED}:
            raise ValidationError("Published/current governance documents cannot be deleted.")
        return super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.title} v{self.version}"


class DocumentAcknowledgement(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACKNOWLEDGED = "acknowledged", "Acknowledged"
        OVERDUE = "overdue", "Overdue"
        WAIVED = "waived", "Waived"

    document = models.ForeignKey(GovernanceDocument, on_delete=models.PROTECT, related_name="acknowledgements")
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="document_acknowledgements")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    acknowledgement_text = models.TextField(blank=True)
    ip_address = models.CharField(max_length=64, null=True, blank=True)
    user_agent = models.TextField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    waived_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="waived_document_acknowledgements", null=True, blank=True)
    waived_at = models.DateTimeField(null=True, blank=True)
    waiver_reason = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["due_date", "member__membership_number"]
        constraints = [
            models.UniqueConstraint(fields=["document", "member"], name="unique_document_acknowledgement_member"),
        ]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["due_date"]),
            models.Index(fields=["member", "status"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_governance_update", False):
            original_status = self._loaded_values.get("status")
            if original_status in {self.Status.ACKNOWLEDGED, self.Status.WAIVED}:
                changed_fields = {
                    field
                    for field, original_value in self._loaded_values.items()
                    if getattr(self, field) != original_value
                }
                if changed_fields:
                    raise ValidationError("Completed document acknowledgements cannot be silently edited.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_governance_update"):
            delattr(self, "_allow_governance_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.document} - {self.member} - {self.get_status_display()}"


class GovernanceDecision(models.Model):
    class DecisionType(models.TextChoices):
        CONSTITUTION_UPDATE = "constitution_update", "Constitution Update"
        POLICY_APPROVAL = "policy_approval", "Policy Approval"
        WITHDRAWAL_DECISION = "withdrawal_decision", "Withdrawal Decision"
        MEMBER_ADMISSION = "member_admission", "Member Admission"
        MEMBER_EXIT = "member_exit", "Member Exit"
        FINANCIAL_DECISION = "financial_decision", "Financial Decision"
        RECONCILIATION_OVERRIDE = "reconciliation_override", "Reconciliation Override"
        MONTH_CLOSE_OVERRIDE = "month_close_override", "Month Close Override"
        STATEMENT_VOIDING = "statement_voiding", "Statement Voiding"
        ROLE_CHANGE = "role_change", "Role Change"
        DISPUTE_RESOLUTION = "dispute_resolution", "Dispute Resolution"
        GENERAL_RESOLUTION = "general_resolution", "General Resolution"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PROPOSED = "proposed", "Proposed"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        IMPLEMENTED = "implemented", "Implemented"
        SUPERSEDED = "superseded", "Superseded"
        CANCELLED = "cancelled", "Cancelled"

    class VotingMethod(models.TextChoices):
        UNANIMOUS = "unanimous", "Unanimous"
        SIMPLE_MAJORITY = "simple_majority", "Simple Majority"
        FOUNDER_ADMIN = "founder_admin", "Founder Admin"
        COMMITTEE = "committee", "Committee"
        NO_VOTE_REQUIRED = "no_vote_required", "No Vote Required"
        OTHER = "other", "Other"

    title = models.CharField(max_length=200)
    decision_type = models.CharField(max_length=40, choices=DecisionType.choices)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    description = models.TextField()
    rationale = models.TextField(blank=True)
    proposed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="proposed_governance_decisions")
    proposed_at = models.DateTimeField(default=timezone.now)
    decision_date = models.DateField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="approved_governance_decisions", null=True, blank=True)
    voting_method = models.CharField(max_length=30, choices=VotingMethod.choices, default=VotingMethod.NO_VOTE_REQUIRED)
    votes_for = models.PositiveIntegerField(null=True, blank=True)
    votes_against = models.PositiveIntegerField(null=True, blank=True)
    abstentions = models.PositiveIntegerField(null=True, blank=True)
    meeting_reference = models.CharField(max_length=160, null=True, blank=True)
    linked_document = models.ForeignKey(GovernanceDocument, on_delete=models.PROTECT, related_name="linked_governance_decisions", null=True, blank=True)
    linked_withdrawal_request = models.ForeignKey(WithdrawalRequest, on_delete=models.PROTECT, related_name="governance_decisions", null=True, blank=True)
    linked_reconciliation = models.ForeignKey(Reconciliation, on_delete=models.PROTECT, related_name="governance_decisions", null=True, blank=True)
    linked_monthly_valuation = models.ForeignKey(MonthlyValuation, on_delete=models.PROTECT, related_name="governance_decisions", null=True, blank=True)
    linked_statement = models.ForeignKey(MemberMonthlyStatement, on_delete=models.PROTECT, related_name="governance_decisions", null=True, blank=True)
    implementation_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-proposed_at", "-created_at"]
        indexes = [
            models.Index(fields=["decision_type", "status"]),
            models.Index(fields=["status"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_governance_update", False):
            original_status = self._loaded_values.get("status")
            if original_status in {self.Status.APPROVED, self.Status.REJECTED, self.Status.IMPLEMENTED, self.Status.SUPERSEDED, self.Status.CANCELLED}:
                changed_fields = {
                    field
                    for field, original_value in self._loaded_values.items()
                    if getattr(self, field) != original_value
                }
                if changed_fields:
                    raise ValidationError("Approved governance decisions cannot be silently edited.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_governance_update"):
            delattr(self, "_allow_governance_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.title} - {self.get_status_display()}"


class MeetingRecord(models.Model):
    class MeetingType(models.TextChoices):
        FOUNDERS_MEETING = "founders_meeting", "Founders Meeting"
        MEMBER_MEETING = "member_meeting", "Member Meeting"
        COMMITTEE_MEETING = "committee_meeting", "Committee Meeting"
        ANNUAL_GENERAL_MEETING = "annual_general_meeting", "Annual General Meeting"
        EMERGENCY_MEETING = "emergency_meeting", "Emergency Meeting"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        ARCHIVED = "archived", "Archived"

    title = models.CharField(max_length=200)
    meeting_type = models.CharField(max_length=40, choices=MeetingType.choices)
    meeting_date = models.DateField()
    location_or_platform = models.CharField(max_length=200, blank=True)
    attendees = models.ManyToManyField("accounts.MemberProfile", blank=True, related_name="governance_meetings")
    apologies = models.TextField(blank=True)
    agenda = models.TextField(blank=True)
    minutes = models.TextField(blank=True)
    decisions_summary = models.TextField(blank=True)
    chaired_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="chaired_meeting_records", null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorded_meeting_records", null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    linked_documents = models.ManyToManyField(GovernanceDocument, blank=True, related_name="meeting_records")
    linked_decisions = models.ManyToManyField(GovernanceDecision, blank=True, related_name="meeting_records")
    amendment_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-meeting_date", "-created_at"]
        indexes = [
            models.Index(fields=["meeting_type", "status"]),
            models.Index(fields=["meeting_date"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_governance_update", False):
            original_status = self._loaded_values.get("status")
            if original_status in {self.Status.APPROVED, self.Status.ARCHIVED}:
                changed_fields = {
                    field
                    for field, original_value in self._loaded_values.items()
                    if getattr(self, field) != original_value
                }
                if changed_fields:
                    raise ValidationError("Approved meeting records cannot be silently edited.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_governance_update"):
            delattr(self, "_allow_governance_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.title} - {self.meeting_date}"


class ScenarioTest(models.Model):
    class ScenarioType(models.TextChoices):
        MISSED_PAYMENT = "missed_payment", "Missed Payment"
        PARTIAL_PAYMENT = "partial_payment", "Partial Payment"
        MEMBER_EXIT = "member_exit", "Member Exit"
        EMERGENCY_WITHDRAWAL = "emergency_withdrawal", "Emergency Withdrawal"
        PAUSE_CONTRIBUTION = "pause_contribution", "Pause Contribution"
        EXTRA_CONTRIBUTION = "extra_contribution", "Extra Contribution"
        MEMBER_DEATH_OR_INCAPACITY = "member_death_or_incapacity", "Member Death Or Incapacity"
        ADMIT_NEW_MEMBER = "admit_new_member", "Admit New Member"
        FUND_LOSS = "fund_loss", "Fund Loss"
        FUND_PROFIT = "fund_profit", "Fund Profit"
        BANK_DIFFERENCE = "bank_difference", "Bank Difference"
        STATEMENT_ERROR = "statement_error", "Statement Error"
        MONTH_REOPEN = "month_reopen", "Month Reopen"
        DISPUTE = "dispute", "Dispute"
        OTHER = "other", "Other"

    class RiskRating(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        UNDER_REVIEW = "under_review", "Under Review"
        RESOLVED = "resolved", "Resolved"
        ACCEPTED_RISK = "accepted_risk", "Accepted Risk"
        REJECTED = "rejected", "Rejected"

    title = models.CharField(max_length=200, unique=True)
    scenario_type = models.CharField(max_length=40, choices=ScenarioType.choices)
    description = models.TextField()
    expected_rule_outcome = models.TextField(blank=True)
    actual_decision = models.TextField(blank=True)
    gaps_found = models.TextField(blank=True)
    risk_rating = models.CharField(max_length=20, choices=RiskRating.choices, default=RiskRating.LOW)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    constitution_update_required = models.BooleanField(default=False)
    policy_update_required = models.BooleanField(default=False)
    linked_document = models.ForeignKey(GovernanceDocument, on_delete=models.PROTECT, related_name="scenario_tests", null=True, blank=True)
    linked_decision = models.ForeignKey(GovernanceDecision, on_delete=models.PROTECT, related_name="scenario_tests", null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_scenario_tests", null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reviewed_scenario_tests", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["risk_rating", "title"]
        indexes = [
            models.Index(fields=["scenario_type", "status"]),
            models.Index(fields=["risk_rating", "status"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_governance_update", False):
            original_status = self._loaded_values.get("status")
            if original_status in {self.Status.RESOLVED, self.Status.ACCEPTED_RISK, self.Status.REJECTED}:
                changed_fields = {
                    field
                    for field, original_value in self._loaded_values.items()
                    if getattr(self, field) != original_value
                }
                if changed_fields:
                    raise ValidationError("Resolved scenario tests cannot be silently edited.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_governance_update"):
            delattr(self, "_allow_governance_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def delete(self, *args, **kwargs):
        if self.status in {self.Status.RESOLVED, self.Status.ACCEPTED_RISK, self.Status.REJECTED}:
            raise ValidationError("Resolved scenario tests cannot be deleted.")
        return super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.title} - {self.get_status_display()}"


class MemberInvitation(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENT = "sent", "Sent"
        ACCEPTED = "accepted", "Accepted"
        EXPIRED = "expired", "Expired"
        CANCELLED = "cancelled", "Cancelled"

    email = models.EmailField()
    full_name = models.CharField(max_length=160)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="member_invitations_sent")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="member_invitations")
    invitation_token = models.CharField(max_length=96, unique=True, default=generate_invitation_token)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    intended_role = models.CharField(max_length=80, choices=INVITABLE_ROLE_CHOICES, default="Founder Member")
    message = models.TextField(blank=True)
    expires_at = models.DateTimeField()
    sent_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cancelled_member_invitations", null=True, blank=True)
    cancellation_reason = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["email"]),
            models.Index(fields=["expires_at"]),
        ]

    def save(self, *args, **kwargs):
        if not self.expires_at:
            self.expires_at = timezone.now() + timedelta(days=14)
        self.email = self.email.lower()
        super().save(*args, **kwargs)

    @property
    def is_usable(self):
        return self.status == self.Status.SENT and self.expires_at >= timezone.now()

    def __str__(self):
        return f"{self.full_name} <{self.email}> - {self.get_status_display()}"


class MembershipApplication(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        INFO_REQUESTED = "info_requested", "Info Requested"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"
        CONVERTED_TO_MEMBER = "converted_to_member", "Converted To Member"

    invitation = models.OneToOneField(MemberInvitation, on_delete=models.PROTECT, related_name="application", null=True, blank=True)
    applicant_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="membership_applications", null=True, blank=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="membership_applications")
    full_name = models.CharField(max_length=160)
    email = models.EmailField()
    phone = models.CharField(max_length=40, blank=True)
    address = models.TextField(blank=True)
    employer = models.CharField(max_length=160, blank=True)
    occupation_or_designation = models.CharField(max_length=160, blank=True)
    professional_background = models.TextField(blank=True)
    source_of_funds = models.TextField(blank=True)
    reason_for_joining = models.TextField(blank=True)
    referred_by = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="referred_membership_applications", null=True, blank=True)
    next_of_kin_name = models.CharField(max_length=160, blank=True)
    next_of_kin_relationship = models.CharField(max_length=80, blank=True)
    next_of_kin_contact = models.CharField(max_length=120, blank=True)
    nominated_beneficiary_name = models.CharField(max_length=160, blank=True)
    nominated_beneficiary_relationship = models.CharField(max_length=80, blank=True)
    nominated_beneficiary_contact = models.CharField(max_length=120, blank=True)
    requested_shares = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    intended_monthly_contribution = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reviewed_membership_applications", null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="approved_membership_applications", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="rejected_membership_applications", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    converted_member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="converted_membership_applications", null=True, blank=True)
    admin_notes = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["email"]),
            models.Index(fields=["fund", "status"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        self.email = self.email.lower()
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_application_status_update", False):
            original_status = self._loaded_values.get("status")
            if original_status != self.status:
                raise ValidationError("Membership application status changes must use onboarding services.")
        super().save(*args, **kwargs)
        if hasattr(self, "_allow_application_status_update"):
            delattr(self, "_allow_application_status_update")
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def __str__(self):
        return f"{self.full_name} - {self.get_status_display()}"


class ApplicationDecision(models.Model):
    class DecisionType(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        INFO_REQUESTED = "info_requested", "Info Requested"
        REVIEWED = "reviewed", "Reviewed"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"
        CONVERTED_TO_MEMBER = "converted_to_member", "Converted To Member"
        NOTE_ADDED = "note_added", "Note Added"

    application = models.ForeignKey(MembershipApplication, on_delete=models.PROTECT, related_name="decisions")
    decision_type = models.CharField(max_length=30, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="application_decisions")
    decision_date = models.DateTimeField(default=timezone.now)
    previous_status = models.CharField(max_length=30, choices=MembershipApplication.Status.choices)
    new_status = models.CharField(max_length=30, choices=MembershipApplication.Status.choices)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decision_date", "-created_at"]
        indexes = [
            models.Index(fields=["decision_type"]),
            models.Index(fields=["decision_date"]),
            models.Index(fields=["application", "decision_date"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Application decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {
            field.attname: getattr(self, field.attname)
            for field in self._meta.concrete_fields
        }

    def delete(self, *args, **kwargs):
        raise ValidationError("Application decisions cannot be deleted.")

    def __str__(self):
        return f"{self.application} - {self.get_decision_type_display()}"


class OnboardingChecklist(models.Model):
    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        IN_PROGRESS = "in_progress", "In Progress"
        BLOCKED = "blocked", "Blocked"
        COMPLETE = "complete", "Complete"

    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="onboarding_checklists")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="onboarding_checklists")
    application = models.OneToOneField(MembershipApplication, on_delete=models.PROTECT, related_name="onboarding_checklist", null=True, blank=True)
    invitation = models.ForeignKey(MemberInvitation, on_delete=models.PROTECT, related_name="onboarding_checklists", null=True, blank=True)
    user_account_created = models.BooleanField(default=False)
    profile_completed = models.BooleanField(default=False)
    source_of_funds_provided = models.BooleanField(default=False)
    member_account_created = models.BooleanField(default=False)
    required_documents_assigned = models.BooleanField(default=False)
    required_documents_acknowledged = models.BooleanField(default=False)
    initial_contribution_schedule_created = models.BooleanField(default=False)
    admin_review_completed = models.BooleanField(default=False)
    onboarding_status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOT_STARTED)
    blockers = models.TextField(blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="completed_onboarding_checklists", null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["onboarding_status", "member__user__email"]
        constraints = [
            models.UniqueConstraint(fields=["member", "fund"], name="unique_onboarding_checklist_member_fund"),
        ]
        indexes = [
            models.Index(fields=["onboarding_status"]),
            models.Index(fields=["fund", "onboarding_status"]),
        ]

    def __str__(self):
        return f"{self.member} - {self.get_onboarding_status_display()}"


class MembershipPolicySetting(models.Model):
    fund = models.OneToOneField(Fund, on_delete=models.PROTECT, related_name="membership_policy")
    invitation_expiry_days = models.PositiveIntegerField(default=14)
    require_founder_admin_invite_approval = models.BooleanField(default=True)
    require_source_of_funds = models.BooleanField(default=True)
    require_member_agreement_acknowledgement = models.BooleanField(default=True)
    require_constitution_acknowledgement = models.BooleanField(default=True)
    require_withdrawal_policy_acknowledgement = models.BooleanField(default=True)
    allow_secretary_to_create_draft_invites = models.BooleanField(default=True)
    allow_treasurer_to_view_applications = models.BooleanField(default=True)
    maximum_requested_shares = models.DecimalField(max_digits=12, decimal_places=6, default=Decimal("1.000000"))
    default_new_member_role = models.CharField(max_length=80, choices=INVITABLE_ROLE_CHOICES, default="Founder Member")
    onboarding_terms_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fund__name"]

    def __str__(self):
        return f"Membership policy for {self.fund}"


class MonthCloseChecklist(models.Model):
    monthly_valuation = models.OneToOneField(MonthlyValuation, on_delete=models.PROTECT, related_name="checklist")
    contribution_schedules_generated = models.BooleanField(default=False)
    contribution_schedules_reviewed = models.BooleanField(default=False)
    no_pending_contribution_schedules = models.BooleanField(default=False)
    missed_contributions_reviewed = models.BooleanField(default=False)
    bank_imports_reviewed = models.BooleanField(default=False)
    reconciliation_exists = models.BooleanField(default=False)
    reconciliation_reconciled = models.BooleanField(default=False)
    no_unmatched_bank_lines = models.BooleanField(default=False)
    ledger_reviewed = models.BooleanField(default=False)
    audit_log_reviewed = models.BooleanField(default=False)
    member_snapshots_generated = models.BooleanField(default=False)
    investments_reviewed = models.BooleanField(default=True)
    active_investments_valued = models.BooleanField(default=True)
    investment_risk_review_completed = models.BooleanField(default=True)
    investment_open_critical_risks = models.PositiveIntegerField(default=0)
    investment_open_high_risks = models.PositiveIntegerField(default=0)
    investment_missing_valuations = models.PositiveIntegerField(default=0)
    investment_stale_valuations = models.PositiveIntegerField(default=0)
    investment_unexpired_exceptions = models.PositiveIntegerField(default=0)
    investment_accepted_risks = models.PositiveIntegerField(default=0)
    investment_no_blocking_critical_risks = models.BooleanField(default=True)
    loan_active_count = models.PositiveIntegerField(default=0)
    loan_approved_not_disbursed_count = models.PositiveIntegerField(default=0)
    loan_outstanding_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    loan_repayments_due_count = models.PositiveIntegerField(default=0)
    loan_repayments_due_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    loan_repayments_overdue_count = models.PositiveIntegerField(default=0)
    loan_unreconciled_activity_count = models.PositiveIntegerField(default=0)
    loan_active_arrears_count = models.PositiveIntegerField(default=0)
    loan_high_critical_arrears_count = models.PositiveIntegerField(default=0)
    loan_overdue_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    loan_pending_restructure_count = models.PositiveIntegerField(default=0)
    loan_pending_writeoff_count = models.PositiveIntegerField(default=0)
    loan_guarantor_exposure_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    loan_no_blocking_critical_arrears = models.BooleanField(default=True)
    distribution_draft_or_approved_not_posted_count = models.PositiveIntegerField(default=0)
    distribution_posted_not_completed_count = models.PositiveIntegerField(default=0)
    distribution_pending_payment_evidence_count = models.PositiveIntegerField(default=0)
    distribution_period_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    distribution_reversed_count = models.PositiveIntegerField(default=0)
    distribution_policy_warning_count = models.PositiveIntegerField(default=0)
    distribution_no_blocking_policy_warnings = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["monthly_valuation__year", "monthly_valuation__month"]

    @property
    def is_clean(self):
        return all(
            [
                self.contribution_schedules_generated,
                self.contribution_schedules_reviewed,
                self.no_pending_contribution_schedules,
                self.missed_contributions_reviewed,
                self.bank_imports_reviewed,
                self.reconciliation_exists,
                self.reconciliation_reconciled,
                self.no_unmatched_bank_lines,
                self.ledger_reviewed,
                self.audit_log_reviewed,
                self.member_snapshots_generated,
                self.investments_reviewed,
                self.active_investments_valued,
                self.investment_risk_review_completed,
                self.investment_no_blocking_critical_risks,
                self.loan_no_blocking_critical_arrears,
            ]
        )

    def __str__(self):
        return f"Checklist for {self.monthly_valuation}"


class BackupRecord(models.Model):
    class BackupType(models.TextChoices):
        DATABASE = "database", "Database"
        MEDIA = "media", "Media"
        FULL = "full", "Full"
        CONFIG = "config", "Config"
        EXPORT = "export", "Export"

    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        VERIFIED = "verified", "Verified"
        RESTORED_TESTED = "restored_tested", "Restore Tested"
        ARCHIVED = "archived", "Archived"

    backup_reference = models.CharField(max_length=80, unique=True)
    backup_type = models.CharField(max_length=20, choices=BackupType.choices)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.REQUESTED)
    storage_location = models.CharField(max_length=500)
    filename = models.CharField(max_length=255)
    file_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    checksum_sha256 = models.CharField(max_length=64, null=True, blank=True)
    encrypted = models.BooleanField(default=False)
    encryption_method = models.CharField(max_length=120, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="backup_records_created", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="backup_records_verified", null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    restore_tested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="backup_records_restore_tested", null=True, blank=True)
    restore_tested_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    error_message = models.TextField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["backup_type", "status"]),
            models.Index(fields=["created_at"]),
            models.Index(fields=["backup_reference"]),
        ]

    def __str__(self):
        return f"{self.backup_reference} - {self.get_backup_type_display()} - {self.get_status_display()}"


class RestoreTestRecord(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        RUNNING = "running", "Running"
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    backup_record = models.ForeignKey(BackupRecord, on_delete=models.PROTECT, related_name="restore_tests")
    test_reference = models.CharField(max_length=80, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    test_environment = models.CharField(max_length=160, blank=True)
    tested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="restore_tests_performed", null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    objects_checked_summary = models.TextField(blank=True)
    row_counts_summary = models.JSONField(null=True, blank=True)
    notes = models.TextField(blank=True)
    error_message = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["test_reference"]),
        ]

    def __str__(self):
        return f"{self.test_reference} - {self.get_status_display()}"


class DataExportRecord(models.Model):
    class ExportType(models.TextChoices):
        FULL_FUND_DATA = "full_fund_data", "Full Fund Data"
        MEMBERS = "members", "Members"
        LEDGER = "ledger", "Ledger"
        CONTRIBUTIONS = "contributions", "Contributions"
        BANK_RECONCILIATION = "bank_reconciliation", "Bank Reconciliation"
        MONTHLY_CLOSE = "monthly_close", "Monthly Close"
        STATEMENTS = "statements", "Statements"
        WITHDRAWALS = "withdrawals", "Withdrawals"
        GOVERNANCE = "governance", "Governance"
        ONBOARDING = "onboarding", "Onboarding"
        AUDIT_LOGS = "audit_logs", "Audit Logs"
        SECURITY_LOGS = "security_logs", "Security Logs"

    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    export_reference = models.CharField(max_length=80, unique=True)
    export_type = models.CharField(max_length=40, choices=ExportType.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)
    file = models.CharField(max_length=500, blank=True)
    filename = models.CharField(max_length=255)
    file_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    checksum_sha256 = models.CharField(max_length=64, null=True, blank=True)
    exported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="data_exports")
    exported_at = models.DateTimeField(null=True, blank=True)
    filters = models.JSONField(null=True, blank=True)
    notes = models.TextField(blank=True)
    error_message = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["export_type", "status"]),
            models.Index(fields=["export_reference"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return f"{self.export_reference} - {self.get_export_type_display()}"


class ExportPolicySetting(models.Model):
    fund = models.OneToOneField(Fund, on_delete=models.PROTECT, related_name="export_policy")
    allow_member_tax_summary = models.BooleanField(default=True)
    allow_member_export_download = models.BooleanField(default=True)
    allow_treasurer_finance_export_download = models.BooleanField(default=True)
    allow_auditor_export_download = models.BooleanField(default=True)
    include_sensitive_evidence_by_default = models.BooleanField(default=False)
    include_audit_logs_in_auditor_pack = models.BooleanField(default=True)
    include_security_logs_in_auditor_pack = models.BooleanField(default=True)
    export_disclaimer_text = models.TextField(
        default=(
            "This export pack contains internal source data for accounting, audit, and member-record support only. "
            "It is not tax advice, does not calculate tax liability, and must not be used as a regulatory filing."
        )
    )
    member_summary_disclaimer_text = models.TextField(
        default=(
            "This annual member summary is an information-only source-data summary. It does not tell you what tax "
            "you owe and should be reviewed with a qualified accountant or tax adviser where needed."
        )
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="export_policies_updated",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fund__name"]

    def __str__(self):
        return f"Export policy for {self.fund}"


class ReportingPeriod(models.Model):
    class PeriodType(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        QUARTERLY = "quarterly", "Quarterly"
        ANNUAL = "annual", "Annual"
        CUSTOM = "custom", "Custom"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PREPARED = "prepared", "Prepared"
        REVIEWED = "reviewed", "Reviewed"
        FINALISED = "finalised", "Finalised"
        ARCHIVED = "archived", "Archived"

    class ReportingBasis(models.TextChoices):
        CASH = "cash", "Cash"
        ACCRUAL = "accrual", "Accrual"
        MIXED = "mixed", "Mixed"
        ACCOUNTANT_REVIEW_REQUIRED = "accountant_review_required", "Accountant Review Required"

    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="reporting_periods")
    period_reference = models.CharField(max_length=80, unique=True)
    period_type = models.CharField(max_length=20, choices=PeriodType.choices, default=PeriodType.ANNUAL)
    title = models.CharField(max_length=200)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    reporting_basis = models.CharField(max_length=40, choices=ReportingBasis.choices, default=ReportingBasis.CASH)
    base_currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="reporting_periods")
    notes = models.TextField(blank=True)
    disclaimer_text = models.TextField(blank=True)
    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="reporting_periods_prepared",
        null=True,
        blank=True,
    )
    prepared_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="reporting_periods_reviewed",
        null=True,
        blank=True,
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    finalised_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="reporting_periods_finalised",
        null=True,
        blank=True,
    )
    finalised_at = models.DateTimeField(null=True, blank=True)
    finalisation_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_date", "-created_at"]
        constraints = [
            models.CheckConstraint(check=Q(start_date__lte=models.F("end_date")), name="reporting_period_start_before_end"),
        ]
        indexes = [
            models.Index(fields=["fund", "status"]),
            models.Index(fields=["start_date", "end_date"]),
            models.Index(fields=["period_reference"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def clean(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValidationError({"end_date": "End date must be on or after the start date."})

    def save(self, *args, **kwargs):
        self.clean()
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_reporting_update", False):
            original_status = self._loaded_values.get("status")
            if original_status in {self.Status.FINALISED, self.Status.ARCHIVED}:
                changed = [
                    field
                    for field, original_value in self._loaded_values.items()
                    if field not in {"updated_at"} and getattr(self, field, original_value) != original_value
                ]
                if changed:
                    raise ValidationError("Finalised reporting periods are immutable; create a new period or decision record.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}
        if hasattr(self, "_allow_reporting_update"):
            delattr(self, "_allow_reporting_update")

    def __str__(self):
        return f"{self.period_reference} - {self.title}"


class ExportPack(models.Model):
    class PackType(models.TextChoices):
        ACCOUNTANT_PACK = "accountant_pack", "Accountant Pack"
        AUDITOR_PACK = "auditor_pack", "Auditor Pack"
        MEMBER_PACK = "member_pack", "Member Pack"
        TAX_SUPPORTING_PACK = "tax_supporting_pack", "Tax Supporting Pack"
        YEAR_END_PACK = "year_end_pack", "Year-End Pack"
        CUSTOM_PACK = "custom_pack", "Custom Pack"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        GENERATING = "generating", "Generating"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        DOWNLOADED = "downloaded", "Downloaded"
        ARCHIVED = "archived", "Archived"

    reporting_period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="export_packs")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="export_packs")
    pack_reference = models.CharField(max_length=80, unique=True)
    pack_type = models.CharField(max_length=40, choices=PackType.choices)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    file = models.CharField(max_length=500, null=True, blank=True)
    filename = models.CharField(max_length=255, blank=True)
    file_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    checksum_sha256 = models.CharField(max_length=64, null=True, blank=True)
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="export_packs_generated",
        null=True,
        blank=True,
    )
    generated_at = models.DateTimeField(null=True, blank=True)
    downloaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="export_packs_downloaded",
        null=True,
        blank=True,
    )
    downloaded_at = models.DateTimeField(null=True, blank=True)
    includes_sensitive_evidence = models.BooleanField(default=False)
    included_sections = models.JSONField(null=True, blank=True)
    filters = models.JSONField(null=True, blank=True)
    manifest = models.JSONField(null=True, blank=True)
    disclaimer_text = models.TextField(blank=True)
    error_message = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["fund", "pack_type", "status"]),
            models.Index(fields=["reporting_period", "pack_type"]),
            models.Index(fields=["pack_reference"]),
            models.Index(fields=["created_at"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_export_pack_update", False):
            original_status = self._loaded_values.get("status")
            if original_status in {self.Status.COMPLETED, self.Status.DOWNLOADED, self.Status.ARCHIVED}:
                allowed = {"status", "downloaded_by_id", "downloaded_at", "updated_at"}
                changed = [
                    field
                    for field, original_value in self._loaded_values.items()
                    if field not in allowed and getattr(self, field, original_value) != original_value
                ]
                if changed:
                    raise ValidationError("Completed export packs are immutable; generate a new pack instead.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}
        if hasattr(self, "_allow_export_pack_update"):
            delattr(self, "_allow_export_pack_update")

    def __str__(self):
        return f"{self.pack_reference} - {self.get_pack_type_display()}"


class ExportPackItem(models.Model):
    class ItemType(models.TextChoices):
        CSV = "csv", "CSV"
        PDF = "pdf", "PDF"
        JSON = "json", "JSON"
        MANIFEST = "manifest", "Manifest"
        README = "readme", "Readme"
        EVIDENCE_INDEX = "evidence_index", "Evidence Index"
        OTHER = "other", "Other"

    class Section(models.TextChoices):
        MANIFEST = "manifest", "Manifest"
        DISCLAIMER = "disclaimer", "Disclaimer"
        MEMBERS = "members", "Members"
        CONTRIBUTIONS = "contributions", "Contributions"
        WITHDRAWALS = "withdrawals", "Withdrawals"
        DISTRIBUTIONS = "distributions", "Distributions"
        LOANS = "loans", "Loans"
        INVESTMENTS = "investments", "Investments"
        MONTHLY_CLOSE = "monthly_close", "Monthly Close"
        STATEMENTS = "statements", "Statements"
        BANK_RECONCILIATION = "bank_reconciliation", "Bank Reconciliation"
        LEDGER = "ledger", "Ledger"
        GOVERNANCE = "governance", "Governance"
        AUDIT_LOGS = "audit_logs", "Audit Logs"
        SECURITY = "security", "Security"
        EVIDENCE_INDEX = "evidence_index", "Evidence Index"
        OTHER = "other", "Other"

    export_pack = models.ForeignKey(ExportPack, on_delete=models.CASCADE, related_name="items")
    item_reference = models.CharField(max_length=80, unique=True)
    item_type = models.CharField(max_length=30, choices=ItemType.choices)
    section = models.CharField(max_length=40, choices=Section.choices)
    title = models.CharField(max_length=200)
    filename = models.CharField(max_length=255)
    row_count = models.PositiveIntegerField(null=True, blank=True)
    file_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    checksum_sha256 = models.CharField(max_length=64, null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["export_pack", "section", "filename"]
        indexes = [
            models.Index(fields=["export_pack", "section"]),
            models.Index(fields=["item_reference"]),
        ]

    def __str__(self):
        return f"{self.item_reference} - {self.title}"


class MemberAnnualSummary(models.Model):
    class DataQuality(models.TextChoices):
        COMPLETE = "complete", "Complete"
        WARNING = "warning", "Warning"
        INCOMPLETE = "incomplete", "Incomplete"

    reporting_period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="member_annual_summaries")
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.PROTECT, related_name="annual_summaries")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="annual_summaries", null=True, blank=True)
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="member_annual_summaries")
    opening_units = models.DecimalField(max_digits=18, decimal_places=6, default=Decimal("0.000000"))
    closing_units = models.DecimalField(max_digits=18, decimal_places=6, default=Decimal("0.000000"))
    opening_unit_price = models.DecimalField(max_digits=18, decimal_places=6, default=Decimal("1.000000"))
    closing_unit_price = models.DecimalField(max_digits=18, decimal_places=6, default=Decimal("1.000000"))
    opening_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    closing_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_contributions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_withdrawal_redemptions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_distributions_declared = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_distributions_paid = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_loan_disbursements = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_loan_repayments = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    outstanding_loan_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    estimated_gain_loss_info_only = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    statement_count = models.PositiveIntegerField(default=0)
    source_snapshot_count = models.PositiveIntegerField(default=0)
    source_transaction_count = models.PositiveIntegerField(default=0)
    disclaimer_text = models.TextField(blank=True)
    data_quality = models.CharField(max_length=20, choices=DataQuality.choices, default=DataQuality.COMPLETE)
    data_quality_notes = models.TextField(blank=True)
    member_visible = models.BooleanField(default=False)
    prepared_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="annual_summaries_published",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["reporting_period", "member__user__last_name", "member__user__email"]
        constraints = [
            models.UniqueConstraint(fields=["reporting_period", "member"], name="unique_member_annual_summary_per_period"),
        ]
        indexes = [
            models.Index(fields=["reporting_period", "member_visible"]),
            models.Index(fields=["member", "member_visible"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values") and not getattr(self, "_allow_summary_update", False):
            if self._loaded_values.get("member_visible"):
                allowed = {"member_visible", "published_at", "published_by_id", "updated_at"}
                changed = [
                    field
                    for field, original_value in self._loaded_values.items()
                    if field not in allowed and getattr(self, field, original_value) != original_value
                ]
                if changed:
                    raise ValidationError("Published member annual summaries are immutable; create a new summary export instead.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}
        if hasattr(self, "_allow_summary_update"):
            delattr(self, "_allow_summary_update")

    def __str__(self):
        return f"{self.reporting_period} - {self.member}"


class YearEndChecklist(models.Model):
    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"
        BLOCKED = "blocked", "Blocked"

    reporting_period = models.OneToOneField(ReportingPeriod, on_delete=models.PROTECT, related_name="year_end_checklist")
    checklist_reference = models.CharField(max_length=80, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOT_STARTED)
    contributions_reviewed = models.BooleanField(default=False)
    withdrawals_reviewed = models.BooleanField(default=False)
    distributions_reviewed = models.BooleanField(default=False)
    loans_reviewed = models.BooleanField(default=False)
    investments_reviewed = models.BooleanField(default=False)
    bank_reconciliations_reviewed = models.BooleanField(default=False)
    monthly_closes_completed = models.BooleanField(default=False)
    statements_published = models.BooleanField(default=False)
    governance_documents_current = models.BooleanField(default=False)
    audit_logs_exported = models.BooleanField(default=False)
    backups_verified = models.BooleanField(default=False)
    member_summaries_prepared = models.BooleanField(default=False)
    accountant_pack_generated = models.BooleanField(default=False)
    auditor_pack_generated = models.BooleanField(default=False)
    open_issues_summary = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="year_end_checklists_completed",
        null=True,
        blank=True,
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-reporting_period__end_date"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["checklist_reference"]),
        ]

    def __str__(self):
        return f"{self.checklist_reference} - {self.reporting_period.title}"


class ExportPackDecision(models.Model):
    class DecisionType(models.TextChoices):
        PERIOD_CREATED = "period_created", "Period Created"
        PERIOD_PREPARED = "period_prepared", "Period Prepared"
        PERIOD_REVIEWED = "period_reviewed", "Period Reviewed"
        PERIOD_FINALISED = "period_finalised", "Period Finalised"
        CHECKLIST_REFRESHED = "checklist_refreshed", "Checklist Refreshed"
        CHECKLIST_COMPLETED = "checklist_completed", "Checklist Completed"
        SUMMARY_CREATED = "summary_created", "Summary Created"
        SUMMARY_PUBLISHED = "summary_published", "Summary Published"
        PACK_CREATED = "pack_created", "Pack Created"
        PACK_GENERATED = "pack_generated", "Pack Generated"
        PACK_DOWNLOAD = "pack_download", "Pack Download"
        PACK_FAILED = "pack_failed", "Pack Failed"
        PACK_ARCHIVED = "pack_archived", "Pack Archived"
        POLICY_UPDATED = "policy_updated", "Policy Updated"
        RECONCILIATION_CHECK = "reconciliation_check", "Reconciliation Check"
        OTHER = "other", "Other"

    export_pack = models.ForeignKey(ExportPack, on_delete=models.PROTECT, related_name="decisions", null=True, blank=True)
    reporting_period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="decisions", null=True, blank=True)
    member_summary = models.ForeignKey(MemberAnnualSummary, on_delete=models.PROTECT, related_name="decisions", null=True, blank=True)
    checklist = models.ForeignKey(YearEndChecklist, on_delete=models.PROTECT, related_name="decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=40, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="export_pack_decisions", null=True, blank=True)
    decision_notes = models.TextField(blank=True)
    before_state = models.JSONField(null=True, blank=True)
    after_state = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["decision_type", "created_at"]),
            models.Index(fields=["reporting_period", "decision_type"]),
            models.Index(fields=["export_pack", "decision_type"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Export pack decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Export pack decisions cannot be deleted.")

    def __str__(self):
        return f"{self.get_decision_type_display()} at {self.created_at:%Y-%m-%d %H:%M}"


INTEGRITY_OWNER_ROLE_CHOICES = [
    ("Founder Admin", "Founder Admin"),
    ("Treasurer", "Treasurer"),
    ("Secretary", "Secretary"),
    ("Auditor", "Auditor"),
    ("Loans Officer", "Loans Officer"),
    ("Investment Officer", "Investment Officer"),
    ("None", "None"),
]


class IntegrityCategory(models.TextChoices):
    LEDGER = "ledger", "Ledger"
    MEMBERS = "members", "Members"
    CONTRIBUTIONS = "contributions", "Contributions"
    BANK_RECONCILIATION = "bank_reconciliation", "Bank Reconciliation"
    MONTHLY_CLOSE = "monthly_close", "Monthly Close"
    STATEMENTS = "statements", "Statements"
    WITHDRAWALS = "withdrawals", "Withdrawals"
    WITHDRAWAL_EXECUTIONS = "withdrawal_executions", "Withdrawal Executions"
    GOVERNANCE = "governance", "Governance"
    ONBOARDING = "onboarding", "Onboarding"
    SECURITY = "security", "Security"
    BACKUPS_OPERATIONS = "backups_operations", "Backups And Operations"
    INVESTMENTS = "investments", "Investments"
    INVESTMENT_RISK = "investment_risk", "Investment Risk"
    PERFORMANCE = "performance", "Performance"
    NOTIFICATIONS = "notifications", "Notifications"
    LOANS = "loans", "Loans"
    LOAN_CONTROLS = "loan_controls", "Loan Controls"
    DISTRIBUTIONS = "distributions", "Distributions"
    REPORTING_EXPORTS = "reporting_exports", "Reporting And Exports"
    OTHER = "other", "Other"


class IntegritySeverity(models.TextChoices):
    INFO = "info", "Info"
    WARNING = "warning", "Warning"
    HIGH = "high", "High"
    CRITICAL = "critical", "Critical"


class RemediationSlaStatus(models.TextChoices):
    WITHIN_SLA = "within_sla", "Within SLA"
    DUE_SOON = "due_soon", "Due Soon"
    OVERDUE = "overdue", "Overdue"
    EXPIRED_EXCEPTION = "expired_exception", "Expired Exception"
    DEFERRED_OVERDUE = "deferred_overdue", "Deferred Overdue"


class IntegrityPolicySetting(models.Model):
    fund = models.OneToOneField(Fund, on_delete=models.PROTECT, related_name="integrity_policy", null=True, blank=True)
    integrity_checks_enabled = models.BooleanField(default=True)
    auto_run_daily_checks = models.BooleanField(default=False)
    block_month_close_on_critical_integrity_issue = models.BooleanField(default=True)
    block_statement_publication_on_critical_integrity_issue = models.BooleanField(default=True)
    block_distribution_posting_on_critical_integrity_issue = models.BooleanField(default=True)
    block_withdrawal_execution_on_critical_integrity_issue = models.BooleanField(default=True)
    block_investment_posting_on_critical_integrity_issue = models.BooleanField(default=False)
    block_loan_disbursement_on_critical_integrity_issue = models.BooleanField(default=True)
    require_founder_admin_to_accept_critical_issue = models.BooleanField(default=True)
    require_governance_decision_for_accepted_critical_issue = models.BooleanField(default=True)
    stale_check_warning_hours = models.PositiveIntegerField(default=24)
    stale_check_critical_hours = models.PositiveIntegerField(default=72)
    default_issue_owner_role = models.CharField(max_length=40, choices=INTEGRITY_OWNER_ROLE_CHOICES, default="Founder Admin")
    notify_on_critical_issue = models.BooleanField(default=True)
    notify_on_failed_integrity_run = models.BooleanField(default=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="integrity_policies_updated",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fund__name", "id"]

    def __str__(self):
        return f"Integrity policy - {self.fund or 'Global'}"


class IntegrityRun(models.Model):
    class RunType(models.TextChoices):
        FULL = "full", "Full"
        LEDGER = "ledger", "Ledger"
        MEMBERS = "members", "Members"
        CONTRIBUTIONS = "contributions", "Contributions"
        BANK_RECONCILIATION = "bank_reconciliation", "Bank Reconciliation"
        MONTHLY_CLOSE = "monthly_close", "Monthly Close"
        STATEMENTS = "statements", "Statements"
        WITHDRAWALS = "withdrawals", "Withdrawals"
        WITHDRAWAL_EXECUTIONS = "withdrawal_executions", "Withdrawal Executions"
        GOVERNANCE = "governance", "Governance"
        ONBOARDING = "onboarding", "Onboarding"
        SECURITY = "security", "Security"
        BACKUPS_OPERATIONS = "backups_operations", "Backups And Operations"
        INVESTMENTS = "investments", "Investments"
        INVESTMENT_RISK = "investment_risk", "Investment Risk"
        PERFORMANCE = "performance", "Performance"
        NOTIFICATIONS = "notifications", "Notifications"
        LOANS = "loans", "Loans"
        LOAN_CONTROLS = "loan_controls", "Loan Controls"
        DISTRIBUTIONS = "distributions", "Distributions"
        REPORTING_EXPORTS = "reporting_exports", "Reporting And Exports"
        CUSTOM = "custom", "Custom"

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        COMPLETED_WITH_WARNINGS = "completed_with_warnings", "Completed With Warnings"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    run_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="integrity_runs", null=True, blank=True)
    run_type = models.CharField(max_length=40, choices=RunType.choices, default=RunType.FULL)
    status = models.CharField(max_length=40, choices=Status.choices, default=Status.QUEUED)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="integrity_runs_started", null=True, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    total_checks = models.PositiveIntegerField(default=0)
    passed_checks = models.PositiveIntegerField(default=0)
    warning_checks = models.PositiveIntegerField(default=0)
    high_checks = models.PositiveIntegerField(default=0)
    critical_checks = models.PositiveIntegerField(default=0)
    failed_checks = models.PositiveIntegerField(default=0)
    open_issues_created = models.PositiveIntegerField(default=0)
    open_issues_updated = models.PositiveIntegerField(default=0)
    summary = models.TextField(blank=True)
    error_message = models.TextField(null=True, blank=True)
    parameters = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-started_at", "-created_at"]
        indexes = [
            models.Index(fields=["fund", "run_type", "status"]),
            models.Index(fields=["run_reference"]),
            models.Index(fields=["started_at"]),
        ]

    def __str__(self):
        return f"{self.run_reference} - {self.get_status_display()}"


class IntegrityCheckDefinition(models.Model):
    check_code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=40, choices=IntegrityCategory.choices, default=IntegrityCategory.OTHER)
    description = models.TextField(blank=True)
    default_severity = models.CharField(max_length=20, choices=IntegritySeverity.choices, default=IntegritySeverity.WARNING)
    enabled = models.BooleanField(default=True)
    owner_role = models.CharField(max_length=40, choices=INTEGRITY_OWNER_ROLE_CHOICES, default="Founder Admin")
    remediation_hint = models.TextField(blank=True)
    documentation_url = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "check_code"]
        indexes = [
            models.Index(fields=["category", "enabled"]),
            models.Index(fields=["default_severity"]),
        ]

    def __str__(self):
        return f"{self.check_code} - {self.name}"


class IntegrityIssue(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_REVIEW = "in_review", "In Review"
        RESOLVED = "resolved", "Resolved"
        ACCEPTED_RISK = "accepted_risk", "Accepted Risk"
        FALSE_POSITIVE = "false_positive", "False Positive"
        DEFERRED = "deferred", "Deferred"
        ARCHIVED = "archived", "Archived"

    issue_reference = models.CharField(max_length=80, unique=True)
    integrity_run = models.ForeignKey(IntegrityRun, on_delete=models.SET_NULL, related_name="issues", null=True, blank=True)
    check_definition = models.ForeignKey(IntegrityCheckDefinition, on_delete=models.SET_NULL, related_name="issues", null=True, blank=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="integrity_issues", null=True, blank=True)
    category = models.CharField(max_length=40, choices=IntegrityCategory.choices, default=IntegrityCategory.OTHER)
    severity = models.CharField(max_length=20, choices=IntegritySeverity.choices, default=IntegritySeverity.WARNING)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.OPEN)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    detected_at = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="integrity_issues_resolved", null=True, blank=True)
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="integrity_issues_accepted", null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    deferred_until = models.DateField(null=True, blank=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="integrity_issues_assigned", null=True, blank=True)
    assigned_role = models.CharField(max_length=40, choices=INTEGRITY_OWNER_ROLE_CHOICES, null=True, blank=True)
    remediation_sla_due_at = models.DateTimeField(null=True, blank=True)
    remediation_sla_status = models.CharField(max_length=30, choices=RemediationSlaStatus.choices, null=True, blank=True)
    remediation_owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="owned_integrity_remediation_issues", null=True, blank=True)
    remediation_plan_required = models.BooleanField(default=False)
    remediation_plan = models.ForeignKey("RemediationPlan", on_delete=models.SET_NULL, related_name="primary_integrity_issues", null=True, blank=True)
    related_object_type = models.CharField(max_length=120, null=True, blank=True)
    related_object_id = models.CharField(max_length=80, null=True, blank=True)
    related_reference = models.CharField(max_length=200, null=True, blank=True)
    evidence_summary = models.TextField(blank=True)
    suggested_resolution = models.TextField(blank=True)
    resolution_notes = models.TextField(blank=True)
    acceptance_reason = models.TextField(null=True, blank=True)
    linked_governance_decision = models.ForeignKey(GovernanceDecision, on_delete=models.SET_NULL, related_name="integrity_issues", null=True, blank=True)
    duplicate_key = models.CharField(max_length=255, null=True, blank=True, db_index=True)
    occurrence_count = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-detected_at", "-created_at"]
        indexes = [
            models.Index(fields=["fund", "status", "severity"]),
            models.Index(fields=["category", "status"]),
            models.Index(fields=["duplicate_key", "status"]),
            models.Index(fields=["assigned_role", "status"]),
            models.Index(fields=["remediation_sla_status", "remediation_sla_due_at"]),
            models.Index(fields=["remediation_plan_required", "status"]),
        ]

    @property
    def is_open_blocking(self):
        return self.status in {self.Status.OPEN, self.Status.IN_REVIEW, self.Status.DEFERRED} and self.severity == IntegritySeverity.CRITICAL

    def __str__(self):
        return f"{self.issue_reference} - {self.title}"


class IntegrityIssueDecision(models.Model):
    class DecisionType(models.TextChoices):
        CREATED = "created", "Created"
        UPDATED = "updated", "Updated"
        ASSIGNED = "assigned", "Assigned"
        SEVERITY_CHANGED = "severity_changed", "Severity Changed"
        STATUS_CHANGED = "status_changed", "Status Changed"
        RESOLVED = "resolved", "Resolved"
        ACCEPTED_RISK = "accepted_risk", "Accepted Risk"
        MARKED_FALSE_POSITIVE = "marked_false_positive", "Marked False Positive"
        DEFERRED = "deferred", "Deferred"
        REOPENED = "reopened", "Reopened"
        GOVERNANCE_LINKED = "governance_linked", "Governance Linked"
        NOTE_ADDED = "note_added", "Note Added"

    integrity_issue = models.ForeignKey(IntegrityIssue, on_delete=models.PROTECT, related_name="decisions")
    integrity_run = models.ForeignKey(IntegrityRun, on_delete=models.SET_NULL, related_name="issue_decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=40, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="integrity_issue_decisions", null=True, blank=True)
    previous_status = models.CharField(max_length=30, null=True, blank=True)
    new_status = models.CharField(max_length=30, null=True, blank=True)
    previous_severity = models.CharField(max_length=20, null=True, blank=True)
    new_severity = models.CharField(max_length=20, null=True, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey(GovernanceDecision, on_delete=models.SET_NULL, related_name="integrity_issue_decisions", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decision_date", "-created_at"]
        indexes = [
            models.Index(fields=["decision_type", "decision_date"]),
            models.Index(fields=["integrity_issue", "decision_type"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Integrity issue decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Integrity issue decisions cannot be deleted.")

    def __str__(self):
        return f"{self.integrity_issue.issue_reference} - {self.get_decision_type_display()}"


class RemediationPolicySetting(models.Model):
    fund = models.OneToOneField(Fund, on_delete=models.PROTECT, related_name="remediation_policy", null=True, blank=True)
    remediation_enabled = models.BooleanField(default=True)
    require_remediation_plan_for_high_issue = models.BooleanField(default=True)
    require_remediation_plan_for_critical_issue = models.BooleanField(default=True)
    require_evidence_for_resolution = models.BooleanField(default=True)
    require_reviewer_signoff_for_high_issue = models.BooleanField(default=True)
    require_founder_admin_signoff_for_critical_issue = models.BooleanField(default=True)
    require_governance_decision_for_critical_signoff = models.BooleanField(default=True)
    require_auditor_review_for_critical_issue = models.BooleanField(default=False)
    allow_treasurer_to_close_finance_warning = models.BooleanField(default=True)
    allow_secretary_to_close_governance_warning = models.BooleanField(default=True)
    accepted_risk_expiry_days = models.PositiveIntegerField(default=90)
    deferred_issue_max_days = models.PositiveIntegerField(default=30)
    critical_issue_sla_days = models.PositiveIntegerField(default=3)
    high_issue_sla_days = models.PositiveIntegerField(default=7)
    warning_issue_sla_days = models.PositiveIntegerField(default=30)
    block_pre_live_signoff_on_open_critical = models.BooleanField(default=True)
    block_pre_live_signoff_on_open_high = models.BooleanField(default=True)
    block_pre_live_signoff_on_expired_accepted_risk = models.BooleanField(default=True)
    block_pre_live_signoff_on_overdue_deferred_issue = models.BooleanField(default=True)
    require_latest_full_integrity_run_hours = models.PositiveIntegerField(default=24)
    require_verified_backup_before_signoff = models.BooleanField(default=True)
    notify_on_overdue_remediation = models.BooleanField(default=True)
    notify_on_expired_exception = models.BooleanField(default=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="remediation_policies_updated",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fund__name", "id"]

    def __str__(self):
        return f"Remediation policy - {self.fund or 'Global'}"


class RemediationPlan(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        APPROVED = "approved", "Approved"
        IN_PROGRESS = "in_progress", "In Progress"
        READY_FOR_REVIEW = "ready_for_review", "Ready For Review"
        SIGNED_OFF = "signed_off", "Signed Off"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    class PlanType(models.TextChoices):
        SINGLE_ISSUE = "single_issue", "Single Issue"
        GROUPED_ISSUES = "grouped_issues", "Grouped Issues"
        PRE_LIVE_READINESS = "pre_live_readiness", "Pre-Live Readiness"
        AUDIT_REMEDIATION = "audit_remediation", "Audit Remediation"
        OPERATIONS_REMEDIATION = "operations_remediation", "Operations Remediation"
        GOVERNANCE_REMEDIATION = "governance_remediation", "Governance Remediation"
        FINANCE_REMEDIATION = "finance_remediation", "Finance Remediation"
        CUSTOM = "custom", "Custom"

    plan_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="remediation_plans", null=True, blank=True)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    severity = models.CharField(max_length=20, choices=IntegritySeverity.choices, default=IntegritySeverity.WARNING)
    plan_type = models.CharField(max_length=40, choices=PlanType.choices, default=PlanType.SINGLE_ISSUE)
    owner_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="owned_remediation_plans", null=True, blank=True)
    owner_role = models.CharField(max_length=40, choices=INTEGRITY_OWNER_ROLE_CHOICES, null=True, blank=True)
    reviewer_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="review_remediation_plans", null=True, blank=True)
    reviewer_role = models.CharField(max_length=40, choices=INTEGRITY_OWNER_ROLE_CHOICES, null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_remediation_plans", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    signed_off_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="signed_off_remediation_plans", null=True, blank=True)
    signed_off_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_remediation_plans", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    cancelled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="cancelled_remediation_plans", null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(null=True, blank=True)
    linked_governance_decision = models.ForeignKey(GovernanceDecision, on_delete=models.SET_NULL, related_name="remediation_plans", null=True, blank=True)
    target_completion_date = models.DateField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_remediation_plans", null=True, blank=True)
    issues = models.ManyToManyField(IntegrityIssue, through="RemediationPlanIssue", related_name="remediation_plans", blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["fund", "status", "severity"]),
            models.Index(fields=["plan_reference"]),
            models.Index(fields=["owner_role", "status"]),
            models.Index(fields=["target_completion_date"]),
        ]

    def __str__(self):
        return f"{self.plan_reference} - {self.title}"


class RemediationPlanIssue(models.Model):
    class Status(models.TextChoices):
        LINKED = "linked", "Linked"
        IN_PROGRESS = "in_progress", "In Progress"
        READY_FOR_REVIEW = "ready_for_review", "Ready For Review"
        RESOLVED = "resolved", "Resolved"
        ACCEPTED_RISK = "accepted_risk", "Accepted Risk"
        REMOVED = "removed", "Removed"

    remediation_plan = models.ForeignKey(RemediationPlan, on_delete=models.PROTECT, related_name="plan_issues")
    integrity_issue = models.ForeignKey(IntegrityIssue, on_delete=models.PROTECT, related_name="remediation_issue_links")
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.LINKED)
    linked_at = models.DateTimeField(default=timezone.now)
    linked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="linked_remediation_issues", null=True, blank=True)
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="removed_remediation_issues", null=True, blank=True)
    removal_reason = models.TextField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-linked_at"]
        constraints = [
            models.UniqueConstraint(fields=["remediation_plan", "integrity_issue"], name="unique_remediation_plan_issue"),
        ]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["integrity_issue", "status"]),
        ]

    def __str__(self):
        return f"{self.remediation_plan.plan_reference} - {self.integrity_issue.issue_reference}"


class RemediationTask(models.Model):
    class TaskType(models.TextChoices):
        INVESTIGATION = "investigation", "Investigation"
        SOURCE_WORKFLOW_FIX = "source_workflow_fix", "Source Workflow Fix"
        EVIDENCE_COLLECTION = "evidence_collection", "Evidence Collection"
        RECONCILIATION = "reconciliation", "Reconciliation"
        GOVERNANCE_ACTION = "governance_action", "Governance Action"
        BACKUP_RESTORE_TEST = "backup_restore_test", "Backup Restore Test"
        SECURITY_ACTION = "security_action", "Security Action"
        MEMBER_FOLLOWUP = "member_followup", "Member Follow-Up"
        REPORT_REGENERATION = "report_regeneration", "Report Regeneration"
        REVIEW = "review", "Review"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        IN_PROGRESS = "in_progress", "In Progress"
        BLOCKED = "blocked", "Blocked"
        READY_FOR_REVIEW = "ready_for_review", "Ready For Review"
        COMPLETED = "completed", "Completed"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    task_reference = models.CharField(max_length=80, unique=True)
    remediation_plan = models.ForeignKey(RemediationPlan, on_delete=models.PROTECT, related_name="tasks")
    integrity_issue = models.ForeignKey(IntegrityIssue, on_delete=models.SET_NULL, related_name="remediation_tasks", null=True, blank=True)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    task_type = models.CharField(max_length=40, choices=TaskType.choices, default=TaskType.INVESTIGATION)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_STARTED)
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.NORMAL)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="assigned_remediation_tasks", null=True, blank=True)
    assigned_role = models.CharField(max_length=40, choices=INTEGRITY_OWNER_ROLE_CHOICES, null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="completed_remediation_tasks", null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_remediation_tasks", null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_remediation_tasks", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    source_workflow_reference = models.CharField(max_length=200, null=True, blank=True)
    source_workflow_url = models.CharField(max_length=500, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_remediation_tasks", null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["due_date", "-created_at"]
        indexes = [
            models.Index(fields=["remediation_plan", "status"]),
            models.Index(fields=["assigned_role", "status"]),
            models.Index(fields=["due_date", "status"]),
            models.Index(fields=["task_reference"]),
        ]

    def __str__(self):
        return f"{self.task_reference} - {self.title}"


class RemediationEvidence(models.Model):
    class EvidenceType(models.TextChoices):
        SCREENSHOT = "screenshot", "Screenshot"
        EXPORTED_REPORT = "exported_report", "Exported Report"
        RECONCILIATION_REPORT = "reconciliation_report", "Reconciliation Report"
        GOVERNANCE_DECISION = "governance_decision", "Governance Decision"
        BACKUP_VERIFICATION = "backup_verification", "Backup Verification"
        SOURCE_WORKFLOW_REFERENCE = "source_workflow_reference", "Source Workflow Reference"
        SIGNED_NOTE = "signed_note", "Signed Note"
        OTHER = "other", "Other"

    class VerificationStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    evidence_reference = models.CharField(max_length=80, unique=True)
    remediation_plan = models.ForeignKey(RemediationPlan, on_delete=models.PROTECT, related_name="evidence")
    remediation_task = models.ForeignKey(RemediationTask, on_delete=models.SET_NULL, related_name="evidence", null=True, blank=True)
    integrity_issue = models.ForeignKey(IntegrityIssue, on_delete=models.SET_NULL, related_name="remediation_evidence", null=True, blank=True)
    evidence_type = models.CharField(max_length=40, choices=EvidenceType.choices, default=EvidenceType.OTHER)
    file = models.FileField(upload_to="protected/remediation_evidence/", null=True, blank=True)
    file_hash = models.CharField(max_length=64, null=True, blank=True)
    source_reference = models.CharField(max_length=200, null=True, blank=True)
    source_url = models.CharField(max_length=500, null=True, blank=True)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    verification_status = models.CharField(max_length=20, choices=VerificationStatus.choices, default=VerificationStatus.PENDING)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="uploaded_remediation_evidence", null=True, blank=True)
    uploaded_at = models.DateTimeField(default=timezone.now)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="verified_remediation_evidence", null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_remediation_evidence", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-uploaded_at"]
        indexes = [
            models.Index(fields=["remediation_plan", "verification_status"]),
            models.Index(fields=["evidence_reference"]),
            models.Index(fields=["uploaded_at"]),
        ]

    def __str__(self):
        return f"{self.evidence_reference} - {self.title}"


class RemediationReview(models.Model):
    class ReviewType(models.TextChoices):
        OWNER_REVIEW = "owner_review", "Owner Review"
        TREASURER_REVIEW = "treasurer_review", "Treasurer Review"
        FOUNDER_ADMIN_REVIEW = "founder_admin_review", "Founder Admin Review"
        AUDITOR_REVIEW = "auditor_review", "Auditor Review"
        GOVERNANCE_REVIEW = "governance_review", "Governance Review"
        FINAL_SIGNOFF = "final_signoff", "Final Sign-Off"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CHANGES_REQUESTED = "changes_requested", "Changes Requested"
        WAIVED = "waived", "Waived"

    review_reference = models.CharField(max_length=80, unique=True)
    remediation_plan = models.ForeignKey(RemediationPlan, on_delete=models.PROTECT, related_name="reviews")
    integrity_issue = models.ForeignKey(IntegrityIssue, on_delete=models.SET_NULL, related_name="remediation_reviews", null=True, blank=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="remediation_reviews", null=True, blank=True)
    review_type = models.CharField(max_length=40, choices=ReviewType.choices, default=ReviewType.OWNER_REVIEW)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PENDING)
    review_notes = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    linked_governance_decision = models.ForeignKey(GovernanceDecision, on_delete=models.SET_NULL, related_name="remediation_reviews", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["remediation_plan", "status"]),
            models.Index(fields=["review_reference"]),
        ]

    def __str__(self):
        return f"{self.review_reference} - {self.get_review_type_display()}"


class RemediationException(models.Model):
    class ExceptionType(models.TextChoices):
        ACCEPTED_RISK = "accepted_risk", "Accepted Risk"
        DEFERRED_RESOLUTION = "deferred_resolution", "Deferred Resolution"
        FALSE_POSITIVE = "false_positive", "False Positive"
        TEMPORARY_WAIVER = "temporary_waiver", "Temporary Waiver"
        GOVERNANCE_EXCEPTION = "governance_exception", "Governance Exception"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        EXPIRED = "expired", "Expired"
        REVIEWED = "reviewed", "Reviewed"
        REVOKED = "revoked", "Revoked"
        REPLACED = "replaced", "Replaced"

    exception_reference = models.CharField(max_length=80, unique=True)
    integrity_issue = models.ForeignKey(IntegrityIssue, on_delete=models.PROTECT, related_name="remediation_exceptions")
    remediation_plan = models.ForeignKey(RemediationPlan, on_delete=models.SET_NULL, related_name="exceptions", null=True, blank=True)
    exception_type = models.CharField(max_length=40, choices=ExceptionType.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    reason = models.TextField()
    effective_from = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="accepted_remediation_exceptions", null=True, blank=True)
    accepted_at = models.DateTimeField(default=timezone.now)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_remediation_exceptions", null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="revoked_remediation_exceptions", null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revocation_reason = models.TextField(null=True, blank=True)
    linked_governance_decision = models.ForeignKey(GovernanceDecision, on_delete=models.SET_NULL, related_name="remediation_exceptions", null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["expires_at", "-created_at"]
        indexes = [
            models.Index(fields=["status", "expires_at"]),
            models.Index(fields=["integrity_issue", "status"]),
            models.Index(fields=["exception_reference"]),
        ]

    def __str__(self):
        return f"{self.exception_reference} - {self.get_exception_type_display()}"


class OperationalSignoffChecklist(models.Model):
    class ChecklistType(models.TextChoices):
        PRE_LIVE_PILOT = "pre_live_pilot", "Pre-Live Pilot"
        PRODUCTION_SIMULATION = "production_simulation", "Production Simulation"
        MONTH_END_OPERATIONS = "month_end_operations", "Month-End Operations"
        YEAR_END_OPERATIONS = "year_end_operations", "Year-End Operations"
        AUDIT_READINESS = "audit_readiness", "Audit Readiness"
        CUSTOM = "custom", "Custom"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_PROGRESS = "in_progress", "In Progress"
        BLOCKED = "blocked", "Blocked"
        READY_FOR_REVIEW = "ready_for_review", "Ready For Review"
        SIGNED_OFF = "signed_off", "Signed Off"
        REJECTED = "rejected", "Rejected"
        ARCHIVED = "archived", "Archived"

    checklist_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="operational_signoff_checklists", null=True, blank=True)
    title = models.CharField(max_length=240)
    checklist_type = models.CharField(max_length=40, choices=ChecklistType.choices, default=ChecklistType.PRE_LIVE_PILOT)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    latest_integrity_run = models.ForeignKey(IntegrityRun, on_delete=models.SET_NULL, related_name="operational_signoff_checklists", null=True, blank=True)
    latest_backup_record = models.ForeignKey(BackupRecord, on_delete=models.SET_NULL, related_name="operational_signoff_checklists", null=True, blank=True)
    open_critical_issue_count = models.PositiveIntegerField(default=0)
    open_high_issue_count = models.PositiveIntegerField(default=0)
    overdue_remediation_count = models.PositiveIntegerField(default=0)
    expired_exception_count = models.PositiveIntegerField(default=0)
    unresolved_blocker_count = models.PositiveIntegerField(default=0)
    data_quality_summary = models.TextField(blank=True)
    signed_off_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="signed_off_operational_checklists", null=True, blank=True)
    signed_off_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_operational_checklists", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_operational_checklists", null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["fund", "checklist_type", "status"]),
            models.Index(fields=["checklist_reference"]),
        ]

    def __str__(self):
        return f"{self.checklist_reference} - {self.title}"


class OperationalSignoffItem(models.Model):
    class Category(models.TextChoices):
        INTEGRITY = "integrity", "Integrity"
        LEDGER = "ledger", "Ledger"
        CONTRIBUTIONS = "contributions", "Contributions"
        BANK_RECONCILIATION = "bank_reconciliation", "Bank Reconciliation"
        MONTHLY_CLOSE = "monthly_close", "Monthly Close"
        STATEMENTS = "statements", "Statements"
        WITHDRAWALS = "withdrawals", "Withdrawals"
        GOVERNANCE = "governance", "Governance"
        ONBOARDING = "onboarding", "Onboarding"
        SECURITY = "security", "Security"
        BACKUPS = "backups", "Backups"
        INVESTMENTS = "investments", "Investments"
        LOANS = "loans", "Loans"
        DISTRIBUTIONS = "distributions", "Distributions"
        REPORTING_EXPORTS = "reporting_exports", "Reporting Exports"
        NOTIFICATIONS = "notifications", "Notifications"
        OPERATIONS = "operations", "Operations"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"
        WAIVED = "waived", "Waived"
        NOT_APPLICABLE = "not_applicable", "Not Applicable"

    checklist = models.ForeignKey(OperationalSignoffChecklist, on_delete=models.PROTECT, related_name="items")
    item_reference = models.CharField(max_length=100)
    category = models.CharField(max_length=40, choices=Category.choices, default=Category.OTHER)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOT_STARTED)
    severity = models.CharField(max_length=20, choices=IntegritySeverity.choices, default=IntegritySeverity.INFO)
    related_integrity_issue = models.ForeignKey(IntegrityIssue, on_delete=models.SET_NULL, related_name="operational_signoff_items", null=True, blank=True)
    related_remediation_plan = models.ForeignKey(RemediationPlan, on_delete=models.SET_NULL, related_name="operational_signoff_items", null=True, blank=True)
    evidence = models.ForeignKey(RemediationEvidence, on_delete=models.SET_NULL, related_name="operational_signoff_items", null=True, blank=True)
    checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="checked_operational_signoff_items", null=True, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    waived_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="waived_operational_signoff_items", null=True, blank=True)
    waived_at = models.DateTimeField(null=True, blank=True)
    waiver_reason = models.TextField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "title"]
        constraints = [
            models.UniqueConstraint(fields=["checklist", "item_reference"], name="unique_operational_signoff_item_reference"),
        ]
        indexes = [
            models.Index(fields=["checklist", "status", "severity"]),
            models.Index(fields=["category", "status"]),
        ]

    def __str__(self):
        return f"{self.item_reference} - {self.title}"


class RemediationDecision(models.Model):
    class DecisionType(models.TextChoices):
        PLAN_CREATED = "plan_created", "Plan Created"
        PLAN_SUBMITTED = "plan_submitted", "Plan Submitted"
        PLAN_APPROVED = "plan_approved", "Plan Approved"
        PLAN_STARTED = "plan_started", "Plan Started"
        PLAN_READY_FOR_REVIEW = "plan_ready_for_review", "Plan Ready For Review"
        PLAN_SIGNED_OFF = "plan_signed_off", "Plan Signed Off"
        PLAN_REJECTED = "plan_rejected", "Plan Rejected"
        PLAN_CANCELLED = "plan_cancelled", "Plan Cancelled"
        ISSUE_LINKED = "issue_linked", "Issue Linked"
        ISSUE_REMOVED = "issue_removed", "Issue Removed"
        TASK_CREATED = "task_created", "Task Created"
        TASK_ASSIGNED = "task_assigned", "Task Assigned"
        TASK_STARTED = "task_started", "Task Started"
        TASK_BLOCKED = "task_blocked", "Task Blocked"
        TASK_COMPLETED = "task_completed", "Task Completed"
        TASK_REJECTED = "task_rejected", "Task Rejected"
        EVIDENCE_UPLOADED = "evidence_uploaded", "Evidence Uploaded"
        EVIDENCE_VERIFIED = "evidence_verified", "Evidence Verified"
        EVIDENCE_REJECTED = "evidence_rejected", "Evidence Rejected"
        REVIEW_REQUESTED = "review_requested", "Review Requested"
        REVIEW_APPROVED = "review_approved", "Review Approved"
        REVIEW_REJECTED = "review_rejected", "Review Rejected"
        EXCEPTION_CREATED = "exception_created", "Exception Created"
        EXCEPTION_EXPIRED = "exception_expired", "Exception Expired"
        EXCEPTION_REVOKED = "exception_revoked", "Exception Revoked"
        CHECKLIST_CREATED = "checklist_created", "Checklist Created"
        CHECKLIST_REFRESHED = "checklist_refreshed", "Checklist Refreshed"
        CHECKLIST_SIGNED_OFF = "checklist_signed_off", "Checklist Signed Off"
        CHECKLIST_REJECTED = "checklist_rejected", "Checklist Rejected"
        ITEM_CHECKED = "item_checked", "Item Checked"
        ITEM_WAIVED = "item_waived", "Item Waived"
        NOTE_ADDED = "note_added", "Note Added"

    remediation_plan = models.ForeignKey(RemediationPlan, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    remediation_task = models.ForeignKey(RemediationTask, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    remediation_evidence = models.ForeignKey(RemediationEvidence, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    remediation_review = models.ForeignKey(RemediationReview, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    remediation_exception = models.ForeignKey(RemediationException, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    signoff_checklist = models.ForeignKey(OperationalSignoffChecklist, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    signoff_item = models.ForeignKey(OperationalSignoffItem, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    integrity_issue = models.ForeignKey(IntegrityIssue, on_delete=models.SET_NULL, related_name="remediation_decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=60, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="remediation_decisions", null=True, blank=True)
    previous_status = models.CharField(max_length=40, null=True, blank=True)
    new_status = models.CharField(max_length=40, null=True, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey(GovernanceDecision, on_delete=models.SET_NULL, related_name="remediation_decisions", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decision_date", "-created_at"]
        indexes = [
            models.Index(fields=["decision_type", "decision_date"]),
            models.Index(fields=["remediation_plan", "decision_type"]),
            models.Index(fields=["integrity_issue", "decision_type"]),
            models.Index(fields=["signoff_checklist", "decision_type"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Remediation decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Remediation decisions cannot be deleted.")

    def __str__(self):
        subject = self.remediation_plan or self.remediation_task or self.remediation_exception or self.signoff_checklist or self.integrity_issue
        subject_label = str(subject) if subject is not None else self.created_at.strftime("%Y-%m-%d %H:%M")
        return f"{self.get_decision_type_display()} - {subject_label}"


class AcceptanceTestPack(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        READY = "ready", "Ready"
        IN_PROGRESS = "in_progress", "In Progress"
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"
        ARCHIVED = "archived", "Archived"

    class PackType(models.TextChoices):
        FOUNDER_ADMIN = "founder_admin", "Founder Admin"
        TREASURER = "treasurer", "Treasurer"
        AUDITOR = "auditor", "Auditor"
        MEMBER = "member", "Member"
        END_TO_END = "end_to_end", "End To End"
        SECURITY = "security", "Security"
        OPERATIONS = "operations", "Operations"
        CUSTOM = "custom", "Custom"

    pack_reference = models.CharField(max_length=80, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="acceptance_test_packs", null=True, blank=True)
    title = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    pack_type = models.CharField(max_length=40, choices=PackType.choices, default=PackType.CUSTOM)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_acceptance_test_packs", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["pack_type", "title"]
        indexes = [
            models.Index(fields=["status", "pack_type"]),
            models.Index(fields=["pack_reference"]),
        ]

    def __str__(self):
        return f"{self.pack_reference} - {self.title}"


class AcceptanceTestCase(models.Model):
    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"
        BLOCKED = "blocked", "Blocked"
        SKIPPED = "skipped", "Skipped"

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    test_reference = models.CharField(max_length=80, unique=True)
    acceptance_pack = models.ForeignKey(AcceptanceTestPack, on_delete=models.CASCADE, related_name="test_cases")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    module_area = models.CharField(max_length=80)
    role_required = models.CharField(max_length=80)
    expected_result = models.TextField(blank=True)
    route_path = models.CharField(max_length=240, blank=True)
    command = models.CharField(max_length=240, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_STARTED)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.INFO)
    evidence_required = models.BooleanField(default=False)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="completed_acceptance_test_cases", null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    failure_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["acceptance_pack__pack_type", "module_area", "title"]
        constraints = [
            models.UniqueConstraint(fields=["acceptance_pack", "title"], name="unique_acceptance_case_per_pack_title"),
        ]
        indexes = [
            models.Index(fields=["status", "severity"]),
            models.Index(fields=["module_area", "role_required"]),
            models.Index(fields=["test_reference"]),
        ]

    def __str__(self):
        return f"{self.test_reference} - {self.title}"


class AcceptanceTestEvidence(models.Model):
    class EvidenceType(models.TextChoices):
        SCREENSHOT = "screenshot", "Screenshot"
        COMMAND_OUTPUT = "command_output", "Command Output"
        EXPORTED_REPORT = "exported_report", "Exported Report"
        SIGNED_NOTE = "signed_note", "Signed Note"
        OTHER = "other", "Other"

    class VerificationStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    evidence_reference = models.CharField(max_length=80, unique=True)
    test_case = models.ForeignKey(AcceptanceTestCase, on_delete=models.PROTECT, related_name="evidence")
    evidence_type = models.CharField(max_length=40, choices=EvidenceType.choices)
    file = models.FileField(upload_to="acceptance_evidence/", null=True, blank=True)
    file_hash = models.CharField(max_length=128, blank=True)
    notes = models.TextField(blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="uploaded_acceptance_evidence", null=True, blank=True)
    uploaded_at = models.DateTimeField(default=timezone.now)
    verification_status = models.CharField(max_length=20, choices=VerificationStatus.choices, default=VerificationStatus.PENDING)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="verified_acceptance_evidence", null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-uploaded_at"]
        indexes = [
            models.Index(fields=["test_case", "verification_status"]),
            models.Index(fields=["evidence_reference"]),
        ]

    def __str__(self):
        return f"{self.evidence_reference} - {self.test_case.title}"


class AcceptanceTestRun(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        COMPLETED_WITH_FAILURES = "completed_with_failures", "Completed With Failures"
        FAILED = "failed", "Failed"

    run_reference = models.CharField(max_length=80, unique=True)
    acceptance_pack = models.ForeignKey(AcceptanceTestPack, on_delete=models.PROTECT, related_name="runs")
    status = models.CharField(max_length=40, choices=Status.choices, default=Status.QUEUED)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="started_acceptance_test_runs", null=True, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    total_cases = models.PositiveIntegerField(default=0)
    passed_cases = models.PositiveIntegerField(default=0)
    failed_cases = models.PositiveIntegerField(default=0)
    blocked_cases = models.PositiveIntegerField(default=0)
    skipped_cases = models.PositiveIntegerField(default=0)
    summary = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["status", "started_at"]),
            models.Index(fields=["run_reference"]),
        ]

    def __str__(self):
        return f"{self.run_reference} - {self.acceptance_pack.title}"


class AcceptanceTestDecision(models.Model):
    class DecisionType(models.TextChoices):
        PACK_CREATED = "pack_created", "Pack Created"
        PACK_READY = "pack_ready", "Pack Ready"
        PACK_STARTED = "pack_started", "Pack Started"
        PACK_ARCHIVED = "pack_archived", "Pack Archived"
        CASE_PASSED = "case_passed", "Case Passed"
        CASE_FAILED = "case_failed", "Case Failed"
        CASE_BLOCKED = "case_blocked", "Case Blocked"
        CASE_SKIPPED = "case_skipped", "Case Skipped"
        EVIDENCE_UPLOADED = "evidence_uploaded", "Evidence Uploaded"
        EVIDENCE_VERIFIED = "evidence_verified", "Evidence Verified"
        EVIDENCE_REJECTED = "evidence_rejected", "Evidence Rejected"
        RUN_STARTED = "run_started", "Run Started"
        RUN_COMPLETED = "run_completed", "Run Completed"
        REPORT_EXPORTED = "report_exported", "Report Exported"
        ROUTE_MATRIX_RUN = "route_matrix_run", "Route Matrix Run"
        CLEAN_PILOT_SEEDED = "clean_pilot_seeded", "Clean Pilot Seeded"

    acceptance_pack = models.ForeignKey(AcceptanceTestPack, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    test_case = models.ForeignKey(AcceptanceTestCase, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    evidence = models.ForeignKey(AcceptanceTestEvidence, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    test_run = models.ForeignKey(AcceptanceTestRun, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="acceptance_test_decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=40, choices=DecisionType.choices)
    previous_status = models.CharField(max_length=40, blank=True)
    new_status = models.CharField(max_length=40, blank=True)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["decision_type", "created_at"]),
            models.Index(fields=["previous_status", "new_status"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Acceptance test decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Acceptance test decisions cannot be deleted.")

    def __str__(self):
        subject = self.acceptance_pack or self.test_case or self.evidence or self.test_run
        subject_label = str(subject) if subject is not None else self.created_at.strftime("%Y-%m-%d %H:%M")
        return f"{self.get_decision_type_display()} - {subject_label}"


class RoutePermissionCheckRun(models.Model):
    class Status(models.TextChoices):
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"

    run_reference = models.CharField(max_length=80, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PASSED)
    total_routes = models.PositiveIntegerField(default=0)
    passed_routes = models.PositiveIntegerField(default=0)
    failed_routes = models.PositiveIntegerField(default=0)
    results = models.JSONField(default=list, blank=True)
    summary = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="route_permission_checks", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["run_reference"]),
        ]

    def __str__(self):
        return f"{self.run_reference} - {self.get_status_display()}"


class CleanPilotDatasetRun(models.Model):
    class Mode(models.TextChoices):
        DRY_RUN = "dry_run", "Dry Run"
        SEED = "seed", "Seed"
        RESET_AND_SEED = "reset_and_seed", "Reset And Seed"

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    run_reference = models.CharField(max_length=80, unique=True)
    mode = models.CharField(max_length=30, choices=Mode.choices, default=Mode.DRY_RUN)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    fund_name = models.CharField(max_length=160, default="First Principal Fund")
    member_count = models.PositiveIntegerField(default=3)
    with_sample_ledger = models.BooleanField(default=False)
    with_sample_statements = models.BooleanField(default=False)
    with_sample_loans = models.BooleanField(default=False)
    with_sample_distributions = models.BooleanField(default=False)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="clean_pilot_dataset_runs", null=True, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    summary = models.TextField(blank=True)
    objects_created = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["mode", "status"]),
            models.Index(fields=["run_reference"]),
        ]

    def __str__(self):
        return f"{self.run_reference} - {self.get_mode_display()}"


class ProductionSimulationPolicy(models.Model):
    fund = models.OneToOneField(Fund, on_delete=models.PROTECT, related_name="production_simulation_policy", null=True, blank=True)
    require_clean_route_matrix = models.BooleanField(default=True)
    require_latest_full_test_pass = models.BooleanField(default=True)
    require_latest_integrity_run = models.BooleanField(default=True)
    require_no_open_critical_integrity_issues = models.BooleanField(default=True)
    require_no_open_high_integrity_issues = models.BooleanField(default=True)
    require_remediation_signoff = models.BooleanField(default=True)
    require_acceptance_packs_passed = models.BooleanField(default=True)
    require_clean_pilot_dataset = models.BooleanField(default=True)
    require_verified_database_backup = models.BooleanField(default=True)
    require_verified_media_backup = models.BooleanField(default=True)
    require_restore_test_record = models.BooleanField(default=True)
    require_2fa_for_privileged_users = models.BooleanField(default=True)
    require_security_status_pass = models.BooleanField(default=True)
    require_export_pack_generation = models.BooleanField(default=True)
    require_member_journey_signoff = models.BooleanField(default=True)
    require_treasurer_signoff = models.BooleanField(default=True)
    require_auditor_signoff = models.BooleanField(default=True)
    require_founder_admin_final_signoff = models.BooleanField(default=True)
    allow_governance_exception = models.BooleanField(default=False)
    exception_expiry_days = models.PositiveIntegerField(default=30)
    notify_on_failed_simulation = models.BooleanField(default=True)
    notify_on_go_no_go_decision = models.BooleanField(default=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="updated_production_simulation_policies", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fund__name", "-updated_at"]

    def __str__(self):
        return f"Production simulation policy - {self.fund.name if self.fund else 'Global'}"


class ProductionSimulationRun(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        PASSED = "passed", "Passed"
        PASSED_WITH_WARNINGS = "passed_with_warnings", "Passed With Warnings"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    class SimulationType(models.TextChoices):
        LOCAL_PILOT = "local_pilot", "Local Pilot"
        PRODUCTION_SIMULATION = "production_simulation", "Production Simulation"
        DEPLOYMENT_PREFLIGHT = "deployment_preflight", "Deployment Preflight"
        AUDIT_DRY_RUN = "audit_dry_run", "Audit Dry Run"
        CUSTOM = "custom", "Custom"

    class CheckStatus(models.TextChoices):
        NOT_RUN = "not_run", "Not Run"
        PASSED = "passed", "Passed"
        WARNINGS = "warnings", "Warnings"
        FAILED = "failed", "Failed"
        UNKNOWN = "unknown", "Unknown"

    run_reference = models.CharField(max_length=100, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="production_simulation_runs", null=True, blank=True)
    title = models.CharField(max_length=240)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    simulation_type = models.CharField(max_length=40, choices=SimulationType.choices, default=SimulationType.LOCAL_PILOT)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="started_production_simulations", null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    route_matrix_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_RUN)
    test_suite_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_RUN)
    integrity_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_RUN)
    remediation_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_RUN)
    acceptance_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_RUN)
    backup_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_RUN)
    restore_test_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_RUN)
    security_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_RUN)
    export_pack_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_RUN)
    member_journey_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_RUN)
    overall_summary = models.TextField(blank=True)
    warning_summary = models.TextField(blank=True)
    failure_summary = models.TextField(blank=True)
    evidence_archive = models.ForeignKey("SimulationEvidenceArchive", on_delete=models.SET_NULL, related_name="linked_simulation_runs", null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "simulation_type"]),
            models.Index(fields=["run_reference"]),
        ]

    def __str__(self):
        return f"{self.run_reference} - {self.title}"


class ProductionSimulationCheck(models.Model):
    class Category(models.TextChoices):
        ENVIRONMENT = "environment", "Environment"
        ROUTE_MATRIX = "route_matrix", "Route Matrix"
        TESTS = "tests", "Tests"
        SECURITY = "security", "Security"
        BACKUPS = "backups", "Backups"
        RESTORE_TEST = "restore_test", "Restore Test"
        INTEGRITY = "integrity", "Integrity"
        REMEDIATION = "remediation", "Remediation"
        ACCEPTANCE = "acceptance", "Acceptance"
        MEMBER_JOURNEY = "member_journey", "Member Journey"
        TREASURER_JOURNEY = "treasurer_journey", "Treasurer Journey"
        AUDITOR_JOURNEY = "auditor_journey", "Auditor Journey"
        FOUNDER_ADMIN_JOURNEY = "founder_admin_journey", "Founder Admin Journey"
        REPORTING_EXPORTS = "reporting_exports", "Reporting Exports"
        OPERATIONS_RUNBOOKS = "operations_runbooks", "Operations Runbooks"
        DEPLOYMENT_PREFLIGHT = "deployment_preflight", "Deployment Preflight"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"
        NOT_APPLICABLE = "not_applicable", "Not Applicable"

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    simulation_run = models.ForeignKey(ProductionSimulationRun, on_delete=models.PROTECT, related_name="checks")
    check_reference = models.CharField(max_length=100)
    category = models.CharField(max_length=40, choices=Category.choices, default=Category.OTHER)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_STARTED)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.INFO)
    source_command = models.CharField(max_length=255, null=True, blank=True)
    source_route = models.CharField(max_length=255, null=True, blank=True)
    expected_result = models.TextField(blank=True)
    actual_result = models.TextField(blank=True)
    evidence_reference = models.CharField(max_length=160, null=True, blank=True)
    checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="checked_production_simulation_checks", null=True, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "severity", "title"]
        constraints = [
            models.UniqueConstraint(fields=["simulation_run", "check_reference"], name="unique_simulation_check_reference"),
        ]
        indexes = [
            models.Index(fields=["category", "status", "severity"]),
            models.Index(fields=["check_reference"]),
        ]

    def __str__(self):
        return f"{self.check_reference} - {self.title}"


class PilotSignoffPack(models.Model):
    class PackType(models.TextChoices):
        FOUNDER_ADMIN = "founder_admin", "Founder Admin"
        TREASURER = "treasurer", "Treasurer"
        AUDITOR = "auditor", "Auditor"
        MEMBER = "member", "Member"
        COMBINED_LOCAL_PILOT = "combined_local_pilot", "Combined Local Pilot"
        DEPLOYMENT_PREFLIGHT = "deployment_preflight", "Deployment Preflight"
        CUSTOM = "custom", "Custom"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_PROGRESS = "in_progress", "In Progress"
        READY_FOR_REVIEW = "ready_for_review", "Ready For Review"
        SIGNED_OFF = "signed_off", "Signed Off"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    pack_reference = models.CharField(max_length=100, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="pilot_signoff_packs", null=True, blank=True)
    production_simulation_run = models.ForeignKey(ProductionSimulationRun, on_delete=models.SET_NULL, related_name="signoff_packs", null=True, blank=True)
    title = models.CharField(max_length=240)
    pack_type = models.CharField(max_length=40, choices=PackType.choices, default=PackType.CUSTOM)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    owner_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="owned_pilot_signoff_packs", null=True, blank=True)
    owner_role = models.CharField(max_length=80, null=True, blank=True)
    reviewer_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_pilot_signoff_packs", null=True, blank=True)
    reviewer_role = models.CharField(max_length=80, null=True, blank=True)
    signed_off_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="signed_off_pilot_signoff_packs", null=True, blank=True)
    signed_off_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_pilot_signoff_packs", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_pilot_signoff_packs", null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["pack_type", "title"]
        indexes = [
            models.Index(fields=["pack_type", "status"]),
            models.Index(fields=["pack_reference"]),
        ]

    def __str__(self):
        return f"{self.pack_reference} - {self.title}"


class PilotSignoffItem(models.Model):
    class Category(models.TextChoices):
        LOGIN = "login", "Login"
        DASHBOARD = "dashboard", "Dashboard"
        MEMBER_JOURNEY = "member_journey", "Member Journey"
        TREASURER_JOURNEY = "treasurer_journey", "Treasurer Journey"
        AUDITOR_JOURNEY = "auditor_journey", "Auditor Journey"
        FOUNDER_ADMIN_JOURNEY = "founder_admin_journey", "Founder Admin Journey"
        CONTRIBUTIONS = "contributions", "Contributions"
        BANK_RECONCILIATION = "bank_reconciliation", "Bank Reconciliation"
        MONTHLY_CLOSE = "monthly_close", "Monthly Close"
        STATEMENTS = "statements", "Statements"
        WITHDRAWALS = "withdrawals", "Withdrawals"
        GOVERNANCE = "governance", "Governance"
        ONBOARDING = "onboarding", "Onboarding"
        SECURITY = "security", "Security"
        OPERATIONS = "operations", "Operations"
        INVESTMENTS = "investments", "Investments"
        PERFORMANCE = "performance", "Performance"
        NOTIFICATIONS = "notifications", "Notifications"
        LOANS = "loans", "Loans"
        DISTRIBUTIONS = "distributions", "Distributions"
        REPORTING = "reporting", "Reporting"
        INTEGRITY = "integrity", "Integrity"
        REMEDIATION = "remediation", "Remediation"
        ACCEPTANCE = "acceptance", "Acceptance"
        SEARCH_SETTINGS_UI = "search_settings_ui", "Search Settings UI"
        BACKUP_RESTORE = "backup_restore", "Backup Restore"
        ROUTE_MATRIX = "route_matrix", "Route Matrix"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"
        WAIVED = "waived", "Waived"
        NOT_APPLICABLE = "not_applicable", "Not Applicable"

    signoff_pack = models.ForeignKey(PilotSignoffPack, on_delete=models.CASCADE, related_name="items")
    item_reference = models.CharField(max_length=100)
    category = models.CharField(max_length=40, choices=Category.choices, default=Category.OTHER)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    expected_result = models.TextField(blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_STARTED)
    severity = models.CharField(max_length=20, choices=ProductionSimulationCheck.Severity.choices, default=ProductionSimulationCheck.Severity.INFO)
    evidence_required = models.BooleanField(default=False)
    evidence = models.FileField(upload_to="protected/pilot_signoff_evidence/", null=True, blank=True)
    checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="checked_pilot_signoff_items", null=True, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    waived_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="waived_pilot_signoff_items", null=True, blank=True)
    waived_at = models.DateTimeField(null=True, blank=True)
    waiver_reason = models.TextField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "title"]
        constraints = [
            models.UniqueConstraint(fields=["signoff_pack", "item_reference"], name="unique_pilot_signoff_item_reference"),
        ]
        indexes = [
            models.Index(fields=["category", "status", "severity"]),
            models.Index(fields=["item_reference"]),
        ]

    def __str__(self):
        return f"{self.item_reference} - {self.title}"


class SimulationEvidenceArchive(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        GENERATING = "generating", "Generating"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        DOWNLOADED = "downloaded", "Downloaded"
        ARCHIVED = "archived", "Archived"

    archive_reference = models.CharField(max_length=100, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="simulation_evidence_archives", null=True, blank=True)
    production_simulation_run = models.ForeignKey(ProductionSimulationRun, on_delete=models.SET_NULL, related_name="archives", null=True, blank=True)
    signoff_pack = models.ForeignKey(PilotSignoffPack, on_delete=models.SET_NULL, related_name="archives", null=True, blank=True)
    title = models.CharField(max_length=240)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    file = models.FileField(upload_to="protected/simulation_archives/", null=True, blank=True)
    filename = models.CharField(max_length=255, blank=True)
    file_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    checksum_sha256 = models.CharField(max_length=128, null=True, blank=True)
    generated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="generated_simulation_archives", null=True, blank=True)
    generated_at = models.DateTimeField(null=True, blank=True)
    downloaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="downloaded_simulation_archives", null=True, blank=True)
    downloaded_at = models.DateTimeField(null=True, blank=True)
    included_sections = models.JSONField(default=list, blank=True)
    manifest = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["archive_reference"]),
        ]

    def __str__(self):
        return f"{self.archive_reference} - {self.title}"


class GoNoGoDecision(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        APPROVED_GO = "approved_go", "Approved Go"
        REJECTED_NO_GO = "rejected_no_go", "Rejected No-Go"
        CONDITIONAL_GO = "conditional_go", "Conditional Go"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    class GoLiveScope(models.TextChoices):
        LOCAL_PILOT = "local_pilot", "Local Pilot"
        INTERNAL_FOUNDER_PILOT = "internal_founder_pilot", "Internal Founder Pilot"
        CONTROLLED_MEMBER_PILOT = "controlled_member_pilot", "Controlled Member Pilot"
        PRODUCTION_SIMULATION_ONLY = "production_simulation_only", "Production Simulation Only"
        DEPLOYMENT_PREFLIGHT = "deployment_preflight", "Deployment Preflight"
        OTHER = "other", "Other"

    decision_reference = models.CharField(max_length=100, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="go_no_go_decisions", null=True, blank=True)
    production_simulation_run = models.ForeignKey(ProductionSimulationRun, on_delete=models.PROTECT, related_name="go_no_go_decisions")
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    decision_title = models.CharField(max_length=240)
    decision_summary = models.TextField(blank=True)
    go_live_scope = models.CharField(max_length=40, choices=GoLiveScope.choices, default=GoLiveScope.LOCAL_PILOT)
    conditions = models.TextField(blank=True)
    blockers_summary = models.TextField(blank=True)
    accepted_risks_summary = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey(GovernanceDecision, on_delete=models.SET_NULL, related_name="go_no_go_decisions", null=True, blank=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="submitted_go_no_go_decisions", null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_go_no_go_decisions", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_go_no_go_decisions", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_go_no_go_decisions", null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "go_live_scope"]),
            models.Index(fields=["decision_reference"]),
        ]

    def __str__(self):
        return f"{self.decision_reference} - {self.decision_title}"


class ProductionSimulationDecision(models.Model):
    class DecisionType(models.TextChoices):
        SIMULATION_CREATED = "simulation_created", "Simulation Created"
        SIMULATION_STARTED = "simulation_started", "Simulation Started"
        SIMULATION_COMPLETED = "simulation_completed", "Simulation Completed"
        SIMULATION_FAILED = "simulation_failed", "Simulation Failed"
        CHECK_PASSED = "check_passed", "Check Passed"
        CHECK_WARNING = "check_warning", "Check Warning"
        CHECK_FAILED = "check_failed", "Check Failed"
        PACK_CREATED = "pack_created", "Pack Created"
        PACK_READY_FOR_REVIEW = "pack_ready_for_review", "Pack Ready For Review"
        PACK_SIGNED_OFF = "pack_signed_off", "Pack Signed Off"
        PACK_REJECTED = "pack_rejected", "Pack Rejected"
        ITEM_CHECKED = "item_checked", "Item Checked"
        ITEM_WAIVED = "item_waived", "Item Waived"
        EVIDENCE_ARCHIVE_GENERATED = "evidence_archive_generated", "Evidence Archive Generated"
        EVIDENCE_ARCHIVE_DOWNLOADED = "evidence_archive_downloaded", "Evidence Archive Downloaded"
        GO_NO_GO_SUBMITTED = "go_no_go_submitted", "Go/No-Go Submitted"
        GO_DECISION_APPROVED = "go_decision_approved", "Go Decision Approved"
        NO_GO_DECISION_REJECTED = "no_go_decision_rejected", "No-Go Decision Rejected"
        CONDITIONAL_GO_APPROVED = "conditional_go_approved", "Conditional Go Approved"
        NOTE_ADDED = "note_added", "Note Added"

    production_simulation_run = models.ForeignKey(ProductionSimulationRun, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    simulation_check = models.ForeignKey(ProductionSimulationCheck, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    signoff_pack = models.ForeignKey(PilotSignoffPack, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    signoff_item = models.ForeignKey(PilotSignoffItem, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    evidence_archive = models.ForeignKey(SimulationEvidenceArchive, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    go_no_go_decision = models.ForeignKey(GoNoGoDecision, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=60, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="production_simulation_decisions", null=True, blank=True)
    previous_status = models.CharField(max_length=40, null=True, blank=True)
    new_status = models.CharField(max_length=40, null=True, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    linked_governance_decision = models.ForeignKey(GovernanceDecision, on_delete=models.SET_NULL, related_name="production_simulation_decisions", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decision_date", "-created_at"]
        indexes = [
            models.Index(fields=["decision_type", "decision_date"]),
            models.Index(fields=["production_simulation_run", "decision_type"]),
            models.Index(fields=["signoff_pack", "decision_type"]),
            models.Index(fields=["go_no_go_decision", "decision_type"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Production simulation decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Production simulation decisions cannot be deleted.")

    def __str__(self):
        subject = self.production_simulation_run or self.signoff_pack or self.go_no_go_decision or self.evidence_archive or self.created_at
        return f"{self.get_decision_type_display()} - {subject}"


class ProductionPreflightCheck(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        RUNNING = "running", "Running"
        PASSED = "passed", "Passed"
        PASSED_WITH_WARNINGS = "passed_with_warnings", "Passed With Warnings"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    class EnvironmentName(models.TextChoices):
        LOCAL = "local", "Local"
        STAGING = "staging", "Staging"
        PRODUCTION = "production", "Production"
        CUSTOM = "custom", "Custom"

    class ComponentStatus(models.TextChoices):
        NOT_CHECKED = "not_checked", "Not Checked"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"
        NOT_APPLICABLE = "not_applicable", "Not Applicable"

    check_reference = models.CharField(max_length=100, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="production_preflight_checks", null=True, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    environment_name = models.CharField(max_length=30, choices=EnvironmentName.choices, default=EnvironmentName.STAGING)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="started_production_preflights", null=True, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    debug_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    secret_key_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    database_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    allowed_hosts_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    csrf_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    ssl_cookie_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    hsts_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    two_factor_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    email_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    static_files_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    protected_media_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    backup_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    restore_script_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    logging_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    healthcheck_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    docker_compose_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    reverse_proxy_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    security_headers_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    admin_hardening_status = models.CharField(max_length=30, choices=ComponentStatus.choices, default=ComponentStatus.NOT_CHECKED)
    overall_summary = models.TextField(blank=True)
    warning_summary = models.TextField(blank=True)
    failure_summary = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-started_at", "-created_at"]
        indexes = [
            models.Index(fields=["status", "environment_name"]),
            models.Index(fields=["check_reference"]),
            models.Index(fields=["started_at"]),
        ]

    def __str__(self):
        return f"{self.check_reference} - {self.get_status_display()}"


class ProductionPreflightItem(models.Model):
    class Category(models.TextChoices):
        ENVIRONMENT = "environment", "Environment"
        SECURITY = "security", "Security"
        DATABASE = "database", "Database"
        EMAIL = "email", "Email"
        STATIC_FILES = "static_files", "Static Files"
        MEDIA = "media", "Media"
        BACKUPS = "backups", "Backups"
        RESTORE = "restore", "Restore"
        LOGGING = "logging", "Logging"
        HEALTHCHECK = "healthcheck", "Healthcheck"
        DOCKER = "docker", "Docker"
        REVERSE_PROXY = "reverse_proxy", "Reverse Proxy"
        ADMIN = "admin", "Admin"
        DOCUMENTATION = "documentation", "Documentation"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        NOT_CHECKED = "not_checked", "Not Checked"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"
        NOT_APPLICABLE = "not_applicable", "Not Applicable"

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    preflight_check = models.ForeignKey(ProductionPreflightCheck, on_delete=models.CASCADE, related_name="items")
    item_reference = models.CharField(max_length=100)
    category = models.CharField(max_length=40, choices=Category.choices, default=Category.OTHER)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_CHECKED)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.INFO)
    expected_result = models.TextField(blank=True)
    actual_result = models.TextField(blank=True)
    remediation_hint = models.TextField(blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "severity", "title"]
        constraints = [
            models.UniqueConstraint(fields=["preflight_check", "item_reference"], name="unique_production_preflight_item_reference"),
        ]
        indexes = [
            models.Index(fields=["category", "status", "severity"]),
            models.Index(fields=["item_reference"]),
        ]

    def __str__(self):
        return f"{self.item_reference} - {self.title}"


class ProductionHardeningDecision(models.Model):
    class DecisionType(models.TextChoices):
        PREFLIGHT_CREATED = "preflight_created", "Preflight Created"
        PREFLIGHT_STARTED = "preflight_started", "Preflight Started"
        PREFLIGHT_PASSED = "preflight_passed", "Preflight Passed"
        PREFLIGHT_FAILED = "preflight_failed", "Preflight Failed"
        ITEM_PASSED = "item_passed", "Item Passed"
        ITEM_WARNING = "item_warning", "Item Warning"
        ITEM_FAILED = "item_failed", "Item Failed"
        ITEM_SKIPPED = "item_skipped", "Item Skipped"
        NOTE_ADDED = "note_added", "Note Added"

    preflight_check = models.ForeignKey(ProductionPreflightCheck, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    preflight_item = models.ForeignKey(ProductionPreflightItem, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=60, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="production_hardening_decisions", null=True, blank=True)
    previous_status = models.CharField(max_length=40, null=True, blank=True)
    new_status = models.CharField(max_length=40, null=True, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decision_date", "-created_at"]
        indexes = [
            models.Index(fields=["decision_type", "decision_date"]),
            models.Index(fields=["preflight_check", "decision_type"]),
            models.Index(fields=["preflight_item", "decision_type"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Production hardening decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Production hardening decisions cannot be deleted.")

    def __str__(self):
        subject = self.preflight_check or self.preflight_item or self.created_at
        return f"{self.get_decision_type_display()} - {subject}"


class StagingEnvironmentProfile(models.Model):
    class EnvironmentType(models.TextChoices):
        LOCAL_STAGING = "local_staging", "Local Staging"
        STAGING_VPS_PLANNED = "staging_vps_planned", "Staging VPS Planned"
        STAGING_VPS_MANUAL = "staging_vps_manual", "Staging VPS Manual"
        PRODUCTION_LIKE_DRY_RUN = "production_like_dry_run", "Production-Like Dry Run"
        CUSTOM = "custom", "Custom"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        READY_FOR_VALIDATION = "ready_for_validation", "Ready For Validation"
        VALIDATED = "validated", "Validated"
        FAILED = "failed", "Failed"
        ARCHIVED = "archived", "Archived"

    class CheckStatus(models.TextChoices):
        NOT_CHECKED = "not_checked", "Not Checked"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"

    class ReverseProxyType(models.TextChoices):
        CADDY = "caddy", "Caddy"
        NGINX = "nginx", "Nginx"
        NONE = "none", "None"
        OTHER = "other", "Other"

    profile_reference = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=180, unique=True)
    environment_type = models.CharField(max_length=40, choices=EnvironmentType.choices, default=EnvironmentType.LOCAL_STAGING)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    domain_placeholder = models.CharField(max_length=255, blank=True)
    allowed_hosts_preview = models.CharField(max_length=500, blank=True)
    csrf_trusted_origins_preview = models.CharField(max_length=500, blank=True)
    database_url_redacted = models.CharField(max_length=500, blank=True)
    email_backend_summary = models.CharField(max_length=255, blank=True)
    smtp_config_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    protected_media_root_preview = models.CharField(max_length=500, blank=True)
    backup_root_preview = models.CharField(max_length=500, blank=True)
    static_root_preview = models.CharField(max_length=500, blank=True)
    media_root_preview = models.CharField(max_length=500, blank=True)
    reverse_proxy_type = models.CharField(max_length=20, choices=ReverseProxyType.choices, default=ReverseProxyType.CADDY)
    https_expected = models.BooleanField(default=True)
    use_real_ssl = models.BooleanField(default=False)
    use_smtp_sandbox = models.BooleanField(default=True)
    use_disposable_database = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_staging_profiles", null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["status", "environment_type"]),
            models.Index(fields=["profile_reference"]),
        ]

    def __str__(self):
        return f"{self.profile_reference} - {self.name}"


class StagingDeploymentDryRun(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        PASSED = "passed", "Passed"
        PASSED_WITH_WARNINGS = "passed_with_warnings", "Passed With Warnings"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    class CheckStatus(models.TextChoices):
        NOT_CHECKED = "not_checked", "Not Checked"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"

    dry_run_reference = models.CharField(max_length=100, unique=True)
    staging_profile = models.ForeignKey(StagingEnvironmentProfile, on_delete=models.PROTECT, related_name="dry_runs")
    title = models.CharField(max_length=240)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    source_branch = models.CharField(max_length=160, blank=True)
    source_commit = models.CharField(max_length=80, blank=True)
    source_remote_redacted = models.CharField(max_length=500, blank=True)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="started_staging_dry_runs", null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    git_source_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    environment_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    production_settings_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    docker_build_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    collectstatic_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    migration_plan_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    healthcheck_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    smtp_sandbox_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    protected_media_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    backup_restore_drill_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    reverse_proxy_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    production_preflight_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    simulation_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    overall_summary = models.TextField(blank=True)
    warning_summary = models.TextField(blank=True)
    failure_summary = models.TextField(blank=True)
    evidence_archive = models.ForeignKey("StagingReleaseArtifact", on_delete=models.SET_NULL, related_name="evidenced_dry_runs", null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["dry_run_reference"]),
        ]

    def __str__(self):
        return f"{self.dry_run_reference} - {self.title}"


class StagingDeploymentStep(models.Model):
    class Category(models.TextChoices):
        GIT_SOURCE = "git_source", "Git Source"
        ENVIRONMENT = "environment", "Environment"
        PRODUCTION_SETTINGS = "production_settings", "Production Settings"
        DOCKER = "docker", "Docker"
        STATIC_FILES = "static_files", "Static Files"
        DATABASE = "database", "Database"
        MIGRATIONS = "migrations", "Migrations"
        HEALTHCHECK = "healthcheck", "Healthcheck"
        EMAIL = "email", "Email"
        PROTECTED_MEDIA = "protected_media", "Protected Media"
        BACKUP_RESTORE = "backup_restore", "Backup Restore"
        REVERSE_PROXY = "reverse_proxy", "Reverse Proxy"
        PRODUCTION_PREFLIGHT = "production_preflight", "Production Preflight"
        PRODUCTION_SIMULATION = "production_simulation", "Production Simulation"
        DOCUMENTATION = "documentation", "Documentation"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"
        NOT_APPLICABLE = "not_applicable", "Not Applicable"

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    dry_run = models.ForeignKey(StagingDeploymentDryRun, on_delete=models.CASCADE, related_name="steps")
    step_reference = models.CharField(max_length=100)
    sequence = models.PositiveIntegerField(default=0)
    category = models.CharField(max_length=40, choices=Category.choices, default=Category.OTHER)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    command_preview = models.CharField(max_length=300, blank=True)
    expected_result = models.TextField(blank=True)
    actual_result = models.TextField(blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_STARTED)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.INFO)
    checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="checked_staging_steps", null=True, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    remediation_hint = models.TextField(blank=True)
    evidence_reference = models.CharField(max_length=160, null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["dry_run", "sequence", "title"]
        constraints = [
            models.UniqueConstraint(fields=["dry_run", "step_reference"], name="unique_staging_dry_run_step_reference"),
        ]
        indexes = [
            models.Index(fields=["category", "status", "severity"]),
            models.Index(fields=["step_reference"]),
        ]

    def __str__(self):
        return f"{self.step_reference} - {self.title}"


class StagingReleaseArtifact(models.Model):
    class ArtifactType(models.TextChoices):
        SOURCE_MANIFEST = "source_manifest", "Source Manifest"
        DEPLOYMENT_BUNDLE_MANIFEST = "deployment_bundle_manifest", "Deployment Bundle Manifest"
        ENV_TEMPLATE_REPORT = "env_template_report", "Env Template Report"
        DOCKER_BUILD_REPORT = "docker_build_report", "Docker Build Report"
        COLLECTSTATIC_REPORT = "collectstatic_report", "Collectstatic Report"
        MIGRATION_PLAN_REPORT = "migration_plan_report", "Migration Plan Report"
        BACKUP_RESTORE_DRILL_REPORT = "backup_restore_drill_report", "Backup Restore Drill Report"
        REVERSE_PROXY_REPORT = "reverse_proxy_report", "Reverse Proxy Report"
        STAGING_EVIDENCE_ARCHIVE = "staging_evidence_archive", "Staging Evidence Archive"
        CUSTOM = "custom", "Custom"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        GENERATING = "generating", "Generating"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        DOWNLOADED = "downloaded", "Downloaded"
        ARCHIVED = "archived", "Archived"

    artifact_reference = models.CharField(max_length=100, unique=True)
    dry_run = models.ForeignKey(StagingDeploymentDryRun, on_delete=models.SET_NULL, related_name="artifacts", null=True, blank=True)
    title = models.CharField(max_length=240)
    artifact_type = models.CharField(max_length=60, choices=ArtifactType.choices, default=ArtifactType.CUSTOM)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    file = models.FileField(upload_to="protected/staging_artifacts/", null=True, blank=True)
    filename = models.CharField(max_length=255, blank=True)
    file_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    checksum_sha256 = models.CharField(max_length=128, null=True, blank=True)
    generated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="generated_staging_artifacts", null=True, blank=True)
    generated_at = models.DateTimeField(null=True, blank=True)
    downloaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="downloaded_staging_artifacts", null=True, blank=True)
    downloaded_at = models.DateTimeField(null=True, blank=True)
    manifest = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "artifact_type"]),
            models.Index(fields=["artifact_reference"]),
        ]

    def __str__(self):
        return f"{self.artifact_reference} - {self.title}"


class StagingDeploymentDecision(models.Model):
    class DecisionType(models.TextChoices):
        PROFILE_CREATED = "profile_created", "Profile Created"
        PROFILE_UPDATED = "profile_updated", "Profile Updated"
        DRY_RUN_CREATED = "dry_run_created", "Dry Run Created"
        DRY_RUN_STARTED = "dry_run_started", "Dry Run Started"
        DRY_RUN_PASSED = "dry_run_passed", "Dry Run Passed"
        DRY_RUN_FAILED = "dry_run_failed", "Dry Run Failed"
        DRY_RUN_CANCELLED = "dry_run_cancelled", "Dry Run Cancelled"
        STEP_PASSED = "step_passed", "Step Passed"
        STEP_WARNING = "step_warning", "Step Warning"
        STEP_FAILED = "step_failed", "Step Failed"
        ARTIFACT_GENERATED = "artifact_generated", "Artifact Generated"
        ARTIFACT_DOWNLOADED = "artifact_downloaded", "Artifact Downloaded"
        NOTE_ADDED = "note_added", "Note Added"

    staging_profile = models.ForeignKey(StagingEnvironmentProfile, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    dry_run = models.ForeignKey(StagingDeploymentDryRun, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    step = models.ForeignKey(StagingDeploymentStep, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    artifact = models.ForeignKey(StagingReleaseArtifact, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=60, choices=DecisionType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="staging_deployment_decisions", null=True, blank=True)
    previous_status = models.CharField(max_length=40, null=True, blank=True)
    new_status = models.CharField(max_length=40, null=True, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decision_date", "-created_at"]
        indexes = [
            models.Index(fields=["decision_type", "decision_date"]),
            models.Index(fields=["staging_profile", "decision_type"]),
            models.Index(fields=["dry_run", "decision_type"]),
            models.Index(fields=["artifact", "decision_type"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Staging deployment decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Staging deployment decisions cannot be deleted.")

    def __str__(self):
        subject = self.dry_run or self.staging_profile or self.artifact or self.created_at
        return f"{self.get_decision_type_display()} - {subject}"


class StagingReadinessBlocker(models.Model):
    class Source(models.TextChoices):
        GIT_SOURCE_HANDOFF = "git_source_handoff", "Git Source Handoff"
        PRODUCTION_PREFLIGHT = "production_preflight", "Production Preflight"
        PRODUCTION_SIMULATION = "production_simulation", "Production Simulation"
        STAGING_DRY_RUN = "staging_dry_run", "Staging Dry Run"
        BACKUP_RESTORE = "backup_restore", "Backup Restore"
        SIGNOFF_PACK = "signoff_pack", "Sign-Off Pack"
        LARGE_STATIC_ASSET = "large_static_asset", "Large Static Asset"
        PROTECTED_MEDIA = "protected_media", "Protected Media"
        SMTP = "smtp", "SMTP"
        REVERSE_PROXY = "reverse_proxy", "Reverse Proxy"
        ENVIRONMENT = "environment", "Environment"
        OTHER = "other", "Other"

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_PROGRESS = "in_progress", "In Progress"
        RESOLVED = "resolved", "Resolved"
        ACCEPTED_RISK = "accepted_risk", "Accepted Risk"
        DEFERRED = "deferred", "Deferred"
        NOT_APPLICABLE = "not_applicable", "Not Applicable"
        ARCHIVED = "archived", "Archived"

    blocker_reference = models.CharField(max_length=100, unique=True)
    source = models.CharField(max_length=40, choices=Source.choices, default=Source.OTHER)
    linked_staging_dry_run = models.ForeignKey(StagingDeploymentDryRun, on_delete=models.SET_NULL, related_name="readiness_blockers", null=True, blank=True)
    linked_production_preflight = models.ForeignKey(ProductionPreflightCheck, on_delete=models.SET_NULL, related_name="staging_readiness_blockers", null=True, blank=True)
    linked_production_simulation_run = models.ForeignKey(ProductionSimulationRun, on_delete=models.SET_NULL, related_name="staging_readiness_blockers", null=True, blank=True)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.WARNING)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.OPEN)
    remediation_plan = models.TextField(blank=True)
    remediation_result = models.TextField(blank=True)
    accepted_risk_reason = models.TextField(blank=True)
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="accepted_staging_readiness_blockers", null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="resolved_staging_readiness_blockers", null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    evidence_reference = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_staging_readiness_blockers", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["status", "severity", "-created_at"]
        indexes = [
            models.Index(fields=["source", "status", "severity"]),
            models.Index(fields=["blocker_reference"]),
            models.Index(fields=["status", "expires_at"]),
        ]

    @property
    def is_open_blocker(self):
        return self.status in {self.Status.OPEN, self.Status.IN_PROGRESS, self.Status.DEFERRED}

    @property
    def is_blocking_critical(self):
        return self.is_open_blocker and self.severity == self.Severity.CRITICAL

    def __str__(self):
        return f"{self.blocker_reference} - {self.title}"


class SourceHandoffSnapshot(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PASSED = "passed", "Passed"
        PASSED_WITH_WARNINGS = "passed_with_warnings", "Passed With Warnings"
        FAILED = "failed", "Failed"
        ARCHIVED = "archived", "Archived"

    class CheckStatus(models.TextChoices):
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"
        NOT_CHECKED = "not_checked", "Not Checked"

    snapshot_reference = models.CharField(max_length=100, unique=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    branch_name = models.CharField(max_length=160, blank=True)
    commit_hash = models.CharField(max_length=80, blank=True)
    remote_origin_redacted = models.CharField(max_length=500, blank=True)
    github_remote_detected = models.BooleanField(default=False)
    working_tree_clean = models.BooleanField(default=False)
    forbidden_tracked_files_count = models.PositiveIntegerField(default=0)
    forbidden_tracked_files_summary = models.TextField(blank=True)
    large_static_files_count = models.PositiveIntegerField(default=0)
    large_static_files_summary = models.TextField(blank=True)
    gitignore_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    dockerignore_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    env_examples_status = models.CharField(max_length=20, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    source_handoff_summary = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_source_handoff_snapshots", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["snapshot_reference"]),
        ]

    def __str__(self):
        return f"{self.snapshot_reference} - {self.get_status_display()}"


class StagingReadinessPack(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        GENERATING = "generating", "Generating"
        READY_FOR_REVIEW = "ready_for_review", "Ready For Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        FAILED = "failed", "Failed"
        ARCHIVED = "archived", "Archived"

    pack_reference = models.CharField(max_length=100, unique=True)
    title = models.CharField(max_length=240)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    latest_source_snapshot = models.ForeignKey(SourceHandoffSnapshot, on_delete=models.SET_NULL, related_name="readiness_packs", null=True, blank=True)
    latest_staging_dry_run = models.ForeignKey(StagingDeploymentDryRun, on_delete=models.SET_NULL, related_name="readiness_packs", null=True, blank=True)
    latest_production_preflight = models.ForeignKey(ProductionPreflightCheck, on_delete=models.SET_NULL, related_name="readiness_packs", null=True, blank=True)
    latest_production_simulation_run = models.ForeignKey(ProductionSimulationRun, on_delete=models.SET_NULL, related_name="readiness_packs", null=True, blank=True)
    latest_integrity_run = models.ForeignKey(IntegrityRun, on_delete=models.SET_NULL, related_name="staging_readiness_packs", null=True, blank=True)
    latest_remediation_signoff = models.ForeignKey(OperationalSignoffChecklist, on_delete=models.SET_NULL, related_name="staging_readiness_packs", null=True, blank=True)
    blocker_summary = models.TextField(blank=True)
    open_critical_count = models.PositiveIntegerField(default=0)
    open_high_count = models.PositiveIntegerField(default=0)
    accepted_risk_count = models.PositiveIntegerField(default=0)
    evidence_archive = models.FileField(upload_to="protected/staging_readiness/", null=True, blank=True)
    evidence_archive_filename = models.CharField(max_length=255, blank=True)
    evidence_archive_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    evidence_archive_checksum_sha256 = models.CharField(max_length=128, null=True, blank=True)
    generated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="generated_staging_readiness_packs", null=True, blank=True)
    generated_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_staging_readiness_packs", null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_staging_readiness_packs", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_staging_readiness_packs", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["pack_reference"]),
        ]

    def __str__(self):
        return f"{self.pack_reference} - {self.title}"


class StagingReadinessDecision(models.Model):
    class DecisionType(models.TextChoices):
        BLOCKER_CREATED = "blocker_created", "Blocker Created"
        BLOCKER_RESOLVED = "blocker_resolved", "Blocker Resolved"
        BLOCKER_ACCEPTED_RISK = "blocker_accepted_risk", "Blocker Accepted Risk"
        BLOCKER_DEFERRED = "blocker_deferred", "Blocker Deferred"
        SOURCE_SNAPSHOT_CREATED = "source_snapshot_created", "Source Snapshot Created"
        READINESS_PACK_CREATED = "readiness_pack_created", "Readiness Pack Created"
        READINESS_PACK_GENERATED = "readiness_pack_generated", "Readiness Pack Generated"
        READINESS_PACK_APPROVED = "readiness_pack_approved", "Readiness Pack Approved"
        READINESS_PACK_REJECTED = "readiness_pack_rejected", "Readiness Pack Rejected"
        EVIDENCE_ARCHIVE_GENERATED = "evidence_archive_generated", "Evidence Archive Generated"
        EVIDENCE_ARCHIVE_DOWNLOADED = "evidence_archive_downloaded", "Evidence Archive Downloaded"
        NOTE_ADDED = "note_added", "Note Added"

    blocker = models.ForeignKey(StagingReadinessBlocker, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    source_snapshot = models.ForeignKey(SourceHandoffSnapshot, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    readiness_pack = models.ForeignKey(StagingReadinessPack, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="staging_readiness_decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=60, choices=DecisionType.choices)
    previous_status = models.CharField(max_length=40, null=True, blank=True)
    new_status = models.CharField(max_length=40, null=True, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decision_date", "-created_at"]
        indexes = [
            models.Index(fields=["decision_type", "decision_date"]),
            models.Index(fields=["blocker", "decision_type"]),
            models.Index(fields=["source_snapshot", "decision_type"]),
            models.Index(fields=["readiness_pack", "decision_type"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Staging readiness decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Staging readiness decisions cannot be deleted.")

    def __str__(self):
        subject = self.blocker or self.source_snapshot or self.readiness_pack or self.created_at
        return f"{self.get_decision_type_display()} - {subject}"


class ReadinessBlockerClosurePlan(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_PROGRESS = "in_progress", "In Progress"
        READY_FOR_REVIEW = "ready_for_review", "Ready For Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    class TargetGate(models.TextChoices):
        STAGING_READINESS = "staging_readiness", "Staging Readiness"
        STAGING_DEPLOYMENT = "staging_deployment", "Staging Deployment"
        PRODUCTION_PREFLIGHT = "production_preflight", "Production Preflight"
        PRODUCTION_SIMULATION = "production_simulation", "Production Simulation"
        CUSTOM = "custom", "Custom"

    plan_reference = models.CharField(max_length=100, unique=True)
    title = models.CharField(max_length=240)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    target_gate = models.CharField(max_length=40, choices=TargetGate.choices, default=TargetGate.STAGING_READINESS)
    open_critical_at_start = models.PositiveIntegerField(default=0)
    open_high_at_start = models.PositiveIntegerField(default=0)
    open_total_at_start = models.PositiveIntegerField(default=0)
    resolved_count = models.PositiveIntegerField(default=0)
    accepted_risk_count = models.PositiveIntegerField(default=0)
    deferred_count = models.PositiveIntegerField(default=0)
    not_applicable_count = models.PositiveIntegerField(default=0)
    remaining_critical_count = models.PositiveIntegerField(default=0)
    remaining_high_count = models.PositiveIntegerField(default=0)
    remaining_total_count = models.PositiveIntegerField(default=0)
    latest_readiness_pack = models.ForeignKey(StagingReadinessPack, on_delete=models.SET_NULL, related_name="closure_plans", null=True, blank=True)
    evidence_archive = models.FileField(upload_to="protected/readiness_closure/", null=True, blank=True)
    evidence_archive_filename = models.CharField(max_length=255, blank=True)
    evidence_archive_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    evidence_archive_checksum_sha256 = models.CharField(max_length=128, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_readiness_closure_plans", null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reviewed_readiness_closure_plans", null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_readiness_closure_plans", null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_readiness_closure_plans", null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["target_gate", "status"]),
            models.Index(fields=["plan_reference"]),
        ]

    def __str__(self):
        return f"{self.plan_reference} - {self.title}"


class ReadinessBlockerClosureItem(models.Model):
    class HandlingMode(models.TextChoices):
        RESOLVE = "resolve", "Resolve"
        ACCEPT_RISK = "accept_risk", "Accept Risk"
        DEFER = "defer", "Defer"
        MARK_NOT_APPLICABLE = "mark_not_applicable", "Mark Not Applicable"
        MONITOR_ONLY = "monitor_only", "Monitor Only"

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    closure_plan = models.ForeignKey(ReadinessBlockerClosurePlan, on_delete=models.CASCADE, related_name="items")
    blocker = models.ForeignKey(StagingReadinessBlocker, on_delete=models.PROTECT, related_name="closure_items")
    item_reference = models.CharField(max_length=100, unique=True)
    blocker_reference_snapshot = models.CharField(max_length=100)
    starting_status = models.CharField(max_length=30)
    starting_severity = models.CharField(max_length=20)
    handling_mode = models.CharField(max_length=30, choices=HandlingMode.choices, default=HandlingMode.RESOLVE)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_STARTED)
    proposed_action = models.TextField(blank=True)
    action_result = models.TextField(blank=True)
    evidence_reference = models.CharField(max_length=255, null=True, blank=True)
    accepted_risk_reason = models.TextField(blank=True)
    accepted_risk_expires_at = models.DateTimeField(null=True, blank=True)
    deferred_to_milestone = models.CharField(max_length=80, null=True, blank=True)
    not_applicable_reason = models.TextField(blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="completed_readiness_closure_items", null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["closure_plan", "starting_severity", "blocker_reference_snapshot"]
        indexes = [
            models.Index(fields=["closure_plan", "status"]),
            models.Index(fields=["blocker", "status"]),
            models.Index(fields=["item_reference"]),
            models.Index(fields=["handling_mode", "status"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["closure_plan", "blocker"], name="unique_readiness_closure_plan_blocker"),
        ]

    def __str__(self):
        return f"{self.item_reference} - {self.blocker_reference_snapshot}"


class ReadinessGoNoGoApproval(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        APPROVED_GO = "approved_go", "Approved Go"
        APPROVED_WITH_CONDITIONS = "approved_with_conditions", "Approved With Conditions"
        REJECTED_NO_GO = "rejected_no_go", "Rejected No-Go"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    class ApprovalScope(models.TextChoices):
        STAGING_READINESS_ONLY = "staging_readiness_only", "Staging Readiness Only"
        REAL_STAGING_DEPLOYMENT_PREPARATION = "real_staging_deployment_preparation", "Real Staging Deployment Preparation"
        STAGING_VPS_DEPLOYMENT_CANDIDATE = "staging_vps_deployment_candidate", "Staging VPS Deployment Candidate"
        CUSTOM = "custom", "Custom"

    class GateStatus(models.TextChoices):
        NOT_RUN = "not_run", "Not Run"
        PASSED = "passed", "Passed"
        PASSED_WITH_WARNINGS = "passed_with_warnings", "Passed With Warnings"
        FAILED = "failed", "Failed"

    approval_reference = models.CharField(max_length=100, unique=True)
    title = models.CharField(max_length=240)
    status = models.CharField(max_length=40, choices=Status.choices, default=Status.DRAFT)
    approval_scope = models.CharField(max_length=60, choices=ApprovalScope.choices, default=ApprovalScope.STAGING_READINESS_ONLY)
    closure_plan = models.ForeignKey(ReadinessBlockerClosurePlan, on_delete=models.SET_NULL, related_name="go_no_go_approvals", null=True, blank=True)
    readiness_pack = models.ForeignKey(StagingReadinessPack, on_delete=models.SET_NULL, related_name="closure_go_no_go_approvals", null=True, blank=True)
    latest_source_snapshot = models.ForeignKey(SourceHandoffSnapshot, on_delete=models.SET_NULL, related_name="closure_go_no_go_approvals", null=True, blank=True)
    latest_production_preflight = models.ForeignKey(ProductionPreflightCheck, on_delete=models.SET_NULL, related_name="closure_go_no_go_approvals", null=True, blank=True)
    latest_production_simulation_run = models.ForeignKey(ProductionSimulationRun, on_delete=models.SET_NULL, related_name="closure_go_no_go_approvals", null=True, blank=True)
    latest_staging_dry_run = models.ForeignKey(StagingDeploymentDryRun, on_delete=models.SET_NULL, related_name="closure_go_no_go_approvals", null=True, blank=True)
    gate_status_at_submission = models.CharField(max_length=30, choices=GateStatus.choices, default=GateStatus.NOT_RUN)
    open_critical_count = models.PositiveIntegerField(default=0)
    open_high_count = models.PositiveIntegerField(default=0)
    accepted_risk_count = models.PositiveIntegerField(default=0)
    conditions = models.TextField(blank=True)
    blockers_summary = models.TextField(blank=True)
    accepted_risks_summary = models.TextField(blank=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="submitted_readiness_go_no_go_approvals", null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_readiness_go_no_go_approvals", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_readiness_go_no_go_approvals", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_readiness_go_no_go_approvals", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["approval_scope", "status"]),
            models.Index(fields=["approval_reference"]),
        ]

    def __str__(self):
        return f"{self.approval_reference} - {self.title}"


class ReadinessClosureDecision(models.Model):
    class DecisionType(models.TextChoices):
        CLOSURE_PLAN_CREATED = "closure_plan_created", "Closure Plan Created"
        CLOSURE_PLAN_STARTED = "closure_plan_started", "Closure Plan Started"
        CLOSURE_ITEM_CREATED = "closure_item_created", "Closure Item Created"
        CLOSURE_ITEM_COMPLETED = "closure_item_completed", "Closure Item Completed"
        BLOCKER_RESOLVED = "blocker_resolved", "Blocker Resolved"
        BLOCKER_ACCEPTED_RISK = "blocker_accepted_risk", "Blocker Accepted Risk"
        BLOCKER_DEFERRED = "blocker_deferred", "Blocker Deferred"
        BLOCKER_MARKED_NOT_APPLICABLE = "blocker_marked_not_applicable", "Blocker Marked Not Applicable"
        CLOSURE_PLAN_READY_FOR_REVIEW = "closure_plan_ready_for_review", "Closure Plan Ready For Review"
        CLOSURE_PLAN_APPROVED = "closure_plan_approved", "Closure Plan Approved"
        CLOSURE_PLAN_REJECTED = "closure_plan_rejected", "Closure Plan Rejected"
        READINESS_GATE_RERUN = "readiness_gate_rerun", "Readiness Gate Rerun"
        READINESS_PACK_REGENERATED = "readiness_pack_regenerated", "Readiness Pack Regenerated"
        GO_NO_GO_CREATED = "go_no_go_created", "Go/No-Go Created"
        GO_NO_GO_SUBMITTED = "go_no_go_submitted", "Go/No-Go Submitted"
        GO_NO_GO_APPROVED = "go_no_go_approved", "Go/No-Go Approved"
        GO_NO_GO_APPROVED_WITH_CONDITIONS = "go_no_go_approved_with_conditions", "Go/No-Go Approved With Conditions"
        GO_NO_GO_REJECTED = "go_no_go_rejected", "Go/No-Go Rejected"
        EVIDENCE_ARCHIVE_GENERATED = "evidence_archive_generated", "Evidence Archive Generated"
        EVIDENCE_ARCHIVE_DOWNLOADED = "evidence_archive_downloaded", "Evidence Archive Downloaded"
        NOTE_ADDED = "note_added", "Note Added"

    closure_plan = models.ForeignKey(ReadinessBlockerClosurePlan, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    closure_item = models.ForeignKey(ReadinessBlockerClosureItem, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    blocker = models.ForeignKey(StagingReadinessBlocker, on_delete=models.SET_NULL, related_name="closure_decisions", null=True, blank=True)
    readiness_pack = models.ForeignKey(StagingReadinessPack, on_delete=models.SET_NULL, related_name="closure_decisions", null=True, blank=True)
    go_no_go_approval = models.ForeignKey(ReadinessGoNoGoApproval, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="readiness_closure_decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=60, choices=DecisionType.choices)
    previous_status = models.CharField(max_length=40, null=True, blank=True)
    new_status = models.CharField(max_length=40, null=True, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decision_date", "-created_at"]
        indexes = [
            models.Index(fields=["decision_type", "decision_date"]),
            models.Index(fields=["closure_plan", "decision_type"]),
            models.Index(fields=["closure_item", "decision_type"]),
            models.Index(fields=["blocker", "decision_type"]),
            models.Index(fields=["go_no_go_approval", "decision_type"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Readiness closure decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Readiness closure decisions cannot be deleted.")

    def __str__(self):
        subject = self.closure_plan or self.closure_item or self.blocker or self.go_no_go_approval or self.created_at
        return f"{self.get_decision_type_display()} - {subject}"


class StagingServerProfile(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        READY_FOR_REHEARSAL = "ready_for_rehearsal", "Ready For Rehearsal"
        REMOTE_PREFLIGHT_PASSED = "remote_preflight_passed", "Remote Preflight Passed"
        DEPLOYMENT_REHEARSED = "deployment_rehearsed", "Deployment Rehearsed"
        FAILED = "failed", "Failed"
        ARCHIVED = "archived", "Archived"

    class EnvironmentType(models.TextChoices):
        LOCAL_REHEARSAL = "local_rehearsal", "Local Rehearsal"
        STAGING_VPS = "staging_vps", "Staging VPS"
        STAGING_VPS_PLANNED = "staging_vps_planned", "Staging VPS Planned"
        STAGING_MANUAL = "staging_manual", "Staging Manual"
        CUSTOM = "custom", "Custom"

    class ReverseProxyType(models.TextChoices):
        CADDY = "caddy", "Caddy"
        NGINX = "nginx", "Nginx"
        NONE = "none", "None"
        OTHER = "other", "Other"

    class DatabaseMode(models.TextChoices):
        DOCKER_POSTGRES = "docker_postgres", "Docker PostgreSQL"
        MANAGED_POSTGRES = "managed_postgres", "Managed PostgreSQL"
        LOCAL_REHEARSAL = "local_rehearsal", "Local Rehearsal"
        UNKNOWN = "unknown", "Unknown"

    class SmtpMode(models.TextChoices):
        SANDBOX = "sandbox", "Sandbox"
        REAL_SMTP_STAGING = "real_smtp_staging", "Real SMTP Staging"
        CONSOLE_INVALID = "console_invalid", "Console Invalid"
        NOT_CONFIGURED = "not_configured", "Not Configured"

    class ProtectedMediaMode(models.TextChoices):
        DOCKER_VOLUME = "docker_volume", "Docker Volume"
        BIND_MOUNT = "bind_mount", "Bind Mount"
        MANAGED_STORAGE_FUTURE = "managed_storage_future", "Managed Storage Future"
        LOCAL_REHEARSAL = "local_rehearsal", "Local Rehearsal"

    class BackupMode(models.TextChoices):
        LOCAL_VOLUME = "local_volume", "Local Volume"
        SERVER_FILESYSTEM = "server_filesystem", "Server Filesystem"
        OBJECT_STORAGE_FUTURE = "object_storage_future", "Object Storage Future"
        MANUAL = "manual", "Manual"
        NOT_CONFIGURED = "not_configured", "Not Configured"

    profile_reference = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=180, unique=True)
    status = models.CharField(max_length=40, choices=Status.choices, default=Status.DRAFT)
    environment_type = models.CharField(max_length=40, choices=EnvironmentType.choices, default=EnvironmentType.LOCAL_REHEARSAL)
    github_repo_url_redacted = models.CharField(max_length=500, blank=True)
    branch_name = models.CharField(max_length=160, default="main")
    expected_commit_hash = models.CharField(max_length=80, null=True, blank=True)
    staging_domain_placeholder = models.CharField(max_length=255, blank=True)
    staging_base_url = models.URLField(max_length=500, null=True, blank=True)
    server_host_redacted = models.CharField(max_length=255, null=True, blank=True)
    ssh_user_redacted = models.CharField(max_length=120, null=True, blank=True)
    ssh_port = models.PositiveIntegerField(null=True, blank=True)
    remote_app_path = models.CharField(max_length=500, null=True, blank=True)
    reverse_proxy_type = models.CharField(max_length=20, choices=ReverseProxyType.choices, default=ReverseProxyType.CADDY)
    database_mode = models.CharField(max_length=40, choices=DatabaseMode.choices, default=DatabaseMode.LOCAL_REHEARSAL)
    smtp_mode = models.CharField(max_length=40, choices=SmtpMode.choices, default=SmtpMode.SANDBOX)
    protected_media_mode = models.CharField(max_length=40, choices=ProtectedMediaMode.choices, default=ProtectedMediaMode.LOCAL_REHEARSAL)
    backup_mode = models.CharField(max_length=40, choices=BackupMode.choices, default=BackupMode.LOCAL_VOLUME)
    https_expected = models.BooleanField(default=True)
    external_users_allowed = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_staging_server_profiles", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["profile_reference"]),
            models.Index(fields=["environment_type", "status"]),
            models.Index(fields=["external_users_allowed"]),
        ]

    def clean(self):
        sensitive_fragments = ["PRIVATE KEY", "BEGIN OPENSSH", "PASSWORD=", "SECRET_KEY=", "TOKEN=", "DATABASE_URL=", "EMAIL_HOST_PASSWORD"]
        values = [
            self.github_repo_url_redacted,
            self.server_host_redacted,
            self.ssh_user_redacted,
            self.remote_app_path,
            self.notes,
        ]
        combined = "\n".join(str(value or "") for value in values).upper()
        if any(fragment in combined for fragment in sensitive_fragments):
            raise ValidationError("Staging server profiles must store redacted summaries only, not secrets or private keys.")
        if self.external_users_allowed:
            raise ValidationError({"external_users_allowed": "Milestone 30 does not permit external users."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.profile_reference} - {self.name}"


class StagingDeploymentRehearsal(models.Model):
    class Mode(models.TextChoices):
        PLAN_ONLY = "plan_only", "Plan Only"
        LOCAL_REHEARSAL = "local_rehearsal", "Local Rehearsal"
        REMOTE_PREFLIGHT_ONLY = "remote_preflight_only", "Remote Preflight Only"
        MANUAL_REMOTE_REHEARSAL_RECORD = "manual_remote_rehearsal_record", "Manual Remote Rehearsal Record"
        CONTROLLED_REMOTE_REHEARSAL = "controlled_remote_rehearsal", "Controlled Remote Rehearsal"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PLANNED = "planned", "Planned"
        RUNNING = "running", "Running"
        PASSED = "passed", "Passed"
        PASSED_WITH_WARNINGS = "passed_with_warnings", "Passed With Warnings"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    class CheckStatus(models.TextChoices):
        NOT_CHECKED = "not_checked", "Not Checked"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"

    rehearsal_reference = models.CharField(max_length=100, unique=True)
    staging_server_profile = models.ForeignKey(StagingServerProfile, on_delete=models.PROTECT, related_name="rehearsals")
    title = models.CharField(max_length=240)
    mode = models.CharField(max_length=50, choices=Mode.choices, default=Mode.PLAN_ONLY)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    source_branch = models.CharField(max_length=160, blank=True)
    source_commit = models.CharField(max_length=80, blank=True)
    source_remote_redacted = models.CharField(max_length=500, blank=True)
    execute_remote = models.BooleanField(default=False)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="started_staging_activation_rehearsals", null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    source_handoff_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    env_file_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    docker_compose_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    build_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    migration_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    collectstatic_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    reverse_proxy_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    https_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    healthcheck_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    smtp_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    protected_media_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    backup_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    restore_drill_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    smoke_test_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    accepted_risk_review_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    overall_summary = models.TextField(blank=True)
    warning_summary = models.TextField(blank=True)
    failure_summary = models.TextField(blank=True)
    evidence_archive = models.FileField(upload_to="protected/staging_activation/", null=True, blank=True)
    evidence_archive_filename = models.CharField(max_length=255, blank=True)
    evidence_archive_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    evidence_archive_checksum_sha256 = models.CharField(max_length=128, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["rehearsal_reference"]),
            models.Index(fields=["mode", "status"]),
            models.Index(fields=["staging_server_profile", "status"]),
        ]

    def __str__(self):
        return f"{self.rehearsal_reference} - {self.title}"


class StagingDeploymentRehearsalStep(models.Model):
    class Category(models.TextChoices):
        SOURCE_HANDOFF = "source_handoff", "Source Handoff"
        SERVER_ACCESS = "server_access", "Server Access"
        ENVIRONMENT_FILE = "environment_file", "Environment File"
        DOCKER = "docker", "Docker"
        DATABASE = "database", "Database"
        MIGRATIONS = "migrations", "Migrations"
        STATIC_FILES = "static_files", "Static Files"
        REVERSE_PROXY = "reverse_proxy", "Reverse Proxy"
        HTTPS = "https", "HTTPS"
        HEALTHCHECK = "healthcheck", "Healthcheck"
        SMTP = "smtp", "SMTP"
        PROTECTED_MEDIA = "protected_media", "Protected Media"
        BACKUP = "backup", "Backup"
        RESTORE_DRILL = "restore_drill", "Restore Drill"
        SMOKE_TESTS = "smoke_tests", "Smoke Tests"
        SECURITY = "security", "Security"
        ACCEPTED_RISKS = "accepted_risks", "Accepted Risks"
        ROLLBACK = "rollback", "Rollback"
        DOCUMENTATION = "documentation", "Documentation"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"
        NOT_APPLICABLE = "not_applicable", "Not Applicable"

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    rehearsal = models.ForeignKey(StagingDeploymentRehearsal, on_delete=models.CASCADE, related_name="steps")
    step_reference = models.CharField(max_length=100, unique=True)
    sequence = models.PositiveIntegerField()
    category = models.CharField(max_length=40, choices=Category.choices)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    command_preview = models.TextField(blank=True)
    expected_result = models.TextField(blank=True)
    actual_result = models.TextField(blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_STARTED)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.INFO)
    requires_manual_execution = models.BooleanField(default=True)
    remote_execution_allowed = models.BooleanField(default=False)
    checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="checked_staging_activation_steps", null=True, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    remediation_hint = models.TextField(blank=True)
    evidence_reference = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["rehearsal", "sequence", "id"]
        constraints = [
            models.UniqueConstraint(fields=["rehearsal", "sequence"], name="unique_staging_activation_step_sequence"),
        ]
        indexes = [
            models.Index(fields=["rehearsal", "status", "severity"]),
            models.Index(fields=["category", "status"]),
            models.Index(fields=["step_reference"]),
        ]

    def __str__(self):
        return f"{self.step_reference} - {self.title}"


class StagingRemoteEnvironmentCheck(models.Model):
    class CheckMode(models.TextChoices):
        PLAN_ONLY = "plan_only", "Plan Only"
        LOCAL_REHEARSAL = "local_rehearsal", "Local Rehearsal"
        MANUAL_REMOTE = "manual_remote", "Manual Remote"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        RUNNING = "running", "Running"
        PASSED = "passed", "Passed"
        PASSED_WITH_WARNINGS = "passed_with_warnings", "Passed With Warnings"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    class CheckStatus(models.TextChoices):
        NOT_CHECKED = "not_checked", "Not Checked"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"

    check_reference = models.CharField(max_length=100, unique=True)
    staging_server_profile = models.ForeignKey(StagingServerProfile, on_delete=models.PROTECT, related_name="remote_checks")
    rehearsal = models.ForeignKey(StagingDeploymentRehearsal, on_delete=models.SET_NULL, related_name="remote_checks", null=True, blank=True)
    check_mode = models.CharField(max_length=40, choices=CheckMode.choices, default=CheckMode.PLAN_ONLY)
    execute_remote = models.BooleanField(default=False)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    connection_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    git_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    docker_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    compose_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    disk_space_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    env_file_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    firewall_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    reverse_proxy_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    overall_summary = models.TextField(blank=True)
    safe_command_preview = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_staging_remote_checks", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["check_reference"]),
            models.Index(fields=["staging_server_profile", "status"]),
        ]

    def __str__(self):
        return f"{self.check_reference} - {self.get_status_display()}"


class StagingSmokeTestRun(models.Model):
    class RunMode(models.TextChoices):
        LOCAL = "local", "Local"
        STAGING_URL = "staging_url", "Staging URL"
        PLAN_ONLY = "plan_only", "Plan Only"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        RUNNING = "running", "Running"
        PASSED = "passed", "Passed"
        PASSED_WITH_WARNINGS = "passed_with_warnings", "Passed With Warnings"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    class CheckStatus(models.TextChoices):
        NOT_CHECKED = "not_checked", "Not Checked"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"

    smoke_reference = models.CharField(max_length=100, unique=True)
    rehearsal = models.ForeignKey(StagingDeploymentRehearsal, on_delete=models.SET_NULL, related_name="smoke_tests", null=True, blank=True)
    base_url = models.URLField(max_length=500, blank=True)
    run_mode = models.CharField(max_length=40, choices=RunMode.choices, default=RunMode.LOCAL)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    health_url_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    login_page_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    static_assets_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    csrf_cookie_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    secure_cookie_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    protected_media_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    admin_access_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    member_blocking_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    overall_summary = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_staging_smoke_tests", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["smoke_reference"]),
            models.Index(fields=["rehearsal", "status"]),
        ]

    def __str__(self):
        return f"{self.smoke_reference} - {self.get_status_display()}"


class StagingBackupRestoreDrill(models.Model):
    class DrillMode(models.TextChoices):
        PLAN_ONLY = "plan_only", "Plan Only"
        LOCAL_REHEARSAL = "local_rehearsal", "Local Rehearsal"
        STAGING_CLONE = "staging_clone", "Staging Clone"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        RUNNING = "running", "Running"
        PASSED = "passed", "Passed"
        PASSED_WITH_WARNINGS = "passed_with_warnings", "Passed With Warnings"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    class CheckStatus(models.TextChoices):
        NOT_CHECKED = "not_checked", "Not Checked"
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"

    class RestoreTarget(models.TextChoices):
        DISPOSABLE_DATABASE = "disposable_database", "Disposable Database"
        LOCAL_REHEARSAL_DATABASE = "local_rehearsal_database", "Local Rehearsal Database"
        STAGING_CLONE_DATABASE = "staging_clone_database", "Staging Clone Database"
        NOT_CONFIGURED = "not_configured", "Not Configured"

    drill_reference = models.CharField(max_length=100, unique=True)
    rehearsal = models.ForeignKey(StagingDeploymentRehearsal, on_delete=models.SET_NULL, related_name="backup_restore_drills", null=True, blank=True)
    drill_mode = models.CharField(max_length=40, choices=DrillMode.choices, default=DrillMode.PLAN_ONLY)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    backup_created_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    backup_verified_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    restore_target = models.CharField(max_length=40, choices=RestoreTarget.choices, default=RestoreTarget.NOT_CONFIGURED)
    restore_dry_run_status = models.CharField(max_length=30, choices=CheckStatus.choices, default=CheckStatus.NOT_CHECKED)
    destructive_restore_used = models.BooleanField(default=False)
    backup_reference = models.CharField(max_length=120, null=True, blank=True)
    checksum_sha256 = models.CharField(max_length=128, null=True, blank=True)
    evidence_reference = models.CharField(max_length=255, null=True, blank=True)
    overall_summary = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_staging_backup_drills", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["drill_reference"]),
            models.Index(fields=["rehearsal", "status"]),
            models.Index(fields=["restore_target", "status"]),
        ]

    def clean(self):
        if self.destructive_restore_used:
            raise ValidationError({"destructive_restore_used": "Milestone 30 restore drills must not use destructive restore."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.drill_reference} - {self.get_status_display()}"


class StagingDeploymentApproval(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        APPROVED_FOR_STAGING = "approved_for_staging", "Approved For Staging"
        APPROVED_WITH_CONDITIONS = "approved_with_conditions", "Approved With Conditions"
        REJECTED_NO_GO = "rejected_no_go", "Rejected No-Go"
        CANCELLED = "cancelled", "Cancelled"
        ARCHIVED = "archived", "Archived"

    class ApprovalScope(models.TextChoices):
        STAGING_VPS_REHEARSAL = "staging_vps_rehearsal", "Staging VPS Rehearsal"
        STAGING_ENVIRONMENT_ACTIVATION = "staging_environment_activation", "Staging Environment Activation"
        STAGING_VALIDATION_ONLY = "staging_validation_only", "Staging Validation Only"
        CUSTOM = "custom", "Custom"

    approval_reference = models.CharField(max_length=100, unique=True)
    rehearsal = models.ForeignKey(StagingDeploymentRehearsal, on_delete=models.PROTECT, related_name="approvals")
    title = models.CharField(max_length=240, default="Staging Activation Go/No-Go")
    status = models.CharField(max_length=40, choices=Status.choices, default=Status.DRAFT)
    approval_scope = models.CharField(max_length=60, choices=ApprovalScope.choices, default=ApprovalScope.STAGING_VALIDATION_ONLY)
    open_critical_count = models.PositiveIntegerField(default=0)
    open_high_count = models.PositiveIntegerField(default=0)
    accepted_risk_count = models.PositiveIntegerField(default=0)
    expired_accepted_risk_count = models.PositiveIntegerField(default=0)
    external_users_allowed = models.BooleanField(default=False)
    conditions = models.TextField(blank=True)
    blockers_summary = models.TextField(blank=True)
    accepted_risks_summary = models.TextField(blank=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="submitted_staging_activation_approvals", null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_staging_activation_approvals", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="rejected_staging_activation_approvals", null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_staging_activation_approvals", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["approval_reference"]),
            models.Index(fields=["status", "approval_scope"]),
            models.Index(fields=["rehearsal", "status"]),
        ]

    def __str__(self):
        return f"{self.approval_reference} - {self.get_status_display()}"


class StagingDeploymentRehearsalDecision(models.Model):
    class DecisionType(models.TextChoices):
        SERVER_PROFILE_CREATED = "server_profile_created", "Server Profile Created"
        SERVER_PROFILE_UPDATED = "server_profile_updated", "Server Profile Updated"
        REHEARSAL_CREATED = "rehearsal_created", "Rehearsal Created"
        REHEARSAL_STARTED = "rehearsal_started", "Rehearsal Started"
        REHEARSAL_PASSED = "rehearsal_passed", "Rehearsal Passed"
        REHEARSAL_WARNING = "rehearsal_warning", "Rehearsal Warning"
        REHEARSAL_FAILED = "rehearsal_failed", "Rehearsal Failed"
        STEP_PASSED = "step_passed", "Step Passed"
        STEP_WARNING = "step_warning", "Step Warning"
        STEP_FAILED = "step_failed", "Step Failed"
        REMOTE_CHECK_CREATED = "remote_check_created", "Remote Check Created"
        REMOTE_CHECK_COMPLETED = "remote_check_completed", "Remote Check Completed"
        SMOKE_TEST_CREATED = "smoke_test_created", "Smoke Test Created"
        SMOKE_TEST_COMPLETED = "smoke_test_completed", "Smoke Test Completed"
        BACKUP_RESTORE_DRILL_CREATED = "backup_restore_drill_created", "Backup Restore Drill Created"
        BACKUP_RESTORE_DRILL_COMPLETED = "backup_restore_drill_completed", "Backup Restore Drill Completed"
        APPROVAL_CREATED = "approval_created", "Approval Created"
        APPROVAL_SUBMITTED = "approval_submitted", "Approval Submitted"
        APPROVAL_APPROVED = "approval_approved", "Approval Approved"
        APPROVAL_APPROVED_WITH_CONDITIONS = "approval_approved_with_conditions", "Approval Approved With Conditions"
        APPROVAL_REJECTED = "approval_rejected", "Approval Rejected"
        EVIDENCE_ARCHIVE_GENERATED = "evidence_archive_generated", "Evidence Archive Generated"
        EVIDENCE_ARCHIVE_DOWNLOADED = "evidence_archive_downloaded", "Evidence Archive Downloaded"
        NOTE_ADDED = "note_added", "Note Added"

    server_profile = models.ForeignKey(StagingServerProfile, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    rehearsal = models.ForeignKey(StagingDeploymentRehearsal, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    step = models.ForeignKey(StagingDeploymentRehearsalStep, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    remote_check = models.ForeignKey(StagingRemoteEnvironmentCheck, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    smoke_test = models.ForeignKey(StagingSmokeTestRun, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    backup_restore_drill = models.ForeignKey(StagingBackupRestoreDrill, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    approval = models.ForeignKey(StagingDeploymentApproval, on_delete=models.SET_NULL, related_name="decisions", null=True, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="staging_activation_decisions", null=True, blank=True)
    decision_type = models.CharField(max_length=80, choices=DecisionType.choices)
    previous_status = models.CharField(max_length=40, null=True, blank=True)
    new_status = models.CharField(max_length=40, null=True, blank=True)
    decision_date = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decision_date", "-created_at"]
        indexes = [
            models.Index(fields=["decision_type", "decision_date"]),
            models.Index(fields=["server_profile", "decision_type"]),
            models.Index(fields=["rehearsal", "decision_type"]),
            models.Index(fields=["step", "decision_type"]),
            models.Index(fields=["approval", "decision_type"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Staging rehearsal decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Staging rehearsal decisions cannot be deleted.")

    def __str__(self):
        subject = self.rehearsal or self.server_profile or self.approval or self.created_at
        return f"{self.get_decision_type_display()} - {subject}"


class LocalHostingProfile(models.Model):
    class AccessMethod(models.TextChoices):
        CLOUDFLARE_TUNNEL_ACCESS = "cloudflare_tunnel_access", "Cloudflare Tunnel + Access"
        LOCAL_ONLY = "local_only", "Local Only"

    class DockerMode(models.TextChoices):
        DOCKER_COMPOSE = "docker_compose", "Docker Compose"
        LOCAL_DEVELOPMENT = "local_development", "Local Development"

    class DatabaseMode(models.TextChoices):
        POSTGRESQL_DOCKER = "postgresql_docker", "PostgreSQL Docker"
        SQLITE_SMOKE = "sqlite_smoke", "SQLite Smoke"
        OTHER = "other", "Other"

    profile_reference = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=200, default="Local Cloudflare Access Window Profile")
    hostname = models.CharField(max_length=255, default="portal.firstprincipalfund.co.uk")
    local_service_url = models.URLField(max_length=500, default="http://localhost:8000")
    tunnel_name = models.CharField(max_length=200, default="fpf-local-access-window")
    access_application_name = models.CharField(max_length=255, default="First Principal Fund Portal")
    access_method = models.CharField(max_length=60, choices=AccessMethod.choices, default=AccessMethod.CLOUDFLARE_TUNNEL_ACCESS)
    reverse_proxy_mode = models.CharField(max_length=120, blank=True)
    local_machine_label = models.CharField(max_length=160, blank=True)
    operating_system_label = models.CharField(max_length=160, blank=True)
    docker_mode = models.CharField(max_length=60, choices=DockerMode.choices, default=DockerMode.DOCKER_COMPOSE)
    database_mode = models.CharField(max_length=60, choices=DatabaseMode.choices, default=DatabaseMode.POSTGRESQL_DOCKER)
    protected_media_mode = models.CharField(max_length=160, default="protected_django_routes")
    backup_mode = models.CharField(max_length=160, default="local_manual_backup")
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_local_hosting_profiles", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_active", "-created_at"]
        indexes = [
            models.Index(fields=["profile_reference"]),
            models.Index(fields=["hostname", "is_active"]),
        ]

    def clean(self):
        text = "\n".join(
            [
                self.hostname or "",
                self.local_service_url or "",
                self.tunnel_name or "",
                self.access_application_name or "",
                self.notes or "",
            ]
        ).lower()
        if any(token in text for token in ["token=", "secret=", "password=", "private key", "cert.pem", "credentials-file"]):
            raise ValidationError("Local hosting profiles must store labels and placeholders only, not Cloudflare secrets or credentials.")

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.profile_reference} - {self.name}"


class CloudflareAccessEvidence(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        VERIFIED = "verified", "Verified"
        NEEDS_REVIEW = "needs_review", "Needs Review"
        EXPIRED = "expired", "Expired"
        REJECTED = "rejected", "Rejected"

    evidence_reference = models.CharField(max_length=100, unique=True)
    profile = models.ForeignKey(LocalHostingProfile, on_delete=models.PROTECT, related_name="access_evidence")
    application_name = models.CharField(max_length=255, default="First Principal Fund Portal")
    application_domain = models.CharField(max_length=255, default="portal.firstprincipalfund.co.uk")
    policy_name = models.CharField(max_length=255, default="Approved FPF Portal Users")
    access_method = models.CharField(max_length=120, default="OTP")
    approved_user_count = models.PositiveIntegerField(default=0)
    exact_email_allowlist_confirmed = models.BooleanField(default=False)
    wildcard_email_rule_confirmed_absent = models.BooleanField(default=True)
    otp_required_confirmed = models.BooleanField(default=True)
    session_duration = models.CharField(max_length=120, blank=True)
    evidence_file = models.FileField(upload_to="protected/local_access_window_evidence/", null=True, blank=True)
    evidence_notes = models.TextField(blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="verified_cloudflare_access_evidence", null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["evidence_reference"]),
            models.Index(fields=["profile", "status"]),
        ]

    def clean(self):
        text = "\n".join([self.policy_name or "", self.evidence_notes or "", self.session_duration or ""]).lower()
        if any(token in text for token in ["token=", "secret=", "password=", "private key", "cloudflared tunnel token"]):
            raise ValidationError("Cloudflare Access evidence must not contain tokens, credentials, or secret material.")
        if not self.wildcard_email_rule_confirmed_absent:
            raise ValidationError({"wildcard_email_rule_confirmed_absent": "Wildcard email access must be absent."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.evidence_reference} - {self.get_status_display()}"


class LocalAccessWindow(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SCHEDULED = "scheduled", "Scheduled"
        PREFLIGHT_FAILED = "preflight_failed", "Preflight Failed"
        READY_TO_OPEN = "ready_to_open", "Ready To Open"
        OPEN = "open", "Open"
        CLOSING = "closing", "Closing"
        CLOSED = "closed", "Closed"
        FINALISED = "finalised", "Finalised"
        CANCELLED = "cancelled", "Cancelled"

    class Mode(models.TextChoices):
        READ_ONLY = "read_only", "Read Only"
        LIMITED_INTERACTIVE = "limited_interactive", "Limited Interactive"
        ADMIN_MAINTENANCE = "admin_maintenance", "Admin Maintenance"

    window_reference = models.CharField(max_length=100, unique=True)
    founder_pilot = models.BooleanField(default=False, editable=False)
    title = models.CharField(max_length=240, default="Local Access Window")
    profile = models.ForeignKey(LocalHostingProfile, on_delete=models.PROTECT, related_name="access_windows")
    planned_start_at = models.DateTimeField()
    planned_end_at = models.DateTimeField()
    actual_opened_at = models.DateTimeField(null=True, blank=True)
    actual_closed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    mode = models.CharField(max_length=40, choices=Mode.choices, default=Mode.READ_ONLY)
    external_users_allowed_during_window = models.BooleanField(default=False)
    approved_user_count = models.PositiveIntegerField(default=0)
    cloudflare_access_evidence = models.ForeignKey(CloudflareAccessEvidence, on_delete=models.PROTECT, related_name="access_windows", null=True, blank=True)
    pre_window_backup_required = models.BooleanField(default=True)
    post_window_backup_required = models.BooleanField(default=True)
    emergency_shutdown_required = models.BooleanField(default=True)
    tunnel_running_confirmed = models.BooleanField(default=False)
    tunnel_stopped_confirmed = models.BooleanField(default=False)
    incidents_reviewed = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_local_access_windows", null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_local_access_windows", null=True, blank=True)
    opened_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="opened_local_access_windows", null=True, blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="closed_local_access_windows", null=True, blank=True)
    finalised_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="finalised_local_access_windows", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-planned_start_at", "-created_at"]
        indexes = [
            models.Index(fields=["window_reference"]),
            models.Index(fields=["status", "planned_start_at"]),
            models.Index(fields=["profile", "status"]),
        ]

    def clean(self):
        if self.planned_start_at and self.planned_end_at and self.planned_end_at <= self.planned_start_at:
            raise ValidationError({"planned_end_at": "Planned end must be after planned start."})
        if self.external_users_allowed_during_window:
            raise ValidationError({"external_users_allowed_during_window": "External users remain disabled by default in Milestone 31."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.window_reference} - {self.title}"


class LocalAccessWindowAllowedUser(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        APPROVED = "approved", "Approved"
        REMOVED = "removed", "Removed"

    allowed_reference = models.CharField(max_length=100, unique=True)
    window = models.ForeignKey(LocalAccessWindow, on_delete=models.CASCADE, related_name="allowed_users")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="local_access_window_allowances", null=True, blank=True)
    member = models.ForeignKey("accounts.MemberProfile", on_delete=models.SET_NULL, related_name="local_access_window_allowances", null=True, blank=True)
    email = models.EmailField()
    role = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PLANNED)
    can_access_member_portal = models.BooleanField(default=True)
    can_submit_requests = models.BooleanField(default=False)
    can_download_statements = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="approved_local_access_window_users", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["email"]
        constraints = [
            models.UniqueConstraint(fields=["window", "email"], name="unique_local_access_window_email"),
        ]
        indexes = [
            models.Index(fields=["allowed_reference"]),
            models.Index(fields=["window", "status"]),
        ]

    def clean(self):
        if not self.user and not self.member:
            raise ValidationError("Allowed users must reference an existing internal user or member.")
        if "*" in (self.email or ""):
            raise ValidationError({"email": "Wildcard or pattern email access is not allowed."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.email} - {self.get_status_display()}"


class LocalAccessWindowChecklistItem(models.Model):
    class Phase(models.TextChoices):
        PRE_WINDOW = "pre_window", "Pre Window"
        OPENING = "opening", "Opening"
        DURING_WINDOW = "during_window", "During Window"
        CLOSING = "closing", "Closing"
        POST_WINDOW = "post_window", "Post Window"

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"
        ACCEPTED_RISK = "accepted_risk", "Accepted Risk"
        NOT_APPLICABLE = "not_applicable", "Not Applicable"

    item_reference = models.CharField(max_length=120, unique=True)
    window = models.ForeignKey(LocalAccessWindow, on_delete=models.CASCADE, related_name="checklist_items")
    phase = models.CharField(max_length=30, choices=Phase.choices)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.MEDIUM)
    required = models.BooleanField(default=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PENDING)
    evidence_notes = models.TextField(blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="completed_local_access_checklist_items", null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["phase", "id"]
        constraints = [
            models.UniqueConstraint(fields=["window", "phase", "title"], name="unique_local_access_window_checklist_title"),
        ]
        indexes = [
            models.Index(fields=["item_reference"]),
            models.Index(fields=["window", "phase", "status"]),
        ]

    def __str__(self):
        return f"{self.item_reference} - {self.title}"


class LocalAccessWindowPreflightRun(models.Model):
    class Status(models.TextChoices):
        PASSED = "passed", "Passed"
        WARNING = "warning", "Warning"
        FAILED = "failed", "Failed"

    run_reference = models.CharField(max_length=100, unique=True)
    window = models.ForeignKey(LocalAccessWindow, on_delete=models.CASCADE, related_name="preflight_runs")
    profile = models.ForeignKey(LocalHostingProfile, on_delete=models.PROTECT, related_name="preflight_runs")
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.FAILED)
    critical_failures = models.PositiveIntegerField(default=0)
    high_warnings = models.PositiveIntegerField(default=0)
    checks_json = models.JSONField(default=dict, blank=True)
    command_output = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_local_access_preflights", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["run_reference"]),
            models.Index(fields=["window", "status"]),
        ]

    def __str__(self):
        return f"{self.run_reference} - {self.get_status_display()}"


class LocalAccessWindowBackupEvidence(models.Model):
    class Phase(models.TextChoices):
        PRE_WINDOW = "pre_window", "Pre Window"
        POST_WINDOW = "post_window", "Post Window"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        AVAILABLE = "available", "Available"
        VERIFIED = "verified", "Verified"
        ACCEPTED_RISK = "accepted_risk", "Accepted Risk"
        MISSING = "missing", "Missing"

    evidence_reference = models.CharField(max_length=100, unique=True)
    window = models.ForeignKey(LocalAccessWindow, on_delete=models.CASCADE, related_name="backup_evidence")
    phase = models.CharField(max_length=30, choices=Phase.choices)
    backup_record = models.ForeignKey(BackupRecord, on_delete=models.SET_NULL, related_name="local_access_window_evidence", null=True, blank=True)
    backup_file_reference = models.CharField(max_length=255, blank=True)
    checksum = models.CharField(max_length=128, blank=True)
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PENDING)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="created_local_access_backup_evidence", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["evidence_reference"]),
            models.Index(fields=["window", "phase", "status"]),
        ]

    def clean(self):
        text = "\n".join([self.backup_file_reference or "", self.notes or ""]).lower()
        if any(token in text for token in [".env", "password=", "secret=", "token=", "private key"]):
            raise ValidationError("Backup evidence must store safe references only, not secrets or raw backup contents.")

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.evidence_reference} - {self.get_phase_display()}"


class LocalAccessWindowNotification(models.Model):
    class NotificationType(models.TextChoices):
        WINDOW_OPENING = "window_opening", "Window Opening"
        WINDOW_OPEN = "window_open", "Window Open"
        WINDOW_CLOSING = "window_closing", "Window Closing"
        WINDOW_CLOSED = "window_closed", "Window Closed"
        INCIDENT = "incident", "Incident"
        CANCELLATION = "cancellation", "Cancellation"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        READY = "ready", "Ready"
        LOGGED_AS_SENT = "logged_as_sent", "Logged As Sent"
        CANCELLED = "cancelled", "Cancelled"

    notification_reference = models.CharField(max_length=100, unique=True)
    window = models.ForeignKey(LocalAccessWindow, on_delete=models.CASCADE, related_name="notifications")
    notification_type = models.CharField(max_length=40, choices=NotificationType.choices)
    audience = models.CharField(max_length=200, default="Approved window users")
    subject = models.CharField(max_length=255)
    body = models.TextField()
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    sent_at = models.DateTimeField(null=True, blank=True)
    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="sent_local_access_window_notifications", null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["notification_reference"]),
            models.Index(fields=["window", "notification_type", "status"]),
        ]

    def clean(self):
        text = "\n".join([self.subject or "", self.body or "", self.notes or ""]).lower()
        if any(token in text for token in ["password", "secret", "token=", "bank account", "sort code"]):
            raise ValidationError("Local access notifications must not include secrets, full bank details, or sensitive member data.")

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.notification_reference} - {self.get_notification_type_display()}"


class LocalAccessWindowIncident(models.Model):
    class Severity(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        MONITORING = "monitoring", "Monitoring"
        RESOLVED = "resolved", "Resolved"
        ACCEPTED_RISK = "accepted_risk", "Accepted Risk"

    incident_reference = models.CharField(max_length=100, unique=True)
    window = models.ForeignKey(LocalAccessWindow, on_delete=models.CASCADE, related_name="incidents")
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.MEDIUM)
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.OPEN)
    impact_summary = models.TextField(blank=True)
    action_taken = models.TextField(blank=True)
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reported_local_access_incidents", null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="resolved_local_access_incidents", null=True, blank=True)
    reported_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-reported_at"]
        indexes = [
            models.Index(fields=["incident_reference"]),
            models.Index(fields=["window", "status", "severity"]),
        ]

    def __str__(self):
        return f"{self.incident_reference} - {self.title}"


class LocalAccessWindowDecision(models.Model):
    class DecisionType(models.TextChoices):
        SCHEDULE_WINDOW = "schedule_window", "Schedule Window"
        APPROVE_WINDOW = "approve_window", "Approve Window"
        OPEN_WINDOW = "open_window", "Open Window"
        CLOSE_WINDOW = "close_window", "Close Window"
        CANCEL_WINDOW = "cancel_window", "Cancel Window"
        ACCEPT_RISK = "accept_risk", "Accept Risk"
        FINALISE_WINDOW = "finalise_window", "Finalise Window"
        EMERGENCY_SHUTDOWN = "emergency_shutdown", "Emergency Shutdown"
        ARCHIVE_GENERATED = "archive_generated", "Archive Generated"
        ARCHIVE_DOWNLOADED = "archive_downloaded", "Archive Downloaded"

        LIVE_VERIFICATION = "live_verification", "Live Verification"

    decision_reference = models.CharField(max_length=100, unique=True)
    window = models.ForeignKey(LocalAccessWindow, on_delete=models.CASCADE, related_name="decisions")
    decision_type = models.CharField(max_length=50, choices=DecisionType.choices)
    old_status = models.CharField(max_length=40, blank=True)
    new_status = models.CharField(max_length=40, blank=True)
    rationale = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="local_access_window_decisions", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["decision_reference"]),
            models.Index(fields=["window", "decision_type"]),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_values = dict(zip(field_names, values))
        return instance

    def save(self, *args, **kwargs):
        if not self._state.adding and hasattr(self, "_loaded_values"):
            raise ValidationError("Local access window decisions are immutable once created.")
        super().save(*args, **kwargs)
        self._loaded_values = {field.attname: getattr(self, field.attname) for field in self._meta.concrete_fields}

    def delete(self, *args, **kwargs):
        raise ValidationError("Local access window decisions cannot be deleted.")

    def __str__(self):
        return f"{self.decision_reference} - {self.get_decision_type_display()}"


class LocalAccessWindowEvidenceArchive(models.Model):
    class Status(models.TextChoices):
        GENERATED = "generated", "Generated"
        SUPERSEDED = "superseded", "Superseded"
        FAILED = "failed", "Failed"

    archive_reference = models.CharField(max_length=100, unique=True)
    window = models.ForeignKey(LocalAccessWindow, on_delete=models.PROTECT, related_name="evidence_archives")
    archive_file = models.FileField(upload_to="protected/local_access_windows/", null=True, blank=True)
    archive_filename = models.CharField(max_length=255, blank=True)
    checksum = models.CharField(max_length=128, blank=True)
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    generated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="generated_local_access_window_archives", null=True, blank=True)
    generated_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.GENERATED)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-generated_at"]
        indexes = [
            models.Index(fields=["archive_reference"]),
            models.Index(fields=["window", "status"]),
        ]

    def __str__(self):
        return f"{self.archive_reference} - {self.archive_filename or 'archive'}"


class LiveEvidenceQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Live verification evidence is append-only.")

    def delete(self):
        raise ValidationError("Live verification evidence cannot be deleted.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("Live verification evidence is append-only.")

    def bulk_create(self, objs, **kwargs):
        if kwargs.get("update_conflicts"):
            raise ValidationError("Live verification evidence cannot be overwritten.")
        return super().bulk_create(objs, **kwargs)


class LiveEvidenceRecord(models.Model):
    objects = LiveEvidenceQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding or (self.pk and type(self).objects.filter(pk=self.pk).exists()):
            raise ValidationError("Live verification evidence is immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Live verification evidence cannot be deleted.")


class LiveAccessVerificationRun(models.Model):
    objects = LiveEvidenceQuerySet.as_manager()

    class Status(models.TextChoices):
        PENDING = "pending", "Pending operator verification"
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"

    reference = models.CharField(max_length=100, unique=True)
    window = models.OneToOneField(LocalAccessWindow, on_delete=models.PROTECT, related_name="live_verification")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="live_verifications")
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    completion_snapshot = models.JSONField(default=dict)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exclude(status=self.Status.PENDING).exists():
            raise ValidationError("Completed verification runs are immutable; use a new pilot window.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Verification runs cannot be deleted.")

    def __str__(self):
        return self.reference


class LiveAccessVerificationCheck(LiveEvidenceRecord):
    run = models.ForeignKey(LiveAccessVerificationRun, on_delete=models.PROTECT, related_name="checks")
    code = models.CharField(max_length=60)
    passed = models.BooleanField()
    attestation = models.CharField(max_length=500)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="live_access_checks")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["recorded_at"]


class FounderPilotSignoff(LiveEvidenceRecord):
    reference = models.CharField(max_length=100, unique=True)
    run = models.OneToOneField(LiveAccessVerificationRun, on_delete=models.PROTECT, related_name="signoff")
    archive = models.ForeignKey(LocalAccessWindowEvidenceArchive, on_delete=models.PROTECT, related_name="pilot_signoffs")
    signed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="founder_pilot_signoffs")
    signed_at = models.DateTimeField(auto_now_add=True)
    summary = models.JSONField(default=dict)

    def __str__(self):
        return self.reference


class ThreeUserPilotRun(models.Model):
    objects = LiveEvidenceQuerySet.as_manager()

    class Status(models.TextChoices):
        PENDING = "pending", "Pending operator verification"
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"

    reference = models.CharField(max_length=100, unique=True)
    window = models.OneToOneField(LocalAccessWindow, on_delete=models.PROTECT, related_name="three_user_pilot")
    read_only = models.BooleanField(default=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="three_user_pilots")
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    completion_snapshot = models.JSONField(default=dict)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exclude(status=self.Status.PENDING).exists():
            raise ValidationError("Completed M33 verification is immutable; use a new pilot.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("M33 verification cannot be deleted.")

    def __str__(self):
        return self.reference


class ThreeUserPilotParticipant(LiveEvidenceRecord):
    class Designation(models.TextChoices):
        FOUNDER = "founder", "Founder"
        USER_A = "user_a", "User A"
        USER_B = "user_b", "User B"

    run = models.ForeignKey(ThreeUserPilotRun, on_delete=models.PROTECT, related_name="participants")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="three_user_pilot_participations")
    allowance = models.OneToOneField(LocalAccessWindowAllowedUser, on_delete=models.PROTECT, related_name="pilot_participant")
    designation = models.CharField(max_length=12, choices=Designation.choices)
    role_at_creation = models.CharField(max_length=120)
    email_at_creation = models.EmailField()
    active_at_creation = models.BooleanField()
    totp_confirmed_at_creation = models.BooleanField()
    inclusion_status = models.CharField(max_length=12, default="approved", editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["designation"]
        constraints = [
            models.UniqueConstraint(fields=["run", "user"], name="m33_unique_user"),
            models.UniqueConstraint(fields=["run", "designation"], name="m33_unique_designation"),
            models.UniqueConstraint(fields=["run", "email_at_creation"], name="m33_unique_email"),
            models.CheckConstraint(condition=models.Q(designation__in=["founder", "user_a", "user_b"]), name="m33_designation_valid"),
        ]


class ThreeUserAccessReview(LiveEvidenceRecord):
    run = models.ForeignKey(ThreeUserPilotRun, on_delete=models.PROTECT, related_name="access_reviews")
    evidence = models.ForeignKey(CloudflareAccessEvidence, on_delete=models.PROTECT, related_name="three_user_reviews")
    founder = models.ForeignKey(ThreeUserPilotParticipant, on_delete=models.PROTECT, related_name="founder_access_reviews")
    user_a = models.ForeignKey(ThreeUserPilotParticipant, on_delete=models.PROTECT, related_name="user_a_access_reviews")
    user_b = models.ForeignKey(ThreeUserPilotParticipant, on_delete=models.PROTECT, related_name="user_b_access_reviews")
    no_bypass_confirmed = models.BooleanField(default=False)
    separate_credentials_confirmed = models.BooleanField(default=False)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="three_user_access_reviews")
    verified_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    evidence_snapshot = models.JSONField(default=dict)

    class Meta:
        ordering = ["-verified_at", "-pk"]


class ThreeUserPilotCheck(LiveEvidenceRecord):
    class Result(models.TextChoices):
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"
        NOT_PERFORMED = "not_performed", "Not performed because pilot failed"

    run = models.ForeignKey(ThreeUserPilotRun, on_delete=models.PROTECT, related_name="checks")
    participant = models.ForeignKey(ThreeUserPilotParticipant, on_delete=models.PROTECT, related_name="checks", null=True, blank=True)
    scope = models.CharField(max_length=12, choices=[("shared", "Shared"), *ThreeUserPilotParticipant.Designation.choices])
    code = models.CharField(max_length=60)
    attempt = models.PositiveIntegerField(default=1)
    result = models.CharField(max_length=20, choices=Result.choices)
    attestation = models.CharField(max_length=500)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="three_user_checks")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["recorded_at", "pk"]
        constraints = [models.UniqueConstraint(fields=["run", "scope", "code", "attempt"], name="m33_unique_observation")]


class ThreeUserPilotSignoff(LiveEvidenceRecord):
    reference = models.CharField(max_length=100, unique=True)
    run = models.OneToOneField(ThreeUserPilotRun, on_delete=models.PROTECT, related_name="signoff")
    archive = models.ForeignKey(LocalAccessWindowEvidenceArchive, on_delete=models.PROTECT, related_name="three_user_signoffs")
    signed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="three_user_pilot_signoffs")
    signed_at = models.DateTimeField(auto_now_add=True)
    summary = models.JSONField(default=dict)


class Phase1ReadinessCheck(models.Model):
    class Category(models.TextChoices):
        SETUP = "setup", "Setup"
        SECURITY = "security", "Security"
        MEMBERS = "members", "Members"
        CONTRIBUTIONS = "contributions", "Contributions"
        LEDGER = "ledger", "Ledger"
        BANK_RECONCILIATION = "bank_reconciliation", "Bank Reconciliation"
        MONTHLY_CLOSE = "monthly_close", "Monthly Close"
        STATEMENTS = "statements", "Statements"
        WITHDRAWALS = "withdrawals", "Withdrawals"
        GOVERNANCE = "governance", "Governance"
        ONBOARDING = "onboarding", "Onboarding"
        BACKUP_RESTORE = "backup_restore", "Backup Restore"
        DEPLOYMENT = "deployment", "Deployment"
        PERMISSIONS = "permissions", "Permissions"
        DOCUMENTATION = "documentation", "Documentation"
        RISK = "risk", "Risk"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        IN_PROGRESS = "in_progress", "In Progress"
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"
        BLOCKED = "blocked", "Blocked"
        ACCEPTED_RISK = "accepted_risk", "Accepted Risk"
        NOT_APPLICABLE = "not_applicable", "Not Applicable"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    check_reference = models.CharField(max_length=80, unique=True)
    title = models.CharField(max_length=200, unique=True)
    category = models.CharField(max_length=40, choices=Category.choices)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_STARTED)
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.MEDIUM)
    description = models.TextField(blank=True)
    expected_result = models.TextField(blank=True)
    actual_result = models.TextField(blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="phase1_readiness_owned", null=True, blank=True)
    evidence_notes = models.TextField(blank=True)
    linked_document = models.ForeignKey(GovernanceDocument, on_delete=models.PROTECT, related_name="phase1_readiness_checks", null=True, blank=True)
    linked_decision = models.ForeignKey(GovernanceDecision, on_delete=models.PROTECT, related_name="phase1_readiness_checks", null=True, blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="phase1_readiness_completed", null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "title"]
        indexes = [
            models.Index(fields=["category", "status"]),
            models.Index(fields=["priority", "status"]),
            models.Index(fields=["check_reference"]),
        ]

    def __str__(self):
        return f"{self.check_reference} - {self.title}"


class PilotRunbookStep(models.Model):
    class Phase(models.TextChoices):
        PRE_LIVE = "pre_live", "Pre-Live"
        FOUNDER_SETUP = "founder_setup", "Founder Setup"
        CONTRIBUTION_CYCLE = "contribution_cycle", "Contribution Cycle"
        BANK_RECONCILIATION = "bank_reconciliation", "Bank Reconciliation"
        MONTH_CLOSE = "month_close", "Month Close"
        STATEMENT_DISTRIBUTION = "statement_distribution", "Statement Distribution"
        WITHDRAWAL_REQUEST_TEST = "withdrawal_request_test", "Withdrawal Request Test"
        BACKUP_RESTORE_TEST = "backup_restore_test", "Backup Restore Test"
        POST_MONTH_REVIEW = "post_month_review", "Post-Month Review"
        ISSUE_HANDLING = "issue_handling", "Issue Handling"

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"
        SKIPPED = "skipped", "Skipped"
        BLOCKED = "blocked", "Blocked"

    class AssignedRole(models.TextChoices):
        FOUNDER_ADMIN = "Founder Admin", "Founder Admin"
        TREASURER = "Treasurer", "Treasurer"
        SECRETARY = "Secretary", "Secretary"
        AUDITOR = "Auditor", "Auditor"
        FOUNDER_MEMBER = "Founder Member", "Founder Member"
        ANY = "Any", "Any"

    step_reference = models.CharField(max_length=80, unique=True)
    phase = models.CharField(max_length=40, choices=Phase.choices)
    sequence_number = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    expected_output = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOT_STARTED)
    assigned_role = models.CharField(max_length=40, choices=AssignedRole.choices, default=AssignedRole.ANY)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="pilot_runbook_steps_completed", null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["phase", "sequence_number", "title"]
        constraints = [
            models.UniqueConstraint(fields=["phase", "sequence_number", "title"], name="unique_pilot_runbook_step"),
        ]
        indexes = [
            models.Index(fields=["phase", "status"]),
            models.Index(fields=["assigned_role", "status"]),
            models.Index(fields=["step_reference"]),
        ]

    def __str__(self):
        return f"{self.step_reference} - {self.title}"


class PilotIssue(models.Model):
    class IssueType(models.TextChoices):
        BUG = "bug", "Bug"
        DATA_ISSUE = "data_issue", "Data Issue"
        PERMISSION_ISSUE = "permission_issue", "Permission Issue"
        WORKFLOW_GAP = "workflow_gap", "Workflow Gap"
        DOCUMENTATION_GAP = "documentation_gap", "Documentation Gap"
        SECURITY_ISSUE = "security_issue", "Security Issue"
        ACCOUNTING_ISSUE = "accounting_issue", "Accounting Issue"
        USABILITY_ISSUE = "usability_issue", "Usability Issue"
        OPERATIONAL_RISK = "operational_risk", "Operational Risk"
        OTHER = "other", "Other"

    class Severity(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        INVESTIGATING = "investigating", "Investigating"
        FIXED = "fixed", "Fixed"
        DEFERRED = "deferred", "Deferred"
        ACCEPTED_RISK = "accepted_risk", "Accepted Risk"
        CLOSED = "closed", "Closed"

    issue_reference = models.CharField(max_length=80, unique=True)
    title = models.CharField(max_length=200)
    issue_type = models.CharField(max_length=40, choices=IssueType.choices)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.MEDIUM)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.OPEN)
    description = models.TextField(blank=True)
    impact = models.TextField(blank=True)
    proposed_resolution = models.TextField(blank=True)
    resolution_notes = models.TextField(blank=True)
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="pilot_issues_reported")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="pilot_issues_assigned", null=True, blank=True)
    linked_readiness_check = models.ForeignKey(Phase1ReadinessCheck, on_delete=models.PROTECT, related_name="pilot_issues", null=True, blank=True)
    linked_scenario_test = models.ForeignKey(ScenarioTest, on_delete=models.PROTECT, related_name="pilot_issues", null=True, blank=True)
    linked_governance_decision = models.ForeignKey(GovernanceDecision, on_delete=models.PROTECT, related_name="pilot_issues", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["severity", "status"]),
            models.Index(fields=["issue_type", "status"]),
            models.Index(fields=["issue_reference"]),
        ]

    def clean(self):
        if self.status in {self.Status.FIXED, self.Status.CLOSED, self.Status.ACCEPTED_RISK} and not self.resolution_notes.strip():
            raise ValidationError({"resolution_notes": "Resolution or accepted-risk notes are required."})

    def save(self, *args, **kwargs):
        self.clean()
        if self.status in {self.Status.FIXED, self.Status.CLOSED, self.Status.ACCEPTED_RISK} and self.resolved_at is None:
            self.resolved_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.issue_reference} - {self.title}"


class ResetRunRecord(models.Model):
    class Mode(models.TextChoices):
        DRY_RUN = "dry_run", "Dry Run"
        CONFIRMED = "confirmed", "Confirmed"

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    run_reference = models.CharField(max_length=80, unique=True)
    mode = models.CharField(max_length=20, choices=Mode.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="reset_runs_requested", null=True, blank=True)
    kept_admin_email = models.EmailField()
    summary = models.TextField(blank=True)
    objects_identified = models.JSONField(null=True, blank=True)
    objects_removed = models.JSONField(null=True, blank=True)
    objects_skipped = models.JSONField(null=True, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["mode", "status"]),
            models.Index(fields=["run_reference"]),
        ]

    def __str__(self):
        return f"{self.run_reference} - {self.get_mode_display()}"


class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="audit_logs", null=True, blank=True)
    action = models.CharField(max_length=120)
    model_name = models.CharField(max_length=120)
    object_id = models.CharField(max_length=80)
    before_state = models.JSONField(null=True, blank=True)
    after_state = models.JSONField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    reason = models.TextField(null=True, blank=True)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["model_name", "object_id"]),
            models.Index(fields=["action"]),
            models.Index(fields=["timestamp"]),
        ]

    def __str__(self):
        return f"{self.action} {self.model_name} {self.object_id}"
