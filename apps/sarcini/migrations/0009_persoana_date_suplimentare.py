from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0008_personal_expiry_notifications"),
    ]

    operations = [
        migrations.AddField(
            model_name="persoanaunitate",
            name="date_suplimentare",
            field=models.JSONField(
                blank=True,
                default=dict,
                help_text="Câmpuri suplimentare configurabile pentru persoană.",
                verbose_name="Date suplimentare",
            ),
        ),
    ]
