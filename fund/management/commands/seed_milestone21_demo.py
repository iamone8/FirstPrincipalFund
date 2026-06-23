from datetime import date

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.management.commands._operations import get_actor
from fund.models import ExportPack, ExportPolicySetting, Fund, MemberAccount, ReportingPeriod
from fund.reporting import (
    create_all_member_annual_summaries,
    create_export_pack,
    create_reporting_period,
    create_year_end_checklist,
    finalise_reporting_period,
    generate_export_pack,
    get_export_policy,
    prepare_reporting_period,
    publish_member_annual_summary,
    refresh_year_end_checklist,
    review_reporting_period,
)


class Command(BaseCommand):
    help = "Seed Milestone 21 tax-supporting export pack demo data."

    def handle(self, *args, **options):
        call_command("seed_milestone20_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        actor = get_actor()
        fund = Fund.objects.select_related("base_currency").filter(name="First Principal Fund").first()
        if actor is None or fund is None:
            self.stdout.write(self.style.WARNING("Fund or Founder Admin demo user missing; run seed_demo first."))
            return

        policy = get_export_policy(fund)
        policy.allow_member_tax_summary = True
        policy.allow_member_export_download = True
        policy.allow_treasurer_finance_export_download = True
        policy.allow_auditor_export_download = True
        policy.include_sensitive_evidence_by_default = False
        policy.include_audit_logs_in_auditor_pack = True
        policy.include_security_logs_in_auditor_pack = True
        policy.updated_by = actor
        policy.save()

        year = timezone.localdate().year
        start_date = date(year, 1, 1)
        end_date = date(year, 12, 31)
        period = ReportingPeriod.objects.filter(fund=fund, title="Milestone 21 Demo Reporting Period").first()
        if period is None:
            period = create_reporting_period(
                fund,
                actor,
                title="Milestone 21 Demo Reporting Period",
                start_date=start_date,
                end_date=end_date,
                period_type=ReportingPeriod.PeriodType.ANNUAL,
                reporting_basis=ReportingPeriod.ReportingBasis.CASH,
                notes="Milestone 21 demo reporting period.",
                disclaimer_text=policy.export_disclaimer_text,
            )
        if period.status == ReportingPeriod.Status.DRAFT:
            prepare_reporting_period(period, actor, notes="Milestone 21 demo prepare.")
            period.refresh_from_db()
        if period.status == ReportingPeriod.Status.PREPARED:
            review_reporting_period(period, actor, notes="Milestone 21 demo review.")
            period.refresh_from_db()
        if period.status == ReportingPeriod.Status.REVIEWED:
            finalise_reporting_period(period, actor, reason="Milestone 21 demo finalisation.")
            period.refresh_from_db()

        summaries = create_all_member_annual_summaries(period, actor=actor)
        for summary in summaries[:1]:
            if not summary.member_visible:
                publish_member_annual_summary(summary, actor, notes="Milestone 21 demo publication.")

        checklist = create_year_end_checklist(period, actor=actor)
        refresh_year_end_checklist(checklist, actor=actor)

        pack_specs = [
            (ExportPack.PackType.ACCOUNTANT_PACK, "Milestone 21 Accountant Pack", {}),
            (ExportPack.PackType.AUDITOR_PACK, "Milestone 21 Auditor Pack", {}),
        ]
        first_member = MemberAccount.objects.filter(fund=fund).select_related("member__user").first()
        if first_member:
            pack_specs.append((ExportPack.PackType.MEMBER_PACK, "Milestone 21 Member Pack", {"member_id": first_member.member_id}))

        for pack_type, title, filters in pack_specs:
            pack = ExportPack.objects.filter(reporting_period=period, pack_type=pack_type, title=title, filters=filters).first()
            if pack is None:
                pack = create_export_pack(period, actor, pack_type, title=title, filters=filters)
            if pack.status in {ExportPack.Status.DRAFT, ExportPack.Status.FAILED}:
                generate_export_pack(pack, actor=actor)

        self.stdout.write(self.style.SUCCESS(f"Seeded Milestone 21 reporting demo data for {period.period_reference}."))
