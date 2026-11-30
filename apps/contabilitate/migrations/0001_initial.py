import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def initialize_counter(apps, schema_editor):
    apps.get_model("contabilitate", "Registru").objects.using(schema_editor.connection.alias).create(
        id=1, ultimul_numar=0
    )


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(
            name="Document",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tip", models.CharField(choices=[("BC", "Bon de consum colectiv"), ("BPTR", "Bon de predare-transfer restituire"), ("BMMF", "Bon de mișcare a mijloacelor fixe"), ("NRCD", "Notă de recepție și constatare diferențe")], max_length=4, verbose_name="Tip document")),
                ("data_document", models.DateField(verbose_name="Data documentului")),
                ("unitate", models.CharField(max_length=120, verbose_name="Unitatea")),
                ("antet", models.JSONField(default=dict, verbose_name="Date antet")),
                ("pozitii", models.JSONField(default=list, verbose_name="Poziții")),
                ("stare", models.CharField(choices=[("CIORNA", "Ciornă"), ("INREGISTRAT", "Înregistrat")], default="CIORNA", max_length=12, verbose_name="Stare")),
                ("creat_la", models.DateTimeField(auto_now_add=True)),
                ("modificat_la", models.DateTimeField(auto_now=True)),
                ("creat_de", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="documente_contabilitate", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-creat_la"], "verbose_name": "Document contabilitate", "verbose_name_plural": "Documente contabilitate", "permissions": [("register_document", "Poate înregistra documente contabilitate")]},
        ),
        migrations.CreateModel(
            name="Registru",
            fields=[
                ("id", models.PositiveSmallIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
                ("ultimul_numar", models.PositiveBigIntegerField(default=0)),
            ],
            options={"verbose_name": "Contor registru contabilitate", "verbose_name_plural": "Contor registru contabilitate"},
        ),
        migrations.CreateModel(
            name="Inregistrare",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("numar", models.PositiveBigIntegerField(unique=True, verbose_name="Număr înregistrare")),
                ("data_ora", models.DateTimeField(verbose_name="Data și ora înregistrării")),
                ("document", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="inregistrare", to="contabilitate.document")),
                ("operator", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["numar"], "verbose_name": "Înregistrare contabilitate", "verbose_name_plural": "Înregistrări contabilitate"},
        ),
        migrations.RunPython(initialize_counter, migrations.RunPython.noop),
    ]
