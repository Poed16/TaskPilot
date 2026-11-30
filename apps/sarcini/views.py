import calendar as pycal
import contextlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.db.models import Q
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.nucleu.utils import email_for_user, este_admin

from .forms import (
    GroupShareAddForm,
    ShareAddForm,
    TaskForm,
    TaskGroupForm,
    TaskGroupMemberForm,
    TaskStatusForm,
)
from .models import Notification, Task, TaskGroup, TaskGroupMember, TaskGroupShare, TaskShare
from .reminders import anunta_partajarea
from .utils import reschedule_notification


def visible_tasks_queryset(user):
    """Task-uri vizibile: proprii, partajate direct sau printr-un grup TaskPilot."""
    return Task.objects.filter(
        Q(user=user)
        | Q(shared_with=user)
        | Q(
            group_shares__group__active=True,
            group_shares__group__memberships__user=user,
        )
    ).distinct()


def notify_owner_on_status_change(task: Task, actor: User, old_status: str, new_status: str) -> None:
    """Notifică owner-ul prin email că un colaborator a schimbat starea."""
    if task.user_id == actor.id:
        return

    owner = task.user
    to_email = email_for_user(owner)
    if not to_email or not owner.is_active:
        return

    due_local = timezone.localtime(task.due_at).strftime("%d.%m.%Y %H:%M") if task.due_at else "-"
    subject = f"TaskPilot: Stare modificată - {task.title}"
    body = "\n".join(
        [
            f"Bună, {owner.username},",
            "",
            f"Utilizatorul {actor.username} a modificat starea unei sarcini partajate:",
            f"- Titlu: {task.title}",
            f"- Scadență: {due_local}",
            f"- Stare veche: {Task.Status(old_status).label if old_status in Task.Status.values else old_status}",
            f"- Stare nouă: {Task.Status(new_status).label if new_status in Task.Status.values else new_status}",
            "",
            "— TaskPilot (rețea locală)",
        ]
    )

    send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [to_email], fail_silently=True)


LUNI = [
    "ianuarie",
    "februarie",
    "martie",
    "aprilie",
    "mai",
    "iunie",
    "iulie",
    "august",
    "septembrie",
    "octombrie",
    "noiembrie",
    "decembrie",
]
ZILE = ["Luni", "Marți", "Miercuri", "Joi", "Vineri", "Sâmbătă", "Duminică"]


@dataclass
class CalDay:
    d: date | None
    tasks: list
    in_luna: bool = True


@login_required
def calendar_view(request: HttpRequest, year: int | None = None, month: int | None = None) -> HttpResponse:
    now = timezone.localtime()
    year = year or now.year
    month = month or now.month
    if not (1 <= month <= 12 and 1 <= year <= 9998):
        raise Http404("Lună invalidă.")

    cal = pycal.Calendar(firstweekday=0)  # Monday
    weeks_raw = cal.monthdatescalendar(year, month)

    start = date(year, month, 1)
    end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)

    # Task-uri vizibile (ale userului + partajate)
    tasks = (
        visible_tasks_queryset(request.user)
        .filter(
            status=Task.Status.OPEN,
            due_at__isnull=False,
            due_at__date__gte=start,
            due_at__date__lt=end,
        )
        .select_related("user")
        .order_by("due_at")
    )

    by_day = {}
    for t in tasks:
        dd = timezone.localtime(t.due_at).date()
        by_day.setdefault(dd, []).append(t)

    # zilele din lunile vecine apar estompate (fără sarcini), ca să se vadă săptămâna întreagă
    weeks = [
        [
            CalDay(d=day, tasks=by_day.get(day, []) if day.month == month else [], in_luna=day.month == month)
            for day in w
        ]
        for w in weeks_raw
    ]

    prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)

    return render(
        request,
        "sarcini/calendar/month.html",
        {
            "year": year,
            "month": month,
            "month_name": LUNI[month - 1].capitalize(),
            "weeks": weeks,
            "zile_saptamana": [z[:3] for z in ZILE],
            "total_luna": sum(len(v) for v in by_day.values()),
            "luna_curenta": (year, month) == (now.year, now.month),
            "acum": timezone.now(),
            "today": now.date(),
            "prev_year": prev_year,
            "prev_month": prev_month,
            "next_year": next_year,
            "next_month": next_month,
        },
    )


