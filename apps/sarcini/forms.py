from django import forms
from django.contrib.auth.models import User

from .models import Task, TaskGroup


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ("title", "description", "start_at", "due_at", "reminder_minutes", "status")
        # Câmpul datetime-local al browserului acceptă doar „AAAA-LL-ZZTHH:MM”; formatul
        # românesc („03.12.2026, 14:30”) îl lăsa gol, iar salvarea ștergea scadența.
        widgets = {
            "start_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "due_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def clean(self):
        data = super().clean()
        s = data.get("start_at")
        d = data.get("due_at")
        if s and d and s > d:
            raise forms.ValidationError("Data de început nu poate fi după scadență.")
        return data


class TaskStatusForm(forms.ModelForm):
    """Folosit când sarcina este partajată: utilizatorul poate schimba doar starea."""

    class Meta:
        model = Task
        fields = ("status",)


class ShareAddForm(forms.Form):
    username = forms.CharField(
        label="Adaugă utilizator (username)",
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={"placeholder": "ex: nume.prenume"}),
    )


class GroupShareAddForm(forms.Form):
    group = forms.ModelChoiceField(
        label="Adaugă grup",
        queryset=TaskGroup.objects.none(),
        required=True,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["group"].queryset = TaskGroup.objects.filter(active=True).order_by("name")


class TaskGroupForm(forms.ModelForm):
    class Meta:
        model = TaskGroup
        fields = ("name", "description", "active")


class TaskGroupMemberForm(forms.Form):
    user = forms.ModelChoiceField(
        label="Utilizator TaskPilot",
        queryset=User.objects.none(),
        required=True,
    )

    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = User.objects.filter(is_active=True).order_by("username")
        if group and group.pk:
            qs = qs.exclude(task_group_memberships__group=group)
        self.fields["user"].queryset = qs
