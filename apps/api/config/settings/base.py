from pathlib import Path

import environ
from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
# Local convenience only. Containers and servers pass real environment variables.
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")

INSTALLED_APPS = [
    "config.apps.KlarfonAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "catalog",
    "orders",
    "payments",
    "pricing",
    "audit",
    "cart",
    "merchants",
    "invoicing",
    "notifications",
    "content",
    "withdrawals",
    "merchantfeed",
    "ops",
    "django_otp",
    "django_otp.plugins.otp_totp",
]

MIDDLEWARE = [
    "config.health.HealthCheckMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": env.db("DATABASE_URL")}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "de"
TIME_ZONE = "Europe/Berlin"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# Private files (invoices). Never served as public media; only through checked views.
MEDIA_ROOT = env("MEDIA_ROOT", default=str(BASE_DIR / "media"))
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "public": {"BACKEND": "catalog.storage.PublicMediaStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Object storage (ADR 0013). Setting S3_BUCKET moves invoices and images there.
S3_BUCKET = env("S3_BUCKET", default="")
S3_ENDPOINT_URL = env("S3_ENDPOINT_URL", default="")
S3_REGION = env("S3_REGION", default="")
S3_ACCESS_KEY_ID = env("S3_ACCESS_KEY_ID", default="")
S3_SECRET_ACCESS_KEY = env("S3_SECRET_ACCESS_KEY", default="")
if S3_BUCKET:
    _s3 = {
        "bucket_name": S3_BUCKET,
        "endpoint_url": S3_ENDPOINT_URL or None,
        "region_name": S3_REGION or None,
        "access_key": S3_ACCESS_KEY_ID,
        "secret_key": S3_SECRET_ACCESS_KEY,
    }
    STORAGES["default"] = {"BACKEND": "config.storage.PrivateS3Storage", "OPTIONS": _s3}
    STORAGES["public"] = {"BACKEND": "config.storage.PublicS3Storage", "OPTIONS": _s3}

# Nightly encrypted dumps (ops/backup.py). The age public key only; the private key
# stays offline with the owner.
BACKUP_BUCKET = env("BACKUP_BUCKET", default="")
BACKUP_AGE_RECIPIENT = env("BACKUP_AGE_RECIPIENT", default="")
BACKUP_KEEP_DAYS = 35

# Logs carry no personal data: log order numbers and event ids, never emails or addresses.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}

REST_FRAMEWORK = {
    # The spike has no customer accounts; public endpoints are read-only or
    # create guest checkouts. Authentication for the team uses Django admin.
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
}

STOREFRONT_URL = env("STOREFRONT_URL", default="http://localhost:3000")
STRIPE_SECRET_KEY = env("STRIPE_SECRET_KEY", default="")
STRIPE_WEBHOOK_SECRET = env("STRIPE_WEBHOOK_SECRET", default="")
# End-to-end tests only: send Stripe API calls to a local stand-in (test keys only).
STRIPE_API_BASE = env("STRIPE_API_BASE", default="")

# Public base URL of this Django app; merchant links in emails point here.
PUBLIC_API_URL = env("PUBLIC_API_URL", default="http://localhost:8000")
# Rejections and timeouts go here. Empty = only logged.
TEAM_ALERT_EMAIL = env("TEAM_ALERT_EMAIL", default="")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Klarfon <auftraege@klarfon.invalid>")
# smtp://host:port in Docker (Mailpit), console output otherwise. Real provider: session 8.
vars().update(env.email_url("EMAIL_URL", default="consolemail://"))
# Invoice numbers look like RE-2026-00001 (gap-free per year).
INVOICE_PREFIX = env("INVOICE_PREFIX", default="RE-")
# Requests per window per IP: (count, seconds).
MERCHANT_LINK_RATE = (30, 60)
WITHDRAWAL_RATE = (5, 600)
ADMIN_LOGIN_RATE = (10, 600)
SEARCH_RATE = (60, 60)
# Client IP behind proxies (ADR 0012). The storefront sends it with PROXY_SECRET;
# TRUST_X_FORWARDED_FOR only where a proxy we control appends the header (Render).
PROXY_SECRET = env("PROXY_SECRET", default="")
TRUST_X_FORWARDED_FOR = env.bool("TRUST_X_FORWARDED_FOR", default=False)

# Admin (ADR 0014). Two-factor login is required in production.
ADMIN_URL = env("ADMIN_URL", default="admin/")
ADMIN_REQUIRE_2FA = env.bool("ADMIN_REQUIRE_2FA", default=False)
OTP_TOTP_ISSUER = "Klarfon"

# Content Security Policy for Django pages (admin, merchant pages).
SECURE_CSP = {
    "default-src": [CSP.SELF],
    "img-src": [CSP.SELF, "data:"],
    "style-src": [CSP.SELF],
    "script-src": [CSP.SELF],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}

# Google Merchant Center (Merchant API v1). The key file path comes from the
# environment; the key itself never goes into the repository.
MERCHANT_ACCOUNT_ID = env("MERCHANT_ACCOUNT_ID", default="")
MERCHANT_DATA_SOURCE_ID = env("MERCHANT_DATA_SOURCE_ID", default="")
GOOGLE_APPLICATION_CREDENTIALS = env("GOOGLE_APPLICATION_CREDENTIALS", default="")

# Cart cookie is HTTPS-only in production (prod.py).
CART_COOKIE_SECURE = False
