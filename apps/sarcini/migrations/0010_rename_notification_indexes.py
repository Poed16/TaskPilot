from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0009_persoana_date_suplimentare"),
    ]

    operations = [
        migrations.RenameIndex(
            model_name="notification",
            old_name="taskapp_not_status_002a0f_idx",
            new_name="idx_ncl_status_send",
        ),
        migrations.RenameIndex(
            model_name="notification",
            old_name="taskapp_not_user_id_b8fb7c_idx",
            new_name="idx_ncl_user_status",
        ),
    ]
