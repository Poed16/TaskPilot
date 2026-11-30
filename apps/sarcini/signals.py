from django.db.models.signals import post_delete, post_save, pre_delete
from django.dispatch import receiver

from apps.nucleu.signals import date_notificare_modificate

from .models import Task, TaskGroup, TaskGroupMember, TaskGroupShare


@receiver(post_save, sender=TaskGroupMember)
def refresh_task_notifications_on_group_member_save(sender, instance, **kwargs):
    from .utils import reschedule_notification

    for group_share in TaskGroupShare.objects.filter(group_id=instance.group_id).select_related("task"):
        reschedule_notification(group_share.task)


@receiver(post_delete, sender=TaskGroupMember)
def refresh_task_notifications_on_group_member_delete(sender, instance, origin=None, **kwargs):
    # Doar la eliminarea directă a unui membru. La ștergerea grupului se ocupă
    # handler-ul de mai jos; la ștergerea unui utilizator, reprogramarea în
    # mijlocul cascadei ar putea crea mementouri pentru sarcini aflate chiar
    # atunci în curs de ștergere (eroare de cheie străină în SQL Server).
    if origin is not None and getattr(origin, "model", type(origin)) is not TaskGroupMember:
        return
    from .utils import reschedule_notification

    for group_share in TaskGroupShare.objects.filter(group_id=instance.group_id).select_related("task"):
        reschedule_notification(group_share.task)


@receiver(pre_delete, sender=TaskGroup)
def remember_group_tasks(sender, instance, **kwargs):
    # La ștergerea grupului dispar în cascadă membrii și partajările;
    # reținem sarcinile ca să le reprogramăm după ștergere.
    instance._tp_task_ids = list(
        TaskGroupShare.objects.filter(group=instance).values_list("task_id", flat=True)
    )


@receiver(post_delete, sender=TaskGroup)
def refresh_task_notifications_on_group_delete(sender, instance, **kwargs):
    from .utils import reschedule_notification

    for task in Task.objects.filter(id__in=getattr(instance, "_tp_task_ids", [])):
        reschedule_notification(task)


@receiver(date_notificare_modificate)
def refresh_task_notifications_for_user(sender, user, **kwargs):
    from .utils import reschedule_for_user

    reschedule_for_user(user)
