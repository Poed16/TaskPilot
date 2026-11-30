"""
Setări pentru verificările care nu au nevoie de baza de date (CI: „migrări sincronizate
cu modelele”).

Motorul „dummy” face ca makemigrations să sară peste verificarea istoricului din baza de
date. Fără el, comanda încearcă o conexiune la SQL Server, iar pe un calculator fără
server (ex. GitHub Actions) driverul ODBC dă o eroare pe care Django nu o tratează.
Migrările (fișierele) se compară cu modelele exact ca în dev.
"""

from .dev import *  # noqa: F403

DATABASES = {"default": {"ENGINE": "django.db.backends.dummy"}}
