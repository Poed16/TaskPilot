from django.conf import settings
from django.db import models
from django.utils import timezone


class Task(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Deschis"
        DONE = "DONE", "Finalizat"
        CANCELED = "CANCELED", "Anulat"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField("Titlu", max_length=200)
    description = models.TextField("Descriere", blank=True)
    start_at = models.DateTimeField("Începe la", null=True, blank=True)
    due_at = models.DateTimeField("Scadență", null=True, blank=True)
    reminder_minutes = models.PositiveIntegerField("Notificare cu X minute înainte", null=True, blank=True)
    status = models.CharField("Stare", max_length=16, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Partajare (task-uri comune)
    shared_with = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="TaskShare",
        through_fields=("task", "user"),
        related_name="tasks_shared_with_me",
        blank=True,
    )

    class Meta:
        verbose_name = "Sarcină"
        verbose_name_plural = "Sarcini"

    def __str__(self):
        return f"{self.title} ({self.user.username})"

    def effective_lead_minutes(self) -> int:
        if self.reminder_minutes is not None:
            return int(self.reminder_minutes)
        prof = getattr(self.user, "profile", None)
        return int(getattr(prof, "default_reminder_minutes", 15))

    def compute_send_at(self):
        if not self.due_at:
            return None
        return self.due_at - timezone.timedelta(minutes=self.effective_lead_minutes())

    # --- permisiuni ---
    def is_owner(self, u) -> bool:
        return bool(u and getattr(u, "is_authenticated", False) and self.user_id == u.id)

    def is_shared_to(self, u) -> bool:
        if not u or not getattr(u, "is_authenticated", False):
            return False
        if self.shares.filter(user_id=u.id).exists():
            return True
        return self.group_shares.filter(
            group__active=True,
            group__memberships__user_id=u.id,
        ).exists()

    def can_view(self, u) -> bool:
        return self.is_owner(u) or self.is_shared_to(u)

    def can_edit_full(self, u) -> bool:
        # doar owner-ul poate modifica detaliile
        return self.is_owner(u)

    def can_edit_status(self, u) -> bool:
        # owner + utilizatorii partajați pot schimba status
        return self.is_owner(u) or self.is_shared_to(u)

    def can_manage_shares(self, u) -> bool:
        return self.is_owner(u)


class Notification(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "În așteptare"
        PROCESSING = "PROCESSING", "În curs"
        SENT = "SENT", "Trimis"
        FAILED = "FAILED", "Eșuat"
        CANCELED = "CANCELED", "Anulat"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="notifications")
    send_at = models.DateTimeField("De trimis la")
    status = models.CharField("Stare", max_length=16, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Notificare sarcină"
        verbose_name_plural = "Notificări sarcini"
        indexes = [
            models.Index(fields=["status", "send_at"]),
            models.Index(fields=["user", "status"]),
        ]

    def __str__(self):
        return f"Notif({self.user.username}, task={self.task_id}, {self.status})"


class TaskShare(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="shares")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="task_shares_received"
    )
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="task_shares_added",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Partajare sarcină"
        verbose_name_plural = "Partajări sarcini"
        unique_together = ("task", "user")

    def __str__(self):
        return f"{self.task_id} -> {self.user_id}"


class TaskGroup(models.Model):
    name = models.CharField("Nume grup", max_length=150, unique=True)
    description = models.CharField("Descriere", max_length=300, blank=True)
    active = models.BooleanField("Activ", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Grup TaskPilot"
        verbose_name_plural = "Grupuri TaskPilot"
        ordering = ["name"]

    def __str__(self):
        return self.name


class TaskGroupMember(models.Model):
    group = models.ForeignKey(TaskGroup, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="task_group_memberships",
    )
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Membru grup TaskPilot"
        verbose_name_plural = "Membri grupuri TaskPilot"
        constraints = [
            models.UniqueConstraint(
                fields=["group", "user"],
                name="uq_task_group_member",
            )
        ]

    def __str__(self):
        return f"{self.group.name} - {self.user.username}"


class TaskGroupShare(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="group_shares")
    group = models.ForeignKey(TaskGroup, on_delete=models.CASCADE, related_name="task_shares")
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="task_group_shares_added",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Partajare sarcină către grup"
        verbose_name_plural = "Partajări sarcini către grupuri"
        constraints = [
            models.UniqueConstraint(
                fields=["task", "group"],
                name="uq_task_group_share",
            )
        ]

    def __str__(self):
        return f"{self.task_id} -> {self.group.name}"
