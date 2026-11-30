"""
Teste rapide (pytest / CI): SQLite în memorie, fără server SQL.

Schema se construiește direct din modele (migrările sunt scrise pentru
SQL Server și nu rulează pe SQLite). Pentru teste pe SQL Server real:
    pytest --ds=config.settings.dev
"""

from .base import *  # noqa: F403

SECRET_KEY = "test-secret-key"
DEBUG = False

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}


class _FaraMigrari(dict):
    def __contains__(self, item):
        return True

    def __getitem__(self, item):
        return None


MIGRATION_MODULES = _FaraMigrari()

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
LOGGING = {"version": 1, "disable_existing_loggers": False}
