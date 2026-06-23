from django.core.management.base import BaseCommand

from fund.models import NotificationTemplate
from fund.services import notification_reference


DEFAULT_TEMPLATES = {
    "member_invitation": (
        "Invitation to First Principal Fund",
        "Hello {full_name},\n\nYou have been invited to join {fund_name}. Open this secure link to continue: {invitation_url}\n\nThis message contains no financial records or private member data.",
    ),
    "password_reset": (
        "First Principal Fund password reset",
        "Hello {recipient_name},\n\nA password reset was requested. Continue inside the app: {security_url}\n\nIgnore this message if you did not request it.",
    ),
    "account_security": (
        "First Principal Fund account security notice",
        "Hello {recipient_name},\n\nA security event was recorded for your account. Review your account security page: {security_url}",
    ),
    "two_factor_enabled": (
        "Two-factor authentication enabled",
        "Hello {recipient_name},\n\nTwo-factor authentication was enabled for your account. Review security settings: {security_url}",
    ),
    "two_factor_reset": (
        "Two-factor authentication reset",
        "Hello {recipient_name},\n\nTwo-factor authentication was reset for your account. Review security settings: {security_url}",
    ),
    "login_lockout": (
        "Account locked after failed login attempts",
        "Hello {recipient_name},\n\nYour account was locked after failed login attempts. Review security settings: {security_url}",
    ),
    "contribution_due": (
        "Contribution due reminder",
        "Hello {recipient_name},\n\nA contribution of {amount} is due on {due_date}. View your contribution page: {contribution_url}",
    ),
    "contribution_overdue": (
        "Contribution overdue reminder",
        "Hello {recipient_name},\n\nA contribution of {amount} due on {due_date} is still outstanding. View your contribution page: {contribution_url}",
    ),
    "bank_reconciliation_required": (
        "Bank reconciliation attention required",
        "Hello {recipient_name},\n\n{warning}\n\nOpen operations: {operations_url}",
    ),
    "monthly_close_reminder": (
        "Monthly close attention required",
        "Hello {recipient_name},\n\n{warning}\n\nOpen operations: {operations_url}",
    ),
    "statement_published": (
        "Your member statement is available",
        "Hello {recipient_name},\n\nStatement {statement_reference} for {period} is available inside First Principal Fund: {statement_url}\n\nNo statement PDF is attached to this email.",
    ),
    "withdrawal_request_submitted": (
        "Withdrawal request submitted",
        "Hello {recipient_name},\n\nWithdrawal request {request_reference} is now {status}. View it securely in the app: {withdrawal_url}",
    ),
    "withdrawal_request_status_changed": (
        "Withdrawal request status changed",
        "Hello {recipient_name},\n\nWithdrawal request {request_reference} is now {status}. View it securely in the app: {withdrawal_url}",
    ),
    "withdrawal_execution_status_changed": (
        "Withdrawal execution status changed",
        "Hello {recipient_name},\n\nWithdrawal execution {execution_reference} is now {status}. View it securely in the app: {execution_url}",
    ),
    "payment_evidence_required": (
        "Withdrawal payment evidence required",
        "Hello {recipient_name},\n\nWithdrawal execution {execution_reference} requires payment evidence to be recorded in the app: {execution_url}",
    ),
    "governance_acknowledgement_required": (
        "Governance acknowledgement required",
        "Hello {recipient_name},\n\nPlease acknowledge {document_title} by {due_date}: {acknowledgement_url}",
    ),
    "governance_acknowledgement_overdue": (
        "Governance acknowledgement overdue",
        "Hello {recipient_name},\n\nThe acknowledgement for {document_title} was due by {due_date}. Open the acknowledgement page: {acknowledgement_url}",
    ),
    "onboarding_application_submitted": (
        "Membership application submitted",
        "Hello {recipient_name},\n\nThe application for {application_name} is now {status}. View status inside the app: {application_url}",
    ),
    "onboarding_application_status_changed": (
        "Membership application status changed",
        "Hello {recipient_name},\n\nThe application for {application_name} is now {status}. View status inside the app: {application_url}",
    ),
    "investment_valuation_required": (
        "Investment valuation required",
        "Hello {recipient_name},\n\nA valuation is required for {asset_name}. Open investment records: {investment_url}",
    ),
    "investment_risk_review_required": (
        "Investment risk review required",
        "Hello {recipient_name},\n\nA risk review is required for {fund_name}. Open risk controls: {risk_url}",
    ),
    "performance_report_published": (
        "Performance summary published",
        "Hello {recipient_name},\n\nPerformance report {period_reference} for {period} is available: {performance_url}\n\nThis message is informational and not investment advice.",
    ),
    "loan_application_submitted": (
        "Loan application submitted",
        "Hello {recipient_name},\n\nLoan application {application_reference} is now {status}. View it securely in the app: {loan_url}",
    ),
    "loan_application_status_changed": (
        "Loan application status changed",
        "Hello {recipient_name},\n\nLoan application {application_reference} is now {status}. View it securely in the app: {loan_url}",
    ),
    "loan_guarantor_request": (
        "Loan guarantee request",
        "Hello {recipient_name},\n\n{applicant_name} requested a loan guarantee for application {application_reference}. Respond securely in the app: {guarantee_url}",
    ),
    "loan_guarantor_status_changed": (
        "Loan guarantee status changed",
        "Hello {recipient_name},\n\n{guarantor_name} is now {status} for loan application {application_reference}. View securely in the app: {loan_url}",
    ),
    "loan_account_created": (
        "Loan account created",
        "Hello {recipient_name},\n\nLoan account {loan_reference} is now {status}. View it securely in the app: {loan_url}",
    ),
    "loan_disbursement_posted": (
        "Loan disbursement recorded",
        "Hello {recipient_name},\n\nA manual/off-system loan disbursement of {amount} was recorded for {loan_reference}. View securely in the app: {loan_url}",
    ),
    "loan_repayment_due": (
        "Loan repayment due",
        "Hello {recipient_name},\n\nA loan repayment is due. View your loan securely in the app: {loan_url}",
    ),
    "loan_repayment_overdue": (
        "Loan repayment overdue",
        "Hello {recipient_name},\n\nA loan repayment is overdue. View your loan securely in the app: {loan_url}",
    ),
    "loan_arrears_detected": (
        "Loan arrears detected",
        "Hello {recipient_name},\n\nLoan {loan_reference} has an overdue amount of {amount}. View your loan securely in the app: {loan_url}",
    ),
    "loan_restructure_status_changed": (
        "Loan restructure status changed",
        "Hello {recipient_name},\n\nLoan {loan_reference} restructure status is now {status}. View securely in the app: {loan_url}",
    ),
    "loan_writeoff_status_changed": (
        "Loan write-off status changed",
        "Hello {recipient_name},\n\nLoan {loan_reference} write-off status changed. View securely in the app: {loan_url}",
    ),
    "loan_guarantor_exposure_notice": (
        "Loan guarantor exposure notice",
        "Hello {recipient_name},\n\nA guarantor exposure notice is available. View securely in the app: {loan_url}",
    ),
    "loan_collection_note_member_visible": (
        "Loan account note available",
        "Hello {recipient_name},\n\nA member-visible note was added to loan {loan_reference}. View securely in the app: {loan_url}",
    ),
    "loan_repayment_posted": (
        "Loan repayment recorded",
        "Hello {recipient_name},\n\nLoan repayment {repayment_reference} for {amount} was recorded. View securely in the app: {loan_url}",
    ),
    "distribution_declaration_approved": (
        "Member distribution approved",
        "Hello {recipient_name},\n\nDistribution declaration {declaration_reference} is now {status}. View securely in the app: {distribution_url}\n\nThis message is not tax or legal advice.",
    ),
    "distribution_entitlement_calculated": (
        "Member distribution entitlement calculated",
        "Hello {recipient_name},\n\nA member distribution entitlement of {amount} was calculated for declaration {declaration_reference}. View securely in the app: {distribution_url}\n\nThis message is informational and not tax advice.",
    ),
    "distribution_payment_evidence_required": (
        "Distribution payment evidence required",
        "Hello {recipient_name},\n\nDistribution declaration {declaration_reference} has an entitlement of {amount}. Payment remains manual/off-system and evidence should be recorded in the app: {distribution_url}",
    ),
    "distribution_entitlement_paid": (
        "Distribution entitlement payment recorded",
        "Hello {recipient_name},\n\nA manual/off-system distribution payment of {amount} was recorded for declaration {declaration_reference}. View securely in the app: {distribution_url}",
    ),
    "distribution_completed": (
        "Distribution completed",
        "Hello {recipient_name},\n\nDistribution declaration {declaration_reference} is now {status}. View securely in the app: {distribution_url}",
    ),
    "distribution_reversed": (
        "Distribution reversed",
        "Hello {recipient_name},\n\nDistribution declaration {declaration_reference} was reversed through correction records. View securely in the app: {distribution_url}",
    ),
    "member_annual_summary_published": (
        "Annual member summary available",
        "Hello {recipient_name},\n\nYour information-only annual member summary for {reporting_period} is available inside First Principal Fund: {summary_url}\n\nNo tax advice or tax calculation is included in this email.",
    ),
    "export_pack_generated": (
        "Reporting export pack generated",
        "Hello {recipient_name},\n\nExport pack {pack_reference} has been generated. Open it securely in the app: {export_pack_url}\n\nThe pack is source data only and is not tax advice.",
    ),
    "export_pack_failed": (
        "Reporting export pack failed",
        "Hello {recipient_name},\n\nExport pack {pack_reference} could not be generated. Error: {error}\n\nOpen the pack record securely in the app: {export_pack_url}",
    ),
    "integrity_critical_issue": (
        "Critical integrity issue detected",
        "Hello {recipient_name},\n\nIntegrity issue {issue_reference} requires review: {title}. Open the Integrity Center securely inside the app.",
    ),
    "integrity_run_failed": (
        "Integrity run failed",
        "Hello {recipient_name},\n\nIntegrity run {run_reference} failed. Error: {error_message}\n\nOpen the Integrity Center securely inside the app.",
    ),
    "integrity_stale_run_warning": (
        "Integrity checks are stale",
        "Hello {recipient_name},\n\nIntegrity checks have not run within policy. Open the Integrity Center securely inside the app.",
    ),
    "integrity_issue_assigned": (
        "Integrity issue assigned",
        "Hello {recipient_name},\n\nIntegrity issue {issue_reference} has been assigned for review. Open the Integrity Center securely inside the app.",
    ),
    "integrity_issue_resolved": (
        "Integrity issue resolved",
        "Hello {recipient_name},\n\nIntegrity issue {issue_reference} has been resolved. Open the Integrity Center securely inside the app.",
    ),
    "integrity_risk_accepted": (
        "Integrity risk accepted",
        "Hello {recipient_name},\n\nIntegrity issue {issue_reference} has been accepted as risk through the recorded workflow. Open the Integrity Center securely inside the app.",
    ),
    "integrity_workflow_blocked": (
        "Workflow blocked by integrity issue",
        "Hello {recipient_name},\n\nThe {workflow} workflow was blocked by unresolved critical integrity issue(s): {issue_references}. Open the Integrity Center securely inside the app.",
    ),
    "remediation_plan_assigned": (
        "Remediation plan assigned",
        "Hello {recipient_name},\n\nRemediation plan {plan_reference} has been assigned: {title}. Open the Remediation Center securely inside the app.",
    ),
    "remediation_task_assigned": (
        "Remediation task assigned",
        "Hello {recipient_name},\n\nRemediation task {task_reference} has been assigned: {title}. Open the Remediation Center securely inside the app.",
    ),
    "remediation_task_overdue": (
        "Remediation attention required",
        "Hello {recipient_name},\n\nRemediation item {issue_reference} requires attention: {title}. Open the Remediation Center securely inside the app.",
    ),
    "critical_remediation_ready_for_review": (
        "Critical remediation ready for review",
        "Hello {recipient_name},\n\nCritical remediation plan {plan_reference} is ready for review: {title}. Open the Remediation Center securely inside the app.",
    ),
    "remediation_plan_signed_off": (
        "Remediation plan signed off",
        "Hello {recipient_name},\n\nRemediation plan {plan_reference} has been signed off: {title}. Open the Remediation Center securely inside the app.",
    ),
    "remediation_evidence_rejected": (
        "Remediation evidence rejected",
        "Hello {recipient_name},\n\nRemediation evidence {evidence_reference} was rejected. Reason: {reason}. Open the Remediation Center securely inside the app.",
    ),
    "remediation_exception_expiring": (
        "Remediation exception expiring",
        "Hello {recipient_name},\n\nA remediation exception is expiring soon. Open the Remediation Center securely inside the app.",
    ),
    "remediation_exception_expired": (
        "Remediation exception expired",
        "Hello {recipient_name},\n\nRemediation exception {exception_reference} has expired. Open the Remediation Center securely inside the app.",
    ),
    "pre_live_readiness_gate_failed": (
        "Pre-live readiness gate has blockers",
        "Hello {recipient_name},\n\nReadiness checklist {checklist_reference} has blockers: {summary}. Open the Remediation Center securely inside the app.",
    ),
    "operational_signoff_completed": (
        "Operational sign-off completed",
        "Hello {recipient_name},\n\nOperational checklist {checklist_reference} has been signed off. Open the Remediation Center securely inside the app.",
    ),
    "acceptance_pack_failed": (
        "Acceptance pack failed",
        "Hello {recipient_name},\n\nAcceptance pack {pack_reference} has failed: {title}. Review it securely inside the app: {acceptance_url}",
    ),
    "critical_acceptance_case_failed": (
        "Critical acceptance case failed",
        "Hello {recipient_name},\n\nCritical acceptance case {test_reference} failed: {title}. Review it securely inside the app: {acceptance_url}",
    ),
    "readiness_gate_failed": (
        "Readiness gate failed",
        "Hello {recipient_name},\n\nThe operational readiness gate failed: {summary}. Review it securely inside the app: {acceptance_url}",
    ),
    "clean_pilot_dataset_seeded": (
        "Clean pilot dataset seeded",
        "Hello {recipient_name},\n\nClean pilot dataset run {run_reference} completed. {summary}\n\nReview acceptance status securely inside the app: {acceptance_url}",
    ),
    "route_permission_check_failed": (
        "Route permission check failed",
        "Hello {recipient_name},\n\nRoute permission check {run_reference} failed. {summary}\n\nReview acceptance reports securely inside the app: {acceptance_url}",
    ),
    "acceptance_pack_passed": (
        "Acceptance pack passed",
        "Hello {recipient_name},\n\nAcceptance pack {pack_reference} passed: {title}. Review it securely inside the app: {acceptance_url}",
    ),
    "year_end_checklist_completed": (
        "Year-end checklist completed",
        "Hello {recipient_name},\n\nYear-end checklist {checklist_reference} was completed. Open reporting securely in the app: {reporting_url}",
    ),
    "backup_failed": (
        "Operations warning: backup failed",
        "Hello {recipient_name},\n\n{warning}\n\nOpen operations: {operations_url}",
    ),
    "backup_stale": (
        "Operations warning: backup stale",
        "Hello {recipient_name},\n\n{warning}\n\nOpen operations: {operations_url}",
    ),
    "operations_warning": (
        "Operations warning",
        "Hello {recipient_name},\n\n{warning}\n\nOpen operations: {operations_url}",
    ),
    "general_notice": (
        "First Principal Fund notice",
        "Hello {recipient_name},\n\n{message}\n\nOpen First Principal Fund: {app_url}",
    ),
    "other": (
        "First Principal Fund notification",
        "Hello {recipient_name},\n\n{message}\n\nOpen First Principal Fund: {app_url}",
    ),
}


