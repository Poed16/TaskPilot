"""
Transformă conturile locale TaskPilot în conturi de domeniu, când în Active Directory există
un cont cu același nume (ex. local „maria.ionescu” -> „maria.ionescu@exemplu.ro”).

Contul rămâne același (același id): sarcinile, partajările, grupurile, mementourile, drepturile
din Evidență și Contabilitate și jurnalul rămân ale lui. Se schimbă doar:
- numele, în cel de domeniu (cum se scrie la autentificare: nume@exemplu.ro);
- parola locală se scoate: de acum se intră doar cu parola de domeniu (și nu mai merge
  „Am uitat parola”, care ar crea din nou o parolă locală);
- numele și emailul se completează din AD, doar unde lipsesc.

Fără --aplica doar arată ce s-ar face. Căutarea în AD se face cu un cont de domeniu oarecare
(--cont), cu parola cerută la rulare; nu e nevoie de drepturi de administrator de domeniu.

    manage.py converteste_conturi_ad --cont ion.popescu@exemplu.ro
    manage.py converteste_conturi_ad --cont ion.popescu@exemplu.ro --aplica
"""

import getpass

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.nucleu import active_directory as ad
from apps.nucleu.utils import este_admin


class Command(BaseCommand):
    help = "Transformă conturile locale în conturi de domeniu (Active Directory), unde există în AD."

    def add_arguments(self, parser):
        parser.add_argument(
            "--cont", required=True, help="contul de domeniu cu care se caută (ex. nume@exemplu.ro)"
        )
        parser.add_argument(
            "--aplica", action="store_true", help="face transformarea (fără: doar arată planul)"
        )
        parser.add_argument(
            "--fara-cont-local",
            action="store_true",
            help="permite transformarea chiar dacă nu mai rămâne niciun administrator cu parolă locală",
        )

    def handle(self, *args, **opts):
        if not ad.sufixe():
            raise CommandError("Completați AD_DOMENIU (și AD_SUFIXE_UPN) în .env.")
        candidati = {}  # user -> numele căutat în AD
        sarite = []
        for user in User.objects.order_by("username"):
            nume = user.username.casefold()
            if "@" in nume:
                nume_cont, sufix = nume.rsplit("@", 1)
                if sufix not in ad.sufixe():
                    sarite.append((user, "alt domeniu decât cele din AD_SUFIXE_UPN"))
                    continue
                nume = nume_cont
            candidati[user] = nume

        parola = getpass.getpass(f"Parola de domeniu pentru {opts['cont']}: ")
        try:
            gasite = ad.cauta_conturi(opts["cont"], parola, sorted(set(candidati.values())))
        except ad.EroareAD as e:
            raise CommandError(f"Căutarea în AD nu a reușit: {e}") from e

        plan, ramase = [], []
        for user, nume in candidati.items():
            cont = gasite.get(nume)
            if cont is None:
                ramase.append((user, "nu există în AD: rămâne cont local"))
                continue
            tinta = ad.nume_de_domeniu(cont)
            if user.username.casefold() == tinta and not user.has_usable_password():
                ramase.append((user, "este deja cont de domeniu"))
                continue
            if not cont.activ:
                ramase.append((user, f"contul {tinta} este dezactivat în AD: rămâne local"))
                continue
            alt = User.objects.filter(username__iexact=tinta).exclude(pk=user.pk).first()
            if alt is not None:
                ramase.append((user, f"numele {tinta} este deja al altui cont TaskPilot (id {alt.pk})"))
                continue
            plan.append((user, tinta, cont))

        self.stdout.write(f"\nDe transformat în conturi de domeniu ({len(plan)}):")
        for user, tinta, cont in plan:
            rol = " [administrator]" if este_admin(user) else ""
            self.stdout.write(f"  {user.username:32} -> {tinta}{rol}  ({cont.prenume} {cont.nume})")
        self.stdout.write(f"\nRămân cum sunt ({len(ramase) + len(sarite)}):")
        for user, motiv in [*ramase, *sarite]:
            self.stdout.write(f"  {user.username:32}    {motiv}")

        transformati = {user.pk for user, _, _ in plan}
        admini_locali = [
            u
            for u in User.objects.filter(is_active=True, is_superuser=True)
            if u.pk not in transformati and u.has_usable_password()
        ]
        if admini_locali:
            self.stdout.write(
                "\nAdministratori locali care rămân (pentru când domeniul nu răspunde): "
                + ", ".join(u.username for u in admini_locali)
            )
        elif plan and not opts["fara_cont_local"]:
            raise CommandError(
                "După transformare nu ar mai rămâne niciun superuser cu parolă locală: dacă domeniul nu "
                "răspunde, nimeni nu mai poate administra TaskPilot. Creați întâi unul (manage.py "
                "createsuperuser) sau rulați cu --fara-cont-local."
            )

        if not opts["aplica"]:
            self.stdout.write(self.style.WARNING("\nNu s-a schimbat nimic. Pentru transformare: --aplica"))
            return
        if not plan:
            self.stdout.write("\nNimic de transformat.")
            return

        from apps.jurnal.jurnal import Actiune, Modul, activitate

        with transaction.atomic():
            for user, tinta, cont in plan:
                vechi = user.username
                user.username = tinta
                user.set_unusable_password()
                for camp, valoare in (
                    ("first_name", cont.prenume),
                    ("last_name", cont.nume),
                    ("email", cont.email),
                ):
                    if valoare and not getattr(user, camp):
                        setattr(user, camp, valoare)
                user.save()
                profil = getattr(user, "profile", None)
                if cont.email and profil is not None and not profil.email_to:
                    profil.email_to = cont.email
                    profil.save(update_fields=["email_to"])
                activitate(
                    Modul.ADMINISTRARE,
                    Actiune.MODIFICARE,
                    f"Contul {tinta}",
                    text=f"Transformat din contul local „{vechi}” în cont de domeniu (fără parolă locală).",
                    utilizator="converteste_conturi_ad",
                )
        self.stdout.write(
            self.style.SUCCESS(f"\nTransformate: {len(plan)} conturi. Se autentifică cu nume@sufix.")
        )
