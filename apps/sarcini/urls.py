from django.urls import path

from . import views

urlpatterns = [
    path("calendar/", views.calendar_view, name="calendar"),
    path("calendar/<int:year>/<int:month>/<int:day>/", views.calendar_day, name="calendar_day"),
    path("calendar/<int:year>/<int:month>/", views.calendar_view, name="calendar_month"),
    path("sarcini/", views.tasks_view, name="tasks"),
    path("sarcini-comune/", views.tasks_common_view, name="tasks_common"),
    path("sarcini/adauga/", views.task_create, name="task_create"),
    path("sarcini/<int:task_id>/", views.task_edit, name="task_edit"),
    path("sarcini/<int:task_id>/partajare/", views.task_share_manage, name="task_share"),
    path("sarcini/<int:task_id>/sterge/", views.task_delete, name="task_delete"),
    path("mementouri/", views.reminders_view, name="reminders"),
    path("administrare/grupuri/", views.task_groups_view, name="task_groups"),
    path("administrare/grupuri/<int:group_id>/", views.task_group_manage_view, name="task_group_manage"),
]
