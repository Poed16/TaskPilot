from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0009_persoana_date_suplimentare"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.AlterField(
                    model_name="task",
                    name="shared_with",
                    field=models.ManyToManyField(
                        blank=True,
                        related_name="tasks_shared_with_me",
                        through="taskapp.TaskShare",
                        through_fields=("task", "user"),
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
    ]
