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
from .services import (
    can_view_all_contributions,
    can_view_all_financials,
    can_view_all_governance,
    can_view_all_statements,
    can_view_all_withdrawal_executions,
    can_view_all_withdrawals,
    can_view_bank_records,
    can_view_distributions,
    can_view_investment_risk,
    can_view_investments,
    can_view_loans,
    can_view_month_close,
    can_view_notifications,
    can_view_performance,
    can_view_membership_applications,
    is_auditor,
    is_founder_admin,
    is_secretary,
    is_treasurer,
)


def user_has_profile(user):
    try:
        return bool(user.profile)
    except Exception:
        return False


def is_authenticated(user):
    return bool(getattr(user, "is_authenticated", False))


def can_view_security(user):
    return is_authenticated(user)


def can_view_settings(user):
    return is_authenticated(user)


def can_view_audit_log(user):
    return bool(
        is_authenticated(user)
        and (is_founder_admin(user) or is_treasurer(user) or is_secretary(user) or is_auditor(user))
    )


def can_access_route(user, route_name):
    if not is_authenticated(user):
        return False
    checks = {
        "dashboard": lambda u: True,
        "global_search": lambda u: True,
        "user_settings": can_view_settings,
        "two_factor": can_view_security,
        "security_dashboard": can_view_security,
        "my_notifications": lambda u: True,
        "my_notification_preferences": lambda u: True,
        "ledger_list": lambda u: True,
        "member_account_list": can_view_all_financials,
        "my_member_account": lambda u: user_has_profile(u),
        "contribution_schedule_list": can_view_all_contributions,
        "my_contributions": lambda u: user_has_profile(u),
        "bank_dashboard": can_view_bank_records,
        "monthly_close_list": can_view_month_close,
        "statement_list": can_view_all_statements,
        "my_statements": lambda u: user_has_profile(u),
        "withdrawal_list": can_view_all_withdrawals,
        "my_withdrawals": lambda u: user_has_profile(u),
        "withdrawal_execution_list": can_view_all_withdrawal_executions,
        "my_withdrawal_executions": lambda u: user_has_profile(u),
        "distribution_dashboard": can_view_distributions,
        "my_distributions": lambda u: user_has_profile(u),
        "investment_dashboard": can_view_investments,
        "investment_risk_dashboard": can_view_investment_risk,
        "my_investments": lambda u: user_has_profile(u),
        "performance_dashboard": can_view_performance,
        "my_performance": lambda u: user_has_profile(u),
        "loan_dashboard": can_view_loans,
        "loan_risk_dashboard": can_view_loans,
        "my_loans": lambda u: user_has_profile(u),
        "my_loan_guarantees": lambda u: user_has_profile(u),
        "governance_dashboard": lambda u: True,
        "governance_document_list": lambda u: True,
        "governance_decision_list": can_view_all_governance,
        "governance_meeting_list": can_view_all_governance,
        "governance_scenario_list": can_view_all_governance,
        "my_acknowledgements": lambda u: user_has_profile(u),
        "member_onboarding_dashboard": can_view_membership_applications,
        "member_invitation_list": can_view_membership_applications,
        "application_list": can_view_membership_applications,
        "my_application": lambda u: user_has_profile(u),
        "my_onboarding": lambda u: user_has_profile(u),
        "reporting_dashboard": can_view_reporting,
        "my_annual_summary_list": lambda u: user_has_profile(u),
        "audit_log_list": can_view_audit_log,
        "integrity_dashboard": can_view_integrity,
        "remediation_dashboard": can_view_remediation,
        "remediation_signoff_list": can_view_remediation,
        "acceptance_dashboard": can_view_acceptance,
        "production_simulation_dashboard": can_view_production_simulation,
        "production_simulation_run_list": can_view_production_simulation,
        "pilot_signoff_pack_list": can_view_production_simulation,
        "go_no_go_list": can_view_production_simulation,
        "production_simulation_policy": can_view_production_simulation,
        "production_simulation_reports": can_view_production_simulation,
        "deployment_hardening_dashboard": can_view_deployment_hardening,
        "production_preflight_list": can_view_deployment_hardening,
        "deployment_hardening_settings": can_view_deployment_hardening,
        "deployment_hardening_reports": can_view_deployment_hardening,
        "deployment_hardening_runbook": can_view_deployment_hardening,
        "staging_deployment_dashboard": can_view_staging_deployment,
        "staging_profile_list": can_view_staging_deployment,
        "staging_dry_run_list": can_view_staging_deployment,
        "staging_reports": can_view_staging_deployment,
        "staging_runbook": can_view_staging_deployment,
        "staging_readiness_dashboard": can_view_staging_readiness,
        "staging_readiness_blocker_list": can_view_staging_readiness,
        "staging_readiness_source_handoff": can_view_staging_readiness,
        "staging_readiness_pack_list": can_view_staging_readiness,
        "staging_readiness_reports": can_view_staging_readiness,
        "staging_readiness_runbook": can_view_staging_readiness,
        "readiness_closure_dashboard": can_view_readiness_closure,
        "readiness_closure_plan_list": can_view_readiness_closure,
        "readiness_go_no_go_list": can_view_readiness_closure,
        "readiness_closure_reports": can_view_readiness_closure,
        "readiness_closure_runbook": can_view_readiness_closure,
        "staging_activation_dashboard": can_view_staging_activation,
        "staging_server_profile_list": can_view_staging_activation,
        "staging_rehearsal_list": can_view_staging_activation,
        "staging_remote_check_list": can_view_staging_activation,
        "staging_smoke_test_list": can_view_staging_activation,
        "staging_backup_restore_list": can_view_staging_activation,
        "staging_approval_list": can_view_staging_activation,
        "staging_activation_reports": can_view_staging_activation,
        "staging_activation_runbook": can_view_staging_activation,
        "local_access_windows_dashboard": can_view_local_access_windows,
        "three_user_pilot_list": can_view_local_access_windows,
        "three_user_pilot_detail": can_view_local_access_windows,
        "three_user_pilot_runbook": can_view_local_access_windows,
        "local_access_profile_list": can_view_local_access_windows,
        "local_access_window_list": can_view_local_access_windows,
        "local_access_allowed_user_list": can_view_local_access_windows,
        "local_access_preflight_list": can_view_local_access_windows,
        "local_access_backup_list": can_view_local_access_windows,
        "local_access_notification_list": can_view_local_access_windows,
        "local_access_incident_list": can_view_local_access_windows,
        "local_access_reports": can_view_local_access_windows,
        "local_access_runbook": can_view_local_access_windows,
        "operations_dashboard": can_view_operations,
        "operations_runbooks": can_view_operations,
        "notification_dashboard": can_view_notifications,
    }
    check = checks.get(route_name)
    return bool(check and check(user))


