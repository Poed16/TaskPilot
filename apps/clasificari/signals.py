from django.db.models.signals import m2m_changed, post_delete, post_save, pre_save
from django.dispatch import receiver

from apps.nucleu.models import UnitateMilitara
from apps.nucleu.signals import date_notificare_modificate

from .models import AccesGrupUnitate, AccesUnitate, Clasificare, GrupEvidenta, PersoanaUnitate, RolEvidenta


@receiver(post_save, sender=Clasificare)
def schedule_classification_notifications(sender, instance, **kwargs):
    from .utils import reprogrameaza_notificari_persoana, sincronizeaza_persoana

    sincronizeaza_persoana(instance.persoana_id)
    reprogrameaza_notificari_persoana(instance.persoana_id)


@receiver(post_delete, sender=Clasificare)
def sync_person_on_classification_delete(sender, instance, origin=None, **kwargs):
    # Doar la ștergerea directă a certificatului. În cascadă (ștergerea persoanei sau a
    # unității) persoana dispare oricum; reprogramarea ei în mijlocul cascadei ar crea
    # notificări pentru o persoană aflată chiar atunci în curs de ștergere.
    if origin is not None and getattr(origin, "model", type(origin)) is not Clasificare:
        return
    from .utils import reprogrameaza_notificari_persoana, sincronizeaza_persoana

    sincronizeaza_persoana(instance.persoana_id)
    reprogrameaza_notificari_persoana(instance.persoana_id)


def _refresh_unit_and_subunits(unitate_id):
    # Un superior primește notificări pentru unitatea lui și pentru toate subunitățile.
    from .utils import all_descendant_unit_ids, reschedule_for_units

    reschedule_for_units(all_descendant_unit_ids(unitate_id))


@receiver(post_save, sender=AccesUnitate)
def refresh_unit_classification_notifications_on_access_save(sender, instance, **kwargs):
    _refresh_unit_and_subunits(instance.unitate_id)


@receiver(post_delete, sender=AccesUnitate)
def refresh_unit_classification_notifications_on_access_delete(sender, instance, origin=None, **kwargs):
    # Doar când permisiunea e ștearsă direct. La ștergerea în cascadă a unui
    # utilizator sau a unei unități, notificările lor dispar oricum, iar
    # reprogramarea în mijlocul cascadei ar crea rânduri noi pentru
    # clasificări aflate chiar atunci în curs de ștergere.
    if origin is not None and getattr(origin, "model", type(origin)) is not AccesUnitate:
        return
    _refresh_unit_and_subunits(instance.unitate_id)


@receiver(post_save, sender=PersoanaUnitate)
def refresh_person_classification_notifications(sender, instance, **kwargs):
    # Datele probelor, unitatea (alți superiori), starea contului, emailul sau
    # numărul de zile schimbă notificările persoanei.
    from .utils import reprogrameaza_notificari_persoana

    reprogrameaza_notificari_persoana(instance.pk)


@receiver(post_save, sender=AccesGrupUnitate)
def reprogrameaza_la_salvarea_accesului_de_grup(sender, instance, **kwargs):
    _refresh_unit_and_subunits(instance.unitate_id)


@receiver(post_delete, sender=AccesGrupUnitate)
def reprogrameaza_la_stergerea_accesului_de_grup(sender, instance, origin=None, **kwargs):
    # ca la permisiunile utilizatorilor: doar la ștergerea directă, nu în cascadă
    if origin is not None and getattr(origin, "model", type(origin)) is not AccesGrupUnitate:
        return
    _refresh_unit_and_subunits(instance.unitate_id)


def _refresh_grup(grup_id):
    for unitate_id in AccesGrupUnitate.objects.filter(grup_id=grup_id).values_list("unitate_id", flat=True):
        _refresh_unit_and_subunits(unitate_id)


@receiver(m2m_changed, sender=GrupEvidenta.membri.through)
def reprogrameaza_la_schimbarea_membrilor(sender, instance, action, reverse, pk_set, **kwargs):
    # membri adăugați / scoși dintr-un grup cu roluri: alți destinatari pentru notificări
    if action not in ("post_add", "post_remove", "post_clear"):
        return
    if not reverse:
        _refresh_grup(instance.pk)
    else:  # din partea utilizatorului (user.grupuri_evidenta.add(...))
        for grup_id in pk_set or GrupEvidenta.objects.values_list("id", flat=True):
            _refresh_grup(grup_id)


@receiver(post_save, sender=GrupEvidenta)
def reprogrameaza_la_activarea_grupului(sender, instance, created, **kwargs):
    if not created:
        _refresh_grup(instance.pk)


@receiver(pre_save, sender=RolEvidenta)
def retine_notificarile_rolului(sender, instance, **kwargs):
    instance._tp_notificari_vechi = (
        RolEvidenta.objects.filter(pk=instance.pk).values_list("primeste_notificari", flat=True).first()
        if instance.pk
        else None
    )


@receiver(post_save, sender=RolEvidenta)
def reprogrameaza_la_schimbarea_rolului(sender, instance, created, **kwargs):
    # „Primește notificările” bifat / debifat: alți destinatari pe toate unitățile rolului
    if created or getattr(instance, "_tp_notificari_vechi", None) == instance.primeste_notificari:
        return
    unitati = set(instance.accese_utilizatori.values_list("unitate_id", flat=True))
    unitati |= set(instance.accese_grupuri.values_list("unitate_id", flat=True))
    for unitate_id in unitati:
        _refresh_unit_and_subunits(unitate_id)


@receiver(pre_save, sender=UnitateMilitara)
def retine_parintele_vechi(sender, instance, **kwargs):
    instance._tp_parinte_vechi = (
        UnitateMilitara.objects.filter(pk=instance.pk).values_list("parinte_id", flat=True).first()
        if instance.pk
        else None
    )


@receiver(post_save, sender=UnitateMilitara)
def reprogrameaza_la_mutarea_unitatii(sender, instance, created, **kwargs):
    # Mutată sub altă unitate: persoanele ei (și ale subunităților) au alți superiori.
    if created or getattr(instance, "_tp_parinte_vechi", None) == instance.parinte_id:
        return
    _refresh_unit_and_subunits(instance.id)


@receiver(date_notificare_modificate)
def refresh_classification_notifications_for_user(sender, user, **kwargs):
    from .utils import reschedule_for_user

    reschedule_for_user(user)
