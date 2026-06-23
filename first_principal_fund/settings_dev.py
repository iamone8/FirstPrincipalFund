"""Development settings for First Principal Fund."""

from .settings import *  # noqa: F401,F403

DEBUG = env_bool("DJANGO_DEBUG", True)  # noqa: F405
SECURITY_DEVELOPMENT_2FA_BYPASS = env_bool("SECURITY_DEVELOPMENT_2FA_BYPASS", DEBUG)  # noqa: F405
