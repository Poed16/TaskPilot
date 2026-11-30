import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0007_expand_clasificare_full_table"),
    ]

    operations = [
        migrations.AddField(
            model_name="persoanaunitate",
            name="email_notificari",
            field=models.EmailField(blank=True, max_length=254, verbose_name="Email pentru notificări"),
        ),
        migrations.AddField(
            model_name="persoanaunitate",
            name="zile_notificare_expirare",
            field=models.PositiveIntegerField(default=30, verbose_name="Notificare cu câte zile înainte"),
        ),
        migrations.CreateModel(
            name="NotificarePersoanaClasificare",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("email_destinatar", models.EmailField(max_length=254, verbose_name="Email destinatar")),
                ("zile_inainte", models.PositiveIntegerField(verbose_name="Cu câte zile înainte")),
                ("send_at", models.DateTimeField(verbose_name="De trimis la")),
                ("status", models.CharField(choices=[("PENDING", "În așteptare"), ("PROCESSING", "În curs"), ("SENT", "Trimis"), ("FAILED", "Eșuat"), ("CANCELED", "Anulat")], default="PENDING", max_length=16, verbose_name="Stare")),
                ("attempts", models.PositiveIntegerField(default=0)),
                ("last_error", models.TextField(blank=True)),
                ("sent_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("clasificare", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notificari_persoana", to="taskapp.clasificare")),
                ("persoana", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notificari_clasificari", to="taskapp.persoanaunitate")),
            ],
            options={
                "indexes": [
                    models.Index(fields=["status", "send_at"], name="idx_npc_status_send"),
                    models.Index(fields=["persoana", "status"], name="idx_npc_pers_status"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("clasificare", "persoana", "zile_inainte"), name="uq_notif_pers_clasif_prag"),
                ],
            },
        ),
    ]
