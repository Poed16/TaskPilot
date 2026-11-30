"""
Interfața Django (/admin/) pentru sarcini.

Paginile aplicației reprogramează mementourile după fiecare modificare a unei
sarcini sau a partajărilor ei; aici se face la fel, altfel o sarcină editată din
admin și-ar păstra mementourile vechi (sau n-ar primi altele noi).
"""

from django.contrib import admin

from .models import (
    Notification,
    Task,
    TaskGroup,
    TaskGroupMember,
    TaskGroupShare,
    TaskShare,
)
from .utils import reschedule_notification


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "due_at", "status", "reminder_minutes", "updated_at")
    list_filter = ("status",)
    list_select_related = ("user",)
    search_fields = ("title", "user__username")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        reschedule_notification(obj)


class ReprogrameazaSarcinaAdmin(admin.ModelAdmin):
    """Partajări: adăugarea / ștergerea schimbă destinatarii mementourilor sarcinii."""

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        reschedule_notification(obj.task)

    def delete_model(self, request, obj):
        task = obj.task
        super().delete_model(request, obj)
        reschedule_notification(task)

    def delete_queryset(self, request, queryset):
        tasks = {o.task for o in queryset.select_related("task")}
        super().delete_queryset(request, queryset)
        for task in tasks:
            reschedule_notification(task)


@admin.register(TaskShare)
class TaskShareAdmin(ReprogrameazaSarcinaAdmin):
    list_display = ("task", "user", "added_by", "created_at")
    list_select_related = ("task", "user", "added_by")


@admin.register(TaskGroupShare)
class TaskGroupShareAdmin(ReprogrameazaSarcinaAdmin):
    list_display = ("task", "group", "added_by", "created_at")
    list_filter = ("group",)
    list_select_related = ("task", "group", "added_by")
    search_fields = ("task__title", "group__name")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    """Coada de mementouri: doar consultare; starea se poate schimba (ex. anulare)."""

    list_display = ("task", "user", "send_at", "status", "attempts", "sent_at")
    list_filter = ("status",)
    list_select_related = ("task", "user")
    search_fields = ("task__title", "user__username")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in Notification._meta.fields if f.name != "status"]


@admin.register(TaskGroup)
class TaskGroupAdmin(admin.ModelAdmin):
    list_display = ("name", "active", "created_at")
    list_filter = ("active",)
    search_fields = ("name", "description")

    def save_model(self, request, obj, form, change):
        # un grup dezactivat nu mai dă acces și nici mementouri membrilor (ca în pagina aplicației)
        super().save_model(request, obj, form, change)
        for group_share in obj.task_shares.select_related("task"):
            reschedule_notification(group_share.task)


@admin.register(TaskGroupMember)
class TaskGroupMemberAdmin(admin.ModelAdmin):
    list_display = ("group", "user", "added_at")
    list_filter = ("group",)
    list_select_related = ("group", "user")
    search_fields = ("group__name", "user__username", "user__email")
