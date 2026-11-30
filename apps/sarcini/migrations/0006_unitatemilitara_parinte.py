import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0005_unitatemilitara_accesunitate_persoanaunitate_clasificare"),
    ]

    operations = [
        migrations.AlterField(
            model_name="unitatemilitara",
            name="denumire",
            field=models.CharField(max_length=200, verbose_name="Denumire unitate"),
        ),
        migrations.AddField(
            model_name="unitatemilitara",
            name="parinte",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="subunitati",
                to="taskapp.unitatemilitara",
                verbose_name="Unitate părinte",
            ),
        ),
        migrations.AddConstraint(
            model_name="unitatemilitara",
            constraint=models.UniqueConstraint(
                fields=("parinte", "denumire"),
                name="uq_unitate_parinte_denumire",
            ),
        ),
    ]