class Command(BaseCommand):
    help = "Seed active default notification templates for Milestone 17."

    def handle(self, *args, **options):
        created = 0
        updated = 0
        for event_type, (subject, body_text) in DEFAULT_TEMPLATES.items():
            reference = f"FPF-NTPL-{event_type.upper().replace('_', '-')}"
            template, was_created = NotificationTemplate.objects.update_or_create(
                template_reference=reference,
                defaults={
                    "name": event_type.replace("_", " ").title(),
                    "template_type": NotificationTemplate.TemplateType.EMAIL,
                    "event_type": event_type,
                    "subject_template": subject,
                    "body_text_template": body_text,
                    "body_html_template": "",
                    "status": NotificationTemplate.Status.ACTIVE,
                    "is_system_default": True,
                    "visible_to_members": event_type
                    in {
                        "statement_published",
                        "withdrawal_request_submitted",
                        "withdrawal_request_status_changed",
                        "withdrawal_execution_status_changed",
                        "governance_acknowledgement_required",
                        "governance_acknowledgement_overdue",
                        "onboarding_application_submitted",
                        "onboarding_application_status_changed",
                        "performance_report_published",
                        "loan_application_submitted",
                        "loan_application_status_changed",
                        "loan_guarantor_request",
                        "loan_guarantor_status_changed",
                        "loan_account_created",
                        "loan_disbursement_posted",
                        "loan_repayment_due",
                        "loan_repayment_overdue",
                        "loan_arrears_detected",
                        "loan_restructure_status_changed",
                        "loan_writeoff_status_changed",
                        "loan_guarantor_exposure_notice",
                        "loan_collection_note_member_visible",
                        "loan_repayment_posted",
                        "distribution_entitlement_calculated",
                        "distribution_entitlement_paid",
                        "distribution_reversed",
                        "member_annual_summary_published",
                    },
                },
            )
            if not template.template_reference:
                template.template_reference = notification_reference("FPF-NTPL")
                template.save(update_fields=["template_reference", "updated_at"])
            if was_created:
                created += 1
            else:
                updated += 1
        self.stdout.write(self.style.SUCCESS(f"Seeded notification templates. Created: {created}. Updated: {updated}."))
