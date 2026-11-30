"""Starea serviciilor (server web, worker de notificări) și curățarea jurnalului."""

import contextlib
import logging
import os
import socket
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import Activitate, EvenimentAplicatie, StareServiciu
from .proces import eticheta

log = logging.getLogger("taskpilot.servicii")


def pornit(nume: str) -> None:
    """Serviciul a pornit: notează momentul și scrie evenimentul în jurnal."""
    acum = timezone.now()
    try:
        StareServiciu.objects.update_or_create(
            nume=nume,
            defaults={
                "pornit_la": acum,
                "ultimul_semnal": acum,
                "oprit_la": None,
                "versiune": settings.TASKPILOT_VERSION,
                "gazda": socket.gethostname()[:100],
                "pid": os.getpid(),
            },
        )
    except Exception:
        log.warning("Nu am putut nota pornirea serviciului %s.", nume, exc_info=True)
    log.info(
        "%s a pornit (versiunea %s, proces %s).", eticheta(nume), settings.TASKPILOT_VERSION, os.getpid()
    )


def semnal(nume: str) -> None:
    """Semn de viață (worker-ul îl dă la fiecare ciclu)."""
    StareServiciu.objects.filter(nume=nume).update(ultimul_semnal=timezone.now())


def oprit(nume: str) -> None:
    with contextlib.suppress(Exception):
        StareServiciu.objects.filter(nume=nume, pid=os.getpid()).update(oprit_la=timezone.now())
    log.info("%s s-a oprit.", eticheta(nume))


def stare_worker():
    """(stare, text) pentru panoul jurnalului: „activ”, „oprit” sau „necunoscut”."""
    s = StareServiciu.objects.filter(nume="worker").first()
    if s is None or s.ultimul_semnal is None:
        return (
            "necunoscut",
            "Worker-ul nu a raportat încă (pornește odată cu serviciul TaskPilot-Notificari).",
        )
    if s.oprit_la and s.oprit_la >= s.ultimul_semnal:
        return "oprit", f"Oprit la {timezone.localtime(s.oprit_la):%d.%m.%Y %H:%M}."
    limita = timedelta(seconds=max(3 * settings.REMINDER_POLL_SECONDS, 120))
    if timezone.now() - s.ultimul_semnal > limita:
        return "oprit", (
            f"Nu mai răspunde din {timezone.localtime(s.ultimul_semnal):%d.%m.%Y %H:%M}. "
            "Verificați serviciul TaskPilot-Notificari."
        )
    return "activ", f"Activ, pornit la {timezone.localtime(s.pornit_la):%d.%m.%Y %H:%M}."


def curata() -> tuple[int, int]:
    """Șterge intrările mai vechi decât perioada de păstrare. Întoarce (activitate, aplicatie)."""
    acum = timezone.now()
    activitate, _ = Activitate.objects.filter(
        moment__lt=acum - timedelta(days=settings.JURNAL_ACTIVITATE_ZILE)
    ).delete()
    aplicatie, _ = EvenimentAplicatie.objects.filter(
        moment__lt=acum - timedelta(days=settings.JURNAL_APLICATIE_ZILE)
    ).delete()
    if activitate or aplicatie:
        log.info(
            "Jurnal curățat: %s activități și %s evenimente mai vechi au fost șterse.", activitate, aplicatie
        )
    return activitate, aplicatie
