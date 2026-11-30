"""Trimiterea notificărilor de expirare a clasificărilor (apelată de worker)."""

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from apps.nucleu.notificari import proceseaza_coada
from apps.nucleu.utils import email_for_user

from .models import NotificareClasificare, NotificareExpirare, NotificarePersoanaClasificare


def _data(value) -> str:
    return value.strftime("%d.%m.%Y") if value else "-"


def _zile(n: int) -> str:
    return f"{n} {'zi' if n == 1 else 'zile'}"


def _detalii_clasificare(clasificare) -> list[str]:
    persoana = clasificare.persoana
    return [
        f"- Unitate: {persoana.unitate.denumire}",
        f"- Persoană: {persoana.nume_afisat}",
        f"- Funcție: {persoana.functie or '-'}",
        f"- Număr certificat: {clasificare.numar_certificat or '-'}",
        f"- Specialitate deținută: {clasificare.specialitatea_detinuta or '-'}",
        f"- Clasă deținută: {clasificare.clasa_detinuta_data or '-'}",
        f"- Valabil până la: {_data(clasificare.data_expirare)}",
    ]


def trimite_catre_superior(notif: NotificareClasificare) -> None:
    to_email = email_for_user(notif.user)
    if not to_email:
        raise RuntimeError("Superiorul nu are adresă de email configurată.")

    body = "\n".join(
        [
            f"Bună, {notif.user.username},",
            "",
            "O clasificare din evidența unității se apropie de expirare:",
            *_detalii_clasificare(notif.clasificare),
            "",
            "— TaskPilot",
        ]
    )
    send_mail(
        f"TaskPilot: clasificare expiră în {_zile(notif.zile_inainte)}",
        body,
        settings.DEFAULT_FROM_EMAIL,
        [to_email],
        fail_silently=False,
    )


def trimite_catre_persoana(notif: NotificarePersoanaClasificare) -> None:
    to_email = (notif.email_destinatar or "").strip()
    if not to_email:
        raise RuntimeError("Persoana nu are adresă de email configurată.")

    body = "\n".join(
        [
            f"Bună, {notif.persoana.nume_afisat},",
            "",
            "O clasificare din evidența dumneavoastră se apropie de expirare:",
            *_detalii_clasificare(notif.clasificare),
            "",
            "Vă rugăm să verificați situația clasificării înainte de expirare.",
            "",
            "— TaskPilot",
        ]
    )
    send_mail(
        f"TaskPilot: clasificarea dvs. expiră în {_zile(notif.zile_inainte)}",
        body,
        settings.DEFAULT_FROM_EMAIL,
        [to_email],
        fail_silently=False,
    )


def _ramase(data) -> str:
    zile = (data - timezone.localdate()).days
    if zile < 0:
        return "a expirat"
    if zile == 0:
        return "expiră astăzi"
    return f"expiră în {_zile(zile)}"


def trimite_expirare(notif: NotificareExpirare) -> None:
    """Email pentru una dintre datele urmărite (certificat, probă teoretică, probă practică)."""
    to_email = (notif.email_destinatar or "").strip()
    if not to_email:
        raise RuntimeError("Destinatarul nu are adresă de email configurată.")

    persoana = notif.persoana
    ce = notif.get_tip_display()
    detalii = [
        f"- Unitate: {persoana.unitate.denumire}",
        f"- Persoană: {persoana.nume_afisat}",
        f"- Funcție: {persoana.functie or '-'}",
    ]
    if notif.clasificare_id:
        c = notif.clasificare
        detalii += [
            f"- Număr certificat: {c.numar_certificat or '-'}",
            f"- Specialitate deținută: {c.specialitatea_detinuta or '-'}",
            f"- Clasă deținută: {c.clasa_detinuta_data or '-'}",
        ]
    detalii.append(f"- {ce}: {_data(notif.data_expirare)}")

    if notif.user_id:
        salut = f"Bună, {notif.user.username},"
        intro = f"În evidența unității, {ce.lower()} pentru {persoana.nume_afisat} {_ramase(notif.data_expirare)}:"
        subiect = f"TaskPilot: {persoana.nume_afisat} - {ce.lower()} {_ramase(notif.data_expirare)}"
        final = []
    else:
        salut = f"Bună, {persoana.nume_afisat},"
        intro = f"{ce} {_ramase(notif.data_expirare)}:"
        subiect = f"TaskPilot: {ce.lower()} {_ramase(notif.data_expirare)}"
        final = ["Vă rugăm să vă ocupați de reînnoire înainte de expirare.", ""]

    send_mail(
        subiect,
        "\n".join([salut, "", intro, *detalii, "", *final, "— TaskPilot"]),
        settings.DEFAULT_FROM_EMAIL,
        [to_email],
        fail_silently=False,
    )


def proceseaza_notificari_clasificari() -> int:
    """
    Trimite notificările scadente. Întoarce câte au fost preluate.

    Cozile vechi (doar certificatul, înainte de 1.2.0) nu mai primesc rânduri noi;
    se procesează în continuare doar ca să se golească.
    """
    pers = ["clasificare", "clasificare__persoana", "clasificare__persoana__unitate"]
    return (
        proceseaza_coada(
            NotificareExpirare,
            trimite_expirare,
            ["persoana", "persoana__unitate", "clasificare", "user"],
        )
        + proceseaza_coada(NotificareClasificare, trimite_catre_superior, ["user", "user__profile", *pers])
        + proceseaza_coada(NotificarePersoanaClasificare, trimite_catre_persoana, ["persoana", *pers])
    )
