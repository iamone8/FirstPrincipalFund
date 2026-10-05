"""Read-only presentation queries. No account creation, refresh or financial posting."""
from datetime import date
from decimal import Decimal
import logging

from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.urls import reverse
from django.utils import formats, timezone

from .models import (
    ContributionSchedule, DocumentAcknowledgement, Fund, LedgerTransaction,
    MemberMonthlySnapshot, MemberMonthlyStatement, MemberPerformanceSummary,
    MonthlyValuation, PortfolioPerformancePeriod,
)
from .services import (
    calculate_current_nav, can_create_transactions, can_view_all_financials,
    quantize_money, quantize_percent, user_role_name,
    visible_governance_documents_for_user,
)
from .ui import can_access_route


logger = logging.getLogger(__name__)


def month_offset(day, offset):
    year, month = divmod(day.year * 12 + day.month - 1 + offset, 12)
    return date(year, month + 1, 1)


def formatted_money(currency, value):
    if value is None:
        return "Not available"
    return f"{currency.code} {formats.number_format(quantize_money(value), decimal_pos=2, force_grouping=True)}"


def value_tone(value):
    if value is None or value == 0:
        return "neutral"
    return "positive" if value > 0 else "negative"


def _link(user, route):
    return reverse(route) if can_access_route(user, route) else ""


def minimal_dashboard_context(user, profile, today=None):
    """Discard partial results on failure; do not disclose exception or partial private data."""
    try:
        return _dashboard_data(user, profile, today or timezone.localdate())
    except Exception:
        logger.warning("Minimal dashboard data unavailable")
        return {"page_title": "Dashboard", "data_unavailable": True}


