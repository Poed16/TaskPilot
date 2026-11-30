from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0011_merge_0010_branches"),
    ]

    operations = [
        migrations.RenameIndex(
            model_name="notification",
            old_name="idx_ncl_status_send",
            new_name="taskapp_not_status_002a0f_idx",
        ),
        migrations.RenameIndex(
            model_name="notification",
            old_name="idx_ncl_user_status",
            new_name="taskapp_not_user_id_b8fb7c_idx",
        ),
    ]
