from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.nucleu.models import UnitateMilitara

from .gestiuni_implicite import adauga_gestiuni_implicite


@receiver(post_save, sender=UnitateMilitara, dispatch_uid="contabilitate_gestiuni_unitate_noua")
def gestiuni_pentru_unitate_noua(sender, instance, created, raw=False, **kwargs):
    # contabilitatea lucrează pe unitățile principale (fără părinte)
    if created and not raw and instance.parinte_id is None:
        adauga_gestiuni_implicite(instance)
