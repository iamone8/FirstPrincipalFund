from decimal import Decimal
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.models import MemberInvitation, MembershipApplication, OnboardingChecklist
from fund.services import (
    accept_member_invitation,
    approve_membership_application,
    cancel_member_invitation,
    convert_application_to_member,
    create_member_invitation,
    expire_old_invitations,
    get_membership_policy,
    send_member_invitation_placeholder,
    submit_membership_application,
    update_membership_policy,
)
from fund.models import Fund


def applicant_payload(full_name, password="Founders!2026"):
    return {
        "full_name": full_name,
        "phone": "+44 7700 900000",
        "address": "Demo onboarding address",
        "employer": "First Principal Demo",
        "occupation_or_designation": "Analyst",
        "professional_background": "Demo professional background for controlled onboarding.",
        "source_of_funds": "Monthly salary and personal savings.",
        "reason_for_joining": "Wants to participate in the founder-led savings club.",
        "next_of_kin_name": "Demo Next Of Kin",
        "next_of_kin_relationship": "Sibling",
        "next_of_kin_contact": "+44 7700 900001",
        "nominated_beneficiary_name": "Demo Beneficiary",
        "nominated_beneficiary_relationship": "Sibling",
        "nominated_beneficiary_contact": "+44 7700 900002",
        "requested_shares": Decimal("1.000000"),
        "intended_monthly_contribution": Decimal("100.00"),
        "password": password,
    }


class Command(BaseCommand):
    help = "Seed Milestone 9 demo invitations, applications, and onboarding checklists."

    def handle(self, *args, **options):
        call_command("seed_milestone8_demo", verbosity=0)
        User = get_user_model()
        actor = User.objects.get(email="founder.admin@firstprincipalfund.local")
        fund = Fund.objects.get(name="First Principal Fund")
        policy = get_membership_policy(fund)
        if not policy.onboarding_terms_text:
            update_membership_policy(
                policy,
                actor,
                onboarding_terms_text="Applicants must provide accurate background, source-of-funds details, and acknowledge current governance documents before full participation.",
            )

        sent = MemberInvitation.objects.filter(email="m9.sent@firstprincipalfund.local").first()
        if sent is None:
            sent = create_member_invitation(
                email="m9.sent@firstprincipalfund.local",
                full_name="Milestone Nine Sent",
                invited_by=actor,
                fund=fund,
                intended_role="Founder Member",
                message="Demo sent invitation.",
            )
        if sent.status == MemberInvitation.Status.DRAFT:
            send_member_invitation_placeholder(sent, actor)

        expired = MemberInvitation.objects.filter(email="m9.expired@firstprincipalfund.local").first()
        if expired is None:
            expired = create_member_invitation(
                email="m9.expired@firstprincipalfund.local",
                full_name="Milestone Nine Expired",
                invited_by=actor,
                fund=fund,
                expires_at=timezone.now() - timedelta(days=1),
                intended_role="Read-Only Member",
            )
            expired.status = MemberInvitation.Status.SENT
            expired.sent_at = timezone.now() - timedelta(days=15)
            expired.save(update_fields=["status", "sent_at", "updated_at"])
        if expired.status != MemberInvitation.Status.EXPIRED:
            expire_old_invitations(timezone.localdate())

        cancelled = MemberInvitation.objects.filter(email="m9.cancelled@firstprincipalfund.local").first()
        if cancelled is None:
            cancelled = create_member_invitation(
                email="m9.cancelled@firstprincipalfund.local",
                full_name="Milestone Nine Cancelled",
                invited_by=actor,
                fund=fund,
                intended_role="Founder Member",
            )
            send_member_invitation_placeholder(cancelled, actor)
        if cancelled.status != MemberInvitation.Status.CANCELLED:
            cancel_member_invitation(cancelled, actor, "Milestone 9 cancelled demo invitation.")

        submitted = self.ensure_application(
            actor,
            fund,
            email="m9.submitted@firstprincipalfund.local",
            full_name="Milestone Nine Submitted",
            target="submitted",
        )
        approved = self.ensure_application(
            actor,
            fund,
            email="m9.approved@firstprincipalfund.local",
            full_name="Milestone Nine Approved",
            target="approved",
        )
        converted = self.ensure_application(
            actor,
            fund,
            email="m9.converted@firstprincipalfund.local",
            full_name="Milestone Nine Converted",
            target="converted",
        )
        checklist_count = OnboardingChecklist.objects.filter(fund=fund).count()
        self.stdout.write(
            self.style.SUCCESS(
                "Seeded Milestone 9 demo data: "
                f"sent invitation #{sent.pk}, expired invitation #{expired.pk}, cancelled invitation #{cancelled.pk}, "
                f"submitted application #{submitted.pk}, approved application #{approved.pk}, converted application #{converted.pk}, "
                f"{checklist_count} onboarding checklist(s)."
            )
        )

    def ensure_application(self, actor, fund, *, email, full_name, target):
        invitation = MemberInvitation.objects.filter(email=email).first()
        if invitation is None:
            invitation = create_member_invitation(
                email=email,
                full_name=full_name,
                invited_by=actor,
                fund=fund,
                intended_role="Founder Member",
                message=f"Milestone 9 {target} application invitation.",
            )
            send_member_invitation_placeholder(invitation, actor)
        application = getattr(invitation, "application", None)
        if application is None:
            if invitation.status == MemberInvitation.Status.DRAFT:
                send_member_invitation_placeholder(invitation, actor)
            application = accept_member_invitation(invitation.invitation_token, applicant_payload(full_name))
        if target in {"submitted", "approved", "converted"} and application.status in {
            MembershipApplication.Status.DRAFT,
            MembershipApplication.Status.INFO_REQUESTED,
        }:
            application = submit_membership_application(application, application.applicant_user)
        if target in {"approved", "converted"} and application.status in {
            MembershipApplication.Status.SUBMITTED,
            MembershipApplication.Status.UNDER_REVIEW,
            MembershipApplication.Status.INFO_REQUESTED,
        }:
            application = approve_membership_application(application, actor, "Milestone 9 demo approval.")
        if target == "converted" and application.status == MembershipApplication.Status.APPROVED:
            convert_application_to_member(application, actor)
        application.refresh_from_db()
        return application
