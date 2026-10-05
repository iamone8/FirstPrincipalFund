"""Settings for the First Principal Fund milestone 1 foundation."""
from pathlib import Path
import os
import sys
from urllib.parse import unquote, urlparse


BASE_DIR = Path(__file__).resolve().parent.parent


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    value = os.getenv(name, default)
    return [item.strip() for item in value.split(",") if item.strip()]


def database_from_url(database_url: str) -> dict:
    if database_url.startswith("sqlite:///"):
        sqlite_name = unquote(database_url.removeprefix("sqlite:///"))
        if sqlite_name in {"", ":memory:"}:
            name = sqlite_name or BASE_DIR / "db.sqlite3"
        elif sqlite_name.startswith("/") or (len(sqlite_name) > 2 and sqlite_name[1:3] == ":/"):
            name = sqlite_name
        else:
            name = BASE_DIR / sqlite_name
        return {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": name,
        }

    parsed = urlparse(database_url)
    scheme = parsed.scheme.lower()
    if scheme in {"postgres", "postgresql"}:
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(parsed.path.lstrip("/")),
            "USER": unquote(parsed.username or ""),
            "PASSWORD": unquote(parsed.password or ""),
            "HOST": parsed.hostname or "",
            "PORT": str(parsed.port or 5432),
            "CONN_MAX_AGE": int(os.getenv("POSTGRES_CONN_MAX_AGE", "60")),
        }

    raise ValueError(
        "Unsupported DATABASE_URL scheme. Use sqlite:///db.sqlite3 "
        "or postgresql://user:password@host:5432/database."
    )


load_env_file(BASE_DIR / ".env")

SECRET_KEY = os.getenv("SECRET_KEY", os.getenv("DJANGO_SECRET_KEY", "dev-only-change-me"))
DEBUG = env_bool("DJANGO_DEBUG", env_bool("DEBUG", True))
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost"))
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", ""))
ADMIN_EMAILS = env_list("ADMIN_EMAILS")
ADMINS = [(email.split("@", 1)[0], email) for email in ADMIN_EMAILS]
ADMIN_URL_PATH = os.getenv("ADMIN_URL_PATH", "admin/")
APP_VERSION = os.getenv("APP_VERSION", "local")
FEATURE_MINIMAL_DASHBOARD_V2 = env_bool("feature_minimal_dashboard_v2", False)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "fund",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "fund.middleware.ProductionSecurityHeadersMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "fund.middleware.FounderPilotAccessMiddleware",
    "accounts.middleware.SecuritySessionMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

if env_bool("DJANGO_USE_WHITENOISE", not DEBUG):
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")

ROOT_URLCONF = "first_principal_fund.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "fund.context_processors.current_fund",
            ],
        },
    },
]

WSGI_APPLICATION = "first_principal_fund.wsgi.application"

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///db.sqlite3")

if "test" in sys.argv and env_bool("USE_SQLITE_FOR_TESTS", True):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "test.sqlite3",
        }
    }
else:
    DATABASES = {"default": database_from_url(DATABASE_URL)}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "accounts.password_validation.SecurityPolicyPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-gb"
TIME_ZONE = os.getenv("DJANGO_TIME_ZONE", "Europe/London")
USE_I18N = True
USE_TZ = True

STATIC_URL = os.getenv("STATIC_URL", "static/")
STATIC_ROOT = Path(os.getenv("STATIC_ROOT", BASE_DIR / "staticfiles"))
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": os.getenv(
            "DJANGO_STATICFILES_STORAGE",
            "whitenoise.storage.CompressedStaticFilesStorage",
        )
    },
}

MEDIA_URL = os.getenv("MEDIA_URL", "media/")
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", BASE_DIR / "media"))
PROTECTED_MEDIA_ROOT = Path(os.getenv("PROTECTED_MEDIA_ROOT", MEDIA_ROOT / "protected"))

BACKUP_ROOT = Path(os.getenv("BACKUP_ROOT", BASE_DIR / "backups"))
EXPORT_ROOT = Path(os.getenv("EXPORT_ROOT", BASE_DIR / "exports"))
BACKUP_RETENTION_DAYS = int(os.getenv("BACKUP_RETENTION_DAYS", "30"))
BACKUP_ENCRYPTION_ENABLED = env_bool("BACKUP_ENCRYPTION_ENABLED", False)
BACKUP_ENCRYPTION_METHOD = os.getenv("BACKUP_ENCRYPTION_METHOD", "")
BACKUP_INCLUDE_MEDIA = env_bool("BACKUP_INCLUDE_MEDIA", True)
BACKUP_INCLUDE_DATABASE = env_bool("BACKUP_INCLUDE_DATABASE", True)
BACKUP_REQUIRE_VERIFICATION = env_bool("BACKUP_REQUIRE_VERIFICATION", True)
BACKUP_ALERT_IF_OLDER_THAN_HOURS = int(os.getenv("BACKUP_ALERT_IF_OLDER_THAN_HOURS", "24"))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

