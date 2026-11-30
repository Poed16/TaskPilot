import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0014_rename_unit_access_admin_label"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TaskGroup",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150, unique=True, verbose_name="Nume grup")),
                ("description", models.CharField(blank=True, max_length=300, verbose_name="Descriere")),
                ("active", models.BooleanField(default=True, verbose_name="Activ")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "verbose_name": "Grup TaskPilot",
                "verbose_name_plural": "Grupuri TaskPilot",
                "ordering": ["name"],
            },
        ),
        migrations.CreateModel(
            name="TaskGroupMember",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("added_at", models.DateTimeField(auto_now_add=True)),
                ("group", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="memberships", to="taskapp.taskgroup")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="task_group_memberships", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "Membru grup TaskPilot",
                "verbose_name_plural": "Membri grupuri TaskPilot",
                "constraints": [
                    models.UniqueConstraint(fields=("group", "user"), name="uq_task_group_member"),
                ],
            },
        ),
        migrations.CreateModel(
            name="TaskGroupShare",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("added_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="task_group_shares_added", to=settings.AUTH_USER_MODEL)),
                ("group", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="task_shares", to="taskapp.taskgroup")),
                ("task", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="group_shares", to="taskapp.task")),
            ],
            options={
                "verbose_name": "Partajare sarcină către grup",
                "verbose_name_plural": "Partajări sarcini către grupuri",
                "constraints": [
                    models.UniqueConstraint(fields=("task", "group"), name="uq_task_group_share"),
                ],
            },
        ),
    ]
