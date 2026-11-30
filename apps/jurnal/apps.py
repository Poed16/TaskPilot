from django.apps import AppConfig


class JurnalConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.jurnal"
    label = "jurnal"
    verbose_name = "Jurnal"

    def ready(self):
        from . import signals  # noqa
