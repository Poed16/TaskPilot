"""Trimiterea mementourilor de sarcini (apelată de worker-ul de notificări)."""

from django.conf import settings
from django.core.mail import EmailMessage, get_connection, send_mail
from django.utils import timezone

from apps.nucleu.notificari import proceseaza_coada
from apps.nucleu.utils import email_for_user

from .models import Notification

SUBIECT_IMPLICIT = "Memento: {title} (scadență {due_at})"
CORP_IMPLICIT = (
    "Bună, {username},\n\n"
    "Ai un memento pentru o sarcină:\n"
    "- Titlu: {title}\n"
    "- Scadență: {due_at}\n\n"
    "Descriere:\n{description}\n\n\n"
    "TaskPilot - managerul dumneavoastra de task-uri\n"
)


def _completeaza(sablon: str, date: dict) -> str:
    """
    Înlocuiește doar câmpurile cunoscute ({title}, {due_at} ...).
    Nu folosim str.format pe textul scris de utilizator: acolo o acoladă
    rătăcită strica mesajul, iar {x.atribut} ar fi putut citi date interne.
    """
    for cheie, valoare in date.items():
        sablon = sablon.replace("{" + cheie + "}", str(valoare))
    return sablon


def trimite_memento(notif: Notification) -> None:
    task = notif.task
    profile = getattr(notif.user, "profile", None)

    to_email = email_for_user(notif.user)
    if not to_email:
        raise RuntimeError("Lipsește email-ul (nici în Setări, nici pe contul utilizatorului).")

    due_local = timezone.localtime(task.due_at).strftime("%d.%m.%Y %H:%M") if task.due_at else "-"
    date = {
        "username": notif.user.username,
        "title": task.title,
        "due_at": due_local,
        "description": task.description or "-",
    }
    subiect = (getattr(profile, "email_subject_template", "") or "").strip() or SUBIECT_IMPLICIT
    corp = (getattr(profile, "email_body_template", "") or "").strip() or CORP_IMPLICIT

    # Subiectul unui email nu poate conține rânduri noi.
    subiect = " ".join(_completeaza(subiect, date).split())
    send_mail(subiect, _completeaza(corp, date), settings.DEFAULT_FROM_EMAIL, [to_email], fail_silently=False)


def proceseaza_mementouri() -> int:
    """Trimite mementourile scadente. Întoarce câte au fost preluate."""
    return proceseaza_coada(Notification, trimite_memento, ["task", "user", "user__profile"])


def anunta_partajarea(task, destinatari, autor, grup=None) -> int:
    """
    Anunță prin email utilizatorii cu care tocmai s-a partajat o sarcină (direct sau
    prin grupul `grup`). Doar cei activi, cu email, care au lăsat bifată setarea
    „Notifică-mă atunci când cineva partajează o sarcină cu mine”; nu și autorul sau
    owner-ul. Trimiterea este „dacă se poate”: o problemă cu serverul de email nu
    oprește partajarea. Întoarce câte emailuri au fost pregătite.
    """
    scadenta = timezone.localtime(task.due_at).strftime("%d.%m.%Y %H:%M") if task.due_at else "-"
    mesaje, vazuti = [], set()
    for user in destinatari:
        if user.id in vazuti or user.id in (autor.id, task.user_id) or not user.is_active:
            continue
        vazuti.add(user.id)
        profil = getattr(user, "profile", None)
        adresa = email_for_user(user)
        if not adresa or (profil is not None and not profil.notifica_partajare):
            continue
        prin = f" prin grupul „{grup.name}”" if grup else ""
        corp = "\n".join(
            [
                f"Bună, {user.username},",
                "",
                f"{autor.username} a partajat cu tine{prin} o sarcină:",
                f"- Titlu: {task.title}",
                f"- Scadență: {scadenta}",
                f"- Owner: {task.user.username}",
                "",
                "Descriere:",
                task.description or "-",
                "",
                "O găsești în TaskPilot, la „Sarcini comune”.",
                "",
                "Nu mai vrei aceste emailuri? Debifează opțiunea din Setări.",
                "",
                "— TaskPilot",
            ]
        )
        mesaje.append(
            EmailMessage(
                f"TaskPilot: {autor.username} a partajat cu tine „{task.title}”",
                corp,
                settings.DEFAULT_FROM_EMAIL,
                [adresa],
            )
        )
    if mesaje:
        # o singură conexiune SMTP pentru toți (ex. un grup mare)
        get_connection(fail_silently=True).send_messages(mesaje)
    return len(mesaje)
