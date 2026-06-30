import json
import os
import secrets
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from accounts.models import MemberProfile
from fund.management.commands.ensure_founder_admin import (
    NEW_ADMIN_EMAIL,
    OLD_DEMO_ADMIN_EMAIL,
    PASSWORD_ENV_VAR,
)
from fund.models import AuditLog


def _operator_supplied_password():
    return f"{secrets.token_urlsafe(32)}Aa1!"


class EnsureFounderAdminCommandTests(TestCase):
    def test_missing_password_env_fails_safely(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesMessage(CommandError, PASSWORD_ENV_VAR):
                call_command("ensure_founder_admin", verbosity=0)

        User = get_user_model()
        self.assertFalse(User.objects.filter(email=NEW_ADMIN_EMAIL).exists())

    def test_creates_real_founder_admin_disables_demo_admin_and_hashes_password(self):
        call_command("seed_demo", verbosity=0)
        password = _operator_supplied_password()
        output = StringIO()

        with patch.dict(os.environ, {PASSWORD_ENV_VAR: password}):
            call_command("ensure_founder_admin", stdout=output)

        User = get_user_model()
        new_admin = User.objects.get(email=NEW_ADMIN_EMAIL)
        self.assertEqual(new_admin.first_name, "Tendai")
        self.assertEqual(new_admin.last_name, "Zviuya")
        self.assertTrue(new_admin.is_active)
        self.assertTrue(new_admin.is_staff)
        self.assertTrue(new_admin.is_superuser)
        self.assertTrue(new_admin.check_password(password))
        self.assertNotEqual(new_admin.password, password)

        profile = MemberProfile.objects.select_related("role").get(user=new_admin)
        self.assertEqual(profile.role.name, "Founder Admin")
        self.assertEqual(profile.status, MemberProfile.Status.ACTIVE)

        old_admin = User.objects.get(email=OLD_DEMO_ADMIN_EMAIL)
        self.assertFalse(old_admin.is_active)
        self.assertFalse(old_admin.is_staff)
        self.assertFalse(old_admin.is_superuser)

        command_output = output.getvalue()
        self.assertIn(NEW_ADMIN_EMAIL, command_output)
        self.assertIn(OLD_DEMO_ADMIN_EMAIL, command_output)
        self.assertNotIn(password, command_output)

        audit_payload = json.dumps(
            list(AuditLog.objects.values("action", "before_state", "after_state", "reason")),
            default=str,
        )
        self.assertIn("founder admin account ensured", audit_payload)
        self.assertIn("demo founder admin disabled", audit_payload)
        self.assertIn("password_updated_from_env", audit_payload)
        self.assertNotIn(password, audit_payload)

    def test_command_is_safe_to_run_multiple_times(self):
        call_command("seed_demo", verbosity=0)
        first_password = _operator_supplied_password()
        second_password = _operator_supplied_password()

        with patch.dict(os.environ, {PASSWORD_ENV_VAR: first_password}):
            call_command("ensure_founder_admin", stdout=StringIO())

        User = get_user_model()
        new_admin = User.objects.get(email=NEW_ADMIN_EMAIL)
        user_id = new_admin.id
        profile_id = new_admin.profile.id

        with patch.dict(os.environ, {PASSWORD_ENV_VAR: second_password}):
            call_command("ensure_founder_admin", stdout=StringIO())

        new_admin.refresh_from_db()
        self.assertEqual(new_admin.id, user_id)
        self.assertEqual(new_admin.profile.id, profile_id)
        self.assertTrue(new_admin.check_password(second_password))
        self.assertEqual(User.objects.filter(email=NEW_ADMIN_EMAIL).count(), 1)
        self.assertEqual(MemberProfile.objects.filter(user=new_admin).count(), 1)

        old_admin = User.objects.get(email=OLD_DEMO_ADMIN_EMAIL)
        self.assertFalse(old_admin.is_active)
        self.assertFalse(old_admin.is_staff)
        self.assertFalse(old_admin.is_superuser)
