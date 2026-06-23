from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .models import SecurityPolicySetting, UserPreference


class EmailAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(
        label="Email address",
        widget=forms.EmailInput(
            attrs={
                "autofocus": True,
                "class": "form-control",
                "placeholder": "founder@example.com",
                "autocomplete": "email",
            }
        ),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Password",
                "autocomplete": "current-password",
            }
        ),
    )


class OTPForm(forms.Form):
    code = forms.CharField(
        label="Authentication code",
        min_length=6,
        max_length=8,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "autocomplete": "one-time-code",
                "inputmode": "numeric",
                "placeholder": "123456",
            }
        ),
    )


class TwoFactorDisableForm(forms.Form):
    code = forms.CharField(
        label="Current authentication code",
        min_length=6,
        max_length=8,
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "one-time-code", "inputmode": "numeric"}),
    )


class TwoFactorResetForm(forms.Form):
    reason = forms.CharField(
        min_length=5,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}),
    )


class SecurityPolicySettingForm(forms.ModelForm):
    class Meta:
        model = SecurityPolicySetting
        fields = [
            "require_2fa_for_privileged_roles",
            "allow_member_optional_2fa",
            "allow_2fa_reset_by_founder_admin",
            "session_timeout_minutes",
            "max_failed_login_attempts",
            "login_lockout_minutes",
            "password_min_length",
            "require_password_complexity",
            "secure_media_downloads",
            "production_security_warnings_enabled",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class UserPreferenceForm(forms.ModelForm):
    class Meta:
        model = UserPreference
        fields = ["theme", "compact_density"]
        widgets = {
            "theme": forms.RadioSelect,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["theme"].widget.attrs["class"] = "fpf-theme-options"
        self.fields["compact_density"].widget.attrs["class"] = "form-check-input"
