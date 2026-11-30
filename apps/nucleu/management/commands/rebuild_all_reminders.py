from django.core.management.base import BaseCommand

from apps.nucleu.module import module_taskpilot


class Command(BaseCommand):
    help = (
        "Regenerează toate mementourile active pentru task-uri și "
        "toate notificările viitoare pentru evidență."
    )

    def handle(self, *args, **options):
        rezultate = [r for modul in module_taskpilot() if (r := modul.reprogrameaza_notificari())]
        self.stdout.write(
            self.style.SUCCESS("Reprogramare finalizată: " + ", ".join(rezultate) + " procesate.")
        )
