from django.contrib import admin

from .models import (
    AcceptanceTestCase,
    AcceptanceTestDecision,
    AcceptanceTestEvidence,
    AcceptanceTestPack,
    AcceptanceTestRun,
    ApplicationDecision,
    AuditLog,
    BackupRecord,
    BankAccount,
    BankStatementImport,
    BankStatementLine,
    CleanPilotDatasetRun,
    ContributionSchedule,
    Currency,
    DataExportRecord,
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
    CloudflareAccessEvidence,
    LocalAccessWindow,
    LocalAccessWindowAllowedUser,
    LocalAccessWindowBackupEvidence,
    LocalAccessWindowChecklistItem,
    LocalAccessWindowDecision,
    LocalAccessWindowEvidenceArchive,
    LocalAccessWindowIncident,
    LocalAccessWindowNotification,
    LocalAccessWindowPreflightRun,
    LocalHostingProfile,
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
    OperationalSignoffChecklist,
    OperationalSignoffItem,
    Phase1ReadinessCheck,
    PilotSignoffItem,
    PilotSignoffPack,
    PilotIssue,
    PilotRunbookStep,
    ProductionHardeningDecision,
    ProductionPreflightCheck,
    ProductionPreflightItem,
    ProductionSimulationCheck,
    ProductionSimulationDecision,
    ProductionSimulationPolicy,
    ProductionSimulationRun,
    ReadinessBlockerClosureItem,
    ReadinessBlockerClosurePlan,
    ReadinessClosureDecision,
    ReadinessGoNoGoApproval,
    AssetPerformanceRecord,
    MemberPerformanceSummary,
    PerformanceDataWarning,
    PerformanceReportDecision,
    PortfolioPerformancePeriod,
    Reconciliation,
    RemediationDecision,
    RemediationEvidence,
    RemediationException,
    RemediationPlan,
    RemediationPlanIssue,
    RemediationPolicySetting,
    RemediationReview,
    RemediationTask,
    ResetRunRecord,
    RestoreTestRecord,
    RoutePermissionCheckRun,
    ScenarioTest,
    SimulationEvidenceArchive,
    SourceHandoffSnapshot,
    StagingBackupRestoreDrill,
    StagingDeploymentApproval,
    StagingDeploymentDecision,
    StagingDeploymentDryRun,
    StagingDeploymentRehearsal,
    StagingDeploymentRehearsalDecision,
    StagingDeploymentRehearsalStep,
    StagingDeploymentStep,
    StagingEnvironmentProfile,
    StagingRemoteEnvironmentCheck,
    StagingReadinessBlocker,
    StagingReadinessDecision,
    StagingReadinessPack,
    StagingReleaseArtifact,
    StagingServerProfile,
    StagingSmokeTestRun,
    UnitTransaction,
    WithdrawalDecision,
    WithdrawalExecution,
    WithdrawalExecutionDecision,
    WithdrawalPaymentEvidence,
    WithdrawalPolicySetting,
    WithdrawalRequest,
    GoNoGoDecision,
)


@admin.register(Currency)
class CurrencyAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "symbol", "is_base_currency", "is_active")
    list_filter = ("is_base_currency", "is_active")
    search_fields = ("code", "name")


@admin.register(Fund)
class FundAdmin(admin.ModelAdmin):
    list_display = ("name", "base_currency", "monthly_contribution_amount", "phase", "current_month_status")
    list_filter = ("phase", "current_month_status", "base_currency")
    search_fields = ("name",)


@admin.register(MemberAccount)
class MemberAccountAdmin(admin.ModelAdmin):
    list_display = ("member", "fund", "status", "total_units", "total_contributions_base", "current_value_base")
    list_filter = ("fund", "status")
    search_fields = ("member__user__email", "member__membership_number")
    readonly_fields = ("created_at", "updated_at")


@admin.register(LedgerTransaction)
class LedgerTransactionAdmin(admin.ModelAdmin):
    list_display = ("transaction_reference", "transaction_type", "fund", "member", "direction", "status", "base_amount", "transaction_date")
    list_filter = ("transaction_type", "direction", "status", "fund", "base_currency")
    search_fields = ("transaction_reference", "description", "member__user__email")
    readonly_fields = ("created_at", "posted_at")


@admin.register(UnitTransaction)
class UnitTransactionAdmin(admin.ModelAdmin):
    list_display = ("member", "fund", "transaction_type", "unit_price", "units", "value_base", "valuation_date")
    list_filter = ("transaction_type", "fund")
    search_fields = ("member__user__email", "ledger_transaction__transaction_reference")
    readonly_fields = ("created_at",)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "actor", "action", "model_name", "object_id")
    list_filter = ("action", "model_name")
    search_fields = ("action", "model_name", "object_id", "actor__email", "reason")
    readonly_fields = ("timestamp",)


@admin.register(AcceptanceTestPack)
class AcceptanceTestPackAdmin(admin.ModelAdmin):
    list_display = ("pack_reference", "title", "pack_type", "status", "created_by", "updated_at")
    list_filter = ("pack_type", "status")
    search_fields = ("pack_reference", "title", "description", "notes")
    readonly_fields = ("created_at", "updated_at")


@admin.register(AcceptanceTestCase)
class AcceptanceTestCaseAdmin(admin.ModelAdmin):
    list_display = ("test_reference", "acceptance_pack", "title", "module_area", "role_required", "status", "severity")
    list_filter = ("status", "severity", "module_area", "role_required")
    search_fields = ("test_reference", "title", "expected_result", "route_path", "command")
    readonly_fields = ("created_at", "updated_at")


@admin.register(AcceptanceTestEvidence)
class AcceptanceTestEvidenceAdmin(admin.ModelAdmin):
    list_display = ("evidence_reference", "test_case", "evidence_type", "verification_status", "uploaded_by", "uploaded_at")
    list_filter = ("evidence_type", "verification_status")
    search_fields = ("evidence_reference", "test_case__test_reference", "notes", "file_hash")
    readonly_fields = ("uploaded_at", "verified_at", "file_hash")


@admin.register(AcceptanceTestRun)
class AcceptanceTestRunAdmin(admin.ModelAdmin):
    list_display = ("run_reference", "acceptance_pack", "status", "total_cases", "passed_cases", "failed_cases", "blocked_cases", "started_at")
    list_filter = ("status",)
    search_fields = ("run_reference", "acceptance_pack__title", "summary")
    readonly_fields = ("created_at", "updated_at")


@admin.register(AcceptanceTestDecision)
class AcceptanceTestDecisionAdmin(admin.ModelAdmin):
    list_display = ("created_at", "decision_type", "acceptance_pack", "test_case", "actor", "previous_status", "new_status")
    list_filter = ("decision_type", "previous_status", "new_status")
    search_fields = ("reason", "notes", "acceptance_pack__title", "test_case__title")
    readonly_fields = ("created_at",)


@admin.register(RoutePermissionCheckRun)
class RoutePermissionCheckRunAdmin(admin.ModelAdmin):
    list_display = ("run_reference", "status", "total_routes", "passed_routes", "failed_routes", "created_at")
    list_filter = ("status",)
    search_fields = ("run_reference", "summary")
    readonly_fields = ("created_at", "completed_at")


@admin.register(CleanPilotDatasetRun)
class CleanPilotDatasetRunAdmin(admin.ModelAdmin):
    list_display = ("run_reference", "mode", "status", "fund_name", "member_count", "started_at")
    list_filter = ("mode", "status")
    search_fields = ("run_reference", "fund_name", "summary", "error_message")
    readonly_fields = ("started_at", "completed_at")


@admin.register(ProductionSimulationPolicy)
class ProductionSimulationPolicyAdmin(admin.ModelAdmin):
    list_display = ("fund", "require_clean_route_matrix", "require_latest_full_test_pass", "allow_governance_exception", "updated_by", "updated_at")
    list_filter = ("require_clean_route_matrix", "require_latest_full_test_pass", "allow_governance_exception")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ProductionSimulationRun)
