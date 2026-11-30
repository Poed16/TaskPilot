from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.nucleu.utils import email_for_user

from .models import Notification, Task


def _compute_send_at_for_user(task: Task, user) -> timezone.datetime | None:
    if not task.due_at:
        return None

    # dacă task-ul are reminder_minutes setat, îl folosim pentru toți
    if task.reminder_minutes is not None:
        lead = int(task.reminder_minutes)
    else:
        prof = getattr(user, "profile", None)
        lead = int(getattr(prof, "default_reminder_minutes", 15))

    return task.due_at - timezone.timedelta(minutes=lead)


def task_recipients(task: Task) -> list:
    """Participanții activi: owner, utilizatori partajați direct, membrii grupurilor active."""
    recipients = [task.user, *list(task.shared_with.all())]
    for group_share in task.group_shares.filter(group__active=True).select_related("group"):
        recipients.extend(
            membership.user
            for membership in group_share.group.memberships.select_related("user", "user__profile")
        )
    # Același utilizator poate fi owner, partajat direct și membru în mai multe grupuri.
    unique = {u.id: u for u in recipients}
    return [u for u in unique.values() if u.is_active]


def reschedule_notification(task: Task) -> None:
    """
    Reprogramează mementourile pentru TOȚI participanții activi ai sarcinii.

    Reguli:
    - mementourile în așteptare (PENDING) se anulează și se recreează;
    - un memento aflat chiar acum în trimitere (PROCESSING) nu se atinge:
      worker-ul îl duce la capăt, iar pentru acel utilizator nu creăm altul;
    - un utilizator care a primit deja mementoul după momentul calculat
      nu îl mai primește încă o dată (indiferent dacă trimiterea a avut loc
      la prima încercare sau după reîncercări).
    """
    recipients = task_recipients(task)

    with transaction.atomic():
        Notification.objects.select_for_update().filter(
            task=task,
            status=Notification.Status.PENDING,
        ).update(status=Notification.Status.CANCELED, updated_at=timezone.now())

        # fără scadență, închisă sau cu scadența deja trecută -> doar anulăm și ieșim
        # (un memento după termen nu mai ajută; editarea unei sarcini vechi nu trimite emailuri)
        if not task.due_at or task.due_at <= timezone.now():
            return
        if task.status in [Task.Status.DONE, Task.Status.CANCELED]:
            return

        in_progress = set(
            Notification.objects.filter(task=task, status=Notification.Status.PROCESSING).values_list(
                "user_id", flat=True
            )
        )
        last_sent = {}
        for user_id, sent_at in (
            Notification.objects.filter(task=task, status=Notification.Status.SENT)
            .exclude(sent_at__isnull=True)
            .values_list("user_id", "sent_at")
        ):
            if user_id not in last_sent or sent_at > last_sent[user_id]:
                last_sent[user_id] = sent_at

        for u in recipients:
            if u.id in in_progress:
                continue
            if not email_for_user(u):
                # nu are email setat nicăieri -> nu programăm
                # (se reprogramează automat când își adaugă adresa)
                continue

            send_at = _compute_send_at_for_user(task, u)
            if not send_at:
                continue
            # Deja anunțat pentru acest termen: mementoul a plecat la sau după momentul calculat.
            if u.id in last_sent and last_sent[u.id] >= send_at:
                continue

            Notification.objects.create(
                user=u,
                task=task,
                send_at=send_at,
                status=Notification.Status.PENDING,
            )


def reschedule_for_user(user) -> int:
    """
    Reprogramează sarcinile la care participă un utilizator, după ce i s-au
    schimbat datele de notificare (email, minute implicite, cont activ/inactiv).

    Atinge doar sarcinile deschise cu scadența în viitor și pe cele care au
    deja un memento în așteptare pentru el, ca să nu trimită dintr-odată
    mementouri pentru sarcini vechi, depășite.
    """
    now = timezone.now()
    participates = Q(user=user) | Q(shares__user=user) | Q(group_shares__group__memberships__user=user)
    relevant = Q(status=Task.Status.OPEN, due_at__gte=now) | Q(
        notifications__user=user, notifications__status=Notification.Status.PENDING
    )
    # subinterogare, nu listă: SQL Server acceptă max. 2100 parametri
    task_ids = Task.objects.filter(participates).filter(relevant).values("id")
    count = 0
    for task in Task.objects.filter(id__in=task_ids).select_related("user", "user__profile"):
        reschedule_notification(task)
        count += 1
    return count
