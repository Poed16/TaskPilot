from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = (
        "Programează notificările de expirare pentru toate persoanele din evidență "
        "(certificat, probă teoretică, probă practică). Sigur de rulat oricând: "
        "nu retrimite ce a plecat deja."
    )

    def handle(self, *args, **options):
        from apps.clasificari.utils import reprogrameaza_toate

        n = reprogrameaza_toate()
        self.stdout.write(self.style.SUCCESS(f"Notificări reprogramate pentru {n} persoane din evidență."))
