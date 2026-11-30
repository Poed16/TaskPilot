"""Handler de logging care scrie evenimentele aplicației în baza de date (Jurnal > Aplicație).

Ce se păstrează:
- avertismentele și erorile din orice parte a aplicației (cu traceback);
- mesajele informative ale aplicației (logger-ele „apps.*”, „taskpilot.*”) și ale waitress.

Ce nu se păstrează: interogările SQL, cererile servite de runserver și paginile negăsite (404),
care ar umple jurnalul fără folos.

Handler-ul nu are voie să strice nimic: dacă baza de date nu răspunde (sau tabelul nu există
încă, în timpul migrării), renunță la eveniment și reîncearcă abia după un minut. Evenimentele
rămân oricum și în fișierele de log.
"""

import logging
import threading
import time
import traceback

PREFIXE_INFO = ("apps.", "taskpilot", "waitress")
IGNORATE = ("django.db.backends", "django.server", "django.utils.autoreload")
PAUZA_DUPA_EROARE = 60


class HandlerBazaDeDate(logging.Handler):
    def __init__(self, level=logging.INFO):
        super().__init__(level)
        self._local = threading.local()
        self._pauza_pana_la = 0.0

    def filtreaza(self, record) -> bool:
        nume = record.name
        if nume.startswith(IGNORATE) or nume.startswith("apps.jurnal"):
            return False
        if record.levelno < logging.WARNING and not nume.startswith(PREFIXE_INFO):
            return False
        return getattr(record, "status_code", None) != 404

    def emit(self, record):
        if getattr(self._local, "activ", False) or time.monotonic() < self._pauza_pana_la:
            return
        if not self.filtreaza(record):
            return
        self._local.activ = True
        try:
            self._scrie(record)
        except Exception:
            self._pauza_pana_la = time.monotonic() + PAUZA_DUPA_EROARE
        finally:
            self._local.activ = False

    def _scrie(self, record):
        from django.apps import apps

        if not apps.ready:
            return
        from django.db import connection, transaction

        if connection.needs_rollback:
            return  # tranzacția curentă e deja compromisă; evenimentul rămâne în fișier

        from .models import EvenimentAplicatie
        from .proces import proces_curent

        detalii = ""
        if record.exc_info:
            detalii = "".join(traceback.format_exception(*record.exc_info))
        elif record.stack_info:
            detalii = record.stack_info

        cale = utilizator = ""
        request = getattr(record, "request", None)
        if request is not None and hasattr(request, "path"):
            cale = f"{request.method} {request.get_full_path()}"[:500]
            user = getattr(request, "user", None)
            if getattr(user, "is_authenticated", False):
                utilizator = user.get_username()

        with transaction.atomic():
            EvenimentAplicatie.objects.create(
                nivel=record.levelno,
                sursa=record.name[:200],
                proces=proces_curent()[:40],
                mesaj=record.getMessage()[:4000],
                detalii=detalii[:20000],
                cale=cale,
                utilizator=utilizator[:150],
            )