def _dashboard_data(user, profile, today):
    fund = Fund.objects.select_related("base_currency").first()
    context = {
        "page_title": "Dashboard", "fund": fund, "role_label": user_role_name(user) or "Administrator",
        "acknowledgements_url": _link(user, "my_acknowledgements"), "pending_acknowledgements": 0,
    }
    if profile:
        context["pending_acknowledgements"] = DocumentAcknowledgement.objects.filter(
            member=profile,
            status__in=[DocumentAcknowledgement.Status.PENDING, DocumentAcknowledgement.Status.OVERDUE],
        ).count()
    if not fund:
        return {**context, "no_fund": True}

    currency = fund.base_currency  # All authoritative base amounts use this currency, not a payment preference.
    all_financials = can_view_all_financials(user)
    start = month_offset(today, -11)
    months = [month_offset(start, offset) for offset in range(12)]
    closed = MonthlyValuation.objects.filter(
        fund=fund, close_status=MonthlyValuation.CloseStatus.CLOSED, period_end__lte=today,
    ).order_by("-year", "-month")
    latest = closed.first()
    history = closed.filter(period_end__gte=start).order_by("year", "month")
    snapshots = MemberMonthlySnapshot.objects.filter(
        fund=fund, member=profile, monthly_valuation__in=closed,
    ) if profile else MemberMonthlySnapshot.objects.none()

    if all_financials:
        value = calculate_current_nav(fund)
        value_basis = "Current fund NAV"
        value_date = today
        rows = [{"date": row.period_end, "value": row.closing_nav} for row in history]
        comparison = latest
        prior = closed.filter(year=latest.year - 1, month=latest.month).first() if latest else None
        comparison_value = latest.closing_nav if latest else None
        prior_value = prior.closing_nav if prior else None
    else:
        own_latest = snapshots.order_by("-year", "-month").first()
        value = own_latest.closing_value if own_latest else None
        value_basis = "Your latest closed value"
        value_date = own_latest.monthly_valuation.period_end if own_latest else None
        rows = [{"date": row.monthly_valuation.period_end, "value": row.closing_value}
                for row in snapshots.filter(monthly_valuation__period_end__gte=start)
                .select_related("monthly_valuation").order_by("year", "month")]
        comparison = own_latest.monthly_valuation if own_latest else None
        prior = snapshots.filter(year=own_latest.year - 1, month=own_latest.month).first() if own_latest else None
        comparison_value = value
        prior_value = prior.closing_value if prior else None

    change = percent = None
    if comparison and comparison.period_end >= start and prior_value is not None:
        change = quantize_money(comparison_value - prior_value)
        if prior_value > 0:
            percent = quantize_percent(change / prior_value * Decimal("100"))
    movement_tone = value_tone(change)
    movement_word = {"positive": "Increase", "negative": "Decrease", "neutral": "No change"}[movement_tone]
    movement = {
        "amount": change, "percent": percent, "tone": movement_tone, "label": movement_word,
        "amount_display": formatted_money(currency, abs(change)) if change is not None else "",
        "percent_display": formats.number_format(abs(percent), decimal_pos=2) if percent is not None else "",
        "from_display": formatted_money(currency, prior_value),
        "to_display": formatted_money(currency, comparison_value),
        "end": comparison.period_end if comparison else None,
    }

    period = PortfolioPerformancePeriod.objects.filter(
        fund=fund, status=PortfolioPerformancePeriod.Status.PUBLISHED, end_date__lte=today,
    ).order_by("-end_date", "-published_at", "-pk").first() if all_financials else None
    summary = None
    if not all_financials and profile:
        summary = MemberPerformanceSummary.objects.filter(
            member=profile, member_visible=True, performance_period__fund=fund,
            performance_period__status=PortfolioPerformancePeriod.Status.PUBLISHED,
            performance_period__end_date__lte=today,
        ).select_related("performance_period").order_by("-performance_period__end_date", "-pk").first()
        period = summary.performance_period if summary else None
    profit = (period.total_return_amount if all_financials else summary.estimated_member_gain_loss) if period else None

    # Snapshot values already contain the official closed value and unit allocation.
    participants = []
    if latest and all_financials:
        for snapshot in MemberMonthlySnapshot.objects.filter(monthly_valuation=latest).select_related("member__user").order_by("-closing_units", "pk")[:6]:
            name = snapshot.member.user.get_full_name() or snapshot.member.membership_number or "Member"
            share = quantize_percent(snapshot.closing_units / latest.closing_units * Decimal("100")) if latest.closing_units > 0 else None
            participants.append({
                "name": name, "initials": "".join(part[0] for part in name.split()[:2]).upper(),
                "share_percent": share, "share_value": snapshot.closing_value,
                "percent_display": formats.number_format(share, decimal_pos=1) if share is not None else "Not available",
                "value_display": formatted_money(currency, snapshot.closing_value),
            })

    contributions = LedgerTransaction.objects.filter(
        fund=fund, transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION,
        status=LedgerTransaction.Status.POSTED, direction=LedgerTransaction.Direction.INFLOW,
        reversal_of__isnull=True, transaction_date__range=(start, today),
    )
    if not all_financials:
        contributions = contributions.filter(member=profile) if profile else contributions.none()
    sums = {row["month"]: row["amount"] for row in contributions.order_by().annotate(
        month=TruncMonth("transaction_date")).values("month").annotate(amount=Sum("base_amount"))}
    contribution_rows = [{"date": month, "value": quantize_money(sums.get(month, Decimal("0.00")))} for month in months]
    for row in rows + contribution_rows:
        row["label"] = formats.date_format(row["date"], "M Y")
        row["display"] = formatted_money(currency, row["value"])
    by_month = {(row["date"].year, row["date"].month): row for row in rows}
    nav_series = [by_month.get((month.year, month.month), {
        "date": month, "label": formats.date_format(month, "M Y"),
        "value": None, "display": "No closed value",
    }) for month in months]

    insights = []
    if context["acknowledgements_url"]:
        insights.append({"title": "Acknowledgements", "detail": f"{context['pending_acknowledgements']} awaiting acknowledgement",
                         "url": context["acknowledgements_url"], "icon": "check-square"})
    if profile:
        schedule = ContributionSchedule.objects.filter(fund=fund, member=profile, status__in=[
            ContributionSchedule.Status.PENDING, ContributionSchedule.Status.PARTIAL, ContributionSchedule.Status.MISSED,
        ]).order_by("due_date", "pk").select_related("currency").first()
        if schedule:
            insights.append({"title": "Contribution due", "detail": f"{formatted_money(schedule.currency, schedule.amount_outstanding)} / {formats.date_format(schedule.due_date, 'd M Y')}",
                             "url": _link(user, "my_contributions"), "icon": "calendar"})
        statement = MemberMonthlyStatement.objects.filter(fund=fund, member=profile,
            status=MemberMonthlyStatement.Status.PUBLISHED).order_by("-year", "-month", "-statement_version").first()
        if statement:
            insights.append({"title": "Your latest statement", "detail": f"{statement.year}-{statement.month:02d} / Published",
                             "url": _link(user, "my_statements"), "icon": "file-text"})
    if latest:
        insights.append({"title": "Latest closed valuation", "detail": formats.date_format(latest.period_end, "F Y"),
                         "url": _link(user, "monthly_close_list"), "icon": "lock"})
    document = visible_governance_documents_for_user(user).filter(is_current=True).first()
    if document:
        insights.append({"title": "Current governance document", "detail": document.title,
                         "url": reverse("governance_document_detail", args=[document.pk]), "icon": "book-open"})

    return {**context,
        "currency_code": currency.code,
        "portfolio": {"value": value, "value_display": formatted_money(currency, value), "basis": value_basis, "value_date": value_date,
            "title": "Portfolio Value" if all_financials else "My Portfolio Value",
            "profit_scope": "Fund published result" if all_financials else "Your published result",
            "change_1y": percent, "change_1y_value": change, "movement": movement,
            "total_profit": profit, "profit_display": formatted_money(currency, profit), "profit_tone": value_tone(profit),
            "profit_label": "Gain" if profit and profit > 0 else "Loss" if profit and profit < 0 else "No gain or loss",
            "period": period, "profit_estimated": not all_financials, "participants": participants},
        "nav_rows": rows, "nav_chart_ready": len(rows) >= 2,
        "distribution": {"can_view_participants": all_financials, "date": latest.period_end if latest else None,
            "value": formatted_money(currency, latest.closing_nav) if latest else "Not available",
            "units": formats.number_format(latest.closing_units, decimal_pos=6, force_grouping=True) if latest else "Not available",
            "url": _link(user, "member_account_list")},
        "investment": {"rows": list(reversed(contribution_rows)), "has_data": bool(sums),
            "latest": contribution_rows[-1], "scope": "Fund contributions" if all_financials else "Your contributions",
            "url": _link(user, "contribution_schedule_list" if all_financials else "my_contributions"),
            "record_url": reverse("ledger_create") + "?transaction_type=contribution" if can_create_transactions(user) else ""},
        "chart_data": {"nav": nav_series, "contributions": contribution_rows, "currency": currency.code},
        "insights": insights,
    }
