"""Dashboard-only fixtures live in the test database, never the operator database."""
from calendar import monthrange
from datetime import date
from decimal import Decimal
import json
import os
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, override_settings
from django.test.html import parse_html
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import MemberProfile, Role, UserPreference
from fund.dashboard import minimal_dashboard_context, formatted_money, value_tone
from fund.models import (
    ContributionSchedule, Currency, DocumentAcknowledgement, Fund, GovernanceDocument, LedgerTransaction, MemberMonthlySnapshot,
    MemberMonthlyStatement, MemberPerformanceSummary, MonthlyValuation, PortfolioPerformancePeriod,
)
from fund.services import create_draft_transaction, post_transaction, reverse_transaction, calculate_current_nav


PROFIT_VISUAL_STATES = (
    ("positive", Decimal("8436.00"), "GBP 8,436.00", "positive", "Gain", "trending-up"),
    ("negative", Decimal("-1250.00"), "GBP -1,250.00", "negative", "Loss", "trending-down"),
    ("zero", Decimal("0.00"), "GBP 0.00", "neutral", "No gain or loss", "minus"),
    ("unavailable", None, "Not available", "neutral", None, None),
)


@override_settings(FEATURE_MINIMAL_DASHBOARD_V2=True, SECURITY_DEVELOPMENT_2FA_BYPASS=True,
                   LOCAL_ACCESS_WINDOW_MODE=False)