class ProductionSimulationRunAdmin(admin.ModelAdmin):
    list_display = ("run_reference", "title", "fund", "simulation_type", "status", "started_by", "started_at", "completed_at")
    list_filter = ("simulation_type", "status", "fund")
    search_fields = ("run_reference", "title", "overall_summary", "warning_summary", "failure_summary", "notes")
    readonly_fields = ("created_at", "updated_at", "started_at", "completed_at")


@admin.register(ProductionSimulationCheck)
class ProductionSimulationCheckAdmin(admin.ModelAdmin):
    list_display = ("check_reference", "simulation_run", "category", "title", "status", "severity", "checked_at")
    list_filter = ("category", "status", "severity")
    search_fields = ("check_reference", "title", "description", "expected_result", "actual_result", "evidence_reference", "notes")
    readonly_fields = ("created_at", "updated_at", "checked_at")


@admin.register(PilotSignoffPack)
class PilotSignoffPackAdmin(admin.ModelAdmin):
    list_display = ("pack_reference", "title", "fund", "pack_type", "status", "owner_user", "reviewer_user", "signed_off_at")
    list_filter = ("pack_type", "status", "fund")
    search_fields = ("pack_reference", "title", "owner_role", "reviewer_role", "notes")
    readonly_fields = ("created_at", "updated_at", "signed_off_at", "rejected_at")


@admin.register(PilotSignoffItem)
class PilotSignoffItemAdmin(admin.ModelAdmin):
    list_display = ("item_reference", "signoff_pack", "category", "title", "status", "severity", "evidence_required", "checked_at")
    list_filter = ("category", "status", "severity", "evidence_required")
    search_fields = ("item_reference", "title", "description", "expected_result", "notes", "waiver_reason")
    readonly_fields = ("created_at", "updated_at", "checked_at", "waived_at")


@admin.register(SimulationEvidenceArchive)
class SimulationEvidenceArchiveAdmin(admin.ModelAdmin):
    list_display = ("archive_reference", "title", "fund", "status", "filename", "generated_by", "generated_at", "downloaded_at")
    list_filter = ("status", "fund")
    search_fields = ("archive_reference", "title", "filename", "checksum_sha256", "notes", "error_message")
    readonly_fields = ("created_at", "updated_at", "generated_at", "downloaded_at", "checksum_sha256")


@admin.register(GoNoGoDecision)
class GoNoGoDecisionAdmin(admin.ModelAdmin):
    list_display = ("decision_reference", "decision_title", "fund", "go_live_scope", "status", "submitted_by", "approved_by", "rejected_by")
    list_filter = ("go_live_scope", "status", "fund")
    search_fields = ("decision_reference", "decision_title", "decision_summary", "blockers_summary", "accepted_risks_summary", "notes")
    readonly_fields = ("created_at", "updated_at", "submitted_at", "approved_at", "rejected_at")


@admin.register(ProductionSimulationDecision)
class ProductionSimulationDecisionAdmin(admin.ModelAdmin):
    list_display = ("decision_type", "production_simulation_run", "signoff_pack", "go_no_go_decision", "actor", "decision_date")
    list_filter = ("decision_type",)
    search_fields = ("reason", "notes", "production_simulation_run__run_reference", "signoff_pack__pack_reference", "go_no_go_decision__decision_reference")
    readonly_fields = ("created_at", "decision_date")


@admin.register(ProductionPreflightCheck)
class ProductionPreflightCheckAdmin(admin.ModelAdmin):
    list_display = ("check_reference", "environment_name", "status", "started_by", "started_at", "completed_at")
    list_filter = ("environment_name", "status")
    search_fields = ("check_reference", "overall_summary", "warning_summary", "failure_summary", "notes")
    readonly_fields = ("created_at", "updated_at", "started_at", "completed_at")


@admin.register(ProductionPreflightItem)
class ProductionPreflightItemAdmin(admin.ModelAdmin):
    list_display = ("item_reference", "preflight_check", "category", "title", "status", "severity", "checked_at")
    list_filter = ("category", "status", "severity")
    search_fields = ("item_reference", "title", "description", "actual_result", "remediation_hint", "notes")
    readonly_fields = ("created_at", "updated_at", "checked_at")


@admin.register(ProductionHardeningDecision)
class ProductionHardeningDecisionAdmin(admin.ModelAdmin):
    list_display = ("decision_type", "preflight_check", "preflight_item", "actor", "decision_date")
    list_filter = ("decision_type",)
    search_fields = ("reason", "notes", "preflight_check__check_reference", "preflight_item__item_reference")
    readonly_fields = ("created_at", "decision_date")


@admin.register(StagingEnvironmentProfile)
class StagingEnvironmentProfileAdmin(admin.ModelAdmin):
    list_display = ("profile_reference", "name", "environment_type", "status", "smtp_config_status", "reverse_proxy_type", "created_by", "created_at")
    list_filter = ("environment_type", "status", "smtp_config_status", "reverse_proxy_type")
    search_fields = ("profile_reference", "name", "domain_placeholder", "notes")
    readonly_fields = ("created_at", "updated_at")


@admin.register(StagingDeploymentDryRun)
class StagingDeploymentDryRunAdmin(admin.ModelAdmin):
    list_display = ("dry_run_reference", "staging_profile", "title", "status", "source_branch", "source_commit", "started_by", "completed_at")
    list_filter = ("status", "git_source_status", "environment_status", "production_settings_status", "docker_build_status")
    search_fields = ("dry_run_reference", "title", "source_branch", "source_commit", "overall_summary", "failure_summary", "notes")
    readonly_fields = ("created_at", "updated_at", "started_at", "completed_at")


@admin.register(StagingDeploymentStep)
class StagingDeploymentStepAdmin(admin.ModelAdmin):
    list_display = ("step_reference", "dry_run", "sequence", "category", "title", "status", "severity", "checked_at")
    list_filter = ("category", "status", "severity")
    search_fields = ("step_reference", "title", "description", "actual_result", "remediation_hint", "notes")
    readonly_fields = ("created_at", "updated_at", "checked_at")


@admin.register(StagingReleaseArtifact)
class StagingReleaseArtifactAdmin(admin.ModelAdmin):
    list_display = ("artifact_reference", "dry_run", "artifact_type", "status", "filename", "generated_by", "generated_at", "downloaded_at")
    list_filter = ("artifact_type", "status")
    search_fields = ("artifact_reference", "title", "filename", "checksum_sha256", "notes", "error_message")
    readonly_fields = ("created_at", "updated_at", "generated_at", "downloaded_at", "checksum_sha256")


@admin.register(StagingDeploymentDecision)
class StagingDeploymentDecisionAdmin(admin.ModelAdmin):
    list_display = ("decision_type", "staging_profile", "dry_run", "step", "artifact", "actor", "decision_date")
    list_filter = ("decision_type",)
    search_fields = ("reason", "notes", "staging_profile__profile_reference", "dry_run__dry_run_reference", "step__step_reference", "artifact__artifact_reference")
    readonly_fields = ("created_at", "decision_date")


@admin.register(StagingReadinessBlocker)
class StagingReadinessBlockerAdmin(admin.ModelAdmin):
    list_display = ("blocker_reference", "source", "title", "severity", "status", "created_by", "resolved_at", "accepted_at", "expires_at")
    list_filter = ("source", "severity", "status")
    search_fields = ("blocker_reference", "title", "description", "remediation_plan", "remediation_result", "accepted_risk_reason", "evidence_reference")
    readonly_fields = ("created_at", "updated_at", "resolved_at", "accepted_at")


@admin.register(SourceHandoffSnapshot)
class SourceHandoffSnapshotAdmin(admin.ModelAdmin):
    list_display = ("snapshot_reference", "status", "branch_name", "commit_hash", "github_remote_detected", "working_tree_clean", "forbidden_tracked_files_count", "large_static_files_count", "created_at")
    list_filter = ("status", "github_remote_detected", "working_tree_clean", "gitignore_status", "dockerignore_status", "env_examples_status")
    search_fields = ("snapshot_reference", "branch_name", "commit_hash", "remote_origin_redacted", "source_handoff_summary")
    readonly_fields = ("created_at",)


