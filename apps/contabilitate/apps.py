from django.apps import AppConfig

from apps.nucleu.module import ModulTaskPilot


class ContabilitateConfig(ModulTaskPilot, AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.contabilitate"
    label = "contabilitate"  # eticheta istorică: tabelele și migrările o folosesc
    verbose_name = "Contabilitate"
    ordine = 30

    def ready(self):
        from . import signals  # noqa: F401

    def sectiune_utilizator(self, request, user):
        from apps.nucleu.models import UnitateMilitara
        from apps.nucleu.module import SectiuneUtilizator

        from .models import AccesContabilitate

        return SectiuneUtilizator(
            cheie="contabilitate",
            titlu="Contabilitate",
            template="contabilitate/admin_utilizator.html",
            context={
                "accese": AccesContabilitate.objects.filter(user=user)
                .select_related("unitate")
                .order_by("unitate__denumire"),
                # contabilitatea lucrează pe unitățile principale (fără părinte)
                "unitati": UnitateMilitara.objects.filter(activa=True, parinte__isnull=True).order_by(
                    "denumire"
                ),
                "roluri": AccesContabilitate.Rol.choices,
            },
        )

    def salveaza_utilizator(self, request, user):
        from django.shortcuts import get_object_or_404

        from apps.nucleu.models import UnitateMilitara

        from .models import AccesContabilitate

        actiune = request.POST.get("actiune")
        if actiune == "rol":
            unitate = get_object_or_404(UnitateMilitara, id=request.POST.get("unitate"), parinte__isnull=True)
            rol = request.POST.get("rol")
            if rol not in AccesContabilitate.Rol.values:
                return None
            AccesContabilitate.objects.update_or_create(user=user, unitate=unitate, defaults={"rol": rol})
            return f"Contabilitate: {AccesContabilitate.Rol(rol).label} pe {unitate.denumire}."
        if actiune == "sterge":
            get_object_or_404(AccesContabilitate, id=request.POST.get("acces"), user=user).delete()
            return "Contabilitate: accesul a fost scos."
        return None

    def rezumat_utilizator(self, user):
        n = user.acces_contabilitate.count()
        return f"{n} {'unitate' if n == 1 else 'unități'}" if n else ""
