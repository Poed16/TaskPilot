from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0016_acces_contabilitate"),
    ]

    operations = [
        migrations.AddField(
            model_name="persoanaunitate",
            name="data_sustinere_proba_teoretica",
            field=models.DateField(
                blank=True,
                null=True,
                verbose_name="Data susținere probă teoretică",
            ),
        ),
        migrations.AddField(
            model_name="persoanaunitate",
            name="valabilitate_proba_teoretica",
            field=models.DateField(
                blank=True,
                null=True,
                verbose_name="Valabilitate probă teoretică",
            ),
        ),
        migrations.AddField(
            model_name="persoanaunitate",
            name="data_sustinere_proba_practica",
            field=models.DateField(
                blank=True,
                null=True,
                verbose_name="Data susținere probă practică",
            ),
        ),
        migrations.AddField(
            model_name="persoanaunitate",
            name="valabilitate_proba_practica",
            field=models.DateField(
                blank=True,
                null=True,
                verbose_name="Valabilitate probă practică",
            ),
        ),
    ]
