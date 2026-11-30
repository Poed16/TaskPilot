import logging

from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone


class Command(BaseCommand):
    help = (
        "Face o copie de siguranță completă a bazei de date SQL Server (COPY_ONLY, nu afectează "
        "lanțul de backup existent). Fișierul .bak se scrie în directorul implicit de backup al "
        "serverului SQL. Rulat automat de update.ps1 înainte de migrare."
    )

    def add_arguments(self, parser):
        parser.add_argument("--eticheta", default="manual", help="Adăugată în numele fișierului.")

    def handle(self, *args, **options):
        if connection.vendor != "microsoft":
            raise CommandError("backup_db funcționează doar pe SQL Server.")

        db = connection.settings_dict["NAME"]
        eticheta = "".join(c for c in options["eticheta"] if c.isalnum() or c in "-_.")
        fisier = f"{db}_{timezone.localtime().strftime('%Y%m%d_%H%M%S')}_{eticheta}.bak"

        connection.ensure_connection()
        raw = connection.connection
        autocommit = raw.autocommit
        raw.autocommit = True  # BACKUP nu poate rula într-o tranzacție
        try:
            cursor = raw.cursor()
            cursor.execute(
                "BACKUP DATABASE [" + db.replace("]", "]]") + "] TO DISK = ? "
                "WITH COPY_ONLY, INIT, CHECKSUM, NAME = ?",
                fisier,
                f"TaskPilot {eticheta}",
            )
            # SQL Server trimite mesaje de progres ca seturi de rezultate; până nu sunt
            # consumate toate, backup-ul nu se încheie.
            while cursor.nextset():
                pass
            cursor.execute("SELECT CAST(SERVERPROPERTY('InstanceDefaultBackupPath') AS nvarchar(4000))")
            director = cursor.fetchone()[0] or ""
        finally:
            raw.autocommit = autocommit

        cale = rf"{director.rstrip(chr(92))}\{fisier}" if director else fisier
        logging.getLogger("taskpilot.backup").info("Backup al bazei de date realizat: %s", cale)
        self.stdout.write(self.style.SUCCESS(f"Backup realizat: {cale}"))
