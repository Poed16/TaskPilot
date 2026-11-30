from django.conf import settings
from django.core.management.base import BaseCommand

from apps.nucleu.worker import ruleaza_continuu
from apps.sarcini.reminders import proceseaza_mementouri


class Command(BaseCommand):
    help = "Trimite doar mementourile de sarcini. În producție folosiți run_workers (toate modulele)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        self.stdout.write(f"run_reminders pornit (once={options['once']})")
        if options["once"]:
            self.stdout.write(f"Gata. Procesate: {proceseaza_mementouri()}")
            return
        ruleaza_continuu(self, proceseaza_mementouri, settings.REMINDER_POLL_SECONDS)
