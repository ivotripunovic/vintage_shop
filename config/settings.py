"""
Django settings for Vintage Shop project.

Environment-based configuration using python-decouple.
"""

import os
from pathlib import Path

from decouple import Csv, config

# Build paths inside the project
BASE_DIR = Path(__file__).resolve().parent.parent

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = config(
    "SECRET_KEY",
    default="django-insecure-!hil3%7&*2yegd)o#268&q1mq5jhxf28#804)l90nxv^u*vhr0",
)

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = config("DEBUG", default=True, cast=bool)

ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="localhost,127.0.0.1", cast=Csv())

# Application definition
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    # Third party apps
    "rest_framework",
    "crispy_forms",
    "crispy_tailwind",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "allauth.socialaccount.providers.facebook",
    "allauth.socialaccount.providers.apple",
    # Local apps
    "users",
    "sellers",
    "products",
    "orders",
    "billing",
    "core",
    "chat",
    "favourites",
    "ratings",
]

MIDDLEWARE = [
    # Outermost: strips the body of HEAD responses (see the class docstring)
    "core.middleware.HeadResponseMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "core.middleware.ComingSoonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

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
                "core.context_processors.site_settings",
                "ratings.context_processors.pending_ratings",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database
# Use SQLite for development, PostgreSQL for production. USE_POSTGRES=True
# runs development against PostgreSQL too, e.g. a restored production backup
# (see docs/backup.md).
if DEBUG and not config("USE_POSTGRES", default=False, cast=bool):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": config("SQLITE_PATH", default=str(BASE_DIR / "db.sqlite3")),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": config("DB_ENGINE", default="django.db.backends.postgresql"),
            "NAME": config("DB_NAME", default="vintage_shop"),
            "USER": config("DB_USER", default="postgres"),
            "PASSWORD": config("DB_PASSWORD", default="password"),
            "HOST": config("DB_HOST", default="localhost"),
            "PORT": config("DB_PORT", default="5432"),
            # Reuse connections across requests instead of reconnecting each time
            "CONN_MAX_AGE": config("DB_CONN_MAX_AGE", default=60, cast=int),
            "CONN_HEALTH_CHECKS": True,
        }
    }

# Cache
# Production uses a file cache so rate-limit counters and DNS lookups are
# shared between gunicorn workers (locmem is per-process).
if DEBUG:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
            "LOCATION": config("CACHE_DIR", default="/var/tmp/vintage_shop_cache"),
        }
    }

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# Internationalization
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

# Media files (User uploads)
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Default primary key field type
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Custom User Model
AUTH_USER_MODEL = "users.User"
LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "/"

# Sites framework (required by allauth)
SITE_ID = config("SITE_ID", default=1, cast=int)

# Authentication backends
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

# django-allauth account settings
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_ADAPTER = "users.adapters.AccountAdapter"
# Serbian error messages and the optional name fields on signup
ACCOUNT_FORMS = {
    "signup": "users.allauth_forms.SignupForm",
    "login": "users.allauth_forms.LoginForm",
    "reset_password": "users.allauth_forms.ResetPasswordForm",
    "reset_password_from_key": "users.allauth_forms.ResetPasswordKeyForm",
    "change_password": "users.allauth_forms.ChangePasswordForm",
    "set_password": "users.allauth_forms.SetPasswordForm",
    # /auth/email/ (EmailView) reads "add_email", also with ACCOUNT_CHANGE_EMAIL
    "add_email": "users.allauth_forms.AddEmailForm",
    "reauthenticate": "users.allauth_forms.ReauthenticateForm",
}
# One address per account, changed through a re-verifying flow (/auth/email/)
ACCOUNT_CHANGE_EMAIL = True
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
# Subjects are written out in the email templates
ACCOUNT_EMAIL_SUBJECT_PREFIX = ""
# Shared between gunicorn workers through the file cache (CACHES above).
# allauth's defaults, written out so they are reviewed rather than implied.
ACCOUNT_RATE_LIMITS = {
    "login": "30/m/ip",
    "login_failed": "10/m/ip,5/300s/key",
    "signup": "20/m/ip",
    "confirm_email": "1/180s/key",
    "reset_password": "20/m/ip,5/m/key",
    "reset_password_from_key": "20/m/ip",
    "change_password": "5/m/user",
    "manage_email": "10/m/user",
    "reauthenticate": "10/m/user",
}

