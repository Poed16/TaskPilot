from django.contrib.auth.models import User
from django.db.models.signals import post_save, pre_save
from django.dispatch import Signal, receiver

from .models import UserProfile

# Trimis când se schimbă ceva ce influențează notificările unui utilizator:
# adresa de email (profil sau cont), minutele implicite sau activarea contului.
# Modulele (Sarcini, Clasificări) ascultă și își reprogramează notificările.
# Argument: user
date_notificare_modificate = Signal()

_CAMPURI_USER = ("email", "is_active")
_CAMPURI_PROFIL = ("email_to", "default_reminder_minutes")


def _valori(instance, campuri):
    return tuple(getattr(instance, c) for c in campuri)


def _retine_valori_vechi(model, instance, campuri, update_fields=None):
    instance._tp_vechi = None
    # ex. login-ul salvează doar last_login -> nu are rost să citim nimic
    if update_fields is not None and not set(update_fields) & set(campuri):
        return
    if instance.pk:
        vechi = model.objects.filter(pk=instance.pk).values_list(*campuri).first()
        instance._tp_vechi = tuple(vechi) if vechi else None


@receiver(pre_save, sender=User)
def retine_user_vechi(sender, instance: User, update_fields=None, **kwargs):
    _retine_valori_vechi(User, instance, _CAMPURI_USER, update_fields)


@receiver(pre_save, sender=UserProfile)
def retine_profil_vechi(sender, instance: UserProfile, update_fields=None, **kwargs):
    _retine_valori_vechi(UserProfile, instance, _CAMPURI_PROFIL, update_fields)


@receiver(post_save, sender=User)
def create_profile(sender, instance: User, created: bool, **kwargs):
    if created:
        UserProfile.objects.create(user=instance, email_to=instance.email or "")
        return
    vechi = getattr(instance, "_tp_vechi", None)
    if vechi is not None and vechi != _valori(instance, _CAMPURI_USER):
        date_notificare_modificate.send(sender=User, user=instance)


@receiver(post_save, sender=UserProfile)
def profil_salvat(sender, instance: UserProfile, created: bool, **kwargs):
    if created:
        return
    vechi = getattr(instance, "_tp_vechi", None)
    if vechi is not None and vechi != _valori(instance, _CAMPURI_PROFIL):
        date_notificare_modificate.send(sender=UserProfile, user=instance.user)
