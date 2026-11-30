"""Autentificările ajung în jurnalul de activitate."""

from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .jurnal import Actiune, Modul, activitate


@receiver(user_logged_in, dispatch_uid="jurnal_autentificare")
def la_autentificare(sender, request, user, **kwargs):
    activitate(Modul.AUTENTIFICARE, Actiune.AUTENTIFICARE, request=request, user=user)


@receiver(user_logged_out, dispatch_uid="jurnal_delogare")
def la_delogare(sender, request, user, **kwargs):
    if user is not None:
        activitate(Modul.AUTENTIFICARE, Actiune.DELOGARE, request=request, user=user)


@receiver(user_login_failed, dispatch_uid="jurnal_autentificare_esuata")
def la_autentificare_esuata(sender, credentials, request=None, **kwargs):
    activitate(
        Modul.AUTENTIFICARE,
        Actiune.AUTENTIFICARE_ESUATA,
        text="Utilizator sau parolă incorecte.",
        request=request,
        utilizator=str(credentials.get("username", ""))[:150],
    )
