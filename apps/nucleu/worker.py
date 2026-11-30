"""Bucla comună pentru worker-ele de notificări (run_reminders, run_classification_reminders).

Worker-ele rulează luni întregi pe serverul offline. O eroare temporară
(conexiune SQL Server pierdută, SMTP căzut, un rând neașteptat) nu trebuie
să oprească procesul: o scriem în consolă, închidem conexiunile la baza de
date ca să fie redeschise curat și încercăm din nou la următorul ciclu.
"""

import contextlib
import logging
import time
import traceback

from django.db import close_old_connections, connections
from django.utils import timezone

log = logging.getLogger("taskpilot.worker")


def _acum() -> str:
    return timezone.localtime().strftime("%d.%m.%Y %H:%M:%S")


def ruleaza_continuu(command, loop_once, poll_seconds: int) -> None:
    try:
        while True:
            try:
                close_old_connections()
                count = loop_once()
                if count:
                    command.stdout.write(f"Procesate: {count} la {_acum()}")
            except Exception:
                command.stderr.write(
                    f"[{_acum()}] Eroare în worker; reîncerc peste {poll_seconds} secunde.\n"
                    f"{traceback.format_exc()}"
                )
                # și în Jurnal > Aplicație, dacă baza de date răspunde (altfel rămâne în fișierul de log)
                log.error("Eroare în worker; reîncerc peste %s secunde.", poll_seconds, exc_info=True)
                with contextlib.suppress(Exception):
                    connections.close_all()
            time.sleep(poll_seconds)
    except KeyboardInterrupt:
        # Oprirea serviciului (NSSM trimite Ctrl+C) sau Ctrl+C în consolă: ieșire curată.
        # Un memento aflat în trimitere rămâne PROCESSING și este reluat automat la pornire.
        command.stdout.write(f"Worker oprit la {_acum()}.")