@login_required
def calendar_day(request: HttpRequest, year: int, month: int, day: int) -> HttpResponse:
    tz = timezone.get_current_timezone()
    try:
        start_dt = timezone.make_aware(datetime(year, month, day, 0, 0, 0), tz)
    except ValueError:
        raise Http404("Dată invalidă.") from None
    end_dt = start_dt + timedelta(days=1)

    tasks_due = (
        visible_tasks_queryset(request.user)
        .filter(due_at__gte=start_dt, due_at__lt=end_dt)
        .select_related("user")
        .order_by("due_at")
    )

    tasks_start = (
        visible_tasks_queryset(request.user)
        .filter(start_at__gte=start_dt, start_at__lt=end_dt)
        .exclude(id__in=tasks_due.values_list("id", flat=True))
        .select_related("user")
        .order_by("start_at")
    )

    prev_dt = (start_dt - timedelta(days=1)).date()
    next_dt = (start_dt + timedelta(days=1)).date()

    return render(
        request,
        "sarcini/calendar/day.html",
        {
            "day_date": start_dt.date(),
            "titlu_zi": f"{ZILE[start_dt.weekday()]}, {start_dt.day} {LUNI[start_dt.month - 1]} {start_dt.year}",
            "acum": timezone.now(),
            "este_azi": start_dt.date() == timezone.localdate(),
            "tasks_due": tasks_due,
            "tasks_start": tasks_start,
            "prev": prev_dt,
            "next": next_dt,
            "year": year,
            "month": month,
        },
    )


@login_required
def tasks_view(request: HttpRequest) -> HttpResponse:
    status = request.GET.get("status", "")

    mine = Task.objects.filter(user=request.user, shares__isnull=True, group_shares__isnull=True).order_by(
        "-updated_at"
    )
    common = (
        Task.objects.filter(
            Q(user=request.user, shares__isnull=False)
            | Q(user=request.user, group_shares__isnull=False)
            | Q(shared_with=request.user)
            | Q(
                group_shares__group__active=True,
                group_shares__group__memberships__user=request.user,
            )
        )
        .distinct()
        .select_related("user")
        .order_by("-updated_at")
    )

    if status:
        mine = mine.filter(status=status)
        common = common.filter(status=status)

    return render(
        request,
        "sarcini/tasks/list.html",
        {
            "mine_tasks": mine[:200],
            "common_tasks": common[:200],
            "status": status,
            "statuses": Task.Status.choices,
        },
    )


@login_required
def tasks_common_view(request: HttpRequest) -> HttpResponse:
    """Pagina separată cu sarcini comune (partajate către mine sau ale mele cu colaboratori)."""
    status = request.GET.get("status", "")
    qs = (
        Task.objects.filter(
            Q(user=request.user, shares__isnull=False)
            | Q(user=request.user, group_shares__isnull=False)
            | Q(shared_with=request.user)
            | Q(
                group_shares__group__active=True,
                group_shares__group__memberships__user=request.user,
            )
        )
        .distinct()
        .select_related("user")
        .order_by("-updated_at")
    )
    if status:
        qs = qs.filter(status=status)
    return render(
        request,
        "sarcini/tasks/common.html",
        {
            "tasks": qs[:300],
            "status": status,
            "statuses": Task.Status.choices,
        },
    )


