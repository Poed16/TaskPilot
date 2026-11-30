from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0012_restore_notification_index_names"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="userprofile",
            options={
                "verbose_name": "Profil utilizator",
                "verbose_name_plural": "Profiluri utilizatori",
            },
        ),
        migrations.AlterModelOptions(
            name="task",
            options={
                "verbose_name": "Sarcină",
                "verbose_name_plural": "Sarcini",
            },
        ),
        migrations.AlterModelOptions(
            name="notification",
            options={
                "verbose_name": "Notificare sarcină",
                "verbose_name_plural": "Notificări sarcini",
            },
        ),
        migrations.AlterModelOptions(
            name="taskshare",
            options={
                "verbose_name": "Partajare sarcină",
                "verbose_name_plural": "Partajări sarcini",
            },
        ),
        migrations.AlterModelOptions(
            name="unitatemilitara",
            options={
                "ordering": ["denumire"],
                "verbose_name": "Unitate militară",
                "verbose_name_plural": "Unități militare",
            },
        ),
        migrations.AlterModelOptions(
            name="accesunitate",
            options={
                "ordering": ["unitate__denumire", "user__username"],
                "verbose_name": "Acces la unitate",
                "verbose_name_plural": "Accese la unități",
            },
        ),
        migrations.AlterModelOptions(
            name="persoanaunitate",
            options={
                "ordering": ["nume_complet"],
                "verbose_name": "Persoană",
                "verbose_name_plural": "Personal",
            },
        ),
        migrations.AlterModelOptions(
            name="clasificare",
            options={
                "ordering": ["data_expirare", "persoana__nume_complet"],
                "verbose_name": "Clasificare",
                "verbose_name_plural": "Clasificări",
            },
        ),
        migrations.AlterModelOptions(
            name="notificareclasificare",
            options={
                "verbose_name": "Notificare clasificare",
                "verbose_name_plural": "Notificări clasificări",
            },
        ),
        migrations.AlterModelOptions(
            name="notificarepersoanaclasificare",
            options={
                "verbose_name": "Notificare personal",
                "verbose_name_plural": "Notificări personal",
            },
        ),
    ]