class DashboardV2Tests(TestCase):
    today = date(2026, 10, 5)

    @classmethod
    def setUpTestData(cls):
        cls.currency = Currency.objects.create(code="GBP", name="Pound Sterling", symbol="GBP")
        cls.fund = Fund.objects.create(base_currency=cls.currency)
        for key, role, name in [
            ("admin", "Founder Admin", "Alex Morgan"), ("member", "Founder Member", "Casey Ellis"),
            ("other", "Read-Only Member", "RestrictedParticipant Surname"), ("auditor", "Auditor", "Robin Smith"),
            ("treasurer", "Treasurer", "Taylor Quinn"), ("secretary", "Secretary", "Jordan Lee"),
        ]:
            user = get_user_model().objects.create_user(email=f"{key}@dashboard-test.local", username=key,
                first_name=name.split()[0], last_name=name.split()[1])
            MemberProfile.objects.create(user=user, role=Role.objects.create(name=role),
                membership_number=f"DASH-{key}", status=MemberProfile.Status.ACTIVE, default_currency=cls.currency)
            setattr(cls, key, user)
        cls.previous = cls.valuation(2025, 9, "1000.00")
        cls.latest = cls.valuation(2026, 9, "1250.00")
        cls.valuation(2026, 8, "1200.00")
        for valuation, own_value in [(cls.previous, "400.00"), (cls.latest, "500.00")]:
            MemberMonthlySnapshot.objects.create(fund=cls.fund, member=cls.member.profile,
                monthly_valuation=valuation, year=valuation.year, month=valuation.month,
                closing_units=Decimal("400"), closing_value=Decimal(own_value))
            MemberMonthlySnapshot.objects.create(fund=cls.fund, member=cls.other.profile,
                monthly_valuation=valuation, year=valuation.year, month=valuation.month,
                closing_units=Decimal("600"), closing_value=valuation.closing_nav - Decimal(own_value))
        cls.period = PortfolioPerformancePeriod.objects.create(fund=cls.fund, period_reference="DASH-PERIOD",
            period_type="annual", start_date=date(2025, 10, 1), end_date=date(2026, 9, 30), total_return_amount=Decimal("83.46"))
        cls.summary = MemberPerformanceSummary.objects.create(performance_period=cls.period,
            member=cls.member.profile, member_visible=True, estimated_member_gain_loss=Decimal("33.38"))
        MemberPerformanceSummary.objects.create(performance_period=cls.period,
            member=cls.other.profile, member_visible=True, estimated_member_gain_loss=Decimal("50.08"))
        cls.period.status = PortfolioPerformancePeriod.Status.PUBLISHED
        cls.period.save()
        cls.contribution("100.10", date(2026, 9, 1))
        cls.contribution("99.90", date(2026, 9, 12))
        cls.contribution("40.00", date(2026, 10, 1))
        cls.contribution("80.00", date(2026, 8, 1), cls.other)

    @classmethod
    def valuation(cls, year, month, nav, status=MonthlyValuation.CloseStatus.CLOSED):
        return MonthlyValuation.objects.create(fund=cls.fund, year=year, month=month,
            period_start=date(year, month, 1), period_end=date(year, month, monthrange(year, month)[1]),
            closing_nav=Decimal(nav), closing_units=Decimal("1000"), close_status=status)

    @classmethod
    def contribution(cls, amount, day, user=None, post=True):
        item = create_draft_transaction(fund=cls.fund, member=(user or cls.member).profile,
            transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION, transaction_date=day,
            description="Isolated dashboard fixture", original_amount=Decimal(amount),
            original_currency=cls.currency, base_amount=Decimal(amount), base_currency=cls.currency,
            direction=LedgerTransaction.Direction.INFLOW, created_by=cls.admin)
        return post_transaction(item, approved_by=cls.admin) if post else item

    def data(self, user=None):
        user = user or self.admin
        result = minimal_dashboard_context(user, user.profile, self.today)
        self.assertNotIn("data_unavailable", result)
        return result

    def page(self, user=None):
        self.client.force_login(user or self.admin)
        with patch("fund.dashboard.timezone.localdate", return_value=self.today):
            return self.client.get(reverse("dashboard"))

    def profit_card(self, response):
        self.assertEqual(response.status_code, 200)

        def elements(node):
            if not isinstance(node, str):
                yield node
                for child in node.children:
                    yield from elements(child)

        cards = [node for node in elements(parse_html(response.content.decode()))
                 if node.name == "section" and dict(node.attributes).get("aria-labelledby") == "profit-heading"]
        self.assertEqual(len(cards), 1)
        return str(cards[0])

    def set_profit_visual_fixture(self, amount):
        # Only this TestCase's isolated fixture is changed, never operator performance.
        PortfolioPerformancePeriod.objects.filter(pk=self.period.pk).update(
            total_return_amount=amount if amount is not None else Decimal("83.46"),
            status="published" if amount is not None else "archived",
        )

    def test_authoritative_nav_and_annual_closed_movement(self):
        data = self.data()
        self.assertEqual(data["portfolio"]["value"], calculate_current_nav(self.fund))
        self.assertEqual(data["portfolio"]["value"], Decimal("320.00"))
        self.assertEqual(data["portfolio"]["change_1y_value"], Decimal("250.00"))
        self.assertEqual(data["portfolio"]["change_1y"], Decimal("25.0000"))
        self.assertEqual(data["portfolio"]["total_profit"], Decimal("83.46"))
        response = self.page()
        for content in ["GBP 320.00", "Increase 25.00%", "GBP 250.00", "GBP 83.46", "Includes cash flows; not a return."]:
            self.assertContains(response, content)

    def test_annual_movement_requires_exact_prior_year_and_nonzero_basis(self):
        self.previous.close_status = MonthlyValuation.CloseStatus.REOPENED
        self.previous.save()
        self.assertIsNone(self.data()["portfolio"]["change_1y"])
        self.previous.close_status = MonthlyValuation.CloseStatus.CLOSED
        self.previous.closing_nav = Decimal("0")
        self.previous.save()
        self.assertIsNone(self.data()["portfolio"]["change_1y"])
        self.assertEqual(self.data()["portfolio"]["change_1y_value"], Decimal("1250.00"))

    def test_profit_never_falls_back_to_draft_or_future_result(self):
        for reference, end_date, status in [
            ("DRAFT", date(2026, 10, 4), "draft"),
            ("FUTURE-PUBLISHED", date(2026, 10, 31), "published"),
        ]:
            period = PortfolioPerformancePeriod.objects.create(fund=self.fund, period_reference=reference,
                period_type="monthly", start_date=date(2026, 10, 1), end_date=end_date,
                total_return_amount=Decimal("9999"))
            MemberPerformanceSummary.objects.create(performance_period=period, member=self.member.profile,
                member_visible=True, estimated_member_gain_loss=Decimal("8888"))
            period.status = status
            period.save()
        for user, expected in [(self.admin, "83.46"), (self.member, "33.38")]:
            self.assertEqual(self.data(user)["portfolio"]["total_profit"], Decimal(expected))
        PortfolioPerformancePeriod.objects.filter(pk=self.period.pk).update(status="archived")
        for user in [self.admin, self.member]:
            self.assertIsNone(self.data(user)["portfolio"]["total_profit"])
            self.assertIn("Not published", self.profit_card(self.page(user)))

    def test_monthly_contributions_and_calendar_boundaries(self):
        self.contribution("500", date(2025, 10, 31))
        self.contribution("10", date(2025, 11, 1))
        self.contribution("999", date(2026, 10, 6))
        self.contribution("600", date(2026, 10, 2), post=False)
        rows = self.data()["chart_data"]["contributions"]
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[0]["date"], date(2025, 11, 1))
        self.assertEqual(rows[0]["value"], Decimal("10"))
        self.assertEqual(rows[-2]["value"], Decimal("200"))
        self.assertEqual(rows[-1]["value"], Decimal("40"))
        self.assertEqual(rows[1]["value"], Decimal("0.00"))

    def test_reversed_original_and_correction_not_counted_as_investment(self):
        item = self.contribution("700", date(2026, 9, 1))
        reverse_transaction(item, reversed_by=self.admin, reason="Isolated fixture correction")
        self.assertEqual(self.data()["chart_data"]["contributions"][-2]["value"], Decimal("200"))

    def test_chart_only_closed_records_in_current_12_month_window(self):
        self.valuation(2026, 7, "999999", MonthlyValuation.CloseStatus.DRAFT)
        self.valuation(2026, 11, "999999")
        rows = self.data()["nav_rows"]
        self.assertEqual([row["label"] for row in rows], ["Aug 2026", "Sep 2026"])
        self.assertNotIn("999999", json.dumps(self.data()["chart_data"], default=str))
        series = self.data()["chart_data"]["nav"]
        self.assertEqual(len(series), 12)
        self.assertIsNone(series[0]["value"])
        self.assertIsNone(series[-1]["value"])

    def test_authorized_participants_use_closed_snapshot_not_live_units(self):
        for user in [self.admin, self.treasurer, self.auditor]:
            with self.subTest(role=user.profile.role.name):
                participants = self.data(user)["portfolio"]["participants"]
                self.assertEqual(self.data(user)["portfolio"]["total_profit"], Decimal("83.46"))
                row = next(row for row in participants if row["name"] == "Casey Ellis")
                self.assertEqual(row["share_percent"], Decimal("40.0000"))
                self.assertEqual(row["share_value"], Decimal("500.00"))
                self.assertEqual(row["initials"], "CE")

    def test_unprivileged_payload_and_html_exclude_other_participant_data(self):
        for user in [self.member, self.secretary]:
            with self.subTest(role=user.profile.role.name):
                data = self.data(user)
                self.assertEqual(data["portfolio"]["participants"], [])
                self.assertFalse(data["distribution"]["can_view_participants"])
                self.assertNotIn("RestrictedParticipant", json.dumps(data, default=str))
                response = self.page(user)
                self.assertNotContains(response, "RestrictedParticipant")
                self.assertNotContains(response, "GBP 750.00")
                self.assertNotContains(response, "60.0%")
                self.assertContains(response, "Aggregate fund allocation")

    def test_member_uses_own_value_profit_and_contributions(self):
        data = self.data(self.member)
        self.assertEqual(data["portfolio"]["value"], Decimal("500"))
        self.assertEqual(data["portfolio"]["total_profit"], Decimal("33.38"))
        self.assertEqual(data["portfolio"]["change_1y_value"], Decimal("100"))
        self.assertEqual(data["chart_data"]["contributions"][-3]["value"], Decimal("0"))
        self.assertEqual(data["nav_rows"][0]["value"], Decimal("500"))
        response = self.page(self.member)
        self.assertContains(response, "My Portfolio Value")
        self.assertContains(response, "Your published result")
        self.assertContains(response, "GBP 33.38")
        self.assertNotContains(response, "GBP 83.46")
        self.assertNotContains(response, "GBP 50.08")
        MemberPerformanceSummary.objects.filter(pk=self.summary.pk).update(member_visible=False)
        self.assertIsNone(self.data(self.member)["portfolio"]["total_profit"])
        response = self.page(self.member)
        self.assertContains(response, "Not published")
        self.assertNotContains(response, "GBP 83.46")
        self.assertNotContains(response, "GBP 50.08")

    def test_empty_contribution_cta_only_for_existing_creators(self):
        with patch("fund.dashboard.timezone.localdate", return_value=date(2030, 1, 5)):
            for user, allowed in [(self.admin, True), (self.treasurer, True), (self.auditor, False), (self.member, False)]:
                self.client.force_login(user)
                response = self.client.get(reverse("dashboard"))
                self.assertContains(response, "No contributions yet")
                if allowed:
                    self.assertContains(response, "Record contribution")
                    self.assertContains(response, "/ledger/new/?transaction_type=contribution")
                else:
                    self.assertNotContains(response, "Record contribution")

    def test_insights_only_own_schedule_and_published_statement(self):
        ContributionSchedule.objects.create(fund=self.fund, member=self.member.profile, due_month=date(2026, 10, 1),
            due_date=date(2026, 10, 28), currency=self.currency, amount_outstanding=Decimal("60.00"))
        MemberMonthlyStatement.objects.create(fund=self.fund, member=self.member.profile,
            monthly_valuation=self.latest, member_snapshot=self.latest.member_snapshots.get(member=self.member.profile),
            year=2026, month=9, statement_reference="DASH-STMT", status=MemberMonthlyStatement.Status.PUBLISHED)
        response = self.page(self.member)
        self.assertContains(response, "Contribution due")
        self.assertContains(response, "GBP 60.00 / 28 Oct 2026")
        self.assertContains(response, "Your latest statement")
        self.assertNotContains(self.page(self.other), "Your latest statement")
        self.assertNotContains(response, 'href="/monthly-close/')

    def test_read_queries_do_not_write_financial_or_other_records(self):
        with CaptureQueriesContext(connection) as queries:
            self.data()
            self.data(self.member)
        self.assertFalse(any(q["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")) for q in queries))

    def test_acknowledgements_and_governance_visibility_use_existing_records(self):
        document = GovernanceDocument.objects.create(title="Visible agreement", document_type="member_agreement",
            version="1", status="current", is_current=True, visibility="all_members", uploaded_by=self.admin)
        GovernanceDocument.objects.create(title="Private governance title", document_type="constitution",
            version="1", status="current", is_current=True, visibility="admins_only", uploaded_by=self.admin)
        DocumentAcknowledgement.objects.create(document=document, member=self.member.profile, status="overdue")
        DocumentAcknowledgement.objects.create(document=document, member=self.other.profile, status="acknowledged")
        response = self.page(self.member)
        self.assertContains(response, "1 pending")
        self.assertContains(response, "Visible agreement")
        self.assertNotContains(response, "Private governance title")
        self.assertEqual(self.data(self.other)["pending_acknowledgements"], 0)

    def test_data_is_scoped_to_the_selected_fund(self):
        other_fund = Fund.objects.create(name="Other fund", base_currency=self.currency)
        MonthlyValuation.objects.create(fund=other_fund, year=2026, month=9,
            period_start=date(2026, 9, 1), period_end=date(2026, 9, 30), closing_nav=Decimal("99999"), close_status="closed")
        period = PortfolioPerformancePeriod.objects.create(fund=other_fund, period_reference="OTHER-FUND",
            period_type="monthly", start_date=date(2026, 10, 1), end_date=date(2026, 10, 4),
            total_return_amount=Decimal("99999"))
        MemberPerformanceSummary.objects.create(performance_period=period, member=self.member.profile,
            member_visible=True, estimated_member_gain_loss=Decimal("88888"))
        period.status = PortfolioPerformancePeriod.Status.PUBLISHED
        period.save()
        self.assertEqual(self.data()["portfolio"]["total_profit"], Decimal("83.46"))
        self.assertEqual(self.data(self.member)["portfolio"]["total_profit"], Decimal("33.38"))
        self.assertEqual(self.data()["portfolio"]["change_1y_value"], Decimal("250"))
        self.assertNotIn("99999", json.dumps(self.data()["chart_data"], default=str))

    def test_data_failure_single_safe_notice(self):
        with patch("fund.dashboard.calculate_current_nav", side_effect=RuntimeError("private-database-secret")):
            response = self.page()
        self.assertContains(response, "Data temporarily unavailable", count=1)
        self.assertNotContains(response, "private-database-secret")
        self.assertNotContains(response, "dv-chart-data")

    def test_profit_card_states_and_currency_formatting(self):
        for state, amount, display, tone, label, icon in PROFIT_VISUAL_STATES:
            self.set_profit_visual_fixture(amount)
            for theme in ["light", "dark"]:
                with self.subTest(state=state, theme=theme):
                    UserPreference.objects.update_or_create(user=self.admin, defaults={"theme": theme})
                    response = self.page()
                    portfolio = response.context["portfolio"]
                    self.assertEqual(portfolio["total_profit"], amount)
                    self.assertEqual(portfolio["profit_display"], display)
                    self.assertEqual(portfolio["profit_tone"], tone)
                    self.assertEqual(value_tone(amount), tone)
                    self.assertContains(response, f'data-theme="{theme}"')
                    card = self.profit_card(response)
                    for unexpected in ["NaN", "undefined", "<canvas", "<svg", "<script", "data-series"]:
                        self.assertNotIn(unexpected, card)
                    if amount is None:
                        self.assertInHTML('<p class="dv-empty-title">Not published</p>', card)
                        self.assertIn("No published performance result available.", card)
                        for unexpected in ["GBP", "dv-value", "dv-result-label", "dv-profit-symbol", "dv-positive", "dv-negative"]:
                            self.assertNotIn(unexpected, card)
                    else:
                        self.assertInHTML(f'<p class="dv-value dv-{tone}">{display}</p>', card)
                        self.assertInHTML(f'<p class="dv-result-label dv-{tone}">{label}</p>', card)
                        self.assertInHTML(f'<span class="dv-profit-symbol dv-{tone}" aria-hidden="true"><i data-feather="{icon}"></i></span>', card)
                        for other_tone in {"positive", "negative", "neutral"} - {tone}:
                            self.assertNotIn(f"dv-{other_tone}", card)
                        self.assertIn("Latest published period", card)
                        self.assertIn("01 Oct 2025 to 30 Sep 2026", card)
                        self.assertIn("Not a lifetime total.", card)
        self.assertEqual(formatted_money(self.currency, Decimal("1234.5")), "GBP 1,234.50")
        self.currency.code = "USD"
        self.currency.save()
        self.assertContains(self.page(), "USD 320.00")

    def test_new_template_headings_accessible_alternatives_and_no_m2_panels(self):
        response = self.page()
        self.assertTemplateUsed(response, "fund/dashboard_v2.html")
        for text in ["First Principal Fund Dashboard", "First Principal Fund operational portal.",
                     "My acknowledgements", "Roles", "Base currency", "Founder Admin", "Portfolio Value",
                     "Total Profits", "Portfolio Distribution", "Investment", "Insights", "Values by month", "All 12 months"]:
            self.assertContains(response, text)
        self.assertNotContains(response, "Milestone 2 Status")
        self.assertNotContains(response, "Milestone 2 Boundaries")
        self.assertContains(response, "Fund published result")
        self.assertNotContains(response, "My Portfolio Value")

    def test_sparse_empty_and_stale_history_are_not_fabricated(self):
        self.assertContains(self.page(self.member), "One closed period available")
        with patch("fund.dashboard.timezone.localdate", return_value=date(2030, 1, 5)):
            self.client.force_login(self.member)
            response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "No closed valuation history")
        self.assertContains(response, "1Y movement unavailable")

    def test_authenticated_route_and_profile_requirement_unchanged(self):
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)
        user = get_user_model().objects.create_user(username="no-profile", email="no-profile@dashboard-test.local")
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 403)

    def test_optional_isolated_visual_preview(self):
        directory = os.environ.get("FPF_DASHBOARD_PREVIEW_DIR")
        if not directory:
            return
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        static_url = os.environ.get("FPF_DASHBOARD_PREVIEW_STATIC_URL", "/static/")
        with patch("django.contrib.staticfiles.storage.staticfiles_storage.url", side_effect=lambda name: static_url + name):
            for theme in ["light", "dark"]:
                UserPreference.objects.update_or_create(user=self.admin, defaults={"theme": theme})
                response = self.page()
                (root / f"dashboard-{theme}.html").write_bytes(response.content)
            (root / "dashboard-member.html").write_bytes(self.page(self.member).content)
            for state, amount, display, tone, label, icon in PROFIT_VISUAL_STATES:
                self.set_profit_visual_fixture(amount)
                for theme in ["light", "dark"]:
                    UserPreference.objects.update_or_create(user=self.admin, defaults={"theme": theme})
                    response = self.page()
                    self.profit_card(response)
                    (root / f"profits-{state}-{theme}.html").write_bytes(response.content)


@override_settings(FEATURE_MINIMAL_DASHBOARD_V2=False, SECURITY_DEVELOPMENT_2FA_BYPASS=True,
                   LOCAL_ACCESS_WINDOW_MODE=False)
class DashboardLegacyFlagTests(TestCase):
    def test_flag_off_keeps_legacy_dashboard_without_calling_new_service(self):
        user = get_user_model().objects.create_superuser(email="legacy@dashboard-test.local", username="legacy", password=None)
        self.client.force_login(user)
        with patch("fund.dashboard.minimal_dashboard_context") as new_context:
            response = self.client.get(reverse("dashboard"))
        self.assertTemplateUsed(response, "fund/dashboard.html")
        self.assertContains(response, "Milestone 2 Status")
        new_context.assert_not_called()
