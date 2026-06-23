from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.models import (
    ApplicationDecision,
    AuditLog,
    DocumentAcknowledgement,
    GovernanceDocument,
    MemberAccount,
    MemberInvitation,
    MembershipApplication,
    OnboardingChecklist,
)
from fund.services import (
    accept_member_invitation,
    acknowledge_document,
    approve_governance_document,
    approve_membership_application,
    cancel_member_invitation,
    convert_application_to_member,
    create_member_invitation,
    get_membership_policy,
    mark_onboarding_complete,
    refresh_onboarding_checklist,
    reject_membership_application,
    send_member_invitation_placeholder,
    submit_membership_application,
    upload_governance_document,
)


class Milestone9OnboardingTests(TestCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)
        self.User = get_user_model()
        self.admin = self.User.objects.get(email="founder.admin@firstprincipalfund.local")
        self.member_user = self.User.objects.get(email="founder.member1@firstprincipalfund.local")
        self.fund = self.admin.profile.member_accounts.first().fund
        self.policy = get_membership_policy(self.fund)
        self.secretary = self._create_profile_user("secretary.m9@firstprincipalfund.local", "Secretary", "FPF-M9-S")
        self.auditor = self._create_profile_user("auditor.m9@firstprincipalfund.local", "Auditor", "FPF-M9-A")

    def _create_profile_user(self, email, role_name, membership_number):
        role = Role.objects.get(name=role_name)
        user = self.User.objects.create_user(
            email=email,
            username=email.split("@")[0],
            password="Founders!2026",
            first_name=role_name,
            last_name="User",
        )
        MemberProfile.objects.create(
            user=user,
            membership_number=membership_number,
            role=role,
            status=MemberProfile.Status.ACTIVE,
            date_joined_fund=date.today(),
        )
        return user

    def payload(self, full_name="Applicant Nine", password="Founders!2026", source_of_funds="Salary and savings."):
        return {
            "full_name": full_name,
            "phone": "+44 7700 900900",
            "address": "9 Milestone Way",
            "employer": "Demo Employer",
            "occupation_or_designation": "Analyst",
            "professional_background": "Ten years of professional experience.",
            "source_of_funds": source_of_funds,
            "reason_for_joining": "Long-term savings discipline.",
            "next_of_kin_name": "Kin Nine",
            "next_of_kin_relationship": "Sibling",
            "next_of_kin_contact": "+44 7700 900901",
            "nominated_beneficiary_name": "Beneficiary Nine",
            "nominated_beneficiary_relationship": "Sibling",
            "nominated_beneficiary_contact": "+44 7700 900902",
            "requested_shares": Decimal("1.000000"),
            "intended_monthly_contribution": Decimal("100.00"),
            "password": password,
        }

    def invitation(self, email="applicant.m9@firstprincipalfund.local", full_name="Applicant Nine", **kwargs):
        invitation = create_member_invitation(
            email=email,
            full_name=full_name,
            invited_by=kwargs.pop("invited_by", self.admin),
            fund=self.fund,
            intended_role=kwargs.pop("intended_role", "Founder Member"),
            **kwargs,
        )
        return invitation

    def sent_invitation(self, email="applicant.m9@firstprincipalfund.local", full_name="Applicant Nine", **kwargs):
        invitation = self.invitation(email=email, full_name=full_name, **kwargs)
        if invitation.status == MemberInvitation.Status.DRAFT:
            invitation = send_member_invitation_placeholder(invitation, self.admin)
        return invitation

    def application(self, email="applicant.m9@firstprincipalfund.local", full_name="Applicant Nine", source_of_funds="Salary and savings."):
        invitation = self.sent_invitation(email=email, full_name=full_name)
        return accept_member_invitation(invitation.invitation_token, self.payload(full_name=full_name, source_of_funds=source_of_funds))

    def current_document(self, document_type, title):
        document = upload_governance_document(
            title=title,
            document_type=document_type,
            version="1.0",
            file=ContentFile(f"{title} v1".encode("utf-8"), name=f"{document_type}.txt"),
            uploaded_by=self.admin,
            visibility=GovernanceDocument.Visibility.ALL_MEMBERS,
            requires_acknowledgement=True,
            acknowledgement_due_days=7,
        )
        return approve_governance_document(document, self.admin, reason=f"Approve {title}")

    def test_founder_admin_can_create_invitation(self):
        invitation = self.invitation()

        self.assertEqual(invitation.status, MemberInvitation.Status.DRAFT)
        self.assertTrue(invitation.invitation_token)
        self.assertEqual(invitation.invited_by, self.admin)

    def test_secretary_can_create_draft_invitation_if_policy_allows(self):
        invitation = self.invitation(email="secretary.invite@firstprincipalfund.local", invited_by=self.secretary)

        self.assertEqual(invitation.status, MemberInvitation.Status.DRAFT)
        self.assertEqual(invitation.invited_by, self.secretary)

    def test_member_cannot_create_invitation(self):
        with self.assertRaises(PermissionDenied):
            self.invitation(email="member.denied@firstprincipalfund.local", invited_by=self.member_user)

    def test_invitation_token_is_unique(self):
        first = self.invitation(email="unique1@firstprincipalfund.local")
        second = self.invitation(email="unique2@firstprincipalfund.local")

        self.assertNotEqual(first.invitation_token, second.invitation_token)

    def test_expired_invitation_cannot_be_accepted(self):
        invitation = self.invitation(
            email="expired.accept@firstprincipalfund.local",
            status=MemberInvitation.Status.SENT,
            expires_at=timezone.now() - timedelta(days=1),
        )

        with self.assertRaises(ValidationError):
            accept_member_invitation(invitation.invitation_token, self.payload())

        invitation.refresh_from_db()
        self.assertEqual(invitation.status, MemberInvitation.Status.EXPIRED)

    def test_cancelled_invitation_cannot_be_accepted(self):
        invitation = cancel_member_invitation(self.invitation(email="cancelled.accept@firstprincipalfund.local"), self.admin, "Duplicate invite.")

        with self.assertRaises(ValidationError):
            accept_member_invitation(invitation.invitation_token, self.payload())

    def test_valid_invitation_creates_application(self):
        invitation = self.sent_invitation(email="valid.application@firstprincipalfund.local")
        application = accept_member_invitation(invitation.invitation_token, self.payload())

        invitation.refresh_from_db()
        self.assertEqual(invitation.status, MemberInvitation.Status.ACCEPTED)
        self.assertEqual(application.status, MembershipApplication.Status.DRAFT)
        self.assertEqual(application.applicant_user.email, invitation.email)

    def test_valid_invitation_link_renders_for_anonymous_applicant(self):
        invitation = self.sent_invitation(email="join.render@firstprincipalfund.local")

        response = self.client.get(reverse("join_invitation", args=[invitation.invitation_token]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, invitation.email)

    def test_application_requires_source_of_funds_before_approval(self):
        application = self.application(email="missing.sof@firstprincipalfund.local", source_of_funds="")
        submit_membership_application(application, application.applicant_user)

        with self.assertRaises(ValidationError):
            approve_membership_application(application, self.admin, "Approve")

    def test_application_submission_creates_decision_record(self):
        application = self.application(email="submitted.decision@firstprincipalfund.local")
        submit_membership_application(application, application.applicant_user)

        self.assertEqual(application.decisions.filter(decision_type=ApplicationDecision.DecisionType.SUBMITTED).count(), 1)

    def test_founder_admin_can_approve_application(self):
        application = self.application(email="approve.app@firstprincipalfund.local")
        submit_membership_application(application, application.applicant_user)
        approve_membership_application(application, self.admin, "Admission approved.")
        application.refresh_from_db()

        self.assertEqual(application.status, MembershipApplication.Status.APPROVED)
        self.assertEqual(application.approved_by, self.admin)

    def test_rejection_requires_reason(self):
        application = self.application(email="reject.reason@firstprincipalfund.local")
        submit_membership_application(application, application.applicant_user)

        with self.assertRaises(ValidationError):
            reject_membership_application(application, self.admin, "")

    def test_secretary_cannot_final_approve_by_default(self):
        application = self.application(email="secretary.approve@firstprincipalfund.local")
        submit_membership_application(application, application.applicant_user)

        with self.assertRaises(PermissionDenied):
            approve_membership_application(application, self.secretary, "Secretary approval")

    def test_auditor_is_read_only(self):
        self.client.login(email=self.auditor.email, password="Founders!2026")
        list_response = self.client.get(reverse("member_invitation_list"))
        create_response = self.client.post(reverse("member_invitation_create"), {"email": "auditor.denied@x.test", "full_name": "Auditor Denied", "intended_role": "Founder Member"})

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(create_response.status_code, 403)

    def test_approved_application_can_convert_to_member(self):
        application = self.application(email="convert.member@firstprincipalfund.local", full_name="Convert Member")
        submit_membership_application(application, application.applicant_user)
        approve_membership_application(application, self.admin, "Approved.")

        member = convert_application_to_member(application, self.admin)
        application.refresh_from_db()

        self.assertEqual(application.status, MembershipApplication.Status.CONVERTED_TO_MEMBER)
        self.assertEqual(application.converted_member, member)
        self.assertTrue(MemberAccount.objects.filter(member=member, fund=self.fund).exists())

    def test_required_document_acknowledgements_are_assigned(self):
        self.current_document(GovernanceDocument.DocumentType.MEMBER_AGREEMENT, "Member Agreement M9")
        application = self.application(email="ack.assigned@firstprincipalfund.local")
        submit_membership_application(application, application.applicant_user)
        approve_membership_application(application, self.admin, "Approved.")
        member = convert_application_to_member(application, self.admin)

        self.assertTrue(DocumentAcknowledgement.objects.filter(member=member, document__document_type=GovernanceDocument.DocumentType.MEMBER_AGREEMENT).exists())

    def test_onboarding_checklist_is_created(self):
        application = self.application(email="checklist.created@firstprincipalfund.local")
        submit_membership_application(application, application.applicant_user)
        approve_membership_application(application, self.admin, "Approved.")
        member = convert_application_to_member(application, self.admin)

        self.assertTrue(OnboardingChecklist.objects.filter(member=member, fund=self.fund).exists())

    def test_onboarding_checklist_completes_only_when_checks_pass(self):
        self.current_document(GovernanceDocument.DocumentType.MEMBER_AGREEMENT, "Completion Agreement M9")
        application = self.application(email="checklist.complete@firstprincipalfund.local")
        submit_membership_application(application, application.applicant_user)
        approve_membership_application(application, self.admin, "Approved.")
        member = convert_application_to_member(application, self.admin)
        checklist = OnboardingChecklist.objects.get(member=member, fund=self.fund)

        with self.assertRaises(ValidationError):
            mark_onboarding_complete(checklist, self.secretary)

        for acknowledgement in DocumentAcknowledgement.objects.filter(member=member):
            acknowledge_document(acknowledgement, member.user, "I acknowledge this onboarding document.")
        checklist.initial_contribution_schedule_created = True
        checklist.save(update_fields=["initial_contribution_schedule_created", "updated_at"])
        refresh_onboarding_checklist(checklist, actor=self.admin)
        checklist = mark_onboarding_complete(checklist, self.admin)
        member.refresh_from_db()

        self.assertEqual(checklist.onboarding_status, OnboardingChecklist.Status.COMPLETE)
        self.assertEqual(member.status, MemberProfile.Status.ACTIVE)

    def test_member_can_view_own_application_only(self):
        own_application = self.application(email="own.app@firstprincipalfund.local", full_name="Own Applicant")
        other_application = self.application(email="other.app@firstprincipalfund.local", full_name="Other Applicant")
        self.client.login(email=own_application.applicant_user.email, password="Founders!2026")

        self.assertEqual(self.client.get(reverse("application_detail", args=[own_application.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("application_detail", args=[other_application.pk])).status_code, 403)

    def test_invitation_expiry_command_marks_old_sent_invitations_expired(self):
        invitation = self.invitation(
            email="command.expire@firstprincipalfund.local",
            status=MemberInvitation.Status.SENT,
            expires_at=timezone.now() - timedelta(days=1),
        )
        call_command("expire_member_invitations", as_of=timezone.localdate().isoformat(), verbosity=0)
        invitation.refresh_from_db()

        self.assertEqual(invitation.status, MemberInvitation.Status.EXPIRED)

    def test_audit_logs_are_created_for_onboarding_lifecycle(self):
        application = self.application(email="audit.m9@firstprincipalfund.local")
        submit_membership_application(application, application.applicant_user)
        approve_membership_application(application, self.admin, "Audit approval.")
        convert_application_to_member(application, self.admin)

        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertIn("invitation created", actions)
        self.assertIn("invitation accepted", actions)
        self.assertIn("application submitted", actions)
        self.assertIn("application approved", actions)
        self.assertIn("application converted to member", actions)