@admin.register(StagingReadinessPack)
class StagingReadinessPackAdmin(admin.ModelAdmin):
    list_display = ("pack_reference", "title", "status", "open_critical_count", "open_high_count", "accepted_risk_count", "generated_at", "approved_at")
    list_filter = ("status",)
    search_fields = ("pack_reference", "title", "blocker_summary", "evidence_archive_filename", "evidence_archive_checksum_sha256", "notes")
    readonly_fields = ("created_at", "updated_at", "generated_at", "approved_at", "rejected_at", "evidence_archive_checksum_sha256")


@admin.register(StagingReadinessDecision)
class StagingReadinessDecisionAdmin(admin.ModelAdmin):
    list_display = ("decision_type", "blocker", "source_snapshot", "readiness_pack", "actor", "decision_date")
    list_filter = ("decision_type",)
    search_fields = ("reason", "notes", "blocker__blocker_reference", "source_snapshot__snapshot_reference", "readiness_pack__pack_reference")
    readonly_fields = ("created_at", "decision_date")


@admin.register(ReadinessBlockerClosurePlan)
class ReadinessBlockerClosurePlanAdmin(admin.ModelAdmin):
    list_display = ("plan_reference", "title", "status", "target_gate", "remaining_critical_count", "accepted_risk_count", "approved_at")
    list_filter = ("status", "target_gate")
    search_fields = ("plan_reference", "title", "notes", "evidence_archive_filename")
    readonly_fields = ("created_at", "updated_at", "reviewed_at", "approved_at", "rejected_at", "evidence_archive_checksum_sha256")


@admin.register(ReadinessBlockerClosureItem)
class ReadinessBlockerClosureItemAdmin(admin.ModelAdmin):
    list_display = ("item_reference", "closure_plan", "blocker_reference_snapshot", "handling_mode", "status", "completed_at")
    list_filter = ("handling_mode", "status", "starting_severity")
    search_fields = ("item_reference", "blocker_reference_snapshot", "proposed_action", "action_result", "accepted_risk_reason")
    readonly_fields = ("created_at", "updated_at", "completed_at")


@admin.register(ReadinessGoNoGoApproval)
class ReadinessGoNoGoApprovalAdmin(admin.ModelAdmin):
    list_display = ("approval_reference", "title", "status", "approval_scope", "gate_status_at_submission", "open_critical_count", "accepted_risk_count", "approved_at")
    list_filter = ("status", "approval_scope", "gate_status_at_submission")
    search_fields = ("approval_reference", "title", "conditions", "blockers_summary", "accepted_risks_summary")
    readonly_fields = ("created_at", "updated_at", "submitted_at", "approved_at", "rejected_at")


@admin.register(ReadinessClosureDecision)
class ReadinessClosureDecisionAdmin(admin.ModelAdmin):
    list_display = ("decision_type", "closure_plan", "closure_item", "blocker", "go_no_go_approval", "actor", "decision_date")
    list_filter = ("decision_type",)
    search_fields = ("reason", "notes", "closure_plan__plan_reference", "closure_item__item_reference", "blocker__blocker_reference", "go_no_go_approval__approval_reference")
    readonly_fields = ("created_at", "decision_date")


@admin.register(ContributionSchedule)
class ContributionScheduleAdmin(admin.ModelAdmin):
    list_display = ("member", "fund", "due_month", "due_date", "status", "expected_amount", "amount_paid", "amount_outstanding")
    list_filter = ("fund", "status", "currency", "due_month")
    search_fields = ("member__user__email", "member__membership_number", "notes")
    filter_horizontal = ("linked_ledger_transactions",)
    readonly_fields = ("generated_at", "paid_at", "created_at", "updated_at")


@admin.register(BankAccount)
class BankAccountAdmin(admin.ModelAdmin):
    list_display = ("account_name", "bank_name", "fund", "account_type", "account_number_masked", "currency", "current_balance", "is_active")
    list_filter = ("fund", "account_type", "currency", "is_active")
    search_fields = ("account_name", "bank_name", "account_number_masked")
    readonly_fields = ("created_at", "updated_at")


@admin.register(BankStatementImport)
class BankStatementImportAdmin(admin.ModelAdmin):
    list_display = ("original_filename", "bank_account", "status", "import_date", "imported_by", "total_rows", "imported_rows", "duplicate_rows")
    list_filter = ("status", "bank_account", "detected_currency")
    search_fields = ("original_filename", "notes")
    readonly_fields = ("import_date", "created_at", "updated_at")


@admin.register(BankStatementLine)
class BankStatementLineAdmin(admin.ModelAdmin):
    list_display = ("transaction_date", "bank_account", "description", "amount", "currency", "match_status", "matched_ledger_transaction")
    list_filter = ("bank_account", "match_status", "currency")
    search_fields = ("description", "reference", "row_hash", "notes")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Reconciliation)
class ReconciliationAdmin(admin.ModelAdmin):
    list_display = ("bank_account", "year", "month", "status", "closing_bank_balance", "system_cash_balance", "difference")
    list_filter = ("status", "bank_account", "year")
    search_fields = ("bank_account__account_name", "notes")
    readonly_fields = ("created_at", "updated_at")


@admin.register(MonthlyValuation)
class MonthlyValuationAdmin(admin.ModelAdmin):
    list_display = ("fund", "year", "month", "close_status", "closing_nav", "closing_units", "closing_unit_price")
    list_filter = ("fund", "close_status", "year")
    search_fields = ("fund__name", "close_notes", "review_notes", "approval_notes")
    readonly_fields = ("created_at", "updated_at", "prepared_at", "reviewed_at", "closed_at", "reopened_at")


@admin.register(MemberMonthlySnapshot)
class MemberMonthlySnapshotAdmin(admin.ModelAdmin):
    list_display = ("member", "fund", "year", "month", "closing_units", "unit_price", "closing_value")
    list_filter = ("fund", "year", "month")
    search_fields = ("member__user__email", "member__membership_number", "contribution_status_summary")
    readonly_fields = ("created_at", "updated_at")


@admin.register(MemberMonthlyStatement)
class MemberMonthlyStatementAdmin(admin.ModelAdmin):
    list_display = ("statement_reference", "member", "fund", "year", "month", "statement_version", "status", "closing_value")
    list_filter = ("fund", "status", "year", "month")
    search_fields = ("statement_reference", "member__user__email", "member__membership_number", "contribution_status_summary")
    readonly_fields = (
        "created_at",
        "updated_at",
        "generated_at",
        "published_at",
        "voided_at",
    )


@admin.register(InvestmentPolicySetting)
class InvestmentPolicySettingAdmin(admin.ModelAdmin):
    list_display = ("fund", "allow_investment_tracking", "require_founder_admin_approval_for_posting", "require_treasurer_review_before_posting")
    readonly_fields = ("created_at", "updated_at")


@admin.register(InvestmentAsset)
class InvestmentAssetAdmin(admin.ModelAdmin):
    list_display = ("asset_reference", "name", "asset_type", "status", "risk_rating", "liquidity_profile", "currency")
    list_filter = ("asset_type", "status", "risk_rating", "liquidity_profile", "fund")
    search_fields = ("asset_reference", "name", "identifier", "institution_or_broker")
    readonly_fields = ("created_at", "updated_at")


@admin.register(InvestmentTransaction)
class InvestmentTransactionAdmin(admin.ModelAdmin):
    list_display = ("transaction_reference", "asset", "transaction_type", "status", "transaction_date", "base_currency_amount", "linked_ledger_transaction")
    list_filter = ("transaction_type", "status", "fund", "currency")
    search_fields = ("transaction_reference", "asset__name", "counterparty", "notes", "evidence_hash")
    readonly_fields = ("created_at", "updated_at", "prepared_at", "reviewed_at", "approved_at", "posted_at", "reversed_at", "evidence_hash")


@admin.register(InvestmentHolding)
class InvestmentHoldingAdmin(admin.ModelAdmin):
    list_display = ("asset", "fund", "quantity", "average_cost", "total_cost", "base_currency_value", "last_valuation_date", "status")
    list_filter = ("status", "fund", "currency")
    search_fields = ("asset__name", "asset__asset_reference")
    readonly_fields = ("created_at", "updated_at")


