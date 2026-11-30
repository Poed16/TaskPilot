from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0013_romanian_admin_labels"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="accesunitate",
            options={
                "ordering": ["unitate__denumire", "user__username"],
                "verbose_name": "Permisiune unitate",
                "verbose_name_plural": "Permisiuni unități",
            },
        ),
    ]
