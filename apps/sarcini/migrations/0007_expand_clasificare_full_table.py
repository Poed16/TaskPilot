from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0006_unitatemilitara_parinte"),
    ]

    operations = [
        migrations.AddField(
            model_name="persoanaunitate",
            name="promotia",
            field=models.CharField(blank=True, max_length=20, verbose_name="Promoția"),
        ),
        migrations.AddField(
            model_name="persoanaunitate",
            name="specialitatea_militara",
            field=models.CharField(blank=True, max_length=120, verbose_name="Specialitatea militară"),
        ),
        migrations.AddField(
            model_name="persoanaunitate",
            name="vechime_activitate_aeronautica",
            field=models.TextField(blank=True, verbose_name="Vechimea în activitatea aeronautică"),
        ),
        migrations.AlterField(
            model_name="persoanaunitate",
            name="functie",
            field=models.CharField(blank=True, max_length=350, verbose_name="Funcția pe care este încadrat"),
        ),
        migrations.AlterField(
            model_name="clasificare",
            name="data_emitere",
            field=models.DateField(blank=True, null=True, verbose_name="Data emiterii certificatului"),
        ),
        migrations.AlterField(
            model_name="clasificare",
            name="data_expirare",
            field=models.DateField(blank=True, null=True, verbose_name="Valabilitatea certificatului de atestare"),
        ),
        migrations.AddField(
            model_name="clasificare",
            name="specialitatea_detinuta",
            field=models.CharField(blank=True, max_length=300, verbose_name="Specialitatea deținută"),
        ),
        migrations.AddField(
            model_name="clasificare",
            name="clasa_detinuta_data",
            field=models.CharField(blank=True, max_length=180, verbose_name="Clasa deținută și data de aplicare"),
        ),
        migrations.AddField(
            model_name="clasificare",
            name="clasa_propusa",
            field=models.CharField(blank=True, max_length=120, verbose_name="Clasa pentru care este propus"),
        ),
        migrations.AddField(
            model_name="clasificare",
            name="nr_zile_activitati_aeronautice",
            field=models.PositiveIntegerField(blank=True, null=True, verbose_name="Nr. zile activități aeronautice desfășurate"),
        ),
        migrations.AddField(
            model_name="clasificare",
            name="rezultat_ultima_verificare",
            field=models.CharField(blank=True, max_length=120, verbose_name="Rezultate la ultima verificare"),
        ),
        migrations.AddField(
            model_name="clasificare",
            name="propunerea_comisiei",
            field=models.CharField(blank=True, max_length=120, verbose_name="Propunerea comisiei"),
        ),
    ]
