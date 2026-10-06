from decimal import Decimal
import csv
import json
import mimetypes
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q, Sum
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.forms import UserPreferenceForm
from accounts.models import MemberProfile, Role, UserPreference
from .forms import (
    AcceptanceCaseActionForm,
    AcceptanceEvidenceForm,
    AcceptanceReportForm,
    AcceptanceTestPackForm,
    BackupCreateForm,
    BankAccountForm,
    BankCsvUploadForm,
    BankLineDuplicateForm,
    BankLineFilterForm,
    CsvMappingForm,
    ContributionPaymentForm,
    ContributionScheduleFilterForm,
    DataExportCreateForm,
    DistributionActionForm,
    DistributionDeclarationForm,
    DistributionEntitlementAdjustmentForm,
    DistributionMarkPaidForm,
    DistributionPaymentEvidenceForm,
    DistributionPolicyForm,
    GenerateContributionSchedulesForm,
    DocumentAcknowledgementForm,
    GovernanceActionForm,
    GovernanceDecisionForm,
    GovernanceDocumentForm,
    IntegrityIssueActionForm,
    IntegrityIssueFilterForm,
    IntegrityPolicyForm,
    IntegrityReportForm,
    IntegrityRunForm,
    OperationalSignoffChecklistForm,
    InvestmentActionForm,
    InvestmentAssetForm,
    InvestmentAssetStatusForm,
    InvestmentPolicyExceptionDecisionForm,
    InvestmentPolicyExceptionForm,
    InvestmentPolicyForm,
    InvestmentRiskAcceptForm,
    InvestmentRiskPolicyForm,
    InvestmentRiskResolveForm,
    InvestmentRiskReviewRunForm,
    InvestmentTransactionForm,
    InvestmentValuationForm,
    LedgerFilterForm,
    LedgerTransactionForm,
    LinkLedgerTransactionForm,
    LoanActionForm,
    LoanApplicationForm,
    LoanCollectionNoteForm,
    LoanDisbursementEvidenceForm,
    LoanGuaranteeResponseForm,
    LoanGovernanceActionForm,
    LoanGuarantorForm,
    LoanPolicyForm,
    LoanProductForm,
    LoanReminderFilterForm,
    LoanRepaymentForm,
    LoanRestructureRequestForm,
    LoanRiskPolicyForm,
    LoanWriteOffRequestForm,
    MatchLedgerForm,
    MatchScheduleForm,
    ApplicationActionForm,
    InvitationAcceptForm,
    MemberInvitationForm,
    MembershipPolicySettingForm,
    MeetingRecordForm,
    MonthCloseActionForm,
    MonthCloseChecklistReviewForm,
    MonthlyValuationPrepareForm,
    NotificationActionForm,
    NotificationPolicyForm,
    NotificationPreferenceForm,
    NotificationTemplateForm,
    ReconciliationActionForm,
    ReconciliationForm,
    ReportingActionForm,
    ReportingPeriodForm,
    RemediationEvidenceForm,
    RemediationExceptionForm,
    RemediationIssueLinkForm,
    RemediationPlanActionForm,
    RemediationPlanForm,
    RemediationPlanIssueRemoveForm,
    RemediationPolicyForm,
    RemediationReportForm,
    RemediationReviewForm,
    RemediationTaskActionForm,
    RemediationTaskForm,
    ReversalForm,
    RestoreTestActionForm,
    ScheduleReasonForm,
    ScenarioResolveForm,
    ScenarioTestForm,
    StatementActionReasonForm,
    StatementFilterForm,
    StatementGenerateForm,
    OnboardingCompleteForm,
    PerformanceActionForm,
    PerformancePeriodForm,
    FounderPilotSetupForm,
    Phase1ReadinessCheckForm,
    PilotIssueForm,
    PilotRunbookStepForm,
    PilotSignoffPackForm,
    PrepareLivePilotForm,
    ProductionSimulationActionForm,
    ProductionSimulationPolicyForm,
    ProductionPreflightActionForm,
    ProductionPreflightCheckForm,
    ProductionPreflightReportForm,
    ProductionSimulationReportForm,
    LargeStaticAssetDecisionForm,
    SourceHandoffSnapshotForm,
    ProductionSimulationRunForm,
    ReadinessBlockerClosurePlanForm,
    ReadinessClosureItemActionForm,
    ReadinessClosurePlanActionForm,
    ReadinessClosureReportForm,
    ReadinessGoNoGoActionForm,
    ReadinessGoNoGoApprovalForm,
    StagingActivationActionForm,
    StagingActivationReportForm,
    StagingBackupRestoreDrillForm,
    StagingDeploymentApprovalForm,
    StagingDeploymentActionForm,
    StagingDeploymentDryRunForm,
    StagingDeploymentReportForm,
    StagingDeploymentRehearsalForm,
    StagingEnvironmentProfileForm,
    StagingRemoteEnvironmentCheckForm,
    StagingReadinessBlockerActionForm,
    StagingReadinessPackActionForm,
    StagingReadinessPackForm,
    StagingReadinessReportForm,
    StagingServerProfileForm,
    StagingSmokeTestRunForm,
    CloudflareAccessEvidenceForm,
    LocalAccessWindowActionForm,
    LocalAccessWindowForm,
    LocalAccessWindowReportForm,
    LocalAllowedUserForm,
    LocalBackupEvidenceForm,
    LocalHostingProfileForm,
    LocalIncidentForm,
    LocalNotificationForm,
    WithdrawalActionForm,
    WithdrawalExecutionActionForm,
    WithdrawalExecutionCreateForm,
    WithdrawalExecutionPolicyForm,
    WithdrawalFilterForm,
    WithdrawalPaymentEvidenceForm,
    WithdrawalPolicyForm,
    WithdrawalRequestForm,
    ExportPackCreateForm,
    ExportPolicyForm,
    GoNoGoDecisionForm,
)
from .models import (
    AcceptanceTestCase,
    AcceptanceTestEvidence,
    AcceptanceTestPack,
    AcceptanceTestRun,
    ApplicationDecision,
    AuditLog,
    BackupRecord,
    BankAccount,
    BankStatementImport,
    BankStatementLine,
    ContributionSchedule,
    Currency,
    DataExportRecord,
    DocumentAcknowledgement,
    DistributionDecision,
    DistributionDeclaration,
    DistributionEntitlement,
    DistributionPaymentEvidence,
    DistributionPolicySetting,
    ExportPack,
    ExportPackDecision,
    ExportPackItem,
    ExportPolicySetting,
    Fund,
    GovernanceDecision,
    GovernanceDocument,
    IntegrityCheckDefinition,
    IntegrityIssue,
    IntegrityPolicySetting,
    IntegrityRun,
    InvestmentAsset,
    InvestmentDecision,
    InvestmentHolding,
    InvestmentMonthlySnapshot,
    InvestmentPolicyException,
    InvestmentRiskCheck,
    InvestmentRiskPolicy,
    InvestmentRiskReview,
    InvestmentTransaction,
    InvestmentValuation,
    LedgerTransaction,
    LoanAccount,
    LoanArrearsRecord,
    LoanApplication,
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
    MemberAnnualSummary,
    MembershipApplication,
    MembershipPolicySetting,
    MeetingRecord,
    MonthCloseChecklist,
    MonthlyValuation,
    NOTIFICATION_EVENT_TYPE_CHOICES,
    NotificationEventLog,
    NotificationMessage,
    NotificationPolicySetting,
    NotificationPreference,
    NotificationTemplate,
    OnboardingChecklist,
    Phase1ReadinessCheck,
    PilotSignoffItem,
    PilotSignoffPack,
    PilotIssue,
    PilotRunbookStep,
    OperationalSignoffChecklist,
    OperationalSignoffItem,
    ProductionHardeningDecision,
    ProductionPreflightCheck,
    ProductionPreflightItem,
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
    ReportingPeriod,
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
    GoNoGoDecision,
    ProductionSimulationCheck,
    ProductionSimulationRun,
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
    CloudflareAccessEvidence,
    LocalAccessWindow,
    LocalAccessWindowAllowedUser,
    LocalAccessWindowBackupEvidence,
    LocalAccessWindowDecision,
    LocalAccessWindowEvidenceArchive,
    LocalAccessWindowIncident,
    LocalAccessWindowNotification,
    LocalAccessWindowPreflightRun,
    LocalHostingProfile,
    WithdrawalDecision,
    WithdrawalExecution,
    WithdrawalExecutionDecision,
    WithdrawalPaymentEvidence,
    WithdrawalRequest,
    YearEndChecklist,
)
from .operations import (
    can_download_backup,
    can_download_export,
    can_manage_backups,
    can_view_operations,
    create_database_backup,
    create_data_export,
    create_full_backup,
    create_media_backup,
    create_restore_verification_test,
    mark_restore_test_failed,
    mark_restore_test_passed,
    operations_status_context,
    protected_backup_download,
    protected_export_download,
    verify_backup,
)
from .phase1 import (
    REPORT_TYPES,
    can_manage_phase1_issues,
    can_manage_phase1_reset,
    can_manage_runbook,
    can_update_readiness,
    can_view_phase1_admin,
    can_view_phase1_summary,
    create_pilot_issue,
    phase1_dashboard_context,
    prepare_live_pilot,
    report_rows,
    setup_founder_pilot,
    update_pilot_issue,
    update_readiness_check,
    update_runbook_step,
)
from .reporting import (
    archive_export_pack as archive_reporting_export_pack,
    can_manage_reporting_periods,
    can_view_member_annual_summary,
    can_view_reporting,
    complete_year_end_checklist,
    create_all_member_annual_summaries,
    create_export_pack as create_reporting_export_pack,
    create_reporting_period,
    create_year_end_checklist,
    finalise_reporting_period,
    generate_export_pack as generate_reporting_export_pack,
    get_export_policy,
    prepare_reporting_period,
    protected_export_pack_download,
    reconcile_export_packs,
    refresh_year_end_checklist,
    review_reporting_period,
    update_export_policy,
)
from .integrity import (
    accept_integrity_issue_risk,
    assign_integrity_issue,
    can_edit_integrity_policy,
    can_manage_integrity_issue,
    can_run_integrity,
    can_toggle_integrity_check,
    can_view_integrity,
    defer_integrity_issue,
    export_integrity_report,
    get_integrity_dashboard_summary,
    get_integrity_policy,
    mark_integrity_issue_false_positive,
    reopen_integrity_issue,
    resolve_integrity_issue,
    run_category_integrity_check,
    run_full_integrity_check,
    seed_integrity_check_definitions,
    toggle_integrity_check_definition,
    update_integrity_policy,
)
from .remediation import (
    approve_remediation_plan,
    approve_remediation_review,
    assign_remediation_task,
    can_download_remediation_evidence,
    can_edit_remediation_policy,
    can_manage_remediation_plan,
    can_signoff_remediation_plan,
    can_verify_remediation_evidence,
    can_view_remediation,
    cancel_remediation_plan,
    complete_remediation_task,
    create_operational_signoff_checklist,
    create_remediation_exception,
    create_remediation_plan,
    create_remediation_review,
    create_remediation_task,
    export_remediation_report,
    get_remediation_dashboard_summary,
    get_remediation_policy,
    link_issue_to_remediation_plan,
    mark_remediation_plan_ready_for_review,
    protected_remediation_evidence_download,
    refresh_operational_signoff_checklist,
    reject_operational_checklist,
    reject_remediation_evidence,
    reject_remediation_plan,
    reject_remediation_review,
    reject_remediation_task,
    remove_issue_from_remediation_plan,
    revoke_remediation_exception,
    run_pre_live_readiness_gate,
    signoff_operational_checklist,
    signoff_remediation_plan,
    start_remediation_plan,
    submit_remediation_plan,
    update_remediation_policy,
    upload_remediation_evidence,
    verify_remediation_evidence,
)
from .acceptance import (
    archive_acceptance_pack,
    can_archive_acceptance_pack,
    can_download_acceptance_evidence,
    can_manage_acceptance,
    can_verify_acceptance_evidence,
    can_view_acceptance,
    create_acceptance_pack,
    complete_acceptance_run,
    export_acceptance_report,
    get_acceptance_dashboard_summary,
    protected_acceptance_evidence_download,
    reject_acceptance_evidence,
    route_matrix_csv,
    run_route_permission_matrix,
    seed_acceptance_packs,
    start_acceptance_pack,
    update_acceptance_case_status,
    upload_acceptance_evidence,
    verify_acceptance_evidence,
)
from .production_simulation import (
    approve_conditional_go_decision,
    approve_go_decision,
    can_download_simulation_archive,
    can_edit_production_simulation_policy,
    can_manage_production_simulation,
    can_signoff_pilot_pack,
    can_view_production_simulation,
    create_go_no_go_decision,
    create_pilot_signoff_pack,
    create_production_simulation_run,
    export_production_simulation_report,
    fail_production_simulation_run,
    generate_simulation_evidence_archive,
    get_production_simulation_dashboard_summary,
    get_production_simulation_policy,
    mark_signoff_pack_ready,
    production_simulation_status_context,
    protected_simulation_archive_download,
    reject_go_decision,
    reject_pilot_pack,
    run_go_no_go_gate,
    run_production_simulation_checks,
    seed_pilot_signoff_items,
    seed_production_simulation_packs,
    signoff_pilot_pack,
    start_production_simulation_run,
    submit_go_no_go_decision,
    update_pilot_signoff_item,
    update_production_simulation_policy,
)
from .deployment_hardening import (
    can_manage_deployment_hardening,
    can_view_deployment_hardening,
    check_production_health,
    complete_production_preflight_check,
    create_production_preflight_check,
    deployment_hardening_status_context,
    export_production_preflight_report,
    fail_production_preflight_check,
    production_settings_check,
    require_deployment_hardening_manage,
    require_deployment_hardening_view,
    run_production_preflight_check,
)
from .staging_deployment import (
    can_manage_staging_deployment,
    can_view_staging_deployment,
    cancel_staging_deployment_dry_run,
    create_staging_deployment_dry_run,
    create_staging_environment_profile,
    export_staging_deployment_report,
    fail_staging_deployment_dry_run,
    generate_staging_evidence_archive,
    get_staging_deployment_dashboard_summary,
    protected_staging_artifact_download,
    require_staging_deployment_manage,
    require_staging_deployment_view,
    run_staging_deployment_dry_run,
    seed_staging_deployment_steps,
    staging_deployment_status_context,
    update_staging_environment_profile,
    validate_git_source_handoff,
)
from .staging_readiness import (
    accept_readiness_blocker_risk,
    approve_staging_readiness_pack,
    can_manage_staging_readiness,
    can_view_staging_readiness,
    check_large_static_asset_decision,
    create_source_handoff_snapshot,
    create_staging_readiness_pack,
    defer_readiness_blocker,
    export_staging_readiness_report,
    generate_staging_readiness_pack,
    get_staging_readiness_dashboard_summary,
    protected_staging_readiness_archive_download,
    reject_staging_readiness_pack,
    require_staging_readiness_manage,
    require_staging_readiness_view,
    resolve_readiness_blocker,
    run_staging_readiness_gate,
    scan_staging_readiness_blockers,
    staging_readiness_status_context,
)
from .readiness_closure import (
    approve_blocker_closure_plan,
    approve_readiness_go_no_go,
    approve_readiness_go_no_go_with_conditions,
    can_manage_readiness_closure,
    can_view_readiness_closure,
    classify_readiness_blocker,
    create_blocker_closure_plan,
    create_readiness_go_no_go_approval,
    execute_blocker_resolution,
    export_readiness_closure_report,
    generate_blocker_closure_evidence_archive,
    get_readiness_closure_dashboard_summary,
    protected_blocker_closure_archive_download,
    readiness_closure_status_context,
    regenerate_readiness_pack_after_closure,
    reject_blocker_closure_plan,
    reject_readiness_go_no_go,
    require_readiness_closure_manage,
    require_readiness_closure_view,
    rerun_readiness_gate_after_closure,
    review_blocker_closure_plan,
    seed_blocker_closure_items,
    submit_readiness_go_no_go_approval,
    update_blocker_closure_item,
)
from .staging_activation import (
    approve_staging_deployment,
    approve_staging_deployment_with_conditions,
    can_manage_staging_activation,
    can_view_staging_activation,
    create_staging_backup_restore_drill,
    create_staging_deployment_approval,
    create_staging_deployment_rehearsal,
    create_staging_remote_environment_check,
    create_staging_server_profile,
    create_staging_smoke_test_run,
    export_staging_activation_report,
    generate_staging_deployment_evidence_archive,
    get_staging_activation_dashboard_summary,
    protected_staging_deployment_archive_download,
    reject_staging_deployment,
    require_staging_activation_manage,
    require_staging_activation_view,
    run_staging_backup_restore_drill,
    run_staging_deployment_rehearsal,
    run_staging_remote_environment_check,
    run_staging_rehearsal_step,
    run_staging_smoke_tests,
    seed_staging_rehearsal_steps,
    staging_activation_status_context,
    submit_staging_deployment_approval,
    update_staging_server_profile,
)
from .local_access_windows import (
    add_allowed_user,
    approve_local_access_window,
    can_manage_local_access_windows,
    can_view_local_access_windows,
    cancel_local_access_window,
    close_local_access_window,
    create_backup_evidence,
    create_cloudflare_access_evidence,
    create_incident,
    create_local_access_window,
    create_local_hosting_profile,
    create_notification,
    export_local_access_window_report,
    finalise_local_access_window,
    generate_local_access_window_archive,
    get_local_access_window_dashboard_summary,
    local_access_window_status_context,
    protected_local_access_window_archive_download,
    require_local_access_window_manage,
    require_local_access_window_view,
    run_local_access_window_preflight,
    seed_local_access_window_checklist,
    update_local_hosting_profile,
)
from .services import (
    calculate_current_nav,
    calculate_current_unit_price,
    calculate_total_units,
    can_create_transactions,
    can_approve_withdrawals,
    can_approve_withdrawal_execution,
    can_edit_withdrawal_policy,
    can_edit_withdrawal_execution_policy,
    can_edit_distribution_policy,
    can_edit_investment_policy,
    can_edit_loan_policy,
    can_execute_withdrawal_execution,
    can_export_distributions,
    can_export_loans,
    can_financially_review_withdrawals,
    can_approve_governance,
    can_approve_loans,
    can_create_governance_records,
    can_create_meeting_records,
    can_generate_document_acknowledgements,
    can_manage_contributions,
    can_manage_bank_records,
    can_manage_investments,
    can_manage_loan_products,
    can_manage_statements,
    can_create_member_invitations,
    can_create_distribution_declarations,
    can_prepare_month_close,
    can_prepare_withdrawal_execution,
    can_review_distributions,
    can_approve_distributions,
    can_calculate_distribution_entitlements,
    can_close_month,
    can_post_transaction,
    can_post_distribution_declarations,
    can_post_investments,
    can_post_loan_disbursements,
    can_post_loan_repayments,
    can_request_investment_policy_exceptions,
    can_resolve_investment_risks,
    can_publish_statements,
    can_run_investment_risk_reviews,
    can_review_investments,
    can_review_loans,
    can_review_withdrawals,
    can_review_withdrawal_execution,
    can_reverse_transaction,
    can_reverse_investments,
    can_reverse_loans,
    can_reverse_withdrawal_execution,
    can_reverse_distribution_declarations,
    can_void_statements,
    can_upload_governance_documents,
    can_upload_withdrawal_payment_evidence,
    can_upload_distribution_payment_evidence,
    can_verify_withdrawal_payment_evidence,
    can_verify_distribution_payment_evidence,
    can_complete_distribution_declarations,
    can_send_member_invitations,
    can_cancel_member_invitations,
    can_view_membership_applications,
    can_request_membership_application_info,
    can_approve_membership_applications,
    can_manage_onboarding_checklists,
    can_view_onboarding_reports,
    can_edit_membership_policy,
    can_view_all_statements,
    can_view_all_withdrawals,
    can_view_all_withdrawal_executions,
    can_view_distributions,
    can_view_all_governance,
    can_view_all_contributions,
    can_view_all_financials,
    can_view_bank_records,
    can_view_contribution_reports,
    can_view_governance_document,
    can_view_governance_reports,
    can_view_investments,
    can_view_investment_risk,
    can_view_loan_account,
    can_view_loan_application,
    can_view_loan_guarantee,
    can_view_loans,
    can_view_month_close,
    can_export_notifications,
    can_export_performance,
    can_edit_notification_policy,
    can_edit_notification_templates,
    can_manage_notifications,
    can_manage_performance,
    can_publish_performance,
    can_review_performance,
    can_view_performance,
    can_view_notifications,
    archive_performance_period,
    accept_investment_risk_exception,
    activate_investment_risk_policy,
    adjust_distribution_entitlement,
    calculate_portfolio_unrealised_gain_loss,
    calculate_portfolio_value,
    calculate_cash_liquidity_percent,
    calculate_high_risk_exposure,
    calculate_illiquid_exposure,
    calculate_investment_allocation,
    calculate_single_asset_allocation,
    create_draft_transaction,
    create_investment_asset,
    create_investment_transaction,
    create_investment_valuation,
    create_loan_application,
    create_loan_product,
    create_loan_repayment,
    create_bank_account,
    create_bank_statement_import,
    create_contribution_from_bank_line,
    create_or_update_reconciliation,
    current_month_contribution_summary,
    find_contribution_schedule_suggestions,
    find_ledger_match_suggestions,
    get_member_account_summary,
    get_current_official_unit_price,
    get_latest_closed_valuation,
    get_investment_policy,
    get_active_investment_risk_policy,
    generate_monthly_contribution_schedules,
    ignore_bank_line,
    change_investment_asset_status,
    implement_governance_decision,
    is_auditor,
    is_founder_admin,
    is_secretary,
    link_contribution_to_schedule,
    lock_reconciliation,
    mark_bank_import_previewed,
    mark_bank_line_duplicate,
    mark_reconciliation_discrepancy,
    mark_reconciliation_reconciled,
    mark_overdue_schedules,
    match_bank_line_to_ledger,
    mark_checklist_items_reviewed,
    mark_month_ready_for_review,
    post_investment_transaction,
    prepare_monthly_valuation,
    refresh_month_close_checklist,
    preview_bank_csv_import,
    read_import_csv,
    reconciliation_summary,
    import_bank_csv_lines,
    close_month,
    reopen_month,
    cancel_monthly_valuation,
    cancel_notification_message,
    cancel_distribution_declaration,
    calculate_distribution_entitlements,
    cancel_withdrawal_request,
    calculate_portfolio_performance,
    acknowledge_document,
    accept_member_invitation,
    approve_governance_decision,
    approve_governance_document,
    approve_investment_transaction,
    approve_investment_valuation,
    approve_investment_policy_exception,
    approve_investment_risk_review,
    approve_membership_application,
    approve_meeting_record,
    archive_governance_document,
    create_withdrawal_request,
    create_withdrawal_execution,
    create_distribution_declaration,
    create_governance_decision,
    create_member_invitation,
    create_meeting_record,
    convert_application_to_member,
    cancel_member_invitation,
    create_scenario_test,
    create_performance_period,
    expire_old_invitations,
    generate_statement_for_member_snapshot,
    generate_statements_for_month,
    generate_acknowledgements_for_document,
    get_member_statement_history,
    get_member_withdrawal_history,
    get_active_loan_policy,
    get_membership_policy,
    get_statement_context,
    get_withdrawal_policy,
    get_distribution_policy,
    get_notification_policy,
    notification_reference,
    publish_statement,
    publish_performance_period,
    publish_statements_for_month,
    queue_notification_message,
    post_transaction,
    post_distribution_declaration,
    record_contribution_from_schedule,
    regenerate_statement,
    reject_withdrawal_request,
    reject_withdrawal_payment_evidence,
    reject_distribution_payment_evidence,
    reject_investment_valuation,
    reject_investment_policy_exception,
    reject_governance_decision,
    reject_membership_application,
    request_application_info,
    request_withdrawal_info,
    refresh_withdrawal_estimate,
    refresh_withdrawal_execution_calculation,
    refresh_onboarding_checklist,
    review_investment_transaction,
    review_investment_valuation,
    resolve_investment_risk_check,
    reverse_transaction,
    reverse_investment_transaction,
    reverse_withdrawal_execution,
    reverse_distribution_declaration,
    retry_failed_notifications,
    resolve_scenario_test,
    save_statement_pdf,
    seed_scenario_templates,
    supersede_governance_document,
    send_member_invitation_placeholder,
    send_notification_message,
    mark_withdrawal_payout_pending,
    mark_withdrawal_under_review,
    review_withdrawal_execution,
    mark_onboarding_complete,
    approve_withdrawal_request,
    approve_withdrawal_execution,
    approve_distribution_declaration,
    cancel_withdrawal_execution,
    complete_withdrawal_execution,
    complete_distribution_declaration,
    execute_withdrawal_redemption,
    protected_withdrawal_evidence_download,
    protected_distribution_evidence_download,
    protected_loan_evidence_download,
    add_loan_guarantor,
    accept_loan_guarantee,
    accept_loan_arrears_risk,
    approve_loan_application,
    approve_loan_restructure_request,
    approve_loan_writeoff_request,
    calculate_guarantor_exposure,
    calculate_loan_repayment_schedule,
    check_loan_application_eligibility,
    convert_application_to_loan_account,
    create_loan_collection_note,
    create_loan_restructure_request,
    create_loan_writeoff_request,
    detect_loan_arrears,
    decline_loan_guarantee,
    generate_loan_repayment_reminders,
    generate_loan_repayment_schedule,
    get_active_loan_risk_policy,
    implement_loan_restructure_request,
    post_loan_disbursement,
    post_loan_repayment,
    post_loan_writeoff,
    reconcile_loan_accounts,
    reconcile_loan_arrears_and_exposure,
    reconcile_distribution_declarations,
    reject_loan_application,
    reject_loan_disbursement_evidence,
    reject_loan_restructure_request,
    reject_loan_writeoff_request,
    request_loan_application_info,
    resolve_loan_arrears,
    reverse_loan_account,
    reverse_loan_repayment,
    reverse_loan_writeoff,
    review_loan_application,
    review_distribution_declaration,
    submit_loan_restructure_request,
    submit_loan_writeoff_request,
    submit_loan_application,
    upload_loan_disbursement_evidence,
    verify_loan_disbursement_evidence,
    withdraw_loan_application,
    submit_withdrawal_request,
    submit_distribution_declaration,
    submit_membership_application,
    unlock_reconciliation,
    update_membership_policy,
    update_investment_policy,
    update_withdrawal_policy,
    update_distribution_policy,
    upload_withdrawal_payment_evidence,
    upload_distribution_payment_evidence,
    validate_withdrawal_execution_preconditions,
    validate_distribution_preconditions,
    verify_withdrawal_payment_evidence,
    verify_distribution_payment_evidence,
    upload_governance_document,
    visible_governance_documents_for_user,
    void_statement,
    waive_contribution_schedule,
    waive_acknowledgement,
    cancel_contribution_schedule,
    request_investment_policy_exception,
    review_performance_period,
    run_investment_risk_review,
    mark_distribution_entitlement_paid,
    withdrawal_execution_register,
    write_audit_log,
)
from .search import search_records
from .ui import card_dict


PLACEHOLDER_MODULES = {
    "members": ("Members", "Member onboarding, profiles, roles, and statements will arrive in a later milestone."),
    "contributions": ("Contributions", "Contribution schedules are available from the Contributions menu."),
    "ledger": ("Ledger", "Immutable ledger workflows are available from the Ledger menu."),
    "bank-reconciliation": ("Bank & Reconciliation", "Bank imports and reconciliation are sidebar placeholders for now."),
    "monthly-close": ("Monthly Close", "Valuation and month-close controls will be implemented later."),
    "statements": ("Statements", "Member statement workflow is available from the Statements menu."),
    "documents": ("Documents", "Governance document versioning and acknowledgements are available from the Documents menu."),
    "governance": ("Governance", "Governance decisions, meetings, acknowledgements, and scenario testing are available from the Governance menu."),
    "withdrawals": ("Withdrawals", "Withdrawal request logging and approval workflow is available from the Withdrawals menu."),
    "reports": ("Reports", "Exports and reports are planned, not implemented yet."),
    "audit-log": ("Audit Log", "Audit capture is available for Milestone 2 ledger actions."),
    "settings": ("Settings", "System settings screens are placeholders."),
    "loans": ("Loans", "Loan workflows are available from the Loans menu."),
    "investments": ("Investments", "Investment execution is coming in a later phase."),
    "external-members": ("External Members", "External membership is disabled in Phase 1."),
    "tax-reports": ("Tax Reports", "Tax reporting is a future module placeholder."),
}


def user_profile(user):
    try:
        return user.profile
    except MemberProfile.DoesNotExist:
        return None


def money(currency, value):
    return f"{currency.code if currency else 'GBP'} {Decimal(value):,.2f}"


def units(value):
    return f"{Decimal(value):,.6f}"


def unit_price(currency, value):
    return f"{currency.code if currency else 'GBP'} {Decimal(value):,.6f}"


def protected_file_response(file_field, filename):
    if not file_field:
        raise Http404("File is not available.")
    content_type, _ = mimetypes.guess_type(filename)
    file_field.open("rb")
    return FileResponse(file_field.file, as_attachment=True, filename=filename, content_type=content_type or "application/octet-stream")


def current_fund_or_404():
    return get_object_or_404(Fund.objects.select_related("base_currency"), name="First Principal Fund")


def monthly_nav_chart_context(fund):
    valuations = []
    if fund:
        valuations = list(
            MonthlyValuation.objects.filter(fund=fund, close_status=MonthlyValuation.CloseStatus.CLOSED)
            .order_by("year", "month")
            .values("year", "month", "closing_nav", "closing_unit_price")
        )
    labels = [f"{valuation['year']}-{valuation['month']:02d}" for valuation in valuations]
    return {
        "has_nav_chart_data": bool(valuations),
        "nav_chart_labels": json.dumps(labels),
        "nav_chart_values": json.dumps([str(valuation["closing_nav"]) for valuation in valuations]),
        "nav_chart_unit_prices": json.dumps([str(valuation["closing_unit_price"]) for valuation in valuations]),
    }


def require_bank_view(user):
    if not can_view_bank_records(user):
        raise PermissionDenied("You do not have permission to view bank records.")


def require_bank_manage(user):
    if not can_manage_bank_records(user):
        raise PermissionDenied("You do not have permission to manage bank records.")


def require_month_close_view(user):
    if not can_view_month_close(user):
        raise PermissionDenied("You do not have permission to view monthly close records.")


def require_month_close_prepare(user):
    if not can_prepare_month_close(user):
        raise PermissionDenied("You do not have permission to prepare monthly close.")


def require_statement_view(user):
    if not can_view_all_statements(user):
        raise PermissionDenied("You do not have permission to view all member statements.")


def require_statement_manage(user):
    if not can_manage_statements(user):
        raise PermissionDenied("You do not have permission to manage member statements.")


def require_withdrawal_view(user):
    if not can_view_all_withdrawals(user):
        raise PermissionDenied("You do not have permission to view all withdrawal requests.")


def require_withdrawal_financial_review(user):
    if not can_financially_review_withdrawals(user):
        raise PermissionDenied("You do not have permission to review withdrawal requests.")


def require_distribution_view(user):
    if not can_view_distributions(user):
        raise PermissionDenied("You do not have permission to view distribution administration.")


def require_distribution_create(user):
    if not can_create_distribution_declarations(user):
        raise PermissionDenied("You do not have permission to create distribution declarations.")


def require_distribution_approval(user):
    if not can_approve_distributions(user):
        raise PermissionDenied("Only a Founder Admin can approve distribution declarations.")


def require_distribution_export(user):
    if not can_export_distributions(user):
        raise PermissionDenied("You do not have permission to export distribution reports.")


def require_investment_view(user):
    if not can_view_investments(user):
        raise PermissionDenied("You do not have permission to view investment records.")


def require_investment_manage(user):
    if not can_manage_investments(user):
        raise PermissionDenied("You do not have permission to manage investment records.")


def require_investment_risk_view(user):
    if not can_view_investment_risk(user):
        raise PermissionDenied("You do not have permission to view investment risk records.")


def require_performance_view(user):
    if not can_view_performance(user):
        raise PermissionDenied("You do not have permission to view performance reports.")


def require_performance_export(user):
    if not can_export_performance(user):
        raise PermissionDenied("You do not have permission to export performance reports.")


def require_notification_view(user):
    if not can_view_notifications(user):
        raise PermissionDenied("You do not have permission to view notification administration.")


def require_notification_manage(user):
    if not can_manage_notifications(user):
        raise PermissionDenied("Only a Founder Admin can manage notification messages.")


def require_notification_template_edit(user):
    if not can_edit_notification_templates(user):
        raise PermissionDenied("Only a Founder Admin can edit notification templates.")


def require_notification_policy_edit(user):
    if not can_edit_notification_policy(user):
        raise PermissionDenied("Only a Founder Admin can edit notification policy.")


def require_notification_export(user):
    if not can_export_notifications(user):
        raise PermissionDenied("You do not have permission to export notification reports.")


def require_integrity_view(user):
    if not can_view_integrity(user):
        raise PermissionDenied("You do not have permission to view the Integrity Center.")


def require_integrity_run(user):
    if not can_run_integrity(user):
        raise PermissionDenied("You do not have permission to run integrity checks.")


def require_integrity_manage_issue(user, issue):
    if not can_manage_integrity_issue(user, issue):
        raise PermissionDenied("You do not have permission to update this integrity issue.")


def require_integrity_policy_edit(user):
    if not can_edit_integrity_policy(user):
        raise PermissionDenied("Only Founder Admin can edit integrity policy.")


def require_integrity_check_toggle(user):
    if not can_toggle_integrity_check(user):
        raise PermissionDenied("Only Founder Admin can enable or disable integrity checks.")


def require_remediation_view(user):
    if not can_view_remediation(user):
        raise PermissionDenied("You do not have permission to view the Remediation Center.")


def require_remediation_manage(user, plan=None, issue=None):
    if not can_manage_remediation_plan(user, plan=plan, issue=issue):
        raise PermissionDenied("You do not have permission to manage remediation workflows.")


def require_remediation_policy_edit(user):
    if not can_edit_remediation_policy(user):
        raise PermissionDenied("Only Founder Admin can edit remediation policy.")


def require_acceptance_view(user):
    if not can_view_acceptance(user):
        raise PermissionDenied("You do not have permission to view the Acceptance Center.")


def require_acceptance_manage(user):
    if not can_manage_acceptance(user):
        raise PermissionDenied("You do not have permission to manage acceptance workflows.")


def require_production_simulation_view(user):
    if not can_view_production_simulation(user):
        raise PermissionDenied("You do not have permission to view the Production Simulation Center.")


def require_production_simulation_manage(user):
    if not can_manage_production_simulation(user):
        raise PermissionDenied("Only Founder Admin can manage production simulation workflows.")


def require_production_simulation_policy_edit(user):
    if not can_edit_production_simulation_policy(user):
        raise PermissionDenied("Only Founder Admin can edit production simulation policy.")


def require_loan_view(user):
    if not can_view_loans(user):
        raise PermissionDenied("You do not have permission to view loan administration.")


def require_loan_product_manage(user):
    if not can_manage_loan_products(user):
        raise PermissionDenied("Only a Founder Admin can manage loan products.")


def require_loan_review(user):
    if not can_review_loans(user):
        raise PermissionDenied("You do not have permission to review loans.")


def require_loan_approval(user):
    if not is_founder_admin(user):
        raise PermissionDenied("Only a Founder Admin can approve or reverse loans.")


def require_loan_repayment_post(user):
    if not can_post_loan_repayments(user):
        raise PermissionDenied("You do not have permission to post loan repayments.")


def require_loan_export(user):
    if not can_export_loans(user):
        raise PermissionDenied("You do not have permission to export loan reports.")


def require_governance_view(user):
    if not getattr(user, "is_authenticated", False):
        raise PermissionDenied("You must be logged in to view governance records.")


def require_governance_record_create(user):
    if not can_create_governance_records(user):
        raise PermissionDenied("You do not have permission to create governance records.")


def require_governance_approval(user):
    if not can_approve_governance(user):
        raise PermissionDenied("Only a Founder Admin can approve governance records.")


def require_onboarding_view(user):
    if not can_view_membership_applications(user):
        raise PermissionDenied("You do not have permission to view onboarding records.")


def require_onboarding_report(user):
    if not can_view_onboarding_reports(user):
        raise PermissionDenied("You do not have permission to view onboarding reports.")


def bank_mapping_session_key(import_batch):
    return f"bank_import_mapping_{import_batch.pk}"


@login_required
def dashboard(request):
    if settings.FEATURE_MINIMAL_DASHBOARD_V2:
        from .dashboard import minimal_dashboard_context

        profile = user_profile(request.user)
        if profile is None and not request.user.is_superuser:
            raise PermissionDenied("A member profile is required to access the internal dashboard.")
        context = minimal_dashboard_context(request.user, profile)
        if getattr(request, "external_pilot_read_only", False) and "investment" in context:
            context["investment"]["record_url"] = ""
        return render(request, "fund/dashboard_v2.html", context)
    fund = Fund.objects.select_related("base_currency").first()
    profile = user_profile(request.user)
    if profile is None and not request.user.is_superuser:
        raise PermissionDenied("A member profile is required to access the internal dashboard.")
    active_members = MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).count()
    recent_transactions = LedgerTransaction.objects.none()
    latest_published_statement = None
    latest_withdrawal_request = None
    latest_governance_document = None
    pending_acknowledgement_count = 0
    latest_application = None
    latest_onboarding_checklist = None
    latest_performance_period = None
    latest_member_performance_summary = None
    latest_distribution_entitlement = None
    latest_member_annual_summary = None
    if fund and can_view_all_financials(request.user):
        contribution_summary = current_month_contribution_summary(fund)
        latest_import = BankStatementImport.objects.filter(bank_account__fund=fund).select_related("bank_account").first()
        latest_reconciliation = Reconciliation.objects.filter(fund=fund).select_related("bank_account").first()
        primary_bank_account = BankAccount.objects.filter(fund=fund, is_active=True).select_related("currency").first()
        latest_closed_valuation = get_latest_closed_valuation(fund)
        latest_statement_month = f"{latest_closed_valuation.year}-{latest_closed_valuation.month:02d}" if latest_closed_valuation else "No closed month"
        latest_month_statements = MemberMonthlyStatement.objects.none()
        if latest_closed_valuation:
            latest_month_statements = MemberMonthlyStatement.objects.filter(monthly_valuation=latest_closed_valuation)
        generated_statement_count = latest_month_statements.exclude(status=MemberMonthlyStatement.Status.VOIDED).count()
        published_statement_count = latest_month_statements.filter(status=MemberMonthlyStatement.Status.PUBLISHED).count()
        voided_statement_count = latest_month_statements.filter(status=MemberMonthlyStatement.Status.VOIDED).count()
        unpublished_statement_count = latest_month_statements.filter(
            status__in=[MemberMonthlyStatement.Status.DRAFT, MemberMonthlyStatement.Status.GENERATED]
        ).count()
        statement_generation_status = "No closed month"
        if latest_closed_valuation:
            snapshot_count = latest_closed_valuation.member_snapshots.count()
            if generated_statement_count == 0:
                statement_generation_status = "Not generated"
            elif generated_statement_count >= snapshot_count:
                statement_generation_status = "Generated"
            else:
                statement_generation_status = "Partial"
        latest_monthly_valuation = MonthlyValuation.objects.filter(fund=fund).exclude(close_status=MonthlyValuation.CloseStatus.CANCELLED).first()
        draft_monthly_valuation = MonthlyValuation.objects.filter(
            fund=fund,
            close_status__in=[
                MonthlyValuation.CloseStatus.DRAFT,
                MonthlyValuation.CloseStatus.READY_FOR_REVIEW,
                MonthlyValuation.CloseStatus.REOPENED,
            ],
        ).first()
        checklist_warnings = 0
        if draft_monthly_valuation and hasattr(draft_monthly_valuation, "checklist"):
            checklist = draft_monthly_valuation.checklist
            checklist_warnings = 11 - sum(
                [
                    checklist.contribution_schedules_generated,
                    checklist.contribution_schedules_reviewed,
                    checklist.no_pending_contribution_schedules,
                    checklist.missed_contributions_reviewed,
                    checklist.bank_imports_reviewed,
                    checklist.reconciliation_exists,
                    checklist.reconciliation_reconciled,
                    checklist.no_unmatched_bank_lines,
                    checklist.ledger_reviewed,
                    checklist.audit_log_reviewed,
                    checklist.member_snapshots_generated,
                ]
            )
        unmatched_bank_lines = BankStatementLine.objects.filter(
            bank_account__fund=fund,
            match_status=BankStatementLine.MatchStatus.UNMATCHED,
        ).count()
        total_contributions = (
            LedgerTransaction.objects.filter(
                fund=fund,
                transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION,
                status=LedgerTransaction.Status.POSTED,
            ).aggregate(total=Sum("base_amount"))["total"]
            or Decimal("0.00")
        )
        total_expenses = (
            LedgerTransaction.objects.filter(
                fund=fund,
                transaction_type__in=[LedgerTransaction.TransactionType.EXPENSE, LedgerTransaction.TransactionType.BANK_FEE],
                status=LedgerTransaction.Status.POSTED,
            ).aggregate(total=Sum("base_amount"))["total"]
            or Decimal("0.00")
        )
        investment_portfolio_value = calculate_portfolio_value(fund)
        pending_investment_transactions = InvestmentTransaction.objects.filter(
            fund=fund,
            status__in=[InvestmentTransaction.Status.DRAFT, InvestmentTransaction.Status.PENDING_REVIEW, InvestmentTransaction.Status.APPROVED],
        ).count()
        pending_investment_valuations = InvestmentValuation.objects.filter(
            fund=fund,
            status__in=[InvestmentValuation.Status.DRAFT, InvestmentValuation.Status.PENDING_REVIEW],
        ).count()
        cards = [
            ("Current NAV", money(fund.base_currency, calculate_current_nav(fund)), "Posted inflows minus outflows", "trending-up"),
            ("Posted Contributions", money(fund.base_currency, total_contributions), "Milestone 2 contribution ledger", "credit-card"),
            ("Current Month Expected", money(fund.base_currency, contribution_summary["expected"]), "Generated schedules this month", "calendar"),
            ("Current Month Received", money(fund.base_currency, contribution_summary["received"]), "Linked posted contributions", "check-circle"),
            ("Current Month Outstanding", money(fund.base_currency, contribution_summary["outstanding"]), "Unpaid scheduled amount", "alert-circle"),
            ("Compliance", f"{contribution_summary['compliance']}%", "Paid schedules this month", "bar-chart-2"),
            ("Partial Schedules", str(contribution_summary["partial_count"]), "Current month partial records", "activity"),
            ("Missed Schedules", str(contribution_summary["missed_count"]), "Current month missed records", "x-circle"),
            ("Posted Expenses", money(fund.base_currency, total_expenses), "Expenses reduce NAV", "trending-down"),
            ("Total Units Issued", units(calculate_total_units(fund)), "Active member account units", "pie-chart"),
            ("Current Unit Price", unit_price(fund.base_currency, calculate_current_unit_price(fund)), "NAV divided by total units", "activity"),
            ("Active Members", str(active_members), "Active founder profiles", "users"),
        ]
        if can_view_investments(request.user):
            cards.extend(
                [
                    ("Investment Portfolio", money(fund.base_currency, investment_portfolio_value), "Approved investment holdings", "trending-up"),
                    ("Investment Assets", str(InvestmentAsset.objects.filter(fund=fund, status=InvestmentAsset.Status.ACTIVE).count()), "Active tracked assets", "briefcase"),
                    ("Pending Investment Txns", str(pending_investment_transactions), "Draft/review/approved queue", "clock"),
                    ("Pending Valuations", str(pending_investment_valuations), "Valuation evidence queue", "clipboard"),
                    ("Investment Gain/Loss", money(fund.base_currency, calculate_portfolio_unrealised_gain_loss(fund)), "Current unrealised position", "activity"),
                    (
                        "Monthly Investment Value",
                        money(fund.base_currency, latest_closed_valuation.investment_portfolio_value if latest_closed_valuation else Decimal("0.00")),
                        f"{latest_closed_valuation.year}-{latest_closed_valuation.month:02d}" if latest_closed_valuation else "No closed month",
                        "lock",
                    ),
                ]
            )
        if can_view_performance(request.user):
            latest_performance_period = PortfolioPerformancePeriod.objects.filter(
                fund=fund,
                status=PortfolioPerformancePeriod.Status.PUBLISHED,
            ).first()
            critical_performance_warnings = PerformanceDataWarning.objects.filter(
                performance_period__fund=fund,
                severity=PerformanceDataWarning.Severity.CRITICAL,
                accepted_at__isnull=True,
            ).count()
            cards.extend(
                [
                    (
                        "Latest Performance",
                        latest_performance_period.period_reference if latest_performance_period else "Not published",
                        "Portfolio performance reporting",
                        "bar-chart",
                    ),
                    (
                        "Unit Price Return",
                        f"{latest_performance_period.unit_price_return_percent}%" if latest_performance_period and latest_performance_period.unit_price_return_percent is not None else "-",
                        "Latest published period",
                        "activity",
                    ),
                    (
                        "Portfolio Return",
                        money(fund.base_currency, latest_performance_period.total_return_amount if latest_performance_period else Decimal("0.00")),
                        "Latest published period",
                        "trending-up",
                    ),
                    (
                        "Performance Warnings",
                        str(critical_performance_warnings),
                        "Unaccepted critical warnings",
                        "alert-triangle",
                    ),
                ]
            )
        if can_view_bank_records(request.user):
            cards.extend(
                [
                    ("Unmatched Bank Lines", str(unmatched_bank_lines), "Imported lines awaiting action", "shuffle"),
                    (
                        "Latest Import",
                        latest_import.get_status_display() if latest_import else "No imports",
                        latest_import.original_filename if latest_import else "Upload a bank CSV",
                        "upload",
                    ),
                    (
                        "Reconciliation",
                        latest_reconciliation.get_status_display() if latest_reconciliation else "Not started",
                        f"{latest_reconciliation.year}-{latest_reconciliation.month:02d}" if latest_reconciliation else "Create a monthly reconciliation",
                        "check-square",
                    ),
                    (
                        "Bank Closing Balance",
                        money(primary_bank_account.currency if primary_bank_account else fund.base_currency, primary_bank_account.current_balance if primary_bank_account else Decimal("0.00")),
                        primary_bank_account.account_name if primary_bank_account else "No bank account",
                        "briefcase",
                    ),
                    ("System Cash Balance", money(fund.base_currency, calculate_current_nav(fund)), "Fund-level posted ledger cash", "database"),
                    (
                        "Reconciliation Difference",
                        money(fund.base_currency, latest_reconciliation.difference if latest_reconciliation else Decimal("0.00")),
                        "Closing bank balance minus system cash",
                        "alert-triangle",
                    ),
                    (
                        "Latest Close Status",
                        latest_monthly_valuation.get_close_status_display() if latest_monthly_valuation else "Not started",
                        f"{latest_monthly_valuation.year}-{latest_monthly_valuation.month:02d}" if latest_monthly_valuation else "Prepare a month close",
                        "lock",
                    ),
                    (
                        "Latest Closed NAV",
                        money(fund.base_currency, latest_closed_valuation.closing_nav if latest_closed_valuation else Decimal("0.00")),
                        f"{latest_closed_valuation.year}-{latest_closed_valuation.month:02d}" if latest_closed_valuation else "No closed month",
                        "trending-up",
                    ),
                    (
                        "Official Unit Price",
                        unit_price(fund.base_currency, get_current_official_unit_price(fund)),
                        "Latest closed unit price",
                        "target",
                    ),
                    (
                        "Checklist Warnings",
                        str(checklist_warnings),
                        "Current draft close",
                        "alert-circle",
                    ),
                ]
            )
        if can_view_all_statements(request.user):
            cards.extend(
                [
                    ("Latest Statement Month", latest_statement_month, "Latest closed valuation", "file-text"),
                    ("Generated Statements", str(generated_statement_count), "Latest statement month", "file-plus"),
                    ("Published Statements", str(published_statement_count), "Visible to members", "send"),
                    ("Unpublished Statements", str(unpublished_statement_count), "Draft/generated only", "eye-off"),
                    ("Voided Statements", str(voided_statement_count), "Audit history retained", "slash"),
                    ("Statement Status", statement_generation_status, "Latest closed month", "activity"),
                ]
            )
        if can_view_reporting(request.user):
            latest_reporting_period = ReportingPeriod.objects.filter(fund=fund).first()
            cards.extend(
                [
                    (
                        "Reporting Period",
                        latest_reporting_period.get_status_display() if latest_reporting_period else "Not started",
                        latest_reporting_period.title if latest_reporting_period else "Create a source-data reporting period",
                        "file-text",
                    ),
                    (
                        "Export Packs",
                        str(ExportPack.objects.filter(fund=fund).count()),
                        "Protected accountant/auditor/member packs",
                        "archive",
                    ),
                    (
                        "Annual Summaries",
                        str(MemberAnnualSummary.objects.filter(reporting_period__fund=fund).count()),
                        "Information-only member summaries",
                        "clipboard",
                    ),
                ]
            )
        if can_view_integrity(request.user):
            integrity_summary = get_integrity_dashboard_summary(fund)
            cards.extend(
                [
                    (
                        "Integrity Critical",
                        str(integrity_summary["open_critical"]),
                        "Open critical data quality issues",
                        "search",
                    ),
                    (
                        "Integrity High",
                        str(integrity_summary["open_high"]),
                        "Open high-priority integrity issues",
                        "alert-triangle",
                    ),
                    (
                        "Integrity Run",
                        integrity_summary["latest_run"].get_status_display() if integrity_summary["latest_run"] else "Not run",
                        "Latest data quality scan",
                        "check-square",
                    ),
                ]
            )
        if can_view_remediation(request.user):
            remediation_summary = get_remediation_dashboard_summary(fund)
            cards.extend(
                [
                    (
                        "Open Remediation",
                        str(remediation_summary["open_plans"]),
                        "Active remediation plans",
                        "tool",
                    ),
                    (
                        "Overdue Remediation",
                        str(remediation_summary["overdue_tasks"]),
                        "Tasks past due date",
                        "clock",
                    ),
                    (
                        "Readiness Gate",
                        remediation_summary["latest_gate"].get_status_display() if remediation_summary["latest_gate"] else "Not started",
                        "Latest operational sign-off status",
                        "check-circle",
                    ),
                ]
            )
        if can_view_acceptance(request.user):
            acceptance_summary = get_acceptance_dashboard_summary()
            latest_route_check = acceptance_summary["latest_route_check"]
            latest_clean_pilot = acceptance_summary["latest_clean_pilot"]
            cards.extend(
                [
                    (
                        "Acceptance Packs",
                        str(acceptance_summary["pack_count"]),
                        "Local pilot acceptance packs",
                        "check-circle",
                    ),
                    (
                        "Failed/Blocked Cases",
                        str(acceptance_summary["failed_or_blocked_cases"]),
                        "Acceptance cases needing attention",
                        "alert-triangle",
                    ),
                    (
                        "Route Matrix",
                        latest_route_check.get_status_display() if latest_route_check else "Not run",
                        latest_route_check.summary if latest_route_check else "Run route_permission_check",
                        "navigation",
                    ),
                    (
                        "Clean Pilot Dataset",
                        latest_clean_pilot.get_status_display() if latest_clean_pilot else "Not seeded",
                        latest_clean_pilot.summary if latest_clean_pilot else "Run seed_clean_pilot_dataset",
                        "database",
                    ),
                ]
            )
        if can_view_production_simulation(request.user):
            simulation_summary = get_production_simulation_dashboard_summary()
            latest_simulation = simulation_summary["latest_run"]
            cards.extend(
                [
                    (
                        "Production Simulation",
                        latest_simulation.get_status_display() if latest_simulation else "Not run",
                        latest_simulation.run_reference if latest_simulation else "Local pilot preflight",
                        "play-circle",
                    ),
                    (
                        "Simulation Failed Checks",
                        str(simulation_summary["failed_check_count"]),
                        "Readiness blockers from local simulation",
                        "alert-triangle",
                    ),
                    (
                        "Pilot Sign-Off Packs",
                        str(simulation_summary["signoff_pack_count"]),
                        f"Unsigned: {simulation_summary['unsigned_pack_count']}",
                        "check-square",
                    ),
                    (
                        "Go/No-Go",
                        simulation_summary["latest_go_no_go"].get_status_display() if simulation_summary["latest_go_no_go"] else "Not recorded",
                        simulation_summary["latest_go_no_go"].decision_reference if simulation_summary["latest_go_no_go"] else "Internal readiness decision",
                        "flag",
                    ),
                ]
            )
        if can_view_deployment_hardening(request.user):
            hardening_summary = deployment_hardening_status_context()["summary"]
            latest_preflight = hardening_summary["latest_preflight"]
            prod_settings = hardening_summary["production_settings"]
            health = hardening_summary["health"]
            cards.extend(
                [
                    (
                        "Production Preflight",
                        latest_preflight.get_status_display() if latest_preflight else "Not run",
                        latest_preflight.check_reference if latest_preflight else "Run production_preflight",
                        "shield",
                    ),
                    (
                        "Production Critical Items",
                        str(hardening_summary["failed_critical_items"]),
                        "Critical hardening blockers",
                        "alert-octagon",
                    ),
                    (
                        "SMTP Readiness",
                        prod_settings["status"],
                        "Validated without sending test email",
                        "mail",
                    ),
                    (
                        "Protected Media",
                        latest_preflight.get_protected_media_status_display() if latest_preflight else "Not checked",
                        "Private evidence/download readiness",
                        "lock",
                    ),
                    (
                        "Healthcheck",
                        health["status"],
                        "Database and config status",
                        "activity",
                    ),
                ]
            )
        if can_view_staging_deployment(request.user):
            staging_summary = get_staging_deployment_dashboard_summary()
            latest_stage_run = staging_summary["latest_dry_run"]
            latest_stage_artifact = staging_summary["latest_artifact"]
            cards.extend(
                [
                    (
                        "Staging Dry Run",
                        latest_stage_run.get_status_display() if latest_stage_run else "Not run",
                        latest_stage_run.dry_run_reference if latest_stage_run else "Run staging_deployment_dry_run",
                        "upload-cloud",
                    ),
                    (
                        "Staging Critical Steps",
                        str(staging_summary["failed_critical_steps"]),
                        "Critical staging blockers",
                        "alert-octagon",
                    ),
                    (
                        "GitHub Source Handoff",
                        staging_summary["git_source_status"]["status"].title(),
                        staging_summary["git_source_status"].get("branch") or "Branch not detected",
                        "git-branch",
                    ),
                    (
                        "Staging Artifact",
                        latest_stage_artifact.get_status_display() if latest_stage_artifact else "Not generated",
                        latest_stage_artifact.artifact_reference if latest_stage_artifact else "Generate staging evidence archive",
                        "archive",
                    ),
                ]
            )
        if can_view_staging_readiness(request.user):
            readiness_summary = get_staging_readiness_dashboard_summary()
            latest_readiness_pack = readiness_summary["latest_pack"]
            latest_source_snapshot = readiness_summary["latest_source_snapshot"]
            cards.extend(
                [
                    (
                        "Staging Readiness Blockers",
                        str(readiness_summary["open_critical_count"]),
                        f"High: {readiness_summary['open_high_count']}",
                        "check-circle",
                    ),
                    (
                        "Clean Source Snapshot",
                        latest_source_snapshot.get_status_display() if latest_source_snapshot else "Not recorded",
                        latest_source_snapshot.snapshot_reference if latest_source_snapshot else "Run source_handoff_snapshot",
                        "git-branch",
                    ),
                    (
                        "Readiness Pack",
                        latest_readiness_pack.get_status_display() if latest_readiness_pack else "Not generated",
                        latest_readiness_pack.pack_reference if latest_readiness_pack else "Generate staging readiness pack",
                        "archive",
                    ),
                ]
            )
        if can_view_readiness_closure(request.user):
            closure_summary = get_readiness_closure_dashboard_summary()
            latest_closure_plan = closure_summary["latest_plan"]
            latest_closure_go = closure_summary["latest_go_no_go"]
            cards.extend(
                [
                    (
                        "Readiness Closure",
                        latest_closure_plan.get_status_display() if latest_closure_plan else "Not started",
                        latest_closure_plan.plan_reference if latest_closure_plan else "Create blocker closure plan",
                        "shield-check",
                    ),
                    (
                        "Readiness Go/No-Go",
                        latest_closure_go.get_status_display() if latest_closure_go else "Not recorded",
                        closure_summary["gate"]["status"].replace("_", " ").title(),
                        "flag",
                    ),
                ]
            )
        if can_view_staging_activation(request.user):
            activation_summary = get_staging_activation_dashboard_summary()
            latest_activation_rehearsal = activation_summary["latest_rehearsal"]
            latest_activation_approval = activation_summary["latest_approval"]
            cards.extend(
                [
                    (
                        "Staging Activation",
                        latest_activation_rehearsal.get_status_display() if latest_activation_rehearsal else "Not run",
                        latest_activation_rehearsal.rehearsal_reference if latest_activation_rehearsal else "Create staging activation rehearsal",
                        "server",
                    ),
                    (
                        "Activation Approval",
                        latest_activation_approval.get_status_display() if latest_activation_approval else "Not recorded",
                        f"Critical failed: {activation_summary['failed_critical_steps']}",
                        "flag",
                    ),
                ]
            )
        if can_view_local_access_windows(request.user):
            local_access_summary = get_local_access_window_dashboard_summary()
            latest_local_window = local_access_summary["latest_window"]
            latest_local_preflight = local_access_summary["latest_preflight"]
            cards.extend(
                [
                    (
                        "Local Access Window",
                        latest_local_window.get_status_display() if latest_local_window else "Not scheduled",
                        latest_local_window.window_reference if latest_local_window else "Create local access window",
                        "globe",
                    ),
                    (
                        "Cloudflare Access Evidence",
                        local_access_summary["latest_access_evidence"].get_status_display() if local_access_summary["latest_access_evidence"] else "Not recorded",
                        "External users disabled by default",
                        "shield",
                    ),
                    (
                        "Local Access Preflight",
                        latest_local_preflight.get_status_display() if latest_local_preflight else "Not run",
                        f"Critical blockers: {local_access_summary['critical_blockers']}",
                        "activity",
                    ),
                    (
                        "Local Access Archive",
                        local_access_summary["latest_archive"].get_status_display() if local_access_summary["latest_archive"] else "Not generated",
                        "Protected evidence archive",
                        "archive",
                    ),
                ]
            )
        if can_view_all_withdrawals(request.user):
            pending_withdrawals = WithdrawalRequest.objects.filter(
                fund=fund,
                status=WithdrawalRequest.Status.SUBMITTED,
            ).count()
            under_review_withdrawals = WithdrawalRequest.objects.filter(
                fund=fund,
                status=WithdrawalRequest.Status.UNDER_REVIEW,
            ).count()
            payout_pending_withdrawals = WithdrawalRequest.objects.filter(
                fund=fund,
                status__in=[WithdrawalRequest.Status.APPROVED, WithdrawalRequest.Status.PAYOUT_PENDING],
            ).count()
            unavailable_estimates = WithdrawalRequest.objects.filter(
                fund=fund,
                estimated_payout__isnull=True,
            ).count()
            recent_decision_count = WithdrawalDecision.objects.filter(withdrawal_request__fund=fund).count()
            cards.extend(
                [
                    ("Pending Withdrawals", str(pending_withdrawals), "Submitted requests", "corner-up-right"),
                    ("Under Review", str(under_review_withdrawals), "Withdrawal review queue", "search"),
                    ("Awaiting Payout", str(payout_pending_withdrawals), "Approved or payout placeholder", "clock"),
                    ("Unavailable Estimates", str(unavailable_estimates), "Manual review required", "alert-circle"),
                    ("Withdrawal Decisions", str(recent_decision_count), "Decision timeline entries", "clipboard"),
                ]
            )
        if can_view_distributions(request.user):
            distribution_declarations = DistributionDeclaration.objects.filter(fund=fund)
            unpaid_distribution_entitlements = DistributionEntitlement.objects.filter(
                distribution_declaration__fund=fund,
            ).exclude(payment_status=DistributionEntitlement.PaymentStatus.PAID).exclude(
                status__in=[DistributionEntitlement.Status.CANCELLED, DistributionEntitlement.Status.REVERSED]
            )
            cards.extend(
                [
                    ("Distribution Drafts", str(distribution_declarations.filter(status__in=[DistributionDeclaration.Status.DRAFT, DistributionDeclaration.Status.SUBMITTED, DistributionDeclaration.Status.UNDER_REVIEW]).count()), "Declaration queue", "share-2"),
                    ("Awaiting Distribution Posting", str(distribution_declarations.filter(status=DistributionDeclaration.Status.ENTITLEMENT_CALCULATED).count()), "Calculated entitlements", "book-open"),
                    ("Unpaid Distributions", str(unpaid_distribution_entitlements.count()), "Member payment status", "clock"),
                    ("Completed Distributions", str(distribution_declarations.filter(status=DistributionDeclaration.Status.COMPLETED).count()), "Manual/off-system workflow", "check-circle"),
                    ("Reversed Distributions", str(distribution_declarations.filter(status=DistributionDeclaration.Status.REVERSED).count()), "Correction history", "rotate-ccw"),
                ]
            )
        if can_view_loans(request.user):
            active_loans = LoanAccount.objects.filter(fund=fund, status=LoanAccount.Status.ACTIVE)
            pending_loan_applications = LoanApplication.objects.filter(
                fund=fund,
                status__in=[
                    LoanApplication.Status.SUBMITTED,
                    LoanApplication.Status.UNDER_REVIEW,
                    LoanApplication.Status.GUARANTOR_REVIEW,
                    LoanApplication.Status.INFO_REQUESTED,
                ],
            ).count()
            overdue_loan_repayments = LoanRepaymentSchedule.objects.filter(
                loan_account__fund=fund,
                status=LoanRepaymentSchedule.Status.OVERDUE,
            ).count()
            cards.extend(
                [
                    ("Pending Loan Apps", str(pending_loan_applications), "Loan review queue", "briefcase"),
                    ("Active Loans", str(active_loans.count()), "Disbursed loan accounts", "file-text"),
                    (
                        "Loan Outstanding",
                        money(fund.base_currency, active_loans.aggregate(total=Sum("outstanding_total")).get("total") or Decimal("0.00")),
                        "Manual/off-system balances",
                        "database",
                    ),
                    ("Overdue Loan Rows", str(overdue_loan_repayments), "Repayment schedule flags", "alert-circle"),
                ]
            )
        if can_view_all_governance(request.user):
            current_constitution = GovernanceDocument.objects.filter(document_type=GovernanceDocument.DocumentType.CONSTITUTION, is_current=True).first()
            current_withdrawal_policy = GovernanceDocument.objects.filter(document_type=GovernanceDocument.DocumentType.WITHDRAWAL_POLICY, is_current=True).first()
            pending_documents = GovernanceDocument.objects.filter(status__in=[GovernanceDocument.Status.DRAFT, GovernanceDocument.Status.UNDER_REVIEW]).count()
            pending_acknowledgement_count = DocumentAcknowledgement.objects.filter(status=DocumentAcknowledgement.Status.PENDING).count()
            overdue_acknowledgements = DocumentAcknowledgement.objects.filter(status=DocumentAcknowledgement.Status.OVERDUE).count()
            open_scenarios = ScenarioTest.objects.filter(status__in=[ScenarioTest.Status.OPEN, ScenarioTest.Status.UNDER_REVIEW]).count()
            high_risk_scenarios = ScenarioTest.objects.filter(
                status__in=[ScenarioTest.Status.OPEN, ScenarioTest.Status.UNDER_REVIEW],
                risk_rating__in=[ScenarioTest.RiskRating.HIGH, ScenarioTest.RiskRating.CRITICAL],
            ).count()
            recent_governance_decisions = GovernanceDecision.objects.exclude(status=GovernanceDecision.Status.DRAFT).count()
            cards.extend(
                [
                    ("Constitution Version", current_constitution.version if current_constitution else "Unavailable", current_constitution.title if current_constitution else "No current constitution", "book-open"),
                    ("Withdrawal Policy Version", current_withdrawal_policy.version if current_withdrawal_policy else "Unavailable", current_withdrawal_policy.title if current_withdrawal_policy else "No current policy", "file-text"),
                    ("Documents Pending", str(pending_documents), "Governance approval queue", "upload"),
                    ("Acknowledgements Pending", str(pending_acknowledgement_count), "Member document requirements", "check-square"),
                    ("Overdue Acknowledgements", str(overdue_acknowledgements), "Needs follow-up", "alert-circle"),
                    ("Open Scenario Tests", str(open_scenarios), "Governance rule exercises", "activity"),
                    ("High/Critical Gaps", str(high_risk_scenarios), "Scenario risk queue", "alert-triangle"),
                    ("Governance Decisions", str(recent_governance_decisions), "Evidence trail records", "clipboard"),
                ]
            )
        if can_view_membership_applications(request.user):
            now = timezone.now()
            pending_invitations = MemberInvitation.objects.filter(
                fund=fund,
                status__in=[MemberInvitation.Status.DRAFT, MemberInvitation.Status.SENT],
            ).count()
            expiring_invitations = MemberInvitation.objects.filter(
                fund=fund,
                status=MemberInvitation.Status.SENT,
                expires_at__lte=now + timedelta(days=3),
                expires_at__gte=now,
            ).count()
            submitted_applications = MembershipApplication.objects.filter(
                fund=fund,
                status=MembershipApplication.Status.SUBMITTED,
            ).count()
            under_review_applications = MembershipApplication.objects.filter(
                fund=fund,
                status__in=[MembershipApplication.Status.UNDER_REVIEW, MembershipApplication.Status.INFO_REQUESTED],
            ).count()
            awaiting_conversion = MembershipApplication.objects.filter(
                fund=fund,
                status=MembershipApplication.Status.APPROVED,
            ).count()
            incomplete_onboarding = OnboardingChecklist.objects.filter(
                fund=fund,
            ).exclude(onboarding_status=OnboardingChecklist.Status.COMPLETE).count()
            cards.extend(
                [
                    ("Pending Invitations", str(pending_invitations), "Draft or sent invite links", "mail"),
                    ("Expiring Invitations", str(expiring_invitations), "Sent links expiring soon", "clock"),
                    ("Submitted Applications", str(submitted_applications), "Awaiting review", "file-plus"),
                    ("Applications Under Review", str(under_review_applications), "Info requested or review queue", "search"),
                    ("Awaiting Conversion", str(awaiting_conversion), "Approved applications", "user-plus"),
                    ("Incomplete Onboarding", str(incomplete_onboarding), "Checklist follow-up", "list"),
                ]
            )
        if can_view_notifications(request.user):
            cards.extend(
                [
                    ("Queued Notifications", str(NotificationMessage.objects.filter(status=NotificationMessage.Status.QUEUED).count()), "Awaiting delivery command", "bell"),
                    ("Failed Notifications", str(NotificationMessage.objects.filter(status=NotificationMessage.Status.FAILED).count()), "Retry or review required", "alert-circle"),
                ]
            )
        recent_transactions = LedgerTransaction.objects.filter(fund=fund).select_related("member__user", "base_currency")[:8]
    elif fund and profile:
        summary = get_member_account_summary(profile, fund)
        contribution_summary = current_month_contribution_summary(fund, member=profile)
        current_schedule = contribution_summary["schedules"].first()
        latest_snapshot = (
            MemberMonthlySnapshot.objects.filter(
                fund=fund,
                member=profile,
                monthly_valuation__close_status=MonthlyValuation.CloseStatus.CLOSED,
            )
            .select_related("monthly_valuation")
            .order_by("-year", "-month")
            .first()
        )
        latest_published_statement = (
            MemberMonthlyStatement.objects.filter(
                fund=fund,
                member=profile,
                status=MemberMonthlyStatement.Status.PUBLISHED,
            )
            .select_related("fund__base_currency", "monthly_valuation")
            .order_by("-year", "-month", "-statement_version")
            .first()
        )
        latest_withdrawal_request = (
            WithdrawalRequest.objects.filter(fund=fund, member=profile)
            .order_by("-created_at")
            .first()
        )
        pending_acknowledgement_count = DocumentAcknowledgement.objects.filter(
            member=profile,
            status__in=[DocumentAcknowledgement.Status.PENDING, DocumentAcknowledgement.Status.OVERDUE],
        ).count()
        latest_governance_document = visible_governance_documents_for_user(request.user).filter(is_current=True).first()
        current_constitution = visible_governance_documents_for_user(request.user).filter(document_type=GovernanceDocument.DocumentType.CONSTITUTION, is_current=True).first()
        current_member_policy = visible_governance_documents_for_user(request.user).filter(
            document_type__in=[GovernanceDocument.DocumentType.WITHDRAWAL_POLICY, GovernanceDocument.DocumentType.MEMBER_AGREEMENT],
            is_current=True,
        ).first()
        latest_application = (
            MembershipApplication.objects.filter(applicant_user=request.user, fund=fund)
            .order_by("-created_at")
            .first()
        )
        latest_onboarding_checklist = (
            OnboardingChecklist.objects.filter(member=profile, fund=fund)
            .order_by("-created_at")
            .first()
        )
        latest_member_performance_summary = (
            MemberPerformanceSummary.objects.filter(
                member=profile,
                member_visible=True,
                performance_period__fund=fund,
                performance_period__status=PortfolioPerformancePeriod.Status.PUBLISHED,
            )
            .select_related("performance_period")
            .first()
        )
        latest_member_annual_summary = (
            MemberAnnualSummary.objects.filter(
                member=profile,
                member_visible=True,
                reporting_period__fund=fund,
            )
            .select_related("reporting_period", "currency")
            .first()
        )
        latest_distribution_entitlement = (
            DistributionEntitlement.objects.filter(
                member=profile,
                distribution_declaration__fund=fund,
            )
            .exclude(distribution_declaration__status__in=[DistributionDeclaration.Status.DRAFT, DistributionDeclaration.Status.CANCELLED])
            .select_related("distribution_declaration", "currency")
            .order_by("-created_at")
            .first()
        )
        distribution_outstanding_total = (
            DistributionEntitlement.objects.filter(
                member=profile,
                distribution_declaration__fund=fund,
            ).aggregate(total=Sum("outstanding_amount")).get("total")
            or Decimal("0.00")
        )
        fund_investment_value = calculate_portfolio_value(fund)
        cards = [
            ("This Month Expected", money(fund.base_currency, contribution_summary["expected"]), "Current schedule amount", "calendar"),
            ("This Month Paid", money(fund.base_currency, contribution_summary["received"]), "Linked posted payments", "check-circle"),
            ("This Month Outstanding", money(fund.base_currency, contribution_summary["outstanding"]), "Amount still due", "alert-circle"),
            ("Payment Status", current_schedule.get_status_display() if current_schedule else "Not scheduled", "Current month schedule", "activity"),
            ("My Contributions", money(fund.base_currency, summary["total_contributions_base"]), "Posted contribution ledger", "credit-card"),
            ("My Units", units(summary["total_units"]), "Issued units", "pie-chart"),
            ("Current Unit Price", unit_price(fund.base_currency, summary["current_unit_price"]), "Milestone 2 estimate", "activity"),
            ("Estimated Value", money(fund.base_currency, summary["current_value_base"]), "Units times current unit price", "trending-up"),
            (
                "Latest Closed Value",
                money(fund.base_currency, latest_snapshot.closing_value if latest_snapshot else Decimal("0.00")),
                f"{latest_snapshot.year}-{latest_snapshot.month:02d}" if latest_snapshot else "No closed snapshot",
                "lock",
            ),
            (
                "Official Unit Price",
                unit_price(fund.base_currency, latest_snapshot.unit_price if latest_snapshot else get_current_official_unit_price(fund)),
                "Latest closed month",
                "target",
            ),
            (
                "Units At Close",
                units(latest_snapshot.closing_units if latest_snapshot else Decimal("0.000000")),
                f"{latest_snapshot.year}-{latest_snapshot.month:02d}" if latest_snapshot else "No closed snapshot",
                "pie-chart",
            ),
            (
                "Latest Statement",
                f"{latest_published_statement.year}-{latest_published_statement.month:02d}" if latest_published_statement else "Not published",
                latest_published_statement.statement_reference if latest_published_statement else "No published statement",
                "file-text",
            ),
            (
                "Statement Value",
                money(fund.base_currency, latest_published_statement.closing_value if latest_published_statement else Decimal("0.00")),
                "Latest published statement",
                "trending-up",
            ),
            (
                "Statement Unit Price",
                unit_price(fund.base_currency, latest_published_statement.unit_price if latest_published_statement else Decimal("1.000000")),
                "Latest official published statement",
                "target",
            ),
            (
                "Latest Withdrawal",
                latest_withdrawal_request.get_status_display() if latest_withdrawal_request else "No requests",
                latest_withdrawal_request.request_reference if latest_withdrawal_request else "Create a request when needed",
                "corner-up-right",
            ),
            (
                "Withdrawal Estimate",
                money(fund.base_currency, latest_withdrawal_request.estimated_payout if latest_withdrawal_request and latest_withdrawal_request.estimated_payout is not None else Decimal("0.00")),
                "Latest request estimate",
                "activity",
            ),
            (
                "Withdrawal Requests",
                str(WithdrawalRequest.objects.filter(fund=fund, member=profile).count()),
                "Your logged requests",
                "list",
            ),
            (
                "Latest Distribution",
                latest_distribution_entitlement.get_payment_status_display() if latest_distribution_entitlement else "No entitlement",
                latest_distribution_entitlement.distribution_declaration.title if latest_distribution_entitlement else "No member distribution visible",
                "share-2",
            ),
            (
                "Distribution Outstanding",
                money(fund.base_currency, distribution_outstanding_total),
                "Manual/off-system payment status",
                "clock",
            ),
            (
                "Required Acknowledgements",
                str(pending_acknowledgement_count),
                "Pending or overdue documents",
                "check-square",
            ),
            (
                "Current Constitution",
                current_constitution.version if current_constitution else "Unavailable",
                current_constitution.title if current_constitution else "No current constitution",
                "book-open",
            ),
            (
                "Latest Governance Document",
                latest_governance_document.version if latest_governance_document else "Unavailable",
                latest_governance_document.title if latest_governance_document else "No visible documents",
                "folder",
            ),
            (
                "Current Policy",
                current_member_policy.version if current_member_policy else "Unavailable",
                current_member_policy.title if current_member_policy else "No visible policy",
                "shield",
            ),
            (
                "Application Status",
                latest_application.get_status_display() if latest_application else "No application",
                latest_application.full_name if latest_application else "Invite-only applications",
                "file-plus",
            ),
            (
                "Onboarding",
                latest_onboarding_checklist.get_onboarding_status_display() if latest_onboarding_checklist else "Not started",
                latest_onboarding_checklist.blockers if latest_onboarding_checklist and latest_onboarding_checklist.blockers else "Checklist progress",
                "list",
            ),
            (
                "Fund Investments",
                money(fund.base_currency, fund_investment_value),
                "High-level approved portfolio summary",
                "trending-up",
            ),
            (
                "Latest Performance",
                latest_member_performance_summary.performance_period.period_reference if latest_member_performance_summary else "Not published",
                "Member-visible summary",
                "bar-chart",
            ),
            (
                "Unit Price Movement",
                f"{latest_member_performance_summary.unit_price_return_percent}%" if latest_member_performance_summary else "-",
                "Informational, not guaranteed",
                "activity",
            ),
            (
                "Performance Value",
                money(fund.base_currency, latest_member_performance_summary.closing_value if latest_member_performance_summary else Decimal("0.00")),
                "Latest published member summary",
                "target",
            ),
            (
                "Annual Summary",
                latest_member_annual_summary.reporting_period.title if latest_member_annual_summary else "Not published",
                "Information-only source-data summary",
                "clipboard",
            ),
        ]
        recent_transactions = LedgerTransaction.objects.filter(fund=fund, member=profile).select_related("base_currency")[:8]
    else:
        cards = [
            ("Current NAV", "GBP 0.00", "Seed the demo fund to begin", "trending-up"),
        ]
    cards = [card_dict(request.user, item) for item in cards]
    nav_chart = monthly_nav_chart_context(fund)
    role_count = Role.objects.count()
    return render(
        request,
        "fund/dashboard.html",
        {
            "fund": fund,
            "cards": cards,
            "role_count": role_count,
            "recent_transactions": recent_transactions,
            "latest_published_statement": latest_published_statement,
            "latest_withdrawal_request": latest_withdrawal_request,
            "latest_governance_document": latest_governance_document,
            "pending_acknowledgement_count": pending_acknowledgement_count,
            "latest_application": latest_application,
            "latest_onboarding_checklist": latest_onboarding_checklist,
            "latest_performance_period": latest_performance_period,
            "latest_member_performance_summary": latest_member_performance_summary,
            "latest_distribution_entitlement": latest_distribution_entitlement,
            "latest_member_annual_summary": latest_member_annual_summary,
            **nav_chart,
            "page_title": "Dashboard",
        },
    )


@login_required
def global_search(request):
    query = request.GET.get("q", "").strip()
    results = search_records(request.user, query)
    return render(
        request,
        "fund/search_results.html",
        {
            "page_title": "Search",
            "query": query,
            "results": results,
        },
    )


@login_required
def user_settings(request):
    from .pilot_read_only import read_default_or_create
    preference, _ = read_default_or_create(UserPreference, user=request.user)
    form = UserPreferenceForm(request.POST or None, instance=preference)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Settings saved.")
        return redirect("user_settings")
    admin_links = []
    if is_founder_admin(request.user):
        admin_links = [
            ("Security policy", "security_policy"),
            ("Notification policy", "notification_policy"),
            ("Acceptance policy", "acceptance_policy"),
            ("Operations dashboard", "operations_dashboard"),
        ]
    return render(
        request,
        "fund/user_settings.html",
        {
            "page_title": "Settings",
            "form": form,
            "preference": preference,
            "admin_links": admin_links,
        },
    )


@login_required
def module_placeholder(request, module_slug):
    title, message = PLACEHOLDER_MODULES.get(
        module_slug,
        ("Coming Soon", "This module is intentionally outside Milestone 1."),
    )
    return render(
        request,
        "fund/placeholder.html",
        {"page_title": title, "module_title": title, "message": message},
    )


@login_required
def ledger_list(request):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    queryset = LedgerTransaction.objects.filter(fund=fund).select_related(
        "member__user",
        "base_currency",
        "original_currency",
        "created_by",
        "approved_by",
    )
    if not can_view_all_financials(request.user):
        if not profile:
            raise PermissionDenied("A member profile is required.")
        queryset = queryset.filter(member=profile)

    form = LedgerFilterForm(request.GET or None)
    if form.is_valid():
        data = form.cleaned_data
        if data.get("transaction_type"):
            queryset = queryset.filter(transaction_type=data["transaction_type"])
        if data.get("status"):
            queryset = queryset.filter(status=data["status"])
        if data.get("member"):
            queryset = queryset.filter(member__user__email__icontains=data["member"])
        if data.get("date_from"):
            queryset = queryset.filter(transaction_date__gte=data["date_from"])
        if data.get("date_to"):
            queryset = queryset.filter(transaction_date__lte=data["date_to"])
        if data.get("currency"):
            queryset = queryset.filter(base_currency__code__iexact=data["currency"])

    return render(
        request,
        "fund/ledger_list.html",
        {
            "page_title": "Ledger",
            "filter_form": form,
            "transactions": queryset,
            "can_create": can_create_transactions(request.user),
        },
    )


@login_required
def ledger_detail(request, pk):
    ledger_transaction = get_object_or_404(
        LedgerTransaction.objects.select_related("fund", "member__user", "base_currency", "original_currency", "created_by", "approved_by"),
        pk=pk,
    )
    profile = user_profile(request.user)
    if not can_view_all_financials(request.user) and ledger_transaction.member_id != getattr(profile, "id", None):
        raise PermissionDenied("You can only view your own ledger transactions.")
    return render(
        request,
        "fund/ledger_detail.html",
        {
            "page_title": ledger_transaction.transaction_reference,
            "transaction": ledger_transaction,
            "unit_transactions": ledger_transaction.unit_transactions.select_related("member__user"),
            "can_post": can_post_transaction(request.user, ledger_transaction) and ledger_transaction.status == LedgerTransaction.Status.DRAFT,
            "can_reverse": can_reverse_transaction(request.user, ledger_transaction) and ledger_transaction.status == LedgerTransaction.Status.POSTED,
        },
    )


@login_required
def ledger_create(request):
    if not can_create_transactions(request.user):
        raise PermissionDenied("You do not have permission to create ledger transactions.")
    fund = current_fund_or_404()
    initial = {
        "fund": fund,
        "original_currency": fund.base_currency,
        "base_currency": fund.base_currency,
        "direction": LedgerTransaction.Direction.INFLOW,
    }
    if request.GET.get("transaction_type"):
        initial["transaction_type"] = request.GET["transaction_type"]
    form = LedgerTransactionForm(request.POST or None, user=request.user, initial=initial)
    if request.method == "POST" and form.is_valid():
        ledger_transaction = create_draft_transaction(
            fund=fund,
            transaction_type=form.cleaned_data["transaction_type"],
            member=form.cleaned_data["member"],
            transaction_date=form.cleaned_data["transaction_date"],
            description=form.cleaned_data["description"],
            original_amount=form.cleaned_data["original_amount"],
            original_currency=form.cleaned_data["original_currency"],
            base_amount=form.cleaned_data["base_amount"],
            base_currency=form.cleaned_data["base_currency"],
            exchange_rate_used=form.cleaned_data["exchange_rate_used"],
            direction=form.cleaned_data["direction"],
            created_by=request.user,
            notes=form.cleaned_data["notes"],
            request=request,
        )
        messages.success(request, "Draft ledger transaction created.")
        return redirect("ledger_detail", pk=ledger_transaction.pk)
    return render(
        request,
        "fund/ledger_form.html",
        {
            "page_title": "Create Draft Transaction",
            "form": form,
        },
    )


@login_required
def ledger_post(request, pk):
    ledger_transaction = get_object_or_404(LedgerTransaction, pk=pk)
    if request.method != "POST":
        return redirect("ledger_detail", pk=pk)
    try:
        posted = post_transaction(ledger_transaction, approved_by=request.user, request=request)
        messages.success(request, "Ledger transaction posted.")
        return redirect("ledger_detail", pk=posted.pk)
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
        return redirect("ledger_detail", pk=pk)


@login_required
def ledger_reverse(request, pk):
    ledger_transaction = get_object_or_404(LedgerTransaction, pk=pk)
    if not can_reverse_transaction(request.user, ledger_transaction):
        raise PermissionDenied("You do not have permission to reverse ledger transactions.")
    form = ReversalForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            reversal = reverse_transaction(
                ledger_transaction,
                reversed_by=request.user,
                reason=form.cleaned_data["reason"],
                request=request,
            )
            messages.success(request, "Reversal transaction created.")
            return redirect("ledger_detail", pk=reversal.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/ledger_reverse.html",
        {
            "page_title": "Reverse Transaction",
            "transaction": ledger_transaction,
            "form": form,
        },
    )


@login_required
def member_account_list(request):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    queryset = MemberAccount.objects.filter(fund=fund).select_related("member__user", "fund__base_currency")
    if not can_view_all_financials(request.user):
        if not profile:
            raise PermissionDenied("A member profile is required.")
        queryset = queryset.filter(member=profile)
    return render(
        request,
        "fund/member_account_list.html",
        {
            "page_title": "Member Accounts",
            "accounts": queryset,
            "can_view_all": can_view_all_financials(request.user),
        },
    )


@login_required
def member_account_detail(request, pk):
    account = get_object_or_404(MemberAccount.objects.select_related("member__user", "fund__base_currency"), pk=pk)
    profile = user_profile(request.user)
    if not can_view_all_financials(request.user) and account.member_id != getattr(profile, "id", None):
        raise PermissionDenied("You can only view your own member account.")
    ledger_transactions = account.member.ledger_transactions.filter(fund=account.fund).select_related("base_currency")[:25]
    unit_transactions = account.member.unit_transactions.filter(fund=account.fund).select_related("ledger_transaction")[:25]
    return render(
        request,
        "fund/member_account_detail.html",
        {
            "page_title": "Member Account",
            "account": account,
            "summary": get_member_account_summary(account.member, account.fund),
            "ledger_transactions": ledger_transactions,
            "unit_transactions": unit_transactions,
        },
    )


@login_required
def my_member_account(request):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    if getattr(request, "external_pilot_read_only", False) and not MemberAccount.objects.filter(member=profile, fund=fund).exists():
        return render(request, "fund/pilot_read_unavailable.html", {"page_title": "My Account", "unavailable_message": "Member account not yet prepared."})
    summary = get_member_account_summary(profile, fund)
    return redirect("member_account_detail", pk=summary["account"].pk)


@login_required
def audit_log_list(request):
    if not (is_founder_admin(request.user) or is_auditor(request.user)):
        raise PermissionDenied("You do not have permission to view audit logs.")
    logs = AuditLog.objects.select_related("actor")[:100]
    return render(
        request,
        "fund/audit_log_list.html",
        {
            "page_title": "Audit Log",
            "logs": logs,
        },
    )


def require_reporting_view(user):
    if not can_view_reporting(user):
        raise PermissionDenied("You do not have permission to view reporting records.")


def require_reporting_manage(user):
    if not can_manage_reporting_periods(user):
        raise PermissionDenied("Only Founder Admin can manage this reporting action.")


@login_required
def reporting_dashboard(request):
    if not can_view_reporting(request.user):
        return redirect("my_annual_summary_list")
    fund = current_fund_or_404()
    periods = ReportingPeriod.objects.filter(fund=fund).select_related("base_currency")[:8]
    packs = ExportPack.objects.filter(fund=fund).select_related("reporting_period", "generated_by")[:8]
    context = {
        "page_title": "Reporting",
        "fund": fund,
        "periods": periods,
        "packs": packs,
        "period_count": ReportingPeriod.objects.filter(fund=fund).count(),
        "completed_pack_count": ExportPack.objects.filter(fund=fund, status__in=[ExportPack.Status.COMPLETED, ExportPack.Status.DOWNLOADED]).count(),
        "summary_count": MemberAnnualSummary.objects.filter(reporting_period__fund=fund).count(),
        "open_checklist_count": YearEndChecklist.objects.filter(reporting_period__fund=fund).exclude(status=YearEndChecklist.Status.COMPLETED).count(),
        "can_manage": can_manage_reporting_periods(request.user),
    }
    return render(request, "fund/reporting_dashboard.html", context)


@login_required
def reporting_period_list(request):
    require_reporting_view(request.user)
    fund = current_fund_or_404()
    periods = ReportingPeriod.objects.filter(fund=fund).select_related("base_currency", "prepared_by", "reviewed_by", "finalised_by")
    return render(
        request,
        "fund/reporting_period_list.html",
        {
            "page_title": "Reporting Periods",
            "periods": periods,
            "can_manage": can_manage_reporting_periods(request.user),
        },
    )


@login_required
def reporting_period_new(request):
    require_reporting_manage(request.user)
    fund = current_fund_or_404()
    form = ReportingPeriodForm(request.POST or None, fund=fund)
    if request.method == "POST" and form.is_valid():
        try:
            period = create_reporting_period(
                fund,
                request.user,
                period_type=form.cleaned_data["period_type"],
                title=form.cleaned_data["title"],
                start_date=form.cleaned_data["start_date"],
                end_date=form.cleaned_data["end_date"],
                reporting_basis=form.cleaned_data["reporting_basis"],
                base_currency=form.cleaned_data["base_currency"],
                notes=form.cleaned_data["notes"],
                disclaimer_text=form.cleaned_data["disclaimer_text"],
            )
            messages.success(request, "Reporting period created.")
            return redirect("reporting_period_detail", pk=period.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reporting_period_form.html", {"page_title": "New Reporting Period", "form": form})


@login_required
def reporting_period_detail(request, pk):
    require_reporting_view(request.user)
    period = get_object_or_404(ReportingPeriod.objects.select_related("fund", "base_currency"), pk=pk)
    checklist = getattr(period, "year_end_checklist", None)
    return render(
        request,
        "fund/reporting_period_detail.html",
        {
            "page_title": period.title,
            "period": period,
            "checklist": checklist,
            "packs": period.export_packs.select_related("generated_by")[:20],
            "summaries": period.member_annual_summaries.select_related("member__user", "currency")[:20],
            "decisions": period.decisions.select_related("actor", "export_pack")[:20],
            "can_manage": can_manage_reporting_periods(request.user),
        },
    )


@login_required
def reporting_period_prepare(request, pk):
    require_reporting_view(request.user)
    period = get_object_or_404(ReportingPeriod, pk=pk)
    form = ReportingActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            prepare_reporting_period(period, request.user, notes=form.cleaned_data["notes"])
            messages.success(request, "Reporting period prepared.")
            return redirect("reporting_period_detail", pk=pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reporting_action.html", {"page_title": "Prepare Reporting Period", "form": form, "object": period, "action_label": "Prepare"})


@login_required
def reporting_period_review(request, pk):
    require_reporting_manage(request.user)
    period = get_object_or_404(ReportingPeriod, pk=pk)
    form = ReportingActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            review_reporting_period(period, request.user, notes=form.cleaned_data["notes"])
            messages.success(request, "Reporting period reviewed.")
            return redirect("reporting_period_detail", pk=pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reporting_action.html", {"page_title": "Review Reporting Period", "form": form, "object": period, "action_label": "Review"})


@login_required
def reporting_period_finalise(request, pk):
    require_reporting_manage(request.user)
    period = get_object_or_404(ReportingPeriod, pk=pk)
    form = ReportingActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            finalise_reporting_period(period, request.user, reason=form.cleaned_data["reason"])
            messages.success(request, "Reporting period finalised.")
            return redirect("reporting_period_detail", pk=pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reporting_action.html", {"page_title": "Finalise Reporting Period", "form": form, "object": period, "action_label": "Finalise"})


@login_required
def reporting_checklist_detail(request, period_id):
    require_reporting_view(request.user)
    period = get_object_or_404(ReportingPeriod, pk=period_id)
    checklist = create_year_end_checklist(period, actor=request.user)
    return render(
        request,
        "fund/year_end_checklist_detail.html",
        {
            "page_title": "Year-End Checklist",
            "period": period,
            "checklist": checklist,
            "can_manage": can_manage_reporting_periods(request.user),
        },
    )


@login_required
def reporting_checklist_refresh(request, period_id):
    require_reporting_view(request.user)
    if request.method != "POST":
        return redirect("reporting_checklist_detail", period_id=period_id)
    period = get_object_or_404(ReportingPeriod, pk=period_id)
    checklist = create_year_end_checklist(period, actor=request.user)
    try:
        refresh_year_end_checklist(checklist, actor=request.user)
        messages.success(request, "Year-end checklist refreshed.")
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("reporting_checklist_detail", period_id=period_id)


@login_required
def reporting_checklist_complete(request, period_id):
    require_reporting_manage(request.user)
    period = get_object_or_404(ReportingPeriod, pk=period_id)
    checklist = create_year_end_checklist(period, actor=request.user)
    form = ReportingActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            complete_year_end_checklist(checklist, request.user, notes=form.cleaned_data["notes"])
            messages.success(request, "Year-end checklist completed.")
            return redirect("reporting_checklist_detail", period_id=period_id)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reporting_action.html", {"page_title": "Complete Year-End Checklist", "form": form, "object": checklist, "action_label": "Complete"})


@login_required
def member_annual_summary_list(request):
    require_reporting_view(request.user)
    fund = current_fund_or_404()
    summaries = MemberAnnualSummary.objects.filter(reporting_period__fund=fund).select_related("reporting_period", "member__user", "currency")
    return render(
        request,
        "fund/member_annual_summary_list.html",
        {
            "page_title": "Member Annual Summaries",
            "summaries": summaries,
            "can_manage": can_manage_reporting_periods(request.user),
        },
    )


@login_required
def member_annual_summary_detail(request, pk):
    summary = get_object_or_404(MemberAnnualSummary.objects.select_related("reporting_period", "member__user", "currency"), pk=pk)
    if not can_view_member_annual_summary(request.user, summary):
        raise PermissionDenied("You do not have permission to view this member annual summary.")
    return render(
        request,
        "fund/member_annual_summary_detail.html",
        {
            "page_title": "Member Annual Summary",
            "summary": summary,
            "can_manage": can_manage_reporting_periods(request.user),
        },
    )


@login_required
def member_annual_summary_generate(request, period_id):
    require_reporting_view(request.user)
    if request.method != "POST":
        return redirect("reporting_period_detail", pk=period_id)
    period = get_object_or_404(ReportingPeriod, pk=period_id)
    try:
        count = len(create_all_member_annual_summaries(period, actor=request.user))
        messages.success(request, f"Prepared {count} member annual summarie(s).")
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("reporting_period_detail", pk=period_id)


@login_required
def member_annual_summary_publish(request, pk):
    require_reporting_manage(request.user)
    summary = get_object_or_404(MemberAnnualSummary, pk=pk)
    form = ReportingActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        from .reporting import publish_member_annual_summary

        try:
            publish_member_annual_summary(summary, request.user, notes=form.cleaned_data["notes"])
            messages.success(request, "Member annual summary published.")
            return redirect("member_annual_summary_detail", pk=pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reporting_action.html", {"page_title": "Publish Member Annual Summary", "form": form, "object": summary, "action_label": "Publish"})


@login_required
def my_annual_summary_list(request):
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    summaries = MemberAnnualSummary.objects.filter(member=profile, member_visible=True).select_related("reporting_period", "currency")
    return render(request, "fund/my_annual_summary_list.html", {"page_title": "My Annual Summaries", "summaries": summaries})


@login_required
def my_annual_summary_detail(request, pk):
    profile = user_profile(request.user)
    summary = get_object_or_404(MemberAnnualSummary.objects.select_related("reporting_period", "currency"), pk=pk, member=profile, member_visible=True)
    return render(request, "fund/member_annual_summary_detail.html", {"page_title": "My Annual Summary", "summary": summary, "can_manage": False})


@login_required
def reporting_export_pack_list(request):
    require_reporting_view(request.user)
    fund = current_fund_or_404()
    packs = ExportPack.objects.filter(fund=fund).select_related("reporting_period", "generated_by", "downloaded_by")
    return render(
        request,
        "fund/reporting_export_pack_list.html",
        {
            "page_title": "Export Packs",
            "packs": packs,
            "can_manage": can_manage_reporting_periods(request.user),
        },
    )


@login_required
def reporting_export_pack_new(request, period_id):
    require_reporting_view(request.user)
    period = get_object_or_404(ReportingPeriod, pk=period_id)
    form = ExportPackCreateForm(request.POST or None, fund=period.fund)
    if request.method == "POST" and form.is_valid():
        member = form.cleaned_data.get("member")
        filters = {"member_id": member.pk} if member else {}
        try:
            pack = create_reporting_export_pack(
                period,
                request.user,
                form.cleaned_data["pack_type"],
                title=form.cleaned_data["title"],
                description=form.cleaned_data["description"],
                filters=filters,
                includes_sensitive_evidence=form.cleaned_data["includes_sensitive_evidence"],
            )
            messages.success(request, "Export pack created.")
            return redirect("reporting_export_pack_detail", pk=pack.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reporting_export_pack_form.html", {"page_title": "New Export Pack", "form": form, "period": period})


@login_required
def reporting_export_pack_detail(request, pk):
    pack = get_object_or_404(ExportPack.objects.select_related("reporting_period", "generated_by", "downloaded_by"), pk=pk)
    if not can_view_reporting(request.user) and not protected_member_pack_view_allowed(request.user, pack):
        raise PermissionDenied("You do not have permission to view this export pack.")
    return render(
        request,
        "fund/reporting_export_pack_detail.html",
        {
            "page_title": "Export Pack",
            "pack": pack,
            "items": pack.items.all(),
            "decisions": pack.decisions.select_related("actor")[:20],
            "can_manage": can_manage_reporting_periods(request.user),
        },
    )


def protected_member_pack_view_allowed(user, pack):
    if pack.pack_type != ExportPack.PackType.MEMBER_PACK:
        return False
    try:
        return str(user.profile.pk) == str((pack.filters or {}).get("member_id", ""))
    except Exception:
        return False


@login_required
def reporting_export_pack_generate(request, pk):
    require_reporting_view(request.user)
    if request.method != "POST":
        return redirect("reporting_export_pack_detail", pk=pk)
    pack = get_object_or_404(ExportPack, pk=pk)
    try:
        generate_reporting_export_pack(pack, actor=request.user)
        messages.success(request, "Export pack generated.")
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("reporting_export_pack_detail", pk=pk)


@login_required
def reporting_export_pack_download(request, pk):
    pack = get_object_or_404(ExportPack, pk=pk)
    try:
        path = protected_export_pack_download(pack, request.user)
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
        return redirect("reporting_export_pack_detail", pk=pk)
    return FileResponse(open(path, "rb"), as_attachment=True, filename=pack.filename)


@login_required
def reporting_export_pack_archive(request, pk):
    require_reporting_manage(request.user)
    pack = get_object_or_404(ExportPack, pk=pk)
    form = ReportingActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            archive_reporting_export_pack(pack, request.user, reason=form.cleaned_data["reason"])
            messages.success(request, "Export pack archived.")
            return redirect("reporting_export_pack_detail", pk=pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reporting_action.html", {"page_title": "Archive Export Pack", "form": form, "object": pack, "action_label": "Archive"})


@login_required
def reporting_policy(request):
    require_reporting_manage(request.user)
    fund = current_fund_or_404()
    policy = get_export_policy(fund)
    form = ExportPolicyForm(request.POST or None, instance=policy)
    if request.method == "POST" and form.is_valid():
        try:
            update_export_policy(policy, request.user, **form.cleaned_data)
            messages.success(request, "Export policy updated.")
            return redirect("reporting_policy")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reporting_policy.html", {"page_title": "Export Policy", "form": form, "policy": policy})


@login_required
def reporting_reconcile_packs(request, period_id=None):
    require_reporting_view(request.user)
    period = get_object_or_404(ReportingPeriod, pk=period_id) if period_id else None
    results = reconcile_export_packs(reporting_period=period, fund=current_fund_or_404() if period is None else None)
    return render(request, "fund/reporting_reconcile.html", {"page_title": "Export Pack Reconciliation", "results": results, "period": period})


@login_required
def reporting_reports(request):
    require_reporting_view(request.user)
    fund = current_fund_or_404()
    report_type = request.GET.get("type", "packs")
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="reporting-{report_type}.csv"'
    writer = csv.writer(response)
    if report_type == "summaries":
        writer.writerow(["Period", "Member", "Currency", "Closing Value", "Contributions", "Withdrawals", "Distributions", "Data Quality", "Visible"])
        for summary in MemberAnnualSummary.objects.filter(reporting_period__fund=fund).select_related("reporting_period", "member", "currency"):
            writer.writerow([
                summary.reporting_period.title,
                summary.member,
                summary.currency.code,
                summary.closing_value,
                summary.total_contributions,
                summary.total_withdrawal_redemptions,
                summary.total_distributions_declared,
                summary.get_data_quality_display(),
                summary.member_visible,
            ])
    elif report_type == "checklists":
        writer.writerow(["Period", "Status", "Open Issues"])
        for checklist in YearEndChecklist.objects.filter(reporting_period__fund=fund).select_related("reporting_period"):
            writer.writerow([checklist.reporting_period.title, checklist.get_status_display(), checklist.open_issues_summary])
    else:
        writer.writerow(["Reference", "Period", "Type", "Status", "Filename", "Checksum", "Generated At"])
        for pack in ExportPack.objects.filter(fund=fund).select_related("reporting_period"):
            writer.writerow([pack.pack_reference, pack.reporting_period.title, pack.get_pack_type_display(), pack.get_status_display(), pack.filename, pack.checksum_sha256, pack.generated_at])
    return response


@login_required
def integrity_dashboard(request):
    require_integrity_view(request.user)
    fund = current_fund_or_404()
    if not getattr(request, "external_pilot_read_only", False):
        seed_integrity_check_definitions(actor=request.user if can_run_integrity(request.user) else None)
    summary = get_integrity_dashboard_summary(fund)
    issues = (
        IntegrityIssue.objects.filter(Q(fund=fund) | Q(fund__isnull=True))
        .select_related("check_definition", "assigned_to", "linked_governance_decision")
        .order_by("status", "-severity", "-last_seen_at")[:10]
    )
    runs = IntegrityRun.objects.filter(Q(fund=fund) | Q(fund__isnull=True)).select_related("started_by")[:8]
    return render(
        request,
        "fund/integrity_dashboard.html",
        {
            "page_title": "Integrity Center",
            "fund": fund,
            "summary": summary,
            "issues": issues,
            "runs": runs,
            "can_run": can_run_integrity(request.user),
            "can_manage_policy": can_edit_integrity_policy(request.user),
        },
    )


@login_required
def integrity_run_list(request):
    require_integrity_view(request.user)
    fund = current_fund_or_404()
    runs = IntegrityRun.objects.filter(Q(fund=fund) | Q(fund__isnull=True)).select_related("started_by", "fund")[:100]
    return render(request, "fund/integrity_run_list.html", {"page_title": "Integrity Runs", "runs": runs, "can_run": can_run_integrity(request.user)})


@login_required
def integrity_run_new(request):
    require_integrity_run(request.user)
    fund = current_fund_or_404()
    form = IntegrityRunForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        run_type = form.cleaned_data["run_type"]
        try:
            if run_type == IntegrityRun.RunType.FULL:
                run = run_full_integrity_check(fund=fund, actor=request.user)
            else:
                run = run_category_integrity_check(run_type, fund=fund, actor=request.user)
            messages.success(request, "Integrity run completed.")
            return redirect("integrity_run_detail", pk=run.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/integrity_run_form.html", {"page_title": "Run Integrity Checks", "form": form})


@login_required
def integrity_run_detail(request, pk):
    require_integrity_view(request.user)
    run = get_object_or_404(IntegrityRun.objects.select_related("fund", "started_by"), pk=pk)
    issues = run.issues.select_related("check_definition", "assigned_to", "linked_governance_decision")[:200]
    return render(request, "fund/integrity_run_detail.html", {"page_title": run.run_reference, "run": run, "issues": issues})


@login_required
def integrity_check_list(request):
    require_integrity_view(request.user)
    if not getattr(request, "external_pilot_read_only", False):
        seed_integrity_check_definitions(actor=request.user if can_run_integrity(request.user) else None)
    checks = IntegrityCheckDefinition.objects.order_by("category", "check_code")
    return render(request, "fund/integrity_check_list.html", {"page_title": "Integrity Checks", "checks": checks, "can_toggle": can_toggle_integrity_check(request.user)})


@login_required
def integrity_check_detail(request, pk):
    require_integrity_view(request.user)
    check = get_object_or_404(IntegrityCheckDefinition, pk=pk)
    issues = check.issues.select_related("fund", "assigned_to").order_by("status", "-last_seen_at")[:100]
    return render(request, "fund/integrity_check_detail.html", {"page_title": check.name, "check": check, "issues": issues, "can_toggle": can_toggle_integrity_check(request.user)})


@login_required
def integrity_check_toggle(request, pk):
    require_integrity_check_toggle(request.user)
    check = get_object_or_404(IntegrityCheckDefinition, pk=pk)
    if request.method == "POST":
        try:
            toggle_integrity_check_definition(check, request.user)
            messages.success(request, "Integrity check updated.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("integrity_check_detail", pk=pk)


@login_required
def integrity_issue_list(request):
    require_integrity_view(request.user)
    fund = current_fund_or_404()
    form = IntegrityIssueFilterForm(request.GET or None)
    issues = IntegrityIssue.objects.filter(Q(fund=fund) | Q(fund__isnull=True)).select_related("check_definition", "assigned_to", "linked_governance_decision")
    if form.is_valid():
        if form.cleaned_data.get("status"):
            issues = issues.filter(status=form.cleaned_data["status"])
        if form.cleaned_data.get("severity"):
            issues = issues.filter(severity=form.cleaned_data["severity"])
        if form.cleaned_data.get("category"):
            issues = issues.filter(category=form.cleaned_data["category"])
        if form.cleaned_data.get("q"):
            query = form.cleaned_data["q"]
            issues = issues.filter(Q(issue_reference__icontains=query) | Q(title__icontains=query) | Q(description__icontains=query) | Q(related_reference__icontains=query))
    return render(
        request,
        "fund/integrity_issue_list.html",
        {"page_title": "Integrity Issues", "issues": issues[:300], "form": form},
    )


@login_required
def integrity_issue_detail(request, pk):
    require_integrity_view(request.user)
    issue = get_object_or_404(IntegrityIssue.objects.select_related("fund", "check_definition", "assigned_to", "resolved_by", "accepted_by", "linked_governance_decision"), pk=pk)
    decisions = issue.decisions.select_related("actor", "linked_governance_decision")[:100]
    return render(
        request,
        "fund/integrity_issue_detail.html",
        {
            "page_title": issue.issue_reference,
            "issue": issue,
            "decisions": decisions,
            "can_manage": can_manage_integrity_issue(request.user, issue),
        },
    )


def _integrity_issue_action(request, pk, action):
    issue = get_object_or_404(IntegrityIssue.objects.select_related("fund", "assigned_to", "linked_governance_decision"), pk=pk)
    require_integrity_manage_issue(request.user, issue)
    policy = get_integrity_policy(issue.fund)
    form = IntegrityIssueActionForm(
        request.POST or None,
        fund=issue.fund,
        require_notes=action in {"resolve", "false_positive"},
        require_reason=action in {"accept_risk", "defer", "reopen"},
        require_deferred_until=action == "defer",
        require_governance=action == "accept_risk" and issue.severity == "critical" and policy.require_governance_decision_for_accepted_critical_issue,
    )
    labels = {
        "assign": "Assign",
        "resolve": "Resolve",
        "accept_risk": "Accept Risk",
        "false_positive": "Mark False Positive",
        "defer": "Defer",
        "reopen": "Reopen",
    }
    if request.method == "POST" and form.is_valid():
        try:
            if action == "assign":
                assigned_profile = form.cleaned_data.get("assigned_to")
                assign_integrity_issue(
                    issue,
                    request.user,
                    assigned_to=assigned_profile.user if assigned_profile else None,
                    assigned_role=form.cleaned_data.get("assigned_role") or None,
                    notes=form.cleaned_data.get("notes", ""),
                )
            elif action == "resolve":
                resolve_integrity_issue(issue, request.user, form.cleaned_data["notes"])
            elif action == "accept_risk":
                accept_integrity_issue_risk(issue, request.user, form.cleaned_data["reason"], governance_decision=form.cleaned_data.get("governance_decision"))
            elif action == "false_positive":
                mark_integrity_issue_false_positive(issue, request.user, form.cleaned_data["notes"])
            elif action == "defer":
                defer_integrity_issue(issue, request.user, form.cleaned_data["deferred_until"], form.cleaned_data["reason"])
            elif action == "reopen":
                reopen_integrity_issue(issue, request.user, form.cleaned_data["reason"])
            messages.success(request, "Integrity issue updated.")
            return redirect("integrity_issue_detail", pk=pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/integrity_issue_action.html",
        {"page_title": labels[action], "form": form, "issue": issue, "action_label": labels[action]},
    )


@login_required
def integrity_issue_assign(request, pk):
    return _integrity_issue_action(request, pk, "assign")


@login_required
def integrity_issue_resolve(request, pk):
    return _integrity_issue_action(request, pk, "resolve")


@login_required
def integrity_issue_accept_risk(request, pk):
    return _integrity_issue_action(request, pk, "accept_risk")


@login_required
def integrity_issue_false_positive(request, pk):
    return _integrity_issue_action(request, pk, "false_positive")


@login_required
def integrity_issue_defer(request, pk):
    return _integrity_issue_action(request, pk, "defer")


@login_required
def integrity_issue_reopen(request, pk):
    return _integrity_issue_action(request, pk, "reopen")


@login_required
def integrity_policy(request):
    require_integrity_policy_edit(request.user)
    fund = current_fund_or_404()
    policy = get_integrity_policy(fund)
    form = IntegrityPolicyForm(request.POST or None, instance=policy)
    if request.method == "POST" and form.is_valid():
        try:
            update_integrity_policy(policy, request.user, **form.cleaned_data)
            messages.success(request, "Integrity policy updated.")
            return redirect("integrity_policy")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/integrity_policy.html", {"page_title": "Integrity Policy", "policy": policy, "form": form})


@login_required
def integrity_reports(request):
    require_integrity_view(request.user)
    fund = current_fund_or_404()
    form = IntegrityReportForm(request.GET or None)
    if form.is_valid() and request.GET.get("download"):
        return export_integrity_report(fund=fund, filters=form.cleaned_data, actor=request.user)
    return render(request, "fund/integrity_reports.html", {"page_title": "Integrity Reports", "form": form})


def remediation_plan_queryset(fund):
    return RemediationPlan.objects.filter(Q(fund=fund) | Q(fund__isnull=True)).select_related(
        "fund",
        "owner_user",
        "reviewer_user",
        "approved_by",
        "signed_off_by",
        "linked_governance_decision",
        "created_by",
    )


@login_required
def remediation_dashboard(request):
    require_remediation_view(request.user)
    fund = current_fund_or_404()
    summary = get_remediation_dashboard_summary(fund)
    plans = remediation_plan_queryset(fund)[:8]
    tasks = RemediationTask.objects.filter(Q(remediation_plan__fund=fund) | Q(remediation_plan__fund__isnull=True)).select_related("remediation_plan", "assigned_to")[:8]
    exceptions = RemediationException.objects.filter(Q(integrity_issue__fund=fund) | Q(integrity_issue__fund__isnull=True)).select_related("integrity_issue", "accepted_by")[:8]
    return render(
        request,
        "fund/remediation_dashboard.html",
        {
            "page_title": "Remediation Center",
            "fund": fund,
            "summary": summary,
            "plans": plans,
            "tasks": tasks,
            "exceptions": exceptions,
            "can_manage": can_manage_remediation_plan(request.user),
            "can_edit_policy": can_edit_remediation_policy(request.user),
        },
    )


@login_required
def remediation_plan_list(request):
    require_remediation_view(request.user)
    fund = current_fund_or_404()
    status = request.GET.get("status", "")
    plans = remediation_plan_queryset(fund)
    if status:
        plans = plans.filter(status=status)
    return render(
        request,
        "fund/remediation_plan_list.html",
        {
            "page_title": "Remediation Plans",
            "plans": plans[:300],
            "status": status,
            "status_choices": RemediationPlan.Status.choices,
            "can_create": can_manage_remediation_plan(request.user),
        },
    )


@login_required
def remediation_plan_new(request):
    require_remediation_manage(request.user)
    fund = current_fund_or_404()
    form = RemediationPlanForm(request.POST or None, fund=fund)
    if request.method == "POST" and form.is_valid():
        try:
            data = form.cleaned_data
            data["fund"] = fund
            plan = create_remediation_plan(request.user, data)
            messages.success(request, "Remediation plan created.")
            return redirect("remediation_plan_detail", pk=plan.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_plan_form.html", {"page_title": "New Remediation Plan", "form": form})


@login_required
def remediation_plan_detail(request, pk):
    require_remediation_view(request.user)
    fund = current_fund_or_404()
    plan = get_object_or_404(remediation_plan_queryset(fund), pk=pk)
    return render(
        request,
        "fund/remediation_plan_detail.html",
        {
            "page_title": plan.plan_reference,
            "plan": plan,
            "plan_issues": plan.plan_issues.select_related("integrity_issue", "linked_by", "removed_by")[:200],
            "tasks": plan.tasks.select_related("integrity_issue", "assigned_to", "completed_by")[:200],
            "evidence_items": plan.evidence.select_related("remediation_task", "integrity_issue", "uploaded_by", "verified_by")[:200],
            "reviews": plan.reviews.select_related("reviewer", "linked_governance_decision")[:100],
            "exceptions": plan.exceptions.select_related("integrity_issue", "accepted_by")[:100],
            "decisions": plan.decisions.select_related("actor", "linked_governance_decision")[:200],
            "can_manage": can_manage_remediation_plan(request.user, plan=plan),
            "can_signoff": can_signoff_remediation_plan(request.user, plan),
        },
    )


def _remediation_plan_action(request, pk, action):
    require_remediation_view(request.user)
    fund = current_fund_or_404()
    plan = get_object_or_404(remediation_plan_queryset(fund), pk=pk)
    policy = get_remediation_policy(plan.fund)
    if action != "signoff":
        require_remediation_manage(request.user, plan=plan)
    labels = {
        "submit": ("Submit Remediation Plan", "Submit"),
        "approve": ("Approve Remediation Plan", "Approve"),
        "start": ("Start Remediation Plan", "Start"),
        "ready": ("Mark Ready For Review", "Ready for review"),
        "signoff": ("Sign Off Remediation Plan", "Sign off"),
        "reject": ("Reject Remediation Plan", "Reject"),
        "cancel": ("Cancel Remediation Plan", "Cancel"),
    }
    form = RemediationPlanActionForm(
        request.POST or None,
        require_reason=action in {"reject", "cancel"},
        require_governance=action == "signoff" and plan.severity == "critical" and policy.require_governance_decision_for_critical_signoff and not plan.linked_governance_decision,
        show_resolve=action == "signoff",
    )
    if request.method == "POST" and form.is_valid():
        try:
            reason = form.cleaned_data.get("reason")
            notes = form.cleaned_data.get("notes")
            governance_decision = form.cleaned_data.get("governance_decision")
            if action == "submit":
                plan = submit_remediation_plan(plan, request.user)
            elif action == "approve":
                plan = approve_remediation_plan(plan, request.user, reason=reason, governance_decision=governance_decision)
            elif action == "start":
                plan = start_remediation_plan(plan, request.user)
            elif action == "ready":
                plan = mark_remediation_plan_ready_for_review(plan, request.user, notes=notes)
            elif action == "signoff":
                plan = signoff_remediation_plan(
                    plan,
                    request.user,
                    reason=reason,
                    governance_decision=governance_decision,
                    resolve_linked_issues=form.cleaned_data.get("resolve_linked_issues", False),
                )
            elif action == "reject":
                plan = reject_remediation_plan(plan, request.user, reason)
            elif action == "cancel":
                plan = cancel_remediation_plan(plan, request.user, reason)
            messages.success(request, "Remediation plan updated.")
            return redirect("remediation_plan_detail", pk=plan.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/remediation_action.html", {"page_title": title, "object": plan, "form": form, "button_label": button})


@login_required
def remediation_plan_submit(request, pk):
    return _remediation_plan_action(request, pk, "submit")


@login_required
def remediation_plan_approve(request, pk):
    return _remediation_plan_action(request, pk, "approve")


@login_required
def remediation_plan_start(request, pk):
    return _remediation_plan_action(request, pk, "start")


@login_required
def remediation_plan_ready(request, pk):
    return _remediation_plan_action(request, pk, "ready")


@login_required
def remediation_plan_signoff(request, pk):
    return _remediation_plan_action(request, pk, "signoff")


@login_required
def remediation_plan_reject(request, pk):
    return _remediation_plan_action(request, pk, "reject")


@login_required
def remediation_plan_cancel(request, pk):
    return _remediation_plan_action(request, pk, "cancel")


@login_required
def remediation_plan_issue_add(request, pk):
    require_remediation_view(request.user)
    fund = current_fund_or_404()
    plan = get_object_or_404(remediation_plan_queryset(fund), pk=pk)
    require_remediation_manage(request.user, plan=plan)
    form = RemediationIssueLinkForm(request.POST or None, fund=fund)
    if request.method == "POST" and form.is_valid():
        try:
            link_issue_to_remediation_plan(plan, form.cleaned_data["issue"], request.user, notes=form.cleaned_data.get("notes"))
            messages.success(request, "Integrity issue linked to remediation plan.")
            return redirect("remediation_plan_detail", pk=plan.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_issue_link.html", {"page_title": "Link Integrity Issue", "plan": plan, "form": form})


@login_required
def remediation_plan_issue_remove(request, pk):
    require_remediation_view(request.user)
    link = get_object_or_404(RemediationPlanIssue.objects.select_related("remediation_plan", "integrity_issue"), pk=pk)
    require_remediation_manage(request.user, plan=link.remediation_plan, issue=link.integrity_issue)
    form = RemediationPlanIssueRemoveForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            remove_issue_from_remediation_plan(link, request.user, form.cleaned_data["reason"])
            messages.success(request, "Issue removed from remediation plan.")
            return redirect("remediation_plan_detail", pk=link.remediation_plan.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_action.html", {"page_title": "Remove Linked Issue", "object": link, "form": form, "button_label": "Remove"})


@login_required
def remediation_task_new(request, pk):
    require_remediation_view(request.user)
    fund = current_fund_or_404()
    plan = get_object_or_404(remediation_plan_queryset(fund), pk=pk)
    require_remediation_manage(request.user, plan=plan)
    form = RemediationTaskForm(request.POST or None, plan=plan)
    if request.method == "POST" and form.is_valid():
        try:
            task = create_remediation_task(plan, request.user, form.cleaned_data)
            messages.success(request, "Remediation task created.")
            return redirect("remediation_task_detail", pk=task.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_task_form.html", {"page_title": "New Remediation Task", "plan": plan, "form": form})


@login_required
def remediation_task_detail(request, pk):
    require_remediation_view(request.user)
    task = get_object_or_404(RemediationTask.objects.select_related("remediation_plan", "integrity_issue", "assigned_to", "completed_by", "rejected_by"), pk=pk)
    return render(
        request,
        "fund/remediation_task_detail.html",
        {
            "page_title": task.task_reference,
            "task": task,
            "evidence_items": task.evidence.select_related("uploaded_by", "verified_by")[:100],
            "decisions": task.decisions.select_related("actor")[:100],
            "can_manage": can_manage_remediation_plan(request.user, plan=task.remediation_plan, issue=task.integrity_issue),
        },
    )


def _remediation_task_action(request, pk, action):
    require_remediation_view(request.user)
    task = get_object_or_404(RemediationTask.objects.select_related("remediation_plan", "integrity_issue"), pk=pk)
    require_remediation_manage(request.user, plan=task.remediation_plan, issue=task.integrity_issue)
    form = RemediationTaskActionForm(request.POST or None, require_reason=action == "reject")
    labels = {
        "assign": ("Assign Remediation Task", "Assign"),
        "complete": ("Complete Remediation Task", "Complete"),
        "reject": ("Reject Remediation Task", "Reject"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            if action == "assign":
                task = assign_remediation_task(task, request.user, assigned_to=form.cleaned_data.get("assigned_to"), assigned_role=form.cleaned_data.get("assigned_role") or None, reason=form.cleaned_data.get("reason"))
            elif action == "complete":
                task = complete_remediation_task(task, request.user, notes=form.cleaned_data.get("notes"))
            elif action == "reject":
                task = reject_remediation_task(task, request.user, form.cleaned_data["reason"])
            messages.success(request, "Remediation task updated.")
            return redirect("remediation_task_detail", pk=task.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/remediation_action.html", {"page_title": title, "object": task, "form": form, "button_label": button})


@login_required
def remediation_task_assign(request, pk):
    return _remediation_task_action(request, pk, "assign")


@login_required
def remediation_task_complete(request, pk):
    return _remediation_task_action(request, pk, "complete")


@login_required
def remediation_task_reject(request, pk):
    return _remediation_task_action(request, pk, "reject")


@login_required
def remediation_evidence_upload(request, pk):
    require_remediation_view(request.user)
    fund = current_fund_or_404()
    plan = get_object_or_404(remediation_plan_queryset(fund), pk=pk)
    require_remediation_manage(request.user, plan=plan)
    form = RemediationEvidenceForm(request.POST or None, request.FILES or None, plan=plan)
    if request.method == "POST" and form.is_valid():
        try:
            data = form.cleaned_data.copy()
            file = data.pop("file", None)
            task = data.pop("remediation_task", None)
            issue = data.pop("integrity_issue", None)
            evidence = upload_remediation_evidence(plan, request.user, file=file, data=data, task=task, issue=issue)
            messages.success(request, "Remediation evidence uploaded.")
            return redirect("remediation_evidence_detail", pk=evidence.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_evidence_form.html", {"page_title": "Upload Remediation Evidence", "plan": plan, "form": form})


@login_required
def remediation_evidence_detail(request, pk):
    require_remediation_view(request.user)
    evidence = get_object_or_404(RemediationEvidence.objects.select_related("remediation_plan", "remediation_task", "integrity_issue", "uploaded_by", "verified_by", "rejected_by"), pk=pk)
    return render(
        request,
        "fund/remediation_evidence_detail.html",
        {
            "page_title": evidence.evidence_reference,
            "evidence": evidence,
            "decisions": evidence.decisions.select_related("actor")[:100],
            "can_verify": can_verify_remediation_evidence(request.user, plan=evidence.remediation_plan),
            "can_download": can_download_remediation_evidence(request.user, evidence=evidence),
        },
    )


def _remediation_evidence_action(request, pk, action):
    require_remediation_view(request.user)
    evidence = get_object_or_404(RemediationEvidence.objects.select_related("remediation_plan"), pk=pk)
    if not can_verify_remediation_evidence(request.user, plan=evidence.remediation_plan):
        raise PermissionDenied("You do not have permission to verify remediation evidence.")
    form = RemediationPlanActionForm(request.POST or None, require_reason=action == "reject")
    label = "Verify Evidence" if action == "verify" else "Reject Evidence"
    if request.method == "POST" and form.is_valid():
        try:
            if action == "verify":
                evidence = verify_remediation_evidence(evidence, request.user, reason=form.cleaned_data.get("reason"))
            else:
                evidence = reject_remediation_evidence(evidence, request.user, form.cleaned_data["reason"])
            messages.success(request, "Remediation evidence updated.")
            return redirect("remediation_evidence_detail", pk=evidence.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_action.html", {"page_title": label, "object": evidence, "form": form, "button_label": label.split()[0]})


@login_required
def remediation_evidence_verify(request, pk):
    return _remediation_evidence_action(request, pk, "verify")


@login_required
def remediation_evidence_reject(request, pk):
    return _remediation_evidence_action(request, pk, "reject")


@login_required
def remediation_evidence_download(request, pk):
    require_remediation_view(request.user)
    evidence = get_object_or_404(RemediationEvidence, pk=pk)
    file_field = protected_remediation_evidence_download(evidence, request.user, request=request)
    filename = evidence.file.name.rsplit("/", 1)[-1] if evidence.file else evidence.evidence_reference
    return protected_file_response(file_field, filename)


@login_required
def remediation_review_new(request, pk):
    require_remediation_view(request.user)
    fund = current_fund_or_404()
    plan = get_object_or_404(remediation_plan_queryset(fund), pk=pk)
    require_remediation_manage(request.user, plan=plan)
    form = RemediationReviewForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            review = create_remediation_review(plan, request.user, form.cleaned_data["reviewer"], form.cleaned_data["review_type"])
            messages.success(request, "Remediation review requested.")
            return redirect("remediation_plan_detail", pk=review.remediation_plan.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_review_form.html", {"page_title": "Request Remediation Review", "plan": plan, "form": form})


def _remediation_review_action(request, pk, action):
    require_remediation_view(request.user)
    review = get_object_or_404(RemediationReview.objects.select_related("remediation_plan", "reviewer"), pk=pk)
    form = RemediationPlanActionForm(request.POST or None, require_reason=action == "reject")
    label = "Approve Review" if action == "approve" else "Reject Review"
    if request.method == "POST" and form.is_valid():
        try:
            if action == "approve":
                review = approve_remediation_review(review, request.user, notes=form.cleaned_data.get("notes"), governance_decision=form.cleaned_data.get("governance_decision"))
            else:
                review = reject_remediation_review(review, request.user, form.cleaned_data["reason"])
            messages.success(request, "Remediation review updated.")
            return redirect("remediation_plan_detail", pk=review.remediation_plan.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_action.html", {"page_title": label, "object": review, "form": form, "button_label": label.split()[0]})


@login_required
def remediation_review_approve(request, pk):
    return _remediation_review_action(request, pk, "approve")


@login_required
def remediation_review_reject(request, pk):
    return _remediation_review_action(request, pk, "reject")


@login_required
def remediation_exception_list(request):
    require_remediation_view(request.user)
    fund = current_fund_or_404()
    exceptions = RemediationException.objects.filter(Q(integrity_issue__fund=fund) | Q(integrity_issue__fund__isnull=True)).select_related("integrity_issue", "remediation_plan", "accepted_by", "linked_governance_decision")[:300]
    return render(request, "fund/remediation_exception_list.html", {"page_title": "Remediation Exceptions", "exceptions": exceptions})


@login_required
def remediation_exception_new(request, pk):
    require_remediation_view(request.user)
    issue = get_object_or_404(IntegrityIssue.objects.select_related("fund"), pk=pk)
    policy = get_remediation_policy(issue.fund)
    require_remediation_manage(request.user, issue=issue)
    form = RemediationExceptionForm(
        request.POST or None,
        require_governance=issue.severity == "critical" and policy.require_governance_decision_for_critical_signoff,
    )
    if request.method == "POST" and form.is_valid():
        try:
            exception = create_remediation_exception(
                issue,
                request.user,
                form.cleaned_data["exception_type"],
                form.cleaned_data["reason"],
                expires_at=form.cleaned_data.get("expires_at"),
                governance_decision=form.cleaned_data.get("linked_governance_decision"),
            )
            messages.success(request, "Remediation exception recorded.")
            return redirect("remediation_exception_detail", pk=exception.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_exception_form.html", {"page_title": "New Remediation Exception", "issue": issue, "form": form})


@login_required
def remediation_exception_detail(request, pk):
    require_remediation_view(request.user)
    exception = get_object_or_404(RemediationException.objects.select_related("integrity_issue", "remediation_plan", "accepted_by", "revoked_by", "linked_governance_decision"), pk=pk)
    return render(
        request,
        "fund/remediation_exception_detail.html",
        {
            "page_title": exception.exception_reference,
            "exception": exception,
            "decisions": exception.decisions.select_related("actor", "linked_governance_decision")[:100],
            "can_revoke": is_founder_admin(request.user),
        },
    )


@login_required
def remediation_exception_revoke(request, pk):
    require_remediation_view(request.user)
    exception = get_object_or_404(RemediationException.objects.select_related("integrity_issue"), pk=pk)
    form = RemediationPlanActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            exception = revoke_remediation_exception(exception, request.user, form.cleaned_data["reason"])
            messages.success(request, "Remediation exception revoked.")
            return redirect("remediation_exception_detail", pk=exception.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_action.html", {"page_title": "Revoke Remediation Exception", "object": exception, "form": form, "button_label": "Revoke"})


@login_required
def remediation_signoff_list(request):
    require_remediation_view(request.user)
    fund = current_fund_or_404()
    checklists = OperationalSignoffChecklist.objects.filter(Q(fund=fund) | Q(fund__isnull=True)).select_related("created_by", "signed_off_by", "latest_integrity_run", "latest_backup_record")[:200]
    return render(
        request,
        "fund/remediation_signoff_list.html",
        {
            "page_title": "Operational Sign-Off",
            "checklists": checklists,
            "can_create": is_founder_admin(request.user),
        },
    )


@login_required
def remediation_signoff_new(request):
    if not is_founder_admin(request.user):
        raise PermissionDenied("Only Founder Admin can create operational sign-off checklists.")
    fund = current_fund_or_404()
    form = OperationalSignoffChecklistForm(request.POST or None, initial={"title": "Pre-Live Readiness Gate"})
    if request.method == "POST" and form.is_valid():
        try:
            data = form.cleaned_data
            data["fund"] = fund
            checklist = create_operational_signoff_checklist(request.user, data)
            messages.success(request, "Operational sign-off checklist created.")
            return redirect("remediation_signoff_detail", pk=checklist.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_signoff_form.html", {"page_title": "New Operational Sign-Off Checklist", "form": form})


@login_required
def remediation_signoff_detail(request, pk):
    require_remediation_view(request.user)
    checklist = get_object_or_404(OperationalSignoffChecklist.objects.select_related("latest_integrity_run", "latest_backup_record", "signed_off_by", "rejected_by"), pk=pk)
    return render(
        request,
        "fund/remediation_signoff_detail.html",
        {
            "page_title": checklist.checklist_reference,
            "checklist": checklist,
            "items": checklist.items.select_related("related_integrity_issue", "related_remediation_plan", "evidence")[:200],
            "decisions": checklist.decisions.select_related("actor")[:100],
            "can_manage": is_founder_admin(request.user),
        },
    )


def _remediation_signoff_action(request, pk, action):
    require_remediation_view(request.user)
    checklist = get_object_or_404(OperationalSignoffChecklist, pk=pk)
    if action == "refresh":
        if not is_founder_admin(request.user):
            raise PermissionDenied("Only Founder Admin can refresh operational sign-off checklists.")
        if request.method == "POST":
            try:
                checklist = refresh_operational_signoff_checklist(checklist, actor=request.user)
                messages.success(request, "Operational sign-off checklist refreshed.")
                return redirect("remediation_signoff_detail", pk=checklist.pk)
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
        form = RemediationPlanActionForm()
        return render(request, "fund/remediation_action.html", {"page_title": "Refresh Operational Sign-Off", "object": checklist, "form": form, "button_label": "Refresh"})
    form = RemediationPlanActionForm(request.POST or None, require_reason=action == "reject")
    label = "Sign Off Operational Checklist" if action == "signoff" else "Reject Operational Checklist"
    if request.method == "POST" and form.is_valid():
        try:
            if action == "signoff":
                checklist = signoff_operational_checklist(checklist, request.user, reason=form.cleaned_data.get("reason"), governance_decision=form.cleaned_data.get("governance_decision"))
            else:
                checklist = reject_operational_checklist(checklist, request.user, form.cleaned_data["reason"])
            messages.success(request, "Operational sign-off updated.")
            return redirect("remediation_signoff_detail", pk=checklist.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_action.html", {"page_title": label, "object": checklist, "form": form, "button_label": label.split()[0]})


@login_required
def remediation_signoff_refresh(request, pk):
    return _remediation_signoff_action(request, pk, "refresh")


@login_required
def remediation_signoff_signoff(request, pk):
    return _remediation_signoff_action(request, pk, "signoff")


@login_required
def remediation_signoff_reject(request, pk):
    return _remediation_signoff_action(request, pk, "reject")


@login_required
def remediation_policy(request):
    require_remediation_policy_edit(request.user)
    fund = current_fund_or_404()
    policy = get_remediation_policy(fund)
    form = RemediationPolicyForm(request.POST or None, instance=policy)
    if request.method == "POST" and form.is_valid():
        try:
            update_remediation_policy(policy, request.user, **form.cleaned_data)
            messages.success(request, "Remediation policy updated.")
            return redirect("remediation_policy")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/remediation_policy.html", {"page_title": "Remediation Policy", "policy": policy, "form": form})


@login_required
def remediation_reports(request):
    require_remediation_view(request.user)
    fund = current_fund_or_404()
    form = RemediationReportForm(request.GET or None)
    if form.is_valid() and request.GET.get("download"):
        return export_remediation_report(fund=fund, filters=form.cleaned_data, actor=request.user)
    return render(request, "fund/remediation_reports.html", {"page_title": "Remediation Reports", "form": form})


def acceptance_pack_queryset():
    return AcceptanceTestPack.objects.select_related("fund", "created_by").prefetch_related("test_cases")


@login_required
def acceptance_dashboard(request):
    require_acceptance_view(request.user)
    summary = get_acceptance_dashboard_summary()
    packs = acceptance_pack_queryset()[:8]
    recent_cases = AcceptanceTestCase.objects.filter(
        status__in=[AcceptanceTestCase.Status.FAILED, AcceptanceTestCase.Status.BLOCKED]
    ).select_related("acceptance_pack", "completed_by")[:8]
    return render(
        request,
        "fund/acceptance_dashboard.html",
        {
            "page_title": "Acceptance Center",
            "summary": summary,
            "packs": packs,
            "recent_cases": recent_cases,
            "can_manage": can_manage_acceptance(request.user),
        },
    )


@login_required
def acceptance_pack_list(request):
    require_acceptance_view(request.user)
    return render(
        request,
        "fund/acceptance_pack_list.html",
        {
            "page_title": "Acceptance Packs",
            "packs": acceptance_pack_queryset(),
            "can_create": can_manage_acceptance(request.user),
        },
    )


@login_required
def acceptance_pack_new(request):
    require_acceptance_manage(request.user)
    form = AcceptanceTestPackForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            data = form.cleaned_data
            data["fund"] = current_fund_or_404()
            pack = create_acceptance_pack(request.user, data)
            messages.success(request, "Acceptance pack created.")
            return redirect("acceptance_pack_detail", pk=pack.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/acceptance_pack_form.html", {"page_title": "New Acceptance Pack", "form": form})


@login_required
def acceptance_pack_detail(request, pk):
    require_acceptance_view(request.user)
    pack = get_object_or_404(acceptance_pack_queryset(), pk=pk)
    return render(
        request,
        "fund/acceptance_pack_detail.html",
        {
            "page_title": pack.title,
            "pack": pack,
            "cases": pack.test_cases.select_related("completed_by").order_by("module_area", "title"),
            "runs": pack.runs.select_related("started_by")[:10],
            "decisions": pack.decisions.select_related("actor", "test_case", "evidence", "test_run")[:50],
            "can_manage": can_manage_acceptance(request.user),
            "can_archive": can_archive_acceptance_pack(request.user),
        },
    )


@login_required
def acceptance_pack_start(request, pk):
    require_acceptance_manage(request.user)
    pack = get_object_or_404(AcceptanceTestPack, pk=pk)
    if request.method == "POST":
        try:
            run = start_acceptance_pack(pack, request.user)
            messages.success(request, "Acceptance pack started.")
            return redirect("acceptance_run_detail", pk=run.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/acceptance_action.html", {"page_title": "Start Acceptance Pack", "object": pack, "form": AcceptanceCaseActionForm(), "button_label": "Start"})


@login_required
def acceptance_pack_archive(request, pk):
    pack = get_object_or_404(AcceptanceTestPack, pk=pk)
    if not can_archive_acceptance_pack(request.user):
        raise PermissionDenied("Only Founder Admin can archive acceptance packs.")
    form = AcceptanceCaseActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            archive_acceptance_pack(pack, request.user, reason=form.cleaned_data["reason"])
            messages.success(request, "Acceptance pack archived.")
            return redirect("acceptance_pack_detail", pk=pack.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/acceptance_action.html", {"page_title": "Archive Acceptance Pack", "object": pack, "form": form, "button_label": "Archive"})


@login_required
def acceptance_case_detail(request, pk):
    require_acceptance_view(request.user)
    test_case = get_object_or_404(AcceptanceTestCase.objects.select_related("acceptance_pack", "completed_by"), pk=pk)
    return render(
        request,
        "fund/acceptance_case_detail.html",
        {
            "page_title": test_case.title,
            "test_case": test_case,
            "evidence_items": test_case.evidence.select_related("uploaded_by", "verified_by")[:50],
            "decisions": test_case.decisions.select_related("actor", "evidence", "test_run")[:50],
            "can_manage": can_manage_acceptance(request.user),
        },
    )


def _acceptance_case_action(request, pk, status, page_title, button_label):
    require_acceptance_manage(request.user)
    test_case = get_object_or_404(AcceptanceTestCase.objects.select_related("acceptance_pack"), pk=pk)
    form = AcceptanceCaseActionForm(request.POST or None, require_reason=status in {AcceptanceTestCase.Status.FAILED, AcceptanceTestCase.Status.BLOCKED})
    if request.method == "POST" and form.is_valid():
        try:
            update_acceptance_case_status(
                test_case,
                request.user,
                status,
                reason=form.cleaned_data.get("reason", ""),
                notes=form.cleaned_data.get("notes", ""),
            )
            messages.success(request, "Acceptance case updated.")
            return redirect("acceptance_case_detail", pk=test_case.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/acceptance_action.html", {"page_title": page_title, "object": test_case, "form": form, "button_label": button_label})


@login_required
def acceptance_case_pass(request, pk):
    return _acceptance_case_action(request, pk, AcceptanceTestCase.Status.PASSED, "Pass Acceptance Case", "Pass")


@login_required
def acceptance_case_fail(request, pk):
    return _acceptance_case_action(request, pk, AcceptanceTestCase.Status.FAILED, "Fail Acceptance Case", "Fail")


@login_required
def acceptance_case_block(request, pk):
    return _acceptance_case_action(request, pk, AcceptanceTestCase.Status.BLOCKED, "Block Acceptance Case", "Block")


@login_required
def acceptance_case_skip(request, pk):
    return _acceptance_case_action(request, pk, AcceptanceTestCase.Status.SKIPPED, "Skip Acceptance Case", "Skip")


@login_required
def acceptance_evidence_upload(request, pk):
    require_acceptance_manage(request.user)
    test_case = get_object_or_404(AcceptanceTestCase.objects.select_related("acceptance_pack"), pk=pk)
    form = AcceptanceEvidenceForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            evidence = upload_acceptance_evidence(
                test_case,
                request.user,
                file=form.cleaned_data.get("file"),
                evidence_type=form.cleaned_data["evidence_type"],
                notes=form.cleaned_data.get("notes", ""),
            )
            messages.success(request, "Acceptance evidence uploaded.")
            return redirect("acceptance_case_detail", pk=evidence.test_case.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/acceptance_evidence_form.html", {"page_title": "Upload Acceptance Evidence", "test_case": test_case, "form": form})


@login_required
def acceptance_evidence_download(request, pk):
    require_acceptance_view(request.user)
    evidence = get_object_or_404(AcceptanceTestEvidence.objects.select_related("test_case__acceptance_pack"), pk=pk)
    file_field = protected_acceptance_evidence_download(evidence, request.user, request=request)
    return protected_file_response(file_field, file_field.name.rsplit("/", 1)[-1])


def _acceptance_evidence_action(request, pk, action):
    require_acceptance_view(request.user)
    evidence = get_object_or_404(AcceptanceTestEvidence.objects.select_related("test_case__acceptance_pack"), pk=pk)
    if not can_verify_acceptance_evidence(request.user):
        raise PermissionDenied("You do not have permission to verify acceptance evidence.")
    form = AcceptanceCaseActionForm(request.POST or None, require_reason=action == "reject")
    label = "Verify Acceptance Evidence" if action == "verify" else "Reject Acceptance Evidence"
    if request.method == "POST" and form.is_valid():
        try:
            if action == "verify":
                verify_acceptance_evidence(evidence, request.user, reason=form.cleaned_data.get("reason", ""))
            else:
                reject_acceptance_evidence(evidence, request.user, form.cleaned_data["reason"])
            messages.success(request, "Acceptance evidence updated.")
            return redirect("acceptance_case_detail", pk=evidence.test_case.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/acceptance_action.html", {"page_title": label, "object": evidence, "form": form, "button_label": label.split()[0]})


@login_required
def acceptance_evidence_verify(request, pk):
    return _acceptance_evidence_action(request, pk, "verify")


@login_required
def acceptance_evidence_reject(request, pk):
    return _acceptance_evidence_action(request, pk, "reject")


@login_required
def acceptance_run_list(request):
    require_acceptance_view(request.user)
    runs = AcceptanceTestRun.objects.select_related("acceptance_pack", "started_by")[:100]
    return render(request, "fund/acceptance_run_list.html", {"page_title": "Acceptance Runs", "runs": runs})


@login_required
def acceptance_run_detail(request, pk):
    require_acceptance_view(request.user)
    run = get_object_or_404(AcceptanceTestRun.objects.select_related("acceptance_pack", "started_by"), pk=pk)
    if request.method == "POST":
        require_acceptance_manage(request.user)
        try:
            complete_acceptance_run(run, actor=request.user)
            messages.success(request, "Acceptance run completed from current case statuses.")
            return redirect("acceptance_run_detail", pk=run.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/acceptance_run_detail.html",
        {"page_title": run.run_reference, "run": run, "cases": run.acceptance_pack.test_cases.select_related("completed_by")[:200], "can_manage": can_manage_acceptance(request.user)},
    )


@login_required
def acceptance_reports(request):
    require_acceptance_view(request.user)
    form = AcceptanceReportForm(request.GET or None)
    if form.is_valid() and request.GET.get("download"):
        return export_acceptance_report(form.cleaned_data["report_type"], actor=request.user)
    return render(
        request,
        "fund/acceptance_reports.html",
        {
            "page_title": "Acceptance Reports",
            "form": form,
            "latest_route": RoutePermissionCheckRun.objects.first(),
            "latest_clean": CleanPilotDatasetRun.objects.first(),
        },
    )


@login_required
def acceptance_policy(request):
    require_acceptance_view(request.user)
    return render(request, "fund/acceptance_policy.html", {"page_title": "Acceptance Policy", "can_manage": can_manage_acceptance(request.user)})


def production_simulation_run_queryset():
    return ProductionSimulationRun.objects.select_related("fund", "started_by", "evidence_archive").prefetch_related("checks")


def pilot_signoff_pack_queryset():
    return PilotSignoffPack.objects.select_related("fund", "production_simulation_run", "owner_user", "reviewer_user", "signed_off_by", "rejected_by").prefetch_related("items")


@login_required
def production_simulation_dashboard(request):
    require_production_simulation_view(request.user)
    context = production_simulation_status_context()
    if can_view_staging_readiness(request.user):
        context["staging_readiness_summary"] = get_staging_readiness_dashboard_summary()
    if can_view_readiness_closure(request.user):
        context["readiness_closure_summary"] = get_readiness_closure_dashboard_summary()
    if can_view_staging_activation(request.user):
        context["staging_activation_summary"] = get_staging_activation_dashboard_summary()
    return render(
        request,
        "fund/production_simulation_dashboard.html",
        {"page_title": "Production Simulation", **context, "can_manage": can_manage_production_simulation(request.user)},
    )


@login_required
def production_simulation_run_list(request):
    require_production_simulation_view(request.user)
    return render(
        request,
        "fund/production_simulation_run_list.html",
        {"page_title": "Simulation Runs", "runs": production_simulation_run_queryset()[:200], "can_manage": can_manage_production_simulation(request.user)},
    )


@login_required
def production_simulation_run_new(request):
    require_production_simulation_manage(request.user)
    form = ProductionSimulationRunForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            data = form.cleaned_data
            data["fund"] = current_fund_or_404()
            run = create_production_simulation_run(request.user, data)
            messages.success(request, "Production simulation run created.")
            return redirect("production_simulation_run_detail", pk=run.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/production_simulation_run_form.html", {"page_title": "New Simulation Run", "form": form})


@login_required
def production_simulation_run_detail(request, pk):
    require_production_simulation_view(request.user)
    run = get_object_or_404(production_simulation_run_queryset(), pk=pk)
    return render(
        request,
        "fund/production_simulation_run_detail.html",
        {
            "page_title": run.run_reference,
            "run": run,
            "checks": run.checks.select_related("checked_by")[:300],
            "signoff_packs": run.signoff_packs.select_related("owner_user", "reviewer_user")[:50],
            "archives": run.archives.select_related("generated_by", "downloaded_by")[:25],
            "go_no_go_decisions": run.go_no_go_decisions.select_related("submitted_by", "approved_by", "rejected_by")[:25],
            "decisions": run.decisions.select_related("actor", "simulation_check", "signoff_pack", "go_no_go_decision")[:100],
            "gate": run_go_no_go_gate(run),
            "can_manage": can_manage_production_simulation(request.user),
        },
    )


def _simulation_run_action(request, pk, action):
    require_production_simulation_manage(request.user)
    run = get_object_or_404(ProductionSimulationRun, pk=pk)
    form = ProductionSimulationActionForm(request.POST or None, require_reason=action == "fail", fund=run.fund)
    labels = {
        "start": ("Start Simulation Run", "Start"),
        "run_checks": ("Run Simulation Checks", "Run checks"),
        "complete": ("Complete Simulation Run", "Complete"),
        "fail": ("Fail Simulation Run", "Fail"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            if action == "start":
                start_production_simulation_run(run, actor=request.user)
            elif action == "run_checks":
                run_production_simulation_checks(run, actor=request.user)
            elif action == "complete":
                from .production_simulation import complete_production_simulation_run

                complete_production_simulation_run(run, actor=request.user)
            elif action == "fail":
                fail_production_simulation_run(run, actor=request.user, reason=form.cleaned_data["reason"])
            messages.success(request, "Simulation run updated.")
            return redirect("production_simulation_run_detail", pk=run.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/production_simulation_action.html", {"page_title": title, "object": run, "form": form, "button_label": button})


@login_required
def production_simulation_run_start(request, pk):
    return _simulation_run_action(request, pk, "start")


@login_required
def production_simulation_run_checks_run(request, pk):
    return _simulation_run_action(request, pk, "run_checks")


@login_required
def production_simulation_run_complete(request, pk):
    return _simulation_run_action(request, pk, "complete")


@login_required
def production_simulation_run_fail(request, pk):
    return _simulation_run_action(request, pk, "fail")


@login_required
def production_simulation_check_list(request):
    require_production_simulation_view(request.user)
    checks = ProductionSimulationCheck.objects.select_related("simulation_run", "checked_by")[:500]
    return render(request, "fund/production_simulation_check_list.html", {"page_title": "Simulation Checks", "checks": checks})


@login_required
def production_simulation_check_detail(request, pk):
    require_production_simulation_view(request.user)
    check = get_object_or_404(ProductionSimulationCheck.objects.select_related("simulation_run", "checked_by"), pk=pk)
    return render(request, "fund/production_simulation_check_detail.html", {"page_title": check.title, "check": check, "decisions": check.decisions.select_related("actor")[:50]})


@login_required
def pilot_signoff_pack_list(request):
    require_production_simulation_view(request.user)
    return render(
        request,
        "fund/pilot_signoff_pack_list.html",
        {"page_title": "Pilot Sign-Off Packs", "packs": pilot_signoff_pack_queryset()[:200], "can_manage": can_manage_production_simulation(request.user)},
    )


@login_required
def pilot_signoff_pack_new(request):
    require_production_simulation_manage(request.user)
    form = PilotSignoffPackForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            data = form.cleaned_data
            data["fund"] = current_fund_or_404()
            pack = create_pilot_signoff_pack(request.user, data)
            seed_pilot_signoff_items(pack, actor=request.user)
            messages.success(request, "Pilot sign-off pack created.")
            return redirect("pilot_signoff_pack_detail", pk=pack.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/pilot_signoff_pack_form.html", {"page_title": "New Pilot Sign-Off Pack", "form": form})


@login_required
def pilot_signoff_pack_detail(request, pk):
    require_production_simulation_view(request.user)
    pack = get_object_or_404(pilot_signoff_pack_queryset(), pk=pk)
    return render(
        request,
        "fund/pilot_signoff_pack_detail.html",
        {
            "page_title": pack.title,
            "pack": pack,
            "items": pack.items.select_related("checked_by", "waived_by")[:200],
            "decisions": pack.decisions.select_related("actor", "signoff_item")[:100],
            "can_manage": can_signoff_pilot_pack(request.user, pack),
            "can_founder_manage": can_manage_production_simulation(request.user),
        },
    )


def _pilot_pack_action(request, pk, action):
    pack = get_object_or_404(PilotSignoffPack, pk=pk)
    if not can_signoff_pilot_pack(request.user, pack):
        raise PermissionDenied("You do not have permission to update this pilot sign-off pack.")
    form = ProductionSimulationActionForm(request.POST or None, require_reason=action == "reject", fund=pack.fund)
    labels = {"ready": ("Mark Pack Ready", "Mark ready"), "signoff": ("Sign Off Pack", "Sign off"), "reject": ("Reject Pack", "Reject")}
    if request.method == "POST" and form.is_valid():
        try:
            if action == "ready":
                mark_signoff_pack_ready(pack, actor=request.user)
            elif action == "signoff":
                signoff_pilot_pack(pack, actor=request.user, reason=form.cleaned_data.get("reason", ""), notes=form.cleaned_data.get("notes", ""))
            elif action == "reject":
                reject_pilot_pack(pack, actor=request.user, reason=form.cleaned_data["reason"])
            messages.success(request, "Pilot sign-off pack updated.")
            return redirect("pilot_signoff_pack_detail", pk=pack.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/production_simulation_action.html", {"page_title": title, "object": pack, "form": form, "button_label": button})


@login_required
def pilot_signoff_pack_ready(request, pk):
    return _pilot_pack_action(request, pk, "ready")


@login_required
def pilot_signoff_pack_signoff(request, pk):
    return _pilot_pack_action(request, pk, "signoff")


@login_required
def pilot_signoff_pack_reject(request, pk):
    return _pilot_pack_action(request, pk, "reject")


def _pilot_item_action(request, pk, status, page_title, button_label):
    item = get_object_or_404(PilotSignoffItem.objects.select_related("signoff_pack"), pk=pk)
    if not can_signoff_pilot_pack(request.user, item.signoff_pack):
        raise PermissionDenied("You do not have permission to update this sign-off item.")
    form = ProductionSimulationActionForm(
        request.POST or None,
        require_reason=status in {PilotSignoffItem.Status.FAILED, PilotSignoffItem.Status.WAIVED},
        fund=item.signoff_pack.fund,
    )
    if request.method == "POST" and form.is_valid():
        try:
            update_pilot_signoff_item(
                item,
                request.user,
                status,
                reason=form.cleaned_data.get("reason", ""),
                notes=form.cleaned_data.get("notes", ""),
                governance_decision=form.cleaned_data.get("governance_decision"),
            )
            messages.success(request, "Pilot sign-off item updated.")
            return redirect("pilot_signoff_pack_detail", pk=item.signoff_pack.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/production_simulation_action.html", {"page_title": page_title, "object": item, "form": form, "button_label": button_label})


@login_required
def pilot_signoff_item_pass(request, pk):
    return _pilot_item_action(request, pk, PilotSignoffItem.Status.PASSED, "Pass Sign-Off Item", "Pass")


@login_required
def pilot_signoff_item_fail(request, pk):
    return _pilot_item_action(request, pk, PilotSignoffItem.Status.FAILED, "Fail Sign-Off Item", "Fail")


@login_required
def pilot_signoff_item_waive(request, pk):
    return _pilot_item_action(request, pk, PilotSignoffItem.Status.WAIVED, "Waive Sign-Off Item", "Waive")


@login_required
def simulation_archive_generate(request, run_id):
    require_production_simulation_manage(request.user)
    run = get_object_or_404(ProductionSimulationRun, pk=run_id)
    form = ProductionSimulationActionForm(request.POST or None, fund=run.fund)
    if request.method == "POST" and form.is_valid():
        try:
            archive = generate_simulation_evidence_archive(run, actor=request.user, notes=form.cleaned_data.get("notes", ""))
            messages.success(request, "Simulation evidence archive generated.")
            return redirect("simulation_archive_detail", pk=archive.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/production_simulation_action.html", {"page_title": "Generate Evidence Archive", "object": run, "form": form, "button_label": "Generate"})


@login_required
def simulation_archive_detail(request, pk):
    require_production_simulation_view(request.user)
    archive = get_object_or_404(SimulationEvidenceArchive.objects.select_related("production_simulation_run", "generated_by", "downloaded_by"), pk=pk)
    return render(request, "fund/simulation_archive_detail.html", {"page_title": archive.archive_reference, "archive": archive, "can_download": can_download_simulation_archive(request.user, archive)})


@login_required
def simulation_archive_download(request, pk):
    require_production_simulation_view(request.user)
    archive = get_object_or_404(SimulationEvidenceArchive, pk=pk)
    file_field = protected_simulation_archive_download(archive, request.user, request=request)
    return protected_file_response(file_field, archive.filename or file_field.name.rsplit("/", 1)[-1])


@login_required
def go_no_go_list(request):
    require_production_simulation_view(request.user)
    decisions = GoNoGoDecision.objects.select_related("production_simulation_run", "submitted_by", "approved_by", "rejected_by")[:200]
    return render(request, "fund/go_no_go_list.html", {"page_title": "Go/No-Go Decisions", "decisions": decisions, "can_manage": can_manage_production_simulation(request.user)})


@login_required
def go_no_go_new(request, run_id):
    require_production_simulation_manage(request.user)
    run = get_object_or_404(ProductionSimulationRun, pk=run_id)
    form = GoNoGoDecisionForm(request.POST or None, fund=run.fund)
    if request.method == "POST" and form.is_valid():
        try:
            decision = create_go_no_go_decision(run, request.user, form.cleaned_data)
            messages.success(request, "Go/no-go decision drafted.")
            return redirect("go_no_go_detail", pk=decision.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/go_no_go_form.html", {"page_title": "New Go/No-Go Decision", "form": form, "run": run})


@login_required
def go_no_go_detail(request, pk):
    require_production_simulation_view(request.user)
    decision = get_object_or_404(GoNoGoDecision.objects.select_related("production_simulation_run", "submitted_by", "approved_by", "rejected_by", "linked_governance_decision"), pk=pk)
    return render(
        request,
        "fund/go_no_go_detail.html",
        {
            "page_title": decision.decision_reference,
            "decision": decision,
            "gate": run_go_no_go_gate(decision.production_simulation_run),
            "decisions": decision.decisions.select_related("actor")[:50],
            "can_manage": can_manage_production_simulation(request.user),
        },
    )


def _go_no_go_action(request, pk, action):
    require_production_simulation_manage(request.user)
    decision = get_object_or_404(GoNoGoDecision.objects.select_related("production_simulation_run", "fund"), pk=pk)
    form = ProductionSimulationActionForm(request.POST or None, require_reason=action == "reject", fund=decision.fund)
    labels = {
        "submit": ("Submit Go/No-Go Decision", "Submit"),
        "approve_go": ("Approve Go Decision", "Approve go"),
        "conditional": ("Approve Conditional Go", "Approve conditional go"),
        "reject": ("Reject No-Go Decision", "Reject"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            reason = form.cleaned_data.get("reason", "")
            notes = form.cleaned_data.get("notes", "")
            if action == "submit":
                submit_go_no_go_decision(decision, actor=request.user, reason=reason, notes=notes)
            elif action == "approve_go":
                approve_go_decision(decision, actor=request.user, reason=reason, notes=notes)
            elif action == "conditional":
                approve_conditional_go_decision(decision, actor=request.user, reason=reason, notes=notes)
            elif action == "reject":
                reject_go_decision(decision, actor=request.user, reason=reason)
            messages.success(request, "Go/no-go decision updated.")
            return redirect("go_no_go_detail", pk=decision.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/production_simulation_action.html", {"page_title": title, "object": decision, "form": form, "button_label": button})


@login_required
def go_no_go_submit(request, pk):
    return _go_no_go_action(request, pk, "submit")


@login_required
def go_no_go_approve_go(request, pk):
    return _go_no_go_action(request, pk, "approve_go")


@login_required
def go_no_go_approve_conditional(request, pk):
    return _go_no_go_action(request, pk, "conditional")


@login_required
def go_no_go_reject(request, pk):
    return _go_no_go_action(request, pk, "reject")


@login_required
def production_simulation_policy(request):
    require_production_simulation_view(request.user)
    fund = current_fund_or_404()
    policy = get_production_simulation_policy(fund)
    if request.method == "POST":
        require_production_simulation_policy_edit(request.user)
    form = ProductionSimulationPolicyForm(request.POST or None, instance=policy)
    if request.method == "POST" and form.is_valid():
        try:
            update_production_simulation_policy(policy, request.user, **form.cleaned_data)
            messages.success(request, "Production simulation policy updated.")
            return redirect("production_simulation_policy")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/production_simulation_policy.html", {"page_title": "Production Simulation Policy", "policy": policy, "form": form, "can_edit": can_edit_production_simulation_policy(request.user)})


@login_required
def production_simulation_reports(request):
    require_production_simulation_view(request.user)
    form = ProductionSimulationReportForm(request.GET or None)
    if form.is_valid() and request.GET.get("download"):
        return export_production_simulation_report(form.cleaned_data["report_type"], actor=request.user)
    return render(request, "fund/production_simulation_reports.html", {"page_title": "Production Simulation Reports", "form": form})


def health_check(request):
    payload = check_production_health()
    status_code = 200 if payload["database"] == "ok" else 503
    payload.pop("database_error", None)
    return JsonResponse(payload, status=status_code)


@login_required
def health_deep(request):
    require_deployment_hardening_view(request.user)
    return JsonResponse(check_production_health())


@login_required
def deployment_hardening_dashboard(request):
    require_deployment_hardening_view(request.user)
    context = deployment_hardening_status_context()
    if can_view_staging_readiness(request.user):
        context["staging_readiness_summary"] = get_staging_readiness_dashboard_summary()
    if can_view_readiness_closure(request.user):
        context["readiness_closure_summary"] = get_readiness_closure_dashboard_summary()
    if can_view_staging_activation(request.user):
        context["staging_activation_summary"] = get_staging_activation_dashboard_summary()
    return render(
        request,
        "fund/deployment_hardening_dashboard.html",
        {"page_title": "Deployment Hardening", **context, "can_manage": can_manage_deployment_hardening(request.user)},
    )


@login_required
def production_preflight_list(request):
    require_deployment_hardening_view(request.user)
    checks = ProductionPreflightCheck.objects.select_related("fund", "started_by")[:200]
    return render(
        request,
        "fund/production_preflight_list.html",
        {"page_title": "Production Preflight", "checks": checks, "can_manage": can_manage_deployment_hardening(request.user)},
    )


@login_required
def production_preflight_new(request):
    require_deployment_hardening_manage(request.user)
    form = ProductionPreflightCheckForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            check = create_production_preflight_check(
                request.user,
                environment_name=form.cleaned_data["environment_name"],
                fund=current_fund_or_404(),
                notes=form.cleaned_data.get("notes", ""),
            )
            messages.success(request, "Production preflight check created.")
            return redirect("production_preflight_detail", pk=check.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/production_preflight_form.html", {"page_title": "New Production Preflight", "form": form})


@login_required
def production_preflight_detail(request, pk):
    require_deployment_hardening_view(request.user)
    check = get_object_or_404(ProductionPreflightCheck.objects.select_related("fund", "started_by"), pk=pk)
    return render(
        request,
        "fund/production_preflight_detail.html",
        {
            "page_title": check.check_reference,
            "check": check,
            "items": check.items.all()[:300],
            "decisions": check.decisions.select_related("actor", "preflight_item")[:100],
            "can_manage": can_manage_deployment_hardening(request.user),
        },
    )


def _production_preflight_action(request, pk, action):
    require_deployment_hardening_manage(request.user)
    check = get_object_or_404(ProductionPreflightCheck, pk=pk)
    form = ProductionPreflightActionForm(request.POST or None, require_reason=action == "fail")
    labels = {
        "run": ("Run Production Preflight", "Run preflight"),
        "complete": ("Complete Production Preflight", "Complete"),
        "fail": ("Fail Production Preflight", "Fail"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            if action == "run":
                run_production_preflight_check(check, actor=request.user)
            elif action == "complete":
                complete_production_preflight_check(check, actor=request.user)
            elif action == "fail":
                fail_production_preflight_check(check, actor=request.user, reason=form.cleaned_data.get("reason") or form.cleaned_data.get("notes") or "")
            messages.success(request, "Production preflight updated.")
            return redirect("production_preflight_detail", pk=check.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/production_preflight_action.html", {"page_title": title, "object": check, "form": form, "button_label": button})


@login_required
def production_preflight_run(request, pk):
    return _production_preflight_action(request, pk, "run")


@login_required
def production_preflight_complete(request, pk):
    return _production_preflight_action(request, pk, "complete")


@login_required
def production_preflight_fail(request, pk):
    return _production_preflight_action(request, pk, "fail")


@login_required
def deployment_hardening_settings(request):
    require_deployment_hardening_view(request.user)
    return render(
        request,
        "fund/deployment_hardening_settings.html",
        {
            "page_title": "Deployment Hardening Settings",
            "settings_text": production_settings_check(output_format="text"),
            "can_manage": can_manage_deployment_hardening(request.user),
        },
    )


@login_required
def deployment_hardening_reports(request):
    require_deployment_hardening_view(request.user)
    form = ProductionPreflightReportForm(request.GET or None)
    if form.is_valid() and request.GET.get("download"):
        return export_production_preflight_report(form.cleaned_data["report_type"], actor=request.user)
    return render(request, "fund/deployment_hardening_reports.html", {"page_title": "Deployment Hardening Reports", "form": form})


@login_required
def deployment_hardening_runbook(request):
    require_deployment_hardening_view(request.user)
    return render(request, "fund/deployment_hardening_runbook.html", {"page_title": "Deployment Hardening Runbook"})


def staging_profile_queryset():
    return StagingEnvironmentProfile.objects.select_related("created_by")


def staging_dry_run_queryset():
    return StagingDeploymentDryRun.objects.select_related("staging_profile", "started_by", "evidence_archive").prefetch_related("steps")


@login_required
def staging_deployment_dashboard(request):
    require_staging_deployment_view(request.user)
    context = staging_deployment_status_context()
    if can_view_staging_readiness(request.user):
        context["staging_readiness_summary"] = get_staging_readiness_dashboard_summary()
    if can_view_readiness_closure(request.user):
        context["readiness_closure_summary"] = get_readiness_closure_dashboard_summary()
    if can_view_staging_activation(request.user):
        context["staging_activation_summary"] = get_staging_activation_dashboard_summary()
    return render(
        request,
        "fund/staging_deployment_dashboard.html",
        {"page_title": "Staging Deployment", **context, "can_manage": can_manage_staging_deployment(request.user)},
    )


@login_required
def staging_profile_list(request):
    require_staging_deployment_view(request.user)
    return render(
        request,
        "fund/staging_profile_list.html",
        {"page_title": "Staging Profiles", "profiles": staging_profile_queryset()[:200], "can_manage": can_manage_staging_deployment(request.user)},
    )


@login_required
def staging_profile_new(request):
    require_staging_deployment_manage(request.user)
    form = StagingEnvironmentProfileForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            profile = create_staging_environment_profile(request.user, form.cleaned_data)
            messages.success(request, "Staging environment profile created.")
            return redirect("staging_profile_detail", pk=profile.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/staging_profile_form.html", {"page_title": "New Staging Profile", "form": form})


@login_required
def staging_profile_detail(request, pk):
    require_staging_deployment_view(request.user)
    profile = get_object_or_404(staging_profile_queryset(), pk=pk)
    form = StagingEnvironmentProfileForm(request.POST or None, instance=profile)
    can_manage = can_manage_staging_deployment(request.user)
    if request.method == "POST":
        require_staging_deployment_manage(request.user)
        if form.is_valid():
            try:
                update_staging_environment_profile(profile, request.user, form.cleaned_data)
                messages.success(request, "Staging profile updated.")
                return redirect("staging_profile_detail", pk=profile.pk)
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/staging_profile_detail.html",
        {
            "page_title": profile.name,
            "profile": profile,
            "form": form,
            "dry_runs": profile.dry_runs.select_related("evidence_archive")[:50],
            "decisions": profile.decisions.select_related("actor", "dry_run", "artifact")[:50],
            "can_manage": can_manage,
        },
    )


@login_required
def staging_dry_run_list(request):
    require_staging_deployment_view(request.user)
    return render(
        request,
        "fund/staging_dry_run_list.html",
        {"page_title": "Staging Dry Runs", "dry_runs": staging_dry_run_queryset()[:200], "can_manage": can_manage_staging_deployment(request.user)},
    )


@login_required
def staging_dry_run_new(request):
    require_staging_deployment_manage(request.user)
    form = StagingDeploymentDryRunForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            dry_run = create_staging_deployment_dry_run(request.user, form.cleaned_data["staging_profile"], form.cleaned_data)
            messages.success(request, "Staging dry run created.")
            return redirect("staging_dry_run_detail", pk=dry_run.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/staging_dry_run_form.html", {"page_title": "New Staging Dry Run", "form": form})


@login_required
def staging_dry_run_detail(request, pk):
    require_staging_deployment_view(request.user)
    dry_run = get_object_or_404(staging_dry_run_queryset(), pk=pk)
    return render(
        request,
        "fund/staging_dry_run_detail.html",
        {
            "page_title": dry_run.dry_run_reference,
            "dry_run": dry_run,
            "steps": dry_run.steps.all()[:200],
            "artifacts": dry_run.artifacts.all()[:50],
            "decisions": dry_run.decisions.select_related("actor", "step", "artifact")[:100],
            "can_manage": can_manage_staging_deployment(request.user),
        },
    )


def _staging_dry_run_action(request, pk, action):
    require_staging_deployment_manage(request.user)
    dry_run = get_object_or_404(StagingDeploymentDryRun, pk=pk)
    form = StagingDeploymentActionForm(request.POST or None, require_reason=action in {"cancel", "fail"})
    labels = {
        "run": ("Run Staging Dry Run", "Run checks"),
        "cancel": ("Cancel Staging Dry Run", "Cancel"),
        "fail": ("Fail Staging Dry Run", "Fail"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            if action == "run":
                run_staging_deployment_dry_run(dry_run, actor=request.user)
            elif action == "cancel":
                cancel_staging_deployment_dry_run(dry_run, request.user, reason=form.cleaned_data.get("reason") or form.cleaned_data.get("notes") or "")
            elif action == "fail":
                fail_staging_deployment_dry_run(dry_run, request.user, reason=form.cleaned_data.get("reason") or form.cleaned_data.get("notes") or "")
            messages.success(request, "Staging dry run updated.")
            return redirect("staging_dry_run_detail", pk=dry_run.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/staging_deployment_action.html", {"page_title": title, "object": dry_run, "form": form, "button_label": button})


@login_required
def staging_dry_run_run(request, pk):
    return _staging_dry_run_action(request, pk, "run")


@login_required
def staging_dry_run_cancel(request, pk):
    return _staging_dry_run_action(request, pk, "cancel")


@login_required
def staging_dry_run_steps(request, pk):
    require_staging_deployment_view(request.user)
    dry_run = get_object_or_404(staging_dry_run_queryset(), pk=pk)
    return render(
        request,
        "fund/staging_step_list.html",
        {"page_title": f"{dry_run.dry_run_reference} Steps", "dry_run": dry_run, "steps": dry_run.steps.all(), "can_manage": can_manage_staging_deployment(request.user)},
    )


@login_required
def staging_step_detail(request, pk):
    require_staging_deployment_view(request.user)
    step = get_object_or_404(StagingDeploymentStep.objects.select_related("dry_run", "checked_by"), pk=pk)
    return render(request, "fund/staging_step_detail.html", {"page_title": step.title, "step": step, "decisions": step.decisions.select_related("actor")[:50]})


@login_required
def staging_artifact_generate(request, pk):
    require_staging_deployment_manage(request.user)
    dry_run = get_object_or_404(StagingDeploymentDryRun, pk=pk)
    form = StagingDeploymentActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            artifact = generate_staging_evidence_archive(dry_run, actor=request.user)
            messages.success(request, "Staging evidence archive generated.")
            return redirect("staging_artifact_detail", pk=artifact.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/staging_deployment_action.html", {"page_title": "Generate Staging Evidence Archive", "object": dry_run, "form": form, "button_label": "Generate"})


@login_required
def staging_artifact_detail(request, pk):
    require_staging_deployment_view(request.user)
    artifact = get_object_or_404(StagingReleaseArtifact.objects.select_related("dry_run", "generated_by", "downloaded_by"), pk=pk)
    return render(request, "fund/staging_artifact_detail.html", {"page_title": artifact.artifact_reference, "artifact": artifact, "decisions": artifact.decisions.select_related("actor")[:50]})


@login_required
def staging_artifact_download(request, pk):
    require_staging_deployment_view(request.user)
    artifact = get_object_or_404(StagingReleaseArtifact, pk=pk)
    file_obj = protected_staging_artifact_download(artifact, request.user, request=request)
    path = file_obj.path
    filename = artifact.filename or path.split("/")[-1]
    return FileResponse(open(path, "rb"), as_attachment=True, filename=filename)


@login_required
def staging_reports(request):
    require_staging_deployment_view(request.user)
    form = StagingDeploymentReportForm(request.GET or None)
    if form.is_valid() and request.GET.get("download"):
        return export_staging_deployment_report(request.user, filters=form.cleaned_data)
    return render(request, "fund/staging_reports.html", {"page_title": "Staging Reports", "form": form})


@login_required
def staging_runbook(request):
    require_staging_deployment_view(request.user)
    git_status = validate_git_source_handoff()
    return render(request, "fund/staging_runbook.html", {"page_title": "Staging Runbook", "git_status": git_status})


def staging_readiness_blocker_queryset():
    return StagingReadinessBlocker.objects.select_related(
        "created_by",
        "accepted_by",
        "resolved_by",
        "linked_staging_dry_run",
        "linked_production_preflight",
        "linked_production_simulation_run",
    )


def staging_readiness_pack_queryset():
    return StagingReadinessPack.objects.select_related(
        "latest_source_snapshot",
        "latest_staging_dry_run",
        "latest_production_preflight",
        "latest_production_simulation_run",
        "latest_integrity_run",
        "latest_remediation_signoff",
        "generated_by",
        "approved_by",
        "rejected_by",
    )


@login_required
def staging_readiness_dashboard(request):
    require_staging_readiness_view(request.user)
    context = staging_readiness_status_context()
    if can_view_readiness_closure(request.user):
        context["readiness_closure_summary"] = get_readiness_closure_dashboard_summary()
    if can_view_staging_activation(request.user):
        context["staging_activation_summary"] = get_staging_activation_dashboard_summary()
    return render(
        request,
        "fund/staging_readiness_dashboard.html",
        {"page_title": "Staging Readiness", **context, "can_manage": can_manage_staging_readiness(request.user)},
    )


@login_required
def staging_readiness_blocker_list(request):
    require_staging_readiness_view(request.user)
    blockers = staging_readiness_blocker_queryset()[:300]
    return render(
        request,
        "fund/staging_readiness_blocker_list.html",
        {"page_title": "Readiness Blockers", "blockers": blockers, "can_manage": can_manage_staging_readiness(request.user)},
    )


@login_required
def staging_readiness_blocker_detail(request, pk):
    require_staging_readiness_view(request.user)
    blocker = get_object_or_404(staging_readiness_blocker_queryset(), pk=pk)
    return render(
        request,
        "fund/staging_readiness_blocker_detail.html",
        {
            "page_title": blocker.blocker_reference,
            "blocker": blocker,
            "decisions": blocker.decisions.select_related("actor")[:100],
            "can_manage": can_manage_staging_readiness(request.user),
        },
    )


def _staging_readiness_blocker_action(request, pk, action):
    require_staging_readiness_manage(request.user)
    blocker = get_object_or_404(StagingReadinessBlocker, pk=pk)
    form = StagingReadinessBlockerActionForm(request.POST or None, action=action)
    labels = {
        "resolve": ("Resolve Readiness Blocker", "Resolve"),
        "accept-risk": ("Accept Readiness Risk", "Accept risk"),
        "defer": ("Defer Readiness Blocker", "Defer"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            if action == "resolve":
                resolve_readiness_blocker(
                    blocker,
                    request.user,
                    form.cleaned_data["remediation_result"],
                    evidence_reference=form.cleaned_data.get("evidence_reference", ""),
                    notes=form.cleaned_data.get("notes", ""),
                )
            elif action == "accept-risk":
                accept_readiness_blocker_risk(
                    blocker,
                    request.user,
                    form.cleaned_data["reason"],
                    expires_at=form.cleaned_data.get("expires_at"),
                    evidence_reference=form.cleaned_data.get("evidence_reference", ""),
                    notes=form.cleaned_data.get("notes", ""),
                )
            elif action == "defer":
                defer_readiness_blocker(
                    blocker,
                    request.user,
                    form.cleaned_data["reason"],
                    expires_at=form.cleaned_data.get("expires_at"),
                    notes=form.cleaned_data.get("notes", ""),
                )
            messages.success(request, "Readiness blocker updated.")
            return redirect("staging_readiness_blocker_detail", pk=blocker.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/staging_readiness_action.html", {"page_title": title, "object": blocker, "form": form, "button_label": button})


@login_required
def staging_readiness_blocker_resolve(request, pk):
    return _staging_readiness_blocker_action(request, pk, "resolve")


@login_required
def staging_readiness_blocker_accept_risk(request, pk):
    return _staging_readiness_blocker_action(request, pk, "accept-risk")


@login_required
def staging_readiness_blocker_defer(request, pk):
    return _staging_readiness_blocker_action(request, pk, "defer")


@login_required
def staging_readiness_source_handoff(request):
    require_staging_readiness_view(request.user)
    snapshots = SourceHandoffSnapshot.objects.select_related("created_by")[:100]
    latest = SourceHandoffSnapshot.objects.first()
    git_status = validate_git_source_handoff()
    large_form = LargeStaticAssetDecisionForm(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        require_staging_readiness_manage(request.user)
        if large_form.is_valid():
            try:
                blocker = check_large_static_asset_decision(
                    actor=request.user,
                    decision=large_form.cleaned_data["decision"],
                    reason=large_form.cleaned_data.get("reason", ""),
                    notes=large_form.cleaned_data.get("notes", ""),
                )
                messages.success(request, "Large static asset decision recorded.")
                return redirect("staging_readiness_blocker_detail", pk=blocker.pk)
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/staging_readiness_source_handoff.html",
        {
            "page_title": "Source Handoff",
            "snapshots": snapshots,
            "latest": latest,
            "git_status": git_status,
            "large_form": large_form,
            "can_manage": can_manage_staging_readiness(request.user),
        },
    )


@login_required
def staging_readiness_source_handoff_new(request):
    require_staging_readiness_manage(request.user)
    form = SourceHandoffSnapshotForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            snapshot = create_source_handoff_snapshot(request.user, notes=form.cleaned_data.get("notes", ""))
            messages.success(request, "Source handoff snapshot created.")
            return redirect("staging_readiness_source_handoff")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/staging_readiness_action.html", {"page_title": "Create Source Handoff Snapshot", "object": None, "form": form, "button_label": "Create snapshot"})


@login_required
def staging_readiness_pack_list(request):
    require_staging_readiness_view(request.user)
    packs = staging_readiness_pack_queryset()[:200]
    return render(
        request,
        "fund/staging_readiness_pack_list.html",
        {"page_title": "Readiness Packs", "packs": packs, "can_manage": can_manage_staging_readiness(request.user)},
    )


@login_required
def staging_readiness_pack_new(request):
    require_staging_readiness_manage(request.user)
    form = StagingReadinessPackForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            pack = create_staging_readiness_pack(request.user, title=form.cleaned_data["title"], notes=form.cleaned_data.get("notes", ""))
            messages.success(request, "Staging readiness pack created.")
            return redirect("staging_readiness_pack_detail", pk=pack.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/staging_readiness_pack_form.html", {"page_title": "New Readiness Pack", "form": form})


@login_required
def staging_readiness_pack_detail(request, pk):
    require_staging_readiness_view(request.user)
    pack = get_object_or_404(staging_readiness_pack_queryset(), pk=pk)
    return render(
        request,
        "fund/staging_readiness_pack_detail.html",
        {
            "page_title": pack.pack_reference,
            "pack": pack,
            "decisions": pack.decisions.select_related("actor", "blocker", "source_snapshot")[:100],
            "gate": run_staging_readiness_gate(),
            "can_manage": can_manage_staging_readiness(request.user),
        },
    )


def _staging_readiness_pack_action(request, pk, action):
    require_staging_readiness_manage(request.user)
    pack = get_object_or_404(StagingReadinessPack, pk=pk)
    form = StagingReadinessPackActionForm(request.POST or None, require_reason=action == "reject")
    labels = {
        "generate": ("Generate Readiness Pack", "Generate"),
        "generate_archive": ("Generate Readiness Archive", "Generate archive"),
        "approve": ("Approve Readiness Pack", "Approve"),
        "reject": ("Reject Readiness Pack", "Reject"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            if action == "generate":
                generate_staging_readiness_pack(pack, actor=request.user, generate_archive=False)
            elif action == "generate_archive":
                generate_staging_readiness_pack(pack, actor=request.user, generate_archive=True)
            elif action == "approve":
                approve_staging_readiness_pack(pack, request.user, reason=form.cleaned_data.get("reason", ""), notes=form.cleaned_data.get("notes", ""))
            elif action == "reject":
                reject_staging_readiness_pack(pack, request.user, reason=form.cleaned_data["reason"], notes=form.cleaned_data.get("notes", ""))
            messages.success(request, "Readiness pack updated.")
            return redirect("staging_readiness_pack_detail", pk=pack.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/staging_readiness_action.html", {"page_title": title, "object": pack, "form": form, "button_label": button})


@login_required
def staging_readiness_pack_generate(request, pk):
    return _staging_readiness_pack_action(request, pk, "generate")


@login_required
def staging_readiness_pack_archive_generate(request, pk):
    return _staging_readiness_pack_action(request, pk, "generate_archive")


@login_required
def staging_readiness_pack_approve(request, pk):
    return _staging_readiness_pack_action(request, pk, "approve")


@login_required
def staging_readiness_pack_reject(request, pk):
    return _staging_readiness_pack_action(request, pk, "reject")


@login_required
def staging_readiness_pack_archive_download(request, pk):
    require_staging_readiness_view(request.user)
    pack = get_object_or_404(StagingReadinessPack, pk=pk)
    file_field = protected_staging_readiness_archive_download(pack, request.user, request=request)
    return protected_file_response(file_field, pack.evidence_archive_filename or file_field.name.rsplit("/", 1)[-1])


@login_required
def staging_readiness_reports(request):
    require_staging_readiness_view(request.user)
    form = StagingReadinessReportForm(request.GET or None)
    if form.is_valid() and request.GET.get("download"):
        return export_staging_readiness_report(form.cleaned_data["report_type"], actor=request.user)
    return render(request, "fund/staging_readiness_reports.html", {"page_title": "Staging Readiness Reports", "form": form})


@login_required
def staging_readiness_runbook(request):
    require_staging_readiness_view(request.user)
    summary = get_staging_readiness_dashboard_summary()
    return render(
        request,
        "fund/staging_readiness_runbook.html",
        {"page_title": "Staging Readiness Runbook", "summary": summary, "can_manage": can_manage_staging_readiness(request.user)},
    )


@login_required
def staging_readiness_scan(request):
    require_staging_readiness_manage(request.user)
    if request.method == "POST":
        try:
            scan_staging_readiness_blockers(actor=request.user)
            messages.success(request, "Staging readiness scan completed.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("staging_readiness_dashboard")


def readiness_closure_plan_queryset():
    return ReadinessBlockerClosurePlan.objects.select_related("latest_readiness_pack", "created_by", "reviewed_by", "approved_by", "rejected_by").prefetch_related("items")


def readiness_closure_item_queryset():
    return ReadinessBlockerClosureItem.objects.select_related("closure_plan", "blocker", "completed_by")


def readiness_go_no_go_queryset():
    return ReadinessGoNoGoApproval.objects.select_related(
        "closure_plan",
        "readiness_pack",
        "latest_source_snapshot",
        "latest_production_preflight",
        "latest_production_simulation_run",
        "latest_staging_dry_run",
        "submitted_by",
        "approved_by",
        "rejected_by",
        "created_by",
    )


@login_required
def readiness_closure_dashboard(request):
    require_readiness_closure_view(request.user)
    context = readiness_closure_status_context()
    if can_view_staging_activation(request.user):
        context["staging_activation_summary"] = get_staging_activation_dashboard_summary()
    return render(request, "fund/readiness_closure_dashboard.html", {"page_title": "Readiness Closure", **context, "can_manage": can_manage_readiness_closure(request.user)})


@login_required
def readiness_closure_plan_list(request):
    require_readiness_closure_view(request.user)
    return render(request, "fund/readiness_closure_plan_list.html", {"page_title": "Closure Plans", "plans": readiness_closure_plan_queryset()[:200], "can_manage": can_manage_readiness_closure(request.user)})


@login_required
def readiness_closure_plan_new(request):
    require_readiness_closure_manage(request.user)
    form = ReadinessBlockerClosurePlanForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            plan = create_blocker_closure_plan(request.user, title=form.cleaned_data["title"])
            plan.target_gate = form.cleaned_data["target_gate"]
            plan.notes = form.cleaned_data.get("notes", "")
            plan.save(update_fields=["target_gate", "notes", "updated_at"])
            messages.success(request, "Readiness closure plan created.")
            return redirect("readiness_closure_plan_detail", pk=plan.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/readiness_closure_plan_form.html", {"page_title": "New Closure Plan", "form": form})


@login_required
def readiness_closure_plan_detail(request, pk):
    require_readiness_closure_view(request.user)
    plan = get_object_or_404(readiness_closure_plan_queryset(), pk=pk)
    return render(
        request,
        "fund/readiness_closure_plan_detail.html",
        {
            "page_title": plan.plan_reference,
            "plan": plan,
            "items": plan.items.select_related("blocker", "completed_by")[:300],
            "decisions": plan.decisions.select_related("actor", "closure_item", "blocker", "go_no_go_approval")[:120],
            "can_manage": can_manage_readiness_closure(request.user),
        },
    )


@login_required
def readiness_closure_plan_seed_items(request, pk):
    require_readiness_closure_manage(request.user)
    plan = get_object_or_404(ReadinessBlockerClosurePlan, pk=pk)
    if request.method == "POST":
        try:
            seed_blocker_closure_items(plan, actor=request.user)
            messages.success(request, "Closure items seeded from current critical/high blockers.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("readiness_closure_plan_detail", pk=plan.pk)


def _readiness_closure_plan_action(request, pk, action):
    require_readiness_closure_manage(request.user)
    plan = get_object_or_404(ReadinessBlockerClosurePlan, pk=pk)
    form = ReadinessClosurePlanActionForm(request.POST or None, require_reason=action == "reject")
    labels = {
        "review": ("Mark Closure Plan Ready For Review", "Mark ready"),
        "approve": ("Approve Closure Plan", "Approve"),
        "reject": ("Reject Closure Plan", "Reject"),
        "generate_archive": ("Generate Closure Evidence Archive", "Generate archive"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            if action == "review":
                review_blocker_closure_plan(plan, request.user)
            elif action == "approve":
                approve_blocker_closure_plan(plan, request.user, reason=form.cleaned_data.get("reason", ""))
            elif action == "reject":
                reject_blocker_closure_plan(plan, request.user, reason=form.cleaned_data["reason"])
            elif action == "generate_archive":
                generate_blocker_closure_evidence_archive(plan, actor=request.user)
            messages.success(request, "Closure plan updated.")
            return redirect("readiness_closure_plan_detail", pk=plan.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/readiness_closure_action.html", {"page_title": title, "object": plan, "form": form, "button_label": button})


@login_required
def readiness_closure_plan_review(request, pk):
    return _readiness_closure_plan_action(request, pk, "review")


@login_required
def readiness_closure_plan_approve(request, pk):
    return _readiness_closure_plan_action(request, pk, "approve")


@login_required
def readiness_closure_plan_reject(request, pk):
    return _readiness_closure_plan_action(request, pk, "reject")


@login_required
def readiness_closure_plan_archive_generate(request, pk):
    return _readiness_closure_plan_action(request, pk, "generate_archive")


@login_required
def readiness_closure_plan_archive_download(request, pk):
    require_readiness_closure_view(request.user)
    plan = get_object_or_404(ReadinessBlockerClosurePlan, pk=pk)
    file_field = protected_blocker_closure_archive_download(plan, request.user, request=request)
    return protected_file_response(file_field, plan.evidence_archive_filename or file_field.name.rsplit("/", 1)[-1])


@login_required
def readiness_closure_item_detail(request, pk):
    require_readiness_closure_view(request.user)
    item = get_object_or_404(readiness_closure_item_queryset(), pk=pk)
    return render(
        request,
        "fund/readiness_closure_item_detail.html",
        {
            "page_title": item.item_reference,
            "item": item,
            "classification": classify_readiness_blocker(item.blocker),
            "decisions": item.decisions.select_related("actor", "blocker")[:100],
            "can_manage": can_manage_readiness_closure(request.user),
        },
    )


def _readiness_closure_item_action(request, pk, action):
    require_readiness_closure_manage(request.user)
    item = get_object_or_404(readiness_closure_item_queryset(), pk=pk)
    form = ReadinessClosureItemActionForm(
        request.POST or None,
        action=action,
        initial={
            "proposed_action": item.proposed_action,
            "action_result": item.action_result,
            "evidence_reference": item.evidence_reference,
            "accepted_risk_reason": item.accepted_risk_reason,
            "accepted_risk_expires_at": item.accepted_risk_expires_at,
            "deferred_to_milestone": item.deferred_to_milestone,
            "not_applicable_reason": item.not_applicable_reason,
            "notes": item.notes,
        },
    )
    labels = {
        "resolve": ("Resolve Blocker", "Resolve"),
        "accept-risk": ("Accept Readiness Risk", "Accept risk"),
        "defer": ("Defer Blocker", "Defer"),
        "not-applicable": ("Mark Not Applicable", "Mark not applicable"),
    }
    modes = {
        "resolve": ReadinessBlockerClosureItem.HandlingMode.RESOLVE,
        "accept-risk": ReadinessBlockerClosureItem.HandlingMode.ACCEPT_RISK,
        "defer": ReadinessBlockerClosureItem.HandlingMode.DEFER,
        "not-applicable": ReadinessBlockerClosureItem.HandlingMode.MARK_NOT_APPLICABLE,
    }
    if request.method == "POST" and form.is_valid():
        try:
            data = form.cleaned_data
            data["handling_mode"] = modes[action]
            item = update_blocker_closure_item(item, request.user, data)
            execute_blocker_resolution(item, request.user)
            messages.success(request, "Closure item completed.")
            return redirect("readiness_closure_item_detail", pk=item.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/readiness_closure_action.html", {"page_title": title, "object": item, "form": form, "button_label": button})


@login_required
def readiness_closure_item_resolve(request, pk):
    return _readiness_closure_item_action(request, pk, "resolve")


@login_required
def readiness_closure_item_accept_risk(request, pk):
    return _readiness_closure_item_action(request, pk, "accept-risk")


@login_required
def readiness_closure_item_defer(request, pk):
    return _readiness_closure_item_action(request, pk, "defer")


@login_required
def readiness_closure_item_not_applicable(request, pk):
    return _readiness_closure_item_action(request, pk, "not-applicable")


@login_required
def readiness_go_no_go_list(request):
    require_readiness_closure_view(request.user)
    approvals = readiness_go_no_go_queryset()[:200]
    return render(request, "fund/readiness_go_no_go_list.html", {"page_title": "Readiness Go/No-Go", "approvals": approvals, "can_manage": can_manage_readiness_closure(request.user)})


@login_required
def readiness_go_no_go_new(request):
    require_readiness_closure_manage(request.user)
    form = ReadinessGoNoGoApprovalForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            approval = create_readiness_go_no_go_approval(request.user, data=form.cleaned_data)
            messages.success(request, "Readiness go/no-go approval created.")
            return redirect("readiness_go_no_go_detail", pk=approval.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/readiness_go_no_go_form.html", {"page_title": "New Readiness Go/No-Go", "form": form})


@login_required
def readiness_go_no_go_detail(request, pk):
    require_readiness_closure_view(request.user)
    approval = get_object_or_404(readiness_go_no_go_queryset(), pk=pk)
    return render(
        request,
        "fund/readiness_go_no_go_detail.html",
        {
            "page_title": approval.approval_reference,
            "approval": approval,
            "decisions": approval.decisions.select_related("actor", "closure_plan", "blocker")[:100],
            "can_manage": can_manage_readiness_closure(request.user),
        },
    )


def _readiness_go_no_go_action(request, pk, action):
    require_readiness_closure_manage(request.user)
    approval = get_object_or_404(ReadinessGoNoGoApproval, pk=pk)
    form = ReadinessGoNoGoActionForm(request.POST or None, action=action, initial={"conditions": approval.conditions})
    labels = {
        "submit": ("Submit Readiness Go/No-Go", "Submit"),
        "approve": ("Approve Readiness Go", "Approve"),
        "approve-conditional": ("Approve Readiness With Conditions", "Approve with conditions"),
        "reject": ("Reject Readiness Go/No-Go", "Reject"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            if action == "submit":
                submit_readiness_go_no_go_approval(approval, request.user)
            elif action == "approve":
                approve_readiness_go_no_go(approval, request.user, reason=form.cleaned_data.get("reason", ""))
            elif action == "approve-conditional":
                approve_readiness_go_no_go_with_conditions(approval, request.user, conditions=form.cleaned_data["conditions"])
            elif action == "reject":
                reject_readiness_go_no_go(approval, request.user, reason=form.cleaned_data["reason"])
            messages.success(request, "Readiness go/no-go updated.")
            return redirect("readiness_go_no_go_detail", pk=approval.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/readiness_closure_action.html", {"page_title": title, "object": approval, "form": form, "button_label": button})


@login_required
def readiness_go_no_go_submit(request, pk):
    return _readiness_go_no_go_action(request, pk, "submit")


@login_required
def readiness_go_no_go_approve(request, pk):
    return _readiness_go_no_go_action(request, pk, "approve")


@login_required
def readiness_go_no_go_approve_conditional(request, pk):
    return _readiness_go_no_go_action(request, pk, "approve-conditional")


@login_required
def readiness_go_no_go_reject(request, pk):
    return _readiness_go_no_go_action(request, pk, "reject")


@login_required
def readiness_closure_reports(request):
    require_readiness_closure_view(request.user)
    form = ReadinessClosureReportForm(request.GET or None)
    if form.is_valid() and request.GET.get("download"):
        return export_readiness_closure_report(request.user, filters=form.cleaned_data)
    return render(request, "fund/readiness_closure_reports.html", {"page_title": "Readiness Closure Reports", "form": form})


@login_required
def readiness_closure_runbook(request):
    require_readiness_closure_view(request.user)
    return render(request, "fund/readiness_closure_runbook.html", {"page_title": "Readiness Closure Runbook", "summary": get_readiness_closure_dashboard_summary(), "can_manage": can_manage_readiness_closure(request.user)})


@login_required
def readiness_closure_rerun_gate(request):
    require_readiness_closure_manage(request.user)
    if request.method == "POST":
        try:
            rerun_readiness_gate_after_closure(request.user)
            regenerate_readiness_pack_after_closure(request.user)
            messages.success(request, "Readiness gate rerun and pack regenerated.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("readiness_closure_dashboard")


@login_required
def staging_activation_dashboard(request):
    require_staging_activation_view(request.user)
    context = staging_activation_status_context()
    return render(
        request,
        "fund/staging_activation_dashboard.html",
        {"page_title": "Staging Activation", **context, "can_manage": can_manage_staging_activation(request.user)},
    )


@login_required
def staging_server_profile_list(request):
    require_staging_activation_view(request.user)
    return render(
        request,
        "fund/staging_server_profile_list.html",
        {
            "page_title": "Staging Server Profiles",
            "profiles": StagingServerProfile.objects.select_related("created_by")[:200],
            "can_manage": can_manage_staging_activation(request.user),
        },
    )


@login_required
def staging_server_profile_new(request):
    require_staging_activation_manage(request.user)
    form = StagingServerProfileForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            profile = create_staging_server_profile(request.user, form.cleaned_data)
            messages.success(request, "Staging server profile created.")
            return redirect("staging_server_profile_detail", pk=profile.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/staging_server_profile_form.html", {"page_title": "New Staging Server Profile", "form": form})


@login_required
def staging_server_profile_detail(request, pk):
    require_staging_activation_view(request.user)
    profile = get_object_or_404(StagingServerProfile.objects.select_related("created_by"), pk=pk)
    can_manage = can_manage_staging_activation(request.user)
    form = StagingServerProfileForm(request.POST or None, instance=profile)
    if request.method == "POST":
        require_staging_activation_manage(request.user)
        if form.is_valid():
            try:
                update_staging_server_profile(profile, request.user, form.cleaned_data)
                messages.success(request, "Staging server profile updated.")
                return redirect("staging_server_profile_detail", pk=profile.pk)
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/staging_server_profile_detail.html",
        {
            "page_title": profile.name,
            "profile": profile,
            "form": form,
            "rehearsals": profile.rehearsals.select_related("started_by")[:50],
            "remote_checks": profile.remote_checks.select_related("created_by")[:20],
            "decisions": profile.activation_decisions.select_related("actor", "rehearsal", "step", "approval")[:80],
            "can_manage": can_manage,
        },
    )


@login_required
def staging_rehearsal_list(request):
    require_staging_activation_view(request.user)
    return render(
        request,
        "fund/staging_rehearsal_list.html",
        {
            "page_title": "Staging Activation Rehearsals",
            "rehearsals": StagingDeploymentRehearsal.objects.select_related("staging_server_profile", "started_by")[:200],
            "can_manage": can_manage_staging_activation(request.user),
        },
    )


@login_required
def staging_rehearsal_new(request):
    require_staging_activation_manage(request.user)
    form = StagingDeploymentRehearsalForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            rehearsal = create_staging_deployment_rehearsal(request.user, form.cleaned_data["staging_server_profile"], form.cleaned_data)
            seed_staging_rehearsal_steps(rehearsal, actor=request.user)
            messages.success(request, "Staging activation rehearsal created.")
            return redirect("staging_rehearsal_detail", pk=rehearsal.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/staging_rehearsal_form.html", {"page_title": "New Staging Activation Rehearsal", "form": form})


@login_required
def staging_rehearsal_detail(request, pk):
    require_staging_activation_view(request.user)
    rehearsal = get_object_or_404(StagingDeploymentRehearsal.objects.select_related("staging_server_profile", "started_by"), pk=pk)
    return render(
        request,
        "fund/staging_rehearsal_detail.html",
        {
            "page_title": rehearsal.rehearsal_reference,
            "rehearsal": rehearsal,
            "steps": rehearsal.steps.select_related("checked_by")[:300],
            "remote_checks": rehearsal.remote_checks.select_related("created_by")[:30],
            "smoke_tests": rehearsal.smoke_tests.select_related("created_by")[:30],
            "backup_drills": rehearsal.backup_drills.select_related("created_by")[:30],
            "approvals": rehearsal.approvals.select_related("created_by", "submitted_by", "approved_by", "rejected_by")[:30],
            "decisions": rehearsal.activation_decisions.select_related("actor", "step", "approval")[:120],
            "can_manage": can_manage_staging_activation(request.user),
        },
    )


def _staging_rehearsal_action(request, pk, action):
    require_staging_activation_manage(request.user)
    rehearsal = get_object_or_404(StagingDeploymentRehearsal, pk=pk)
    form = StagingActivationActionForm(request.POST or None, action=action)
    labels = {
        "run": ("Run Staging Activation Rehearsal", "Run rehearsal"),
        "archive": ("Generate Staging Activation Evidence Archive", "Generate archive"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            if action == "run":
                run_staging_deployment_rehearsal(rehearsal, actor=request.user)
            elif action == "archive":
                generate_staging_deployment_evidence_archive(rehearsal, actor=request.user)
            messages.success(request, "Staging activation rehearsal updated.")
            return redirect("staging_rehearsal_detail", pk=rehearsal.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/staging_activation_action.html", {"page_title": title, "object": rehearsal, "form": form, "button_label": button})


@login_required
def staging_rehearsal_run(request, pk):
    return _staging_rehearsal_action(request, pk, "run")


@login_required
def staging_rehearsal_archive_generate(request, pk):
    return _staging_rehearsal_action(request, pk, "archive")


@login_required
def staging_rehearsal_archive_download(request, pk):
    require_staging_activation_view(request.user)
    rehearsal = get_object_or_404(StagingDeploymentRehearsal, pk=pk)
    archive_file = protected_staging_deployment_archive_download(rehearsal, request.user)
    return FileResponse(archive_file.open("rb"), as_attachment=True, filename=rehearsal.evidence_archive_filename or archive_file.name.split("/")[-1])


@login_required
def staging_rehearsal_steps(request, pk):
    require_staging_activation_view(request.user)
    rehearsal = get_object_or_404(StagingDeploymentRehearsal.objects.select_related("staging_server_profile"), pk=pk)
    return render(
        request,
        "fund/staging_rehearsal_steps.html",
        {"page_title": f"{rehearsal.rehearsal_reference} Steps", "rehearsal": rehearsal, "steps": rehearsal.steps.all(), "can_manage": can_manage_staging_activation(request.user)},
    )


@login_required
def staging_rehearsal_step_detail(request, pk):
    require_staging_activation_view(request.user)
    step = get_object_or_404(StagingDeploymentRehearsalStep.objects.select_related("rehearsal", "checked_by"), pk=pk)
    return render(
        request,
        "fund/staging_rehearsal_step_detail.html",
        {"page_title": step.title, "step": step, "decisions": step.activation_decisions.select_related("actor")[:80], "can_manage": can_manage_staging_activation(request.user)},
    )


@login_required
def staging_rehearsal_step_run(request, pk):
    require_staging_activation_manage(request.user)
    step = get_object_or_404(StagingDeploymentRehearsalStep.objects.select_related("rehearsal"), pk=pk)
    if request.method == "POST":
        try:
            run_staging_rehearsal_step(step, actor=request.user)
            messages.success(request, "Staging rehearsal step run.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("staging_rehearsal_step_detail", pk=step.pk)


@login_required
def staging_remote_check_list(request):
    require_staging_activation_view(request.user)
    return render(
        request,
        "fund/staging_remote_check_list.html",
        {"page_title": "Remote Environment Checks", "checks": StagingRemoteEnvironmentCheck.objects.select_related("staging_server_profile", "rehearsal", "created_by")[:200], "can_manage": can_manage_staging_activation(request.user)},
    )


@login_required
def staging_remote_check_new(request):
    require_staging_activation_manage(request.user)
    form = StagingRemoteEnvironmentCheckForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            check = create_staging_remote_environment_check(request.user, form.cleaned_data["staging_server_profile"], form.cleaned_data)
            messages.success(request, "Remote environment check created.")
            return redirect("staging_remote_check_detail", pk=check.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/staging_remote_check_form.html", {"page_title": "New Remote Environment Check", "form": form})


@login_required
def staging_remote_check_detail(request, pk):
    require_staging_activation_view(request.user)
    check = get_object_or_404(StagingRemoteEnvironmentCheck.objects.select_related("staging_server_profile", "rehearsal", "created_by"), pk=pk)
    return render(request, "fund/staging_remote_check_detail.html", {"page_title": check.check_reference, "check": check, "can_manage": can_manage_staging_activation(request.user)})


@login_required
def staging_remote_check_run(request, pk):
    require_staging_activation_manage(request.user)
    check = get_object_or_404(StagingRemoteEnvironmentCheck, pk=pk)
    if request.method == "POST":
        try:
            run_staging_remote_environment_check(check, actor=request.user, execute_remote=check.execute_remote)
            messages.success(request, "Remote environment check run.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("staging_remote_check_detail", pk=check.pk)


@login_required
def staging_smoke_test_list(request):
    require_staging_activation_view(request.user)
    return render(
        request,
        "fund/staging_smoke_test_list.html",
        {"page_title": "Staging Smoke Tests", "smoke_tests": StagingSmokeTestRun.objects.select_related("rehearsal", "created_by")[:200], "can_manage": can_manage_staging_activation(request.user)},
    )


@login_required
def staging_smoke_test_new(request):
    require_staging_activation_manage(request.user)
    form = StagingSmokeTestRunForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            smoke = create_staging_smoke_test_run(request.user, form.cleaned_data["rehearsal"], form.cleaned_data)
            messages.success(request, "Smoke test run created.")
            return redirect("staging_smoke_test_detail", pk=smoke.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/staging_smoke_test_form.html", {"page_title": "New Staging Smoke Test", "form": form})


@login_required
def staging_smoke_test_detail(request, pk):
    require_staging_activation_view(request.user)
    smoke = get_object_or_404(StagingSmokeTestRun.objects.select_related("rehearsal", "created_by"), pk=pk)
    return render(request, "fund/staging_smoke_test_detail.html", {"page_title": smoke.smoke_reference, "smoke": smoke, "can_manage": can_manage_staging_activation(request.user)})


@login_required
def staging_smoke_test_run(request, pk):
    require_staging_activation_manage(request.user)
    smoke = get_object_or_404(StagingSmokeTestRun, pk=pk)
    if request.method == "POST":
        try:
            run_staging_smoke_tests(smoke, actor=request.user)
            messages.success(request, "Smoke tests run.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("staging_smoke_test_detail", pk=smoke.pk)


@login_required
def staging_backup_restore_list(request):
    require_staging_activation_view(request.user)
    return render(
        request,
        "fund/staging_backup_restore_list.html",
        {"page_title": "Staging Backup/Restore Drills", "drills": StagingBackupRestoreDrill.objects.select_related("rehearsal", "created_by")[:200], "can_manage": can_manage_staging_activation(request.user)},
    )


@login_required
def staging_backup_restore_new(request):
    require_staging_activation_manage(request.user)
    form = StagingBackupRestoreDrillForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            drill = create_staging_backup_restore_drill(request.user, form.cleaned_data["rehearsal"], form.cleaned_data)
            messages.success(request, "Backup/restore drill created.")
            return redirect("staging_backup_restore_detail", pk=drill.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/staging_backup_restore_form.html", {"page_title": "New Backup/Restore Drill", "form": form})


@login_required
def staging_backup_restore_detail(request, pk):
    require_staging_activation_view(request.user)
    drill = get_object_or_404(StagingBackupRestoreDrill.objects.select_related("rehearsal", "created_by"), pk=pk)
    return render(request, "fund/staging_backup_restore_detail.html", {"page_title": drill.drill_reference, "drill": drill, "can_manage": can_manage_staging_activation(request.user)})


@login_required
def staging_backup_restore_run(request, pk):
    require_staging_activation_manage(request.user)
    drill = get_object_or_404(StagingBackupRestoreDrill, pk=pk)
    if request.method == "POST":
        try:
            run_staging_backup_restore_drill(drill, actor=request.user)
            messages.success(request, "Backup/restore drill run.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("staging_backup_restore_detail", pk=drill.pk)


@login_required
def staging_approval_list(request):
    require_staging_activation_view(request.user)
    return render(
        request,
        "fund/staging_approval_list.html",
        {"page_title": "Staging Activation Approvals", "approvals": StagingDeploymentApproval.objects.select_related("rehearsal", "created_by")[:200], "can_manage": can_manage_staging_activation(request.user)},
    )


@login_required
def staging_approval_new(request):
    require_staging_activation_manage(request.user)
    form = StagingDeploymentApprovalForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            approval = create_staging_deployment_approval(request.user, form.cleaned_data["rehearsal"], form.cleaned_data)
            messages.success(request, "Staging activation approval created.")
            return redirect("staging_approval_detail", pk=approval.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/staging_approval_form.html", {"page_title": "New Staging Activation Approval", "form": form})


@login_required
def staging_approval_detail(request, pk):
    require_staging_activation_view(request.user)
    approval = get_object_or_404(StagingDeploymentApproval.objects.select_related("rehearsal", "created_by", "submitted_by", "approved_by", "rejected_by"), pk=pk)
    return render(
        request,
        "fund/staging_approval_detail.html",
        {"page_title": approval.approval_reference, "approval": approval, "decisions": approval.activation_decisions.select_related("actor", "rehearsal", "step")[:100], "can_manage": can_manage_staging_activation(request.user)},
    )


def _staging_approval_action(request, pk, action):
    require_staging_activation_manage(request.user)
    approval = get_object_or_404(StagingDeploymentApproval, pk=pk)
    form = StagingActivationActionForm(request.POST or None, action=action, initial={"conditions": approval.conditions})
    labels = {
        "submit": ("Submit Staging Activation Approval", "Submit"),
        "approve": ("Approve Staging Activation", "Approve"),
        "approve-conditional": ("Approve Staging Activation With Conditions", "Approve with conditions"),
        "reject": ("Reject Staging Activation", "Reject"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            if action == "submit":
                submit_staging_deployment_approval(approval, request.user)
            elif action == "approve":
                approve_staging_deployment(approval, request.user, reason=form.cleaned_data.get("reason", ""))
            elif action == "approve-conditional":
                approve_staging_deployment_with_conditions(approval, request.user, conditions=form.cleaned_data["conditions"])
            elif action == "reject":
                reject_staging_deployment(approval, request.user, reason=form.cleaned_data["reason"])
            messages.success(request, "Staging activation approval updated.")
            return redirect("staging_approval_detail", pk=approval.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/staging_activation_action.html", {"page_title": title, "object": approval, "form": form, "button_label": button})


@login_required
def staging_approval_submit(request, pk):
    return _staging_approval_action(request, pk, "submit")


@login_required
def staging_approval_approve(request, pk):
    return _staging_approval_action(request, pk, "approve")


@login_required
def staging_approval_approve_conditional(request, pk):
    return _staging_approval_action(request, pk, "approve-conditional")


@login_required
def staging_approval_reject(request, pk):
    return _staging_approval_action(request, pk, "reject")


@login_required
def staging_activation_reports(request):
    require_staging_activation_view(request.user)
    form = StagingActivationReportForm(request.GET or None)
    if form.is_valid() and request.GET.get("download"):
        return export_staging_activation_report(request.user, filters=form.cleaned_data)
    return render(request, "fund/staging_activation_reports.html", {"page_title": "Staging Activation Reports", "form": form})


@login_required
def staging_activation_runbook(request):
    require_staging_activation_view(request.user)
    return render(
        request,
        "fund/staging_activation_runbook.html",
        {"page_title": "Staging Activation Runbook", "summary": get_staging_activation_dashboard_summary(), "can_manage": can_manage_staging_activation(request.user)},
    )


@login_required
def local_access_windows_dashboard(request):
    require_local_access_window_view(request.user)
    context = local_access_window_status_context()
    return render(
        request,
        "fund/local_access_windows_dashboard.html",
        {"page_title": "Local Access Windows", **context, "can_manage": can_manage_local_access_windows(request.user)},
    )


@login_required
def local_access_profile_list(request):
    require_local_access_window_view(request.user)
    return render(
        request,
        "fund/local_access_windows_profiles.html",
        {
            "page_title": "Local Hosting Profiles",
            "profiles": LocalHostingProfile.objects.select_related("created_by")[:200],
            "can_manage": can_manage_local_access_windows(request.user),
        },
    )


@login_required
def local_access_profile_new(request):
    require_local_access_window_manage(request.user)
    form = LocalHostingProfileForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            profile = create_local_hosting_profile(request.user, form.cleaned_data)
            messages.success(request, "Local hosting profile created.")
            return redirect("local_access_profile_detail", pk=profile.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/local_access_windows_form.html", {"page_title": "New Local Hosting Profile", "form": form})


@login_required
def local_access_profile_detail(request, pk):
    require_local_access_window_view(request.user)
    profile = get_object_or_404(LocalHostingProfile.objects.select_related("created_by"), pk=pk)
    can_manage = can_manage_local_access_windows(request.user)
    form = LocalHostingProfileForm(request.POST or None, instance=profile)
    if request.method == "POST":
        require_local_access_window_manage(request.user)
        if form.is_valid():
            try:
                update_local_hosting_profile(profile, request.user, form.cleaned_data)
                messages.success(request, "Local hosting profile updated.")
                return redirect("local_access_profile_detail", pk=profile.pk)
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/local_access_windows_profile_detail.html",
        {"page_title": profile.name, "profile": profile, "form": form, "windows": profile.access_windows.all()[:50], "evidence": profile.access_evidence.all()[:50], "can_manage": can_manage},
    )


@login_required
def local_access_window_list(request):
    require_local_access_window_view(request.user)
    return render(
        request,
        "fund/local_access_windows_window_list.html",
        {
            "page_title": "Access Windows",
            "windows": LocalAccessWindow.objects.select_related("profile", "cloudflare_access_evidence", "created_by", "approved_by", "opened_by", "closed_by")[:200],
            "can_manage": can_manage_local_access_windows(request.user),
        },
    )


@login_required
def local_access_window_new(request):
    require_local_access_window_manage(request.user)
    form = LocalAccessWindowForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            window = create_local_access_window(request.user, form.cleaned_data["profile"], form.cleaned_data)
            messages.success(request, "Local access window scheduled.")
            return redirect("local_access_window_detail", pk=window.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/local_access_windows_form.html", {"page_title": "New Local Access Window", "form": form})


@login_required
def local_access_window_detail(request, pk):
    require_local_access_window_view(request.user)
    window = get_object_or_404(LocalAccessWindow.objects.select_related("profile", "cloudflare_access_evidence", "created_by", "approved_by", "opened_by", "closed_by", "finalised_by"), pk=pk)
    return render(
        request,
        "fund/local_access_windows_window_detail.html",
        {
            "page_title": window.window_reference,
            "window": window,
            "allowed_users": window.allowed_users.select_related("user", "member__role")[:200],
            "checklist": window.checklist_items.select_related("completed_by")[:300],
            "preflights": window.preflight_runs.select_related("created_by")[:50],
            "backups": window.backup_evidence.select_related("created_by", "backup_record")[:50],
            "notifications": window.notifications.select_related("sent_by")[:50],
            "incidents": window.incidents.select_related("reported_by", "resolved_by")[:50],
            "archives": window.evidence_archives.select_related("generated_by")[:50],
            "decisions": window.decisions.select_related("created_by")[:100],
            "can_manage": can_manage_local_access_windows(request.user),
        },
    )


def _local_access_window_action(request, pk, action):
    require_local_access_window_manage(request.user)
    window = get_object_or_404(LocalAccessWindow, pk=pk)
    form = LocalAccessWindowActionForm(request.POST or None, action=action)
    labels = {
        "approve": ("Approve Local Access Window", "Approve"),
        "preflight": ("Run Local Access Preflight", "Run preflight"),
        "open": ("Open Local Access Window", "Open"),
        "close": ("Close Local Access Window", "Close"),
        "cancel": ("Cancel Local Access Window", "Cancel"),
        "finalise": ("Finalise Local Access Window", "Finalise"),
        "archive": ("Generate Local Access Evidence Archive", "Generate archive"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            if action == "approve":
                approve_local_access_window(window, request.user, reason=form.cleaned_data.get("reason", ""))
            elif action == "preflight":
                run_local_access_window_preflight(window, actor=request.user)
            elif action == "open":
                open_local_access_window(window, request.user, manual_tunnel_running_confirmed=form.cleaned_data.get("confirm_tunnel_running"), reason=form.cleaned_data.get("reason", ""))
            elif action == "close":
                close_local_access_window(
                    window,
                    request.user,
                    manual_tunnel_stopped_confirmed=form.cleaned_data.get("confirm_tunnel_stopped"),
                    incidents_reviewed=form.cleaned_data.get("incidents_reviewed"),
                    reason=form.cleaned_data.get("reason", ""),
                )
            elif action == "cancel":
                cancel_local_access_window(window, request.user, form.cleaned_data["reason"])
            elif action == "finalise":
                finalise_local_access_window(window, request.user, reason=form.cleaned_data.get("reason", ""))
            elif action == "archive":
                generate_local_access_window_archive(window, actor=request.user, notes=form.cleaned_data.get("reason", ""))
            messages.success(request, "Local access window updated.")
            return redirect("local_access_window_detail", pk=window.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    title, button = labels[action]
    return render(request, "fund/local_access_windows_action.html", {"page_title": title, "object": window, "form": form, "button_label": button})


@login_required
def local_access_window_approve(request, pk):
    return _local_access_window_action(request, pk, "approve")


@login_required
def local_access_window_preflight_run(request, pk):
    return _local_access_window_action(request, pk, "preflight")


@login_required
def local_access_window_open(request, pk):
    return _local_access_window_action(request, pk, "open")


@login_required
def local_access_window_close(request, pk):
    return _local_access_window_action(request, pk, "close")


@login_required
def local_access_window_cancel(request, pk):
    return _local_access_window_action(request, pk, "cancel")


@login_required
def local_access_window_finalise(request, pk):
    return _local_access_window_action(request, pk, "finalise")


@login_required
def local_access_window_archive_generate(request, pk):
    return _local_access_window_action(request, pk, "archive")


@login_required
def local_access_window_archive_download(request, pk):
    require_local_access_window_view(request.user)
    archive = get_object_or_404(LocalAccessWindowEvidenceArchive.objects.select_related("window"), pk=pk)
    archive_file = protected_local_access_window_archive_download(archive, request.user)
    return FileResponse(archive_file.open("rb"), as_attachment=True, filename=archive.archive_filename or archive_file.name.split("/")[-1])


@login_required
def local_access_allowed_user_list(request):
    require_local_access_window_view(request.user)
    form = LocalAllowedUserForm(request.POST or None)
    if request.method == "POST":
        require_local_access_window_manage(request.user)
        if form.is_valid():
            try:
                add_allowed_user(request.user, form.cleaned_data["window"], data=form.cleaned_data)
                messages.success(request, "Allowed user recorded.")
                return redirect("local_access_allowed_user_list")
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/local_access_windows_allowed_users.html",
        {"page_title": "Allowed Users", "allowed_users": LocalAccessWindowAllowedUser.objects.select_related("window", "user", "member__role")[:300], "form": form, "can_manage": can_manage_local_access_windows(request.user)},
    )


@login_required
def local_access_access_evidence_new(request):
    require_local_access_window_manage(request.user)
    form = CloudflareAccessEvidenceForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            create_cloudflare_access_evidence(request.user, form.cleaned_data["profile"], form.cleaned_data)
            messages.success(request, "Cloudflare Access evidence recorded.")
            return redirect("local_access_allowed_user_list")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/local_access_windows_form.html", {"page_title": "New Cloudflare Access Evidence", "form": form})


@login_required
def local_access_preflight_list(request):
    require_local_access_window_view(request.user)
    return render(
        request,
        "fund/local_access_windows_preflight.html",
        {"page_title": "Local Access Preflight", "preflights": LocalAccessWindowPreflightRun.objects.select_related("window", "profile", "created_by")[:200], "can_manage": can_manage_local_access_windows(request.user)},
    )


@login_required
def local_access_backup_list(request):
    require_local_access_window_view(request.user)
    form = LocalBackupEvidenceForm(request.POST or None)
    if request.method == "POST":
        require_local_access_window_manage(request.user)
        if form.is_valid():
            try:
                create_backup_evidence(request.user, form.cleaned_data["window"], form.cleaned_data["phase"], form.cleaned_data)
                messages.success(request, "Backup evidence recorded.")
                return redirect("local_access_backup_list")
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/local_access_windows_backups.html",
        {"page_title": "Backup Evidence", "backups": LocalAccessWindowBackupEvidence.objects.select_related("window", "backup_record", "created_by")[:200], "form": form, "can_manage": can_manage_local_access_windows(request.user)},
    )


@login_required
def local_access_notification_list(request):
    require_local_access_window_view(request.user)
    form = LocalNotificationForm(request.POST or None)
    if request.method == "POST":
        require_local_access_window_manage(request.user)
        if form.is_valid():
            try:
                create_notification(request.user, form.cleaned_data["window"], form.cleaned_data["notification_type"], form.cleaned_data)
                messages.success(request, "Notification log/template recorded.")
                return redirect("local_access_notification_list")
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/local_access_windows_notifications.html",
        {"page_title": "Notifications", "notifications": LocalAccessWindowNotification.objects.select_related("window", "sent_by")[:200], "form": form, "can_manage": can_manage_local_access_windows(request.user)},
    )


@login_required
def local_access_incident_list(request):
    require_local_access_window_view(request.user)
    form = LocalIncidentForm(request.POST or None)
    if request.method == "POST":
        require_local_access_window_manage(request.user)
        if form.is_valid():
            try:
                create_incident(request.user, form.cleaned_data["window"], form.cleaned_data)
                messages.success(request, "Incident recorded.")
                return redirect("local_access_incident_list")
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/local_access_windows_incidents.html",
        {"page_title": "Incidents", "incidents": LocalAccessWindowIncident.objects.select_related("window", "reported_by", "resolved_by")[:200], "form": form, "can_manage": can_manage_local_access_windows(request.user)},
    )


@login_required
def local_access_reports(request):
    require_local_access_window_view(request.user)
    form = LocalAccessWindowReportForm(request.GET or None)
    if form.is_valid() and request.GET.get("download"):
        return export_local_access_window_report(request.user, filters=form.cleaned_data)
    return render(request, "fund/local_access_windows_reports.html", {"page_title": "Local Access Window Reports", "form": form})


@login_required
def local_access_runbook(request):
    require_local_access_window_view(request.user)
    return render(
        request,
        "fund/local_access_windows_runbook.html",
        {"page_title": "Local Access Window Runbook", "summary": get_local_access_window_dashboard_summary(), "can_manage": can_manage_local_access_windows(request.user)},
    )


@login_required
def operations_runbooks(request):
    require_operations_view(request.user)
    runbooks = [
        ("Local pilot start checklist", "Seed the clean pilot dataset, run route permission checks, run integrity checks, and review remediation sign-off.", [("Acceptance Center", "acceptance_dashboard"), ("Integrity Center", "integrity_dashboard"), ("Remediation Sign-Off", "remediation_signoff_list")]),
        ("Daily operation checklist", "Review notifications, contributions, bank imports, integrity warnings, and open remediation tasks.", [("Notifications", "notification_dashboard"), ("Contributions", "contribution_schedule_list"), ("Bank", "bank_dashboard")]),
        ("Month-end checklist", "Prepare monthly close, review bank reconciliation, confirm ledger/audit checks, and generate statements only from closed valuations.", [("Monthly Close", "monthly_close_list"), ("Statements", "statement_list")]),
        ("Backup and restore-test checklist", "Create backups, verify them, and run non-destructive restore tests before sign-off.", [("Operations", "operations_dashboard"), ("Backups", "backup_list")]),
        ("Integrity/remediation checklist", "Run integrity checks, triage blockers, create remediation plans, verify evidence, and run the readiness gate.", [("Integrity", "integrity_dashboard"), ("Remediation", "remediation_dashboard")]),
        ("Statement publication checklist", "Confirm closed valuation snapshots exist, generate statements, review, then publish without overwriting published files.", [("Statements", "statement_list"), ("Monthly Close", "monthly_close_list")]),
        ("Member support checklist", "Review onboarding, acknowledgements, member statements, notifications, and member-visible records.", [("Onboarding", "member_onboarding_dashboard"), ("Documents", "governance_document_list")]),
        ("Emergency rollback/restore reference", "Use backup verification and restore-test records. Do not overwrite active data during tests.", [("Operations", "operations_dashboard"), ("Restore Tests", "restore_test_list")]),
        ("Production simulation checklist", "Run acceptance packs, route matrix, clean pilot status, integrity checks, remediation sign-off, reporting exports, and evidence archive generation.", [("Production Simulation", "production_simulation_dashboard"), ("Acceptance Reports", "acceptance_reports"), ("Reporting", "reporting_dashboard")]),
        ("Production deployment hardening checklist", "Validate production settings, SMTP readiness, protected media, backup scripts, healthcheck, and Docker production compose without deploying.", [("Deployment Hardening", "deployment_hardening_dashboard"), ("Production Preflight", "production_preflight_list"), ("Hardening Runbook", "deployment_hardening_runbook")]),
        ("Staging deployment dry-run checklist", "Validate GitHub source handoff, staging env templates, production settings import, collectstatic, migration plan, protected media, and evidence archive generation without deploying.", [("Staging Deployment", "staging_deployment_dashboard"), ("Staging Readiness", "staging_readiness_dashboard"), ("Staging Reports", "staging_reports")]),
        ("Critical readiness closure checklist", "Classify critical/high readiness blockers, close evidence-based items, accept only local-only risks with expiry, and record internal go/no-go without deploying.", [("Readiness Closure", "readiness_closure_dashboard"), ("Closure Plans", "readiness_closure_plan_list"), ("Readiness Go/No-Go", "readiness_go_no_go_list")]),
        ("Real staging VPS rehearsal checklist", "Create redacted staging server profiles, run plan-only/local rehearsals, remote preflight, smoke tests, backup drills, and protected activation archive generation without production deployment.", [("Staging Activation", "staging_activation_dashboard"), ("Server Profiles", "staging_server_profile_list"), ("Activation Approvals", "staging_approval_list")]),
        ("Cloudflare local access window checklist", "Run locally, require Cloudflare Access evidence, approve a scheduled window, manually start/stop Cloudflare Tunnel, record backup evidence, and generate protected archive evidence.", [("Local Access Windows", "local_access_windows_dashboard"), ("Allowed Users", "local_access_allowed_user_list"), ("Runbook", "local_access_runbook")]),
    ]
    return render(request, "fund/operations_runbooks.html", {"page_title": "Operational Runbooks", "runbooks": runbooks})


def phase1_deprecated(request, *args, **kwargs):
    return HttpResponse(
        "Phase 1 readiness is deprecated. Use Integrity Center, Remediation Center, Operational Sign-Off, and the Pre-Live Readiness Gate.",
        status=410,
        content_type="text/plain",
    )


def require_operations_view(user):
    if not can_view_operations(user):
        raise PermissionDenied("You do not have permission to view operations records.")


def require_operations_manage(user):
    if not can_manage_backups(user):
        raise PermissionDenied("Only a Founder Admin can manage backups and restore tests.")


@login_required
def operations_dashboard(request):
    require_operations_view(request.user)
    context = operations_status_context()
    return render(
        request,
        "fund/operations_dashboard.html",
        {"page_title": "Operations", **context},
    )


@login_required
def operations_status(request):
    require_operations_view(request.user)
    context = operations_status_context()
    return render(request, "fund/operations_status.html", {"page_title": "Operations Status", **context})


@login_required
def backup_policy(request):
    require_operations_view(request.user)
    context = operations_status_context()
    return render(request, "fund/backup_policy.html", {"page_title": "Backup Policy", **context})


@login_required
def backup_list(request):
    require_operations_view(request.user)
    backups = BackupRecord.objects.select_related("created_by", "verified_by", "restore_tested_by")[:100]
    return render(
        request,
        "fund/backup_list.html",
        {
            "page_title": "Backups",
            "backups": backups,
            "can_manage": can_manage_backups(request.user),
            "can_download_backup": can_download_backup(request.user),
        },
    )


@login_required
def backup_new(request):
    require_operations_manage(request.user)
    form = BackupCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        backup_type = form.cleaned_data["backup_type"]
        notes = form.cleaned_data["notes"]
        if backup_type == BackupRecord.BackupType.DATABASE:
            backup = create_database_backup(actor=request.user, notes=notes)
        elif backup_type == BackupRecord.BackupType.MEDIA:
            backup = create_media_backup(actor=request.user, notes=notes)
        else:
            backup = create_full_backup(actor=request.user, notes=notes)
        if backup.status == BackupRecord.Status.FAILED:
            messages.error(request, backup.error_message or "Backup failed.")
        else:
            messages.success(request, "Backup created.")
        return redirect("backup_detail", pk=backup.pk)
    return render(request, "fund/backup_form.html", {"page_title": "Create Backup", "form": form})


@login_required
def backup_detail(request, pk):
    require_operations_view(request.user)
    backup = get_object_or_404(
        BackupRecord.objects.select_related("created_by", "verified_by", "restore_tested_by"),
        pk=pk,
    )
    restore_tests = backup.restore_tests.select_related("tested_by")[:20]
    return render(
        request,
        "fund/backup_detail.html",
        {
            "page_title": backup.backup_reference,
            "backup": backup,
            "restore_tests": restore_tests,
            "can_manage": can_manage_backups(request.user),
            "can_download": can_download_backup(request.user),
        },
    )


@login_required
def backup_verify(request, pk):
    require_operations_manage(request.user)
    backup = get_object_or_404(BackupRecord, pk=pk)
    if request.method == "POST":
        backup = verify_backup(backup, actor=request.user)
        if backup.status == BackupRecord.Status.FAILED:
            messages.error(request, backup.error_message or "Backup verification failed.")
        else:
            messages.success(request, "Backup verified.")
        return redirect("backup_detail", pk=backup.pk)
    return render(request, "fund/operations_action.html", {"page_title": "Verify Backup", "object": backup, "action_label": "Verify"})


@login_required
def backup_restore_test(request, pk):
    require_operations_manage(request.user)
    backup = get_object_or_404(BackupRecord, pk=pk)
    if request.method == "POST":
        restore_test = create_restore_verification_test(backup, actor=request.user)
        if restore_test.status == RestoreTestRecord.Status.FAILED:
            messages.error(request, restore_test.error_message or "Restore test failed.")
        else:
            messages.success(request, "Safe restore verification test recorded.")
        return redirect("restore_test_detail", pk=restore_test.pk)
    return render(
        request,
        "fund/operations_action.html",
        {"page_title": "Create Restore Test", "object": backup, "action_label": "Create safe restore test"},
    )


@login_required
def backup_download(request, pk):
    backup = get_object_or_404(BackupRecord, pk=pk)
    path = protected_backup_download(backup, request.user)
    return FileResponse(path.open("rb"), as_attachment=True, filename=backup.filename)


@login_required
def restore_test_list(request):
    require_operations_view(request.user)
    tests = RestoreTestRecord.objects.select_related("backup_record", "tested_by")[:100]
    return render(
        request,
        "fund/restore_test_list.html",
        {"page_title": "Restore Tests", "restore_tests": tests, "can_manage": can_manage_backups(request.user)},
    )


@login_required
def restore_test_detail(request, pk):
    require_operations_view(request.user)
    restore_test = get_object_or_404(RestoreTestRecord.objects.select_related("backup_record", "tested_by"), pk=pk)
    return render(
        request,
        "fund/restore_test_detail.html",
        {"page_title": restore_test.test_reference, "restore_test": restore_test, "can_manage": can_manage_backups(request.user)},
    )


@login_required
def restore_test_mark_passed(request, pk):
    require_operations_manage(request.user)
    restore_test = get_object_or_404(RestoreTestRecord, pk=pk)
    form = RestoreTestActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        restore_test = mark_restore_test_passed(restore_test, actor=request.user, summary=form.cleaned_data.get("notes"))
        messages.success(request, "Restore test marked passed.")
        return redirect("restore_test_detail", pk=restore_test.pk)
    return render(request, "fund/restore_test_action.html", {"page_title": "Mark Restore Test Passed", "form": form, "restore_test": restore_test, "action_label": "Mark Passed"})


@login_required
def restore_test_mark_failed(request, pk):
    require_operations_manage(request.user)
    restore_test = get_object_or_404(RestoreTestRecord, pk=pk)
    form = RestoreTestActionForm(request.POST or None, require_error=True)
    if request.method == "POST" and form.is_valid():
        restore_test = mark_restore_test_failed(restore_test, actor=request.user, error_message=form.cleaned_data["error_message"])
        messages.success(request, "Restore test marked failed.")
        return redirect("restore_test_detail", pk=restore_test.pk)
    return render(request, "fund/restore_test_action.html", {"page_title": "Mark Restore Test Failed", "form": form, "restore_test": restore_test, "action_label": "Mark Failed"})


@login_required
def export_list(request):
    require_operations_view(request.user)
    exports = DataExportRecord.objects.select_related("exported_by")[:100]
    return render(
        request,
        "fund/export_list.html",
        {"page_title": "Data Exports", "exports": exports, "can_create": is_founder_admin(request.user) or can_manage_bank_records(request.user)},
    )


@login_required
def export_new(request):
    if not (is_founder_admin(request.user) or can_manage_bank_records(request.user)):
        raise PermissionDenied("You do not have permission to create exports.")
    form = DataExportCreateForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            export = create_data_export(
                form.cleaned_data["export_type"],
                actor=request.user,
                filters={},
                notes=form.cleaned_data["notes"],
            )
            if export.status == DataExportRecord.Status.FAILED:
                messages.error(request, export.error_message or "Export failed.")
            else:
                messages.success(request, "Export created.")
            return redirect("export_detail", pk=export.pk)
        except PermissionDenied as exc:
            messages.error(request, str(exc))
    return render(request, "fund/export_form.html", {"page_title": "Create Data Export", "form": form})


@login_required
def export_detail(request, pk):
    require_operations_view(request.user)
    export = get_object_or_404(DataExportRecord.objects.select_related("exported_by"), pk=pk)
    return render(
        request,
        "fund/export_detail.html",
        {
            "page_title": export.export_reference,
            "export": export,
            "can_download": can_download_export(request.user, export),
        },
    )


@login_required
def export_download(request, pk):
    export = get_object_or_404(DataExportRecord, pk=pk)
    path = protected_export_download(export, request.user)
    return FileResponse(path.open("rb"), as_attachment=True, filename=export.filename)


def require_phase1_summary(user):
    if not can_view_phase1_summary(user):
        raise PermissionDenied("You do not have permission to view Phase 1 readiness.")


def require_phase1_admin(user):
    if not can_view_phase1_admin(user):
        raise PermissionDenied("You do not have permission to view Phase 1 readiness administration.")


@login_required
def phase1_dashboard(request):
    require_phase1_summary(request.user)
    context = phase1_dashboard_context()
    return render(
        request,
        "fund/phase1_dashboard.html",
        {
            "page_title": "Phase 1 Readiness",
            **context,
            "can_admin": can_view_phase1_admin(request.user),
            "can_reset": can_manage_phase1_reset(request.user),
        },
    )


@login_required
def phase1_readiness_list(request):
    require_phase1_admin(request.user)
    checks = Phase1ReadinessCheck.objects.select_related("owner", "completed_by")
    return render(
        request,
        "fund/phase1_readiness_list.html",
        {"page_title": "Phase 1 Readiness Checks", "checks": checks},
    )


@login_required
def phase1_readiness_detail(request, pk):
    require_phase1_admin(request.user)
    check = get_object_or_404(Phase1ReadinessCheck.objects.select_related("owner", "completed_by"), pk=pk)
    can_update = can_update_readiness(request.user, check.category)
    if request.method == "POST":
        if not can_update:
            raise PermissionDenied("You do not have permission to update this readiness check.")
        form = Phase1ReadinessCheckForm(request.POST, instance=check)
        if form.is_valid():
            check = update_readiness_check(check, request.user, **form.cleaned_data)
            messages.success(request, "Readiness check updated.")
            return redirect("phase1_readiness_detail", pk=check.pk)
    else:
        form = Phase1ReadinessCheckForm(instance=check)
    return render(
        request,
        "fund/phase1_readiness_detail.html",
        {"page_title": check.title, "check": check, "form": form, "can_update": can_update},
    )


@login_required
def phase1_runbook_list(request):
    require_phase1_admin(request.user)
    steps = PilotRunbookStep.objects.select_related("completed_by")
    return render(
        request,
        "fund/phase1_runbook_list.html",
        {"page_title": "Pilot Runbook", "steps": steps},
    )


@login_required
def phase1_runbook_detail(request, pk):
    require_phase1_admin(request.user)
    step = get_object_or_404(PilotRunbookStep.objects.select_related("completed_by"), pk=pk)
    can_update = can_manage_runbook(request.user, step)
    if request.method == "POST":
        if not can_update:
            raise PermissionDenied("You do not have permission to update this runbook step.")
        form = PilotRunbookStepForm(request.POST, instance=step)
        if form.is_valid():
            step = update_runbook_step(step, request.user, status=form.cleaned_data["status"], notes=form.cleaned_data["notes"])
            messages.success(request, "Runbook step updated.")
            return redirect("phase1_runbook_detail", pk=step.pk)
    else:
        form = PilotRunbookStepForm(instance=step)
    return render(
        request,
        "fund/phase1_runbook_detail.html",
        {"page_title": step.title, "step": step, "form": form, "can_update": can_update},
    )


@login_required
def phase1_issue_list(request):
    require_phase1_admin(request.user)
    issues = PilotIssue.objects.select_related("reported_by", "assigned_to", "linked_readiness_check")
    return render(
        request,
        "fund/phase1_issue_list.html",
        {"page_title": "Pilot Issues", "issues": issues, "can_create": can_manage_phase1_issues(request.user)},
    )


@login_required
def phase1_issue_new(request):
    require_phase1_admin(request.user)
    if not can_manage_phase1_issues(request.user):
        raise PermissionDenied("You do not have permission to create pilot issues.")
    form = PilotIssueForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        issue = create_pilot_issue(request.user, **form.cleaned_data)
        messages.success(request, "Pilot issue created.")
        return redirect("phase1_issue_detail", pk=issue.pk)
    return render(request, "fund/phase1_issue_form.html", {"page_title": "New Pilot Issue", "form": form})


@login_required
def phase1_issue_detail(request, pk):
    require_phase1_admin(request.user)
    issue = get_object_or_404(PilotIssue.objects.select_related("reported_by", "assigned_to"), pk=pk)
    can_update = can_manage_phase1_issues(request.user)
    if request.method == "POST":
        if not can_update:
            raise PermissionDenied("You do not have permission to update pilot issues.")
        form = PilotIssueForm(request.POST, instance=issue)
        if form.is_valid():
            issue = update_pilot_issue(issue, request.user, **form.cleaned_data)
            messages.success(request, "Pilot issue updated.")
            return redirect("phase1_issue_detail", pk=issue.pk)
    else:
        form = PilotIssueForm(instance=issue)
    return render(
        request,
        "fund/phase1_issue_detail.html",
        {"page_title": issue.title, "issue": issue, "form": form, "can_update": can_update},
    )


@login_required
def phase1_reset(request):
    if not can_manage_phase1_reset(request.user):
        raise PermissionDenied("Only a Founder Admin can prepare live pilot reset runs.")
    form = PrepareLivePilotForm(request.POST or None, initial={"keep_admin": request.user.email})
    reset_record = None
    if request.method == "POST" and form.is_valid():
        try:
            reset_record = prepare_live_pilot(
                keep_admin_email=form.cleaned_data["keep_admin"],
                fund_name=form.cleaned_data["fund_name"],
                actor=request.user,
                confirm=form.cleaned_data["confirm"],
            )
            messages.success(request, "Live pilot reset dry-run completed." if not form.cleaned_data["confirm"] else "Confirmed live pilot reset completed.")
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/phase1_reset.html",
        {"page_title": "Prepare Live Pilot", "form": form, "reset_record": reset_record, "latest_reset": ResetRunRecord.objects.first()},
    )


@login_required
def phase1_founder_setup(request):
    if not can_manage_phase1_reset(request.user):
        raise PermissionDenied("Only a Founder Admin can set up founder pilot accounts.")
    form = FounderPilotSetupForm(request.POST or None, initial={"fund_name": "First Principal Fund", "admin_email": request.user.email})
    setup_result = None
    if request.method == "POST" and form.is_valid():
        try:
            setup_result = setup_founder_pilot(
                fund_name=form.cleaned_data["fund_name"],
                admin_email=form.cleaned_data["admin_email"],
                founder_emails=form.cleaned_data["founder_emails"],
                actor=request.user,
            )
            messages.success(request, "Founder pilot setup completed.")
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/phase1_founder_setup.html",
        {"page_title": "Founder Pilot Setup", "form": form, "setup_result": setup_result},
    )


@login_required
def phase1_reports(request):
    require_phase1_admin(request.user)
    report = request.GET.get("type")
    if not report:
        return render(
            request,
            "fund/phase1_reports.html",
            {"page_title": "Phase 1 Reports", "report_types": REPORT_TYPES},
        )
    if report not in REPORT_TYPES:
        raise Http404("Unknown Phase 1 report.")
    header, rows = report_rows(report)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="phase1-{report}.csv"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    target = Fund.objects.first() or Phase1ReadinessCheck.objects.first()
    if target:
        write_audit_log("Phase 1 report exported", target, actor=request.user, reason=report, request=request)
    return response


def contribution_schedule_queryset_for_user(user, fund):
    queryset = ContributionSchedule.objects.filter(fund=fund).select_related("member__user", "currency", "fund")
    if can_view_all_contributions(user):
        return queryset
    profile = user_profile(user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    return queryset.filter(member=profile)


def apply_schedule_filters(queryset, form):
    if not form.is_valid():
        return queryset
    data = form.cleaned_data
    if data.get("year") and data.get("month"):
        queryset = queryset.filter(due_month__year=data["year"], due_month__month=data["month"])
    elif data.get("year"):
        queryset = queryset.filter(due_month__year=data["year"])
    elif data.get("month"):
        queryset = queryset.filter(due_month__month=data["month"])
    if data.get("member"):
        queryset = queryset.filter(member__user__email__icontains=data["member"])
    if data.get("status"):
        queryset = queryset.filter(status=data["status"])
    if data.get("currency"):
        queryset = queryset.filter(currency__code__iexact=data["currency"])
    if data.get("paid_state") == "paid":
        queryset = queryset.filter(status=ContributionSchedule.Status.PAID)
    elif data.get("paid_state") == "unpaid":
        queryset = queryset.exclude(status=ContributionSchedule.Status.PAID)
    elif data.get("paid_state") == "overdue":
        queryset = queryset.filter(
            due_date__lt=timezone.localdate(),
            status__in=[ContributionSchedule.Status.PENDING, ContributionSchedule.Status.PARTIAL, ContributionSchedule.Status.MISSED],
        )
    return queryset


@login_required
def contribution_schedule_list(request):
    fund = current_fund_or_404()
    form = ContributionScheduleFilterForm(request.GET or None)
    schedules = apply_schedule_filters(contribution_schedule_queryset_for_user(request.user, fund), form)
    return render(
        request,
        "fund/contribution_schedule_list.html",
        {
            "page_title": "Contributions",
            "filter_form": form,
            "schedules": schedules,
            "can_manage": can_manage_contributions(request.user),
        },
    )


@login_required
def contribution_schedule_generate(request):
    if not can_manage_contributions(request.user):
        raise PermissionDenied("You do not have permission to generate contribution schedules.")
    fund = current_fund_or_404()
    form = GenerateContributionSchedulesForm(request.POST or None)
    result = None
    if request.method == "POST" and form.is_valid():
        result = generate_monthly_contribution_schedules(
            fund,
            form.cleaned_data["year"],
            form.cleaned_data["month"],
            request.user,
            request=request,
        )
        messages.success(
            request,
            f"Generated {len(result['created'])} schedule(s); {len(result['existing'])} already existed.",
        )
    return render(
        request,
        "fund/contribution_generate.html",
        {
            "page_title": "Generate Contribution Schedules",
            "form": form,
            "result": result,
        },
    )


@login_required
def contribution_schedule_detail(request, pk):
    fund = current_fund_or_404()
    schedule = get_object_or_404(contribution_schedule_queryset_for_user(request.user, fund), pk=pk)
    return render(
        request,
        "fund/contribution_schedule_detail.html",
        {
            "page_title": "Contribution Schedule",
            "schedule": schedule,
            "linked_transactions": schedule.linked_ledger_transactions.select_related("base_currency", "created_by"),
            "can_manage": can_manage_contributions(request.user),
        },
    )


@login_required
def contribution_record_payment(request, pk):
    if not can_manage_contributions(request.user):
        raise PermissionDenied("You do not have permission to record contributions.")
    schedule = get_object_or_404(ContributionSchedule.objects.select_related("member__user", "fund__base_currency", "currency"), pk=pk)
    form = ContributionPaymentForm(request.POST or None, schedule=schedule)
    if request.method == "POST" and form.is_valid():
        try:
            ledger_transaction, schedule = record_contribution_from_schedule(
                schedule,
                amount=form.cleaned_data["amount"],
                transaction_date=form.cleaned_data["transaction_date"],
                actor=request.user,
                description=form.cleaned_data["description"],
                request=request,
            )
            messages.success(request, f"Payment recorded and posted as {ledger_transaction.transaction_reference}.")
            return redirect("contribution_schedule_detail", pk=schedule.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/contribution_record_payment.html",
        {
            "page_title": "Record Contribution Payment",
            "schedule": schedule,
            "form": form,
        },
    )


@login_required
def contribution_link_ledger(request, pk):
    if not can_manage_contributions(request.user):
        raise PermissionDenied("You do not have permission to link ledger transactions.")
    schedule = get_object_or_404(ContributionSchedule.objects.select_related("member__user", "fund"), pk=pk)
    form = LinkLedgerTransactionForm(request.POST or None, schedule=schedule)
    if request.method == "POST" and form.is_valid():
        try:
            schedule = link_contribution_to_schedule(form.cleaned_data["ledger_transaction"], schedule, actor=request.user, request=request)
            messages.success(request, "Ledger transaction linked to schedule.")
            return redirect("contribution_schedule_detail", pk=schedule.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/contribution_link_ledger.html",
        {
            "page_title": "Link Ledger Transaction",
            "schedule": schedule,
            "form": form,
        },
    )


@login_required
def contribution_waive(request, pk):
    if not can_manage_contributions(request.user):
        raise PermissionDenied("You do not have permission to waive schedules.")
    schedule = get_object_or_404(ContributionSchedule.objects.select_related("member__user", "fund"), pk=pk)
    form = ScheduleReasonForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        schedule = waive_contribution_schedule(schedule, request.user, form.cleaned_data["reason"], request=request)
        messages.success(request, "Contribution schedule waived.")
        return redirect("contribution_schedule_detail", pk=schedule.pk)
    return render(request, "fund/contribution_reason.html", {"page_title": "Waive Schedule", "schedule": schedule, "form": form, "action_label": "Waive"})


@login_required
def contribution_cancel(request, pk):
    if not can_manage_contributions(request.user):
        raise PermissionDenied("You do not have permission to cancel schedules.")
    schedule = get_object_or_404(ContributionSchedule.objects.select_related("member__user", "fund"), pk=pk)
    form = ScheduleReasonForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        schedule = cancel_contribution_schedule(schedule, request.user, form.cleaned_data["reason"], request=request)
        messages.success(request, "Contribution schedule cancelled.")
        return redirect("contribution_schedule_detail", pk=schedule.pk)
    return render(request, "fund/contribution_reason.html", {"page_title": "Cancel Schedule", "schedule": schedule, "form": form, "action_label": "Cancel"})


@login_required
def contribution_mark_missed(request):
    if not can_manage_contributions(request.user):
        raise PermissionDenied("You do not have permission to mark missed schedules.")
    fund = current_fund_or_404()
    marked = None
    as_of = timezone.localdate()
    if request.method == "POST":
        raw_date = request.POST.get("as_of")
        if raw_date:
            try:
                as_of = datetime.fromisoformat(raw_date).date()
            except ValueError:
                messages.error(request, "Enter a valid as-of date.")
                as_of = None
        if as_of:
            marked = mark_overdue_schedules(fund, as_of, actor=request.user, request=request)
            messages.success(request, f"Marked {len(marked)} overdue schedule(s) as missed.")
    return render(
        request,
        "fund/contribution_mark_missed.html",
        {
            "page_title": "Mark Missed Contributions",
            "as_of": as_of,
            "marked": marked,
        },
    )


@login_required
def my_contributions(request):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    schedules = ContributionSchedule.objects.filter(fund=fund, member=profile).select_related("currency").order_by("-due_month")
    return render(
        request,
        "fund/my_contributions.html",
        {
            "page_title": "My Contributions",
            "schedules": schedules,
            "current_summary": current_month_contribution_summary(fund, member=profile),
        },
    )


def contribution_report_queryset(fund, report):
    queryset = ContributionSchedule.objects.filter(fund=fund).select_related("member__user", "currency").order_by("-due_month", "member__membership_number")
    if report == "outstanding":
        return queryset.filter(amount_outstanding__gt=0).exclude(status__in=[ContributionSchedule.Status.WAIVED, ContributionSchedule.Status.CANCELLED])
    if report == "missed":
        return queryset.filter(status=ContributionSchedule.Status.MISSED)
    if report == "history":
        return queryset.filter(amount_paid__gt=0)
    return queryset


@login_required
def contribution_reports(request):
    if not can_view_contribution_reports(request.user):
        raise PermissionDenied("You do not have permission to view contribution reports.")
    fund = current_fund_or_404()
    report = request.GET.get("report", "monthly")
    schedules = contribution_report_queryset(fund, report)
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="contribution-{report}-report.csv"'
        writer = csv.writer(response)
        writer.writerow(["month", "member", "status", "expected", "paid", "outstanding", "overpaid", "currency"])
        for schedule in schedules:
            writer.writerow(
                [
                    schedule.due_month.isoformat(),
                    schedule.member.user.email,
                    schedule.status,
                    schedule.expected_amount,
                    schedule.amount_paid,
                    schedule.amount_outstanding,
                    schedule.overpaid_amount,
                    schedule.currency.code,
                ]
            )
        return response
    return render(
        request,
        "fund/contribution_reports.html",
        {
            "page_title": "Contribution Reports",
            "report": report,
            "schedules": schedules,
        },
    )


@login_required
def bank_dashboard(request):
    require_bank_view(request.user)
    fund = current_fund_or_404()
    accounts = BankAccount.objects.filter(fund=fund).select_related("currency")
    latest_imports = BankStatementImport.objects.filter(bank_account__fund=fund).select_related("bank_account")[:5]
    reconciliations = Reconciliation.objects.filter(fund=fund).select_related("bank_account")[:5]
    unmatched_count = BankStatementLine.objects.filter(bank_account__fund=fund, match_status=BankStatementLine.MatchStatus.UNMATCHED).count()
    return render(
        request,
        "fund/bank_dashboard.html",
        {
            "page_title": "Bank & Reconciliation",
            "accounts": accounts,
            "latest_imports": latest_imports,
            "reconciliations": reconciliations,
            "unmatched_count": unmatched_count,
            "can_manage": can_manage_bank_records(request.user),
        },
    )


@login_required
def bank_account_list(request):
    require_bank_view(request.user)
    fund = current_fund_or_404()
    return render(
        request,
        "fund/bank_account_list.html",
        {
            "page_title": "Bank Accounts",
            "accounts": BankAccount.objects.filter(fund=fund).select_related("currency"),
            "can_manage": can_manage_bank_records(request.user),
        },
    )


@login_required
def bank_account_create(request):
    require_bank_manage(request.user)
    fund = current_fund_or_404()
    form = BankAccountForm(request.POST or None, initial={"currency": fund.base_currency})
    if request.method == "POST" and form.is_valid():
        bank_account = create_bank_account(
            fund=fund,
            actor=request.user,
            request=request,
            **form.cleaned_data,
        )
        messages.success(request, "Bank account created.")
        return redirect("bank_account_detail", pk=bank_account.pk)
    return render(request, "fund/bank_account_form.html", {"page_title": "New Bank Account", "form": form})


@login_required
def bank_account_detail(request, pk):
    require_bank_view(request.user)
    bank_account = get_object_or_404(BankAccount.objects.select_related("fund", "currency"), pk=pk)
    imports = bank_account.statement_imports.select_related("imported_by")[:10]
    lines = bank_account.statement_lines.select_related("currency").order_by("-transaction_date")[:10]
    reconciliations = bank_account.reconciliations.select_related("prepared_by", "reviewed_by")[:10]
    return render(
        request,
        "fund/bank_account_detail.html",
        {
            "page_title": bank_account.account_name,
            "bank_account": bank_account,
            "imports": imports,
            "lines": lines,
            "reconciliations": reconciliations,
            "can_manage": can_manage_bank_records(request.user),
        },
    )


@login_required
def bank_import_list(request):
    require_bank_view(request.user)
    fund = current_fund_or_404()
    imports = BankStatementImport.objects.filter(bank_account__fund=fund).select_related("bank_account", "imported_by")
    return render(
        request,
        "fund/bank_import_list.html",
        {
            "page_title": "Bank Imports",
            "imports": imports,
            "can_manage": can_manage_bank_records(request.user),
        },
    )


@login_required
def bank_import_upload(request):
    require_bank_manage(request.user)
    fund = current_fund_or_404()
    form = BankCsvUploadForm(request.POST or None, request.FILES or None, fund=fund)
    if request.method == "POST" and form.is_valid():
        csv_file = form.cleaned_data["csv_file"]
        import_batch = create_bank_statement_import(
            bank_account=form.cleaned_data["bank_account"],
            import_file=csv_file,
            original_filename=csv_file.name,
            imported_by=request.user,
            request=request,
            notes=form.cleaned_data["notes"],
        )
        messages.success(request, "CSV uploaded. Map the columns before importing.")
        return redirect("bank_import_map", pk=import_batch.pk)
    return render(request, "fund/bank_import_upload.html", {"page_title": "Upload Bank CSV", "form": form})


@login_required
def bank_import_detail(request, pk):
    require_bank_view(request.user)
    import_batch = get_object_or_404(BankStatementImport.objects.select_related("bank_account", "imported_by"), pk=pk)
    lines = import_batch.lines.select_related("currency", "matched_ledger_transaction", "matched_contribution_schedule")[:50]
    return render(
        request,
        "fund/bank_import_detail.html",
        {
            "page_title": "Bank Import",
            "import_batch": import_batch,
            "lines": lines,
            "can_manage": can_manage_bank_records(request.user),
        },
    )


@login_required
def bank_import_download(request, pk):
    require_bank_view(request.user)
    import_batch = get_object_or_404(BankStatementImport.objects.select_related("bank_account", "imported_by"), pk=pk)
    write_audit_log("bank CSV downloaded", import_batch, actor=request.user, request=request)
    return protected_file_response(import_batch.import_file, import_batch.original_filename)


@login_required
def bank_import_map(request, pk):
    require_bank_manage(request.user)
    import_batch = get_object_or_404(BankStatementImport.objects.select_related("bank_account"), pk=pk)
    headers, _ = read_import_csv(import_batch)
    form = CsvMappingForm(request.POST or None, headers=headers)
    if request.method == "POST" and form.is_valid():
        request.session[bank_mapping_session_key(import_batch)] = form.cleaned_data
        mark_bank_import_previewed(import_batch, actor=request.user, request=request)
        messages.success(request, "Column mapping saved. Review the preview before import.")
        return redirect("bank_import_preview", pk=import_batch.pk)
    return render(
        request,
        "fund/bank_import_map.html",
        {
            "page_title": "Map CSV Columns",
            "import_batch": import_batch,
            "headers": headers,
            "form": form,
        },
    )


@login_required
def bank_import_preview(request, pk):
    require_bank_manage(request.user)
    import_batch = get_object_or_404(BankStatementImport.objects.select_related("bank_account"), pk=pk)
    mapping = request.session.get(bank_mapping_session_key(import_batch))
    if not mapping:
        messages.error(request, "Map CSV columns before previewing.")
        return redirect("bank_import_map", pk=import_batch.pk)
    preview = preview_bank_csv_import(import_batch, mapping)
    if request.method == "POST":
        result = import_bank_csv_lines(import_batch, mapping, actor=request.user, request=request)
        messages.success(request, f"Imported {len(result['created_lines'])} bank line(s).")
        return redirect("bank_import_detail", pk=import_batch.pk)
    return render(
        request,
        "fund/bank_import_preview.html",
        {
            "page_title": "Import Preview",
            "import_batch": import_batch,
            "preview": preview,
        },
    )


@login_required
def bank_statement_line_list(request, import_pk=None):
    require_bank_view(request.user)
    fund = current_fund_or_404()
    lines = BankStatementLine.objects.filter(bank_account__fund=fund).select_related(
        "bank_account",
        "currency",
        "matched_ledger_transaction",
        "matched_contribution_schedule",
    )
    import_batch = None
    if import_pk is not None:
        import_batch = get_object_or_404(BankStatementImport, pk=import_pk)
        lines = lines.filter(import_batch=import_batch)
    form = BankLineFilterForm(request.GET or None)
    if form.is_valid():
        data = form.cleaned_data
        if data.get("status"):
            lines = lines.filter(match_status=data["status"])
        if data.get("date_from"):
            lines = lines.filter(transaction_date__gte=data["date_from"])
        if data.get("date_to"):
            lines = lines.filter(transaction_date__lte=data["date_to"])
        if data.get("description"):
            lines = lines.filter(description__icontains=data["description"])
    return render(
        request,
        "fund/bank_line_list.html",
        {
            "page_title": "Bank Statement Lines",
            "lines": lines,
            "import_batch": import_batch,
            "filter_form": form,
            "can_manage": can_manage_bank_records(request.user),
        },
    )


@login_required
def bank_statement_line_detail(request, pk):
    require_bank_view(request.user)
    line = get_object_or_404(
        BankStatementLine.objects.select_related(
            "bank_account",
            "currency",
            "matched_ledger_transaction",
            "matched_contribution_schedule__member__user",
            "duplicate_of",
        ),
        pk=pk,
    )
    ledger_suggestions = find_ledger_match_suggestions(line)
    schedule_suggestions = find_contribution_schedule_suggestions(line)
    return render(
        request,
        "fund/bank_line_detail.html",
        {
            "page_title": "Bank Statement Line",
            "line": line,
            "ledger_suggestions": ledger_suggestions,
            "schedule_suggestions": schedule_suggestions,
            "can_manage": can_manage_bank_records(request.user),
        },
    )


@login_required
def bank_line_match_ledger(request, pk):
    require_bank_manage(request.user)
    line = get_object_or_404(BankStatementLine.objects.select_related("bank_account"), pk=pk)
    suggestions = find_ledger_match_suggestions(line)
    form = MatchLedgerForm(request.POST or None, line=line, suggestions=suggestions)
    if request.method == "POST" and form.is_valid():
        try:
            line = match_bank_line_to_ledger(line, form.cleaned_data["ledger_transaction"], request.user, request=request)
            messages.success(request, "Bank line matched to ledger transaction.")
            return redirect("bank_line_detail", pk=line.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/bank_line_match_ledger.html", {"page_title": "Match Ledger", "line": line, "form": form, "suggestions": suggestions})


@login_required
def bank_line_match_schedule(request, pk):
    require_bank_manage(request.user)
    line = get_object_or_404(BankStatementLine.objects.select_related("bank_account"), pk=pk)
    suggestions = find_contribution_schedule_suggestions(line)
    form = MatchScheduleForm(request.POST or None, line=line, suggestions=suggestions)
    if request.method == "POST" and form.is_valid():
        try:
            ledger_transaction, schedule, line = create_contribution_from_bank_line(
                line,
                form.cleaned_data["contribution_schedule"],
                request.user,
                request=request,
            )
            messages.success(request, f"Contribution created and posted as {ledger_transaction.transaction_reference}.")
            return redirect("bank_line_detail", pk=line.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/bank_line_match_schedule.html", {"page_title": "Create Contribution From Bank Line", "line": line, "form": form, "suggestions": suggestions})


@login_required
def bank_line_ignore(request, pk):
    require_bank_manage(request.user)
    line = get_object_or_404(BankStatementLine, pk=pk)
    form = ScheduleReasonForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            line = ignore_bank_line(line, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Bank line ignored.")
            return redirect("bank_line_detail", pk=line.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/bank_line_reason.html", {"page_title": "Ignore Bank Line", "line": line, "form": form, "action_label": "Ignore"})


@login_required
def bank_line_duplicate(request, pk):
    require_bank_manage(request.user)
    line = get_object_or_404(BankStatementLine.objects.select_related("bank_account"), pk=pk)
    form = BankLineDuplicateForm(request.POST or None, line=line)
    if request.method == "POST" and form.is_valid():
        try:
            line = mark_bank_line_duplicate(
                line,
                form.cleaned_data["duplicate_of"],
                request.user,
                reason=form.cleaned_data["reason"],
                request=request,
            )
            messages.success(request, "Bank line marked duplicate.")
            return redirect("bank_line_detail", pk=line.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/bank_line_duplicate.html", {"page_title": "Mark Duplicate", "line": line, "form": form})


@login_required
def reconciliation_list(request):
    require_bank_view(request.user)
    fund = current_fund_or_404()
    reconciliations = Reconciliation.objects.filter(fund=fund).select_related("bank_account", "prepared_by", "reviewed_by")
    return render(
        request,
        "fund/reconciliation_list.html",
        {
            "page_title": "Reconciliations",
            "reconciliations": reconciliations,
            "can_manage": can_manage_bank_records(request.user),
        },
    )


@login_required
def reconciliation_create(request):
    require_bank_manage(request.user)
    fund = current_fund_or_404()
    form = ReconciliationForm(request.POST or None, fund=fund)
    if request.method == "POST" and form.is_valid():
        reconciliation = create_or_update_reconciliation(
            fund=fund,
            actor=request.user,
            request=request,
            **form.cleaned_data,
        )
        messages.success(request, "Reconciliation prepared.")
        return redirect("reconciliation_detail", pk=reconciliation.pk)
    return render(request, "fund/reconciliation_form.html", {"page_title": "Create Reconciliation", "form": form})


@login_required
def reconciliation_detail(request, pk):
    require_bank_view(request.user)
    reconciliation = get_object_or_404(Reconciliation.objects.select_related("bank_account", "fund", "prepared_by", "reviewed_by"), pk=pk)
    return render(
        request,
        "fund/reconciliation_detail.html",
        {
            "page_title": "Reconciliation",
            "reconciliation": reconciliation,
            "summary": reconciliation_summary(reconciliation),
            "can_manage": can_manage_bank_records(request.user),
            "is_admin": is_founder_admin(request.user),
        },
    )


@login_required
def reconciliation_lines(request, pk):
    require_bank_view(request.user)
    reconciliation = get_object_or_404(Reconciliation.objects.select_related("bank_account"), pk=pk)
    summary = reconciliation_summary(reconciliation)
    return render(
        request,
        "fund/reconciliation_lines.html",
        {
            "page_title": "Reconciliation Line Review",
            "reconciliation": reconciliation,
            "summary": summary,
            "can_manage": can_manage_bank_records(request.user),
        },
    )


@login_required
def reconciliation_mark_reconciled(request, pk):
    require_bank_manage(request.user)
    reconciliation = get_object_or_404(Reconciliation, pk=pk)
    form = ReconciliationActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            reconciliation = mark_reconciliation_reconciled(reconciliation, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Reconciliation marked reconciled.")
            return redirect("reconciliation_detail", pk=reconciliation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reconciliation_action.html", {"page_title": "Mark Reconciled", "reconciliation": reconciliation, "form": form, "action_label": "Mark Reconciled"})


@login_required
def reconciliation_mark_discrepancy(request, pk):
    require_bank_manage(request.user)
    reconciliation = get_object_or_404(Reconciliation, pk=pk)
    form = ReconciliationActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        reason = form.require_reason()
        if form.is_valid():
            try:
                reconciliation = mark_reconciliation_discrepancy(reconciliation, request.user, reason, request=request)
                messages.success(request, "Reconciliation marked as discrepancy.")
                return redirect("reconciliation_detail", pk=reconciliation.pk)
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reconciliation_action.html", {"page_title": "Mark Discrepancy", "reconciliation": reconciliation, "form": form, "action_label": "Mark Discrepancy"})


@login_required
def reconciliation_lock(request, pk):
    reconciliation = get_object_or_404(Reconciliation, pk=pk)
    form = ReconciliationActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        reason = form.require_reason()
        if form.is_valid():
            try:
                reconciliation = lock_reconciliation(reconciliation, request.user, reason, request=request)
                messages.success(request, "Reconciliation locked.")
                return redirect("reconciliation_detail", pk=reconciliation.pk)
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reconciliation_action.html", {"page_title": "Lock Reconciliation", "reconciliation": reconciliation, "form": form, "action_label": "Lock"})


@login_required
def reconciliation_unlock(request, pk):
    reconciliation = get_object_or_404(Reconciliation, pk=pk)
    form = ReconciliationActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        reason = form.require_reason()
        if form.is_valid():
            try:
                reconciliation = unlock_reconciliation(reconciliation, request.user, reason, request=request)
                messages.success(request, "Reconciliation unlocked.")
                return redirect("reconciliation_detail", pk=reconciliation.pk)
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/reconciliation_action.html", {"page_title": "Unlock Reconciliation", "reconciliation": reconciliation, "form": form, "action_label": "Unlock"})


def bank_report_lines(fund, report):
    lines = BankStatementLine.objects.filter(bank_account__fund=fund).select_related("bank_account", "currency", "matched_ledger_transaction")
    if report == "unmatched":
        return lines.filter(match_status=BankStatementLine.MatchStatus.UNMATCHED)
    if report == "matched":
        return lines.filter(match_status__in=[BankStatementLine.MatchStatus.MATCHED_TO_LEDGER, BankStatementLine.MatchStatus.MATCHED_TO_SCHEDULE])
    return lines


@login_required
def bank_reports(request):
    require_bank_view(request.user)
    fund = current_fund_or_404()
    report = request.GET.get("report", "lines")
    if report == "reconciliations":
        reconciliations = Reconciliation.objects.filter(fund=fund).select_related("bank_account")
        if request.GET.get("format") == "csv":
            response = HttpResponse(content_type="text/csv")
            response["Content-Disposition"] = 'attachment; filename="reconciliation-summary-report.csv"'
            writer = csv.writer(response)
            writer.writerow(["bank_account", "year", "month", "status", "closing_bank_balance", "system_cash_balance", "difference"])
            for reconciliation in reconciliations:
                writer.writerow([
                    reconciliation.bank_account.account_name,
                    reconciliation.year,
                    reconciliation.month,
                    reconciliation.status,
                    reconciliation.closing_bank_balance,
                    reconciliation.system_cash_balance,
                    reconciliation.difference,
                ])
            return response
        return render(request, "fund/bank_reports.html", {"page_title": "Bank Reports", "report": report, "reconciliations": reconciliations})

    lines = bank_report_lines(fund, report)
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="bank-{report}-report.csv"'
        writer = csv.writer(response)
        writer.writerow(["date", "account", "description", "reference", "amount", "currency", "balance_after", "match_status", "ledger_reference"])
        for line in lines:
            writer.writerow([
                line.transaction_date,
                line.bank_account.account_name,
                line.description,
                line.reference,
                line.amount,
                line.currency.code,
                line.balance_after,
                line.match_status,
                line.matched_ledger_transaction.transaction_reference if line.matched_ledger_transaction else "",
            ])
        return response
    return render(request, "fund/bank_reports.html", {"page_title": "Bank Reports", "report": report, "lines": lines})


@login_required
def monthly_close_list(request):
    require_month_close_view(request.user)
    fund = current_fund_or_404()
    valuations = MonthlyValuation.objects.filter(fund=fund).select_related("prepared_by", "approved_by")
    return render(
        request,
        "fund/monthly_close_list.html",
        {
            "page_title": "Monthly Close",
            "valuations": valuations,
            "can_prepare": can_prepare_month_close(request.user),
            "can_close": can_close_month(request.user),
        },
    )


@login_required
def monthly_close_prepare(request):
    require_month_close_prepare(request.user)
    fund = current_fund_or_404()
    form = MonthlyValuationPrepareForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            valuation = prepare_monthly_valuation(
                fund,
                form.cleaned_data["year"],
                form.cleaned_data["month"],
                request.user,
                request=request,
            )
            messages.success(request, "Monthly valuation prepared.")
            return redirect("monthly_close_detail", pk=valuation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/monthly_close_prepare.html", {"page_title": "Prepare Monthly Close", "form": form})


@login_required
def monthly_close_detail(request, pk):
    require_month_close_view(request.user)
    valuation = get_object_or_404(MonthlyValuation.objects.select_related("fund", "prepared_by", "reviewed_by", "approved_by"), pk=pk)
    checklist = getattr(valuation, "checklist", None)
    snapshots = valuation.member_snapshots.select_related("member__user")[:25]
    investment_snapshots = valuation.investment_snapshots.select_related("asset", "currency", "valuation")[:25]
    return render(
        request,
        "fund/monthly_close_detail.html",
        {
            "page_title": "Monthly Valuation",
            "valuation": valuation,
            "checklist": checklist,
            "snapshots": snapshots,
            "investment_snapshots": investment_snapshots,
            "can_prepare": can_prepare_month_close(request.user),
            "can_close": can_close_month(request.user),
            "is_admin": is_founder_admin(request.user),
        },
    )


@login_required
def monthly_close_refresh(request, pk):
    require_month_close_prepare(request.user)
    valuation = get_object_or_404(MonthlyValuation, pk=pk)
    if request.method == "POST":
        try:
            valuation = prepare_monthly_valuation(valuation.fund, valuation.year, valuation.month, request.user, request=request)
            messages.success(request, "Monthly valuation refreshed.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("monthly_close_detail", pk=valuation.pk)


@login_required
def monthly_close_checklist(request, pk):
    require_month_close_view(request.user)
    valuation = get_object_or_404(MonthlyValuation.objects.select_related("fund"), pk=pk)
    if getattr(request, "external_pilot_read_only", False):
        checklist = MonthCloseChecklist.objects.filter(monthly_valuation=valuation).first()
        if checklist is None:
            return render(request, "fund/pilot_read_unavailable.html", {"page_title": "Month-Close Checklist", "unavailable_message": "Checklist not yet prepared."})
    elif can_prepare_month_close(request.user):
        checklist = refresh_month_close_checklist(valuation, actor=request.user, request=request)
    else:
        checklist = get_object_or_404(MonthCloseChecklist, monthly_valuation=valuation)
    form = MonthCloseChecklistReviewForm(request.POST or None, checklist=checklist)
    if request.method == "POST":
        require_month_close_prepare(request.user)
        if form.is_valid():
            try:
                checklist = mark_checklist_items_reviewed(
                    valuation,
                    request.user,
                    ledger_reviewed=form.cleaned_data["ledger_reviewed"],
                    audit_log_reviewed=form.cleaned_data["audit_log_reviewed"],
                    notes=form.cleaned_data["notes"],
                    request=request,
                )
                messages.success(request, "Checklist review updated.")
                return redirect("monthly_close_checklist", pk=valuation.pk)
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/monthly_close_checklist.html",
        {
            "page_title": "Close Checklist",
            "valuation": valuation,
            "checklist": checklist,
            "form": form,
            "can_prepare": can_prepare_month_close(request.user),
        },
    )


@login_required
def monthly_close_snapshots(request, pk):
    require_month_close_view(request.user)
    valuation = get_object_or_404(MonthlyValuation.objects.select_related("fund"), pk=pk)
    snapshots = valuation.member_snapshots.select_related("member__user", "fund")
    return render(
        request,
        "fund/monthly_close_snapshots.html",
        {
            "page_title": "Member Snapshots",
            "valuation": valuation,
            "snapshots": snapshots,
        },
    )


@login_required
def member_snapshot_detail(request, pk):
    snapshot = get_object_or_404(MemberMonthlySnapshot.objects.select_related("member__user", "fund", "monthly_valuation"), pk=pk)
    profile = user_profile(request.user)
    if not can_view_month_close(request.user):
        if snapshot.monthly_valuation.close_status != MonthlyValuation.CloseStatus.CLOSED or snapshot.member_id != getattr(profile, "id", None):
            raise PermissionDenied("You can only view your own closed monthly snapshots.")
    return render(
        request,
        "fund/member_snapshot_detail.html",
        {
            "page_title": "Member Monthly Snapshot",
            "snapshot": snapshot,
        },
    )


@login_required
def monthly_close_ready(request, pk):
    require_month_close_prepare(request.user)
    valuation = get_object_or_404(MonthlyValuation, pk=pk)
    if request.method == "POST":
        try:
            valuation = mark_month_ready_for_review(valuation, request.user, request=request)
            messages.success(request, "Monthly valuation marked ready for review.")
            return redirect("monthly_close_detail", pk=valuation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/monthly_close_action.html", {"page_title": "Mark Ready", "valuation": valuation, "action_label": "Mark Ready", "form": None})


@login_required
def monthly_close_close(request, pk):
    if not can_close_month(request.user):
        raise PermissionDenied("Only a Founder Admin can close a month.")
    valuation = get_object_or_404(MonthlyValuation.objects.select_related("fund"), pk=pk)
    checklist = getattr(valuation, "checklist", None)
    show_override = not checklist.is_clean if checklist else True
    form = MonthCloseActionForm(request.POST or None, show_override=show_override)
    if request.method == "POST" and form.is_valid():
        try:
            valuation = close_month(
                valuation,
                request.user,
                reason=form.cleaned_data.get("reason"),
                override=form.cleaned_data.get("override", False),
                request=request,
            )
            messages.success(request, "Month closed.")
            return redirect("monthly_close_detail", pk=valuation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/monthly_close_action.html", {"page_title": "Close Month", "valuation": valuation, "action_label": "Close Month", "form": form})


@login_required
def monthly_close_reopen(request, pk):
    if not is_founder_admin(request.user):
        raise PermissionDenied("Only a Founder Admin can reopen a month.")
    valuation = get_object_or_404(MonthlyValuation, pk=pk)
    form = MonthCloseActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            valuation = reopen_month(valuation, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Month reopened.")
            return redirect("monthly_close_detail", pk=valuation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/monthly_close_action.html", {"page_title": "Reopen Month", "valuation": valuation, "action_label": "Reopen Month", "form": form})


@login_required
def monthly_close_cancel(request, pk):
    if not is_founder_admin(request.user):
        raise PermissionDenied("Only a Founder Admin can cancel a monthly valuation.")
    valuation = get_object_or_404(MonthlyValuation, pk=pk)
    form = MonthCloseActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            valuation = cancel_monthly_valuation(valuation, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Monthly valuation cancelled.")
            return redirect("monthly_close_detail", pk=valuation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/monthly_close_action.html", {"page_title": "Cancel Valuation", "valuation": valuation, "action_label": "Cancel Valuation", "form": form})


@login_required
def my_monthly_snapshots(request):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    snapshots = MemberMonthlySnapshot.objects.filter(
        fund=fund,
        member=profile,
        monthly_valuation__close_status=MonthlyValuation.CloseStatus.CLOSED,
    ).select_related("monthly_valuation").order_by("-year", "-month")
    return render(
        request,
        "fund/my_monthly_snapshots.html",
        {
            "page_title": "My Monthly Snapshots",
            "snapshots": snapshots,
        },
    )


def can_view_statement_for_user(user, statement):
    if can_view_all_statements(user):
        return True
    profile = user_profile(user)
    return (
        profile is not None
        and statement.member_id == profile.id
        and statement.status == MemberMonthlyStatement.Status.PUBLISHED
    )


def apply_statement_filters(queryset, form):
    if not form.is_valid():
        return queryset
    data = form.cleaned_data
    if data.get("year"):
        queryset = queryset.filter(year=data["year"])
    if data.get("month"):
        queryset = queryset.filter(month=data["month"])
    if data.get("member"):
        queryset = queryset.filter(member__user__email__icontains=data["member"])
    if data.get("status"):
        queryset = queryset.filter(status=data["status"])
    return queryset


@login_required
def statement_list(request):
    if not can_view_all_statements(request.user):
        return redirect("my_statements")
    fund = current_fund_or_404()
    form = StatementFilterForm(request.GET or None)
    statements = MemberMonthlyStatement.objects.filter(fund=fund).select_related(
        "member__user",
        "fund__base_currency",
        "monthly_valuation",
        "generated_by",
        "published_by",
    )
    statements = apply_statement_filters(statements, form)
    latest_closed_valuation = get_latest_closed_valuation(fund)
    return render(
        request,
        "fund/statement_list.html",
        {
            "page_title": "Member Statements",
            "statements": statements,
            "filter_form": form,
            "latest_closed_valuation": latest_closed_valuation,
            "can_manage": can_manage_statements(request.user),
            "can_publish": can_publish_statements(request.user),
            "can_void": can_void_statements(request.user),
        },
    )


@login_required
def statement_generate(request):
    require_statement_manage(request.user)
    fund = current_fund_or_404()
    form = StatementGenerateForm(request.POST or None, fund=fund)
    if request.method == "POST" and form.is_valid():
        valuation = form.cleaned_data["monthly_valuation"]
        try:
            statements = generate_statements_for_month(valuation, request.user, request=request)
            messages.success(request, f"Generated {len(statements)} member statement(s).")
            return redirect("statement_month", valuation_id=valuation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/statement_generate.html", {"page_title": "Generate Statements", "form": form})


@login_required
def statement_month(request, valuation_id):
    require_statement_view(request.user)
    valuation = get_object_or_404(MonthlyValuation.objects.select_related("fund", "fund__base_currency"), pk=valuation_id)
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "generate":
                require_statement_manage(request.user)
                statements = generate_statements_for_month(valuation, request.user, request=request)
                messages.success(request, f"Generated {len(statements)} member statement(s).")
            elif action == "publish":
                if not can_publish_statements(request.user):
                    raise PermissionDenied("You do not have permission to publish statements.")
                statements = publish_statements_for_month(valuation, request.user, request=request)
                messages.success(request, f"Published {len(statements)} member statement(s).")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
        return redirect("statement_month", valuation_id=valuation.pk)
    statements = MemberMonthlyStatement.objects.filter(monthly_valuation=valuation).select_related(
        "member__user",
        "fund__base_currency",
        "generated_by",
        "published_by",
        "voided_by",
    )
    snapshot_count = valuation.member_snapshots.count()
    return render(
        request,
        "fund/statement_month.html",
        {
            "page_title": "Statement Month",
            "valuation": valuation,
            "statements": statements,
            "snapshot_count": snapshot_count,
            "can_manage": can_manage_statements(request.user),
            "can_publish": can_publish_statements(request.user),
            "can_void": can_void_statements(request.user),
        },
    )


@login_required
def statement_detail(request, pk):
    statement = get_object_or_404(
        MemberMonthlyStatement.objects.select_related(
            "member__user",
            "fund__base_currency",
            "monthly_valuation",
            "member_snapshot",
            "generated_by",
            "published_by",
            "voided_by",
        ),
        pk=pk,
    )
    if not can_view_statement_for_user(request.user, statement):
        raise PermissionDenied("You do not have permission to view this statement.")
    return render(
        request,
        "fund/statement_detail.html",
        {
            "page_title": statement.statement_reference,
            "statement": statement,
            "statement_context": get_statement_context(statement),
            "can_publish": can_publish_statements(request.user) and statement.status != MemberMonthlyStatement.Status.PUBLISHED,
            "can_void": can_void_statements(request.user) and statement.status != MemberMonthlyStatement.Status.VOIDED,
            "can_regenerate": can_void_statements(request.user),
        },
    )


def _serve_statement_pdf(request, statement, member_download=False):
    if not statement.pdf_file:
        if getattr(request, "external_pilot_read_only", False):
            raise PermissionDenied("PDF generation is unavailable during the read-only external pilot.")
        if can_manage_statements(request.user) and statement.status != MemberMonthlyStatement.Status.PUBLISHED:
            statement = save_statement_pdf(statement, actor=request.user, request=request)
        else:
            raise ValidationError("No PDF file has been generated for this statement.")
    action = "statement downloaded by member" if member_download else "statement downloaded by admin/auditor"
    write_audit_log(action, statement, actor=request.user, request=request)
    statement.pdf_file.open("rb")
    response = HttpResponse(statement.pdf_file.read(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{statement.statement_reference}.pdf"'
    statement.pdf_file.close()
    return response


@login_required
def statement_download(request, pk):
    statement = get_object_or_404(
        MemberMonthlyStatement.objects.select_related("member__user", "fund__base_currency", "monthly_valuation"),
        pk=pk,
    )
    if not can_view_statement_for_user(request.user, statement):
        raise PermissionDenied("You do not have permission to download this statement.")
    return _serve_statement_pdf(request, statement, member_download=not can_view_all_statements(request.user))


@login_required
def statement_publish(request, pk):
    if not can_publish_statements(request.user):
        raise PermissionDenied("You do not have permission to publish member statements.")
    statement = get_object_or_404(MemberMonthlyStatement.objects.select_related("member__user", "fund", "monthly_valuation"), pk=pk)
    form = StatementActionReasonForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            statement = publish_statement(statement, request.user, request=request)
            messages.success(request, "Statement published.")
            return redirect("statement_detail", pk=statement.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/statement_action.html",
        {"page_title": "Publish Statement", "statement": statement, "form": form, "action_label": "Publish"},
    )


@login_required
def statement_void(request, pk):
    if not can_void_statements(request.user):
        raise PermissionDenied("Only a Founder Admin can void member statements.")
    statement = get_object_or_404(MemberMonthlyStatement.objects.select_related("member__user", "fund", "monthly_valuation"), pk=pk)
    form = StatementActionReasonForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            statement = void_statement(statement, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Statement voided.")
            return redirect("statement_detail", pk=statement.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/statement_action.html",
        {"page_title": "Void Statement", "statement": statement, "form": form, "action_label": "Void"},
    )


@login_required
def statement_regenerate(request, pk):
    if not can_void_statements(request.user):
        raise PermissionDenied("Only a Founder Admin can regenerate member statements.")
    statement = get_object_or_404(MemberMonthlyStatement.objects.select_related("member__user", "fund", "monthly_valuation"), pk=pk)
    form = StatementActionReasonForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            new_statement = regenerate_statement(statement, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Statement regenerated.")
            return redirect("statement_detail", pk=new_statement.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/statement_action.html",
        {"page_title": "Regenerate Statement", "statement": statement, "form": form, "action_label": "Regenerate"},
    )


@login_required
def my_statements(request):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    statements = get_member_statement_history(profile, fund).filter(status=MemberMonthlyStatement.Status.PUBLISHED)
    return render(
        request,
        "fund/my_statements.html",
        {
            "page_title": "My Statements",
            "statements": statements,
        },
    )


@login_required
def my_statement_detail(request, pk):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    statement = get_object_or_404(
        MemberMonthlyStatement.objects.select_related("member__user", "fund__base_currency", "monthly_valuation"),
        pk=pk,
        fund=fund,
        member=profile,
        status=MemberMonthlyStatement.Status.PUBLISHED,
    )
    return render(
        request,
        "fund/statement_detail.html",
        {
            "page_title": statement.statement_reference,
            "statement": statement,
            "statement_context": get_statement_context(statement),
            "is_member_statement": True,
            "can_publish": False,
            "can_void": False,
            "can_regenerate": False,
        },
    )


@login_required
def my_statement_download(request, pk):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    statement = get_object_or_404(
        MemberMonthlyStatement.objects.select_related("member__user", "fund__base_currency", "monthly_valuation"),
        pk=pk,
        fund=fund,
        member=profile,
        status=MemberMonthlyStatement.Status.PUBLISHED,
    )
    return _serve_statement_pdf(request, statement, member_download=True)


@login_required
def statement_reports(request):
    require_statement_view(request.user)
    fund = current_fund_or_404()
    report = request.GET.get("report", "status")
    statements = MemberMonthlyStatement.objects.filter(fund=fund).select_related("member__user", "fund__base_currency", "monthly_valuation")
    if report == "published":
        statements = statements.filter(status=MemberMonthlyStatement.Status.PUBLISHED)
    elif report == "voided":
        statements = statements.filter(status=MemberMonthlyStatement.Status.VOIDED)
    elif report == "history":
        statements = statements.order_by("member__membership_number", "-year", "-month", "-statement_version")
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="statements-{report}-report.csv"'
        writer = csv.writer(response)
        writer.writerow(["reference", "member", "month", "version", "status", "closing_value", "unit_price", "generated_at", "published_at", "voided_at", "void_reason"])
        for statement in statements:
            writer.writerow(
                [
                    statement.statement_reference,
                    statement.member.user.email,
                    f"{statement.year}-{statement.month:02d}",
                    statement.statement_version,
                    statement.status,
                    statement.closing_value,
                    statement.unit_price,
                    statement.generated_at,
                    statement.published_at,
                    statement.voided_at,
                    statement.void_reason or "",
                ]
            )
        latest = statements.first() or fund
        write_audit_log("statement report exported", latest, actor=request.user, reason=report, request=request)
        return response
    return render(
        request,
        "fund/statement_reports.html",
        {
            "page_title": "Statement Reports",
            "report": report,
            "statements": statements[:100],
        },
    )


def can_view_withdrawal_for_user(user, withdrawal_request):
    if can_view_all_withdrawals(user):
        return True
    profile = user_profile(user)
    return profile is not None and withdrawal_request.member_id == profile.id


def apply_withdrawal_filters(queryset, form):
    if not form.is_valid():
        return queryset
    data = form.cleaned_data
    if data.get("status"):
        queryset = queryset.filter(status=data["status"])
    if data.get("request_type"):
        queryset = queryset.filter(request_type=data["request_type"])
    if data.get("member"):
        queryset = queryset.filter(member__user__email__icontains=data["member"])
    if data.get("date_from"):
        queryset = queryset.filter(created_at__date__gte=data["date_from"])
    if data.get("date_to"):
        queryset = queryset.filter(created_at__date__lte=data["date_to"])
    return queryset


def redirect_withdrawal_detail(request, withdrawal_request):
    if can_view_all_withdrawals(request.user):
        return redirect("withdrawal_detail", pk=withdrawal_request.pk)
    return redirect("my_withdrawal_detail", pk=withdrawal_request.pk)


@login_required
def withdrawal_list(request):
    if not can_view_all_withdrawals(request.user):
        return redirect("my_withdrawals")
    fund = current_fund_or_404()
    form = WithdrawalFilterForm(request.GET or None)
    withdrawals = WithdrawalRequest.objects.filter(fund=fund).select_related(
        "member__user",
        "fund__base_currency",
        "latest_closed_valuation",
        "member_snapshot",
    )
    withdrawals = apply_withdrawal_filters(withdrawals, form)
    return render(
        request,
        "fund/withdrawal_list.html",
        {
            "page_title": "Withdrawal Requests",
            "withdrawals": withdrawals,
            "filter_form": form,
            "can_create": can_view_all_withdrawals(request.user),
            "can_policy": can_edit_withdrawal_policy(request.user),
        },
    )


@login_required
def withdrawal_create(request):
    require_withdrawal_view(request.user)
    fund = current_fund_or_404()
    form = WithdrawalRequestForm(request.POST or None, fund=fund, include_member=True)
    if request.method == "POST" and form.is_valid():
        try:
            withdrawal_request = create_withdrawal_request(
                form.cleaned_data["member"],
                fund,
                form.cleaned_data["request_type"],
                form.cleaned_data["reason"],
                requested_amount=form.cleaned_data.get("requested_amount"),
                requested_percentage=form.cleaned_data.get("requested_percentage"),
                actor=request.user,
                member_notes=form.cleaned_data.get("member_notes", ""),
                request=request,
            )
            messages.success(request, "Withdrawal request created.")
            return redirect("withdrawal_detail", pk=withdrawal_request.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/withdrawal_form.html", {"page_title": "Create Withdrawal Request", "form": form})


@login_required
def withdrawal_detail(request, pk):
    withdrawal_request = get_object_or_404(
        WithdrawalRequest.objects.select_related(
            "member__user",
            "fund__base_currency",
            "latest_closed_valuation",
            "member_snapshot",
            "reviewed_by",
            "approved_by",
            "rejected_by",
            "cancelled_by",
        ),
        pk=pk,
    )
    if not can_view_withdrawal_for_user(request.user, withdrawal_request):
        raise PermissionDenied("You do not have permission to view this withdrawal request.")
    decisions = withdrawal_request.decisions.select_related("actor")
    return render(
        request,
        "fund/withdrawal_detail.html",
        {
            "page_title": withdrawal_request.request_reference,
            "withdrawal": withdrawal_request,
            "decisions": decisions,
            "is_member_withdrawal": not can_view_all_withdrawals(request.user),
            "can_review": can_financially_review_withdrawals(request.user),
            "can_approve": can_approve_withdrawals(request.user),
            "can_request_info": can_view_all_withdrawals(request.user) and not is_auditor(request.user),
            "can_refresh": can_financially_review_withdrawals(request.user),
        },
    )


@login_required
def withdrawal_submit(request, pk):
    withdrawal_request = get_object_or_404(WithdrawalRequest.objects.select_related("member__user", "fund"), pk=pk)
    if not can_view_withdrawal_for_user(request.user, withdrawal_request):
        raise PermissionDenied("You do not have permission to submit this withdrawal request.")
    form = WithdrawalActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            withdrawal_request = submit_withdrawal_request(withdrawal_request, request.user, request=request)
            messages.success(request, "Withdrawal request submitted.")
            return redirect_withdrawal_detail(request, withdrawal_request)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/withdrawal_action.html",
        {"page_title": "Submit Withdrawal", "withdrawal": withdrawal_request, "form": form, "action_label": "Submit"},
    )


@login_required
def withdrawal_cancel(request, pk):
    withdrawal_request = get_object_or_404(WithdrawalRequest.objects.select_related("member__user", "fund"), pk=pk)
    if not can_view_withdrawal_for_user(request.user, withdrawal_request):
        raise PermissionDenied("You do not have permission to cancel this withdrawal request.")
    form = WithdrawalActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            withdrawal_request = cancel_withdrawal_request(withdrawal_request, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Withdrawal request cancelled.")
            return redirect_withdrawal_detail(request, withdrawal_request)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/withdrawal_action.html",
        {"page_title": "Cancel Withdrawal", "withdrawal": withdrawal_request, "form": form, "action_label": "Cancel"},
    )


@login_required
def withdrawal_review(request, pk):
    require_withdrawal_financial_review(request.user)
    withdrawal_request = get_object_or_404(WithdrawalRequest.objects.select_related("member__user", "fund"), pk=pk)
    form = WithdrawalActionForm(request.POST or None, show_liquidity=True)
    if request.method == "POST" and form.is_valid():
        try:
            withdrawal_request = mark_withdrawal_under_review(
                withdrawal_request,
                request.user,
                liquidity_status=form.cleaned_data.get("liquidity_status") or None,
                notes=form.cleaned_data.get("notes", ""),
                request=request,
            )
            messages.success(request, "Withdrawal request marked under review.")
            return redirect("withdrawal_detail", pk=withdrawal_request.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/withdrawal_action.html",
        {"page_title": "Mark Under Review", "withdrawal": withdrawal_request, "form": form, "action_label": "Mark Under Review"},
    )


@login_required
def withdrawal_request_info(request, pk):
    if not can_review_withdrawals(request.user) or is_auditor(request.user):
        raise PermissionDenied("You do not have permission to request withdrawal information.")
    withdrawal_request = get_object_or_404(WithdrawalRequest.objects.select_related("member__user", "fund"), pk=pk)
    form = WithdrawalActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            withdrawal_request = request_withdrawal_info(withdrawal_request, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "More information requested.")
            return redirect("withdrawal_detail", pk=withdrawal_request.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/withdrawal_action.html",
        {"page_title": "Request More Info", "withdrawal": withdrawal_request, "form": form, "action_label": "Request Info"},
    )


@login_required
def withdrawal_approve(request, pk):
    if not can_approve_withdrawals(request.user):
        raise PermissionDenied("Only a Founder Admin can approve withdrawal requests.")
    withdrawal_request = get_object_or_404(WithdrawalRequest.objects.select_related("member__user", "fund"), pk=pk)
    form = WithdrawalActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            withdrawal_request = approve_withdrawal_request(withdrawal_request, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Withdrawal request approved.")
            return redirect("withdrawal_detail", pk=withdrawal_request.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/withdrawal_action.html",
        {"page_title": "Approve Withdrawal", "withdrawal": withdrawal_request, "form": form, "action_label": "Approve"},
    )


@login_required
def withdrawal_reject(request, pk):
    if not can_approve_withdrawals(request.user):
        raise PermissionDenied("Only a Founder Admin can reject withdrawal requests.")
    withdrawal_request = get_object_or_404(WithdrawalRequest.objects.select_related("member__user", "fund"), pk=pk)
    form = WithdrawalActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            withdrawal_request = reject_withdrawal_request(withdrawal_request, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Withdrawal request rejected.")
            return redirect("withdrawal_detail", pk=withdrawal_request.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/withdrawal_action.html",
        {"page_title": "Reject Withdrawal", "withdrawal": withdrawal_request, "form": form, "action_label": "Reject"},
    )


@login_required
def withdrawal_refresh_estimate(request, pk):
    require_withdrawal_financial_review(request.user)
    withdrawal_request = get_object_or_404(WithdrawalRequest.objects.select_related("member__user", "fund"), pk=pk)
    form = WithdrawalActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            withdrawal_request = refresh_withdrawal_estimate(withdrawal_request, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Withdrawal estimate refreshed.")
            return redirect("withdrawal_detail", pk=withdrawal_request.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/withdrawal_action.html",
        {"page_title": "Refresh Estimate", "withdrawal": withdrawal_request, "form": form, "action_label": "Refresh Estimate"},
    )


@login_required
def withdrawal_payout_pending(request, pk):
    if not can_approve_withdrawals(request.user):
        raise PermissionDenied("Only a Founder Admin can mark withdrawals payout pending.")
    withdrawal_request = get_object_or_404(WithdrawalRequest.objects.select_related("member__user", "fund"), pk=pk)
    form = WithdrawalActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            withdrawal_request = mark_withdrawal_payout_pending(withdrawal_request, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Withdrawal request marked payout pending placeholder.")
            return redirect("withdrawal_detail", pk=withdrawal_request.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/withdrawal_action.html",
        {"page_title": "Mark Payout Pending", "withdrawal": withdrawal_request, "form": form, "action_label": "Mark Payout Pending"},
    )


@login_required
def my_withdrawals(request):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    withdrawals = get_member_withdrawal_history(profile, fund)
    return render(
        request,
        "fund/my_withdrawals.html",
        {
            "page_title": "My Withdrawals",
            "withdrawals": withdrawals,
        },
    )


@login_required
def my_withdrawal_create(request):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    form = WithdrawalRequestForm(request.POST or None, fund=fund)
    if request.method == "POST" and form.is_valid():
        try:
            withdrawal_request = create_withdrawal_request(
                profile,
                fund,
                form.cleaned_data["request_type"],
                form.cleaned_data["reason"],
                requested_amount=form.cleaned_data.get("requested_amount"),
                requested_percentage=form.cleaned_data.get("requested_percentage"),
                actor=request.user,
                member_notes=form.cleaned_data.get("member_notes", ""),
                request=request,
            )
            messages.success(request, "Withdrawal request created.")
            return redirect("my_withdrawal_detail", pk=withdrawal_request.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/withdrawal_form.html", {"page_title": "Create Withdrawal Request", "form": form, "is_member_form": True})


@login_required
def my_withdrawal_detail(request, pk):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    withdrawal_request = get_object_or_404(
        WithdrawalRequest.objects.select_related("member__user", "fund__base_currency", "latest_closed_valuation", "member_snapshot"),
        pk=pk,
        fund=fund,
        member=profile,
    )
    return render(
        request,
        "fund/withdrawal_detail.html",
        {
            "page_title": withdrawal_request.request_reference,
            "withdrawal": withdrawal_request,
            "decisions": withdrawal_request.decisions.select_related("actor"),
            "is_member_withdrawal": True,
            "can_review": False,
            "can_approve": False,
            "can_request_info": False,
            "can_refresh": False,
        },
    )


@login_required
def withdrawal_policy(request):
    if not can_edit_withdrawal_policy(request.user):
        raise PermissionDenied("Only a Founder Admin can edit withdrawal policy settings.")
    fund = current_fund_or_404()
    policy = get_withdrawal_policy(fund)
    form = WithdrawalPolicyForm(request.POST or None, instance=policy)
    if request.method == "POST" and form.is_valid():
        try:
            policy = update_withdrawal_policy(policy, request.user, request=request, **form.cleaned_data)
            messages.success(request, "Withdrawal policy updated.")
            return redirect("withdrawal_policy")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/withdrawal_policy.html", {"page_title": "Withdrawal Policy", "form": form, "policy": policy})


@login_required
def withdrawal_reports(request):
    require_withdrawal_view(request.user)
    fund = current_fund_or_404()
    report = request.GET.get("report", "requests")
    withdrawals = WithdrawalRequest.objects.filter(fund=fund).select_related("member__user", "fund__base_currency", "latest_closed_valuation")
    decisions = WithdrawalDecision.objects.filter(withdrawal_request__fund=fund).select_related("withdrawal_request", "actor")
    if report == "pending":
        withdrawals = withdrawals.filter(status__in=[WithdrawalRequest.Status.SUBMITTED, WithdrawalRequest.Status.UNDER_REVIEW, WithdrawalRequest.Status.INFO_REQUESTED])
    elif report == "approved":
        withdrawals = withdrawals.filter(status__in=[WithdrawalRequest.Status.APPROVED, WithdrawalRequest.Status.PAYOUT_PENDING])
    elif report == "basis":
        withdrawals = withdrawals.order_by("-valuation_year", "-valuation_month", "member__membership_number")
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="withdrawals-{report}-report.csv"'
        writer = csv.writer(response)
        if report == "decisions":
            writer.writerow(["request", "decision", "actor", "previous_status", "new_status", "reason", "date"])
            for decision in decisions:
                writer.writerow([
                    decision.withdrawal_request.request_reference,
                    decision.decision_type,
                    decision.actor.email if decision.actor else "",
                    decision.previous_status,
                    decision.new_status,
                    decision.reason,
                    decision.decision_date,
                ])
        else:
            writer.writerow(["reference", "member", "type", "status", "requested_amount", "requested_percentage", "valuation", "unit_price", "member_units", "member_value", "estimated_payout", "liquidity"])
            for withdrawal_request in withdrawals:
                writer.writerow([
                    withdrawal_request.request_reference,
                    withdrawal_request.member.user.email,
                    withdrawal_request.request_type,
                    withdrawal_request.status,
                    withdrawal_request.requested_amount,
                    withdrawal_request.requested_percentage,
                    f"{withdrawal_request.valuation_year or ''}-{withdrawal_request.valuation_month or ''}",
                    withdrawal_request.unit_price_used,
                    withdrawal_request.member_units_at_valuation,
                    withdrawal_request.member_value_at_valuation,
                    withdrawal_request.estimated_payout,
                    withdrawal_request.liquidity_status,
                ])
        latest = withdrawals.first() or fund
        write_audit_log("withdrawal report exported", latest, actor=request.user, reason=report, request=request)
        return response
    return render(
        request,
        "fund/withdrawal_reports.html",
        {
            "page_title": "Withdrawal Reports",
            "report": report,
            "withdrawals": withdrawals[:100],
            "decisions": decisions[:100],
        },
    )


def can_view_execution_for_user(user, execution):
    if can_view_all_withdrawal_executions(user):
        return True
    profile = user_profile(user)
    return profile is not None and execution.member_id == profile.id


def execution_queryset_for_user(user, fund):
    queryset = WithdrawalExecution.objects.filter(fund=fund).select_related(
        "withdrawal_request",
        "member__user",
        "fund__base_currency",
        "monthly_valuation",
        "member_snapshot",
        "linked_ledger_transaction",
        "linked_reversal_transaction",
    )
    if can_view_all_withdrawal_executions(user):
        return queryset
    profile = user_profile(user)
    if profile is None:
        return queryset.none()
    return queryset.filter(member=profile)


def redirect_execution_detail(request, execution):
    if can_view_all_withdrawal_executions(request.user):
        return redirect("withdrawal_execution_detail", pk=execution.pk)
    return redirect("my_withdrawal_execution_detail", pk=execution.pk)


def execution_action_response(request, execution, form, action_label):
    return render(
        request,
        "fund/withdrawal_execution_action.html",
        {
            "page_title": action_label,
            "execution": execution,
            "form": form,
            "action_label": action_label,
        },
    )


@login_required
def withdrawal_execution_list(request):
    if not can_view_all_withdrawal_executions(request.user):
        return redirect("my_withdrawal_executions")
    fund = current_fund_or_404()
    status = request.GET.get("status", "")
    executions = execution_queryset_for_user(request.user, fund)
    if status:
        executions = executions.filter(status=status)
    return render(
        request,
        "fund/withdrawal_execution_list.html",
        {
            "page_title": "Withdrawal Executions",
            "executions": executions[:100],
            "status": status,
            "status_choices": WithdrawalExecution.Status.choices,
            "can_policy": can_edit_withdrawal_execution_policy(request.user),
            "can_prepare": can_prepare_withdrawal_execution(request.user),
        },
    )


@login_required
def withdrawal_execution_new(request, withdrawal_request_id):
    if not can_prepare_withdrawal_execution(request.user):
        raise PermissionDenied("You do not have permission to prepare withdrawal executions.")
    fund = current_fund_or_404()
    withdrawal_request = get_object_or_404(
        WithdrawalRequest.objects.select_related("member__user", "fund__base_currency"),
        pk=withdrawal_request_id,
        fund=fund,
    )
    form = WithdrawalExecutionCreateForm(request.POST or None, fund=fund, withdrawal_request=withdrawal_request)
    if request.method == "POST" and form.is_valid():
        try:
            execution = create_withdrawal_execution(
                withdrawal_request,
                request.user,
                execution_type=form.cleaned_data["execution_type"],
                valuation_basis=form.cleaned_data["valuation_basis"],
                monthly_valuation=form.cleaned_data.get("monthly_valuation"),
                units_to_redeem=form.cleaned_data.get("units_to_redeem"),
                fees_or_penalties=form.cleaned_data.get("fees_or_penalties") or Decimal("0.00"),
                calculation_notes=form.cleaned_data.get("calculation_notes", ""),
                notes=form.cleaned_data.get("notes", ""),
                linked_governance_decision=form.cleaned_data.get("linked_governance_decision"),
                request=request,
            )
            messages.success(request, "Withdrawal execution created.")
            return redirect("withdrawal_execution_detail", pk=execution.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/withdrawal_execution_form.html",
        {
            "page_title": "Create Withdrawal Execution",
            "form": form,
            "withdrawal": withdrawal_request,
        },
    )


@login_required
def withdrawal_execution_detail(request, pk):
    fund = current_fund_or_404()
    execution = get_object_or_404(execution_queryset_for_user(request.user, fund), pk=pk)
    if not can_view_execution_for_user(request.user, execution):
        raise PermissionDenied("You do not have permission to view this withdrawal execution.")
    decisions = execution.decisions.select_related("actor", "linked_governance_decision")
    evidence = execution.payment_evidence.select_related("uploaded_by", "verified_by", "currency")
    precondition_failures = []
    if can_execute_withdrawal_execution(request.user) and execution.status in {
        WithdrawalExecution.Status.APPROVED_FOR_EXECUTION,
        WithdrawalExecution.Status.PENDING_FINAL_REVIEW,
    }:
        precondition_failures = validate_withdrawal_execution_preconditions(execution, actor=request.user)
    return render(
        request,
        "fund/withdrawal_execution_detail.html",
        {
            "page_title": execution.execution_reference,
            "execution": execution,
            "decisions": decisions,
            "evidence_items": evidence,
            "precondition_failures": precondition_failures,
            "is_member_execution": not can_view_all_withdrawal_executions(request.user),
            "can_review": can_review_withdrawal_execution(request.user),
            "can_approve": can_approve_withdrawal_execution(request.user),
            "can_execute": can_execute_withdrawal_execution(request.user),
            "can_upload_evidence": can_upload_withdrawal_payment_evidence(request.user),
            "can_verify_evidence": can_verify_withdrawal_payment_evidence(request.user),
            "can_reverse": can_reverse_withdrawal_execution(request.user),
        },
    )


@login_required
def withdrawal_execution_refresh(request, pk):
    if not can_prepare_withdrawal_execution(request.user):
        raise PermissionDenied("You do not have permission to refresh withdrawal executions.")
    execution = get_object_or_404(WithdrawalExecution.objects.select_related("withdrawal_request", "fund__base_currency", "member__user"), pk=pk)
    form = WithdrawalExecutionActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            execution = refresh_withdrawal_execution_calculation(
                execution,
                request.user,
                reason=form.cleaned_data["reason"],
                linked_governance_decision=form.cleaned_data.get("linked_governance_decision"),
                request=request,
            )
            messages.success(request, "Withdrawal execution calculation refreshed.")
            return redirect("withdrawal_execution_detail", pk=execution.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return execution_action_response(request, execution, form, "Refresh Calculation")


@login_required
def withdrawal_execution_review(request, pk):
    if not can_review_withdrawal_execution(request.user):
        raise PermissionDenied("You do not have permission to review withdrawal executions.")
    execution = get_object_or_404(WithdrawalExecution.objects.select_related("member__user"), pk=pk)
    form = WithdrawalExecutionActionForm(request.POST or None, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            execution = review_withdrawal_execution(execution, request.user, notes=form.cleaned_data.get("notes", ""), request=request)
            messages.success(request, "Withdrawal execution reviewed.")
            return redirect("withdrawal_execution_detail", pk=execution.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return execution_action_response(request, execution, form, "Review Execution")


@login_required
def withdrawal_execution_approve(request, pk):
    if not can_approve_withdrawal_execution(request.user):
        raise PermissionDenied("Only a Founder Admin can approve withdrawal execution.")
    execution = get_object_or_404(WithdrawalExecution.objects.select_related("member__user"), pk=pk)
    form = WithdrawalExecutionActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            execution = approve_withdrawal_execution(
                execution,
                request.user,
                form.cleaned_data["reason"],
                linked_governance_decision=form.cleaned_data.get("linked_governance_decision"),
                request=request,
            )
            messages.success(request, "Withdrawal execution approved.")
            return redirect("withdrawal_execution_detail", pk=execution.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return execution_action_response(request, execution, form, "Approve Execution")


@login_required
def withdrawal_execution_execute(request, pk):
    if not can_execute_withdrawal_execution(request.user):
        raise PermissionDenied("You do not have permission to execute withdrawal redemptions.")
    execution = get_object_or_404(WithdrawalExecution.objects.select_related("member__user"), pk=pk)
    form = WithdrawalExecutionActionForm(request.POST or None, require_reason=True, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            execution = execute_withdrawal_redemption(execution, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Withdrawal redemption executed. Record payment evidence after the off-system payment is made.")
            return redirect("withdrawal_execution_detail", pk=execution.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return execution_action_response(request, execution, form, "Execute Redemption")


@login_required
def withdrawal_execution_evidence_upload(request, pk):
    if not can_upload_withdrawal_payment_evidence(request.user):
        raise PermissionDenied("You do not have permission to upload withdrawal payment evidence.")
    execution = get_object_or_404(WithdrawalExecution.objects.select_related("member__user", "currency"), pk=pk)
    form = WithdrawalPaymentEvidenceForm(request.POST or None, request.FILES or None, execution=execution)
    if request.method == "POST" and form.is_valid():
        try:
            upload_withdrawal_payment_evidence(
                execution,
                request.user,
                evidence_type=form.cleaned_data["evidence_type"],
                file=form.cleaned_data.get("file"),
                amount=form.cleaned_data["amount"],
                currency=form.cleaned_data["currency"],
                payment_date=form.cleaned_data["payment_date"],
                bank_reference=form.cleaned_data.get("bank_reference", ""),
                payee_name=form.cleaned_data.get("payee_name", ""),
                payee_account_reference=form.cleaned_data.get("payee_account_reference", ""),
                notes=form.cleaned_data.get("notes", ""),
                request=request,
            )
            messages.success(request, "Payment evidence uploaded.")
            return redirect("withdrawal_execution_detail", pk=execution.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/withdrawal_payment_evidence_form.html",
        {"page_title": "Upload Payment Evidence", "form": form, "execution": execution},
    )


@login_required
def withdrawal_execution_evidence_verify(request, pk):
    if not can_verify_withdrawal_payment_evidence(request.user):
        raise PermissionDenied("You do not have permission to verify withdrawal payment evidence.")
    evidence = get_object_or_404(WithdrawalPaymentEvidence.objects.select_related("execution__member__user"), pk=pk)
    form = WithdrawalExecutionActionForm(request.POST or None, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            verify_withdrawal_payment_evidence(evidence, request.user, notes=form.cleaned_data.get("notes", ""), request=request)
            messages.success(request, "Payment evidence verified.")
            return redirect("withdrawal_execution_detail", pk=evidence.execution.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/withdrawal_evidence_action.html", {"page_title": "Verify Evidence", "evidence": evidence, "form": form, "action_label": "Verify"})


@login_required
def withdrawal_execution_evidence_reject(request, pk):
    if not can_verify_withdrawal_payment_evidence(request.user):
        raise PermissionDenied("You do not have permission to reject withdrawal payment evidence.")
    evidence = get_object_or_404(WithdrawalPaymentEvidence.objects.select_related("execution__member__user"), pk=pk)
    form = WithdrawalExecutionActionForm(request.POST or None, require_reason=True, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            reject_withdrawal_payment_evidence(evidence, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Payment evidence rejected.")
            return redirect("withdrawal_execution_detail", pk=evidence.execution.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/withdrawal_evidence_action.html", {"page_title": "Reject Evidence", "evidence": evidence, "form": form, "action_label": "Reject"})


@login_required
def withdrawal_execution_evidence_download(request, pk):
    evidence = get_object_or_404(WithdrawalPaymentEvidence.objects.select_related("execution__member"), pk=pk)
    file_field = protected_withdrawal_evidence_download(evidence, request.user)
    if not file_field:
        raise Http404("Payment evidence file is not available.")
    return protected_file_response(file_field, file_field.name.rsplit("/", 1)[-1])


@login_required
def withdrawal_execution_complete(request, pk):
    if not can_execute_withdrawal_execution(request.user):
        raise PermissionDenied("You do not have permission to complete withdrawal executions.")
    execution = get_object_or_404(WithdrawalExecution.objects.select_related("member__user"), pk=pk)
    form = WithdrawalExecutionActionForm(request.POST or None, require_reason=True, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            execution = complete_withdrawal_execution(execution, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Withdrawal execution completed.")
            return redirect("withdrawal_execution_detail", pk=execution.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return execution_action_response(request, execution, form, "Complete Execution")


@login_required
def withdrawal_execution_cancel(request, pk):
    if not can_approve_withdrawal_execution(request.user):
        raise PermissionDenied("Only a Founder Admin can cancel withdrawal executions.")
    execution = get_object_or_404(WithdrawalExecution.objects.select_related("member__user"), pk=pk)
    form = WithdrawalExecutionActionForm(request.POST or None, require_reason=True, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            execution = cancel_withdrawal_execution(execution, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Withdrawal execution cancelled.")
            return redirect("withdrawal_execution_detail", pk=execution.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return execution_action_response(request, execution, form, "Cancel Execution")


@login_required
def withdrawal_execution_reverse(request, pk):
    if not can_reverse_withdrawal_execution(request.user):
        raise PermissionDenied("Only a Founder Admin can reverse withdrawal executions.")
    execution = get_object_or_404(WithdrawalExecution.objects.select_related("member__user"), pk=pk)
    form = WithdrawalExecutionActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            execution = reverse_withdrawal_execution(
                execution,
                request.user,
                form.cleaned_data["reason"],
                linked_governance_decision=form.cleaned_data.get("linked_governance_decision"),
                request=request,
            )
            messages.success(request, "Withdrawal execution reversed with correction transactions.")
            return redirect("withdrawal_execution_detail", pk=execution.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return execution_action_response(request, execution, form, "Reverse Execution")


@login_required
def withdrawal_execution_policy(request):
    if not can_edit_withdrawal_execution_policy(request.user):
        raise PermissionDenied("Only a Founder Admin can edit withdrawal execution policy settings.")
    fund = current_fund_or_404()
    policy = get_withdrawal_policy(fund)
    form = WithdrawalExecutionPolicyForm(request.POST or None, instance=policy)
    if request.method == "POST" and form.is_valid():
        try:
            update_withdrawal_policy(policy, request.user, request=request, **form.cleaned_data)
            messages.success(request, "Withdrawal execution policy updated.")
            return redirect("withdrawal_execution_policy")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/withdrawal_execution_policy.html", {"page_title": "Withdrawal Execution Policy", "form": form, "policy": policy})


@login_required
def withdrawal_execution_reports(request):
    if not can_view_all_withdrawal_executions(request.user):
        raise PermissionDenied("You do not have permission to view withdrawal execution reports.")
    fund = current_fund_or_404()
    report = request.GET.get("report", "register")
    executions = withdrawal_execution_register(fund, report=report)
    evidence_items = WithdrawalPaymentEvidence.objects.filter(execution__fund=fund).select_related("execution", "currency", "uploaded_by", "verified_by")
    decisions = WithdrawalExecutionDecision.objects.filter(execution__fund=fund).select_related("execution", "actor", "linked_governance_decision")
    if report == "evidence":
        evidence_items = evidence_items.order_by("-uploaded_at")
    if report == "timeline":
        decisions = decisions.order_by("-decision_date")
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="withdrawal-executions-{report}.csv"'
        writer = csv.writer(response)
        if report == "evidence":
            writer.writerow(["execution", "type", "amount", "currency", "payment_date", "status", "bank_reference", "uploaded_by", "verified_by"])
            for evidence in evidence_items:
                writer.writerow([evidence.execution.execution_reference, evidence.evidence_type, evidence.amount, evidence.currency.code, evidence.payment_date, evidence.verification_status, evidence.bank_reference, evidence.uploaded_by.email if evidence.uploaded_by else "", evidence.verified_by.email if evidence.verified_by else ""])
        elif report == "timeline":
            writer.writerow(["execution", "decision", "actor", "previous_status", "new_status", "reason", "date"])
            for decision in decisions:
                writer.writerow([decision.execution.execution_reference, decision.decision_type, decision.actor.email if decision.actor else "", decision.previous_status, decision.new_status, decision.reason, decision.decision_date])
        else:
            writer.writerow(["reference", "request", "member", "status", "type", "basis", "valuation", "units_redeemed", "gross", "fees", "net", "ledger", "reversal"])
            for execution in executions:
                writer.writerow([execution.execution_reference, execution.withdrawal_request.request_reference, execution.member.user.email, execution.status, execution.execution_type, execution.valuation_basis, execution.valuation_date, execution.units_to_redeem, execution.gross_redemption_amount, execution.fees_or_penalties, execution.net_payout_amount, execution.linked_ledger_transaction.transaction_reference if execution.linked_ledger_transaction else "", execution.linked_reversal_transaction.transaction_reference if execution.linked_reversal_transaction else ""])
        write_audit_log("withdrawal execution report exported", fund, actor=request.user, reason=report, request=request)
        return response
    return render(
        request,
        "fund/withdrawal_execution_reports.html",
        {
            "page_title": "Withdrawal Execution Reports",
            "report": report,
            "executions": executions[:100],
            "evidence_items": evidence_items[:100],
            "decisions": decisions[:100],
        },
    )


def investment_queryset(fund):
    return InvestmentAsset.objects.filter(fund=fund).select_related("currency", "created_by")


def investment_error_message(exc):
    return exc.messages[0] if hasattr(exc, "messages") and exc.messages else str(exc)


@login_required
def investment_dashboard(request):
    if not can_view_investments(request.user):
        return redirect("my_investments")
    fund = current_fund_or_404()
    holdings = InvestmentHolding.objects.filter(fund=fund).select_related("asset", "currency")
    transactions = InvestmentTransaction.objects.filter(fund=fund).select_related("asset", "currency")
    valuations = InvestmentValuation.objects.filter(fund=fund).select_related("asset", "currency")
    latest_closed_valuation = get_latest_closed_valuation(fund)
    context = {
        "page_title": "Investments",
        "fund": fund,
        "portfolio_value": calculate_portfolio_value(fund),
        "unrealised_gain_loss": calculate_portfolio_unrealised_gain_loss(fund),
        "active_assets": InvestmentAsset.objects.filter(fund=fund, status=InvestmentAsset.Status.ACTIVE).count(),
        "pending_transactions": transactions.filter(status__in=[InvestmentTransaction.Status.DRAFT, InvestmentTransaction.Status.PENDING_REVIEW, InvestmentTransaction.Status.APPROVED]).count(),
        "pending_valuations": valuations.filter(status__in=[InvestmentValuation.Status.DRAFT, InvestmentValuation.Status.PENDING_REVIEW]).count(),
        "high_risk_assets": InvestmentAsset.objects.filter(fund=fund, risk_rating__in=[InvestmentAsset.RiskRating.HIGH, InvestmentAsset.RiskRating.CRITICAL]).count(),
        "reversed_transactions": transactions.filter(status=InvestmentTransaction.Status.REVERSED).count(),
        "open_investment_risks": InvestmentRiskCheck.objects.filter(fund=fund, status__in=[InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED]).count(),
        "open_critical_investment_risks": InvestmentRiskCheck.objects.filter(fund=fund, status__in=[InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED], severity=InvestmentRiskCheck.Severity.CRITICAL).count(),
        "latest_closed_valuation": latest_closed_valuation,
        "holdings": holdings[:8],
        "transactions": transactions[:8],
        "valuations": valuations[:8],
        "can_manage": can_manage_investments(request.user),
        "can_policy": can_edit_investment_policy(request.user),
    }
    return render(request, "fund/investment_dashboard.html", context)


@login_required
def investment_asset_list(request):
    require_investment_view(request.user)
    fund = current_fund_or_404()
    assets = investment_queryset(fund)
    status = request.GET.get("status")
    if status:
        assets = assets.filter(status=status)
    return render(
        request,
        "fund/investment_asset_list.html",
        {
            "page_title": "Investment Assets",
            "assets": assets,
            "status": status,
            "status_choices": InvestmentAsset.Status.choices,
            "can_manage": can_manage_investments(request.user),
        },
    )


@login_required
def investment_asset_create(request):
    require_investment_manage(request.user)
    fund = current_fund_or_404()
    form = InvestmentAssetForm(request.POST or None, fund=fund)
    if request.method == "POST" and form.is_valid():
        try:
            asset = create_investment_asset(
                fund=fund,
                created_by=request.user,
                request=request,
                **form.cleaned_data,
            )
            messages.success(request, "Investment asset created.")
            return redirect("investment_asset_detail", pk=asset.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return render(request, "fund/investment_asset_form.html", {"page_title": "Create Investment Asset", "form": form})


@login_required
def investment_asset_detail(request, pk):
    require_investment_view(request.user)
    fund = current_fund_or_404()
    asset = get_object_or_404(investment_queryset(fund), pk=pk)
    transactions = asset.transactions.select_related("currency", "linked_ledger_transaction", "linked_reversal_transaction")
    valuations = asset.valuations.select_related("currency", "approved_by")
    decisions = asset.decisions.select_related("actor", "linked_governance_decision")
    holding = InvestmentHolding.objects.filter(asset=asset).select_related("currency").first()
    latest_valuation = asset.valuations.filter(status=InvestmentValuation.Status.APPROVED).order_by("-valuation_date", "-created_at").first()
    valuation_age_days = (timezone.localdate() - latest_valuation.valuation_date).days if latest_valuation else None
    open_risk_checks = InvestmentRiskCheck.objects.filter(
        asset=asset,
        status__in=[InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED],
    )
    accepted_exceptions = InvestmentPolicyException.objects.filter(
        asset=asset,
        status=InvestmentPolicyException.Status.APPROVED,
    )
    governance_approved = decisions.filter(
        linked_governance_decision__status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
    ).exists()
    return render(
        request,
        "fund/investment_asset_detail.html",
        {
            "page_title": asset.name,
            "asset": asset,
            "holding": holding,
            "transactions": transactions,
            "valuations": valuations,
            "decisions": decisions,
            "allocation_percent": calculate_single_asset_allocation(asset, fund),
            "latest_valuation": latest_valuation,
            "valuation_age_days": valuation_age_days,
            "open_risk_checks": open_risk_checks,
            "accepted_exceptions": accepted_exceptions,
            "governance_approved": governance_approved,
            "can_manage": can_manage_investments(request.user),
        },
    )


@login_required
def investment_asset_status(request, pk):
    require_investment_manage(request.user)
    fund = current_fund_or_404()
    asset = get_object_or_404(investment_queryset(fund), pk=pk)
    form = InvestmentAssetStatusForm(request.POST or None, initial={"status": asset.status})
    if request.method == "POST" and form.is_valid():
        try:
            asset = change_investment_asset_status(
                asset,
                request.user,
                form.cleaned_data["status"],
                form.cleaned_data["reason"],
                request=request,
            )
            messages.success(request, "Investment asset status changed.")
            return redirect("investment_asset_detail", pk=asset.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return render(
        request,
        "fund/investment_action.html",
        {"page_title": "Change Asset Status", "form": form, "object": asset, "action_label": "Change Status"},
    )


@login_required
def investment_transaction_list(request):
    require_investment_view(request.user)
    fund = current_fund_or_404()
    transactions = InvestmentTransaction.objects.filter(fund=fund).select_related("asset", "currency", "linked_ledger_transaction", "linked_reversal_transaction")
    status = request.GET.get("status")
    if status:
        transactions = transactions.filter(status=status)
    return render(
        request,
        "fund/investment_transaction_list.html",
        {
            "page_title": "Investment Transactions",
            "transactions": transactions,
            "status": status,
            "status_choices": InvestmentTransaction.Status.choices,
        },
    )


@login_required
def investment_transaction_create(request, asset_pk):
    require_investment_manage(request.user)
    fund = current_fund_or_404()
    asset = get_object_or_404(investment_queryset(fund), pk=asset_pk)
    form = InvestmentTransactionForm(request.POST or None, request.FILES or None, fund=fund, asset=asset)
    if request.method == "POST" and form.is_valid():
        try:
            investment_transaction = create_investment_transaction(asset, request.user, form.cleaned_data, request=request)
            messages.success(request, "Investment transaction drafted.")
            return redirect("investment_transaction_detail", pk=investment_transaction.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return render(
        request,
        "fund/investment_transaction_form.html",
        {"page_title": "Create Investment Transaction", "form": form, "asset": asset},
    )


@login_required
def investment_transaction_detail(request, pk):
    require_investment_view(request.user)
    fund = current_fund_or_404()
    investment_transaction = get_object_or_404(
        InvestmentTransaction.objects.filter(fund=fund).select_related(
            "asset",
            "currency",
            "source_bank_account",
            "linked_bank_statement_line",
            "linked_governance_decision",
            "linked_ledger_transaction",
            "linked_reversal_transaction",
            "prepared_by",
            "reviewed_by",
            "approved_by",
            "posted_by",
            "reversed_by",
        ),
        pk=pk,
    )
    decisions = investment_transaction.decisions.select_related("actor", "linked_governance_decision")
    risk_checks = investment_transaction.risk_checks.select_related("asset", "linked_governance_decision")
    policy_exceptions = investment_transaction.policy_exceptions.select_related("risk_check", "linked_governance_decision")
    return render(
        request,
        "fund/investment_transaction_detail.html",
        {
            "page_title": investment_transaction.transaction_reference,
            "transaction": investment_transaction,
            "decisions": decisions,
            "risk_checks": risk_checks,
            "policy_exceptions": policy_exceptions,
            "can_review": can_review_investments(request.user) and investment_transaction.status == InvestmentTransaction.Status.DRAFT,
            "can_approve": can_edit_investment_policy(request.user) and investment_transaction.status == InvestmentTransaction.Status.PENDING_REVIEW,
            "can_post": can_post_investments(request.user) and investment_transaction.status == InvestmentTransaction.Status.APPROVED,
            "can_reverse": can_reverse_investments(request.user) and investment_transaction.status == InvestmentTransaction.Status.POSTED,
            "can_download_evidence": can_view_all_financials(request.user),
        },
    )


def investment_transaction_action_response(request, investment_transaction, form, title, action_label):
    return render(
        request,
        "fund/investment_action.html",
        {"page_title": title, "form": form, "object": investment_transaction, "action_label": action_label},
    )


@login_required
def investment_transaction_review(request, pk):
    if not can_review_investments(request.user):
        raise PermissionDenied("You do not have permission to review investment transactions.")
    investment_transaction = get_object_or_404(InvestmentTransaction.objects.select_related("asset"), pk=pk)
    form = InvestmentActionForm(request.POST or None, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            investment_transaction = review_investment_transaction(investment_transaction, request.user, notes=form.cleaned_data.get("notes"), request=request)
            messages.success(request, "Investment transaction reviewed.")
            return redirect("investment_transaction_detail", pk=investment_transaction.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return investment_transaction_action_response(request, investment_transaction, form, "Review Transaction", "Review")


@login_required
def investment_transaction_approve(request, pk):
    if not can_edit_investment_policy(request.user):
        raise PermissionDenied("Only a Founder Admin can approve investment transactions.")
    investment_transaction = get_object_or_404(InvestmentTransaction.objects.select_related("asset"), pk=pk)
    form = InvestmentActionForm(request.POST or None, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            investment_transaction = approve_investment_transaction(investment_transaction, request.user, reason=form.cleaned_data.get("reason"), request=request)
            messages.success(request, "Investment transaction approved.")
            return redirect("investment_transaction_detail", pk=investment_transaction.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return investment_transaction_action_response(request, investment_transaction, form, "Approve Transaction", "Approve")


@login_required
def investment_transaction_post(request, pk):
    if not can_post_investments(request.user):
        raise PermissionDenied("You do not have permission to post investment transactions.")
    investment_transaction = get_object_or_404(InvestmentTransaction.objects.select_related("asset"), pk=pk)
    form = InvestmentActionForm(request.POST or None, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            investment_transaction = post_investment_transaction(investment_transaction, request.user, reason=form.cleaned_data.get("reason"), request=request)
            messages.success(request, "Investment transaction posted through the immutable ledger.")
            return redirect("investment_transaction_detail", pk=investment_transaction.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return investment_transaction_action_response(request, investment_transaction, form, "Post Transaction", "Post")


@login_required
def investment_transaction_reverse(request, pk):
    if not can_reverse_investments(request.user):
        raise PermissionDenied("Only a Founder Admin can reverse investment transactions.")
    investment_transaction = get_object_or_404(InvestmentTransaction.objects.select_related("asset"), pk=pk)
    form = InvestmentActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            investment_transaction = reverse_investment_transaction(
                investment_transaction,
                request.user,
                form.cleaned_data["reason"],
                governance_decision=form.cleaned_data.get("linked_governance_decision"),
                request=request,
            )
            messages.success(request, "Investment transaction reversed with correction records.")
            return redirect("investment_transaction_detail", pk=investment_transaction.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return investment_transaction_action_response(request, investment_transaction, form, "Reverse Transaction", "Reverse")


@login_required
def investment_transaction_evidence_download(request, pk):
    if not can_view_all_financials(request.user):
        raise PermissionDenied("You do not have permission to download investment evidence.")
    investment_transaction = get_object_or_404(InvestmentTransaction.objects.select_related("asset"), pk=pk)
    if not investment_transaction.evidence_file:
        raise Http404("Investment transaction evidence is not available.")
    write_audit_log("investment transaction evidence downloaded", investment_transaction, actor=request.user, request=request)
    return protected_file_response(investment_transaction.evidence_file, investment_transaction.evidence_file.name.rsplit("/", 1)[-1])


@login_required
def investment_valuation_list(request):
    require_investment_view(request.user)
    fund = current_fund_or_404()
    valuations = InvestmentValuation.objects.filter(fund=fund).select_related("asset", "currency", "approved_by")
    status = request.GET.get("status")
    if status:
        valuations = valuations.filter(status=status)
    return render(
        request,
        "fund/investment_valuation_list.html",
        {
            "page_title": "Investment Valuations",
            "valuations": valuations,
            "status": status,
            "status_choices": InvestmentValuation.Status.choices,
        },
    )


@login_required
def investment_valuation_create(request, asset_pk):
    require_investment_manage(request.user)
    fund = current_fund_or_404()
    asset = get_object_or_404(investment_queryset(fund), pk=asset_pk)
    form = InvestmentValuationForm(request.POST or None, request.FILES or None, fund=fund, asset=asset)
    if request.method == "POST" and form.is_valid():
        try:
            valuation = create_investment_valuation(asset, request.user, form.cleaned_data, request=request)
            messages.success(request, "Investment valuation drafted.")
            return redirect("investment_valuation_detail", pk=valuation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return render(
        request,
        "fund/investment_valuation_form.html",
        {"page_title": "Create Investment Valuation", "form": form, "asset": asset},
    )


@login_required
def investment_valuation_detail(request, pk):
    require_investment_view(request.user)
    fund = current_fund_or_404()
    valuation = get_object_or_404(
        InvestmentValuation.objects.filter(fund=fund).select_related(
            "asset",
            "currency",
            "prepared_by",
            "reviewed_by",
            "approved_by",
            "rejected_by",
            "linked_governance_decision",
        ),
        pk=pk,
    )
    decisions = valuation.decisions.select_related("actor", "linked_governance_decision")
    risk_checks = valuation.risk_checks.select_related("asset", "linked_governance_decision")
    latest_policy = get_active_investment_risk_policy(fund)
    stale_threshold = {
        InvestmentAsset.RiskRating.LOW: latest_policy.stale_valuation_days_low_risk,
        InvestmentAsset.RiskRating.MEDIUM: latest_policy.stale_valuation_days_medium_risk,
        InvestmentAsset.RiskRating.HIGH: latest_policy.stale_valuation_days_high_risk,
        InvestmentAsset.RiskRating.CRITICAL: latest_policy.stale_valuation_days_critical_risk,
    }.get(valuation.asset.risk_rating, latest_policy.stale_valuation_days_medium_risk)
    valuation_age_days = (timezone.localdate() - valuation.valuation_date).days
    return render(
        request,
        "fund/investment_valuation_detail.html",
        {
            "page_title": valuation.valuation_reference,
            "valuation": valuation,
            "decisions": decisions,
            "risk_checks": risk_checks,
            "valuation_age_days": valuation_age_days,
            "stale_threshold": stale_threshold,
            "can_review": can_review_investments(request.user) and valuation.status == InvestmentValuation.Status.DRAFT,
            "can_approve": can_edit_investment_policy(request.user) and valuation.status in [InvestmentValuation.Status.DRAFT, InvestmentValuation.Status.PENDING_REVIEW],
            "can_reject": can_edit_investment_policy(request.user) and valuation.status in [InvestmentValuation.Status.DRAFT, InvestmentValuation.Status.PENDING_REVIEW],
            "can_download_evidence": can_view_all_financials(request.user),
        },
    )


def investment_valuation_action_response(request, valuation, form, title, action_label):
    return render(
        request,
        "fund/investment_action.html",
        {"page_title": title, "form": form, "object": valuation, "action_label": action_label},
    )


@login_required
def investment_valuation_review(request, pk):
    if not can_review_investments(request.user):
        raise PermissionDenied("You do not have permission to review investment valuations.")
    valuation = get_object_or_404(InvestmentValuation.objects.select_related("asset"), pk=pk)
    form = InvestmentActionForm(request.POST or None, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            valuation = review_investment_valuation(valuation, request.user, notes=form.cleaned_data.get("notes"), request=request)
            messages.success(request, "Investment valuation reviewed.")
            return redirect("investment_valuation_detail", pk=valuation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return investment_valuation_action_response(request, valuation, form, "Review Valuation", "Review")


@login_required
def investment_valuation_approve(request, pk):
    if not can_edit_investment_policy(request.user):
        raise PermissionDenied("Only a Founder Admin can approve investment valuations.")
    valuation = get_object_or_404(InvestmentValuation.objects.select_related("asset"), pk=pk)
    form = InvestmentActionForm(request.POST or None, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            valuation = approve_investment_valuation(valuation, request.user, reason=form.cleaned_data.get("reason"), request=request)
            messages.success(request, "Investment valuation approved and applied to holdings.")
            return redirect("investment_valuation_detail", pk=valuation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return investment_valuation_action_response(request, valuation, form, "Approve Valuation", "Approve")


@login_required
def investment_valuation_reject(request, pk):
    if not can_edit_investment_policy(request.user):
        raise PermissionDenied("Only a Founder Admin can reject investment valuations.")
    valuation = get_object_or_404(InvestmentValuation.objects.select_related("asset"), pk=pk)
    form = InvestmentActionForm(request.POST or None, require_reason=True, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            valuation = reject_investment_valuation(valuation, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Investment valuation rejected.")
            return redirect("investment_valuation_detail", pk=valuation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return investment_valuation_action_response(request, valuation, form, "Reject Valuation", "Reject")


@login_required
def investment_valuation_evidence_download(request, pk):
    if not can_view_all_financials(request.user):
        raise PermissionDenied("You do not have permission to download investment evidence.")
    valuation = get_object_or_404(InvestmentValuation.objects.select_related("asset"), pk=pk)
    if not valuation.evidence_file:
        raise Http404("Investment valuation evidence is not available.")
    write_audit_log("investment valuation evidence downloaded", valuation, actor=request.user, request=request)
    return protected_file_response(valuation.evidence_file, valuation.evidence_file.name.rsplit("/", 1)[-1])


@login_required
def investment_holding_list(request):
    require_investment_view(request.user)
    fund = current_fund_or_404()
    holdings = list(InvestmentHolding.objects.filter(fund=fund).select_related("asset", "currency"))
    portfolio_value = calculate_portfolio_value(fund)
    risk_policy = get_active_investment_risk_policy(fund)
    for holding in holdings:
        holding.allocation_percent = calculate_single_asset_allocation(holding.asset, fund)
        latest = holding.asset.valuations.filter(status=InvestmentValuation.Status.APPROVED).order_by("-valuation_date", "-created_at").first()
        holding.missing_valuation_flag = latest is None and holding.quantity > Decimal("0.000000")
        threshold = risk_policy.stale_valuation_days_medium_risk
        if latest:
            threshold = {
                InvestmentAsset.RiskRating.LOW: risk_policy.stale_valuation_days_low_risk,
                InvestmentAsset.RiskRating.MEDIUM: risk_policy.stale_valuation_days_medium_risk,
                InvestmentAsset.RiskRating.HIGH: risk_policy.stale_valuation_days_high_risk,
                InvestmentAsset.RiskRating.CRITICAL: risk_policy.stale_valuation_days_critical_risk,
            }.get(holding.asset.risk_rating, threshold)
        holding.stale_valuation_flag = bool(latest and (timezone.localdate() - latest.valuation_date).days > threshold)
    return render(
        request,
        "fund/investment_holding_list.html",
        {
            "page_title": "Investment Holdings",
            "holdings": holdings,
            "portfolio_value": portfolio_value,
            "unrealised_gain_loss": calculate_portfolio_unrealised_gain_loss(fund),
        },
    )


@login_required
def investment_reports(request):
    require_investment_view(request.user)
    fund = current_fund_or_404()
    report = request.GET.get("report", "assets")
    assets = InvestmentAsset.objects.filter(fund=fund).select_related("currency", "created_by")
    transactions = InvestmentTransaction.objects.filter(fund=fund).select_related("asset", "currency", "linked_ledger_transaction", "linked_reversal_transaction")
    holdings = InvestmentHolding.objects.filter(fund=fund).select_related("asset", "currency")
    valuations = InvestmentValuation.objects.filter(fund=fund).select_related("asset", "currency")
    snapshots = InvestmentMonthlySnapshot.objects.filter(monthly_valuation__fund=fund).select_related("monthly_valuation", "asset", "holding", "valuation", "currency")
    decisions = InvestmentDecision.objects.filter(asset__fund=fund).select_related("asset", "investment_transaction", "investment_valuation", "actor")
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="investment-{report}-report.csv"'
        writer = csv.writer(response)
        if report == "transactions":
            writer.writerow(["reference", "asset", "type", "status", "date", "quantity", "net_amount", "base_amount", "currency", "ledger", "reversal"])
            for item in transactions:
                writer.writerow([item.transaction_reference, item.asset.name, item.transaction_type, item.status, item.transaction_date, item.units_or_quantity, item.net_amount, item.base_currency_amount, item.currency.code, item.linked_ledger_transaction.transaction_reference if item.linked_ledger_transaction else "", item.linked_reversal_transaction.transaction_reference if item.linked_reversal_transaction else ""])
        elif report == "holdings":
            writer.writerow(["asset", "status", "quantity", "average_cost", "total_cost", "current_value", "base_value", "last_valuation_date"])
            for item in holdings:
                writer.writerow([item.asset.name, item.status, item.quantity, item.average_cost, item.total_cost, item.current_value, item.base_currency_value, item.last_valuation_date])
        elif report == "valuations":
            writer.writerow(["reference", "asset", "type", "status", "date", "gross_value", "base_value", "confidence", "source"])
            for item in valuations:
                writer.writerow([item.valuation_reference, item.asset.name, item.valuation_type, item.status, item.valuation_date, item.gross_value, item.base_currency_value, item.confidence_level, item.valuation_source])
        elif report == "snapshots":
            writer.writerow(["month", "asset", "quantity", "cost_basis", "approved_value", "base_value", "unrealised_gain_loss", "snapshot_date"])
            for item in snapshots:
                writer.writerow([f"{item.monthly_valuation.year}-{item.monthly_valuation.month:02d}", item.asset.name, item.quantity, item.cost_basis, item.approved_value, item.base_currency_value, item.unrealised_gain_loss, item.snapshot_date])
        elif report == "timeline":
            writer.writerow(["date", "decision", "asset", "transaction", "valuation", "actor", "previous_status", "new_status", "reason"])
            for item in decisions:
                writer.writerow([item.decision_date, item.decision_type, item.asset.name if item.asset else "", item.investment_transaction.transaction_reference if item.investment_transaction else "", item.investment_valuation.valuation_reference if item.investment_valuation else "", item.actor.email if item.actor else "", item.previous_status, item.new_status, item.reason])
        else:
            writer.writerow(["reference", "name", "type", "status", "currency", "risk", "liquidity", "institution"])
            for item in assets:
                writer.writerow([item.asset_reference, item.name, item.asset_type, item.status, item.currency.code, item.risk_rating, item.liquidity_profile, item.institution_or_broker])
        write_audit_log("investment report exported", fund, actor=request.user, reason=report, request=request)
        return response
    return render(
        request,
        "fund/investment_reports.html",
        {
            "page_title": "Investment Reports",
            "report": report,
            "assets": assets[:100],
            "transactions": transactions[:100],
            "holdings": holdings[:100],
            "valuations": valuations[:100],
            "snapshots": snapshots[:100],
            "decisions": decisions[:100],
        },
    )


@login_required
def investment_policy(request):
    if not can_edit_investment_policy(request.user):
        raise PermissionDenied("Only a Founder Admin can edit investment policy settings.")
    fund = current_fund_or_404()
    policy = get_investment_policy(fund)
    form = InvestmentPolicyForm(request.POST or None, instance=policy)
    if request.method == "POST" and form.is_valid():
        try:
            policy = get_investment_policy(fund)
            update_investment_policy(policy, request.user, request=request, **form.cleaned_data)
            messages.success(request, "Investment policy updated.")
            return redirect("investment_policy")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return render(request, "fund/investment_policy.html", {"page_title": "Investment Policy", "form": form, "policy": policy})


def investment_risk_check_queryset(fund, user):
    checks = InvestmentRiskCheck.objects.filter(fund=fund).select_related(
        "asset",
        "holding",
        "investment_transaction",
        "investment_valuation",
        "monthly_valuation",
        "resolved_by",
        "accepted_by",
        "linked_governance_decision",
    )
    if is_secretary(user) and not (is_founder_admin(user) or can_view_all_financials(user)):
        checks = checks.filter(
            Q(linked_governance_decision__isnull=False)
            | Q(policy_exceptions__linked_governance_decision__isnull=False)
        ).distinct()
    return checks


@login_required
def investment_risk_dashboard(request):
    require_investment_risk_view(request.user)
    fund = current_fund_or_404()
    policy = get_active_investment_risk_policy(fund)
    allocation = calculate_investment_allocation(fund)
    checks = investment_risk_check_queryset(fund, request.user)
    latest_review = InvestmentRiskReview.objects.filter(fund=fund).order_by("-created_at").first()
    stale_count = checks.filter(check_type=InvestmentRiskCheck.CheckType.STALE_VALUATION, status__in=[InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED]).count()
    missing_count = checks.filter(check_type=InvestmentRiskCheck.CheckType.MISSING_VALUATION, status__in=[InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED]).count()
    expiring_exceptions = InvestmentPolicyException.objects.filter(
        fund=fund,
        status=InvestmentPolicyException.Status.APPROVED,
        expiry_date__isnull=False,
        expiry_date__lte=timezone.localdate() + timedelta(days=30),
    ).count()
    return render(
        request,
        "fund/investment_risk_dashboard.html",
        {
            "page_title": "Investment Risk Controls",
            "fund": fund,
            "policy": policy,
            "portfolio_value": allocation["portfolio_value"],
            "largest_single_asset": allocation["largest_single_asset_allocation_percent"],
            "high_risk_exposure": calculate_high_risk_exposure(fund),
            "illiquid_exposure": calculate_illiquid_exposure(fund),
            "cash_liquidity": calculate_cash_liquidity_percent(fund),
            "missing_valuations": missing_count,
            "stale_valuations": stale_count,
            "open_critical": checks.filter(severity=InvestmentRiskCheck.Severity.CRITICAL, status__in=[InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED]).count(),
            "open_high": checks.filter(severity=InvestmentRiskCheck.Severity.HIGH, status__in=[InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED]).count(),
            "accepted_exceptions": checks.filter(status=InvestmentRiskCheck.Status.ACCEPTED_EXCEPTION).count(),
            "expiring_exceptions": expiring_exceptions,
            "latest_review": latest_review,
            "recent_checks": checks[:10],
            "can_run_review": can_run_investment_risk_reviews(request.user),
            "can_edit_policy": can_edit_investment_policy(request.user),
        },
    )


@login_required
def investment_risk_policy(request):
    require_investment_risk_view(request.user)
    fund = current_fund_or_404()
    active_policy = get_active_investment_risk_policy(fund)
    policies = InvestmentRiskPolicy.objects.filter(fund=fund).select_related("approved_by", "created_by")
    initial = {field.name: getattr(active_policy, field.name) for field in InvestmentRiskPolicy._meta.fields if hasattr(active_policy, field.name)}
    form = InvestmentRiskPolicyForm(request.POST or None, initial=initial)
    if request.method == "POST":
        if not can_edit_investment_policy(request.user):
            raise PermissionDenied("Only a Founder Admin can activate investment risk policy.")
        if form.is_valid():
            try:
                policy = InvestmentRiskPolicy.objects.create(
                    fund=fund,
                    policy_reference=f"FPF-INV-RISK-POL-{timezone.now():%Y%m%d}-{InvestmentRiskPolicy.objects.count() + 1:04d}",
                    status=InvestmentRiskPolicy.Status.DRAFT,
                    created_by=request.user,
                    **{key: value for key, value in form.cleaned_data.items() if key != "activation_reason"},
                )
                activate_investment_risk_policy(policy, request.user, reason=form.cleaned_data.get("activation_reason") or "Activated from risk policy screen.")
                messages.success(request, "Investment risk policy activated.")
                return redirect("investment_risk_policy")
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, investment_error_message(exc))
    return render(
        request,
        "fund/investment_risk_policy.html",
        {
            "page_title": "Investment Risk Policy",
            "active_policy": active_policy,
            "policies": policies,
            "form": form,
            "can_edit": can_edit_investment_policy(request.user),
        },
    )


@login_required
def investment_risk_check_list(request):
    require_investment_risk_view(request.user)
    fund = current_fund_or_404()
    checks = investment_risk_check_queryset(fund, request.user)
    status = request.GET.get("status")
    severity = request.GET.get("severity")
    check_type = request.GET.get("type")
    if status:
        checks = checks.filter(status=status)
    if severity:
        checks = checks.filter(severity=severity)
    if check_type:
        checks = checks.filter(check_type=check_type)
    return render(
        request,
        "fund/investment_risk_check_list.html",
        {
            "page_title": "Investment Risk Checks",
            "checks": checks,
            "status": status,
            "severity": severity,
            "check_type": check_type,
            "status_choices": InvestmentRiskCheck.Status.choices,
            "severity_choices": InvestmentRiskCheck.Severity.choices,
            "type_choices": InvestmentRiskCheck.CheckType.choices,
        },
    )


@login_required
def investment_risk_check_detail(request, pk):
    require_investment_risk_view(request.user)
    fund = current_fund_or_404()
    risk_check = get_object_or_404(investment_risk_check_queryset(fund, request.user), pk=pk)
    exceptions = risk_check.policy_exceptions.select_related("requested_by", "approved_by", "linked_governance_decision")
    reviews = risk_check.reviews.select_related("reviewed_by", "approved_by")
    return render(
        request,
        "fund/investment_risk_check_detail.html",
        {
            "page_title": risk_check.check_reference,
            "risk_check": risk_check,
            "exceptions": exceptions,
            "reviews": reviews,
            "can_resolve": can_resolve_investment_risks(request.user) and risk_check.status in [InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED],
            "can_accept": is_founder_admin(request.user) and risk_check.status in [InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED],
            "can_request_exception": can_request_investment_policy_exceptions(request.user),
        },
    )


@login_required
def investment_risk_check_resolve(request, pk):
    if not can_resolve_investment_risks(request.user):
        raise PermissionDenied("You do not have permission to resolve investment risk checks.")
    fund = current_fund_or_404()
    risk_check = get_object_or_404(InvestmentRiskCheck.objects.filter(fund=fund), pk=pk)
    form = InvestmentRiskResolveForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            resolve_investment_risk_check(risk_check, request.user, form.cleaned_data["notes"], request=request)
            messages.success(request, "Investment risk check resolved.")
            return redirect("investment_risk_check_detail", pk=risk_check.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return render(request, "fund/investment_risk_action.html", {"page_title": "Resolve Risk Check", "form": form, "object": risk_check, "action_label": "Resolve"})


@login_required
def investment_risk_check_accept(request, pk):
    if not is_founder_admin(request.user):
        raise PermissionDenied("Only a Founder Admin can accept investment risk exceptions.")
    fund = current_fund_or_404()
    risk_check = get_object_or_404(InvestmentRiskCheck.objects.filter(fund=fund), pk=pk)
    form = InvestmentRiskAcceptForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            accept_investment_risk_exception(
                risk_check,
                request.user,
                form.cleaned_data["reason"],
                governance_decision=form.cleaned_data.get("linked_governance_decision"),
                expiry_date=form.cleaned_data.get("expiry_date"),
                request=request,
            )
            messages.success(request, "Investment risk accepted with policy exception evidence.")
            return redirect("investment_risk_check_detail", pk=risk_check.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return render(request, "fund/investment_risk_action.html", {"page_title": "Accept Risk Exception", "form": form, "object": risk_check, "action_label": "Accept"})


@login_required
def investment_risk_review_list(request):
    require_investment_risk_view(request.user)
    fund = current_fund_or_404()
    reviews = InvestmentRiskReview.objects.filter(fund=fund).select_related("reviewed_by", "approved_by", "linked_monthly_valuation")
    return render(
        request,
        "fund/investment_risk_review_list.html",
        {
            "page_title": "Investment Risk Reviews",
            "reviews": reviews,
            "can_run": can_run_investment_risk_reviews(request.user),
        },
    )


@login_required
def investment_risk_review_new(request):
    if not can_run_investment_risk_reviews(request.user):
        raise PermissionDenied("You do not have permission to run investment risk reviews.")
    fund = current_fund_or_404()
    form = InvestmentRiskReviewRunForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            review = run_investment_risk_review(
                fund,
                actor=request.user,
                review_type=form.cleaned_data["review_type"],
                as_of_date=form.cleaned_data.get("review_date"),
                request=request,
            )
            if form.cleaned_data.get("notes"):
                review.notes = form.cleaned_data["notes"]
                review.save(update_fields=["notes", "updated_at"])
            messages.success(request, "Investment risk review completed.")
            return redirect("investment_risk_review_detail", pk=review.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return render(request, "fund/investment_risk_review_form.html", {"page_title": "Run Investment Risk Review", "form": form})


@login_required
def investment_risk_review_detail(request, pk):
    require_investment_risk_view(request.user)
    fund = current_fund_or_404()
    review = get_object_or_404(
        InvestmentRiskReview.objects.filter(fund=fund).select_related("reviewed_by", "approved_by", "linked_monthly_valuation", "linked_investment_transaction"),
        pk=pk,
    )
    return render(
        request,
        "fund/investment_risk_review_detail.html",
        {
            "page_title": review.review_reference,
            "review": review,
            "checks": review.checks.select_related("asset", "investment_transaction", "investment_valuation"),
            "can_approve": is_founder_admin(request.user) and review.status == InvestmentRiskReview.Status.COMPLETED,
        },
    )


@login_required
def investment_risk_review_approve(request, pk):
    if not is_founder_admin(request.user):
        raise PermissionDenied("Only a Founder Admin can approve investment risk reviews.")
    fund = current_fund_or_404()
    review = get_object_or_404(InvestmentRiskReview.objects.filter(fund=fund), pk=pk)
    form = InvestmentActionForm(request.POST or None, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            approve_investment_risk_review(review, request.user, reason=form.cleaned_data.get("reason"), request=request)
            messages.success(request, "Investment risk review approved.")
            return redirect("investment_risk_review_detail", pk=review.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return render(request, "fund/investment_risk_action.html", {"page_title": "Approve Risk Review", "form": form, "object": review, "action_label": "Approve"})


@login_required
def investment_policy_exception_list(request):
    require_investment_risk_view(request.user)
    fund = current_fund_or_404()
    exceptions = InvestmentPolicyException.objects.filter(fund=fund).select_related("risk_check", "asset", "requested_by", "approved_by", "linked_governance_decision")
    return render(
        request,
        "fund/investment_policy_exception_list.html",
        {
            "page_title": "Investment Policy Exceptions",
            "exceptions": exceptions,
        },
    )


@login_required
def investment_policy_exception_new(request, risk_check_id):
    if not can_request_investment_policy_exceptions(request.user):
        raise PermissionDenied("You do not have permission to request investment policy exceptions.")
    fund = current_fund_or_404()
    risk_check = get_object_or_404(InvestmentRiskCheck.objects.filter(fund=fund), pk=risk_check_id)
    form = InvestmentPolicyExceptionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            exception = request_investment_policy_exception(
                risk_check,
                request.user,
                form.cleaned_data["reason"],
                form.cleaned_data.get("mitigation_plan") or "",
                expiry_date=form.cleaned_data.get("expiry_date"),
                exception_type=form.cleaned_data.get("exception_type"),
                governance_decision=form.cleaned_data.get("linked_governance_decision"),
                request=request,
            )
            messages.success(request, "Investment policy exception requested.")
            return redirect("investment_policy_exception_detail", pk=exception.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return render(
        request,
        "fund/investment_policy_exception_form.html",
        {"page_title": "Request Policy Exception", "form": form, "risk_check": risk_check},
    )


@login_required
def investment_policy_exception_detail(request, pk):
    require_investment_risk_view(request.user)
    fund = current_fund_or_404()
    exception = get_object_or_404(
        InvestmentPolicyException.objects.filter(fund=fund).select_related("risk_check", "asset", "investment_transaction", "monthly_valuation", "requested_by", "approved_by", "rejected_by", "linked_governance_decision"),
        pk=pk,
    )
    return render(
        request,
        "fund/investment_policy_exception_detail.html",
        {
            "page_title": exception.exception_reference,
            "exception": exception,
            "can_approve": is_founder_admin(request.user) and exception.status == InvestmentPolicyException.Status.REQUESTED,
            "can_reject": is_founder_admin(request.user) and exception.status == InvestmentPolicyException.Status.REQUESTED,
        },
    )


@login_required
def investment_policy_exception_approve(request, pk):
    if not is_founder_admin(request.user):
        raise PermissionDenied("Only a Founder Admin can approve investment policy exceptions.")
    fund = current_fund_or_404()
    exception = get_object_or_404(InvestmentPolicyException.objects.filter(fund=fund), pk=pk)
    form = InvestmentPolicyExceptionDecisionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            approve_investment_policy_exception(
                exception,
                request.user,
                reason=form.cleaned_data.get("reason"),
                governance_decision=form.cleaned_data.get("linked_governance_decision"),
                request=request,
            )
            messages.success(request, "Investment policy exception approved.")
            return redirect("investment_policy_exception_detail", pk=exception.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return render(request, "fund/investment_risk_action.html", {"page_title": "Approve Policy Exception", "form": form, "object": exception, "action_label": "Approve"})


@login_required
def investment_policy_exception_reject(request, pk):
    if not is_founder_admin(request.user):
        raise PermissionDenied("Only a Founder Admin can reject investment policy exceptions.")
    fund = current_fund_or_404()
    exception = get_object_or_404(InvestmentPolicyException.objects.filter(fund=fund), pk=pk)
    form = InvestmentPolicyExceptionDecisionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            reject_investment_policy_exception(exception, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Investment policy exception rejected.")
            return redirect("investment_policy_exception_detail", pk=exception.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, investment_error_message(exc))
    return render(request, "fund/investment_risk_action.html", {"page_title": "Reject Policy Exception", "form": form, "object": exception, "action_label": "Reject"})


@login_required
def investment_risk_reports(request):
    require_investment_risk_view(request.user)
    fund = current_fund_or_404()
    report = request.GET.get("report", "summary")
    allocation = calculate_investment_allocation(fund)
    checks = investment_risk_check_queryset(fund, request.user)
    exceptions = InvestmentPolicyException.objects.filter(fund=fund).select_related("risk_check", "asset", "requested_by", "approved_by")
    reviews = InvestmentRiskReview.objects.filter(fund=fund).select_related("reviewed_by", "approved_by")
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="investment-risk-{report}.csv"'
        writer = csv.writer(response)
        if report == "allocation":
            writer.writerow(["asset", "value", "allocation_percent", "risk", "liquidity"])
            for row in allocation["assets"]:
                writer.writerow([row["asset"].name, row["value"], row["allocation_percent"], row["asset"].risk_rating, row["asset"].liquidity_profile])
        elif report == "exceptions":
            writer.writerow(["reference", "risk_check", "status", "type", "expiry_date", "requested_by", "approved_by", "reason"])
            for item in exceptions:
                writer.writerow([item.exception_reference, item.risk_check.check_reference, item.status, item.exception_type, item.expiry_date or "", item.requested_by.email if item.requested_by else "", item.approved_by.email if item.approved_by else "", item.reason])
        elif report == "reviews":
            writer.writerow(["reference", "date", "type", "status", "total", "warnings", "high", "critical", "reviewed_by", "approved_by"])
            for item in reviews:
                writer.writerow([item.review_reference, item.review_date, item.review_type, item.status, item.total_checks, item.open_warnings, item.open_high, item.open_critical, item.reviewed_by.email if item.reviewed_by else "", item.approved_by.email if item.approved_by else ""])
        elif report == "month-close":
            writer.writerow(["month", "critical", "high", "missing_valuations", "stale_valuations", "exceptions", "accepted"])
            for checklist in MonthCloseChecklist.objects.filter(monthly_valuation__fund=fund).select_related("monthly_valuation"):
                writer.writerow([f"{checklist.monthly_valuation.year}-{checklist.monthly_valuation.month:02d}", checklist.investment_open_critical_risks, checklist.investment_open_high_risks, checklist.investment_missing_valuations, checklist.investment_stale_valuations, checklist.investment_unexpired_exceptions, checklist.investment_accepted_risks])
        else:
            writer.writerow(["reference", "type", "severity", "status", "asset", "calculated", "threshold", "breach", "description"])
            filtered = checks
            if report == "single-asset":
                filtered = filtered.filter(check_type=InvestmentRiskCheck.CheckType.SINGLE_ASSET_CONCENTRATION)
            elif report == "high-risk":
                filtered = filtered.filter(check_type=InvestmentRiskCheck.CheckType.HIGH_RISK_EXPOSURE)
            elif report == "illiquid":
                filtered = filtered.filter(check_type=InvestmentRiskCheck.CheckType.ILLIQUID_EXPOSURE)
            elif report == "stale-valuations":
                filtered = filtered.filter(check_type=InvestmentRiskCheck.CheckType.STALE_VALUATION)
            elif report == "missing-valuations":
                filtered = filtered.filter(check_type=InvestmentRiskCheck.CheckType.MISSING_VALUATION)
            for item in filtered:
                writer.writerow([item.check_reference, item.check_type, item.severity, item.status, item.asset.name if item.asset else "", item.calculated_value or "", item.threshold_value or "", item.breach_amount or "", item.description])
        write_audit_log("investment risk report exported", fund, actor=request.user, reason=report, request=request)
        return response
    return render(
        request,
        "fund/investment_risk_reports.html",
        {
            "page_title": "Investment Risk Reports",
            "report": report,
            "checks": checks[:100],
            "exceptions": exceptions[:100],
            "reviews": reviews[:100],
            "allocation": allocation,
        },
    )


@login_required
def my_investments(request):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    latest_closed_valuation = get_latest_closed_valuation(fund)
    holdings = InvestmentHolding.objects.filter(
        fund=fund,
        status=InvestmentHolding.Status.ACTIVE,
        asset__status=InvestmentAsset.Status.ACTIVE,
    ).select_related("asset", "currency")[:20]
    return render(
        request,
        "fund/my_investments.html",
        {
            "page_title": "My Investment Summary",
            "fund": fund,
            "portfolio_value": calculate_portfolio_value(fund),
            "latest_closed_valuation": latest_closed_valuation,
            "holdings": holdings,
            "high_level_risk_summary": "Internal investment risk controls are active." if InvestmentRiskPolicy.objects.filter(fund=fund, status=InvestmentRiskPolicy.Status.ACTIVE).exists() else "Investment risk controls are not active yet.",
        },
    )


def performance_error_message(exc):
    return exc.messages[0] if hasattr(exc, "messages") and exc.messages else str(exc)


def performance_period_queryset_for_user(user, fund):
    queryset = PortfolioPerformancePeriod.objects.filter(fund=fund).select_related("fund__base_currency", "created_by", "reviewed_by", "published_by")
    if is_secretary(user):
        queryset = queryset.filter(status=PortfolioPerformancePeriod.Status.PUBLISHED)
    return queryset


def _performance_period_or_404(request, pk):
    fund = current_fund_or_404()
    return get_object_or_404(performance_period_queryset_for_user(request.user, fund), pk=pk)


@login_required
def performance_dashboard(request):
    if not can_view_performance(request.user):
        return redirect("my_performance")
    fund = current_fund_or_404()
    periods = performance_period_queryset_for_user(request.user, fund)
    latest_published = periods.filter(status=PortfolioPerformancePeriod.Status.PUBLISHED).first()
    latest_period = latest_published or periods.first()
    critical_warning_reports = periods.filter(
        warnings__severity=PerformanceDataWarning.Severity.CRITICAL,
        warnings__accepted_at__isnull=True,
    ).distinct()
    context = {
        "page_title": "Performance",
        "fund": fund,
        "latest_published": latest_published,
        "draft_count": periods.filter(status=PortfolioPerformancePeriod.Status.DRAFT).count(),
        "review_count": periods.filter(status=PortfolioPerformancePeriod.Status.CALCULATED).count(),
        "critical_warning_reports": critical_warning_reports[:8],
        "critical_warning_count": critical_warning_reports.count(),
        "latest_period": latest_period,
        "negative_assets": AssetPerformanceRecord.objects.filter(performance_period=latest_period, total_return_amount__lt=0)[:8] if latest_period else [],
        "missing_assets": AssetPerformanceRecord.objects.filter(performance_period=latest_period).exclude(data_quality=AssetPerformanceRecord.DataQuality.COMPLETE)[:8] if latest_period else [],
        "summaries_awaiting_publication": MemberPerformanceSummary.objects.filter(performance_period__fund=fund, performance_period__status=PortfolioPerformancePeriod.Status.PUBLISHED, member_visible=False).count(),
        "can_manage": can_manage_performance(request.user),
        "can_export": can_export_performance(request.user),
    }
    return render(request, "fund/performance_dashboard.html", context)


@login_required
def performance_period_list(request):
    require_performance_view(request.user)
    fund = current_fund_or_404()
    periods = performance_period_queryset_for_user(request.user, fund)
    status = request.GET.get("status")
    if status:
        periods = periods.filter(status=status)
    return render(
        request,
        "fund/performance_period_list.html",
        {
            "page_title": "Performance Periods",
            "periods": periods,
            "status": status,
            "status_choices": PortfolioPerformancePeriod.Status.choices,
            "can_manage": can_manage_performance(request.user),
        },
    )


@login_required
def performance_period_new(request):
    if not can_manage_performance(request.user):
        raise PermissionDenied("You do not have permission to create performance periods.")
    fund = current_fund_or_404()
    form = PerformancePeriodForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            period = create_performance_period(fund=fund, actor=request.user, request=request, **form.cleaned_data)
            messages.success(request, "Performance period created.")
            return redirect("performance_period_detail", pk=period.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, performance_error_message(exc))
    return render(request, "fund/performance_period_form.html", {"page_title": "New Performance Period", "form": form})


@login_required
def performance_period_detail(request, pk):
    require_performance_view(request.user)
    period = _performance_period_or_404(request, pk)
    return render(
        request,
        "fund/performance_period_detail.html",
        {
            "page_title": period.period_reference,
            "period": period,
            "asset_records": period.asset_records.select_related("asset")[:50],
            "member_summaries": period.member_summaries.select_related("member__user")[:50],
            "warnings": period.warnings.select_related("linked_asset", "linked_member__user", "linked_monthly_valuation"),
            "decisions": period.decisions.select_related("actor"),
            "can_calculate": can_manage_performance(request.user) and period.status in [PortfolioPerformancePeriod.Status.DRAFT, PortfolioPerformancePeriod.Status.CALCULATED, PortfolioPerformancePeriod.Status.REVIEWED],
            "can_review": can_review_performance(request.user) and period.status == PortfolioPerformancePeriod.Status.CALCULATED,
            "can_publish": can_publish_performance(request.user) and period.status == PortfolioPerformancePeriod.Status.REVIEWED,
            "can_archive": can_publish_performance(request.user) and period.status != PortfolioPerformancePeriod.Status.ARCHIVED,
        },
    )


@login_required
def performance_period_calculate(request, pk):
    if not can_manage_performance(request.user):
        raise PermissionDenied("You do not have permission to calculate performance periods.")
    period = _performance_period_or_404(request, pk)
    form = PerformanceActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            period = calculate_portfolio_performance(period, request.user)
            messages.success(request, "Performance period calculated from approved internal data.")
            return redirect("performance_period_detail", pk=period.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, performance_error_message(exc))
    return render(request, "fund/performance_action.html", {"page_title": "Calculate Performance", "form": form, "object": period, "action_label": "Calculate"})


@login_required
def performance_period_review(request, pk):
    if not can_review_performance(request.user):
        raise PermissionDenied("You do not have permission to review performance periods.")
    period = _performance_period_or_404(request, pk)
    form = PerformanceActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            period = review_performance_period(period, request.user, notes=form.cleaned_data.get("notes"), request=request)
            messages.success(request, "Performance period reviewed.")
            return redirect("performance_period_detail", pk=period.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, performance_error_message(exc))
    return render(request, "fund/performance_action.html", {"page_title": "Review Performance", "form": form, "object": period, "action_label": "Review"})


@login_required
def performance_period_publish(request, pk):
    if not can_publish_performance(request.user):
        raise PermissionDenied("Only a Founder Admin can publish performance periods.")
    period = _performance_period_or_404(request, pk)
    form = PerformanceActionForm(request.POST or None, show_accept_critical=True)
    if request.method == "POST" and form.is_valid():
        try:
            period = publish_performance_period(
                period,
                request.user,
                reason=form.cleaned_data.get("reason"),
                accept_critical_warnings=form.cleaned_data.get("accept_critical_warnings", False),
                request=request,
            )
            messages.success(request, "Performance period published.")
            return redirect("performance_period_detail", pk=period.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, performance_error_message(exc))
    return render(request, "fund/performance_action.html", {"page_title": "Publish Performance", "form": form, "object": period, "action_label": "Publish"})


@login_required
def performance_period_archive(request, pk):
    if not can_publish_performance(request.user):
        raise PermissionDenied("Only a Founder Admin can archive performance periods.")
    period = _performance_period_or_404(request, pk)
    form = PerformanceActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            period = archive_performance_period(period, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Performance period archived.")
            return redirect("performance_period_detail", pk=period.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, performance_error_message(exc))
    return render(request, "fund/performance_action.html", {"page_title": "Archive Performance", "form": form, "object": period, "action_label": "Archive"})


@login_required
def performance_asset_list(request, pk):
    require_performance_view(request.user)
    period = _performance_period_or_404(request, pk)
    records = period.asset_records.select_related("asset", "valuation_start", "valuation_end")
    return render(request, "fund/performance_asset_list.html", {"page_title": "Asset Performance", "period": period, "records": records})


@login_required
def performance_asset_detail(request, pk, asset_id):
    require_performance_view(request.user)
    period = _performance_period_or_404(request, pk)
    record = get_object_or_404(period.asset_records.select_related("asset", "valuation_start", "valuation_end", "holding_start_snapshot", "holding_end_snapshot"), asset_id=asset_id)
    return render(request, "fund/performance_asset_detail.html", {"page_title": record.asset.name, "period": period, "record": record})


@login_required
def performance_member_list(request, pk):
    require_performance_view(request.user)
    period = _performance_period_or_404(request, pk)
    summaries = period.member_summaries.select_related("member__user", "member__role")
    return render(request, "fund/performance_member_list.html", {"page_title": "Member Performance", "period": period, "summaries": summaries})


@login_required
def performance_member_detail(request, pk, member_id):
    require_performance_view(request.user)
    period = _performance_period_or_404(request, pk)
    summary = get_object_or_404(period.member_summaries.select_related("member__user", "member__role"), member_id=member_id)
    return render(request, "fund/performance_member_detail.html", {"page_title": summary.member.user.email, "period": period, "summary": summary})


@login_required
def my_performance(request):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    summaries = MemberPerformanceSummary.objects.filter(
        member=profile,
        member_visible=True,
        performance_period__fund=fund,
        performance_period__status=PortfolioPerformancePeriod.Status.PUBLISHED,
    ).select_related("performance_period", "performance_period__fund__base_currency")
    latest_summary = summaries.first()
    return render(
        request,
        "fund/my_performance.html",
        {
            "page_title": "My Performance",
            "summaries": summaries,
            "latest_summary": latest_summary,
            "latest_published_period": PortfolioPerformancePeriod.objects.filter(fund=fund, status=PortfolioPerformancePeriod.Status.PUBLISHED).first(),
        },
    )


@login_required
def my_performance_detail(request, pk):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    summary = get_object_or_404(
        MemberPerformanceSummary.objects.select_related("performance_period", "member__user", "performance_period__fund__base_currency").filter(
            member=profile,
            member_visible=True,
            performance_period__fund=fund,
            performance_period__status=PortfolioPerformancePeriod.Status.PUBLISHED,
        ),
        pk=pk,
    )
    write_audit_log("member performance summary viewed", summary, actor=request.user, request=request)
    return render(request, "fund/my_performance_detail.html", {"page_title": summary.performance_period.period_reference, "summary": summary, "period": summary.performance_period})


@login_required
def performance_reports(request):
    require_performance_export(request.user)
    fund = current_fund_or_404()
    report = request.GET.get("report", "portfolio")
    period_id = request.GET.get("period")
    periods = performance_period_queryset_for_user(request.user, fund)
    selected_period = periods.filter(pk=period_id).first() if period_id else periods.first()
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="performance-{report}.csv"'
        writer = csv.writer(response)
        if report == "assets":
            writer.writerow(["period", "asset", "data_quality", "opening_value", "closing_value", "net_buys", "net_sells", "income", "fees", "total_return", "simple_return_percent"])
            rows = AssetPerformanceRecord.objects.filter(performance_period__fund=fund).select_related("performance_period", "asset")
            if selected_period:
                rows = rows.filter(performance_period=selected_period)
            for row in rows:
                writer.writerow([row.performance_period.period_reference, row.asset.name, row.data_quality, row.opening_value, row.closing_value, row.net_buys, row.net_sells, row.income, row.fees, row.total_return_amount, row.simple_return_percent])
        elif report == "members":
            writer.writerow(["period", "member", "visible", "data_quality", "opening_units", "closing_units", "opening_value", "closing_value", "contributions", "withdrawals", "gain_loss"])
            rows = MemberPerformanceSummary.objects.filter(performance_period__fund=fund).select_related("performance_period", "member__user")
            if selected_period:
                rows = rows.filter(performance_period=selected_period)
            for row in rows:
                writer.writerow([row.performance_period.period_reference, row.member.user.email, row.member_visible, row.data_quality, row.opening_units, row.closing_units, row.opening_value, row.closing_value, row.contributions, row.withdrawals, row.estimated_member_gain_loss])
        elif report == "unit-price":
            writer.writerow(["period", "start", "end", "unit_price_start", "unit_price_end", "unit_price_return_percent"])
            for period in periods:
                writer.writerow([period.period_reference, period.start_date, period.end_date, period.unit_price_start or "", period.unit_price_end or "", period.unit_price_return_percent or ""])
        elif report == "warnings":
            writer.writerow(["period", "type", "severity", "accepted", "message"])
            rows = PerformanceDataWarning.objects.filter(performance_period__fund=fund).select_related("performance_period")
            if selected_period:
                rows = rows.filter(performance_period=selected_period)
            for row in rows:
                writer.writerow([row.performance_period.period_reference, row.warning_type, row.severity, row.is_accepted, row.message])
        elif report == "published":
            writer.writerow(["period", "start", "end", "opening_nav", "closing_nav", "total_return", "unit_price_return_percent", "published_at"])
            for period in periods.filter(status=PortfolioPerformancePeriod.Status.PUBLISHED):
                writer.writerow([period.period_reference, period.start_date, period.end_date, period.opening_nav, period.closing_nav, period.total_return_amount, period.unit_price_return_percent or "", period.published_at or ""])
        elif report == "timeline":
            writer.writerow(["period", "decision", "actor", "previous_status", "new_status", "date", "reason"])
            rows = PerformanceReportDecision.objects.filter(performance_period__fund=fund).select_related("performance_period", "actor")
            if selected_period:
                rows = rows.filter(performance_period=selected_period)
            for row in rows:
                writer.writerow([row.performance_period.period_reference, row.decision_type, row.actor.email if row.actor else "System", row.previous_status, row.new_status, row.decision_date, row.reason])
        else:
            writer.writerow(["period", "type", "status", "start", "end", "opening_nav", "closing_nav", "net_contributions", "net_withdrawals", "investment_income", "fees", "total_return", "simple_return_percent"])
            for period in periods:
                writer.writerow([period.period_reference, period.period_type, period.status, period.start_date, period.end_date, period.opening_nav, period.closing_nav, period.net_contributions, period.net_withdrawals, period.investment_income, period.fees_and_expenses, period.total_return_amount, period.simple_return_percent])
        write_audit_log("performance report exported", selected_period or fund, actor=request.user, reason=report, request=request)
        return response
    return render(
        request,
        "fund/performance_reports.html",
        {
            "page_title": "Performance Reports",
            "report": report,
            "periods": periods[:50],
            "selected_period": selected_period,
            "asset_records": AssetPerformanceRecord.objects.filter(performance_period=selected_period).select_related("asset")[:100] if selected_period else [],
            "member_summaries": MemberPerformanceSummary.objects.filter(performance_period=selected_period).select_related("member__user")[:100] if selected_period else [],
            "warnings": PerformanceDataWarning.objects.filter(performance_period=selected_period)[:100] if selected_period else [],
            "decisions": PerformanceReportDecision.objects.filter(performance_period=selected_period).select_related("actor")[:100] if selected_period else [],
        },
    )


@login_required
def my_withdrawal_executions(request):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    executions = execution_queryset_for_user(request.user, fund)
    return render(
        request,
        "fund/my_withdrawal_executions.html",
        {"page_title": "My Withdrawal Executions", "executions": executions},
    )


@login_required
def my_withdrawal_execution_detail(request, pk):
    fund = current_fund_or_404()
    profile = user_profile(request.user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    execution = get_object_or_404(execution_queryset_for_user(request.user, fund), pk=pk, member=profile)
    return render(
        request,
        "fund/withdrawal_execution_detail.html",
        {
            "page_title": execution.execution_reference,
            "execution": execution,
            "decisions": execution.decisions.select_related("actor", "linked_governance_decision"),
            "evidence_items": execution.payment_evidence.select_related("uploaded_by", "verified_by", "currency"),
            "precondition_failures": [],
            "is_member_execution": True,
            "can_review": False,
            "can_approve": False,
            "can_execute": False,
            "can_upload_evidence": False,
            "can_verify_evidence": False,
            "can_reverse": False,
        },
    )


def _distribution_member_profile_or_403(user):
    profile = user_profile(user)
    if not profile:
        raise PermissionDenied("A member profile is required.")
    return profile


def distribution_declaration_queryset(fund):
    return DistributionDeclaration.objects.filter(fund=fund).select_related(
        "fund__base_currency",
        "currency",
        "monthly_valuation",
        "linked_governance_decision",
        "linked_ledger_transaction",
        "linked_reversal_ledger_transaction",
        "created_by",
        "reviewed_by",
        "approved_by",
        "posted_by",
        "completed_by",
    )


def distribution_entitlement_queryset_for_user(user, fund):
    queryset = DistributionEntitlement.objects.filter(
        distribution_declaration__fund=fund,
    ).select_related(
        "distribution_declaration",
        "member__user",
        "user",
        "currency",
        "linked_member_snapshot",
        "linked_payment_evidence",
        "linked_ledger_transaction",
    )
    if can_view_distributions(user):
        return queryset
    profile = _distribution_member_profile_or_403(user)
    policy = get_distribution_policy(fund)
    if not policy.member_visible:
        return queryset.none()
    return queryset.filter(member=profile).exclude(
        distribution_declaration__status__in=[
            DistributionDeclaration.Status.DRAFT,
            DistributionDeclaration.Status.CANCELLED,
        ]
    )


@login_required
def distribution_dashboard(request):
    fund = current_fund_or_404()
    if not can_view_distributions(request.user):
        return redirect("my_distributions")
    declarations = distribution_declaration_queryset(fund)
    entitlements = DistributionEntitlement.objects.filter(distribution_declaration__fund=fund)
    evidence = DistributionPaymentEvidence.objects.filter(distribution_declaration__fund=fund)
    cards = [
        ("Draft/Submitted", str(declarations.filter(status__in=[DistributionDeclaration.Status.DRAFT, DistributionDeclaration.Status.SUBMITTED, DistributionDeclaration.Status.UNDER_REVIEW]).count()), "Distribution preparation queue", "edit-3"),
        ("Awaiting Calculation", str(declarations.filter(status=DistributionDeclaration.Status.APPROVED).count()), "Approved, not calculated", "calculator"),
        ("Awaiting Posting", str(declarations.filter(status=DistributionDeclaration.Status.ENTITLEMENT_CALCULATED).count()), "Calculated, no ledger yet", "book-open"),
        ("Payment Evidence Pending", str(evidence.filter(verification_status=DistributionPaymentEvidence.VerificationStatus.PENDING).count()), "Manual/off-system evidence", "file-text"),
        ("Unpaid Entitlements", str(entitlements.exclude(payment_status=DistributionEntitlement.PaymentStatus.PAID).exclude(status__in=[DistributionEntitlement.Status.CANCELLED, DistributionEntitlement.Status.REVERSED]).count()), "Member payment status", "clock"),
        ("Completed This Year", str(declarations.filter(status=DistributionDeclaration.Status.COMPLETED, completed_at__year=timezone.localdate().year).count()), "Completed declarations", "check-circle"),
        ("Reversed", str(declarations.filter(status=DistributionDeclaration.Status.REVERSED).count()), "Correction history retained", "rotate-ccw"),
        ("Precondition Warnings", str(sum(len(validate_distribution_preconditions(row)["failures"]) + len(validate_distribution_preconditions(row)["warnings"]) for row in declarations[:20])), "Latest declaration checks", "alert-triangle"),
    ]
    return render(
        request,
        "fund/distribution_dashboard.html",
        {
            "page_title": "Member Distributions",
            "fund": fund,
            "cards": cards,
            "recent_declarations": declarations[:10],
            "recent_entitlements": entitlements.select_related("member__user", "currency", "distribution_declaration")[:10],
            "can_create": can_create_distribution_declarations(request.user),
            "can_edit_policy": can_edit_distribution_policy(request.user),
            "can_export": can_export_distributions(request.user),
        },
    )


@login_required
def distribution_declaration_list(request):
    require_distribution_view(request.user)
    fund = current_fund_or_404()
    status = request.GET.get("status", "")
    declarations = distribution_declaration_queryset(fund)
    if status:
        declarations = declarations.filter(status=status)
    return render(
        request,
        "fund/distribution_declaration_list.html",
        {
            "page_title": "Distribution Declarations",
            "declarations": declarations[:200],
            "status": status,
            "status_choices": DistributionDeclaration.Status.choices,
            "can_create": can_create_distribution_declarations(request.user),
        },
    )


@login_required
def distribution_declaration_new(request):
    require_distribution_create(request.user)
    fund = current_fund_or_404()
    policy = get_distribution_policy(fund)
    form = DistributionDeclarationForm(request.POST or None, fund=fund, policy=policy)
    if request.method == "POST" and form.is_valid():
        declaration = create_distribution_declaration(fund, request.user, form.cleaned_data, request=request)
        messages.success(request, "Distribution declaration created.")
        return redirect("distribution_declaration_detail", pk=declaration.pk)
    return render(
        request,
        "fund/distribution_declaration_form.html",
        {"page_title": "New Distribution Declaration", "form": form, "policy": policy},
    )


@login_required
def distribution_declaration_detail(request, pk):
    require_distribution_view(request.user)
    fund = current_fund_or_404()
    declaration = get_object_or_404(distribution_declaration_queryset(fund), pk=pk)
    checks = validate_distribution_preconditions(declaration, actor=request.user)
    return render(
        request,
        "fund/distribution_declaration_detail.html",
        {
            "page_title": declaration.declaration_reference,
            "declaration": declaration,
            "entitlements": declaration.entitlements.select_related("member__user", "currency")[:200],
            "evidence_items": declaration.payment_evidence.select_related("entitlement", "member__user", "uploaded_by", "verified_by", "currency")[:100],
            "decisions": declaration.decisions.select_related("actor", "entitlement", "payment_evidence", "linked_governance_decision")[:100],
            "checks": checks,
            "can_submit": can_create_distribution_declarations(request.user) and declaration.status == DistributionDeclaration.Status.DRAFT,
            "can_review": can_review_distributions(request.user) and declaration.status == DistributionDeclaration.Status.SUBMITTED,
            "can_approve": can_approve_distributions(request.user) and declaration.status in {DistributionDeclaration.Status.SUBMITTED, DistributionDeclaration.Status.UNDER_REVIEW},
            "can_calculate": can_calculate_distribution_entitlements(request.user) and declaration.status in {DistributionDeclaration.Status.DRAFT, DistributionDeclaration.Status.SUBMITTED, DistributionDeclaration.Status.UNDER_REVIEW, DistributionDeclaration.Status.APPROVED, DistributionDeclaration.Status.ENTITLEMENT_CALCULATED},
            "can_post": can_post_distribution_declarations(request.user) and declaration.status == DistributionDeclaration.Status.ENTITLEMENT_CALCULATED,
            "can_upload_evidence": can_upload_distribution_payment_evidence(request.user) and declaration.status in {DistributionDeclaration.Status.POSTED, DistributionDeclaration.Status.PAYMENT_IN_PROGRESS},
            "can_complete": can_complete_distribution_declarations(request.user) and declaration.status in {DistributionDeclaration.Status.POSTED, DistributionDeclaration.Status.PAYMENT_IN_PROGRESS},
            "can_cancel": can_approve_distributions(request.user) and declaration.status not in {DistributionDeclaration.Status.POSTED, DistributionDeclaration.Status.PAYMENT_IN_PROGRESS, DistributionDeclaration.Status.COMPLETED, DistributionDeclaration.Status.REVERSED},
            "can_reverse": can_reverse_distribution_declarations(request.user) and declaration.status in {DistributionDeclaration.Status.POSTED, DistributionDeclaration.Status.PAYMENT_IN_PROGRESS, DistributionDeclaration.Status.COMPLETED},
        },
    )


def _distribution_action_response(request, declaration, title, button_label, service_func, *, require_reason=False, show_governance=False, success_message="Distribution action completed."):
    form = DistributionActionForm(request.POST or None, require_reason=require_reason, show_governance=show_governance)
    if request.method == "POST" and form.is_valid():
        try:
            kwargs = {}
            if show_governance:
                kwargs["governance_decision"] = form.cleaned_data.get("linked_governance_decision")
            if service_func in {approve_distribution_declaration, reverse_distribution_declaration}:
                result = service_func(declaration, request.user, reason=form.cleaned_data.get("reason"), request=request, **kwargs)
            elif service_func in {submit_distribution_declaration}:
                result = service_func(declaration, request.user, request=request)
            elif service_func in {cancel_distribution_declaration}:
                result = service_func(declaration, request.user, form.cleaned_data.get("reason"), request=request)
            elif service_func in {review_distribution_declaration}:
                result = service_func(declaration, request.user, notes=form.cleaned_data.get("notes"), request=request)
            else:
                result = service_func(declaration, request.user, reason=form.cleaned_data.get("reason"), request=request)
            messages.success(request, success_message)
            return redirect("distribution_declaration_detail", pk=result.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/distribution_action.html", {"page_title": title, "object": declaration, "form": form, "button_label": button_label})


@login_required
def distribution_declaration_submit(request, pk):
    declaration = get_object_or_404(DistributionDeclaration, pk=pk)
    return _distribution_action_response(request, declaration, "Submit Distribution", "Submit", submit_distribution_declaration, success_message="Distribution declaration submitted.")


@login_required
def distribution_declaration_review(request, pk):
    declaration = get_object_or_404(DistributionDeclaration, pk=pk)
    return _distribution_action_response(request, declaration, "Review Distribution", "Mark under review", review_distribution_declaration, success_message="Distribution declaration marked under review.")


@login_required
def distribution_declaration_approve(request, pk):
    declaration = get_object_or_404(DistributionDeclaration, pk=pk)
    require_distribution_approval(request.user)
    return _distribution_action_response(request, declaration, "Approve Distribution", "Approve", approve_distribution_declaration, require_reason=True, show_governance=True, success_message="Distribution declaration approved.")


@login_required
def distribution_declaration_calculate(request, pk):
    declaration = get_object_or_404(DistributionDeclaration, pk=pk)
    if not can_calculate_distribution_entitlements(request.user):
        raise PermissionDenied("You do not have permission to calculate distribution entitlements.")
    form = DistributionActionForm(request.POST or None, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            result = calculate_distribution_entitlements(declaration, actor=request.user, request=request)
            if result["warnings"]:
                messages.warning(request, " ".join(result["warnings"]))
            messages.success(request, f"Calculated {len(result['entitlements'])} entitlement(s).")
            return redirect("distribution_declaration_entitlements", pk=declaration.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/distribution_action.html", {"page_title": "Calculate Entitlements", "object": declaration, "form": form, "button_label": "Calculate"})


@login_required
def distribution_declaration_post(request, pk):
    declaration = get_object_or_404(DistributionDeclaration, pk=pk)
    return _distribution_action_response(request, declaration, "Post Distribution", "Post", post_distribution_declaration, require_reason=True, success_message="Distribution declaration posted to immutable ledger.")


@login_required
def distribution_declaration_complete(request, pk):
    declaration = get_object_or_404(DistributionDeclaration, pk=pk)
    return _distribution_action_response(request, declaration, "Complete Distribution", "Complete", complete_distribution_declaration, require_reason=False, success_message="Distribution declaration completed.")


@login_required
def distribution_declaration_cancel(request, pk):
    declaration = get_object_or_404(DistributionDeclaration, pk=pk)
    return _distribution_action_response(request, declaration, "Cancel Distribution", "Cancel", cancel_distribution_declaration, require_reason=True, success_message="Distribution declaration cancelled.")


@login_required
def distribution_declaration_reverse(request, pk):
    declaration = get_object_or_404(DistributionDeclaration, pk=pk)
    return _distribution_action_response(request, declaration, "Reverse Distribution", "Reverse", reverse_distribution_declaration, require_reason=True, show_governance=True, success_message="Distribution declaration reversed with correction ledger.")


@login_required
def distribution_declaration_entitlements(request, pk):
    require_distribution_view(request.user)
    fund = current_fund_or_404()
    declaration = get_object_or_404(distribution_declaration_queryset(fund), pk=pk)
    return render(
        request,
        "fund/distribution_entitlement_list.html",
        {
            "page_title": "Distribution Entitlements",
            "declaration": declaration,
            "entitlements": declaration.entitlements.select_related("member__user", "currency", "linked_payment_evidence")[:300],
            "can_adjust": can_calculate_distribution_entitlements(request.user) and declaration.status not in {DistributionDeclaration.Status.POSTED, DistributionDeclaration.Status.PAYMENT_IN_PROGRESS, DistributionDeclaration.Status.COMPLETED, DistributionDeclaration.Status.REVERSED},
            "can_mark_paid": can_upload_distribution_payment_evidence(request.user) and declaration.status in {DistributionDeclaration.Status.POSTED, DistributionDeclaration.Status.PAYMENT_IN_PROGRESS},
        },
    )


@login_required
def distribution_entitlement_detail(request, pk):
    fund = current_fund_or_404()
    entitlement = get_object_or_404(distribution_entitlement_queryset_for_user(request.user, fund), pk=pk)
    is_member_view = not can_view_distributions(request.user)
    decisions = entitlement.decisions.select_related("actor", "payment_evidence") if not is_member_view else entitlement.decisions.filter(decision_type__in=[DistributionDecision.DecisionType.ENTITLEMENT_CALCULATED, DistributionDecision.DecisionType.PAYMENT_MARKED_PAID, DistributionDecision.DecisionType.REVERSED])
    return render(
        request,
        "fund/distribution_entitlement_detail.html",
        {
            "page_title": entitlement.entitlement_reference,
            "entitlement": entitlement,
            "decisions": decisions[:50],
            "evidence_items": entitlement.payment_evidence.select_related("uploaded_by", "verified_by", "currency")[:50],
            "is_member_view": is_member_view,
            "can_adjust": can_calculate_distribution_entitlements(request.user) and entitlement.status not in {DistributionEntitlement.Status.POSTED, DistributionEntitlement.Status.PAID, DistributionEntitlement.Status.REVERSED},
            "can_mark_paid": can_upload_distribution_payment_evidence(request.user) and entitlement.status in {DistributionEntitlement.Status.PAYMENT_PENDING, DistributionEntitlement.Status.PARTIALLY_PAID, DistributionEntitlement.Status.POSTED},
        },
    )


@login_required
def distribution_entitlement_adjust(request, pk):
    if not can_calculate_distribution_entitlements(request.user):
        raise PermissionDenied("You do not have permission to adjust distribution entitlements.")
    entitlement = get_object_or_404(DistributionEntitlement.objects.select_related("distribution_declaration"), pk=pk)
    form = DistributionEntitlementAdjustmentForm(request.POST or None, initial={"adjustment_amount": entitlement.adjustment_amount})
    if request.method == "POST" and form.is_valid():
        try:
            adjust_distribution_entitlement(entitlement, request.user, form.cleaned_data["adjustment_amount"], form.cleaned_data["reason"], request=request)
            messages.success(request, "Distribution entitlement adjusted.")
            return redirect("distribution_entitlement_detail", pk=pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/distribution_action.html", {"page_title": "Adjust Entitlement", "object": entitlement, "form": form, "button_label": "Adjust"})


@login_required
def distribution_entitlement_mark_paid(request, pk):
    if not can_upload_distribution_payment_evidence(request.user):
        raise PermissionDenied("You do not have permission to mark distribution entitlements paid.")
    entitlement = get_object_or_404(DistributionEntitlement.objects.select_related("distribution_declaration", "currency"), pk=pk)
    form = DistributionMarkPaidForm(request.POST or None, entitlement=entitlement)
    if request.method == "POST" and form.is_valid():
        try:
            mark_distribution_entitlement_paid(
                entitlement,
                request.user,
                amount=form.cleaned_data.get("amount") or entitlement.outstanding_amount,
                evidence=form.cleaned_data.get("evidence"),
                reason=form.cleaned_data.get("reason"),
                request=request,
            )
            messages.success(request, "Distribution entitlement payment recorded.")
            return redirect("distribution_entitlement_detail", pk=pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/distribution_action.html", {"page_title": "Mark Entitlement Paid", "object": entitlement, "form": form, "button_label": "Mark paid"})


@login_required
def distribution_evidence_upload(request, pk):
    if not can_upload_distribution_payment_evidence(request.user):
        raise PermissionDenied("You do not have permission to upload distribution payment evidence.")
    declaration = get_object_or_404(DistributionDeclaration.objects.select_related("currency", "fund"), pk=pk)
    form = DistributionPaymentEvidenceForm(request.POST or None, request.FILES or None, declaration=declaration)
    if request.method == "POST" and form.is_valid():
        try:
            evidence = upload_distribution_payment_evidence(
                declaration,
                request.user,
                evidence_data=form.cleaned_data,
                request=request,
            )
            messages.success(request, "Distribution payment evidence uploaded.")
            return redirect("distribution_declaration_detail", pk=evidence.distribution_declaration_id)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/distribution_evidence_form.html", {"page_title": "Upload Distribution Evidence", "form": form, "declaration": declaration})


@login_required
def distribution_evidence_verify(request, pk):
    evidence = get_object_or_404(DistributionPaymentEvidence.objects.select_related("distribution_declaration"), pk=pk)
    form = DistributionActionForm(request.POST or None, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            verify_distribution_payment_evidence(evidence, request.user, reason=form.cleaned_data.get("reason"), request=request)
            messages.success(request, "Distribution payment evidence verified.")
            return redirect("distribution_declaration_detail", pk=evidence.distribution_declaration_id)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/distribution_action.html", {"page_title": "Verify Evidence", "object": evidence, "form": form, "button_label": "Verify"})


@login_required
def distribution_evidence_reject(request, pk):
    evidence = get_object_or_404(DistributionPaymentEvidence.objects.select_related("distribution_declaration"), pk=pk)
    form = DistributionActionForm(request.POST or None, require_reason=True, show_governance=False)
    if request.method == "POST" and form.is_valid():
        try:
            reject_distribution_payment_evidence(evidence, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Distribution payment evidence rejected.")
            return redirect("distribution_declaration_detail", pk=evidence.distribution_declaration_id)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/distribution_action.html", {"page_title": "Reject Evidence", "object": evidence, "form": form, "button_label": "Reject"})


@login_required
def distribution_evidence_download(request, pk):
    evidence = get_object_or_404(DistributionPaymentEvidence.objects.select_related("distribution_declaration", "member"), pk=pk)
    protected_distribution_evidence_download(evidence, request.user)
    if not evidence.file:
        raise Http404("No evidence file is attached.")
    return protected_file_response(evidence.file, evidence.file.name.split("/")[-1])


@login_required
def distribution_policy(request):
    fund = current_fund_or_404()
    policy = get_distribution_policy(fund)
    if not (can_edit_distribution_policy(request.user) or can_view_distributions(request.user)):
        raise PermissionDenied("You do not have permission to view distribution policy.")
    can_edit = can_edit_distribution_policy(request.user)
    form = DistributionPolicyForm(request.POST or None, instance=policy)
    if request.method == "POST":
        if not can_edit:
            raise PermissionDenied("Only a Founder Admin can edit distribution policy.")
        if form.is_valid():
            update_distribution_policy(policy, request.user, request=request, **form.cleaned_data)
            messages.success(request, "Distribution policy updated.")
            return redirect("distribution_policy")
    return render(request, "fund/distribution_policy.html", {"page_title": "Distribution Policy", "policy": policy, "form": form, "can_edit": can_edit})


@login_required
def distribution_reports(request):
    require_distribution_export(request.user)
    fund = current_fund_or_404()
    report = request.GET.get("report", "declarations")
    reports = [
        "declarations",
        "entitlements",
        "payments",
        "evidence",
        "unpaid",
        "reversed",
        "governance",
        "timeline",
        "member-summary",
    ]
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="distributions-{report}.csv"'
        writer = csv.writer(response)
        if report == "entitlements":
            writer.writerow(["declaration", "entitlement", "member", "status", "gross", "adjustment", "net", "paid", "outstanding", "payment_status"])
            for entitlement in DistributionEntitlement.objects.filter(distribution_declaration__fund=fund).select_related("distribution_declaration", "member__user"):
                writer.writerow([entitlement.distribution_declaration.declaration_reference, entitlement.entitlement_reference, entitlement.member.user.email, entitlement.status, entitlement.gross_amount, entitlement.adjustment_amount, entitlement.net_amount, entitlement.paid_amount, entitlement.outstanding_amount, entitlement.payment_status])
        elif report in {"payments", "evidence"}:
            writer.writerow(["declaration", "evidence", "member", "type", "amount", "payment_date", "status", "uploaded_by", "verified_by"])
            for evidence in DistributionPaymentEvidence.objects.filter(distribution_declaration__fund=fund).select_related("distribution_declaration", "member__user", "uploaded_by", "verified_by"):
                writer.writerow([evidence.distribution_declaration.declaration_reference, evidence.evidence_reference, evidence.member.user.email if evidence.member else "", evidence.evidence_type, evidence.amount, evidence.payment_date, evidence.verification_status, evidence.uploaded_by.email if evidence.uploaded_by else "", evidence.verified_by.email if evidence.verified_by else ""])
        elif report == "unpaid":
            writer.writerow(["declaration", "entitlement", "member", "net", "paid", "outstanding", "payment_status"])
            for entitlement in DistributionEntitlement.objects.filter(distribution_declaration__fund=fund).exclude(payment_status=DistributionEntitlement.PaymentStatus.PAID).select_related("distribution_declaration", "member__user"):
                writer.writerow([entitlement.distribution_declaration.declaration_reference, entitlement.entitlement_reference, entitlement.member.user.email, entitlement.net_amount, entitlement.paid_amount, entitlement.outstanding_amount, entitlement.payment_status])
        elif report == "reversed":
            writer.writerow(["declaration", "status", "reversal_reason", "ledger", "reversal_ledger"])
            for declaration in distribution_declaration_queryset(fund).filter(status=DistributionDeclaration.Status.REVERSED):
                writer.writerow([declaration.declaration_reference, declaration.status, declaration.reversal_reason, declaration.linked_ledger_transaction_id, declaration.linked_reversal_ledger_transaction_id])
        elif report == "governance":
            writer.writerow(["declaration", "status", "governance_decision", "governance_status"])
            for declaration in distribution_declaration_queryset(fund):
                decision = declaration.linked_governance_decision
                writer.writerow([declaration.declaration_reference, declaration.status, decision.title if decision else "", decision.status if decision else ""])
        elif report == "timeline":
            writer.writerow(["declaration", "decision_type", "actor", "previous_status", "new_status", "decision_date", "reason"])
            for decision in DistributionDecision.objects.filter(distribution_declaration__fund=fund).select_related("distribution_declaration", "actor"):
                writer.writerow([decision.distribution_declaration.declaration_reference, decision.decision_type, decision.actor.email if decision.actor else "", decision.previous_status, decision.new_status, decision.decision_date, decision.reason])
        elif report == "member-summary":
            writer.writerow(["member", "gross", "adjustment", "net", "paid", "outstanding"])
            for profile in MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).select_related("user"):
                rows = DistributionEntitlement.objects.filter(distribution_declaration__fund=fund, member=profile)
                writer.writerow([profile.user.email, rows.aggregate(total=Sum("gross_amount")).get("total") or Decimal("0.00"), rows.aggregate(total=Sum("adjustment_amount")).get("total") or Decimal("0.00"), rows.aggregate(total=Sum("net_amount")).get("total") or Decimal("0.00"), rows.aggregate(total=Sum("paid_amount")).get("total") or Decimal("0.00"), rows.aggregate(total=Sum("outstanding_amount")).get("total") or Decimal("0.00")])
        else:
            writer.writerow(["reference", "title", "type", "status", "source_basis", "amount", "basis", "valuation", "ledger", "created_at"])
            for declaration in distribution_declaration_queryset(fund):
                writer.writerow([declaration.declaration_reference, declaration.title, declaration.distribution_type, declaration.status, declaration.source_basis, declaration.total_distribution_amount, declaration.entitlement_basis, declaration.monthly_valuation_id or "", declaration.linked_ledger_transaction_id or "", declaration.created_at])
        write_audit_log("distribution report exported", fund, actor=request.user, reason=report, request=request)
        return response
    return render(
        request,
        "fund/distribution_reports.html",
        {
            "page_title": "Distribution Reports",
            "reports": reports,
            "selected_report": report,
            "issues": reconcile_distribution_declarations(fund),
        },
    )


@login_required
def my_distributions(request):
    fund = current_fund_or_404()
    profile = _distribution_member_profile_or_403(request.user)
    entitlements = distribution_entitlement_queryset_for_user(request.user, fund).filter(member=profile)
    active_entitlements = entitlements.exclude(
        status__in=[DistributionEntitlement.Status.CANCELLED, DistributionEntitlement.Status.REVERSED],
    )
    latest = entitlements.order_by("-created_at").first()
    return render(
        request,
        "fund/my_distributions.html",
        {
            "page_title": "My Member Distributions",
            "entitlements": entitlements[:100],
            "latest_entitlement": latest,
            "outstanding_total": active_entitlements.aggregate(total=Sum("outstanding_amount")).get("total") or Decimal("0.00"),
        },
    )


@login_required
def my_distribution_detail(request, pk):
    fund = current_fund_or_404()
    profile = _distribution_member_profile_or_403(request.user)
    entitlement = get_object_or_404(distribution_entitlement_queryset_for_user(request.user, fund), pk=pk, member=profile)
    return render(
        request,
        "fund/distribution_entitlement_detail.html",
        {
            "page_title": entitlement.entitlement_reference,
            "entitlement": entitlement,
            "decisions": entitlement.decisions.filter(decision_type__in=[DistributionDecision.DecisionType.ENTITLEMENT_CALCULATED, DistributionDecision.DecisionType.PAYMENT_MARKED_PAID, DistributionDecision.DecisionType.REVERSED])[:50],
            "evidence_items": entitlement.payment_evidence.select_related("uploaded_by", "verified_by", "currency")[:50],
            "is_member_view": True,
            "can_adjust": False,
            "can_mark_paid": False,
        },
    )


def _notification_user_messages(user):
    return NotificationMessage.objects.filter(
        Q(recipient_user=user) | Q(recipient_email__iexact=getattr(user, "email", ""))
    ).exclude(status=NotificationMessage.Status.SKIPPED)


@login_required
def notification_dashboard(request):
    require_notification_view(request.user)
    policy = get_notification_policy()
    messages_qs = NotificationMessage.objects.all()
    context = {
        "page_title": "Notifications",
        "policy": policy,
        "email_backend": settings.EMAIL_BACKEND,
        "queued_count": messages_qs.filter(status=NotificationMessage.Status.QUEUED).count(),
        "failed_count": messages_qs.filter(status=NotificationMessage.Status.FAILED).count(),
        "sent_today_count": messages_qs.filter(status=NotificationMessage.Status.SENT, sent_at__date=timezone.localdate()).count(),
        "template_count": NotificationTemplate.objects.count(),
        "active_template_count": NotificationTemplate.objects.filter(status=NotificationTemplate.Status.ACTIVE).count(),
        "recent_messages": messages_qs.select_related("recipient_user", "template")[:10],
        "recent_events": NotificationEventLog.objects.select_related("actor", "message")[:10],
        "can_manage": can_manage_notifications(request.user),
        "can_edit_templates": can_edit_notification_templates(request.user),
        "can_edit_policy": can_edit_notification_policy(request.user),
        "can_export": can_export_notifications(request.user),
    }
    return render(request, "fund/notification_dashboard.html", context)


@login_required
def notification_outbox_list(request):
    require_notification_view(request.user)
    status = request.GET.get("status", "")
    event_type = request.GET.get("event_type", "")
    messages_qs = NotificationMessage.objects.select_related("recipient_user", "template", "created_by")
    if status:
        messages_qs = messages_qs.filter(status=status)
    if event_type:
        messages_qs = messages_qs.filter(event_type=event_type)
    return render(
        request,
        "fund/notification_outbox_list.html",
        {
            "page_title": "Notification Outbox",
            "messages_qs": messages_qs[:200],
            "status": status,
            "event_type": event_type,
            "status_choices": NotificationMessage.Status.choices,
            "event_choices": NOTIFICATION_EVENT_TYPE_CHOICES,
            "can_manage": can_manage_notifications(request.user),
        },
    )


@login_required
def notification_outbox_detail(request, pk):
    require_notification_view(request.user)
    message = get_object_or_404(NotificationMessage.objects.select_related("recipient_user", "template", "created_by"), pk=pk)
    return render(
        request,
        "fund/notification_outbox_detail.html",
        {
            "page_title": message.message_reference,
            "message": message,
            "events": message.event_logs.select_related("actor")[:50],
            "can_manage": can_manage_notifications(request.user),
        },
    )


@login_required
def notification_outbox_send(request, pk):
    require_notification_manage(request.user)
    message = get_object_or_404(NotificationMessage, pk=pk)
    if request.method == "POST":
        form = NotificationActionForm(request.POST)
        if form.is_valid():
            if message.status == NotificationMessage.Status.DRAFT:
                message = queue_notification_message(message, actor=request.user)
            message = send_notification_message(message, actor=request.user)
            if message.status == NotificationMessage.Status.SENT:
                messages.success(request, "Notification sent.")
            elif message.status == NotificationMessage.Status.SKIPPED:
                messages.warning(request, "Notification was skipped by policy.")
            else:
                messages.error(request, f"Notification was not sent: {message.failure_reason}")
            return redirect("notification_outbox_detail", pk=message.pk)
    else:
        form = NotificationActionForm()
    return render(
        request,
        "fund/notification_action.html",
        {"page_title": "Send notification", "message": message, "form": form, "action_label": "Send now"},
    )


@login_required
def notification_outbox_retry(request, pk):
    require_notification_manage(request.user)
    message = get_object_or_404(NotificationMessage, pk=pk)
    if request.method == "POST":
        form = NotificationActionForm(request.POST)
        if form.is_valid():
            if message.status != NotificationMessage.Status.FAILED:
                raise ValidationError("Only failed notifications can be retried.")
            message.retry_count += 1
            message.status = NotificationMessage.Status.QUEUED
            message.queued_at = timezone.now()
            message.failure_reason = ""
            message.save(update_fields=["retry_count", "status", "queued_at", "failure_reason", "updated_at"])
            write_audit_log("notification retry requested", message, actor=request.user, reason=form.cleaned_data.get("reason"), request=request)
            message = send_notification_message(message, actor=request.user)
            if message.status == NotificationMessage.Status.SENT:
                messages.success(request, "Notification retry sent.")
            else:
                messages.error(request, f"Notification retry failed: {message.failure_reason}")
            return redirect("notification_outbox_detail", pk=message.pk)
    else:
        form = NotificationActionForm()
    return render(
        request,
        "fund/notification_action.html",
        {"page_title": "Retry notification", "message": message, "form": form, "action_label": "Retry now"},
    )


@login_required
def notification_outbox_cancel(request, pk):
    require_notification_manage(request.user)
    message = get_object_or_404(NotificationMessage, pk=pk)
    if request.method == "POST":
        form = NotificationActionForm(request.POST, require_reason=True)
        if form.is_valid():
            cancel_notification_message(message, request.user, form.cleaned_data["reason"])
            messages.success(request, "Notification cancelled.")
            return redirect("notification_outbox_detail", pk=message.pk)
    else:
        form = NotificationActionForm(require_reason=True)
    return render(
        request,
        "fund/notification_action.html",
        {"page_title": "Cancel notification", "message": message, "form": form, "action_label": "Cancel notification"},
    )


@login_required
def notification_template_list(request):
    require_notification_view(request.user)
    event_type = request.GET.get("event_type", "")
    templates = NotificationTemplate.objects.select_related("created_by", "updated_by")
    if event_type:
        templates = templates.filter(event_type=event_type)
    return render(
        request,
        "fund/notification_template_list.html",
        {
            "page_title": "Notification Templates",
            "templates": templates[:200],
            "event_type": event_type,
            "event_choices": NOTIFICATION_EVENT_TYPE_CHOICES,
            "can_edit": can_edit_notification_templates(request.user),
        },
    )


@login_required
def notification_template_new(request):
    require_notification_template_edit(request.user)
    if request.method == "POST":
        form = NotificationTemplateForm(request.POST)
        if form.is_valid():
            template = form.save(commit=False)
            template.template_reference = notification_reference("FPF-NTPL")
            template.created_by = request.user
            template.updated_by = request.user
            template.save()
            write_audit_log("notification template created", template, actor=request.user, request=request)
            messages.success(request, "Notification template created.")
            return redirect("notification_template_detail", pk=template.pk)
    else:
        form = NotificationTemplateForm()
    return render(request, "fund/notification_template_form.html", {"page_title": "New Notification Template", "form": form})


@login_required
def notification_template_detail(request, pk):
    require_notification_view(request.user)
    template = get_object_or_404(NotificationTemplate.objects.select_related("created_by", "updated_by"), pk=pk)
    return render(
        request,
        "fund/notification_template_detail.html",
        {
            "page_title": template.name,
            "template": template,
            "messages_qs": template.messages.select_related("recipient_user")[:20],
            "can_edit": can_edit_notification_templates(request.user),
        },
    )


@login_required
def notification_template_edit(request, pk):
    require_notification_template_edit(request.user)
    template = get_object_or_404(NotificationTemplate, pk=pk)
    if request.method == "POST":
        form = NotificationTemplateForm(request.POST, instance=template)
        if form.is_valid():
            updated = form.save(commit=False)
            updated.updated_by = request.user
            updated.save()
            write_audit_log("notification template updated", updated, actor=request.user, request=request)
            messages.success(request, "Notification template updated.")
            return redirect("notification_template_detail", pk=updated.pk)
    else:
        form = NotificationTemplateForm(instance=template)
    return render(request, "fund/notification_template_form.html", {"page_title": "Edit Notification Template", "form": form, "template": template})


@login_required
def notification_policy(request):
    require_notification_policy_edit(request.user)
    policy = get_notification_policy()
    if request.method == "POST":
        form = NotificationPolicyForm(request.POST, instance=policy)
        if form.is_valid():
            policy = form.save()
            write_audit_log("notification policy updated", policy, actor=request.user, request=request)
            messages.success(request, "Notification policy updated.")
            return redirect("notification_policy")
    else:
        form = NotificationPolicyForm(instance=policy)
    return render(
        request,
        "fund/notification_policy.html",
        {"page_title": "Notification Policy", "form": form, "policy": policy, "email_backend": settings.EMAIL_BACKEND},
    )


@login_required
def notification_event_list(request):
    require_notification_view(request.user)
    status = request.GET.get("status", "")
    event_type = request.GET.get("event_type", "")
    events = NotificationEventLog.objects.select_related("actor", "recipient_user", "message")
    if status:
        events = events.filter(status=status)
    if event_type:
        events = events.filter(event_type=event_type)
    return render(
        request,
        "fund/notification_event_list.html",
        {
            "page_title": "Notification Events",
            "events": events[:300],
            "status": status,
            "event_type": event_type,
            "status_choices": NotificationEventLog.Status.choices,
            "event_choices": NOTIFICATION_EVENT_TYPE_CHOICES,
        },
    )


@login_required
def notification_reports(request):
    require_notification_export(request.user)
    report = request.GET.get("report", "outbox")
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="notifications-{report}.csv"'
        writer = csv.writer(response)
        if report == "events":
            writer.writerow(["reference", "event_type", "status", "recipient_email", "related_type", "related_id", "created_at", "details"])
            for event in NotificationEventLog.objects.all()[:1000]:
                writer.writerow([event.event_reference, event.event_type, event.status, event.recipient_email, event.related_object_type, event.related_object_id, event.created_at, event.details])
        elif report == "templates":
            writer.writerow(["reference", "name", "event_type", "template_type", "status", "system_default", "member_visible"])
            for template in NotificationTemplate.objects.all()[:1000]:
                writer.writerow([template.template_reference, template.name, template.event_type, template.template_type, template.status, template.is_system_default, template.visible_to_members])
        elif report == "preferences":
            writer.writerow(["user", "event_type", "email_enabled", "in_app_enabled", "digest_enabled"])
            for preference in NotificationPreference.objects.select_related("user")[:1000]:
                writer.writerow([preference.user.email, preference.event_type, preference.email_enabled, preference.in_app_enabled, preference.digest_enabled])
        else:
            writer.writerow(["reference", "event_type", "channel", "recipient_email", "status", "priority", "queued_at", "sent_at", "failed_at", "failure_reason"])
            rows = NotificationMessage.objects.all()
            if report == "failed":
                rows = rows.filter(status=NotificationMessage.Status.FAILED)
            elif report == "sent":
                rows = rows.filter(status=NotificationMessage.Status.SENT)
            for message in rows[:1000]:
                writer.writerow([message.message_reference, message.event_type, message.channel, message.recipient_email, message.status, message.priority, message.queued_at, message.sent_at, message.failed_at, message.failure_reason])
        write_audit_log("notification report exported", get_notification_policy(), actor=request.user, reason=report, request=request)
        return response
    return render(
        request,
        "fund/notification_reports.html",
        {
            "page_title": "Notification Reports",
            "report": report,
            "outbox_count": NotificationMessage.objects.count(),
            "failed_count": NotificationMessage.objects.filter(status=NotificationMessage.Status.FAILED).count(),
            "sent_count": NotificationMessage.objects.filter(status=NotificationMessage.Status.SENT).count(),
            "event_count": NotificationEventLog.objects.count(),
            "template_count": NotificationTemplate.objects.count(),
            "preference_count": NotificationPreference.objects.count(),
        },
    )


@login_required
def my_notifications(request):
    messages_qs = _notification_user_messages(request.user).select_related("template")[:100]
    return render(request, "fund/my_notifications.html", {"page_title": "My Notifications", "messages_qs": messages_qs})


@login_required
def my_notification_preferences(request):
    if request.method == "POST":
        form = NotificationPreferenceForm(request.POST)
        if form.is_valid():
            event_type = form.cleaned_data["event_type"]
            preference, _ = NotificationPreference.objects.get_or_create(user=request.user, event_type=event_type)
            preference.email_enabled = form.cleaned_data["email_enabled"]
            preference.in_app_enabled = form.cleaned_data["in_app_enabled"]
            preference.digest_enabled = form.cleaned_data["digest_enabled"]
            preference.save()
            write_audit_log("notification preference updated", preference, actor=request.user, request=request)
            messages.success(request, "Notification preference updated.")
            return redirect("my_notification_preferences")
    preferences = {preference.event_type: preference for preference in NotificationPreference.objects.filter(user=request.user)}
    rows = []
    for event_type, label in NOTIFICATION_EVENT_TYPE_CHOICES:
        preference = preferences.get(event_type)
        rows.append(
            {
                "event_type": event_type,
                "label": label,
                "preference": preference,
                "form": NotificationPreferenceForm(instance=preference, initial={"event_type": event_type}),
            }
        )
    return render(request, "fund/my_notification_preferences.html", {"page_title": "My Notification Preferences", "rows": rows})


@login_required
def governance_dashboard(request):
    require_governance_view(request.user)
    visible_documents = visible_governance_documents_for_user(request.user)
    current_constitution = visible_documents.filter(document_type=GovernanceDocument.DocumentType.CONSTITUTION, is_current=True).first()
    current_withdrawal_policy = visible_documents.filter(document_type=GovernanceDocument.DocumentType.WITHDRAWAL_POLICY, is_current=True).first()
    if can_view_all_governance(request.user):
        pending_documents = GovernanceDocument.objects.filter(status__in=[GovernanceDocument.Status.DRAFT, GovernanceDocument.Status.UNDER_REVIEW]).count()
        pending_acknowledgements = DocumentAcknowledgement.objects.filter(status=DocumentAcknowledgement.Status.PENDING).count()
        overdue_acknowledgements = DocumentAcknowledgement.objects.filter(status=DocumentAcknowledgement.Status.OVERDUE).count()
        open_scenarios = ScenarioTest.objects.filter(status__in=[ScenarioTest.Status.OPEN, ScenarioTest.Status.UNDER_REVIEW]).count()
        high_risk = ScenarioTest.objects.filter(
            status__in=[ScenarioTest.Status.OPEN, ScenarioTest.Status.UNDER_REVIEW],
            risk_rating__in=[ScenarioTest.RiskRating.HIGH, ScenarioTest.RiskRating.CRITICAL],
        ).count()
        recent_decisions = GovernanceDecision.objects.exclude(status=GovernanceDecision.Status.DRAFT)[:8]
    else:
        profile = user_profile(request.user)
        pending_acknowledgements = DocumentAcknowledgement.objects.filter(
            member=profile,
            status__in=[DocumentAcknowledgement.Status.PENDING, DocumentAcknowledgement.Status.OVERDUE],
        ).count() if profile else 0
        overdue_acknowledgements = DocumentAcknowledgement.objects.filter(member=profile, status=DocumentAcknowledgement.Status.OVERDUE).count() if profile else 0
        pending_documents = visible_documents.filter(is_current=True).count()
        open_scenarios = 0
        high_risk = 0
        recent_decisions = GovernanceDecision.objects.filter(
            status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
        )[:8]
    cards = [
        ("Current Constitution", current_constitution.version if current_constitution else "Unavailable", current_constitution.title if current_constitution else "Upload and approve a constitution", "book-open"),
        ("Withdrawal Policy", current_withdrawal_policy.version if current_withdrawal_policy else "Unavailable", current_withdrawal_policy.title if current_withdrawal_policy else "Upload and approve a policy", "file-text"),
        ("Documents Pending Approval", str(pending_documents), "Draft or under-review documents", "upload"),
        ("Acknowledgements Pending", str(pending_acknowledgements), "Member requirements", "check-square"),
        ("Overdue Acknowledgements", str(overdue_acknowledgements), "Needs follow-up", "alert-circle"),
        ("Open Scenario Tests", str(open_scenarios), "Governance rule exercises", "activity"),
        ("High/Critical Gaps", str(high_risk), "Dashboard-visible risks", "alert-triangle"),
        ("Recent Decisions", str(recent_decisions.count() if hasattr(recent_decisions, "count") else len(recent_decisions)), "Governance decision trail", "clipboard"),
    ]
    return render(
        request,
        "fund/governance_dashboard.html",
        {
            "page_title": "Governance",
            "cards": cards,
            "recent_documents": visible_documents[:8],
            "recent_decisions": recent_decisions,
            "can_upload": can_upload_governance_documents(request.user),
            "can_create": can_create_governance_records(request.user),
            "can_report": can_view_governance_reports(request.user),
        },
    )


@login_required
def governance_document_list(request):
    require_governance_view(request.user)
    documents = visible_governance_documents_for_user(request.user)
    return render(
        request,
        "fund/governance_document_list.html",
        {
            "page_title": "Governance Documents",
            "documents": documents,
            "can_upload": can_upload_governance_documents(request.user),
        },
    )


@login_required
def governance_document_upload(request):
    if not can_upload_governance_documents(request.user):
        raise PermissionDenied("You do not have permission to upload governance documents.")
    form = GovernanceDocumentForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            document = upload_governance_document(
                title=form.cleaned_data["title"],
                document_type=form.cleaned_data["document_type"],
                version=form.cleaned_data["version"],
                file=form.cleaned_data["file"],
                uploaded_by=request.user,
                summary=form.cleaned_data.get("summary", ""),
                effective_date=form.cleaned_data.get("effective_date"),
                visibility=form.cleaned_data["visibility"],
                requires_acknowledgement=form.cleaned_data.get("requires_acknowledgement", False),
                acknowledgement_due_days=form.cleaned_data.get("acknowledgement_due_days"),
                notes=form.cleaned_data.get("notes", ""),
                request=request,
            )
            messages.success(request, "Governance document uploaded.")
            return redirect("governance_document_detail", pk=document.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/governance_document_form.html", {"page_title": "Upload Document", "form": form})


@login_required
def governance_document_detail(request, pk):
    document = get_object_or_404(
        GovernanceDocument.objects.select_related("uploaded_by", "approved_by", "supersedes"),
        pk=pk,
    )
    if not can_view_governance_document(request.user, document):
        raise PermissionDenied("You do not have permission to view this governance document.")
    acknowledgements = document.acknowledgements.select_related("member__user", "member__role") if can_view_all_governance(request.user) else document.acknowledgements.none()
    return render(
        request,
        "fund/governance_document_detail.html",
        {
            "page_title": document.title,
            "document": document,
            "acknowledgements": acknowledgements,
            "can_approve": can_approve_governance(request.user),
            "can_generate_ack": can_generate_document_acknowledgements(request.user),
        },
    )


@login_required
def governance_document_download(request, pk):
    document = get_object_or_404(
        GovernanceDocument.objects.select_related("uploaded_by", "approved_by", "supersedes"),
        pk=pk,
    )
    if not can_view_governance_document(request.user, document):
        write_audit_log("denied access attempt to sensitive area", document, actor=request.user, reason="Governance document download denied", request=request)
        raise PermissionDenied("You do not have permission to download this governance document.")
    filename = document.file.name.rsplit("/", 1)[-1]
    write_audit_log("governance document downloaded", document, actor=request.user, request=request)
    return protected_file_response(document.file, filename)


@login_required
def governance_document_approve(request, pk):
    require_governance_approval(request.user)
    document = get_object_or_404(GovernanceDocument, pk=pk)
    form = GovernanceActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            document = approve_governance_document(document, request.user, reason=form.cleaned_data.get("reason"), request=request)
            messages.success(request, "Governance document approved and marked current.")
            return redirect("governance_document_detail", pk=document.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/governance_action.html", {"page_title": "Approve Document", "form": form, "object": document, "action_label": "Approve"})


@login_required
def governance_document_supersede(request, pk):
    require_governance_approval(request.user)
    old_document = get_object_or_404(GovernanceDocument, pk=pk)
    form = GovernanceDocumentForm(request.POST or None, request.FILES or None, fixed_document_type=old_document.document_type)
    if request.method == "POST" and form.is_valid():
        try:
            new_document = upload_governance_document(
                title=form.cleaned_data["title"],
                document_type=old_document.document_type,
                version=form.cleaned_data["version"],
                file=form.cleaned_data["file"],
                uploaded_by=request.user,
                summary=form.cleaned_data.get("summary", ""),
                effective_date=form.cleaned_data.get("effective_date"),
                visibility=form.cleaned_data["visibility"],
                requires_acknowledgement=form.cleaned_data.get("requires_acknowledgement", False),
                acknowledgement_due_days=form.cleaned_data.get("acknowledgement_due_days"),
                notes=form.cleaned_data.get("notes", ""),
                supersedes=old_document,
                request=request,
            )
            new_document = supersede_governance_document(old_document, new_document, request.user, reason=f"Supersedes {old_document.title} v{old_document.version}", request=request)
            messages.success(request, "Governance document superseded.")
            return redirect("governance_document_detail", pk=new_document.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/governance_document_form.html", {"page_title": "Supersede Document", "form": form, "superseded_document": old_document})


@login_required
def governance_document_archive(request, pk):
    require_governance_approval(request.user)
    document = get_object_or_404(GovernanceDocument, pk=pk)
    form = GovernanceActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            document = archive_governance_document(document, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Governance document archived.")
            return redirect("governance_document_detail", pk=document.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/governance_action.html", {"page_title": "Archive Document", "form": form, "object": document, "action_label": "Archive"})


@login_required
def governance_document_acknowledgements(request, pk):
    document = get_object_or_404(GovernanceDocument, pk=pk)
    if not can_view_all_governance(request.user):
        raise PermissionDenied("You do not have permission to view acknowledgement status.")
    if request.method == "POST":
        if not can_generate_document_acknowledgements(request.user):
            raise PermissionDenied("You do not have permission to generate acknowledgements.")
        try:
            generated = generate_acknowledgements_for_document(document, request.user)
            messages.success(request, f"Generated or found {len(generated)} acknowledgement requirement(s).")
            return redirect("governance_document_acknowledgements", pk=document.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/governance_acknowledgement_list.html",
        {
            "page_title": "Document Acknowledgements",
            "document": document,
            "acknowledgements": document.acknowledgements.select_related("member__user", "member__role"),
            "can_generate": can_generate_document_acknowledgements(request.user),
            "can_waive": can_approve_governance(request.user),
        },
    )


@login_required
def governance_acknowledgement_list(request):
    profile = user_profile(request.user)
    if can_view_all_governance(request.user):
        acknowledgements = DocumentAcknowledgement.objects.select_related("document", "member__user", "member__role")
    elif profile:
        acknowledgements = DocumentAcknowledgement.objects.filter(member=profile).select_related("document", "member__user")
    else:
        acknowledgements = DocumentAcknowledgement.objects.none()
    return render(
        request,
        "fund/governance_acknowledgement_list.html",
        {
            "page_title": "Acknowledgements",
            "acknowledgements": acknowledgements,
            "document": None,
            "can_generate": False,
            "can_waive": can_approve_governance(request.user),
        },
    )


@login_required
def governance_acknowledgement_acknowledge(request, pk):
    acknowledgement = get_object_or_404(DocumentAcknowledgement.objects.select_related("document", "member__user"), pk=pk)
    profile = user_profile(request.user)
    if not profile or acknowledgement.member_id != profile.id:
        raise PermissionDenied("You can only acknowledge your own document requirements.")
    initial_text = f"I acknowledge {acknowledgement.document.title} version {acknowledgement.document.version}."
    form = DocumentAcknowledgementForm(request.POST or None, initial={"acknowledgement_text": initial_text})
    if request.method == "POST" and form.is_valid():
        try:
            acknowledgement = acknowledge_document(
                acknowledgement,
                request.user,
                acknowledgement_text=form.cleaned_data["acknowledgement_text"],
                request=request,
            )
            messages.success(request, "Document acknowledged.")
            return redirect("governance_acknowledgements")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/governance_acknowledge.html",
        {"page_title": "Acknowledge Document", "acknowledgement": acknowledgement, "form": form},
    )


@login_required
def governance_acknowledgement_waive(request, pk):
    require_governance_approval(request.user)
    acknowledgement = get_object_or_404(DocumentAcknowledgement.objects.select_related("document", "member__user"), pk=pk)
    form = GovernanceActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            acknowledgement = waive_acknowledgement(acknowledgement, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Acknowledgement waived.")
            return redirect("governance_document_acknowledgements", pk=acknowledgement.document_id)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/governance_action.html", {"page_title": "Waive Acknowledgement", "form": form, "object": acknowledgement, "action_label": "Waive"})


@login_required
def my_acknowledgements(request):
    return governance_acknowledgement_list(request)


@login_required
def governance_decision_list(request):
    require_governance_view(request.user)
    if can_view_all_governance(request.user):
        decisions = GovernanceDecision.objects.select_related("proposed_by", "approved_by", "linked_document")
    else:
        visible_document_ids = visible_governance_documents_for_user(request.user).values_list("id", flat=True)
        decisions = GovernanceDecision.objects.filter(
            status__in=[GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED],
        ).filter(linked_document_id__in=visible_document_ids)
    return render(
        request,
        "fund/governance_decision_list.html",
        {"page_title": "Governance Decisions", "decisions": decisions, "can_create": can_create_governance_records(request.user)},
    )


@login_required
def governance_decision_create(request):
    require_governance_record_create(request.user)
    form = GovernanceDecisionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            decision = create_governance_decision(
                title=form.cleaned_data["title"],
                decision_type=form.cleaned_data["decision_type"],
                description=form.cleaned_data["description"],
                rationale=form.cleaned_data.get("rationale", ""),
                proposed_by=request.user,
                voting_method=form.cleaned_data["voting_method"],
                votes_for=form.cleaned_data.get("votes_for"),
                votes_against=form.cleaned_data.get("votes_against"),
                abstentions=form.cleaned_data.get("abstentions"),
                meeting_reference=form.cleaned_data.get("meeting_reference", ""),
                linked_document=form.cleaned_data.get("linked_document"),
                request=request,
            )
            messages.success(request, "Governance decision created.")
            return redirect("governance_decision_detail", pk=decision.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/governance_decision_form.html", {"page_title": "Create Decision", "form": form})


@login_required
def governance_decision_detail(request, pk):
    decision = get_object_or_404(GovernanceDecision.objects.select_related("proposed_by", "approved_by", "linked_document"), pk=pk)
    if not can_view_all_governance(request.user):
        if decision.status not in {GovernanceDecision.Status.APPROVED, GovernanceDecision.Status.IMPLEMENTED}:
            raise PermissionDenied("You do not have permission to view this decision.")
        if decision.linked_document and not can_view_governance_document(request.user, decision.linked_document):
            raise PermissionDenied("You do not have permission to view this decision.")
    return render(
        request,
        "fund/governance_decision_detail.html",
        {"page_title": decision.title, "decision": decision, "can_approve": can_approve_governance(request.user)},
    )


@login_required
def governance_decision_action(request, pk, action):
    require_governance_approval(request.user)
    decision = get_object_or_404(GovernanceDecision, pk=pk)
    labels = {"approve": "Approve", "reject": "Reject", "implement": "Mark Implemented"}
    if action not in labels:
        raise PermissionDenied("Unknown governance decision action.")
    form = GovernanceActionForm(request.POST or None, require_reason=action == "reject")
    if request.method == "POST" and form.is_valid():
        try:
            if action == "approve":
                decision = approve_governance_decision(decision, request.user, reason=form.cleaned_data.get("reason"), request=request)
            elif action == "reject":
                decision = reject_governance_decision(decision, request.user, reason=form.cleaned_data["reason"], request=request)
            else:
                decision = implement_governance_decision(decision, request.user, notes=form.cleaned_data.get("notes") or form.cleaned_data.get("reason"), request=request)
            messages.success(request, f"Decision action completed: {labels[action]}.")
            return redirect("governance_decision_detail", pk=decision.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/governance_action.html", {"page_title": labels[action], "form": form, "object": decision, "action_label": labels[action]})


@login_required
def governance_meeting_list(request):
    require_governance_view(request.user)
    if can_view_all_governance(request.user):
        meetings = MeetingRecord.objects.select_related("chaired_by", "recorded_by")
    else:
        meetings = MeetingRecord.objects.filter(status=MeetingRecord.Status.APPROVED).select_related("chaired_by", "recorded_by")
    return render(
        request,
        "fund/governance_meeting_list.html",
        {"page_title": "Meeting Records", "meetings": meetings, "can_create": can_create_meeting_records(request.user)},
    )


@login_required
def governance_meeting_create(request):
    if not can_create_meeting_records(request.user):
        raise PermissionDenied("You do not have permission to create meeting records.")
    form = MeetingRecordForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            chaired_profile = form.cleaned_data.get("chaired_by")
            meeting = create_meeting_record(
                title=form.cleaned_data["title"],
                meeting_type=form.cleaned_data["meeting_type"],
                meeting_date=form.cleaned_data["meeting_date"],
                recorded_by=request.user,
                location_or_platform=form.cleaned_data.get("location_or_platform", ""),
                attendees=form.cleaned_data.get("attendees"),
                apologies=form.cleaned_data.get("apologies", ""),
                agenda=form.cleaned_data.get("agenda", ""),
                minutes=form.cleaned_data.get("minutes", ""),
                decisions_summary=form.cleaned_data.get("decisions_summary", ""),
                chaired_by=chaired_profile.user if chaired_profile else None,
                linked_documents=form.cleaned_data.get("linked_documents"),
                linked_decisions=form.cleaned_data.get("linked_decisions"),
                request=request,
            )
            messages.success(request, "Meeting record created.")
            return redirect("governance_meeting_detail", pk=meeting.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/governance_meeting_form.html", {"page_title": "Create Meeting Record", "form": form})


@login_required
def governance_meeting_detail(request, pk):
    meeting = get_object_or_404(
        MeetingRecord.objects.select_related("chaired_by", "recorded_by").prefetch_related("attendees", "linked_documents", "linked_decisions"),
        pk=pk,
    )
    if not can_view_all_governance(request.user) and meeting.status != MeetingRecord.Status.APPROVED:
        raise PermissionDenied("You do not have permission to view this meeting record.")
    return render(
        request,
        "fund/governance_meeting_detail.html",
        {"page_title": meeting.title, "meeting": meeting, "can_approve": can_approve_governance(request.user)},
    )


@login_required
def governance_meeting_approve(request, pk):
    require_governance_approval(request.user)
    meeting = get_object_or_404(MeetingRecord, pk=pk)
    form = GovernanceActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            meeting = approve_meeting_record(meeting, request.user, request=request)
            messages.success(request, "Meeting record approved.")
            return redirect("governance_meeting_detail", pk=meeting.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/governance_action.html", {"page_title": "Approve Meeting", "form": form, "object": meeting, "action_label": "Approve"})


@login_required
def governance_scenario_list(request):
    if not can_view_all_governance(request.user):
        raise PermissionDenied("You do not have permission to view scenario tests.")
    scenarios = ScenarioTest.objects.select_related("created_by", "reviewed_by", "linked_document", "linked_decision")
    return render(
        request,
        "fund/governance_scenario_list.html",
        {"page_title": "Scenario Tests", "scenarios": scenarios, "can_create": can_create_governance_records(request.user)},
    )


@login_required
def governance_scenario_create(request):
    require_governance_record_create(request.user)
    form = ScenarioTestForm(request.POST or None, initial={"status": ScenarioTest.Status.OPEN, "risk_rating": ScenarioTest.RiskRating.LOW})
    if request.method == "POST" and form.is_valid():
        try:
            scenario = create_scenario_test(
                title=form.cleaned_data["title"],
                scenario_type=form.cleaned_data["scenario_type"],
                description=form.cleaned_data["description"],
                expected_rule_outcome=form.cleaned_data.get("expected_rule_outcome", ""),
                actual_decision=form.cleaned_data.get("actual_decision", ""),
                gaps_found=form.cleaned_data.get("gaps_found", ""),
                risk_rating=form.cleaned_data["risk_rating"],
                status=form.cleaned_data["status"],
                constitution_update_required=form.cleaned_data.get("constitution_update_required", False),
                policy_update_required=form.cleaned_data.get("policy_update_required", False),
                linked_document=form.cleaned_data.get("linked_document"),
                linked_decision=form.cleaned_data.get("linked_decision"),
                created_by=request.user,
                request=request,
            )
            messages.success(request, "Scenario test created.")
            return redirect("governance_scenario_detail", pk=scenario.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/governance_scenario_form.html", {"page_title": "Create Scenario Test", "form": form})


@login_required
def governance_scenario_detail(request, pk):
    if not can_view_all_governance(request.user):
        raise PermissionDenied("You do not have permission to view scenario tests.")
    scenario = get_object_or_404(ScenarioTest.objects.select_related("created_by", "reviewed_by", "linked_document", "linked_decision"), pk=pk)
    return render(
        request,
        "fund/governance_scenario_detail.html",
        {"page_title": scenario.title, "scenario": scenario, "can_resolve": can_approve_governance(request.user)},
    )


@login_required
def governance_scenario_resolve(request, pk):
    require_governance_approval(request.user)
    scenario = get_object_or_404(ScenarioTest, pk=pk)
    form = ScenarioResolveForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            decision = form.cleaned_data.get("linked_decision") or form.cleaned_data.get("actual_decision") or "Resolved by Founder Admin"
            scenario = resolve_scenario_test(scenario, request.user, decision=decision, notes=form.cleaned_data.get("notes"), request=request)
            messages.success(request, "Scenario test resolved.")
            return redirect("governance_scenario_detail", pk=scenario.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/governance_action.html", {"page_title": "Resolve Scenario", "form": form, "object": scenario, "action_label": "Resolve"})


@login_required
def governance_scenario_seed(request):
    require_governance_record_create(request.user)
    if getattr(request, "external_pilot_read_only", False):
        return redirect("governance_scenario_list")
    result = seed_scenario_templates(request.user)
    messages.success(request, f"Scenario templates ready: created {len(result['created'])}, existing {len(result['existing'])}.")
    return redirect("governance_scenario_list")


@login_required
def governance_reports(request):
    if not can_view_governance_reports(request.user):
        raise PermissionDenied("You do not have permission to view governance reports.")
    report = request.GET.get("report", "current-documents")
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="governance-{report}.csv"'
        writer = csv.writer(response)
        if report == "version-history":
            writer.writerow(["title", "type", "version", "status", "is_current", "approved_date", "file_hash"])
            for document in GovernanceDocument.objects.order_by("document_type", "-created_at"):
                writer.writerow([document.title, document.document_type, document.version, document.status, document.is_current, document.approved_date, document.file_hash])
        elif report == "acknowledgements":
            writer.writerow(["document", "member", "status", "due_date", "acknowledged_at", "waived_at"])
            for acknowledgement in DocumentAcknowledgement.objects.select_related("document", "member__user"):
                writer.writerow([acknowledgement.document.title, acknowledgement.member.user.email, acknowledgement.status, acknowledgement.due_date, acknowledgement.acknowledged_at, acknowledgement.waived_at])
        elif report == "overdue-acknowledgements":
            writer.writerow(["document", "member", "due_date"])
            for acknowledgement in DocumentAcknowledgement.objects.filter(status=DocumentAcknowledgement.Status.OVERDUE).select_related("document", "member__user"):
                writer.writerow([acknowledgement.document.title, acknowledgement.member.user.email, acknowledgement.due_date])
        elif report == "decisions":
            writer.writerow(["title", "type", "status", "proposed_by", "decision_date"])
            for decision in GovernanceDecision.objects.select_related("proposed_by"):
                writer.writerow([decision.title, decision.decision_type, decision.status, decision.proposed_by.email, decision.decision_date])
        elif report == "meetings":
            writer.writerow(["title", "type", "date", "status", "recorded_by"])
            for meeting in MeetingRecord.objects.select_related("recorded_by"):
                writer.writerow([meeting.title, meeting.meeting_type, meeting.meeting_date, meeting.status, meeting.recorded_by.email if meeting.recorded_by else ""])
        elif report == "scenario-gaps":
            writer.writerow(["title", "type", "risk", "status", "constitution_update", "policy_update", "gaps"])
            for scenario in ScenarioTest.objects.filter(gaps_found__gt=""):
                writer.writerow([scenario.title, scenario.scenario_type, scenario.risk_rating, scenario.status, scenario.constitution_update_required, scenario.policy_update_required, scenario.gaps_found])
        else:
            writer.writerow(["title", "type", "version", "visibility", "requires_acknowledgement"])
            for document in GovernanceDocument.objects.filter(is_current=True):
                writer.writerow([document.title, document.document_type, document.version, document.visibility, document.requires_acknowledgement])
        target = GovernanceDocument.objects.first() or Fund.objects.first()
        write_audit_log("governance report exported", target, actor=request.user, reason=report, request=request)
        return response
    return render(
        request,
        "fund/governance_reports.html",
        {
            "page_title": "Governance Reports",
            "report": report,
            "documents": GovernanceDocument.objects.order_by("document_type", "-created_at")[:50],
            "acknowledgements": DocumentAcknowledgement.objects.select_related("document", "member__user")[:50],
            "decisions": GovernanceDecision.objects.select_related("proposed_by")[:50],
            "meetings": MeetingRecord.objects.select_related("recorded_by")[:50],
            "scenarios": ScenarioTest.objects.all()[:50],
        },
    )


def _can_view_application_record(user, application):
    return can_view_membership_applications(user) or application.applicant_user_id == getattr(user, "id", None)


def _can_view_onboarding_checklist(user, checklist):
    profile = user_profile(user)
    return can_view_membership_applications(user) or (profile is not None and checklist.member_id == profile.id)


@login_required
def member_onboarding_dashboard(request):
    if not can_view_membership_applications(request.user):
        return redirect("my_onboarding")
    fund = current_fund_or_404()
    now = timezone.now()
    cards = [
        ("Pending Invitations", MemberInvitation.objects.filter(fund=fund, status__in=[MemberInvitation.Status.DRAFT, MemberInvitation.Status.SENT]).count(), "Draft and sent links", "mail"),
        ("Expiring Invitations", MemberInvitation.objects.filter(fund=fund, status=MemberInvitation.Status.SENT, expires_at__gte=now, expires_at__lte=now + timedelta(days=3)).count(), "Next 3 days", "clock"),
        ("Submitted Applications", MembershipApplication.objects.filter(fund=fund, status=MembershipApplication.Status.SUBMITTED).count(), "Awaiting review", "file-plus"),
        ("Under Review", MembershipApplication.objects.filter(fund=fund, status__in=[MembershipApplication.Status.UNDER_REVIEW, MembershipApplication.Status.INFO_REQUESTED]).count(), "Review queue", "search"),
        ("Awaiting Conversion", MembershipApplication.objects.filter(fund=fund, status=MembershipApplication.Status.APPROVED).count(), "Approved applicants", "user-plus"),
        ("Incomplete Onboarding", OnboardingChecklist.objects.filter(fund=fund).exclude(onboarding_status=OnboardingChecklist.Status.COMPLETE).count(), "Checklist follow-up", "list"),
    ]
    return render(
        request,
        "fund/onboarding_dashboard.html",
        {
            "page_title": "Member Onboarding",
            "cards": cards,
            "invitations": MemberInvitation.objects.filter(fund=fund).select_related("invited_by")[:8],
            "applications": MembershipApplication.objects.filter(fund=fund).select_related("applicant_user", "invitation")[:8],
            "checklists": OnboardingChecklist.objects.filter(fund=fund).select_related("member__user", "application")[:8],
            "can_invite": can_create_member_invitations(request.user),
            "can_report": can_view_onboarding_reports(request.user),
            "can_edit_policy": can_edit_membership_policy(request.user),
        },
    )


@login_required
def member_invitation_list(request):
    require_onboarding_view(request.user)
    invitations = MemberInvitation.objects.select_related("fund", "invited_by", "cancelled_by")
    return render(
        request,
        "fund/member_invitation_list.html",
        {"page_title": "Member Invitations", "invitations": invitations, "can_create": can_create_member_invitations(request.user)},
    )


@login_required
def member_invitation_create(request):
    if not can_create_member_invitations(request.user):
        raise PermissionDenied("You do not have permission to create member invitations.")
    fund = current_fund_or_404()
    policy = get_membership_policy(fund)
    form = MemberInvitationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            invitation = create_member_invitation(
                email=form.cleaned_data["email"],
                full_name=form.cleaned_data["full_name"],
                invited_by=request.user,
                fund=fund,
                intended_role=form.cleaned_data["intended_role"],
                message=form.cleaned_data.get("message", ""),
                expires_at=form.cleaned_data.get("expires_at"),
                request=request,
            )
            messages.success(request, "Invitation created.")
            return redirect("member_invitation_detail", pk=invitation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/member_invitation_form.html", {"page_title": "Create Invitation", "form": form, "policy": policy})


@login_required
def member_invitation_detail(request, pk):
    require_onboarding_view(request.user)
    invitation = get_object_or_404(MemberInvitation.objects.select_related("fund", "invited_by", "cancelled_by"), pk=pk)
    application = getattr(invitation, "application", None)
    return render(
        request,
        "fund/member_invitation_detail.html",
        {
            "page_title": invitation.full_name,
            "invitation": invitation,
            "application": application,
            "invite_link": request.build_absolute_uri(f"/join/{invitation.invitation_token}/"),
            "can_send": can_send_member_invitations(request.user),
            "can_cancel": can_cancel_member_invitations(request.user),
        },
    )


@login_required
def member_invitation_send(request, pk):
    if not can_send_member_invitations(request.user):
        raise PermissionDenied("Only a Founder Admin can send invitations.")
    invitation = get_object_or_404(MemberInvitation, pk=pk)
    form = ApplicationActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            invitation = send_member_invitation_placeholder(invitation, request.user, request=request)
            messages.success(request, "Invitation marked sent. Copy the invite link from the detail page.")
            return redirect("member_invitation_detail", pk=invitation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/onboarding_action.html", {"page_title": "Mark Invitation Sent", "form": form, "object": invitation, "action_label": "Mark Sent"})


@login_required
def member_invitation_cancel(request, pk):
    if not can_cancel_member_invitations(request.user):
        raise PermissionDenied("Only a Founder Admin can cancel invitations.")
    invitation = get_object_or_404(MemberInvitation, pk=pk)
    form = ApplicationActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            invitation = cancel_member_invitation(invitation, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Invitation cancelled.")
            return redirect("member_invitation_detail", pk=invitation.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/onboarding_action.html", {"page_title": "Cancel Invitation", "form": form, "object": invitation, "action_label": "Cancel"})


def join_invitation(request, token):
    invitation = MemberInvitation.objects.filter(invitation_token=token).select_related("fund").first()
    invalid_message = None
    policy = get_membership_policy(invitation.fund) if invitation else None
    if invitation is None:
        invalid_message = "This invitation link is invalid."
    elif invitation.status == MemberInvitation.Status.CANCELLED:
        invalid_message = "This invitation has been cancelled."
    elif invitation.status == MemberInvitation.Status.EXPIRED or invitation.expires_at < timezone.now():
        invalid_message = "This invitation has expired."
    elif invitation.status == MemberInvitation.Status.ACCEPTED:
        invalid_message = "This invitation has already been accepted."
    elif invitation.status != MemberInvitation.Status.SENT:
        invalid_message = "This invitation is not ready yet."
    form = InvitationAcceptForm(request.POST or None, invitation=invitation, policy=policy)
    if request.method == "POST" and invalid_message is None and form.is_valid():
        try:
            application = accept_member_invitation(token, form.cleaned_data, request=request)
            auth_login(request, application.applicant_user)
            messages.success(request, "Application created. Review and submit it when ready.")
            return redirect("application_detail", pk=application.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(
        request,
        "fund/join_invitation.html",
        {"page_title": "Accept Invitation", "invitation": invitation, "form": form, "invalid_message": invalid_message, "policy": policy},
    )


@login_required
def application_list(request):
    require_onboarding_view(request.user)
    applications = MembershipApplication.objects.select_related("fund", "invitation", "applicant_user", "reviewed_by", "approved_by", "rejected_by")
    return render(
        request,
        "fund/application_list.html",
        {"page_title": "Membership Applications", "applications": applications, "can_approve": can_approve_membership_applications(request.user)},
    )


@login_required
def application_detail(request, pk):
    application = get_object_or_404(
        MembershipApplication.objects.select_related("fund", "invitation", "applicant_user", "reviewed_by", "approved_by", "rejected_by", "converted_member"),
        pk=pk,
    )
    if not _can_view_application_record(request.user, application):
        raise PermissionDenied("You do not have permission to view this application.")
    decisions = application.decisions.select_related("actor") if can_view_membership_applications(request.user) else application.decisions.none()
    return render(
        request,
        "fund/application_detail.html",
        {
            "page_title": application.full_name,
            "application": application,
            "decisions": decisions,
            "can_request_info": can_request_membership_application_info(request.user),
            "can_approve": can_approve_membership_applications(request.user),
            "can_convert": can_approve_membership_applications(request.user),
            "is_internal_view": can_view_membership_applications(request.user),
        },
    )


@login_required
def application_submit(request, pk):
    application = get_object_or_404(MembershipApplication, pk=pk)
    if not _can_view_application_record(request.user, application):
        raise PermissionDenied("You do not have permission to submit this application.")
    form = ApplicationActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            application = submit_membership_application(application, request.user, request=request)
            messages.success(request, "Application submitted.")
            return redirect("application_detail", pk=application.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/onboarding_action.html", {"page_title": "Submit Application", "form": form, "object": application, "action_label": "Submit"})


@login_required
def application_request_info(request, pk):
    if not can_request_membership_application_info(request.user):
        raise PermissionDenied("You do not have permission to request application information.")
    application = get_object_or_404(MembershipApplication, pk=pk)
    form = ApplicationActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            application = request_application_info(application, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Information requested.")
            return redirect("application_detail", pk=application.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/onboarding_action.html", {"page_title": "Request Information", "form": form, "object": application, "action_label": "Request Info"})


@login_required
def application_approve(request, pk):
    if not can_approve_membership_applications(request.user):
        raise PermissionDenied("Only a Founder Admin can approve applications.")
    application = get_object_or_404(MembershipApplication, pk=pk)
    form = ApplicationActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            application = approve_membership_application(application, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Application approved.")
            return redirect("application_detail", pk=application.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/onboarding_action.html", {"page_title": "Approve Application", "form": form, "object": application, "action_label": "Approve"})


@login_required
def application_reject(request, pk):
    if not can_approve_membership_applications(request.user):
        raise PermissionDenied("Only a Founder Admin can reject applications.")
    application = get_object_or_404(MembershipApplication, pk=pk)
    form = ApplicationActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            application = reject_membership_application(application, request.user, form.cleaned_data["reason"], request=request)
            messages.success(request, "Application rejected.")
            return redirect("application_detail", pk=application.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/onboarding_action.html", {"page_title": "Reject Application", "form": form, "object": application, "action_label": "Reject"})


@login_required
def application_convert(request, pk):
    if not can_approve_membership_applications(request.user):
        raise PermissionDenied("Only a Founder Admin can convert applications.")
    application = get_object_or_404(MembershipApplication, pk=pk)
    form = ApplicationActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            member = convert_application_to_member(application, request.user, request=request)
            messages.success(request, "Application converted to a member onboarding record.")
            checklist = OnboardingChecklist.objects.filter(member=member, fund=application.fund).first()
            return redirect("onboarding_checklist_detail", pk=checklist.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/onboarding_action.html", {"page_title": "Convert Application", "form": form, "object": application, "action_label": "Convert"})


@login_required
def onboarding_checklist_list(request):
    require_onboarding_view(request.user)
    checklists = OnboardingChecklist.objects.select_related("member__user", "member__role", "fund", "application", "invitation")
    return render(
        request,
        "fund/onboarding_checklist_list.html",
        {"page_title": "Onboarding Checklists", "checklists": checklists},
    )


@login_required
def onboarding_checklist_detail(request, pk):
    checklist = get_object_or_404(
        OnboardingChecklist.objects.select_related("member__user", "member__role", "fund", "application", "invitation", "completed_by"),
        pk=pk,
    )
    if not _can_view_onboarding_checklist(request.user, checklist):
        raise PermissionDenied("You do not have permission to view this onboarding checklist.")
    acknowledgements = DocumentAcknowledgement.objects.filter(member=checklist.member).select_related("document")
    return render(
        request,
        "fund/onboarding_checklist_detail.html",
        {
            "page_title": "Onboarding Checklist",
            "checklist": checklist,
            "acknowledgements": acknowledgements,
            "can_manage": can_manage_onboarding_checklists(request.user),
        },
    )


@login_required
def onboarding_checklist_refresh(request, pk):
    if not can_manage_onboarding_checklists(request.user):
        raise PermissionDenied("You do not have permission to refresh onboarding checklists.")
    checklist = get_object_or_404(OnboardingChecklist, pk=pk)
    if request.method == "POST":
        try:
            checklist = refresh_onboarding_checklist(checklist, actor=request.user, request=request)
            messages.success(request, "Onboarding checklist refreshed.")
            return redirect("onboarding_checklist_detail", pk=checklist.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/onboarding_action.html", {"page_title": "Refresh Onboarding", "form": ApplicationActionForm(), "object": checklist, "action_label": "Refresh"})


@login_required
def onboarding_checklist_complete(request, pk):
    if not can_manage_onboarding_checklists(request.user):
        raise PermissionDenied("You do not have permission to complete onboarding.")
    checklist = get_object_or_404(OnboardingChecklist, pk=pk)
    form = OnboardingCompleteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            checklist = mark_onboarding_complete(checklist, request.user, reason=form.cleaned_data.get("reason"), request=request)
            messages.success(request, "Onboarding marked complete.")
            return redirect("onboarding_checklist_detail", pk=checklist.pk)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/onboarding_action.html", {"page_title": "Complete Onboarding", "form": form, "object": checklist, "action_label": "Complete"})


@login_required
def my_application(request):
    application = (
        MembershipApplication.objects.filter(applicant_user=request.user)
        .select_related("fund", "invitation", "converted_member")
        .order_by("-created_at")
        .first()
    )
    if application is None:
        return render(request, "fund/my_application.html", {"page_title": "My Application", "application": None})
    return redirect("application_detail", pk=application.pk)


@login_required
def my_onboarding(request):
    profile = user_profile(request.user)
    checklist = None
    if profile:
        checklist = (
            OnboardingChecklist.objects.filter(member=profile)
            .select_related("member__user", "fund", "application", "invitation")
            .order_by("-created_at")
            .first()
        )
    if checklist is None:
        return render(request, "fund/my_onboarding.html", {"page_title": "My Onboarding", "checklist": None})
    return redirect("onboarding_checklist_detail", pk=checklist.pk)


@login_required
def membership_policy(request):
    if not can_edit_membership_policy(request.user):
        raise PermissionDenied("Only a Founder Admin can edit membership policy settings.")
    policy = get_membership_policy(current_fund_or_404())
    form = MembershipPolicySettingForm(request.POST or None, instance=policy)
    if request.method == "POST" and form.is_valid():
        try:
            update_membership_policy(policy, request.user, request=request, **form.cleaned_data)
            messages.success(request, "Membership policy updated.")
            return redirect("membership_policy")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return render(request, "fund/membership_policy.html", {"page_title": "Membership Policy", "form": form, "policy": policy})


@login_required
def onboarding_reports(request):
    require_onboarding_report(request.user)
    fund = current_fund_or_404()
    report = request.GET.get("report", "invitations")
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="onboarding-{report}.csv"'
        writer = csv.writer(response)
        if report == "applications":
            writer.writerow(["full_name", "email", "status", "submitted_at", "approved_at", "source_of_funds_provided"])
            for application in MembershipApplication.objects.filter(fund=fund):
                writer.writerow([application.full_name, application.email, application.status, application.submitted_at, application.approved_at, bool(application.source_of_funds.strip())])
        elif report == "decisions":
            writer.writerow(["application", "decision_type", "actor", "previous_status", "new_status", "decision_date", "reason"])
            for decision in ApplicationDecision.objects.filter(application__fund=fund).select_related("application", "actor"):
                writer.writerow([decision.application.full_name, decision.decision_type, decision.actor.email, decision.previous_status, decision.new_status, decision.decision_date, decision.reason])
        elif report == "checklists":
            writer.writerow(["member", "status", "blockers", "documents_assigned", "documents_acknowledged", "completed_at"])
            for checklist in OnboardingChecklist.objects.filter(fund=fund).select_related("member__user"):
                writer.writerow([checklist.member.user.email, checklist.onboarding_status, checklist.blockers, checklist.required_documents_assigned, checklist.required_documents_acknowledged, checklist.completed_at])
        elif report == "not-onboarded":
            writer.writerow(["member", "profile_status", "onboarding_status", "blockers"])
            for checklist in OnboardingChecklist.objects.filter(fund=fund).exclude(onboarding_status=OnboardingChecklist.Status.COMPLETE).select_related("member__user"):
                writer.writerow([checklist.member.user.email, checklist.member.status, checklist.onboarding_status, checklist.blockers])
        elif report == "source-of-funds":
            writer.writerow(["application", "email", "status", "source_of_funds_provided"])
            for application in MembershipApplication.objects.filter(fund=fund):
                writer.writerow([application.full_name, application.email, application.status, bool(application.source_of_funds.strip())])
        else:
            writer.writerow(["email", "full_name", "status", "intended_role", "expires_at", "sent_at", "accepted_at"])
            for invitation in MemberInvitation.objects.filter(fund=fund):
                writer.writerow([invitation.email, invitation.full_name, invitation.status, invitation.intended_role, invitation.expires_at, invitation.sent_at, invitation.accepted_at])
        write_audit_log("onboarding report exported", fund, actor=request.user, reason=report, request=request)
        return response
    return render(
        request,
        "fund/onboarding_reports.html",
        {
            "page_title": "Onboarding Reports",
            "report": report,
            "invitations": MemberInvitation.objects.filter(fund=fund)[:50],
            "applications": MembershipApplication.objects.filter(fund=fund)[:50],
            "checklists": OnboardingChecklist.objects.filter(fund=fund).select_related("member__user")[:50],
        },
    )


@login_required
def monthly_close_reports(request):
    require_month_close_view(request.user)
    fund = current_fund_or_404()
    report = request.GET.get("report", "valuations")
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="monthly-close-{report}-report.csv"'
        writer = csv.writer(response)
        if report == "snapshots":
            writer.writerow(["month", "member", "opening_units", "units_issued", "closing_units", "unit_price", "closing_value", "status"])
            for snapshot in MemberMonthlySnapshot.objects.filter(fund=fund).select_related("member__user", "monthly_valuation"):
                writer.writerow([
                    f"{snapshot.year}-{snapshot.month:02d}",
                    snapshot.member.user.email,
                    snapshot.opening_units,
                    snapshot.units_issued,
                    snapshot.closing_units,
                    snapshot.unit_price,
                    snapshot.closing_value,
                    snapshot.monthly_valuation.close_status,
                ])
        elif report == "checklist":
            writer.writerow(["month", "status", "generated", "reviewed", "pending_clear", "reconciliation", "unmatched_clear", "ledger_reviewed", "audit_reviewed", "snapshots", "investments_reviewed", "active_investments_valued"])
            for checklist in MonthCloseChecklist.objects.filter(monthly_valuation__fund=fund).select_related("monthly_valuation"):
                valuation = checklist.monthly_valuation
                writer.writerow([
                    f"{valuation.year}-{valuation.month:02d}",
                    valuation.close_status,
                    checklist.contribution_schedules_generated,
                    checklist.contribution_schedules_reviewed,
                    checklist.no_pending_contribution_schedules,
                    checklist.reconciliation_reconciled,
                    checklist.no_unmatched_bank_lines,
                    checklist.ledger_reviewed,
                    checklist.audit_log_reviewed,
                    checklist.member_snapshots_generated,
                    checklist.investments_reviewed,
                    checklist.active_investments_valued,
                ])
        else:
            writer.writerow(["month", "status", "opening_nav", "contributions", "expenses", "income", "adjustments", "investment_portfolio_value", "investment_unrealised_gain_loss", "closing_nav", "closing_units", "unit_price"])
            for valuation in MonthlyValuation.objects.filter(fund=fund):
                writer.writerow([
                    f"{valuation.year}-{valuation.month:02d}",
                    valuation.close_status,
                    valuation.opening_nav,
                    valuation.total_contributions,
                    valuation.total_expenses,
                    valuation.total_income,
                    valuation.total_adjustments,
                    valuation.investment_portfolio_value,
                    valuation.investment_unrealised_gain_loss,
                    valuation.closing_nav,
                    valuation.closing_units,
                    valuation.closing_unit_price,
                ])
        latest = MonthlyValuation.objects.filter(fund=fund).first() or fund
        write_audit_log("monthly valuation report exported", latest, actor=request.user, reason=report, request=request)
        return response

    valuations = MonthlyValuation.objects.filter(fund=fund)
    snapshots = MemberMonthlySnapshot.objects.filter(fund=fund).select_related("member__user", "monthly_valuation")[:100]
    checklists = MonthCloseChecklist.objects.filter(monthly_valuation__fund=fund).select_related("monthly_valuation")
    return render(
        request,
        "fund/monthly_close_reports.html",
        {
            "page_title": "Monthly Close Reports",
            "report": report,
            "valuations": valuations,
            "snapshots": snapshots,
            "checklists": checklists,
        },
    )


def _member_profile_required(user):
    profile = user_profile(user)
    if profile is None:
        raise PermissionDenied("A member profile is required.")
    return profile


@login_required
def loan_dashboard(request):
    require_loan_view(request.user)
    fund = current_fund_or_404()
    context = {
        "fund": fund,
        "product_count": LoanProduct.objects.filter(fund=fund).count(),
        "pending_application_count": LoanApplication.objects.filter(
            fund=fund,
            status__in=[
                LoanApplication.Status.SUBMITTED,
                LoanApplication.Status.UNDER_REVIEW,
                LoanApplication.Status.GUARANTOR_REVIEW,
                LoanApplication.Status.INFO_REQUESTED,
            ],
        ).count(),
        "active_account_count": LoanAccount.objects.filter(fund=fund, status=LoanAccount.Status.ACTIVE).count(),
        "outstanding_total": LoanAccount.objects.filter(fund=fund, status=LoanAccount.Status.ACTIVE).aggregate(total=Sum("outstanding_total")).get("total") or Decimal("0.00"),
        "active_arrears_count": LoanArrearsRecord.objects.filter(fund=fund).exclude(status=LoanArrearsRecord.Status.RESOLVED).count(),
        "critical_arrears_count": LoanArrearsRecord.objects.filter(fund=fund, severity=LoanArrearsRecord.Severity.CRITICAL).exclude(status=LoanArrearsRecord.Status.RESOLVED).count(),
        "pending_restructure_count": LoanRestructureRequest.objects.filter(fund=fund, status__in=[LoanRestructureRequest.Status.SUBMITTED, LoanRestructureRequest.Status.UNDER_REVIEW, LoanRestructureRequest.Status.APPROVED]).count(),
        "pending_writeoff_count": LoanWriteOffRequest.objects.filter(fund=fund, status__in=[LoanWriteOffRequest.Status.SUBMITTED, LoanWriteOffRequest.Status.UNDER_REVIEW, LoanWriteOffRequest.Status.APPROVED]).count(),
        "recent_applications": LoanApplication.objects.filter(fund=fund).select_related("applicant_user", "loan_product").order_by("-created_at")[:8],
        "recent_accounts": LoanAccount.objects.filter(fund=fund).select_related("member__user", "currency").order_by("-created_at")[:8],
    }
    return render(request, "fund/loan_dashboard.html", context)


@login_required
def loan_product_list(request):
    require_loan_view(request.user)
    fund = current_fund_or_404()
    products = LoanProduct.objects.filter(fund=fund).select_related("currency")
    return render(request, "fund/loan_product_list.html", {"fund": fund, "products": products})


@login_required
def loan_product_new(request):
    require_loan_product_manage(request.user)
    fund = current_fund_or_404()
    if request.method == "POST":
        form = LoanProductForm(request.POST, fund=fund)
        if form.is_valid():
            product = create_loan_product(fund=fund, actor=request.user, **form.cleaned_data)
            messages.success(request, "Loan product created.")
            return redirect("loan_product_detail", pk=product.pk)
    else:
        policy = get_active_loan_policy(fund)
        form = LoanProductForm(
            fund=fund,
            initial={
                "currency": fund.base_currency,
                "status": LoanProduct.Status.ACTIVE,
                "interest_rate_percent": policy.default_interest_rate_percent,
                "interest_method": policy.interest_method,
                "maximum_term_months": policy.default_term_months,
                "repayment_frequency": policy.repayment_frequency,
                "requires_guarantors": policy.require_guarantors,
                "minimum_guarantors": policy.minimum_guarantors,
            },
        )
    return render(request, "fund/loan_product_form.html", {"form": form, "fund": fund})


@login_required
def loan_product_detail(request, pk):
    require_loan_view(request.user)
    product = get_object_or_404(LoanProduct.objects.select_related("fund", "currency"), pk=pk)
    return render(request, "fund/loan_product_detail.html", {"product": product})


@login_required
def loan_policy(request):
    require_loan_view(request.user)
    fund = current_fund_or_404()
    policy = get_active_loan_policy(fund)
    can_edit = can_edit_loan_policy(request.user)
    if request.method == "POST":
        if not can_edit:
            raise PermissionDenied("Only a Founder Admin can edit loan policy.")
        form = LoanPolicyForm(request.POST, instance=policy)
        if form.is_valid():
            policy = form.save(commit=False)
            policy.updated_by = request.user
            policy.save()
            write_audit_log("loan policy updated", policy, actor=request.user, request=request)
            messages.success(request, "Loan policy updated.")
            return redirect("loan_policy")
    else:
        form = LoanPolicyForm(instance=policy)
    return render(request, "fund/loan_policy.html", {"fund": fund, "policy": policy, "form": form, "can_edit": can_edit})


@login_required
def loan_application_list(request):
    require_loan_view(request.user)
    fund = current_fund_or_404()
    applications = LoanApplication.objects.filter(fund=fund).select_related("applicant_user", "loan_product", "currency")
    return render(request, "fund/loan_application_list.html", {"fund": fund, "applications": applications})


@login_required
def loan_application_new(request):
    profile = _member_profile_required(request.user)
    fund = current_fund_or_404()
    if request.method == "POST":
        form = LoanApplicationForm(request.POST, fund=fund)
        if form.is_valid():
            application = create_loan_application(
                member=profile,
                actor=request.user,
                loan_product=form.cleaned_data["loan_product"],
                requested_amount=form.cleaned_data["requested_amount"],
                currency=form.cleaned_data["currency"],
                requested_term_months=form.cleaned_data["requested_term_months"],
                proposed_purpose=form.cleaned_data["proposed_purpose"],
                repayment_source=form.cleaned_data["repayment_source"],
                existing_obligations=form.cleaned_data["existing_obligations"],
                request=request,
            )
            messages.success(request, "Loan application drafted.")
            return redirect("my_loan_application_detail", pk=application.pk)
    else:
        form = LoanApplicationForm(fund=fund, initial={"currency": fund.base_currency})
    return render(request, "fund/loan_application_form.html", {"form": form, "fund": fund, "member_view": True})


@login_required
def loan_application_detail(request, pk):
    application = get_object_or_404(
        LoanApplication.objects.select_related("fund", "applicant_member__user", "applicant_user", "loan_product", "currency"),
        pk=pk,
    )
    if not can_view_loan_application(request.user, application):
        raise PermissionDenied("You do not have permission to view this loan application.")
    context = {
        "application": application,
        "guarantors": application.guarantors.select_related("guarantor_member__user").all(),
        "decisions": application.decisions.select_related("actor").all()[:20],
        "can_review": can_review_loans(request.user),
        "can_approve": is_founder_admin(request.user),
    }
    return render(request, "fund/loan_application_detail.html", context)


@login_required
def loan_application_submit(request, pk):
    application = get_object_or_404(LoanApplication, pk=pk)
    if request.method == "POST":
        submit_loan_application(application, request.user, request=request)
        messages.success(request, "Loan application submitted.")
        return redirect("loan_application_detail", pk=application.pk)
    return render(request, "fund/loan_action.html", {"object": application, "title": "Submit loan application", "button_label": "Submit", "form": LoanActionForm()})


@login_required
def loan_application_eligibility(request, pk):
    application = get_object_or_404(LoanApplication, pk=pk)
    if not can_view_loan_application(request.user, application):
        raise PermissionDenied("You do not have permission to check this application.")
    application = check_loan_application_eligibility(application, actor=request.user, request=request)
    messages.info(request, application.eligibility_summary)
    return redirect("loan_application_detail", pk=application.pk)


@login_required
def loan_application_request_info(request, pk):
    require_loan_review(request.user)
    application = get_object_or_404(LoanApplication, pk=pk)
    form = LoanActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        request_loan_application_info(application, request.user, form.cleaned_data["reason"], request=request)
        messages.success(request, "Information requested from applicant.")
        return redirect("loan_application_detail", pk=application.pk)
    return render(request, "fund/loan_action.html", {"object": application, "title": "Request information", "button_label": "Request information", "form": form})


@login_required
def loan_application_review(request, pk):
    require_loan_review(request.user)
    application = get_object_or_404(LoanApplication, pk=pk)
    form = LoanActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        review_loan_application(application, request.user, notes=form.cleaned_data["notes"], request=request)
        messages.success(request, "Loan application moved to review.")
        return redirect("loan_application_detail", pk=application.pk)
    return render(request, "fund/loan_action.html", {"object": application, "title": "Review application", "button_label": "Mark under review", "form": form})


@login_required
def loan_application_approve(request, pk):
    require_loan_approval(request.user)
    application = get_object_or_404(LoanApplication, pk=pk)
    form = LoanActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        approve_loan_application(application, request.user, reason=form.cleaned_data["reason"], request=request)
        messages.success(request, "Loan application approved. No ledger transaction was posted.")
        return redirect("loan_application_detail", pk=application.pk)
    return render(request, "fund/loan_action.html", {"object": application, "title": "Approve loan application", "button_label": "Approve", "form": form})


@login_required
def loan_application_reject(request, pk):
    require_loan_approval(request.user)
    application = get_object_or_404(LoanApplication, pk=pk)
    form = LoanActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        reject_loan_application(application, request.user, form.cleaned_data["reason"], request=request)
        messages.success(request, "Loan application rejected.")
        return redirect("loan_application_detail", pk=application.pk)
    return render(request, "fund/loan_action.html", {"object": application, "title": "Reject loan application", "button_label": "Reject", "form": form})


@login_required
def loan_application_withdraw(request, pk):
    application = get_object_or_404(LoanApplication, pk=pk)
    form = LoanActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        withdraw_loan_application(application, request.user, reason=form.cleaned_data["reason"], request=request)
        messages.success(request, "Loan application withdrawn.")
        return redirect("my_loans")
    return render(request, "fund/loan_action.html", {"object": application, "title": "Withdraw loan application", "button_label": "Withdraw", "form": form})


@login_required
def loan_application_convert(request, pk):
    require_loan_approval(request.user)
    application = get_object_or_404(LoanApplication, pk=pk)
    form = LoanActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        account = convert_application_to_loan_account(application, request.user, notes=form.cleaned_data["notes"], request=request)
        messages.success(request, "Loan account created. No disbursement ledger transaction was posted.")
        return redirect("loan_account_detail", pk=account.pk)
    return render(request, "fund/loan_action.html", {"object": application, "title": "Convert to loan account", "button_label": "Convert", "form": form})


@login_required
def loan_guarantor_add(request, pk):
    application = get_object_or_404(LoanApplication.objects.select_related("applicant_member"), pk=pk)
    form = LoanGuarantorForm(request.POST or None, application=application)
    if request.method == "POST" and form.is_valid():
        add_loan_guarantor(application, actor=request.user, request=request, **form.cleaned_data)
        messages.success(request, "Guarantor request recorded.")
        return redirect("loan_application_detail", pk=application.pk)
    return render(request, "fund/loan_guarantor_form.html", {"form": form, "application": application})


@login_required
def loan_guarantor_accept(request, pk):
    guarantor = get_object_or_404(LoanGuarantor.objects.select_related("loan_application"), pk=pk)
    if not can_view_loan_guarantee(request.user, guarantor):
        raise PermissionDenied("You do not have permission to view this guarantee.")
    form = LoanGuaranteeResponseForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        accept_loan_guarantee(guarantor, request.user, form.cleaned_data["acceptance_text"], request=request)
        messages.success(request, "Loan guarantee accepted.")
        return redirect("my_loan_guarantees")
    return render(request, "fund/loan_guarantee_action.html", {"form": form, "guarantor": guarantor, "title": "Accept guarantee", "button_label": "Accept"})


@login_required
def loan_guarantor_decline(request, pk):
    guarantor = get_object_or_404(LoanGuarantor.objects.select_related("loan_application"), pk=pk)
    if not can_view_loan_guarantee(request.user, guarantor):
        raise PermissionDenied("You do not have permission to view this guarantee.")
    form = LoanGuaranteeResponseForm(request.POST or None, require_decline_reason=True)
    if request.method == "POST" and form.is_valid():
        decline_loan_guarantee(guarantor, request.user, form.cleaned_data["decline_reason"], request=request)
        messages.success(request, "Loan guarantee declined.")
        return redirect("my_loan_guarantees")
    return render(request, "fund/loan_guarantee_action.html", {"form": form, "guarantor": guarantor, "title": "Decline guarantee", "button_label": "Decline"})


@login_required
def loan_account_list(request):
    require_loan_view(request.user)
    fund = current_fund_or_404()
    accounts = LoanAccount.objects.filter(fund=fund).select_related("member__user", "loan_product", "currency")
    return render(request, "fund/loan_account_list.html", {"fund": fund, "accounts": accounts})


@login_required
def loan_account_detail(request, pk):
    account = get_object_or_404(
        LoanAccount.objects.select_related("fund", "member__user", "user", "loan_product", "currency", "linked_disbursement_ledger_transaction"),
        pk=pk,
    )
    if not can_view_loan_account(request.user, account):
        raise PermissionDenied("You do not have permission to view this loan account.")
    context = {
        "account": account,
        "evidence_items": account.disbursement_evidence.select_related("uploaded_by", "verified_by").all(),
        "schedules": account.repayment_schedules.all(),
        "repayments": account.repayments.select_related("linked_ledger_transaction").all(),
        "arrears_records": account.arrears_records.select_related("repayment_schedule").all(),
        "guarantor_exposures": account.guarantor_exposures.select_related("guarantor_member__user").all(),
        "collection_notes": account.collection_notes.select_related("created_by").all()[:10],
        "restructure_requests": account.restructure_requests.all()[:10],
        "writeoff_requests": account.writeoff_requests.all()[:10],
        "decisions": account.decisions.select_related("actor").all()[:25],
        "control_decisions": account.control_decisions.select_related("actor").all()[:25],
        "can_manage": can_post_loan_disbursements(request.user),
        "can_review": can_review_loans(request.user),
        "can_reverse": can_reverse_loans(request.user),
    }
    return render(request, "fund/loan_account_detail.html", context)


@login_required
def loan_account_evidence_upload(request, pk):
    if not can_post_loan_disbursements(request.user):
        raise PermissionDenied("You do not have permission to upload loan evidence.")
    account = get_object_or_404(LoanAccount.objects.select_related("fund__base_currency", "currency"), pk=pk)
    form = LoanDisbursementEvidenceForm(
        request.POST or None,
        request.FILES or None,
        fund=account.fund,
        initial={"amount": account.principal_amount, "currency": account.currency},
    )
    if request.method == "POST" and form.is_valid():
        evidence = upload_loan_disbursement_evidence(account, request.user, **form.cleaned_data)
        messages.success(request, "Loan disbursement evidence uploaded.")
        return redirect("loan_account_detail", pk=evidence.loan_account_id)
    return render(request, "fund/loan_evidence_form.html", {"form": form, "account": account})


@login_required
def loan_evidence_verify(request, pk):
    evidence = get_object_or_404(LoanDisbursementEvidence.objects.select_related("loan_account"), pk=pk)
    form = LoanActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        verify_loan_disbursement_evidence(evidence, request.user, notes=form.cleaned_data["notes"], request=request)
        messages.success(request, "Loan disbursement evidence verified.")
        return redirect("loan_account_detail", pk=evidence.loan_account_id)
    return render(request, "fund/loan_action.html", {"object": evidence, "title": "Verify evidence", "button_label": "Verify", "form": form})


@login_required
def loan_evidence_reject(request, pk):
    evidence = get_object_or_404(LoanDisbursementEvidence.objects.select_related("loan_account"), pk=pk)
    form = LoanActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        reject_loan_disbursement_evidence(evidence, request.user, form.cleaned_data["reason"], request=request)
        messages.success(request, "Loan disbursement evidence rejected.")
        return redirect("loan_account_detail", pk=evidence.loan_account_id)
    return render(request, "fund/loan_action.html", {"object": evidence, "title": "Reject evidence", "button_label": "Reject", "form": form})


@login_required
def loan_evidence_download(request, pk):
    evidence = get_object_or_404(LoanDisbursementEvidence.objects.select_related("loan_account"), pk=pk)
    protected_loan_evidence_download(evidence, request.user)
    return protected_file_response(evidence.file, evidence.file.name.split("/")[-1])


@login_required
def loan_account_post_disbursement(request, pk):
    account = get_object_or_404(LoanAccount, pk=pk)
    form = LoanActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        post_loan_disbursement(account, request.user, request=request)
        messages.success(request, "Loan disbursement posted to the immutable ledger.")
        return redirect("loan_account_detail", pk=account.pk)
    return render(request, "fund/loan_action.html", {"object": account, "title": "Post loan disbursement", "button_label": "Post disbursement", "form": form})


@login_required
def loan_account_generate_schedule(request, pk):
    account = get_object_or_404(LoanAccount, pk=pk)
    if not can_post_loan_disbursements(request.user):
        raise PermissionDenied("You do not have permission to generate loan schedules.")
    if getattr(request, "external_pilot_read_only", False):
        return redirect("loan_account_detail", pk=account.pk)
    generate_loan_repayment_schedule(account, actor=request.user, request=request)
    messages.success(request, "Loan repayment schedule generated.")
    return redirect("loan_account_detail", pk=account.pk)


@login_required
def loan_account_reverse(request, pk):
    require_loan_approval(request.user)
    account = get_object_or_404(LoanAccount, pk=pk)
    form = LoanActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        reverse_loan_account(account, request.user, form.cleaned_data["reason"], request=request)
        messages.success(request, "Loan account reversed with correction ledger records.")
        return redirect("loan_account_detail", pk=account.pk)
    return render(request, "fund/loan_action.html", {"object": account, "title": "Reverse loan account", "button_label": "Reverse", "form": form})


@login_required
def loan_repayment_new(request, pk):
    require_loan_repayment_post(request.user)
    account = get_object_or_404(LoanAccount, pk=pk)
    form = LoanRepaymentForm(request.POST or None, loan_account=account)
    if request.method == "POST" and form.is_valid():
        repayment = create_loan_repayment(account, actor=request.user, request=request, **form.cleaned_data)
        messages.success(request, "Loan repayment drafted. Post it explicitly to update ledger and balances.")
        return redirect("loan_repayment_detail", pk=repayment.pk)
    return render(request, "fund/loan_repayment_form.html", {"form": form, "account": account})


@login_required
def loan_repayment_detail(request, pk):
    repayment = get_object_or_404(LoanRepayment.objects.select_related("loan_account", "currency", "linked_ledger_transaction"), pk=pk)
    if not can_view_loan_account(request.user, repayment.loan_account):
        raise PermissionDenied("You do not have permission to view this repayment.")
    return render(request, "fund/loan_repayment_detail.html", {"repayment": repayment})


@login_required
def loan_repayment_post(request, pk):
    require_loan_repayment_post(request.user)
    repayment = get_object_or_404(LoanRepayment, pk=pk)
    form = LoanActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        post_loan_repayment(repayment, request.user, request=request)
        messages.success(request, "Loan repayment posted to the immutable ledger.")
        return redirect("loan_repayment_detail", pk=repayment.pk)
    return render(request, "fund/loan_action.html", {"object": repayment, "title": "Post loan repayment", "button_label": "Post repayment", "form": form})


@login_required
def loan_repayment_reverse(request, pk):
    require_loan_approval(request.user)
    repayment = get_object_or_404(LoanRepayment, pk=pk)
    form = LoanActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        reverse_loan_repayment(repayment, request.user, form.cleaned_data["reason"], request=request)
        messages.success(request, "Loan repayment reversed with correction ledger records.")
        return redirect("loan_repayment_detail", pk=repayment.pk)
    return render(request, "fund/loan_action.html", {"object": repayment, "title": "Reverse loan repayment", "button_label": "Reverse repayment", "form": form})


@login_required
def loan_risk_dashboard(request):
    require_loan_view(request.user)
    fund = current_fund_or_404()
    if request.method == "POST":
        require_loan_review(request.user)
        action = request.POST.get("action")
        try:
            if action == "detect-arrears":
                result = detect_loan_arrears(fund=fund, actor=request.user)
                messages.success(request, f"Arrears detection completed: {len(result['records'])} active record(s), {len(result['resolved'])} resolved.")
            elif action == "recalculate-exposure":
                exposures = []
                for account in LoanAccount.objects.filter(fund=fund).exclude(status__in=[LoanAccount.Status.CANCELLED, LoanAccount.Status.REVERSED]):
                    exposures.extend(calculate_guarantor_exposure(account, actor=request.user))
                messages.success(request, f"Guarantor exposure recalculated: {len(exposures)} record(s).")
            elif action == "generate-reminders":
                reminders = generate_loan_repayment_reminders(actor=request.user)
                messages.success(request, f"Loan reminders generated: {len(reminders)} record(s).")
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        return redirect("loan_risk_dashboard")
    active_arrears = LoanArrearsRecord.objects.filter(
        fund=fund,
        status__in=[LoanArrearsRecord.Status.OPEN, LoanArrearsRecord.Status.PARTIALLY_RESOLVED, LoanArrearsRecord.Status.ACCEPTED_RISK],
    )
    open_exposures = LoanGuarantorExposure.objects.filter(fund=fund).exclude(status=LoanGuarantorExposure.Status.RELEASED)
    context = {
        "fund": fund,
        "policy": get_active_loan_risk_policy(fund),
        "active_arrears_count": active_arrears.count(),
        "critical_arrears_count": active_arrears.filter(severity=LoanArrearsRecord.Severity.CRITICAL).count(),
        "overdue_total": active_arrears.aggregate(total=Sum("total_overdue")).get("total") or Decimal("0.00"),
        "open_restructure_count": LoanRestructureRequest.objects.filter(fund=fund, status__in=[LoanRestructureRequest.Status.SUBMITTED, LoanRestructureRequest.Status.UNDER_REVIEW, LoanRestructureRequest.Status.APPROVED]).count(),
        "open_writeoff_count": LoanWriteOffRequest.objects.filter(fund=fund, status__in=[LoanWriteOffRequest.Status.SUBMITTED, LoanWriteOffRequest.Status.UNDER_REVIEW, LoanWriteOffRequest.Status.APPROVED]).count(),
        "guarantor_exposure_total": open_exposures.aggregate(total=Sum("current_exposure_amount")).get("total") or Decimal("0.00"),
        "recent_arrears": active_arrears.select_related("loan_account", "member__user", "loan_account__currency")[:8],
        "recent_reminders": LoanReminderRecord.objects.filter(loan_account__fund=fund).select_related("loan_account", "member__user").order_by("-created_at")[:8],
        "can_review": can_review_loans(request.user),
    }
    return render(request, "fund/loan_risk_dashboard.html", context)


@login_required
def loan_arrears_list(request):
    require_loan_view(request.user)
    fund = current_fund_or_404()
    records = LoanArrearsRecord.objects.filter(fund=fund).select_related("loan_account", "member__user", "loan_account__currency")
    return render(request, "fund/loan_arrears_list.html", {"fund": fund, "records": records, "member_view": False})


@login_required
def loan_arrears_detail(request, pk):
    record = get_object_or_404(
        LoanArrearsRecord.objects.select_related("loan_account", "member__user", "loan_account__currency", "reviewed_by", "resolved_by"),
        pk=pk,
    )
    if not can_view_loan_account(request.user, record.loan_account):
        raise PermissionDenied("You do not have permission to view this arrears record.")
    context = {
        "record": record,
        "notes": record.collection_notes.select_related("created_by").all(),
        "decisions": record.control_decisions.select_related("actor").all(),
        "can_review": can_review_loans(request.user),
        "can_approve": can_approve_loans(request.user),
    }
    return render(request, "fund/loan_arrears_detail.html", context)


@login_required
def loan_arrears_resolve(request, pk):
    require_loan_review(request.user)
    record = get_object_or_404(LoanArrearsRecord.objects.select_related("loan_account"), pk=pk)
    form = LoanActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            resolve_loan_arrears(record, request.user, form.cleaned_data["reason"] or form.cleaned_data["notes"])
            messages.success(request, "Loan arrears record resolved.")
            return redirect("loan_arrears_detail", pk=record.pk)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
    return render(request, "fund/loan_action.html", {"object": record, "title": "Resolve arrears", "button_label": "Resolve", "form": form})


@login_required
def loan_arrears_accept_risk(request, pk):
    require_loan_approval(request.user)
    record = get_object_or_404(LoanArrearsRecord.objects.select_related("loan_account", "fund"), pk=pk)
    form = LoanGovernanceActionForm(request.POST or None, fund=record.fund, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            accept_loan_arrears_risk(record, request.user, form.cleaned_data["reason"], governance_decision=form.cleaned_data.get("governance_decision"))
            messages.success(request, "Loan arrears risk accepted with audit evidence.")
            return redirect("loan_arrears_detail", pk=record.pk)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
    return render(request, "fund/loan_action.html", {"object": record, "title": "Accept arrears risk", "button_label": "Accept risk", "form": form})


@login_required
def loan_guarantor_exposure_list(request):
    require_loan_view(request.user)
    fund = current_fund_or_404()
    exposures = LoanGuarantorExposure.objects.filter(fund=fund).select_related("loan_account", "guarantor_member__user", "borrower_member__user")
    return render(request, "fund/loan_guarantor_exposure_list.html", {"fund": fund, "exposures": exposures, "member_view": False})


@login_required
def loan_guarantor_exposure_detail(request, pk):
    exposure = get_object_or_404(
        LoanGuarantorExposure.objects.select_related("loan_account", "guarantor_member__user", "borrower_member__user"),
        pk=pk,
    )
    profile = user_profile(request.user)
    if not can_view_loan_account(request.user, exposure.loan_account) and exposure.guarantor_member_id != getattr(profile, "pk", None):
        raise PermissionDenied("You do not have permission to view this guarantor exposure.")
    return render(request, "fund/loan_guarantor_exposure_detail.html", {"exposure": exposure})


@login_required
def loan_reminder_list(request):
    require_loan_view(request.user)
    fund = current_fund_or_404()
    form = LoanReminderFilterForm(request.GET or None)
    reminders = LoanReminderRecord.objects.filter(loan_account__fund=fund).select_related("loan_account", "member__user", "notification_message")
    if form.is_valid():
        if form.cleaned_data.get("status"):
            reminders = reminders.filter(status=form.cleaned_data["status"])
        if form.cleaned_data.get("reminder_type"):
            reminders = reminders.filter(reminder_type=form.cleaned_data["reminder_type"])
    return render(request, "fund/loan_reminder_list.html", {"fund": fund, "form": form, "reminders": reminders})


@login_required
def loan_reminder_detail(request, pk):
    reminder = get_object_or_404(
        LoanReminderRecord.objects.select_related("loan_account", "member__user", "notification_message", "repayment_schedule"),
        pk=pk,
    )
    if not can_view_loan_account(request.user, reminder.loan_account):
        raise PermissionDenied("You do not have permission to view this reminder.")
    return render(request, "fund/loan_reminder_detail.html", {"reminder": reminder})


@login_required
def loan_collection_note_new(request, pk):
    require_loan_review(request.user)
    account = get_object_or_404(LoanAccount.objects.select_related("fund", "member__user", "currency"), pk=pk)
    form = LoanCollectionNoteForm(request.POST or None, loan_account=account)
    if request.method == "POST" and form.is_valid():
        note = create_loan_collection_note(account, request.user, form.cleaned_data)
        messages.success(request, "Loan collection note recorded.")
        return redirect("loan_collection_note_detail", pk=note.pk)
    return render(request, "fund/loan_collection_note_form.html", {"form": form, "account": account})


@login_required
def loan_collection_note_detail(request, pk):
    note = get_object_or_404(LoanCollectionNote.objects.select_related("loan_account", "member__user", "created_by"), pk=pk)
    if not can_view_loan_account(request.user, note.loan_account):
        raise PermissionDenied("You do not have permission to view this note.")
    return render(request, "fund/loan_collection_note_detail.html", {"note": note})


@login_required
def loan_restructure_new(request, pk):
    account = get_object_or_404(LoanAccount.objects.select_related("fund", "member__user", "currency"), pk=pk)
    if not can_view_loan_account(request.user, account):
        raise PermissionDenied("You do not have permission to request a restructure for this loan.")
    form = LoanRestructureRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            restructure = create_loan_restructure_request(account, request.user, form.cleaned_data)
            messages.success(request, "Loan restructure request drafted.")
            return redirect("loan_restructure_detail", pk=restructure.pk)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
    return render(request, "fund/loan_restructure_form.html", {"form": form, "account": account})


@login_required
def loan_restructure_list(request):
    require_loan_view(request.user)
    fund = current_fund_or_404()
    restructures = LoanRestructureRequest.objects.filter(fund=fund).select_related("loan_account", "member__user")
    return render(request, "fund/loan_restructure_list.html", {"fund": fund, "restructures": restructures, "member_view": False})


@login_required
def loan_restructure_detail(request, pk):
    restructure = get_object_or_404(
        LoanRestructureRequest.objects.select_related("loan_account", "member__user", "reviewed_by", "approved_by", "rejected_by", "implemented_by", "linked_governance_decision"),
        pk=pk,
    )
    if not can_view_loan_account(request.user, restructure.loan_account):
        raise PermissionDenied("You do not have permission to view this restructure request.")
    return render(
        request,
        "fund/loan_restructure_detail.html",
        {
            "restructure": restructure,
            "decisions": restructure.control_decisions.select_related("actor").all(),
            "can_review": can_review_loans(request.user),
            "can_approve": can_approve_loans(request.user),
        },
    )


@login_required
def loan_restructure_submit(request, pk):
    restructure = get_object_or_404(LoanRestructureRequest.objects.select_related("loan_account"), pk=pk)
    form = LoanActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        submit_loan_restructure_request(restructure, request.user)
        messages.success(request, "Loan restructure request submitted.")
        return redirect("loan_restructure_detail", pk=restructure.pk)
    return render(request, "fund/loan_action.html", {"object": restructure, "title": "Submit restructure request", "button_label": "Submit", "form": form})


@login_required
def loan_restructure_approve(request, pk):
    require_loan_approval(request.user)
    restructure = get_object_or_404(LoanRestructureRequest.objects.select_related("fund", "loan_account"), pk=pk)
    form = LoanGovernanceActionForm(request.POST or None, fund=restructure.fund)
    if request.method == "POST" and form.is_valid():
        try:
            approve_loan_restructure_request(restructure, request.user, reason=form.cleaned_data["reason"], governance_decision=form.cleaned_data.get("governance_decision"))
            messages.success(request, "Loan restructure request approved. No ledger transaction was posted.")
            return redirect("loan_restructure_detail", pk=restructure.pk)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
    return render(request, "fund/loan_action.html", {"object": restructure, "title": "Approve restructure", "button_label": "Approve", "form": form})


@login_required
def loan_restructure_reject(request, pk):
    require_loan_approval(request.user)
    restructure = get_object_or_404(LoanRestructureRequest, pk=pk)
    form = LoanActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        reject_loan_restructure_request(restructure, request.user, form.cleaned_data["reason"])
        messages.success(request, "Loan restructure request rejected.")
        return redirect("loan_restructure_detail", pk=restructure.pk)
    return render(request, "fund/loan_action.html", {"object": restructure, "title": "Reject restructure", "button_label": "Reject", "form": form})


@login_required
def loan_restructure_implement(request, pk):
    require_loan_approval(request.user)
    restructure = get_object_or_404(LoanRestructureRequest, pk=pk)
    form = LoanActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            implement_loan_restructure_request(restructure, request.user, reason=form.cleaned_data["reason"] or form.cleaned_data["notes"])
            messages.success(request, "Loan restructure implemented by replacing unpaid future schedule rows.")
            return redirect("loan_restructure_detail", pk=restructure.pk)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
    return render(request, "fund/loan_action.html", {"object": restructure, "title": "Implement restructure", "button_label": "Implement", "form": form})


@login_required
def loan_writeoff_new(request, pk):
    require_loan_review(request.user)
    account = get_object_or_404(LoanAccount.objects.select_related("fund", "member__user", "currency"), pk=pk)
    policy = get_active_loan_risk_policy(account.fund)
    form = LoanWriteOffRequestForm(request.POST or None, allow_partial=policy.allow_partial_writeoff)
    if request.method == "POST" and form.is_valid():
        try:
            writeoff = create_loan_writeoff_request(account, request.user, form.cleaned_data)
            messages.success(request, "Loan write-off request drafted. Approval and posting are separate explicit actions.")
            return redirect("loan_writeoff_detail", pk=writeoff.pk)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
    return render(request, "fund/loan_writeoff_form.html", {"form": form, "account": account})


@login_required
def loan_writeoff_list(request):
    require_loan_view(request.user)
    fund = current_fund_or_404()
    writeoffs = LoanWriteOffRequest.objects.filter(fund=fund).select_related("loan_account", "member__user", "linked_writeoff_ledger_transaction")
    return render(request, "fund/loan_writeoff_list.html", {"fund": fund, "writeoffs": writeoffs, "member_view": False})


@login_required
def loan_writeoff_detail(request, pk):
    writeoff = get_object_or_404(
        LoanWriteOffRequest.objects.select_related("loan_account", "member__user", "reviewed_by", "approved_by", "posted_by", "linked_writeoff_ledger_transaction", "linked_reversal_ledger_transaction", "linked_governance_decision"),
        pk=pk,
    )
    if not can_view_loan_account(request.user, writeoff.loan_account):
        raise PermissionDenied("You do not have permission to view this write-off request.")
    return render(
        request,
        "fund/loan_writeoff_detail.html",
        {
            "writeoff": writeoff,
            "decisions": writeoff.control_decisions.select_related("actor").all(),
            "can_review": can_review_loans(request.user),
            "can_approve": can_approve_loans(request.user),
            "can_reverse": can_reverse_loans(request.user),
        },
    )


@login_required
def loan_writeoff_submit(request, pk):
    require_loan_review(request.user)
    writeoff = get_object_or_404(LoanWriteOffRequest, pk=pk)
    form = LoanActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        submit_loan_writeoff_request(writeoff, request.user)
        messages.success(request, "Loan write-off request submitted.")
        return redirect("loan_writeoff_detail", pk=writeoff.pk)
    return render(request, "fund/loan_action.html", {"object": writeoff, "title": "Submit write-off request", "button_label": "Submit", "form": form})


@login_required
def loan_writeoff_approve(request, pk):
    require_loan_approval(request.user)
    writeoff = get_object_or_404(LoanWriteOffRequest.objects.select_related("fund", "loan_account"), pk=pk)
    form = LoanGovernanceActionForm(request.POST or None, fund=writeoff.fund)
    if request.method == "POST" and form.is_valid():
        try:
            approve_loan_writeoff_request(writeoff, request.user, reason=form.cleaned_data["reason"], governance_decision=form.cleaned_data.get("governance_decision"))
            messages.success(request, "Loan write-off request approved. No ledger transaction was posted.")
            return redirect("loan_writeoff_detail", pk=writeoff.pk)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
    return render(request, "fund/loan_action.html", {"object": writeoff, "title": "Approve write-off", "button_label": "Approve", "form": form})


@login_required
def loan_writeoff_reject(request, pk):
    require_loan_approval(request.user)
    writeoff = get_object_or_404(LoanWriteOffRequest, pk=pk)
    form = LoanActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        reject_loan_writeoff_request(writeoff, request.user, form.cleaned_data["reason"])
        messages.success(request, "Loan write-off request rejected.")
        return redirect("loan_writeoff_detail", pk=writeoff.pk)
    return render(request, "fund/loan_action.html", {"object": writeoff, "title": "Reject write-off", "button_label": "Reject", "form": form})


@login_required
def loan_writeoff_post(request, pk):
    require_loan_approval(request.user)
    writeoff = get_object_or_404(LoanWriteOffRequest, pk=pk)
    form = LoanActionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            post_loan_writeoff(writeoff, request.user, reason=form.cleaned_data["reason"] or form.cleaned_data["notes"])
            messages.success(request, "Loan write-off posted to the immutable ledger.")
            return redirect("loan_writeoff_detail", pk=writeoff.pk)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
    return render(request, "fund/loan_action.html", {"object": writeoff, "title": "Post write-off", "button_label": "Post write-off", "form": form})


@login_required
def loan_writeoff_reverse(request, pk):
    require_loan_approval(request.user)
    writeoff = get_object_or_404(LoanWriteOffRequest, pk=pk)
    form = LoanActionForm(request.POST or None, require_reason=True)
    if request.method == "POST" and form.is_valid():
        try:
            reverse_loan_writeoff(writeoff, request.user, form.cleaned_data["reason"])
            messages.success(request, "Loan write-off reversed with a correction ledger transaction.")
            return redirect("loan_writeoff_detail", pk=writeoff.pk)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
    return render(request, "fund/loan_action.html", {"object": writeoff, "title": "Reverse write-off", "button_label": "Reverse write-off", "form": form})


@login_required
def loan_risk_policy(request):
    require_loan_view(request.user)
    fund = current_fund_or_404()
    policy = get_active_loan_risk_policy(fund)
    can_edit = can_edit_loan_policy(request.user)
    if request.method == "POST":
        if not can_edit:
            raise PermissionDenied("Only a Founder Admin can edit loan risk policy.")
        form = LoanRiskPolicyForm(request.POST, instance=policy)
        if form.is_valid():
            policy = form.save(commit=False)
            policy.updated_by = request.user
            policy.save()
            write_audit_log("loan risk policy updated", policy, actor=request.user, request=request)
            messages.success(request, "Loan risk policy updated.")
            return redirect("loan_risk_policy")
    else:
        form = LoanRiskPolicyForm(instance=policy)
    return render(request, "fund/loan_risk_policy.html", {"fund": fund, "policy": policy, "form": form, "can_edit": can_edit})


@login_required
def loan_risk_reports(request):
    require_loan_export(request.user)
    fund = current_fund_or_404()
    report = request.GET.get("report", "arrears")
    reports = [
        "arrears",
        "ageing",
        "overdue-balances",
        "guarantor-exposure",
        "reminders",
        "collection-notes",
        "restructures",
        "writeoffs",
        "writeoff-accounting",
        "dashboard",
        "control-audit-timeline",
    ]
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="loan-controls-{report}.csv"'
        writer = csv.writer(response)
        if report in {"arrears", "ageing", "overdue-balances"}:
            writer.writerow(["Reference", "Loan", "Member", "Status", "Severity", "Stage", "Days overdue", "Principal overdue", "Interest overdue", "Total overdue"])
            for record in LoanArrearsRecord.objects.filter(fund=fund).select_related("loan_account", "member__user"):
                writer.writerow([record.arrears_reference, record.loan_account.loan_reference, record.member.user.email, record.status, record.severity, record.arrears_stage, record.days_overdue, record.principal_overdue, record.interest_overdue, record.total_overdue])
        elif report == "guarantor-exposure":
            writer.writerow(["Reference", "Loan", "Guarantor", "Borrower", "Status", "Guaranteed", "Current exposure", "Borrower overdue"])
            for exposure in LoanGuarantorExposure.objects.filter(fund=fund).select_related("loan_account", "guarantor_member__user", "borrower_member__user"):
                writer.writerow([exposure.exposure_reference, exposure.loan_account.loan_reference, exposure.guarantor_member.user.email, exposure.borrower_member.user.email, exposure.status, exposure.guaranteed_amount, exposure.current_exposure_amount, exposure.borrower_total_overdue])
        elif report == "reminders":
            writer.writerow(["Reference", "Loan", "Member", "Type", "Status", "Scheduled", "Notification"])
            for reminder in LoanReminderRecord.objects.filter(loan_account__fund=fund).select_related("loan_account", "member__user", "notification_message"):
                writer.writerow([reminder.reminder_reference, reminder.loan_account.loan_reference, reminder.member.user.email, reminder.reminder_type, reminder.status, reminder.scheduled_for, reminder.notification_message.message_reference if reminder.notification_message else ""])
        elif report == "collection-notes":
            writer.writerow(["Reference", "Loan", "Member", "Type", "Visibility", "Contact date", "Promise date", "Promise amount", "Created by"])
            for note in LoanCollectionNote.objects.filter(loan_account__fund=fund).select_related("loan_account", "member__user", "created_by"):
                writer.writerow([note.note_reference, note.loan_account.loan_reference, note.member.user.email, note.note_type, note.visibility, note.contact_date, note.promised_payment_date, note.promised_payment_amount, note.created_by.email if note.created_by else ""])
        elif report == "restructures":
            writer.writerow(["Reference", "Loan", "Member", "Type", "Status", "Current total", "Proposed term", "Implemented"])
            for restructure in LoanRestructureRequest.objects.filter(fund=fund).select_related("loan_account", "member__user"):
                writer.writerow([restructure.restructure_reference, restructure.loan_account.loan_reference, restructure.member.user.email, restructure.request_type, restructure.status, restructure.current_outstanding_total, restructure.proposed_term_months, restructure.implemented_at])
        elif report in {"writeoffs", "writeoff-accounting"}:
            writer.writerow(["Reference", "Loan", "Member", "Status", "Type", "Principal", "Interest", "Total", "Posted ledger", "Reversal ledger"])
            for writeoff in LoanWriteOffRequest.objects.filter(fund=fund).select_related("loan_account", "member__user", "linked_writeoff_ledger_transaction", "linked_reversal_ledger_transaction"):
                writer.writerow([writeoff.writeoff_reference, writeoff.loan_account.loan_reference, writeoff.member.user.email, writeoff.status, writeoff.writeoff_type, writeoff.requested_principal_writeoff, writeoff.requested_interest_writeoff, writeoff.requested_total_writeoff, writeoff.linked_writeoff_ledger_transaction.transaction_reference if writeoff.linked_writeoff_ledger_transaction else "", writeoff.linked_reversal_ledger_transaction.transaction_reference if writeoff.linked_reversal_ledger_transaction else ""])
        elif report == "dashboard":
            issues = reconcile_loan_arrears_and_exposure(fund)
            writer.writerow(["Metric", "Value"])
            writer.writerow(["Active arrears", LoanArrearsRecord.objects.filter(fund=fund).exclude(status=LoanArrearsRecord.Status.RESOLVED).count()])
            writer.writerow(["Open guarantor exposures", LoanGuarantorExposure.objects.filter(fund=fund).exclude(status=LoanGuarantorExposure.Status.RELEASED).count()])
            writer.writerow(["Pending restructures", LoanRestructureRequest.objects.filter(fund=fund, status__in=[LoanRestructureRequest.Status.SUBMITTED, LoanRestructureRequest.Status.UNDER_REVIEW, LoanRestructureRequest.Status.APPROVED]).count()])
            writer.writerow(["Pending write-offs", LoanWriteOffRequest.objects.filter(fund=fund, status__in=[LoanWriteOffRequest.Status.SUBMITTED, LoanWriteOffRequest.Status.UNDER_REVIEW, LoanWriteOffRequest.Status.APPROVED]).count()])
            writer.writerow(["Reconciliation issues", len(issues)])
        else:
            writer.writerow(["Loan", "Decision", "Actor", "Previous status", "New status", "Date", "Reason", "Notes"])
            for decision in LoanControlDecision.objects.filter(loan_account__fund=fund).select_related("loan_account", "actor"):
                writer.writerow([decision.loan_account.loan_reference, decision.decision_type, decision.actor.email if decision.actor else "System", decision.previous_status, decision.new_status, decision.decision_date, decision.reason, decision.notes])
        write_audit_log("loan control report exported", fund, actor=request.user, reason=report, request=request)
        return response
    issues = reconcile_loan_arrears_and_exposure(fund)
    return render(request, "fund/loan_risk_reports.html", {"fund": fund, "reports": reports, "selected_report": report, "issues": issues})


@login_required
def loan_reports(request):
    require_loan_export(request.user)
    fund = current_fund_or_404()
    report = request.GET.get("report", "active-loan-book")
    reports = [
        "products",
        "applications",
        "guarantors",
        "accounts",
        "active-loan-book",
        "schedules",
        "repayments",
        "balances",
        "evidence",
        "audit-timeline",
    ]
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="loans-{report}.csv"'
        writer = csv.writer(response)
        if report == "products":
            writer.writerow(["Reference", "Name", "Status", "Min", "Max", "Currency"])
            for product in LoanProduct.objects.filter(fund=fund).select_related("currency"):
                writer.writerow([product.product_reference, product.name, product.status, product.minimum_amount, product.maximum_amount, product.currency.code])
        elif report == "applications":
            writer.writerow(["Reference", "Applicant", "Product", "Amount", "Status", "Eligibility"])
            for app in LoanApplication.objects.filter(fund=fund).select_related("applicant_user", "loan_product", "currency"):
                writer.writerow([app.application_reference, app.applicant_user.email, app.loan_product.name, app.requested_amount, app.status, app.eligibility_status])
        elif report == "guarantors":
            writer.writerow(["Application", "Guarantor", "Status", "Amount", "Percent"])
            for guarantor in LoanGuarantor.objects.filter(loan_application__fund=fund).select_related("loan_application", "guarantor_user"):
                writer.writerow([guarantor.loan_application.application_reference, guarantor.guarantor_user.email, guarantor.status, guarantor.guaranteed_amount, guarantor.guarantee_percent])
        elif report in {"accounts", "active-loan-book", "balances"}:
            writer.writerow(["Reference", "Member", "Status", "Principal", "Repaid", "Outstanding", "Currency"])
            queryset = LoanAccount.objects.filter(fund=fund).select_related("member__user", "currency")
            if report == "active-loan-book":
                queryset = queryset.filter(status=LoanAccount.Status.ACTIVE)
            for account in queryset:
                writer.writerow([account.loan_reference, account.member.user.email, account.status, account.principal_amount, account.total_repaid_amount, account.outstanding_total, account.currency.code])
        elif report == "schedules":
            writer.writerow(["Loan", "Installment", "Due date", "Principal due", "Interest due", "Total due", "Paid", "Status"])
            for schedule in LoanRepaymentSchedule.objects.filter(loan_account__fund=fund).select_related("loan_account"):
                writer.writerow([schedule.loan_account.loan_reference, schedule.installment_number, schedule.due_date, schedule.principal_due, schedule.interest_due, schedule.total_due, schedule.total_paid, schedule.status])
        elif report == "repayments":
            writer.writerow(["Reference", "Loan", "Amount", "Principal", "Interest", "Date", "Status"])
            for repayment in LoanRepayment.objects.filter(loan_account__fund=fund).select_related("loan_account"):
                writer.writerow([repayment.repayment_reference, repayment.loan_account.loan_reference, repayment.amount, repayment.principal_component, repayment.interest_component, repayment.repayment_date, repayment.status])
        elif report == "evidence":
            writer.writerow(["Loan", "Type", "Amount", "Date", "Status", "Uploaded by"])
            for evidence in LoanDisbursementEvidence.objects.filter(loan_account__fund=fund).select_related("loan_account", "uploaded_by"):
                writer.writerow([evidence.loan_account.loan_reference, evidence.evidence_type, evidence.amount, evidence.disbursement_date, evidence.verification_status, evidence.uploaded_by.email if evidence.uploaded_by else ""])
        else:
            writer.writerow(["Model", "Object", "Action", "Actor", "Timestamp", "Reason"])
            for log in AuditLog.objects.filter(model_name__in=["LoanApplication", "LoanAccount", "LoanRepayment", "LoanGuarantor", "LoanDisbursementEvidence"]).select_related("actor").order_by("-timestamp")[:500]:
                writer.writerow([log.model_name, log.object_id, log.action, log.actor.email if log.actor else "", log.timestamp, log.reason])
        write_audit_log("loan report exported", fund, actor=request.user, reason=report, request=request)
        return response
    return render(request, "fund/loan_reports.html", {"fund": fund, "reports": reports, "selected_report": report})


@login_required
def my_loans(request):
    profile = _member_profile_required(request.user)
    applications = LoanApplication.objects.filter(applicant_member=profile).select_related("loan_product", "currency")
    accounts = LoanAccount.objects.filter(member=profile).select_related("loan_product", "currency")
    return render(request, "fund/my_loans.html", {"applications": applications, "accounts": accounts})


@login_required
def my_loan_application_detail(request, pk):
    application = get_object_or_404(LoanApplication, pk=pk, applicant_user=request.user)
    return loan_application_detail(request, application.pk)


@login_required
def my_loan_account_detail(request, pk):
    account = get_object_or_404(LoanAccount, pk=pk, user=request.user)
    return loan_account_detail(request, account.pk)


@login_required
def my_loan_guarantees(request):
    profile = _member_profile_required(request.user)
    guarantees = LoanGuarantor.objects.filter(guarantor_member=profile).select_related("loan_application__applicant_user", "loan_application__currency")
    return render(request, "fund/my_loan_guarantees.html", {"guarantees": guarantees})


@login_required
def my_loan_arrears(request):
    profile = _member_profile_required(request.user)
    records = LoanArrearsRecord.objects.filter(member=profile).select_related("loan_account", "loan_account__currency", "member__user")
    return render(request, "fund/loan_arrears_list.html", {"records": records, "member_view": True})


@login_required
def my_loan_guarantor_exposure(request):
    profile = _member_profile_required(request.user)
    exposures = LoanGuarantorExposure.objects.filter(guarantor_member=profile).select_related("loan_account", "guarantor_member__user", "borrower_member__user")
    return render(request, "fund/loan_guarantor_exposure_list.html", {"exposures": exposures, "member_view": True})


@login_required
def my_loan_restructures(request):
    profile = _member_profile_required(request.user)
    restructures = LoanRestructureRequest.objects.filter(member=profile).select_related("loan_account", "member__user")
    return render(request, "fund/loan_restructure_list.html", {"restructures": restructures, "member_view": True})


@login_required
def my_loan_writeoffs(request):
    profile = _member_profile_required(request.user)
    writeoffs = LoanWriteOffRequest.objects.filter(member=profile).select_related("loan_account", "member__user", "linked_writeoff_ledger_transaction")
    return render(request, "fund/loan_writeoff_list.html", {"writeoffs": writeoffs, "member_view": True})
    CleanPilotDatasetRun,
