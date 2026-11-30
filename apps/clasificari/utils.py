from django.db import transaction
from django.utils import timezone

from apps.nucleu.utils import email_for_user


def persoana_activa(person) -> bool:
    """
    O persoană e considerată inactivă doar dacă are un cont TaskPilot asociat
    și acel cont este dezactivat. Persoanele fără cont rămân active.
    """
    user = getattr(person, "utilizator", None)
    return user is None or user.is_active


def email_for_person(person) -> str:
    direct = (getattr(person, "email_notificari", "") or "").strip()
    if direct:
        return direct
    user = getattr(person, "utilizator", None)
    if user and user.is_active:
        return email_for_user(user)
    return ""


def ancestor_unit_ids(unitate) -> list:
    """Unitatea și toate unitățile de deasupra ei (superiorii lor primesc notificări)."""
    ids, seen, current = [], set(), unitate
    while current and current.id not in seen:
        seen.add(current.id)
        ids.append(current.id)
        current = current.parinte if current.parinte_id else None
    return ids


def superiori_persoana(persoana) -> list:
    """Cine primește notificările de expirare pentru persoană (pe lângă ea): rolurile cu
    „Primește notificările” pe unitatea ei sau deasupra, direct sau prin grup activ."""
    from .drepturi import utilizatori_notificati

    return utilizatori_notificati(persoana.unitate)


def termene_persoana(persoana) -> list:
    """Datele urmărite: [(tip, clasificare_id sau None, data_expirare)]."""
    from .models import NotificareExpirare

    Tip = NotificareExpirare.Tip
    termene = [
        (Tip.CERTIFICAT, c_id, data)
        for c_id, data in persoana.clasificari.order_by("id").values_list("id", "data_expirare")
        if data
    ]
    if persoana.valabilitate_proba_teoretica:
        termene.append((Tip.PROBA_TEORETICA, None, persoana.valabilitate_proba_teoretica))
    if persoana.valabilitate_proba_practica:
        termene.append((Tip.PROBA_PRACTICA, None, persoana.valabilitate_proba_practica))
    return termene


def reprogrameaza_notificari_persoana(persoana_id) -> None:
    """
    Programează notificările de expirare ale unei persoane din evidență.

    Pentru fiecare dată urmărită (valabilitatea certificatului, a probei
    teoretice, a probei practice) pleacă un email către persoană și câte unul
    către fiecare superior al unității, cu „Notificare cu câte zile înainte”
    zile înainte (implicit 60), la ora 08:00.

    - Data intră în fereastră după ce momentul a trecut (ex. o dată introdusă
      târziu): emailul pleacă imediat, dacă data nu a expirat deja.
    - Pentru aceeași dată nu se trimite de două ori (rândul SENT rămâne);
      o dată nouă (ex. certificat reînnoit) programează din nou.
    - Contul persoanei dezactivat sau persoana ștearsă -> nimic de trimis.
    - O reîncercare programată (eroare SMTP) își păstrează momentul.
    """
    from datetime import datetime, time, timedelta

    from .models import NotificareExpirare, PersoanaUnitate

    S = NotificareExpirare.Status
    now = timezone.now()
    azi = timezone.localdate()

    with transaction.atomic():
        # blocarea persoanei serializează reprogramările ei (fără rânduri dublate)
        persoana = (
            PersoanaUnitate.objects.select_for_update()
            .select_related("unitate", "utilizator")
            .filter(pk=persoana_id)
            .first()
        )
        if persoana is None:
            return

        zile = int(persoana.zile_notificare_expirare or 0)
        destinatari = []  # (user_id sau None pentru persoană, email)
        if persoana_activa(persoana):
            email_persoana = email_for_person(persoana)
            if email_persoana:
                destinatari.append((None, email_persoana))
            for user in superiori_persoana(persoana):
                email = email_for_user(user)
                if email and email.lower() != email_persoana.lower():
                    destinatari.append((user.id, email))

        existente = {}
        for rand in NotificareExpirare.objects.filter(persoana=persoana).order_by("id"):
            existente[(rand.tip, rand.clasificare_id, rand.user_id)] = rand  # ultimul rând pe cheie

        dorite = set()
        for tip, clasificare_id, data in termene_persoana(persoana):
            if data < azi:
                continue  # deja expirată: nu mai are rost un avertisment
            planificat = timezone.make_aware(
                datetime.combine(data - timedelta(days=zile), time(hour=8)), timezone.get_current_timezone()
            )
            for user_id, email in destinatari:
                cheie = (tip, clasificare_id, user_id)
                dorite.add(cheie)
                rand = existente.get(cheie)
                if rand and rand.data_expirare == data and rand.status in (S.SENT, S.FAILED, S.PROCESSING):
                    continue  # deja trimisă (sau în curs) pentru această dată
                send_at = max(planificat, now)
                attempts = 0
                if rand and rand.status == S.PENDING and rand.data_expirare == data and rand.attempts:
                    send_at, attempts = rand.send_at, rand.attempts  # reîncercare deja programată
                valori = {
                    "data_expirare": data,
                    "email_destinatar": email,
                    "zile_inainte": zile,
                    "send_at": send_at,
                    "status": S.PENDING,
                    "attempts": attempts,
                    "last_error": "" if not attempts else rand.last_error,
                    "sent_at": None,
                }
                if rand:
                    NotificareExpirare.objects.filter(pk=rand.pk).update(**valori, updated_at=now)
                else:
                    NotificareExpirare.objects.create(
                        persoana=persoana, tip=tip, clasificare_id=clasificare_id, user_id=user_id, **valori
                    )

        # ce nu mai e dorit (dată ștearsă/expirată, destinatar fără drept sau fără email) se anulează
        de_anulat = [r.pk for c, r in existente.items() if c not in dorite and r.status == S.PENDING]
        if de_anulat:
            NotificareExpirare.objects.filter(pk__in=de_anulat, status=S.PENDING).update(
                status=S.CANCELED, updated_at=now
            )


