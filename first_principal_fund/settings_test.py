"""Test settings for First Principal Fund."""

from .settings import *  # noqa: F401,F403

DEBUG = False
SECURITY_DEVELOPMENT_2FA_BYPASS = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
