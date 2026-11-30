from django.apps import AppConfig

from apps.nucleu.module import ModulTaskPilot


class TaskappConfig(ModulTaskPilot, AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.sarcini"
    label = "taskapp"  # păstrată: tabelele și migrările existente folosesc eticheta taskapp
    verbose_name = "Sarcini"
    ordine = 10

    def ready(self):
        from . import signals  # noqa

    def sectiune_utilizator(self, request, user):
        from apps.nucleu.module import SectiuneUtilizator

        from .models import TaskGroup

        membru = set(user.task_group_memberships.values_list("group_id", flat=True))
        return SectiuneUtilizator(
            cheie="sarcini",
            titlu="Sarcini",
            template="sarcini/admin_utilizator.html",
            context={"grupuri": [(g, g.id in membru) for g in TaskGroup.objects.order_by("name")]},
        )

    def salveaza_utilizator(self, request, user):
        from .models import TaskGroupMember

        if request.POST.get("actiune") != "grupuri":
            return None
        alese = set(map(int, request.POST.getlist("grupuri")))
        actuale = set(user.task_group_memberships.values_list("group_id", flat=True))
        # unul câte unul: semnalele reprogramează mementourile sarcinilor partajate cu grupul
        for membru in TaskGroupMember.objects.filter(user=user, group_id__in=actuale - alese):
            membru.delete()
        for grup_id in alese - actuale:
            TaskGroupMember.objects.create(user=user, group_id=grup_id)
        return "Sarcini: grupurile au fost actualizate."

    def rezumat_utilizator(self, user):
        n = user.task_group_memberships.count()
        return f"{n} {'grup' if n == 1 else 'grupuri'}" if n else ""

    def context_panou(self, user):
        from django.db.models import Q

        from .models import Notification, Task

        task_shared = (
            Task.objects.filter(
                Q(shared_with=user)
                | Q(group_shares__group__active=True, group_shares__group__memberships__user=user),
                status=Task.Status.OPEN,
            )
            .distinct()
            .count()
        )
        return {
            "task_open": Task.objects.filter(user=user, status=Task.Status.OPEN).count(),
            "task_shared": task_shared,
            "pending_notifs": Notification.objects.filter(
                user=user,
                status=Notification.Status.PENDING,
            ).count(),
        }

    def context_profil(self, user):
        from .models import Notification, Task

        mine = Task.objects.filter(user=user)
        return {
            "total": mine.count(),
            "open_cnt": mine.filter(status=Task.Status.OPEN).count(),
            "done_cnt": mine.filter(status=Task.Status.DONE).count(),
            "pending_notifs": Notification.objects.filter(
                user=user,
                status=Notification.Status.PENDING,
            ).count(),
        }

    def reprogrameaza_notificari(self):
        from django.db.models import Q

        from .models import Notification, Task
        from .utils import reschedule_notification

        # Deschise + cele închise care încă au mementouri în așteptare
        # (reprogramarea le anulează).
        task_ids = Task.objects.filter(
            Q(status=Task.Status.OPEN) | Q(notifications__status=Notification.Status.PENDING)
        ).values("id")  # subinterogare, nu listă: SQL Server acceptă max. 2100 parametri
        tasks = (
            Task.objects.filter(id__in=task_ids)
            .select_related("user", "user__profile")
            .prefetch_related("shared_with")
            .order_by("id")
        )
        count = 0
        for task in tasks.iterator(chunk_size=500):
            reschedule_notification(task)
            count += 1
        return f"{count} task-uri"

    def proceseaza_notificari(self):
        from .reminders import proceseaza_mementouri

        return proceseaza_mementouri()
