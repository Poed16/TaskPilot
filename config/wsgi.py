"""Punct de intrare WSGI (waitress în producție)."""

import os
from pathlib import Path

from django.core.wsgi import get_wsgi_application
from dotenv import load_dotenv

load_dotenv(os.getenv("TASKPILOT_ENV_FILE") or Path(__file__).resolve().parent.parent / ".env")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")
os.environ.setdefault("TASKPILOT_PROCES", "web")

application = get_wsgi_application()


def _noteaza_pornirea():
    try:
        from apps.jurnal.servicii import pornit

        pornit("web")
    except Exception:  # baza de date indisponibilă la pornire: aplicația pornește oricum
        pass


_noteaza_pornirea()
