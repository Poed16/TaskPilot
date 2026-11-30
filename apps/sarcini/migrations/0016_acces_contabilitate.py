from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0015_task_groups"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AccesContabilitate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("rol", models.CharField(
                    choices=[("OPERATOR", "Operator"), ("VIZUALIZARE", "Doar vizualizare")],
                    default="VIZUALIZARE",
                    max_length=20,
                    verbose_name="Rol",
                )),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("unitate", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="acces_contabilitate",
                    to="taskapp.unitatemilitara",
                )),
                ("user", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="acces_contabilitate",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                "verbose_name": "Permisiune contabilitate",
                "verbose_name_plural": "Permisiuni contabilitate",
                "ordering": ["unitate__denumire", "user__username"],
                "unique_together": {("user", "unitate")},
            },
        ),
    ]
