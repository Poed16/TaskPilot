"""
Setări comune TaskPilot (toate mediile).

Mediile concrete sunt în dev.py, prod.py și test.py. Valorile specifice
instalării vin din variabile de mediu / fișierul .env din rădăcina proiectului
(vezi .env.example). Numele variabilelor sunt aceleași ca în versiunile
anterioare, deci un .env existent rămâne valabil.
"""

import os
import tomllib
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Pe server, .env stă în afara codului (D:\TaskPilot\shared\.env) ca actualizările
# să nu-l atingă; calea vine din TASKPILOT_ENV_FILE. În dezvoltare: .env din proiect.
ENV_FILE = Path(os.getenv("TASKPILOT_ENV_FILE") or BASE_DIR / ".env")
load_dotenv(ENV_FILE)


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, "1" if default else "0").strip().lower() in {"1", "true", "yes", "da"}


def env_int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def env_list(name: str, default: str = "") -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


with open(BASE_DIR / "pyproject.toml", "rb") as f:
    TASKPILOT_VERSION = tomllib.load(f)["project"]["version"]

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
DEBUG = env_bool("DEBUG", False)

# Numele sub care e deschisă aplicația; pe server se completează în .env (prod le cere explicit).
ALLOWED_HOSTS = env_list(
    "ALLOWED_HOSTS",
    "127.0.0.1,localhost",
)
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    # Nucleu comun: utilizatori, profil, unități militare, autentificare, panou
    "apps.nucleu.apps.NucleuConfig",
    # Jurnalul (activitatea utilizatorilor și evenimentele aplicației), doar pentru administratori
    "apps.jurnal.apps.JurnalConfig",
    # Module TaskPilot (depind doar de nucleu, nu unul de altul)
    "apps.sarcini.apps.TaskappConfig",
    "apps.clasificari.apps.ClasificariConfig",
    "apps.contabilitate.apps.ContabilitateConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.jurnal.jurnal.JurnalMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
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
                "apps.nucleu.context_processors.taskpilot",
                "apps.clasificari.context_processors.evidence_access",
                "apps.contabilitate.context_processors.accounting_access",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# SQL Server 2022 (mssql-django + pyodbc)
DATABASES = {
    "default": {
        "ENGINE": "mssql",
        "NAME": os.getenv("DB_NAME", "TaskPilot"),
        "USER": os.getenv("DB_USER", "sa"),
        "PASSWORD": os.getenv("DB_PASSWORD", ""),
        "HOST": os.getenv("DB_HOST", "localhost"),
        "PORT": os.getenv("DB_PORT", "1433"),
        "OPTIONS": {
            "driver": os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server"),
            # ODBC 18 cere criptare; în LAN acceptăm certificatul serverului.
            "extra_params": "TrustServerCertificate=yes;",
        },
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ro"
TIME_ZONE = "Europe/Bucharest"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

# Autentificare: întâi contul local, apoi contul de domeniu (Active Directory), dacă e activat.
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "apps.nucleu.active_directory.ActiveDirectoryBackend",
]
AD_ACTIV = env_bool("AD_ACTIV")
AD_DOMENIU = os.getenv("AD_DOMENIU", "").strip()  # ex. domain.local
# sufixele cu care se autentifică utilizatorii („nume@exemplu.ro”), pe lângă domeniu
AD_SUFIXE_UPN = env_list("AD_SUFIXE_UPN")
AD_SERVERE = env_list("AD_SERVERE")  # controlerele de domeniu, în ordine (ex. dc1.domain.local)
AD_SSL = env_bool("AD_SSL", True)  # LDAPS (portul 636); fără: LDAP simplu (389)
AD_PORT = env_int("AD_PORT", 636 if AD_SSL else 389)
AD_VERIFICA_CERTIFICAT = env_bool("AD_VERIFICA_CERTIFICAT", True)
AD_TIMEOUT = env_int("AD_TIMEOUT", 5)  # secunde

# Email: SMTP intern cu autentificare NTLM (Exchange)
EMAIL_BACKEND = "apps.nucleu.email_backend.NTLMEmailBackend"
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = env_int("EMAIL_PORT", 25)
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS")
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL")
EMAIL_TIMEOUT = env_int("EMAIL_TIMEOUT", 20)
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", EMAIL_HOST_USER)

# Worker-e de notificări
REMINDER_POLL_SECONDS = env_int("REMINDER_POLL_SECONDS", 30)
REMINDER_MAX_ATTEMPTS = env_int("REMINDER_MAX_ATTEMPTS", 3)
REMINDER_RETRY_MINUTES = env_int("REMINDER_RETRY_MINUTES", 5)
REMINDER_PROCESSING_TIMEOUT_MINUTES = env_int("REMINDER_PROCESSING_TIMEOUT_MINUTES", 5)

# Site (folosit în linkurile din emailuri, ex. resetarea parolei)
SITE_DOMAIN = os.getenv("SITE_DOMAIN", "127.0.0.1:8000")
SITE_PROTOCOL = os.getenv("SITE_PROTOCOL", "http")
# numele organizației, în subsolul paginilor (gol: nu apare)
ORGANIZATIE = os.getenv("ORGANIZATIE", "").strip()

USE_X_FORWARDED_HOST = True

LOG_DIR = Path(os.getenv("LOG_DIR", BASE_DIR / "logs"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s [%(name)s] %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard"},
        # Administrare > Jurnal > Aplicație (avertismente, erori și evenimentele aplicației)
        "jurnal": {"class": "apps.jurnal.handler.HandlerBazaDeDate"},
    },
    "root": {"handlers": ["console", "jurnal"], "level": LOG_LEVEL},
    "loggers": {
        "django": {"handlers": ["console", "jurnal"], "level": LOG_LEVEL, "propagate": False},
    },
}

# Cât timp se păstrează jurnalul (worker-ul șterge zilnic ce e mai vechi).
JURNAL_ACTIVITATE_ZILE = env_int("JURNAL_ACTIVITATE_ZILE", 730)
JURNAL_APLICATIE_ZILE = env_int("JURNAL_APLICATIE_ZILE", 90)