@admin.register(InvestmentValuation)
class InvestmentValuationAdmin(admin.ModelAdmin):
    list_display = ("valuation_reference", "asset", "valuation_type", "status", "valuation_date", "base_currency_value", "confidence_level")
    list_filter = ("valuation_type", "status", "confidence_level", "fund", "currency")
    search_fields = ("valuation_reference", "asset__name", "valuation_source", "evidence_hash")
    readonly_fields = ("created_at", "updated_at", "prepared_at", "reviewed_at", "approved_at", "rejected_at", "evidence_hash")


@admin.register(InvestmentMonthlySnapshot)
class InvestmentMonthlySnapshotAdmin(admin.ModelAdmin):
    list_display = ("monthly_valuation", "asset", "quantity", "cost_basis", "base_currency_value", "unrealised_gain_loss", "snapshot_date")
    list_filter = ("monthly_valuation__fund", "snapshot_date", "currency")
    search_fields = ("asset__name", "asset__asset_reference")
    readonly_fields = ("created_at",)


@admin.register(InvestmentDecision)
class InvestmentDecisionAdmin(admin.ModelAdmin):
    list_display = ("decision_type", "asset", "investment_transaction", "investment_valuation", "actor", "previous_status", "new_status", "decision_date")
    list_filter = ("decision_type", "decision_date")
    search_fields = ("asset__name", "investment_transaction__transaction_reference", "investment_valuation__valuation_reference", "reason", "notes")
    readonly_fields = ("created_at", "decision_date")


@admin.register(InvestmentRiskPolicy)
class InvestmentRiskPolicyAdmin(admin.ModelAdmin):
    list_display = ("policy_reference", "fund", "status", "effective_date", "maximum_single_asset_allocation_percent", "maximum_high_risk_allocation_percent")
    list_filter = ("fund", "status", "effective_date")
    search_fields = ("policy_reference", "notes")
    readonly_fields = ("created_at", "updated_at", "approved_at")


@admin.register(InvestmentRiskReview)
class InvestmentRiskReviewAdmin(admin.ModelAdmin):
    list_display = ("review_reference", "fund", "review_type", "status", "review_date", "open_high", "open_critical")
    list_filter = ("fund", "review_type", "status", "review_date")
    search_fields = ("review_reference", "summary", "notes")
    readonly_fields = ("created_at", "updated_at", "started_at", "completed_at", "approved_at")


@admin.register(InvestmentRiskCheck)
class InvestmentRiskCheckAdmin(admin.ModelAdmin):
    list_display = ("check_reference", "fund", "check_type", "severity", "status", "asset", "detected_at")
    list_filter = ("fund", "check_type", "severity", "status")
    search_fields = ("check_reference", "description", "asset__name")
    readonly_fields = ("created_at", "updated_at", "detected_at", "resolved_at", "accepted_at")


@admin.register(InvestmentPolicyException)
class InvestmentPolicyExceptionAdmin(admin.ModelAdmin):
    list_display = ("exception_reference", "fund", "risk_check", "exception_type", "status", "expiry_date")
    list_filter = ("fund", "exception_type", "status", "expiry_date")
    search_fields = ("exception_reference", "reason", "mitigation_plan", "risk_check__check_reference")
    readonly_fields = ("created_at", "updated_at", "requested_at", "approved_at", "rejected_at", "revoked_at")


@admin.register(PortfolioPerformancePeriod)
class PortfolioPerformancePeriodAdmin(admin.ModelAdmin):
    list_display = ("period_reference", "fund", "period_type", "start_date", "end_date", "status", "opening_nav", "closing_nav", "total_return_amount")
    list_filter = ("fund", "period_type", "status")
    search_fields = ("period_reference", "notes")
    readonly_fields = ("created_at", "updated_at", "reviewed_at", "published_at")


@admin.register(AssetPerformanceRecord)
class AssetPerformanceRecordAdmin(admin.ModelAdmin):
    list_display = ("performance_period", "asset", "data_quality", "opening_value", "closing_value", "total_return_amount", "simple_return_percent")
    list_filter = ("data_quality", "performance_period__fund")
    search_fields = ("performance_period__period_reference", "asset__name", "notes")
    readonly_fields = ("created_at", "updated_at")


@admin.register(MemberPerformanceSummary)
class MemberPerformanceSummaryAdmin(admin.ModelAdmin):
    list_display = ("performance_period", "member", "member_visible", "data_quality", "opening_value", "closing_value", "estimated_member_gain_loss")
    list_filter = ("member_visible", "data_quality", "performance_period__fund")
    search_fields = ("performance_period__period_reference", "member__user__email", "member__membership_number", "notes")
    readonly_fields = ("created_at", "updated_at")


@admin.register(PerformanceReportDecision)
class PerformanceReportDecisionAdmin(admin.ModelAdmin):
    list_display = ("performance_period", "decision_type", "actor", "previous_status", "new_status", "decision_date")
    list_filter = ("decision_type", "decision_date")
    search_fields = ("performance_period__period_reference", "actor__email", "reason", "notes")
    readonly_fields = ("created_at", "decision_date")


@admin.register(PerformanceDataWarning)
class PerformanceDataWarningAdmin(admin.ModelAdmin):
    list_display = ("performance_period", "warning_type", "severity", "is_accepted", "created_at")
    list_filter = ("severity", "warning_type", "accepted_at")
    search_fields = ("performance_period__period_reference", "message", "acceptance_reason")
    readonly_fields = ("created_at", "accepted_at")


@admin.register(NotificationTemplate)
class NotificationTemplateAdmin(admin.ModelAdmin):
    list_display = ("template_reference", "name", "event_type", "template_type", "status", "is_system_default", "visible_to_members")
    list_filter = ("event_type", "template_type", "status", "is_system_default", "visible_to_members")
    search_fields = ("template_reference", "name", "subject_template", "body_text_template")
    readonly_fields = ("created_at", "updated_at")


@admin.register(NotificationMessage)
class NotificationMessageAdmin(admin.ModelAdmin):
    list_display = ("message_reference", "event_type", "channel", "recipient_email", "status", "priority", "queued_at", "sent_at")
    list_filter = ("event_type", "channel", "status", "priority")
    search_fields = ("message_reference", "recipient_email", "recipient_name", "subject", "related_reference")
    readonly_fields = ("created_at", "updated_at", "queued_at", "sent_at", "failed_at", "cancelled_at")


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "event_type", "email_enabled", "in_app_enabled", "digest_enabled")
    list_filter = ("event_type", "email_enabled", "in_app_enabled", "digest_enabled")
    search_fields = ("user__email",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(NotificationPolicySetting)
class NotificationPolicySettingAdmin(admin.ModelAdmin):
    list_display = ("fund", "email_sending_enabled", "development_email_mode", "default_from_email", "max_email_retries")
    readonly_fields = ("created_at", "updated_at")


@admin.register(NotificationEventLog)
class NotificationEventLogAdmin(admin.ModelAdmin):
    list_display = ("event_reference", "event_type", "status", "recipient_email", "created_at")
    list_filter = ("event_type", "status")
    search_fields = ("event_reference", "recipient_email", "related_object_type", "related_object_id", "details")
    readonly_fields = (
        "event_reference",
        "event_type",
        "actor",
        "recipient_user",
        "recipient_email",
        "related_object_type",
        "related_object_id",
        "status",
        "message",
        "details",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MonthCloseChecklist)
class MonthCloseChecklistAdmin(admin.ModelAdmin):
    list_display = ("monthly_valuation", "reconciliation_reconciled", "no_unmatched_bank_lines", "member_snapshots_generated", "investment_open_critical_risks")
    readonly_fields = ("created_at", "updated_at")


@admin.register(LoanPolicySetting)
class LoanPolicySettingAdmin(admin.ModelAdmin):
    list_display = ("fund", "allow_loans", "require_guarantors", "maximum_active_loans_per_member", "interest_enabled")
    readonly_fields = ("created_at", "updated_at")


@admin.register(LoanProduct)
class LoanProductAdmin(admin.ModelAdmin):
    list_display = ("product_reference", "name", "status", "minimum_amount", "maximum_amount", "currency")
    list_filter = ("status", "fund", "currency")
    search_fields = ("product_reference", "name", "description")
    readonly_fields = ("created_at", "updated_at")


@admin.register(LoanApplication)
class LoanApplicationAdmin(admin.ModelAdmin):
    list_display = ("application_reference", "applicant_user", "loan_product", "requested_amount", "status", "eligibility_status")
    list_filter = ("status", "eligibility_status", "fund")
    search_fields = ("application_reference", "applicant_user__email", "proposed_purpose")
    readonly_fields = ("created_at", "updated_at", "submitted_at", "reviewed_at", "approved_at", "rejected_at", "withdrawn_at")


@admin.register(LoanGuarantor)
class LoanGuarantorAdmin(admin.ModelAdmin):
    list_display = ("loan_application", "guarantor_user", "status", "guaranteed_amount", "requested_at")
    list_filter = ("status",)
    search_fields = ("loan_application__application_reference", "guarantor_user__email")
    readonly_fields = ("created_at", "updated_at", "accepted_at", "declined_at")


@admin.register(LoanApplicationDecision)
class LoanApplicationDecisionAdmin(admin.ModelAdmin):
    list_display = ("loan_application", "decision_type", "actor", "previous_status", "new_status", "decision_date")
    list_filter = ("decision_type", "decision_date")
    search_fields = ("loan_application__application_reference", "actor__email", "reason", "notes")
    readonly_fields = ("created_at", "decision_date")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LoanAccount)
