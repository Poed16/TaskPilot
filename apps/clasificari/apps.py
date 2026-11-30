from django.apps import AppConfig

from apps.nucleu.module import ModulTaskPilot


class ClasificariConfig(ModulTaskPilot, AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.clasificari"
    label = "clasificari"  # eticheta istorică: tabelele și migrările o folosesc
    verbose_name = "Clasificări (Evidență)"
    nume_interfata = "Evidență"
    ordine = 20

    def ready(self):
        from . import signals  # noqa

    def context_panou(self, user):
        from datetime import timedelta

        from django.utils import timezone

        from .models import Clasificare
        from .views import _has_evidence_access, _unitati_vizibile

        if not _has_evidence_access(user):
            return {"unit_count": 0, "classification_30": 0, "classification_expired": 0}

        visible_ids = list(_unitati_vizibile(user).values_list("id", flat=True))
        azi = timezone.localdate()
        in_scope = Clasificare.objects.filter(persoana__unitate_id__in=visible_ids)
        return {
            "unit_count": len(visible_ids),
            "classification_30": in_scope.filter(
                data_expirare__gte=azi,
                data_expirare__lte=azi + timedelta(days=30),
            ).count(),
            "classification_expired": in_scope.filter(data_expirare__lt=azi).count(),
        }

    def context_profil(self, user):
        from .models import PersoanaUnitate

        return {
            "personal_records": (
                PersoanaUnitate.objects.filter(utilizator=user)
                .select_related("unitate")
                .prefetch_related("clasificari")
                .order_by("unitate__denumire", "nume_complet")
            ),
        }

    def sectiune_utilizator(self, request, user):
        from apps.nucleu.models import UnitateMilitara
        from apps.nucleu.module import SectiuneUtilizator

        from .models import AccesGrupUnitate, AccesUnitate, GrupEvidenta, RolEvidenta

        membru = set(user.grupuri_evidenta.values_list("id", flat=True))
        return SectiuneUtilizator(
            cheie="evidenta",
            titlu="Evidență",
            template="clasificari/admin_utilizator.html",
            context={
                "accese": AccesUnitate.objects.filter(user=user)
                .select_related("unitate", "unitate__parinte", "rol_evidenta")
                .order_by("unitate__denumire"),
                "grupuri": [(g, g.id in membru) for g in GrupEvidenta.objects.order_by("nume")],
                "prin_grupuri": AccesGrupUnitate.objects.filter(grup__membri=user)
                .select_related("grup", "unitate", "unitate__parinte", "rol")
                .order_by("grup__nume", "unitate__denumire"),
                "unitati": UnitateMilitara.objects.filter(activa=True)
                .select_related("parinte")
                .order_by("denumire"),
                "roluri": RolEvidenta.objects.order_by("nume"),
            },
        )

    def salveaza_utilizator(self, request, user):
        from django.shortcuts import get_object_or_404

        from apps.nucleu.models import UnitateMilitara

        from .models import AccesUnitate, GrupEvidenta, RolEvidenta

        actiune = request.POST.get("actiune")
        if actiune == "rol":
            unitate = get_object_or_404(UnitateMilitara, id=request.POST.get("unitate"))
            rol = get_object_or_404(RolEvidenta, id=request.POST.get("rol"))
            acces = AccesUnitate.objects.filter(user=user, unitate=unitate).first() or AccesUnitate(
                user=user, unitate=unitate
            )
            acces.rol_evidenta = rol
            acces.save()
            return f"Evidență: {rol} pe {unitate.denumire}."
        if actiune == "sterge":
            get_object_or_404(AccesUnitate, id=request.POST.get("acces"), user=user).delete()
            return "Evidență: accesul a fost scos."
        if actiune == "grupuri":
            alese = set(map(int, request.POST.getlist("grupuri")))
            actuale = set(user.grupuri_evidenta.values_list("id", flat=True))
            user.grupuri_evidenta.remove(*GrupEvidenta.objects.filter(id__in=actuale - alese))
            user.grupuri_evidenta.add(*GrupEvidenta.objects.filter(id__in=alese - actuale))
            return "Evidență: grupurile au fost actualizate."
        return None

    def rezumat_utilizator(self, user):
        n_unitati = user.acces_unitati.count()
        n_grupuri = user.grupuri_evidenta.count()
        parti = []
        if n_unitati:
            parti.append(f"{n_unitati} {'unitate' if n_unitati == 1 else 'unități'}")
        if n_grupuri:
            parti.append(f"{n_grupuri} {'grup' if n_grupuri == 1 else 'grupuri'}")
        return " · ".join(parti)

    def reprogrameaza_notificari(self):
        from .utils import reprogrameaza_toate

        return f"{reprogrameaza_toate()} persoane din evidență"

    def proceseaza_notificari(self):
        from .reminders import proceseaza_notificari_clasificari

        return proceseaza_notificari_clasificari()