APP_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:8000")

EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND",
    os.getenv("DJANGO_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"),
)
EMAIL_HOST = os.getenv("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "25"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
EMAIL_FILE_PATH = os.getenv("EMAIL_FILE_PATH", str(BASE_DIR / "sent_emails"))
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "no-reply@firstprincipalfund.local")
SERVER_EMAIL = os.getenv("SERVER_EMAIL", DEFAULT_FROM_EMAIL)

SESSION_COOKIE_AGE = int(os.getenv("DJANGO_SESSION_COOKIE_AGE", "3600"))
SESSION_EXPIRE_AT_BROWSER_CLOSE = env_bool("DJANGO_SESSION_EXPIRE_AT_BROWSER_CLOSE", True)
SESSION_COOKIE_SECURE = env_bool("DJANGO_SESSION_COOKIE_SECURE", env_bool("SESSION_COOKIE_SECURE", False))
SESSION_COOKIE_HTTPONLY = env_bool("DJANGO_SESSION_COOKIE_HTTPONLY", True)
SESSION_COOKIE_SAMESITE = os.getenv("DJANGO_SESSION_COOKIE_SAMESITE", "Lax")
CSRF_COOKIE_SECURE = env_bool("DJANGO_CSRF_COOKIE_SECURE", env_bool("CSRF_COOKIE_SECURE", False))
CSRF_COOKIE_HTTPONLY = env_bool("DJANGO_CSRF_COOKIE_HTTPONLY", False)
CSRF_COOKIE_SAMESITE = os.getenv("DJANGO_CSRF_COOKIE_SAMESITE", "Lax")
SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", False)
SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_SECURE_HSTS_SECONDS", "0"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", False)
SECURE_HSTS_PRELOAD = env_bool("DJANGO_SECURE_HSTS_PRELOAD", False)
SECURE_REFERRER_POLICY = os.getenv("DJANGO_SECURE_REFERRER_POLICY", "same-origin")
SECURE_CONTENT_TYPE_NOSNIFF = env_bool("DJANGO_SECURE_CONTENT_TYPE_NOSNIFF", True)
X_FRAME_OPTIONS = os.getenv("DJANGO_X_FRAME_OPTIONS", "DENY")
_secure_proxy_header = os.getenv("SECURE_PROXY_SSL_HEADER", "")
if _secure_proxy_header:
    _proxy_header_name, _, _proxy_header_value = _secure_proxy_header.partition(":")
    SECURE_PROXY_SSL_HEADER = (_proxy_header_name.strip(), (_proxy_header_value or "https").strip())
else:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if env_bool("DJANGO_SECURE_PROXY_SSL_HEADER", False) else None
SECURE_CROSS_ORIGIN_OPENER_POLICY = os.getenv("DJANGO_SECURE_CROSS_ORIGIN_OPENER_POLICY", "same-origin")
PERMISSIONS_POLICY = os.getenv("DJANGO_PERMISSIONS_POLICY", "camera=(), microphone=(), geolocation=()")
CONTENT_SECURITY_POLICY = os.getenv(
    "DJANGO_CONTENT_SECURITY_POLICY",
    "default-src 'self'; img-src 'self' data:; media-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; connect-src 'self'; frame-ancestors 'none'",
)

SECURITY_TOTP_ISSUER = os.getenv("SECURITY_TOTP_ISSUER", "First Principal Fund")
SECURITY_DEVELOPMENT_2FA_BYPASS = env_bool("SECURITY_DEVELOPMENT_2FA_BYPASS", DEBUG)

EXTERNAL_USERS_ALLOWED = env_bool("EXTERNAL_USERS_ALLOWED", False)
LOCAL_ACCESS_WINDOW_MODE = env_bool("LOCAL_ACCESS_WINDOW_MODE", False)
LOCAL_ACCESS_WINDOW_HOSTNAME = os.getenv("LOCAL_ACCESS_WINDOW_HOSTNAME", "portal.firstprincipalfund.co.uk")
LOCAL_ACCESS_WINDOW_TUNNEL_NAME = os.getenv("LOCAL_ACCESS_WINDOW_TUNNEL_NAME", "fpf-local-access-window")
LOCAL_ACCESS_WINDOW_ACCESS_APP_NAME = os.getenv("LOCAL_ACCESS_WINDOW_ACCESS_APP_NAME", "First Principal Fund Portal")
LOCAL_ACCESS_WINDOW_LOCAL_SERVICE_URL = os.getenv("LOCAL_ACCESS_WINDOW_LOCAL_SERVICE_URL", "http://localhost:8000")

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
        },
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.security": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "fund.deployment_hardening": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
}
