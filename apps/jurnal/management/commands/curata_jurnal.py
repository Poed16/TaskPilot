from django.conf import settings
from django.core.management.base import BaseCommand

from apps.jurnal.servicii import curata


class Command(BaseCommand):
    help = (
        "Șterge din jurnal intrările mai vechi decât perioada de păstrare "
        "(JURNAL_ACTIVITATE_ZILE, JURNAL_APLICATIE_ZILE). Worker-ul o face singur o dată pe zi."
    )

    def handle(self, *args, **options):
        activitate, aplicatie = curata()
        self.stdout.write(
            f"Șterse: {activitate} activități (păstrare {settings.JURNAL_ACTIVITATE_ZILE} zile), "
            f"{aplicatie} evenimente (păstrare {settings.JURNAL_APLICATIE_ZILE} zile)."
        )
