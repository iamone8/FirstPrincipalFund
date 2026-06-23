from django.core.exceptions import ValidationError
from django.db import DatabaseError, OperationalError, ProgrammingError
from django.utils.translation import gettext as _


class SecurityPolicyPasswordValidator:
    """Enforce the editable Milestone 10 password policy where available."""

    def _policy_values(self):
        try:
            from .security import get_security_policy

            policy = get_security_policy()
            return policy.password_min_length, policy.require_password_complexity
        except (DatabaseError, OperationalError, ProgrammingError):
            return 12, True

    def validate(self, password, user=None):
        min_length, require_complexity = self._policy_values()
        errors = []
        if len(password or "") < min_length:
            errors.append(_("This password must contain at least %(min_length)d characters.") % {"min_length": min_length})
        if require_complexity:
            checks = [
                any(char.islower() for char in password or ""),
                any(char.isupper() for char in password or ""),
                any(char.isdigit() for char in password or ""),
                any(not char.isalnum() for char in password or ""),
            ]
            if not all(checks):
                errors.append(_("This password must include uppercase, lowercase, numeric, and symbol characters."))
        if errors:
            raise ValidationError(errors, code="password_policy")

    def get_help_text(self):
        min_length, require_complexity = self._policy_values()
        help_text = _("Your password must contain at least %(min_length)d characters.") % {"min_length": min_length}
        if require_complexity:
            help_text += " " + _("It must include uppercase, lowercase, numeric, and symbol characters.")
        return help_text