class LoanAccountAdmin(admin.ModelAdmin):
    list_display = ("loan_reference", "member", "status", "principal_amount", "total_repaid_amount", "outstanding_total")
    list_filter = ("status", "fund", "currency")
    search_fields = ("loan_reference", "member__user__email", "loan_application__application_reference")
    readonly_fields = ("created_at", "approved_at", "disbursed_at", "reversed_at")


@admin.register(LoanDisbursementEvidence)
class LoanDisbursementEvidenceAdmin(admin.ModelAdmin):
    list_display = ("loan_account", "evidence_type", "amount", "verification_status", "uploaded_by", "uploaded_at")
    list_filter = ("evidence_type", "verification_status", "currency")
    search_fields = ("loan_account__loan_reference", "bank_reference", "file_hash")
    readonly_fields = ("uploaded_at", "verified_at", "file_hash")


@admin.register(LoanRepaymentSchedule)
class LoanRepaymentScheduleAdmin(admin.ModelAdmin):
    list_display = ("loan_account", "installment_number", "due_date", "total_due", "total_paid", "status")
    list_filter = ("status", "due_date")
    search_fields = ("loan_account__loan_reference",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(LoanRepayment)
class LoanRepaymentAdmin(admin.ModelAdmin):
    list_display = ("repayment_reference", "loan_account", "amount", "repayment_date", "status")
    list_filter = ("status", "source", "currency")
    search_fields = ("repayment_reference", "loan_account__loan_reference", "notes")
    readonly_fields = ("created_at", "updated_at", "posted_at", "reversed_at")


@admin.register(LoanAccountDecision)
class LoanAccountDecisionAdmin(admin.ModelAdmin):
    list_display = ("loan_account", "decision_type", "actor", "previous_status", "new_status", "decision_date")
    list_filter = ("decision_type", "decision_date")
    search_fields = ("loan_account__loan_reference", "actor__email", "reason", "notes")
    readonly_fields = ("created_at", "decision_date")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LoanArrearsRecord)
class LoanArrearsRecordAdmin(admin.ModelAdmin):
    list_display = ("arrears_reference", "loan_account", "member", "status", "severity", "days_overdue", "total_overdue")
    list_filter = ("status", "severity", "arrears_stage")
    search_fields = ("arrears_reference", "loan_account__loan_reference", "member__user__email")
    readonly_fields = ("arrears_reference", "detected_at", "created_at", "updated_at")


@admin.register(LoanGuarantorExposure)
class LoanGuarantorExposureAdmin(admin.ModelAdmin):
    list_display = ("exposure_reference", "loan_account", "guarantor_member", "current_exposure_amount", "status", "last_calculated_at")
    list_filter = ("status",)
    search_fields = ("exposure_reference", "loan_account__loan_reference", "guarantor_member__user__email")
    readonly_fields = ("exposure_reference", "last_calculated_at", "created_at", "updated_at")


@admin.register(LoanReminderRecord)
class LoanReminderRecordAdmin(admin.ModelAdmin):
    list_display = ("reminder_reference", "loan_account", "reminder_type", "status", "scheduled_for")
    list_filter = ("reminder_type", "status")
    search_fields = ("reminder_reference", "loan_account__loan_reference", "member__user__email")
    readonly_fields = ("reminder_reference", "created_at", "updated_at")


@admin.register(LoanRestructureRequest)
class LoanRestructureRequestAdmin(admin.ModelAdmin):
    list_display = ("restructure_reference", "loan_account", "member", "request_type", "status", "created_at")
    list_filter = ("request_type", "status")
    search_fields = ("restructure_reference", "loan_account__loan_reference", "member__user__email")
    readonly_fields = ("restructure_reference", "created_at", "updated_at")


@admin.register(LoanWriteOffRequest)
class LoanWriteOffRequestAdmin(admin.ModelAdmin):
    list_display = ("writeoff_reference", "loan_account", "member", "writeoff_type", "status", "requested_total_writeoff")
    list_filter = ("writeoff_type", "status")
    search_fields = ("writeoff_reference", "loan_account__loan_reference", "member__user__email")
    readonly_fields = ("writeoff_reference", "created_at", "updated_at")


@admin.register(LoanCollectionNote)
class LoanCollectionNoteAdmin(admin.ModelAdmin):
    list_display = ("note_reference", "loan_account", "note_type", "visibility", "created_by", "created_at")
    list_filter = ("note_type", "visibility")
    search_fields = ("note_reference", "loan_account__loan_reference", "member__user__email")
    readonly_fields = ("note_reference", "created_at", "updated_at")


