import time

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.jurnal import servicii
from apps.jurnal.proces import WORKER
from apps.nucleu.module import module_taskpilot
from apps.nucleu.worker import ruleaza_continuu

CURATARE_JURNAL_SECUNDE = 24 * 60 * 60


class Command(BaseCommand):
    help = (
        "Worker-ul de notificări TaskPilot: trimite mementourile de sarcini și "
        "notificările de expirare a clasificărilor, pentru toate modulele, într-un singur proces. "
        "Rulat ca serviciu Windows în producție. O dată pe zi curăță și jurnalul."
    )

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Un singur ciclu, apoi ieșire.")

    def handle(self, *args, **options):
        ultima_curatare = None

        def ciclu() -> int:
            nonlocal ultima_curatare
            servicii.semnal(WORKER)  # semn de viață pentru Administrare > Jurnal
            if ultima_curatare is None or time.monotonic() - ultima_curatare > CURATARE_JURNAL_SECUNDE:
                ultima_curatare = time.monotonic()
                servicii.curata()
            return sum(modul.proceseaza_notificari() for modul in module_taskpilot())

        self.stdout.write(
            f"run_workers pornit (module: {', '.join(m.verbose_name for m in module_taskpilot())})"
        )
        if options["once"]:
            self.stdout.write(f"Gata. Procesate: {ciclu()}")
            return
        servicii.pornit(WORKER)
        try:
            ruleaza_continuu(self, ciclu, settings.REMINDER_POLL_SECONDS)
        finally:
            servicii.oprit(WORKER)