def nav_item(user, label, route_name, icon, *args):
    if not can_access_route(user, route_name):
        return None
    try:
        url = reverse(route_name, args=args)
    except NoReverseMatch:
        return None
    active_prefixes = []
    active_priority = 0
    if route_name == "my_member_account":
        active_prefixes = ["/member-accounts/", "/my/account/"]
        active_priority = 20
    return {
        "label": label,
        "url": url,
        "icon": icon,
        "route_name": route_name,
        "active_prefixes": active_prefixes,
        "active_priority": active_priority,
    }


def _active_score(item, current_path):
    if not current_path:
        return 0
    score = 0
    for prefix in item.get("active_prefixes", []):
        if current_path == prefix or current_path.startswith(prefix):
            score = max(score, 100000 + int(item.get("active_priority") or 0) + len(prefix))
    item_url = item.get("url") or ""
    if item_url and item_url != "/" and (current_path == item_url or current_path.startswith(item_url)):
        score = max(score, int(item.get("active_priority") or 0) + len(item_url))
    return score


def build_sidebar_sections(user, current_path=""):
    if not is_authenticated(user):
        return []

    raw_sections = [
        (
            "Main",
            [
                ("Dashboard", "dashboard", "box"),
                ("Search", "global_search", "search"),
            ],
        ),
        (
            "My Portal",
            [
                ("My Account", "my_member_account", "database"),
                ("My Contributions", "my_contributions", "credit-card"),
                ("My Statements", "my_statements", "file-text"),
                ("My Withdrawals", "my_withdrawals", "corner-up-right"),
                ("My Distributions", "my_distributions", "share-2"),
                ("My Loans", "my_loans", "briefcase"),
                ("My Investments", "my_investments", "trending-up"),
                ("My Performance", "my_performance", "bar-chart"),
                ("My Annual Summaries", "my_annual_summary_list", "archive"),
                ("My Acknowledgements", "my_acknowledgements", "check-square"),
                ("My Application", "my_application", "file-plus"),
                ("My Onboarding", "my_onboarding", "list"),
            ],
        ),
        (
            "Fund Operations",
            [
                ("Members & Onboarding", "member_onboarding_dashboard", "users"),
                ("Invitations", "member_invitation_list", "mail"),
                ("Applications", "application_list", "file-plus"),
                ("Contributions", "contribution_schedule_list", "credit-card"),
                ("Ledger", "ledger_list", "book-open"),
                ("Member Accounts", "member_account_list", "database"),
                ("Bank & Reconciliation", "bank_dashboard", "shuffle"),
                ("Monthly Close", "monthly_close_list", "lock"),
                ("Statements", "statement_list", "file-text"),
                ("Investments", "investment_dashboard", "trending-up"),
                ("Investment Risk", "investment_risk_dashboard", "alert-triangle"),
                ("Performance", "performance_dashboard", "bar-chart"),
                ("Loans", "loan_dashboard", "briefcase"),
                ("Loan Risk", "loan_risk_dashboard", "alert-octagon"),
            ],
        ),
        (
            "Governance",
            [
                ("Documents", "governance_document_list", "folder"),
                ("Governance", "governance_dashboard", "shield"),
                ("Decisions", "governance_decision_list", "clipboard"),
                ("Meetings", "governance_meeting_list", "users"),
                ("Scenario Tests", "governance_scenario_list", "activity"),
                ("Withdrawals", "withdrawal_list", "corner-up-right"),
                ("Withdrawal Executions", "withdrawal_execution_list", "send"),
                ("Distributions", "distribution_dashboard", "share-2"),
                ("Reporting", "reporting_dashboard", "archive"),
                ("Audit Log", "audit_log_list", "clipboard"),
            ],
        ),
        (
            "System",
            [
                ("Integrity Center", "integrity_dashboard", "search"),
                ("Remediation Center", "remediation_dashboard", "tool"),
                ("Operational Sign-Off", "remediation_signoff_list", "check-square"),
                ("Acceptance Center", "acceptance_dashboard", "check-circle"),
                ("Production Simulation", "production_simulation_dashboard", "play-circle"),
                ("Simulation Sign-Off", "pilot_signoff_pack_list", "flag"),
                ("Deployment Hardening", "deployment_hardening_dashboard", "shield"),
                ("Production Preflight", "production_preflight_list", "activity"),
                ("Staging Deployment", "staging_deployment_dashboard", "upload-cloud"),
                ("Staging Readiness", "staging_readiness_dashboard", "check-circle"),
                ("Readiness Closure", "readiness_closure_dashboard", "shield"),
                ("Staging Activation", "staging_activation_dashboard", "server"),
                ("Local Access Windows", "local_access_windows_dashboard", "globe"),
                ("Security", "security_dashboard", "shield"),
                ("Operations", "operations_dashboard", "hard-drive"),
                ("Runbooks", "operations_runbooks", "list"),
                ("Notifications", "notification_dashboard", "bell"),
                ("Settings", "user_settings", "settings"),
            ],
        ),
    ]

    sections = []
    for title, items in raw_sections:
        visible_items = [
            item
            for item in (nav_item(user, label, route_name, icon) for label, route_name, icon in items)
            if item is not None
        ]
        if visible_items:
            section_title = "Fund Records" if title == "Fund Operations" and not can_view_all_financials(user) else title
            sections.append({"title": section_title, "items": visible_items})
    best_item = None
    best_score = 0
    for section in sections:
        for item in section["items"]:
            item["is_active"] = False
            score = _active_score(item, current_path)
            if score > best_score:
                best_score = score
                best_item = item
    if best_item:
        best_item["is_active"] = True
    return sections