@admin.register(LoanControlDecision)
class LoanControlDecisionAdmin(admin.ModelAdmin):
    list_display = ("loan_account", "decision_type", "actor", "decision_date")
    list_filter = ("decision_type",)
    search_fields = ("loan_account__loan_reference", "actor__email")
    readonly_fields = (
        "loan_account",
        "arrears_record",
        "restructure_request",
        "writeoff_request",
        "decision_type",
        "actor",
        "previous_status",
        "new_status",
        "decision_date",
        "reason",
        "notes",
        "linked_governance_decision",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(WithdrawalPolicySetting)
class WithdrawalPolicySettingAdmin(admin.ModelAdmin):
    list_display = ("fund", "default_notice_period_days", "maximum_payout_delay_days", "allow_partial_withdrawals", "require_admin_approval")
    readonly_fields = ("created_at", "updated_at")


@admin.register(WithdrawalRequest)
class WithdrawalRequestAdmin(admin.ModelAdmin):
    list_display = ("request_reference", "member", "fund", "request_type", "status", "estimated_payout", "valuation_year", "valuation_month")
    list_filter = ("fund", "request_type", "status", "liquidity_status")
    search_fields = ("request_reference", "member__user__email", "member__membership_number", "reason")
    readonly_fields = (
        "created_at",
        "updated_at",
        "submitted_at",
        "reviewed_at",
        "approved_at",
        "rejected_at",
        "cancelled_at",
    )


@admin.register(WithdrawalDecision)
class WithdrawalDecisionAdmin(admin.ModelAdmin):
    list_display = ("withdrawal_request", "decision_type", "actor", "previous_status", "new_status", "decision_date")
    list_filter = ("decision_type", "decision_date")
    search_fields = ("withdrawal_request__request_reference", "actor__email", "reason", "notes")
    readonly_fields = ("created_at", "decision_date")


@admin.register(WithdrawalExecution)
class WithdrawalExecutionAdmin(admin.ModelAdmin):
    list_display = ("execution_reference", "withdrawal_request", "member", "status", "execution_type", "units_to_redeem", "net_payout_amount", "created_at")
    list_filter = ("status", "execution_type", "valuation_basis", "fund")
    search_fields = ("execution_reference", "withdrawal_request__request_reference", "member__user__email", "notes")
    readonly_fields = (
        "created_at",
        "updated_at",
        "prepared_at",
        "reviewed_at",
        "approved_at",
        "executed_at",
        "payment_recorded_at",
        "completed_at",
        "cancelled_at",
        "reversed_at",
    )


@admin.register(WithdrawalPaymentEvidence)
class WithdrawalPaymentEvidenceAdmin(admin.ModelAdmin):
    list_display = ("execution", "evidence_type", "amount", "currency", "payment_date", "verification_status", "uploaded_by", "uploaded_at")
    list_filter = ("evidence_type", "verification_status", "currency")
    search_fields = ("execution__execution_reference", "bank_reference", "payee_name", "file_hash", "notes")
    readonly_fields = ("uploaded_at", "verified_at", "file_hash")


@admin.register(WithdrawalExecutionDecision)
class WithdrawalExecutionDecisionAdmin(admin.ModelAdmin):
    list_display = ("execution", "decision_type", "actor", "previous_status", "new_status", "decision_date")
    list_filter = ("decision_type", "decision_date")
    search_fields = ("execution__execution_reference", "actor__email", "reason", "notes")
    readonly_fields = ("created_at", "decision_date")


@admin.register(DistributionPolicySetting)
class DistributionPolicySettingAdmin(admin.ModelAdmin):
    list_display = ("fund", "allow_distributions", "distribution_label", "entitlement_basis", "member_visible")
    list_filter = ("allow_distributions", "distribution_label", "entitlement_basis", "member_visible")
    readonly_fields = ("created_at", "updated_at")


@admin.register(DistributionDeclaration)
class DistributionDeclarationAdmin(admin.ModelAdmin):
    list_display = ("declaration_reference", "fund", "title", "status", "entitlement_basis", "total_distribution_amount", "eligibility_date")
    list_filter = ("status", "distribution_type", "source_basis", "entitlement_basis")
    search_fields = ("declaration_reference", "title")
    readonly_fields = ("created_at", "updated_at")


@admin.register(DistributionEntitlement)
class DistributionEntitlementAdmin(admin.ModelAdmin):
    list_display = ("entitlement_reference", "distribution_declaration", "member", "status", "payment_status", "net_amount", "paid_amount", "outstanding_amount")
    list_filter = ("status", "payment_status")
    search_fields = ("entitlement_reference", "distribution_declaration__declaration_reference", "member__user__email")
    readonly_fields = ("created_at", "updated_at")


@admin.register(DistributionPaymentEvidence)
class DistributionPaymentEvidenceAdmin(admin.ModelAdmin):
    list_display = ("evidence_reference", "distribution_declaration", "member", "evidence_type", "verification_status", "amount", "payment_date")
    list_filter = ("evidence_type", "verification_status")
    search_fields = ("evidence_reference", "distribution_declaration__declaration_reference", "member__user__email", "bank_reference")
    readonly_fields = ("uploaded_at", "verified_at", "file_hash")


@admin.register(DistributionDecision)
class DistributionDecisionAdmin(admin.ModelAdmin):
    list_display = ("distribution_declaration", "decision_type", "actor", "previous_status", "new_status", "decision_date")
    list_filter = ("decision_type", "decision_date")
    search_fields = ("distribution_declaration__declaration_reference", "actor__email", "reason")
    readonly_fields = ("created_at", "decision_date")


@admin.register(GovernanceDocument)
class GovernanceDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "document_type", "version", "status", "is_current", "visibility", "requires_acknowledgement")
    list_filter = ("document_type", "status", "visibility", "is_current", "requires_acknowledgement")
    search_fields = ("title", "version", "summary", "file_hash")
    readonly_fields = ("file_hash", "created_at", "updated_at", "approved_date")


@admin.register(DocumentAcknowledgement)
class DocumentAcknowledgementAdmin(admin.ModelAdmin):
    list_display = ("document", "member", "status", "due_date", "acknowledged_at", "waived_at")
    list_filter = ("status", "due_date")
    search_fields = ("document__title", "member__user__email", "member__membership_number", "acknowledgement_text")
    readonly_fields = ("created_at", "updated_at", "acknowledged_at", "waived_at")


@admin.register(GovernanceDecision)
class GovernanceDecisionAdmin(admin.ModelAdmin):
    list_display = ("title", "decision_type", "status", "proposed_by", "decision_date", "approved_by")
    list_filter = ("decision_type", "status", "voting_method")
    search_fields = ("title", "description", "rationale", "meeting_reference")
    readonly_fields = ("created_at", "updated_at", "proposed_at")


@admin.register(MeetingRecord)
class MeetingRecordAdmin(admin.ModelAdmin):
    list_display = ("title", "meeting_type", "meeting_date", "status", "chaired_by", "recorded_by")
    list_filter = ("meeting_type", "status", "meeting_date")
    search_fields = ("title", "agenda", "minutes", "decisions_summary")
    filter_horizontal = ("attendees", "linked_documents", "linked_decisions")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ScenarioTest)
class ScenarioTestAdmin(admin.ModelAdmin):
    list_display = ("title", "scenario_type", "risk_rating", "status", "constitution_update_required", "policy_update_required")
    list_filter = ("scenario_type", "risk_rating", "status", "constitution_update_required", "policy_update_required")
    search_fields = ("title", "description", "expected_rule_outcome", "gaps_found")
    readonly_fields = ("created_at", "reviewed_at", "resolved_at")


@admin.register(MemberInvitation)
class MemberInvitationAdmin(admin.ModelAdmin):
    list_display = ("email", "full_name", "fund", "intended_role", "status", "expires_at", "sent_at", "accepted_at")
    list_filter = ("status", "intended_role", "fund")
    search_fields = ("email", "full_name", "invitation_token", "message")
    readonly_fields = ("invitation_token", "created_at", "updated_at", "sent_at", "accepted_at", "cancelled_at")


@admin.register(MembershipApplication)
class MembershipApplicationAdmin(admin.ModelAdmin):
    list_display = ("full_name", "email", "fund", "status", "submitted_at", "approved_at", "converted_member")
    list_filter = ("status", "fund")
    search_fields = ("full_name", "email", "source_of_funds", "reason_for_joining", "admin_notes")
    readonly_fields = ("created_at", "updated_at", "submitted_at", "approved_at", "rejected_at")


@admin.register(ApplicationDecision)
class ApplicationDecisionAdmin(admin.ModelAdmin):
    list_display = ("application", "decision_type", "actor", "previous_status", "new_status", "decision_date")
    list_filter = ("decision_type", "new_status")
    search_fields = ("application__full_name", "application__email", "actor__email", "reason", "notes")
    readonly_fields = ("created_at", "decision_date")


@admin.register(OnboardingChecklist)
class OnboardingChecklistAdmin(admin.ModelAdmin):
    list_display = ("member", "fund", "onboarding_status", "required_documents_acknowledged", "initial_contribution_schedule_created", "completed_at")
    list_filter = ("onboarding_status", "fund", "required_documents_acknowledged")
    search_fields = ("member__user__email", "member__membership_number", "blockers")
    readonly_fields = ("created_at", "updated_at", "completed_at")


@admin.register(MembershipPolicySetting)
class MembershipPolicySettingAdmin(admin.ModelAdmin):
    list_display = ("fund", "invitation_expiry_days", "require_source_of_funds", "maximum_requested_shares", "default_new_member_role")
    readonly_fields = ("created_at", "updated_at")


@admin.register(BackupRecord)
class BackupRecordAdmin(admin.ModelAdmin):
    list_display = ("backup_reference", "backup_type", "status", "filename", "file_size_bytes", "created_by", "created_at", "verified_at")
    list_filter = ("backup_type", "status", "encrypted")
    search_fields = ("backup_reference", "filename", "notes", "error_message")
    readonly_fields = ("created_at", "completed_at", "verified_at", "restore_tested_at")