@login_required
def task_share_manage(request: HttpRequest, task_id: int) -> HttpResponse:
    """Owner-ul poate partaja sarcina către utilizatori individuali sau grupuri TaskPilot."""
    task = get_object_or_404(Task, id=task_id, user=request.user)

    if request.method == "POST" and request.POST.get("remove_user_id"):
        uid = request.POST.get("remove_user_id")
        TaskShare.objects.filter(task=task, user_id=uid).delete()
        reschedule_notification(task)
        messages.success(request, "Utilizator eliminat din partajare.")
        return redirect("task_share", task_id=task.id)

    if request.method == "POST" and request.POST.get("remove_group_id"):
        gid = request.POST.get("remove_group_id")
        TaskGroupShare.objects.filter(task=task, group_id=gid).delete()
        reschedule_notification(task)
        messages.success(request, "Grup eliminat din partajare.")
        return redirect("task_share", task_id=task.id)

    user_form = ShareAddForm(
        request.POST if request.method == "POST" and request.POST.get("username") else None
    )
    group_form = GroupShareAddForm(
        request.POST if request.method == "POST" and request.POST.get("group") else None
    )

    if request.method == "POST" and request.POST.get("username") and user_form.is_valid():
        uname = user_form.cleaned_data["username"].strip()
        try:
            u = User.objects.get(username__iexact=uname, is_active=True)
        except User.DoesNotExist:
            messages.error(request, "Utilizatorul nu există sau este inactiv.")
            return redirect("task_share", task_id=task.id)

        if u.id == request.user.id:
            messages.error(request, "Nu poți partaja către tine însuți.")
            return redirect("task_share", task_id=task.id)

        _, created = TaskShare.objects.get_or_create(
            task=task,
            user=u,
            defaults={"added_by": request.user},
        )
        reschedule_notification(task)
        if created:
            anunta_partajarea(task, [u], request.user)
        messages.success(
            request,
            "Utilizator adăugat la partajare." if created else "Utilizatorul avea deja acces.",
        )
        return redirect("task_share", task_id=task.id)

    if request.method == "POST" and request.POST.get("group") and group_form.is_valid():
        group = group_form.cleaned_data["group"]
        _, created = TaskGroupShare.objects.get_or_create(
            task=task,
            group=group,
            defaults={"added_by": request.user},
        )
        reschedule_notification(task)
        if created:
            # cine avea deja acces (direct sau prin alt grup) nu primește încă un email
            deja = {u.id for u in task.shared_with.all()} | set(
                TaskGroupMember.objects.filter(group__task_shares__task=task, group__active=True)
                .exclude(group=group)
                .values_list("user_id", flat=True)
            )
            membri = [
                m.user
                for m in group.memberships.select_related("user", "user__profile")
                if m.user_id not in deja
            ]
            anunta_partajarea(task, membri, request.user, grup=group)
        messages.success(
            request,
            f"Grupul {group.name} a fost adăugat la partajare."
            if created
            else f"Grupul {group.name} avea deja acces.",
        )
        return redirect("task_share", task_id=task.id)

    shares = task.shares.select_related("user").order_by("user__username")
    group_shares = (
        task.group_shares.select_related("group")
        .prefetch_related("group__memberships__user")
        .order_by("group__name")
    )

    return render(
        request,
        "sarcini/tasks/share_manage.html",
        {
            "task": task,
            "form": user_form,
            "group_form": group_form,
            "shares": shares,
            "group_shares": group_shares,
        },
    )


def _minute_implicite(user) -> int:
    """Cu câte minute înainte vine memento-ul când sarcina nu are o valoare proprie."""
    return int(getattr(getattr(user, "profile", None), "default_reminder_minutes", 15))


@login_required
def task_create(request: HttpRequest) -> HttpResponse:
    initial = {}
    day = request.GET.get("date", "")
    if day:
        with contextlib.suppress(ValueError):  # dată greșită în link: formularul pornește gol
            initial["due_at"] = timezone.make_aware(datetime.strptime(day, "%Y-%m-%d").replace(hour=9))

    if request.method == "POST":
        form = TaskForm(request.POST)
        if form.is_valid():
            task = form.save(commit=False)
            task.user = request.user
            task.save()
            reschedule_notification(task)
            messages.success(request, "Sarcina a fost adăugată.")
            return redirect("tasks")
    else:
        form = TaskForm(initial=initial)

    return render(
        request,
        "sarcini/tasks/form.html",
        {"form": form, "mode": "create", "minute_implicite": _minute_implicite(request.user)},
    )


