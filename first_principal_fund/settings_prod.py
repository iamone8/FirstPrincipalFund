"""Fail-fast production settings for First Principal Fund.

This module prepares the app for later staging/VPS deployment. It does not
deploy anything and must be paired with real environment variables.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F401,F403


REQUIRED_PRODUCTION_ENV_VARS = [
    "SECRET_KEY",
    "DATABASE_URL",
    "ALLOWED_HOSTS",
    "CSRF_TRUSTED_ORIGINS",
    "EMAIL_HOST",
    "EMAIL_PORT",
    "EMAIL_HOST_USER",
    "EMAIL_HOST_PASSWORD",
    "DEFAULT_FROM_EMAIL",
    "SERVER_EMAIL",
    "ADMIN_EMAILS",
    "PROTECTED_MEDIA_ROOT",
    "BACKUP_ROOT",
    "STATIC_ROOT",
    "MEDIA_ROOT",
]


def _required(name):
    value = os.getenv(name)
    if value is None or value == "":
        raise ImproperlyConfigured(f"Missing required production environment variable: {name}")
    return value


missing = [name for name in REQUIRED_PRODUCTION_ENV_VARS if not os.getenv(name)]
if missing:
    raise ImproperlyConfigured("Missing required production environment variables: " + ", ".join(sorted(missing)))

DEBUG = False
SECRET_KEY = _required("SECRET_KEY")
if len(SECRET_KEY) < 50 or SECRET_KEY in {"dev-only-change-me", "change-me", "changeme"}:
    raise ImproperlyConfigured("SECRET_KEY is too weak for production.")

DATABASE_URL = _required("DATABASE_URL")
DATABASES = {"default": database_from_url(DATABASE_URL)}  # noqa: F405
if DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured("Production DATABASE_URL must use PostgreSQL.")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS")  # noqa: F405
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")  # noqa: F405
if "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("ALLOWED_HOSTS must not contain '*' in production.")

STATIC_ROOT = Path(_required("STATIC_ROOT"))
MEDIA_ROOT = Path(_required("MEDIA_ROOT"))
PROTECTED_MEDIA_ROOT = Path(_required("PROTECTED_MEDIA_ROOT"))
BACKUP_ROOT = Path(_required("BACKUP_ROOT"))

EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
if "console" in EMAIL_BACKEND.lower() or "locmem" in EMAIL_BACKEND.lower():
    raise ImproperlyConfigured("Production EMAIL_BACKEND must be SMTP or another real delivery backend.")
EMAIL_HOST = _required("EMAIL_HOST")
EMAIL_PORT = int(_required("EMAIL_PORT"))
EMAIL_HOST_USER = _required("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = _required("EMAIL_HOST_PASSWORD")
DEFAULT_FROM_EMAIL = _required("DEFAULT_FROM_EMAIL")
SERVER_EMAIL = _required("SERVER_EMAIL")
ADMIN_EMAILS = env_list("ADMIN_EMAILS")  # noqa: F405
ADMINS = [(email.split("@", 1)[0], email) for email in ADMIN_EMAILS]

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = env_bool("DJANGO_CSRF_COOKIE_HTTPONLY", False)  # noqa: F405
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", env_bool("DJANGO_SECURE_SSL_REDIRECT", True))  # noqa: F405
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", os.getenv("DJANGO_SECURE_HSTS_SECONDS", "31536000")))
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", True)  # noqa: F405
SECURE_HSTS_PRELOAD = env_bool("SECURE_HSTS_PRELOAD", False)  # noqa: F405
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = os.getenv("DJANGO_SECURE_REFERRER_POLICY", "same-origin")
SECURE_CROSS_ORIGIN_OPENER_POLICY = os.getenv("DJANGO_SECURE_CROSS_ORIGIN_OPENER_POLICY", "same-origin")

SECURITY_DEVELOPMENT_2FA_BYPASS = False
if "whitenoise.middleware.WhiteNoiseMiddleware" not in MIDDLEWARE:
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
