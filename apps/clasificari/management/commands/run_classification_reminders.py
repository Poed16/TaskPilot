from django.conf import settings
from django.core.management.base import BaseCommand

from apps.clasificari.reminders import proceseaza_notificari_clasificari
from apps.nucleu.worker import ruleaza_continuu


class Command(BaseCommand):
    help = "Trimite doar notificările de clasificări. În producție folosiți run_workers (toate modulele)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        self.stdout.write(f"run_classification_reminders pornit (once={options['once']})")
        if options["once"]:
            self.stdout.write(f"Gata. Procesate: {proceseaza_notificari_clasificari()}")
            return
        ruleaza_continuu(self, proceseaza_notificari_clasificari, settings.REMINDER_POLL_SECONDS)