@admin.register(RestoreTestRecord)
class RestoreTestRecordAdmin(admin.ModelAdmin):
    list_display = ("test_reference", "backup_record", "status", "test_environment", "tested_by", "started_at", "completed_at")
    list_filter = ("status", "test_environment")
    search_fields = ("test_reference", "objects_checked_summary", "notes", "error_message")
    readonly_fields = ("created_at", "updated_at", "started_at", "completed_at")


@admin.register(DataExportRecord)
class DataExportRecordAdmin(admin.ModelAdmin):
    list_display = ("export_reference", "export_type", "status", "filename", "file_size_bytes", "exported_by", "exported_at")
    list_filter = ("export_type", "status")
    search_fields = ("export_reference", "filename", "notes", "error_message")
    readonly_fields = ("created_at", "updated_at", "exported_at")


@admin.register(Phase1ReadinessCheck)
class Phase1ReadinessCheckAdmin(admin.ModelAdmin):
    list_display = ("check_reference", "title", "category", "priority", "status", "owner", "completed_at")
    list_filter = ("category", "priority", "status")
    search_fields = ("check_reference", "title", "description", "expected_result", "actual_result", "evidence_notes")
    readonly_fields = ("created_at", "updated_at", "completed_at")


@admin.register(PilotRunbookStep)
class PilotRunbookStepAdmin(admin.ModelAdmin):
    list_display = ("step_reference", "phase", "sequence_number", "title", "assigned_role", "status", "completed_at")
    list_filter = ("phase", "assigned_role", "status")
    search_fields = ("step_reference", "title", "description", "expected_output", "notes")
    readonly_fields = ("created_at", "updated_at", "completed_at")


@admin.register(PilotIssue)
class PilotIssueAdmin(admin.ModelAdmin):
    list_display = ("issue_reference", "title", "issue_type", "severity", "status", "reported_by", "assigned_to", "resolved_at")
    list_filter = ("issue_type", "severity", "status")
    search_fields = ("issue_reference", "title", "description", "impact", "proposed_resolution", "resolution_notes")
    readonly_fields = ("created_at", "updated_at", "resolved_at")


@admin.register(ResetRunRecord)
class ResetRunRecordAdmin(admin.ModelAdmin):
    list_display = ("run_reference", "mode", "status", "requested_by", "kept_admin_email", "started_at", "completed_at")
    list_filter = ("mode", "status")
    search_fields = ("run_reference", "kept_admin_email", "summary", "error_message")
    readonly_fields = ("started_at", "completed_at")


@admin.register(RemediationPolicySetting)
class RemediationPolicySettingAdmin(admin.ModelAdmin):
    list_display = ("fund", "remediation_enabled", "require_evidence_for_resolution", "block_pre_live_signoff_on_open_critical", "updated_by", "updated_at")
    list_filter = ("remediation_enabled", "require_evidence_for_resolution")
    readonly_fields = ("created_at", "updated_at")


@admin.register(RemediationPlan)
class RemediationPlanAdmin(admin.ModelAdmin):
    list_display = ("plan_reference", "title", "fund", "severity", "plan_type", "status", "owner_user", "target_completion_date")
    list_filter = ("status", "severity", "plan_type", "fund")
    search_fields = ("plan_reference", "title", "description", "notes")
    readonly_fields = ("created_at", "updated_at", "approved_at", "signed_off_at", "rejected_at", "cancelled_at")


@admin.register(RemediationPlanIssue)
class RemediationPlanIssueAdmin(admin.ModelAdmin):
    list_display = ("remediation_plan", "integrity_issue", "status", "linked_by", "linked_at", "removed_at")
    list_filter = ("status",)
    search_fields = ("remediation_plan__plan_reference", "integrity_issue__issue_reference", "notes", "removal_reason")
    readonly_fields = ("linked_at", "created_at", "updated_at", "removed_at")


@admin.register(RemediationTask)
class RemediationTaskAdmin(admin.ModelAdmin):
    list_display = ("task_reference", "remediation_plan", "title", "task_type", "status", "priority", "assigned_to", "due_date")
    list_filter = ("status", "task_type", "priority", "assigned_role")
    search_fields = ("task_reference", "title", "description", "source_workflow_reference", "notes")
    readonly_fields = ("created_at", "updated_at", "completed_at", "reviewed_at", "rejected_at")


@admin.register(RemediationEvidence)
class RemediationEvidenceAdmin(admin.ModelAdmin):
    list_display = ("evidence_reference", "remediation_plan", "title", "evidence_type", "verification_status", "uploaded_by", "uploaded_at")
    list_filter = ("evidence_type", "verification_status")
    search_fields = ("evidence_reference", "title", "description", "source_reference", "file_hash", "notes")
    readonly_fields = ("uploaded_at", "verified_at", "rejected_at", "created_at", "updated_at")


@admin.register(RemediationReview)
class RemediationReviewAdmin(admin.ModelAdmin):
    list_display = ("review_reference", "remediation_plan", "reviewer", "review_type", "status", "reviewed_at")
    list_filter = ("review_type", "status")
    search_fields = ("review_reference", "remediation_plan__plan_reference", "review_notes")
    readonly_fields = ("created_at", "updated_at", "reviewed_at")


@admin.register(RemediationException)
class RemediationExceptionAdmin(admin.ModelAdmin):
    list_display = ("exception_reference", "integrity_issue", "exception_type", "status", "accepted_by", "expires_at")
    list_filter = ("exception_type", "status")
    search_fields = ("exception_reference", "integrity_issue__issue_reference", "reason", "notes")
    readonly_fields = ("effective_from", "accepted_at", "reviewed_at", "revoked_at", "created_at", "updated_at")


@admin.register(OperationalSignoffChecklist)
class OperationalSignoffChecklistAdmin(admin.ModelAdmin):
    list_display = ("checklist_reference", "title", "fund", "checklist_type", "status", "unresolved_blocker_count", "signed_off_at")
    list_filter = ("checklist_type", "status", "fund")
    search_fields = ("checklist_reference", "title", "data_quality_summary", "notes")
    readonly_fields = ("created_at", "updated_at", "signed_off_at", "rejected_at")


@admin.register(OperationalSignoffItem)
class OperationalSignoffItemAdmin(admin.ModelAdmin):
    list_display = ("item_reference", "checklist", "category", "title", "status", "severity", "checked_at")
    list_filter = ("category", "status", "severity")
    search_fields = ("item_reference", "title", "description", "notes", "waiver_reason")
    readonly_fields = ("created_at", "updated_at", "checked_at", "waived_at")


@admin.register(RemediationDecision)
class RemediationDecisionAdmin(admin.ModelAdmin):
    list_display = ("decision_type", "remediation_plan", "remediation_task", "integrity_issue", "actor", "decision_date")
    list_filter = ("decision_type",)
    search_fields = ("reason", "notes", "remediation_plan__plan_reference", "remediation_task__task_reference", "integrity_issue__issue_reference")
    readonly_fields = ("created_at", "decision_date")
    CleanPilotDatasetRun,


@admin.register(StagingServerProfile)
class StagingServerProfileAdmin(admin.ModelAdmin):
    list_display = ("profile_reference", "name", "environment_type", "status", "external_users_allowed", "created_at")
    list_filter = ("environment_type", "status", "external_users_allowed")
    search_fields = ("profile_reference", "name", "domain_placeholder", "repo_url_redacted", "notes")
    readonly_fields = ("created_at", "updated_at")


@admin.register(StagingDeploymentRehearsal)
class StagingDeploymentRehearsalAdmin(admin.ModelAdmin):
    list_display = ("rehearsal_reference", "title", "staging_server_profile", "mode", "status", "execute_remote", "started_at", "completed_at")
    list_filter = ("mode", "status", "execute_remote")
    search_fields = ("rehearsal_reference", "title", "target_branch", "target_commit", "overall_summary")
    readonly_fields = ("created_at", "updated_at", "started_at", "completed_at", "evidence_archive_checksum_sha256")


@admin.register(StagingDeploymentRehearsalStep)
class StagingDeploymentRehearsalStepAdmin(admin.ModelAdmin):
    list_display = ("step_reference", "rehearsal", "sequence", "category", "status", "severity", "remote_execution_allowed")
    list_filter = ("category", "status", "severity", "remote_execution_allowed")
    search_fields = ("step_reference", "title", "description", "actual_result", "remediation_hint")
    readonly_fields = ("created_at", "updated_at", "checked_at")


