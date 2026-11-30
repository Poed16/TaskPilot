from django.contrib import admin

from .models import Activitate, EvenimentAplicatie, StareServiciu


class DoarCitire(admin.ModelAdmin):
    """Jurnalul nu se modifică din admin: se citește (și se curăță prin curata_jurnal)."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Activitate)
class ActivitateAdmin(DoarCitire):
    list_display = ("moment", "utilizator", "modul", "actiune", "obiect", "unitate_nume", "ip")
    list_filter = ("modul", "actiune")
    search_fields = ("utilizator", "obiect", "unitate_nume")
    date_hierarchy = "moment"


@admin.register(EvenimentAplicatie)
class EvenimentAplicatieAdmin(DoarCitire):
    list_display = ("moment", "nivel", "proces", "sursa", "mesaj")
    list_filter = ("nivel", "proces")
    search_fields = ("mesaj", "sursa", "cale")
    date_hierarchy = "moment"


@admin.register(StareServiciu)
class StareServiciuAdmin(DoarCitire):
    list_display = ("nume", "pornit_la", "ultimul_semnal", "oprit_la", "versiune", "gazda", "pid")