def all_descendant_unit_ids(unit_id) -> set:
    """Unitatea plus toate subunitățile ei (inclusiv inactive), ca la urcarea spre superiori."""
    from apps.nucleu.models import UnitateMilitara

    ids = {unit_id}
    frontier = [unit_id]
    while frontier:
        children = [
            x
            for x in UnitateMilitara.objects.filter(parinte_id__in=frontier).values_list("id", flat=True)
            if x not in ids
        ]
        ids.update(children)
        frontier = children
    return ids


def reschedule_for_units(unit_ids) -> int:
    """Reprogramează notificările persoanelor din unitățile date."""
    from .models import PersoanaUnitate

    ids = list(PersoanaUnitate.objects.filter(unitate_id__in=list(unit_ids)).values_list("id", flat=True))
    for persoana_id in ids:
        reprogrameaza_notificari_persoana(persoana_id)
    return len(ids)


def reschedule_for_user(user) -> int:
    """
    După schimbarea datelor de notificare ale unui utilizator: reprogramează
    persoanele din unitățile pentru care primește notificări (direct sau prin
    grup), plus persoanele din evidență legate de contul lui.
    """
    from .drepturi import unitati_notificate_pentru
    from .models import PersoanaUnitate

    unit_ids = unitati_notificate_pentru(user)
    count = reschedule_for_units(unit_ids)

    # Emailul sau starea contului (activ/dezactivat) schimbă notificările persoanei.
    for persoana_id in (
        PersoanaUnitate.objects.filter(utilizator=user)
        .exclude(unitate_id__in=unit_ids)
        .values_list("id", flat=True)
    ):
        reprogrameaza_notificari_persoana(persoana_id)
        count += 1
    return count


def reprogrameaza_toate() -> int:
    """Toate persoanele din evidență (după instalare/actualizare)."""
    from .models import PersoanaUnitate

    ids = list(PersoanaUnitate.objects.order_by("id").values_list("id", flat=True))
    for persoana_id in ids:
        reprogrameaza_notificari_persoana(persoana_id)
    return len(ids)


def sincronizeaza_persoana(persoana_id) -> None:
    """
    Câmpurile persoanei care decurg din certificatele ei: „Data susținere probă teoretică”
    = data clasei, când clasa deținută este ATESTAT (altfel nu se atinge); valabilitatea probei
    se completează implicit (data + 4 ani), dacă lipsea sau era cea implicită a datei vechi.

    Scrie direct în baza de date (update), fără semnale; notificările se
    reprogramează imediat după (semnalele certificatului).
    """
    from .evidenta import ANI_PROBA_TEORETICA, este_atestat, imparte_clasa, valabilitate_proba
    from .models import Clasificare, PersoanaUnitate

    certificate = list(
        Clasificare.objects.filter(persoana_id=persoana_id).values_list(
            "data_expirare", "clasa_detinuta_data"
        )
    )
    campuri = {}
    date_atestat = [imparte_clasa(c)[1] for _, c in certificate if este_atestat(c)]
    date_atestat = [d for d in date_atestat if d]
    if date_atestat:
        data_noua = max(date_atestat)
        data_veche, valabilitate_veche = PersoanaUnitate.objects.filter(id=persoana_id).values_list(
            "data_sustinere_proba_teoretica", "valabilitate_proba_teoretica"
        )[0]
        campuri["data_sustinere_proba_teoretica"] = data_noua
        campuri["valabilitate_proba_teoretica"] = valabilitate_proba(
            data_noua, valabilitate_veche, data_veche, valabilitate_veche, ANI_PROBA_TEORETICA
        )
    if campuri:
        PersoanaUnitate.objects.filter(id=persoana_id).update(**campuri)
