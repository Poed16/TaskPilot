# Generated for TaskPilot classification evidence module

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0004_taskshare_and_task_shared_with"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="UnitateMilitara",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("denumire", models.CharField(max_length=200, unique=True, verbose_name="Denumire unitate")),
                ("indicativ", models.CharField(blank=True, max_length=50, verbose_name="Indicativ")),
                ("activa", models.BooleanField(default=True, verbose_name="Activă")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["denumire"]},
        ),
        migrations.CreateModel(
            name="PersoanaUnitate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("grad", models.CharField(blank=True, max_length=80, verbose_name="Grad")),
                ("nume_complet", models.CharField(max_length=220, verbose_name="Nume complet")),
                ("functie", models.CharField(blank=True, max_length=220, verbose_name="Funcția pe care o ocupă")),
                ("identificator", models.CharField(blank=True, max_length=80, verbose_name="Identificator / marcă")),
                ("activ", models.BooleanField(default=True, verbose_name="Activ")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("unitate", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="personal", to="taskapp.unitatemilitara")),
                ("utilizator", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="inregistrari_personal", to=settings.AUTH_USER_MODEL, verbose_name="Cont TaskPilot asociat")),
            ],
            options={
                "ordering": ["nume_complet"],
                "indexes": [
                    models.Index(fields=["unitate", "nume_complet"], name="idx_pers_unit_nume"),
                    models.Index(fields=["unitate", "identificator"], name="idx_pers_unit_ident"),
                ],
            },
        ),
        migrations.CreateModel(
            name="AccesUnitate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("rol", models.CharField(choices=[("SUPERIOR", "Superior"), ("OPERATOR", "Operator"), ("VIZUALIZARE", "Doar vizualizare")], default="VIZUALIZARE", max_length=20, verbose_name="Rol")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("unitate", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="acces_utilizatori", to="taskapp.unitatemilitara")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="acces_unitati", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["unitate__denumire", "user__username"],
                "unique_together": {("user", "unitate")},
            },
        ),
        migrations.CreateModel(
            name="Clasificare",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("numar_certificat", models.CharField(max_length=100, verbose_name="Număr certificat")),
                ("data_emitere", models.DateField(verbose_name="Data emiterii certificatului")),
                ("data_expirare", models.DateField(verbose_name="Data expirării certificatului")),
                ("grad_specialist", models.CharField(blank=True, max_length=180, verbose_name="Gradul de specialist obținut")),
                ("observatii", models.TextField(blank=True, verbose_name="Observații")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("persoana", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="clasificari", to="taskapp.persoanaunitate")),
            ],
            options={
                "ordering": ["data_expirare", "persoana__nume_complet"],
                "indexes": [
                    models.Index(fields=["data_expirare"], name="idx_clas_expira"),
                    models.Index(fields=["numar_certificat"], name="idx_clas_cert"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("persoana", "numar_certificat"), name="uq_clasificare_persoana_certificat"),
                ],
            },
        ),
        migrations.CreateModel(
            name="NotificareClasificare",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("zile_inainte", models.PositiveIntegerField(verbose_name="Cu câte zile înainte")),
                ("send_at", models.DateTimeField(verbose_name="De trimis la")),
                ("status", models.CharField(choices=[("PENDING", "În așteptare"), ("PROCESSING", "În curs"), ("SENT", "Trimis"), ("FAILED", "Eșuat"), ("CANCELED", "Anulat")], default="PENDING", max_length=16, verbose_name="Stare")),
                ("attempts", models.PositiveIntegerField(default=0)),
                ("last_error", models.TextField(blank=True)),
                ("sent_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("clasificare", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notificari", to="taskapp.clasificare")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notificari_clasificari", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "indexes": [
                    models.Index(fields=["status", "send_at"], name="idx_ncl_status_send"),
                    models.Index(fields=["user", "status"], name="idx_ncl_user_status"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("clasificare", "user", "zile_inainte"), name="uq_notif_clasif_user_prag"),
                ],
            },
        ),
    ]
