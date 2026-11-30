from django.apps import AppConfig


class NucleuConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.nucleu"
    label = "nucleu"  # eticheta istorică: tabelele și migrările o folosesc
    verbose_name = "Nucleu (comun)"

    def ready(self):
        from . import signals  # noqa