@login_required
def task_edit(request: HttpRequest, task_id: int) -> HttpResponse:
    task = get_object_or_404(visible_tasks_queryset(request.user), id=task_id)

    # Owner: edit complet. Colaborator: doar status.
    is_owner = task.is_owner(request.user)
    form_cls = TaskForm if is_owner else TaskStatusForm

    if request.method == "POST":
        old_status = task.status
        form = form_cls(request.POST, instance=task)
        if form.is_valid():
            task = form.save()
            # orice schimbare de status poate anula/reprograma memento-ul owner-ului
            reschedule_notification(task)

            # notificare către owner dacă un colaborator a schimbat status
            if not is_owner and old_status != task.status:
                notify_owner_on_status_change(task, request.user, old_status, task.status)
                messages.success(request, "Starea a fost actualizată. Owner-ul a fost notificat.")
            else:
                messages.success(request, "Sarcina a fost actualizată.")

            return redirect("tasks")
    else:
        form = form_cls(instance=task)

    tpl = "sarcini/tasks/form.html" if is_owner else "sarcini/tasks/form_status.html"
    return render(
        request,
        tpl,
        {
            "form": form,
            "mode": "edit",
            "task": task,
            "is_owner": is_owner,
            "minute_implicite": _minute_implicite(request.user),
        },
    )


@login_required
def task_delete(request: HttpRequest, task_id: int) -> HttpResponse:
    task = get_object_or_404(Task, id=task_id, user=request.user)
    if request.method == "POST":
        Notification.objects.filter(task=task).update(status=Notification.Status.CANCELED)
        task.delete()
        messages.success(request, "Sarcina a fost ștearsă.")
        return redirect("tasks")
    return render(request, "sarcini/tasks/delete.html", {"task": task})


@login_required
def reminders_view(request: HttpRequest) -> HttpResponse:
    qs = Notification.objects.filter(user=request.user).select_related("task").order_by("-updated_at")
    return render(request, "sarcini/reminders/list.html", {"reminders": qs[:300]})


@login_required
def task_groups_view(request: HttpRequest) -> HttpResponse:
    if not este_admin(request.user):
        return HttpResponseForbidden("Doar administratorii pot administra grupurile TaskPilot.")

    form = TaskGroupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        group = form.save()
        messages.success(request, f"Grupul {group.name} a fost creat.")
        return redirect("task_group_manage", group_id=group.id)

    groups = TaskGroup.objects.prefetch_related("memberships__user").order_by("name")
    return render(
        request,
        "sarcini/groups/list.html",
        {
            "form": form,
            "groups": groups,
        },
    )


@login_required
def task_group_manage_view(request: HttpRequest, group_id: int) -> HttpResponse:
    if not este_admin(request.user):
        return HttpResponseForbidden("Doar administratorii pot administra grupurile TaskPilot.")

    group = get_object_or_404(TaskGroup, id=group_id)

    if request.method == "POST" and request.POST.get("remove_member_id"):
        TaskGroupMember.objects.filter(
            group=group,
            user_id=request.POST.get("remove_member_id"),
        ).delete()
        messages.success(request, "Utilizatorul a fost eliminat din grup.")
        return redirect("task_group_manage", group_id=group.id)

    if request.method == "POST" and request.POST.get("delete_group"):
        name = group.name
        group.delete()
        messages.success(request, f"Grupul {name} a fost șters.")
        return redirect("task_groups")

    edit_form = TaskGroupForm(
        request.POST if request.method == "POST" and request.POST.get("save_group") else None,
        instance=group,
    )
    member_form = TaskGroupMemberForm(
        request.POST if request.method == "POST" and request.POST.get("add_member") else None,
        group=group,
    )

    if request.method == "POST" and request.POST.get("save_group") and edit_form.is_valid():
        edit_form.save()
        for group_share in group.task_shares.select_related("task"):
            reschedule_notification(group_share.task)
        messages.success(request, "Grupul a fost actualizat.")
        return redirect("task_group_manage", group_id=group.id)

    if request.method == "POST" and request.POST.get("add_member") and member_form.is_valid():
        user = member_form.cleaned_data["user"]
        TaskGroupMember.objects.get_or_create(group=group, user=user)
        messages.success(request, f"{user.username} a fost adăugat în grup.")
        return redirect("task_group_manage", group_id=group.id)

    members = group.memberships.select_related("user").order_by("user__username")
    shared_tasks = group.task_shares.select_related("task", "task__user").order_by("-created_at")

    return render(
        request,
        "sarcini/groups/manage.html",
        {
            "group": group,
            "edit_form": edit_form,
            "member_form": member_form,
            "members": members,
            "shared_tasks": shared_tasks,
        },
    )