# django-allauth social account settings
SOCIALACCOUNT_ADAPTER = "users.adapters.SocialAccountAdapter"
# New social accounts are only created for an email the provider verified
# (users.adapters.SocialAccountAdapter.pre_social_login), so there is nothing
# to confirm. "mandatory" would also block linked users whose email is
# unverified for another reason from logging in with Google (#87 review).
SOCIALACCOUNT_EMAIL_VERIFICATION = "none"
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_LOGIN_ON_GET = True

SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
        "OAUTH_PKCE_ENABLED": True,
    },
    "facebook": {
        "METHOD": "oauth2",
        "SCOPE": ["email", "public_profile"],
        "FIELDS": ["id", "email", "name", "first_name", "last_name"],
        "VERIFIED_EMAIL": False,
    },
    "apple": {
        "APP": {
            "client_id": config("APPLE_CLIENT_ID", default=""),
            "secret": config("APPLE_SECRET", default=""),
            "key": config("APPLE_KEY_ID", default=""),
            "certificate_key": config("APPLE_PRIVATE_KEY", default="").replace(
                "\\n", "\n"
            ),
        }
    },
}

# REST Framework
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
}

# Crispy Forms
CRISPY_ALLOWED_TEMPLATE_PACKS = "tailwind"
CRISPY_TEMPLATE_PACK = "tailwind"

# Email Configuration
EMAIL_BACKEND = config(
    "EMAIL_BACKEND",
    default="django.core.mail.backends.console.EmailBackend",
)
EMAIL_HOST = config("EMAIL_HOST", default="smtp.gmail.com")
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=True, cast=bool)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="noreply@vintageshop.local")

# Who gets an email with the traceback when the site has an error (500s,
# failed confirmation emails). Comma-separated: ADMINS=you@example.com,other@x.com
ADMINS = [(email, email) for email in config("ADMINS", default="", cast=Csv())]
SERVER_EMAIL = config("SERVER_EMAIL", default=DEFAULT_FROM_EMAIL)

# Logging
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "require_debug_false": {"()": "django.utils.log.RequireDebugFalse"},
    },
    "formatters": {
        "verbose": {
            "format": "{levelname} {asctime} {name} {process:d} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
            "level": "DEBUG",
        },
        "app_file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(BASE_DIR / "logs" / "app.log"),
            "maxBytes": 10 * 1024 * 1024,  # 10 MB
            "backupCount": 5,
            "formatter": "verbose",
            "level": "INFO",
        },
        # Emails the traceback to ADMINS on every ERROR (500s, logger.exception)
        "mail_admins": {
            "class": "django.utils.log.AdminEmailHandler",
            "filters": ["require_debug_false"],
            "level": "ERROR",
        },
        "error_file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(BASE_DIR / "logs" / "error.log"),
            "maxBytes": 10 * 1024 * 1024,  # 10 MB
            "backupCount": 5,
            "formatter": "verbose",
            "level": "ERROR",
        },
    },
    "root": {
        "handlers": (
            ["console"] if DEBUG else ["app_file", "error_file", "mail_admins"]
        ),
        "level": "DEBUG" if DEBUG else "INFO",
    },
    "loggers": {
        # Configured here so Django's default handlers are replaced and errors
        # reach mail_admins once, through the root logger
        "django": {"handlers": [], "level": "INFO"},
        "django.security": {
            "handlers": ["console"] if DEBUG else ["error_file"],
            "level": "ERROR",
            "propagate": False,
        },
    },
}