def metric_target_url(user, title):
    normalized = title.lower()
    route_name = None
    if any(term in normalized for term in ["contribution", "schedule", "compliance", "missed", "partial", "payment status"]):
        route_name = "contribution_schedule_list" if can_access_route(user, "contribution_schedule_list") else "my_contributions"
    elif "active member" in normalized or normalized in {"member accounts"}:
        route_name = "member_account_list"
    elif any(term in normalized for term in ["ledger", "nav", "unit", "expense"]):
        route_name = "ledger_list"
    elif any(term in normalized for term in ["bank", "reconciliation", "unmatched"]):
        route_name = "bank_dashboard"
    elif any(term in normalized for term in ["monthly", "closed", "checklist"]):
        route_name = "monthly_close_list"
    elif "statement" in normalized:
        route_name = "statement_list" if can_access_route(user, "statement_list") else "my_statements"
    elif "withdrawal execution" in normalized:
        route_name = "withdrawal_execution_list" if can_access_route(user, "withdrawal_execution_list") else "my_withdrawal_executions"
    elif "withdrawal" in normalized:
        route_name = "withdrawal_list" if can_access_route(user, "withdrawal_list") else "my_withdrawals"
    elif "distribution" in normalized:
        route_name = "distribution_dashboard" if can_access_route(user, "distribution_dashboard") else "my_distributions"
    elif "investment risk" in normalized:
        route_name = "investment_risk_dashboard"
    elif "investment" in normalized:
        route_name = "investment_dashboard" if can_access_route(user, "investment_dashboard") else "my_investments"
    elif "performance" in normalized or "return" in normalized:
        route_name = "performance_dashboard" if can_access_route(user, "performance_dashboard") else "my_performance"
    elif "loan" in normalized:
        route_name = "loan_dashboard" if can_access_route(user, "loan_dashboard") else "my_loans"
    elif "governance" in normalized or "constitution" in normalized or "policy" in normalized or "acknowledgement" in normalized:
        route_name = "governance_dashboard" if can_access_route(user, "governance_dashboard") else "my_acknowledgements"
    elif any(term in normalized for term in ["invitation", "application", "onboarding", "conversion"]):
        route_name = "member_onboarding_dashboard" if can_access_route(user, "member_onboarding_dashboard") else "my_onboarding"
    elif "reporting" in normalized or "export" in normalized or "annual summary" in normalized:
        route_name = "reporting_dashboard" if can_access_route(user, "reporting_dashboard") else "my_annual_summary_list"
    elif "integrity" in normalized:
        route_name = "integrity_dashboard"
    elif any(term in normalized for term in ["readiness closure", "closure plan", "accepted readiness", "readiness go/no-go"]):
        route_name = "readiness_closure_dashboard"
    elif "remediation" in normalized or "readiness gate" in normalized:
        route_name = "remediation_dashboard"
    elif "acceptance" in normalized or "route matrix" in normalized or "clean pilot" in normalized:
        route_name = "acceptance_dashboard"
    elif any(term in normalized for term in ["production simulation", "simulation failed", "pilot sign-off", "sign-off packs", "go/no-go"]):
        route_name = "production_simulation_dashboard"
    elif any(term in normalized for term in ["production preflight", "deployment hardening", "smtp readiness", "protected media", "healthcheck"]):
        route_name = "deployment_hardening_dashboard"
    elif any(term in normalized for term in ["staging activation", "vps", "remote preflight", "backup restore drill", "activation approval"]):
        route_name = "staging_activation_dashboard"
    elif any(term in normalized for term in ["local access", "cloudflare", "tunnel", "portal window"]):
        route_name = "local_access_windows_dashboard"
    elif any(term in normalized for term in ["staging readiness", "readiness blocker", "readiness pack", "source handoff", "clean source"]):
        route_name = "staging_readiness_dashboard"
    elif any(term in normalized for term in ["staging", "github source"]):
        route_name = "staging_deployment_dashboard"
    elif "notification" in normalized:
        route_name = "notification_dashboard" if can_access_route(user, "notification_dashboard") else "my_notifications"

    if route_name and can_access_route(user, route_name):
        try:
            return reverse(route_name)
        except NoReverseMatch:
            return ""
    return ""


def card_dict(user, card):
    if isinstance(card, dict):
        data = card.copy()
        data.setdefault("url", metric_target_url(user, data.get("title", "")))
        return data
    title, value, caption, icon = card
    return {
        "title": title,
        "value": value,
        "caption": caption,
        "icon": icon,
        "url": metric_target_url(user, title),
    }
