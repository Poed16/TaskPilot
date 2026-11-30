"""
Producție: serverul din rețeaua offline (servicii Windows, waitress).

Diferențe față de dev:
- DEBUG este mereu oprit și SECRET_KEY este obligatoriu;
- fișierele statice primesc nume cu hash (cache sigur în browser);
- jurnalele se scriu și în fișiere rotative în LOG_DIR, câte unul pe proces.
"""

import os

from django.core.exceptions import ImproperlyConfigured

from apps.jurnal.proces import WEB, WORKER, proces_curent

from .base import *  # noqa: F403
from .base import LOG_DIR, LOG_LEVEL, LOGGING, SECRET_KEY, env_bool

DEBUG = False

if not SECRET_KEY or SECRET_KEY in {"dev-secret-key", "schimba-cu-o-cheie-locala"}:
    raise ImproperlyConfigured(
        "SECRET_KEY lipsește din .env. Generați una cu: "
        'python -c "import secrets; print(secrets.token_urlsafe(50))"'
    )

# Numele serverului nu au valori implicite în cod: fără ele, paginile ar fi refuzate (ALLOWED_HOSTS)
# sau formularele ar eșua (CSRF). update.ps1 verifică setările înainte de oprirea versiunii curente.
_LIPSA = [nume for nume in ("ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS") if not os.getenv(nume, "").strip()]
if _LIPSA:
    raise ImproperlyConfigured(
        f"Completați în .env (pe server: shared/.env): {', '.join(_LIPSA)}. Exemplu: "
        "ALLOWED_HOSTS=127.0.0.1,localhost,taskpilot.domain.local și "
        "CSRF_TRUSTED_ORIGINS=http://taskpilot.domain.local (numele cu care e deschisă aplicația)."
    )

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Securitate (rețea locală, HTTP). Când serverul trece pe HTTPS, setați HTTPS=1 în .env.
HTTPS = env_bool("HTTPS")
SESSION_COOKIE_SECURE = HTTPS
CSRF_COOKIE_SECURE = HTTPS
if HTTPS:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
else:
    # Aplicația rulează pe HTTP în rețeaua internă: avertismentele despre HTTPS
    # din `check --deploy` nu se aplică până la trecerea pe HTTPS=1.
    SILENCED_SYSTEM_CHECKS = ["security.W004", "security.W008", "security.W012", "security.W016"]
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"

LOG_DIR.mkdir(parents=True, exist_ok=True)
# Câte un fișier pe proces: pe Windows, două procese care rotesc același fișier se blochează
# reciproc (fișierul deschis de celălalt nu poate fi redenumit).
_proces = proces_curent()
_fisier_log = f"taskpilot-{_proces}.log" if _proces in (WEB, WORKER) else "taskpilot-comenzi.log"
LOGGING["handlers"]["file"] = {
    "class": "logging.handlers.RotatingFileHandler",
    "filename": LOG_DIR / _fisier_log,
    "maxBytes": 5 * 1024 * 1024,
    "backupCount": 10,
    "encoding": "utf-8",
    "formatter": "standard",
}
LOGGING["root"] = {"handlers": ["console", "file", "jurnal"], "level": LOG_LEVEL}
LOGGING["loggers"]["django"] = {
    "handlers": ["console", "file", "jurnal"],
    "level": LOG_LEVEL,
    "propagate": False,
}