# Create logs directory
os.makedirs(BASE_DIR / "logs", exist_ok=True)

# Coming Soon Mode
COMING_SOON = config("COMING_SOON", default=False, cast=bool)
COMING_SOON_SECRET = config("COMING_SOON_SECRET", default="")

# Everything users see about plans and prices: the pricing page (/cene/), the
# plans section in the terms, plan and subscription details in the seller pages,
# the Premijum filter. Archived for now (off); limits and billing still apply
PRICING_ENABLED = config("PRICING_ENABLED", default=False, cast=bool)

# Privacy and terms pages (/privatnost/, /uslovi/) and the links to them.
# Archived until the text is finished (off); both return 404. Turn on before launch
LEGAL_PAGES_ENABLED = config("LEGAL_PAGES_ENABLED", default=False, cast=bool)

# Waitlist
# Look up MX records to reject emails on domains that can't receive mail
WAITLIST_CHECK_DNS = config("WAITLIST_CHECK_DNS", default=True, cast=bool)
# Send confirmation emails in a background thread so SMTP never blocks a worker
WAITLIST_EMAIL_ASYNC = config("WAITLIST_EMAIL_ASYNC", default=True, cast=bool)
# Send new-chat-message emails in a background thread after commit
CHAT_EMAIL_ASYNC = config("CHAT_EMAIL_ASYNC", default=True, cast=bool)

# Site Configuration
SITE_DOMAIN = config("SITE_DOMAIN", default="http://localhost:8000")
SITE_NAME = config("SITE_NAME", default="Vintage Shop")
CURRENCY_SYMBOL = config("CURRENCY_SYMBOL", default="RSD")
INSTAGRAM_URL = config("INSTAGRAM_URL", default="")
FACEBOOK_URL = config("FACEBOOK_URL", default="")
# Shown on the contact page (/kontakt/); the page leaves it out when empty
CONTACT_EMAIL = config("CONTACT_EMAIL", default="")
# Who runs the site, named on the privacy and terms pages (/privatnost/, /uslovi/)
LEGAL_NAME = config("LEGAL_NAME", default="")
LEGAL_ADDRESS = config("LEGAL_ADDRESS", default="")
LEGAL_ID = config("LEGAL_ID", default="")  # e.g. "MB 12345678, PIB 123456789"

# HTTPS behind nginx (deploy/nginx.conf)
# Nginx terminates SSL, proxies only from its HTTPS server block and always
# sets X-Forwarded-Proto, and gunicorn listens on a Unix socket only nginx can
# reach, so the header can be trusted. Without it Django sees every request as
# plain HTTP: request.is_secure() is False, build_absolute_uri() makes http://
# links, and cookies are sent without the Secure flag.
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # allauth builds OAuth redirect_uri and email links from this when there is
    # no request (and forces it otherwise). The https callback URLs must be
    # registered with each provider (Google Cloud Console, Facebook, Apple).
    ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"
    # allauth's per-IP rate limits need the visitor's address. Gunicorn sits
    # on a Unix socket, so REMOTE_ADDR is not it (allauth then refuses the
    # request with 403); nginx overwrites X-Real-IP with $remote_addr on every
    # proxied request, as core.views reads it for the waitlist.
    ALLAUTH_TRUSTED_CLIENT_IP_HEADER = "X-Real-IP"
    # Opt-in: browsers cache HSTS for this long and refuse plain HTTP until it
    # expires, so raise it in steps (3600, then 86400, then 31536000).
    SECURE_HSTS_SECONDS = config("SECURE_HSTS_SECONDS", default=0, cast=int)
    # Nginx already redirects HTTP to HTTPS, so Django's own redirect is off
    # (security.W008), and plain HTTP never reaches gunicorn.
    SILENCED_SYSTEM_CHECKS = ["security.W008"]
