from django.contrib.auth.models import User
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Copiază UserProfile.email_to în User.email (pentru resetare parolă)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true", help="Nu salvează nimic, doar afișează ce ar face."
        )
        parser.add_argument(
            "--overwrite", action="store_true", help="Suprascrie și email-urile deja setate la User."
        )
        parser.add_argument("--only-empty-profile", action="store_true", help="Ignoră profile fără email_to.")
        parser.add_argument(
            "--only-user", type=str, default="", help="Rulează doar pentru un username anume."
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        overwrite = options["overwrite"]
        only_empty_profile = options["only_empty_profile"]
        only_user = (options["only_user"] or "").strip()

        qs = User.objects.select_related("profile").all()
        if only_user:
            qs = qs.filter(username=only_user)

        updated = 0
        skipped = 0

        for u in qs:
            # profile există prin signal, dar protejăm totuși
            prof = getattr(u, "profile", None)
            if not prof:
                skipped += 1
                continue

            src = (prof.email_to or "").strip()
            if not src:
                if only_empty_profile:
                    skipped += 1
                    continue
                skipped += 1
                continue

            if (u.email or "").strip() and not overwrite:
                skipped += 1
                continue

            if dry_run:
                self.stdout.write(f"[DRY] {u.username}: '{u.email}' -> '{src}'")
                updated += 1
                continue

            u.email = src
            u.save(update_fields=["email"])
            updated += 1
            self.stdout.write(f"[OK] {u.username}: set email '{src}'")

        self.stdout.write(self.style.SUCCESS(f"Gata. Actualizate: {updated}, Ignorate: {skipped}"))
