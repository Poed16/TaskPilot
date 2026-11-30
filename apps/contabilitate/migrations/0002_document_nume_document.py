from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("contabilitate", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="document",
            name="nume_document",
            field=models.CharField(
                default="Document existent",
                max_length=180,
                verbose_name="Nume document",
            ),
            preserve_default=False,
        ),
    ]