@admin.register(StagingRemoteEnvironmentCheck)
class StagingRemoteEnvironmentCheckAdmin(admin.ModelAdmin):
    list_display = ("check_reference", "staging_server_profile", "check_mode", "status", "connection_status", "execute_remote", "created_at")
    list_filter = ("check_mode", "status", "connection_status", "execute_remote")
    search_fields = ("check_reference", "overall_summary", "safe_command_preview")
    readonly_fields = ("created_at", "updated_at")


@admin.register(StagingSmokeTestRun)
class StagingSmokeTestRunAdmin(admin.ModelAdmin):
    list_display = ("smoke_reference", "rehearsal", "run_mode", "status", "base_url", "created_at")
    list_filter = ("run_mode", "status")
    search_fields = ("smoke_reference", "base_url", "overall_summary")
    readonly_fields = ("created_at", "updated_at")


@admin.register(StagingBackupRestoreDrill)
class StagingBackupRestoreDrillAdmin(admin.ModelAdmin):
    list_display = ("drill_reference", "rehearsal", "drill_mode", "status", "restore_target", "destructive_restore_used", "created_at")
    list_filter = ("drill_mode", "status", "destructive_restore_used")
    search_fields = ("drill_reference", "backup_reference", "restore_target", "overall_summary", "evidence_reference")
    readonly_fields = ("created_at", "updated_at")


@admin.register(StagingDeploymentApproval)
class StagingDeploymentApprovalAdmin(admin.ModelAdmin):
    list_display = ("approval_reference", "title", "rehearsal", "status", "approval_scope", "open_critical_count", "open_high_count", "created_at")
    list_filter = ("status", "approval_scope")
    search_fields = ("approval_reference", "title", "conditions", "blockers_summary", "accepted_risks_summary")
    readonly_fields = ("created_at", "updated_at", "submitted_at", "approved_at", "rejected_at")


@admin.register(StagingDeploymentRehearsalDecision)
class StagingDeploymentRehearsalDecisionAdmin(admin.ModelAdmin):
    list_display = ("decision_date", "decision_type", "server_profile", "rehearsal", "step", "approval", "actor")
    list_filter = ("decision_type", "new_status")
    search_fields = ("reason", "notes", "server_profile__profile_reference", "rehearsal__rehearsal_reference", "approval__approval_reference")
    readonly_fields = ("created_at", "decision_date")


@admin.register(LocalHostingProfile)
class LocalHostingProfileAdmin(admin.ModelAdmin):
    list_display = ("profile_reference", "name", "hostname", "tunnel_name", "is_active", "created_at")
    list_filter = ("is_active", "access_method", "docker_mode", "database_mode")
    search_fields = ("profile_reference", "name", "hostname", "tunnel_name", "access_application_name")


@admin.register(CloudflareAccessEvidence)
class CloudflareAccessEvidenceAdmin(admin.ModelAdmin):
    list_display = ("evidence_reference", "profile", "application_domain", "status", "approved_user_count", "verified_at")
    list_filter = ("status", "exact_email_allowlist_confirmed", "wildcard_email_rule_confirmed_absent", "otp_required_confirmed")
    search_fields = ("evidence_reference", "application_name", "application_domain", "policy_name")


@admin.register(LocalAccessWindow)
class LocalAccessWindowAdmin(admin.ModelAdmin):
    list_display = ("window_reference", "title", "profile", "status", "mode", "planned_start_at", "planned_end_at")
    list_filter = ("status", "mode", "external_users_allowed_during_window")
    search_fields = ("window_reference", "title", "profile__profile_reference")

    def has_change_permission(self, request, obj=None):
        return not (obj and (obj.founder_pilot or hasattr(obj, "three_user_pilot"))) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False


class FounderPilotRelatedReadOnlyMixin:
    def has_change_permission(self, request, obj=None):
        return not (obj and (obj.window.founder_pilot or hasattr(obj.window, "three_user_pilot"))) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "window":
            kwargs["queryset"] = LocalAccessWindow.objects.filter(founder_pilot=False, three_user_pilot__isnull=True)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(LocalAccessWindowAllowedUser)
class LocalAccessWindowAllowedUserAdmin(FounderPilotRelatedReadOnlyMixin, admin.ModelAdmin):
    list_display = ("allowed_reference", "window", "email", "role", "status", "approved_at")
    list_filter = ("status", "can_access_member_portal", "can_submit_requests", "can_download_statements")
    search_fields = ("allowed_reference", "email", "role", "window__window_reference")


@admin.register(LocalAccessWindowChecklistItem)
class LocalAccessWindowChecklistItemAdmin(FounderPilotRelatedReadOnlyMixin, admin.ModelAdmin):
    list_display = ("item_reference", "window", "phase", "title", "severity", "required", "status")
    list_filter = ("phase", "severity", "required", "status")
    search_fields = ("item_reference", "title", "window__window_reference")


@admin.register(LocalAccessWindowPreflightRun)
class LocalAccessWindowPreflightRunAdmin(FounderPilotRelatedReadOnlyMixin, admin.ModelAdmin):
    list_display = ("run_reference", "window", "status", "critical_failures", "high_warnings", "created_at")
    list_filter = ("status",)
    search_fields = ("run_reference", "window__window_reference", "command_output")


@admin.register(LocalAccessWindowBackupEvidence)
class LocalAccessWindowBackupEvidenceAdmin(FounderPilotRelatedReadOnlyMixin, admin.ModelAdmin):
    list_display = ("evidence_reference", "window", "phase", "status", "backup_file_reference", "created_at")
    list_filter = ("phase", "status")
    search_fields = ("evidence_reference", "window__window_reference", "backup_file_reference", "checksum")


@admin.register(LocalAccessWindowNotification)
class LocalAccessWindowNotificationAdmin(admin.ModelAdmin):
    list_display = ("notification_reference", "window", "notification_type", "audience", "status", "sent_at")
    list_filter = ("notification_type", "status")
    search_fields = ("notification_reference", "window__window_reference", "subject", "audience")


@admin.register(LocalAccessWindowIncident)
class LocalAccessWindowIncidentAdmin(admin.ModelAdmin):
    list_display = ("incident_reference", "window", "severity", "title", "status", "reported_at")
    list_filter = ("severity", "status")
    search_fields = ("incident_reference", "window__window_reference", "title", "description")


@admin.register(LocalAccessWindowDecision)
class LocalAccessWindowDecisionAdmin(FounderPilotRelatedReadOnlyMixin, admin.ModelAdmin):
    list_display = ("decision_reference", "window", "decision_type", "old_status", "new_status", "created_by", "created_at")
    list_filter = ("decision_type", "created_at")
    search_fields = ("decision_reference", "window__window_reference", "rationale")
    readonly_fields = ("created_at",)


@admin.register(LocalAccessWindowEvidenceArchive)
class LocalAccessWindowEvidenceArchiveAdmin(FounderPilotRelatedReadOnlyMixin, admin.ModelAdmin):
    list_display = ("archive_reference", "window", "archive_filename", "status", "size_bytes", "generated_at")
    list_filter = ("status", "generated_at")
    search_fields = ("archive_reference", "window__window_reference", "archive_filename", "checksum")


from .models import (FounderPilotSignoff, LiveAccessVerificationCheck, LiveAccessVerificationRun,
                     ThreeUserPilotRun, ThreeUserPilotParticipant, ThreeUserAccessReview,
                     ThreeUserPilotCheck, ThreeUserPilotSignoff)


@admin.register(FounderPilotSignoff, LiveAccessVerificationCheck, LiveAccessVerificationRun,
                ThreeUserPilotRun, ThreeUserPilotParticipant, ThreeUserAccessReview,
                ThreeUserPilotCheck, ThreeUserPilotSignoff)
class LiveVerificationReadOnlyAdmin(admin.ModelAdmin):
    def has_view_permission(self, request, obj=None):
        from .local_access_windows import can_view_local_access_windows
        return can_view_local_access_windows(request.user)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)
