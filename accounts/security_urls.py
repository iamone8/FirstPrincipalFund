from django.urls import path

from . import views


urlpatterns = [
    path("", views.security_dashboard, name="security_dashboard"),
    path("2fa/", views.security_2fa, name="security_2fa"),
    path("2fa/setup/", views.security_2fa_setup, name="security_2fa_setup"),
    path("2fa/confirm/", views.security_2fa_confirm, name="security_2fa_confirm"),
    path("2fa/disable/", views.security_2fa_disable, name="security_2fa_disable"),
    path("2fa/login/", views.two_factor_login, name="security_2fa_login"),
    path("policy/", views.security_policy, name="security_policy"),
    path("login-attempts/", views.login_attempts, name="security_login_attempts"),
    path("status/", views.security_status, name="security_status"),
    path("users-without-2fa/", views.users_without_2fa, name="users_without_2fa"),
    path("reset-2fa/<int:user_id>/", views.reset_2fa, name="reset_2fa"),
]
