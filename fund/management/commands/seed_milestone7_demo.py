from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand

from accounts.models import MemberProfile
from fund.models import Fund, WithdrawalRequest
from fund.services import (
    approve_withdrawal_request,
    cancel_withdrawal_request,
    create_withdrawal_request,
    mark_withdrawal_payout_pending,
    mark_withdrawal_under_review,
    reject_withdrawal_request,
    submit_withdrawal_request,
)


class Command(BaseCommand):
    help = "Seed Milestone 7 demo withdrawal requests and decision history."

    def handle(self, *args, **options):
        call_command("seed_milestone6_demo", verbosity=0)
        fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        User = get_user_model()
        admin = User.objects.get(email="founder.admin@firstprincipalfund.local")
        member_one = MemberProfile.objects.select_related("user").get(membership_number="FPF-002")
        member_two = MemberProfile.objects.select_related("user").get(membership_number="FPF-003")

        if WithdrawalRequest.objects.filter(fund=fund).exists():
            count = WithdrawalRequest.objects.filter(fund=fund).count()
            self.stdout.write(self.style.SUCCESS(f"Milestone 7 withdrawal demo already has {count} request(s)."))
            return

        submitted = create_withdrawal_request(
            member_one,
            fund,
            WithdrawalRequest.RequestType.FULL_EXIT,
            "Demo full exit request for member review.",
            actor=member_one.user,
        )
        submit_withdrawal_request(submitted, member_one.user)

        under_review = create_withdrawal_request(
            member_two,
            fund,
            WithdrawalRequest.RequestType.PARTIAL_WITHDRAWAL,
            "Demo partial withdrawal request awaiting review.",
            requested_amount=Decimal("40.00"),
            actor=member_two.user,
        )
        submit_withdrawal_request(under_review, member_two.user)
        mark_withdrawal_under_review(
            under_review,
            admin,
            liquidity_status=WithdrawalRequest.LiquidityStatus.DELAYED_POSSIBLE,
            notes="Demo review: liquidity timing requires confirmation.",
        )

        payout_pending = create_withdrawal_request(
            member_one,
            fund,
            WithdrawalRequest.RequestType.EMERGENCY_WITHDRAWAL,
            "Demo emergency request approved but not paid.",
            actor=member_one.user,
        )
        submit_withdrawal_request(payout_pending, member_one.user)
        mark_withdrawal_under_review(payout_pending, admin, liquidity_status=WithdrawalRequest.LiquidityStatus.SUFFICIENT)
        approve_withdrawal_request(payout_pending, admin, "Demo approval for payout-pending placeholder.")
        mark_withdrawal_payout_pending(payout_pending, admin, "Demo payout pending marker only; no payment execution.")

        rejected = create_withdrawal_request(
            member_two,
            fund,
            WithdrawalRequest.RequestType.TEST_SCENARIO,
            "Demo test scenario that will be rejected.",
            actor=member_two.user,
        )
        submit_withdrawal_request(rejected, member_two.user)
        mark_withdrawal_under_review(rejected, admin)
        reject_withdrawal_request(rejected, admin, "Demo rejection for scenario coverage.")

        cancelled = create_withdrawal_request(
            member_one,
            fund,
            WithdrawalRequest.RequestType.PARTIAL_WITHDRAWAL,
            "Demo member cancellation.",
            requested_percentage=Decimal("10.0000"),
            actor=member_one.user,
        )
        cancel_withdrawal_request(cancelled, member_one.user, "Demo member cancelled before submission.")

        self.stdout.write(self.style.SUCCESS("Seeded Milestone 7 demo withdrawal requests and decisions."))
