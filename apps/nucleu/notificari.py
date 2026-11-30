"""
Coada comună de notificări prin email.

Modelele de notificare ale modulelor (mementouri de sarcini, notificări de
clasificări) au aceleași câmpuri: status, send_at, attempts, last_error,
sent_at, updated_at și aceleași stări (PENDING/PROCESSING/SENT/FAILED/CANCELED).
Funcția de aici le procesează pe toate la fel.
"""

import logging
from collections.abc import Callable

from django.conf import settings
from django.db import transaction
from django.utils import timezone

log = logging.getLogger(__name__)

LOT_MAXIM = 25


def proceseaza_coada(model, trimite: Callable, related: list[str]) -> int:
    """
    Trimite notificările scadente ale unui model. Întoarce câte au fost preluate.

    - rândurile blocate în PROCESSING (worker oprit în timpul trimiterii) se reiau;
    - la eroare: reîncercare după REMINDER_RETRY_MINUTES, apoi FAILED după
      REMINDER_MAX_ATTEMPTS încercări;
    - un rând anulat între timp nu este readus la viață de worker;
    - un email plecat este marcat SENT în orice caz, ca să nu fie retrimis.
    """
    S = model.Status
    now = timezone.now()

    model.objects.filter(
        status=S.PROCESSING,
        updated_at__lt=now - timezone.timedelta(minutes=settings.REMINDER_PROCESSING_TIMEOUT_MINUTES),
    ).update(
        status=S.PENDING,
        send_at=now,
        last_error="Reluat automat după blocare/oprire worker.",
        updated_at=now,
    )

    lot = list(
        model.objects.filter(status=S.PENDING, send_at__lte=now)
        .order_by("send_at")
        .values_list("id", flat=True)[:LOT_MAXIM]
    )

    for notif_id in lot:
        with transaction.atomic():
            locked = model.objects.select_for_update().select_related(*related).get(id=notif_id)
            if locked.status != S.PENDING:
                continue
            locked.status = S.PROCESSING
            locked.save(update_fields=["status", "updated_at"])

        try:
            trimite(locked)
        except Exception as ex:
            attempts = locked.attempts + 1
            log.warning("%s %s netrimisă (încercarea %s): %s", model.__name__, locked.id, attempts, ex)
            fields = {"attempts": attempts, "last_error": str(ex), "updated_at": timezone.now()}
            if attempts >= settings.REMINDER_MAX_ATTEMPTS:
                log.error(
                    "%s %s nu a putut fi trimisă după %s încercări: %s",
                    model.__name__,
                    locked.id,
                    attempts,
                    ex,
                )
                fields["status"] = S.FAILED
            else:
                fields["status"] = S.PENDING
                fields["send_at"] = timezone.now() + timezone.timedelta(
                    minutes=settings.REMINDER_RETRY_MINUTES
                )
            model.objects.filter(id=locked.id, status=S.PROCESSING).update(**fields)
        else:
            log.info("%s %s trimisă.", model._meta.verbose_name.capitalize(), locked.id)
            sent = timezone.now()
            model.objects.filter(id=locked.id).update(
                status=S.SENT,
                sent_at=sent,
                last_error="",
                updated_at=sent,
            )

    return len(lot)
