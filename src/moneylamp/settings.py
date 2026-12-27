"""One settings file. Everything a person may need to set is an environment variable.

APP_URL        The address people open, for example https://money.example.com
SECRET_KEY     Optional. Made on first start and kept in DATA_DIR when missing.
BACKUP_DIR     Optional. Where the daily backups go. DATA_DIR/backups when missing.
POSTGRES_*     Database name, user, password, host and port.
TRUSTED_PROXY_COUNT  Optional. How many of your own proxies stand in front.
"""

import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR / ".data"))
BACKUP_DIR = Path(os.environ.get("BACKUP_DIR", DATA_DIR / "backups"))


def _secret_key() -> str:
    if key := os.environ.get("SECRET_KEY", "").strip():
        return key
    path = DATA_DIR / "secret-key"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path.read_text().strip()
    with os.fdopen(descriptor, "w") as file:
        file.write(key := secrets.token_urlsafe(50))
    return key


SECRET_KEY = _secret_key()
DEBUG = False

APP_URL = os.environ.get("APP_URL", "http://localhost:8080").rstrip("/")
_url = urlsplit(APP_URL)
if _url.scheme not in {"http", "https"} or not _url.hostname or _url.path:
    raise ImproperlyConfigured("APP_URL must look like https://money.example.com")
HTTPS = _url.scheme == "https"
ON_THIS_COMPUTER = _url.hostname in {"localhost", "127.0.0.1"}
ALLOWED_HOSTS = sorted({_url.hostname, "localhost", "127.0.0.1"})
CSRF_TRUSTED_ORIGINS = [APP_URL]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "allauth",
    "allauth.account",
    "allauth.headless",
    "allauth.mfa",
    "allauth.usersessions",
    "moneylamp.people",
    "moneylamp.book",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "moneylamp.web.headers_middleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "allauth.usersessions.middleware.UserSessionsMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]
ROOT_URLCONF = "moneylamp.urls"
WSGI_APPLICATION = "moneylamp.wsgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "money"),
        "USER": os.environ.get("POSTGRES_USER", "money"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        # Every request is all or nothing.
        "ATOMIC_REQUESTS": True,
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_TZ = True

WEB_DIR = Path(os.environ.get("WEB_DIR", BASE_DIR / "web" / "dist"))
STATIC_URL = "/static/"
WHITENOISE_ROOT = WEB_DIR if WEB_DIR.is_dir() else None
WHITENOISE_INDEX_FILE = False
WHITENOISE_IMMUTABLE_FILE_TEST = r"^/assets/.*-[A-Za-z0-9_-]{8,}\.(?:css|js|woff2)$"

# People and sign-in
AUTH_USER_MODEL = "people.User"
AUTHENTICATION_BACKENDS = ["allauth.account.auth_backends.AuthenticationBackend"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]
ACCOUNT_ADAPTER = "moneylamp.people.adapter.AccountAdapter"
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*"]
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_EMAIL_VERIFICATION = "none"
ACCOUNT_REAUTHENTICATION_REQUIRED = True  # to change the email, a passkey or the second step
ACCOUNT_REAUTHENTICATION_TIMEOUT = 15 * 60
HEADLESS_ONLY = True
HEADLESS_CLIENTS = ("browser",)
HEADLESS_FRONTEND_URLS = {
    "account_confirm_email": "/verify-email/{key}",
    "account_reset_password": "/reset-password",
    "account_reset_password_from_key": "/reset-password/{key}",
    "account_signup": "/sign-up",
}
MFA_SUPPORTED_TYPES = ["totp", "webauthn", "recovery_codes"]
MFA_PASSKEY_LOGIN_ENABLED = True
MFA_WEBAUTHN_ALLOW_INSECURE_ORIGIN = not HTTPS
MFA_TOTP_ISSUER = "Moneylamp"
MFA_TOTP_TOLERANCE = 1  # the code before or after also counts: typing takes time, clocks differ
# People come in by invite and the app sends no mail, so an email is never verified.
MFA_ALLOW_UNVERIFIED_EMAIL = True
# How many of your own proxies stand in front. Used only to find the visitor's address.
ALLAUTH_TRUSTED_PROXY_COUNT = int(os.environ.get("TRUSTED_PROXY_COUNT", "0"))

# No mail server to set up. The person who runs the server can give somebody a new password.
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"

# Browser safety. The rest of the headers are in web.py.
SESSION_COOKIE_SECURE = HTTPS
SESSION_COOKIE_AGE = 60 * 60 * 24 * 30
CSRF_COOKIE_SECURE = HTTPS
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if HTTPS:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = int(os.environ.get("HSTS_SECONDS", "0"))
