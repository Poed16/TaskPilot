"""
Diagnostic pentru autentificarea cu contul de domeniu (Active Directory), pas cu pas:
configurarea, numele controlerelor (DNS), portul, certificatul (LDAPS), parola și contul
TaskPilot care ar fi folosit. Nu creează și nu modifică nimic.

    manage.py test_ad ion.popescu
"""

import getpass
import socket
import ssl

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from apps.nucleu import active_directory as ad


class Command(BaseCommand):
    help = "Verifică autentificarea cu contul de domeniu (Active Directory), pas cu pas."

    def add_arguments(self, parser):
        parser.add_argument(
            "utilizator", help="contul de domeniu, cum se scrie la autentificare (ex. nume@exemplu.ro)"
        )

    def ok(self, text):
        self.stdout.write(self.style.SUCCESS(f"  OK  {text}"))

    def eroare(self, text):
        self.stdout.write(self.style.ERROR(f"  !!  {text}"))

    def info(self, text):
        self.stdout.write(f"      {text}")

    def handle(self, *args, **opts):
        self.stdout.write("1. Configurare (.env)")
        self.info(f"AD_ACTIV={settings.AD_ACTIV}  AD_DOMENIU={settings.AD_DOMENIU!r}")
        self.info(f"AD_SERVERE={settings.AD_SERVERE}  AD_PORT={settings.AD_PORT}  AD_SSL={settings.AD_SSL}")
        self.info(
            f"AD_VERIFICA_CERTIFICAT={settings.AD_VERIFICA_CERTIFICAT}  AD_TIMEOUT={settings.AD_TIMEOUT}s"
        )
        if not (settings.AD_DOMENIU and settings.AD_SERVERE):
            raise CommandError("Completați AD_DOMENIU și AD_SERVERE în .env.")
        if not settings.AD_ACTIV:
            self.info("AD_ACTIV=0: testul merge, dar autentificarea din pagină nu folosește domeniul.")
        ident = ad.identitate(opts["utilizator"])
        if ident is None:
            raise CommandError(
                f"„{opts['utilizator']}” nu este un cont de domeniu; sufixe acceptate: {', '.join(ad.sufixe())} "
                "(AD_SUFIXE_UPN în .env)."
            )
        sam = ident.upn if ident.cu_sufix else ident.nume
        self.info(f"Legare cu: {ident.upn}  (căutare în {ad.dn_domeniu()})")

        self.stdout.write("2. Controlerele de domeniu")
        raspunde = False
        for gazda in settings.AD_SERVERE:
            raspunde |= self._server(gazda)
        if not raspunde:
            raise CommandError(
                "Niciun controler de domeniu nu răspunde; verificați numele, rețeaua și portul."
            )

        self.stdout.write("3. Parola și contul")
        parola = getpass.getpass(f"   Parola pentru {sam}: ")
        try:
            rezultat = ad.verifica(sam, parola)
        except ad.EroareAD as e:
            raise CommandError(f"Controlerul nu a putut verifica parola: {e}") from e
        if rezultat.cont is None:
            self.eroare(rezultat.motiv or "Parola sau contul nu sunt corecte.")
            return
        cont = rezultat.cont
        self.ok(f"Parola este corectă. În AD: {cont.prenume} {cont.nume} <{cont.email or 'fără email'}>")
        if not cont.activ:
            self.eroare("Contul este dezactivat în AD: autentificarea va fi refuzată.")

        self.stdout.write("4. Contul TaskPilot")
        candidati = dict.fromkeys(
            c for c in (ident.upn if ident.cu_sufix else "", ident.nume, cont.utilizator) if c
        )
        user = next(
            (u for c in candidati if (u := User.objects.filter(username__iexact=c).first()) is not None), None
        )
        if user is None:
            nou = ident.upn if ident.cu_sufix else cont.utilizator
            self.ok(f"Nu există încă: la prima autentificare se creează contul „{nou}”.")
        elif ad.doar_local(user):
            self.eroare(f"„{user.username}” este superuser cu parolă locală: se autentifică doar cu ea.")
        elif not user.is_active:
            self.eroare(f"„{user.username}” este Inactiv în TaskPilot: autentificarea va fi refuzată.")
        else:
            self.ok(f"Se folosește contul existent „{user.username}” (drepturile lui rămân).")

    def _server(self, gazda: str) -> bool:
        self.info(f"{gazda}:{settings.AD_PORT}")
        try:
            adrese = sorted(
                {a[4][0] for a in socket.getaddrinfo(gazda, settings.AD_PORT, type=socket.SOCK_STREAM)}
            )
            self.ok(f"DNS: {', '.join(adrese)}")
        except OSError as e:
            self.eroare(
                f"DNS: numele nu se rezolvă ({e}). Folosiți numele complet (ex. {gazda}.{settings.AD_DOMENIU})."
            )
            return False
        try:
            sock = socket.create_connection((gazda, settings.AD_PORT), timeout=settings.AD_TIMEOUT)
        except OSError as e:
            self.eroare(f"Portul {settings.AD_PORT} nu răspunde ({e}).")
            return False
        with sock:
            self.ok(f"Portul {settings.AD_PORT} răspunde.")
            if not settings.AD_SSL:
                self.info("Fără LDAPS: mulți controlere refuză parola necriptată (politica „LDAP signing”).")
                return True
            context = ssl.create_default_context()  # autoritățile de certificare din Windows
            try:
                with context.wrap_socket(sock, server_hostname=gazda) as tls:
                    cert = tls.getpeercert()
                    subiect = dict(x[0] for x in cert.get("subject", ()))
                    emitent = dict(x[0] for x in cert.get("issuer", ()))
                    self.ok(
                        f"Certificat valid: {subiect.get('commonName', '?')}, emis de "
                        f"{emitent.get('commonName', '?')}, până la {cert.get('notAfter', '?')}"
                    )
            except ssl.SSLCertVerificationError as e:
                self.eroare(f"Certificatul nu poate fi verificat: {e.verify_message}.")
                self.info(
                    "Folosiți numele din certificat (de obicei numele complet al controlerului) sau "
                    "importați autoritatea de certificare a domeniului în Windows; doar pentru teste: "
                    "AD_VERIFICA_CERTIFICAT=0."
                )
                return not settings.AD_VERIFICA_CERTIFICAT
            except (ssl.SSLError, OSError) as e:
                self.eroare(f"LDAPS nu funcționează: {e}")
                return False
        return True
