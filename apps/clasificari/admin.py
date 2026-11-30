"""
Interfața Django (/admin/) pentru evidență.

Formularele refolosesc regulile din formularele aplicației: clasa deținută + data,
vechimea pe bucăți, valabilitățile completate implicit (certificatul: data clasei + 4 ani;
probele: data susținerii + 4 / + 2 ani) și modificabile.
Cozile de notificări sunt doar de consultat: rândurile le scrie aplicația, iar un
rând „Trimis” șters ar face ca emailul să plece din nou.
"""

from django.contrib import admin

from .forms import ClasificareForm, LicentaForm, PersoanaUnitateForm
from .models import (
    AccesGrupUnitate,
    AccesUnitate,
    Clasificare,
    GrupEvidenta,
    NotificareClasificare,
    NotificareExpirare,
    NotificarePersoanaClasificare,
    PersoanaUnitate,
    RolEvidenta,
)


@admin.register(RolEvidenta)
class RolEvidentaAdmin(admin.ModelAdmin):
    list_display = (
        "nume",
        "cod",
        "poate_adauga",
        "poate_modifica",
        "poate_sterge",
        "poate_importa",
        "poate_exporta",
        "primeste_notificari",
        "poate_gestiona_acces",
    )

    def has_delete_permission(self, request, obj=None):
        return not (obj and obj.predefinit) and super().has_delete_permission(request, obj)


@admin.register(GrupEvidenta)
class GrupEvidentaAdmin(admin.ModelAdmin):
    list_display = ("nume", "activ", "created_at")
    filter_horizontal = ("membri",)
    search_fields = ("nume",)


@admin.register(AccesGrupUnitate)
class AccesGrupUnitateAdmin(admin.ModelAdmin):
    list_display = ("grup", "unitate", "rol", "created_at")
    list_filter = ("rol", "unitate")
    list_select_related = ("grup", "unitate", "rol")


@admin.register(AccesUnitate)
class AccesUnitateAdmin(admin.ModelAdmin):
    fields = ("user", "unitate", "rol_evidenta")  # coloana veche „rol” se completează singură
    list_display = ("user", "unitate", "rol_evidenta", "created_at")
    list_filter = ("rol_evidenta", "unitate")
    list_select_related = ("user", "unitate", "unitate__parinte")
    search_fields = ("user__username", "unitate__denumire", "unitate__indicativ")


class PersoanaAdminForm(PersoanaUnitateForm):
    """Datele persoanei + licența, cu aceleași reguli ca în aplicație."""

    class Meta(PersoanaUnitateForm.Meta):
        fields = PersoanaUnitateForm.Meta.fields + LicentaForm.Meta.fields
        widgets = LicentaForm.Meta.widgets
        help_texts = LicentaForm.Meta.help_texts

    clean = LicentaForm.clean  # aceeași verificare a datelor probelor


@admin.register(PersoanaUnitate)
class PersoanaUnitateAdmin(admin.ModelAdmin):
    form = PersoanaAdminForm
    list_display = (
        "nume_complet",
        "grad",
        "unitate",
        "functie",
        "valabilitate_proba_teoretica",
        "valabilitate_proba_practica",
        "zile_notificare_expirare",
        "utilizator",
        "activ",
    )
    fieldsets = (
        (
            "Date personale",
            {
                "fields": (
                    "unitate",
                    "grad",
                    "nume_complet",
                    "promotia",
                    "specialitatea_militara",
                    "functie",
                    ("vechime_ani", "vechime_pv", "vechime_pv_data"),
                    "vechime_text",
                )
            },
        ),
        ("Licență", {"fields": LicentaForm.Meta.fields}),
        (
            "Cont TaskPilot și notificări",
            {"fields": ("utilizator", "email_notificari", "zile_notificare_expirare", "activ")},
        ),
        (None, {"fields": ("date_suplimentare_json",)}),  # câmp ascuns: datele suplimentare rămân
    )
    list_filter = ("unitate", "activ", "promotia")
    list_select_related = ("unitate", "unitate__parinte", "utilizator")
    search_fields = ("nume_complet", "grad", "promotia", "specialitatea_militara", "functie")


class ClasificareAdminForm(ClasificareForm):
    field_order = ["persoana", *ClasificareForm.field_order]

    class Meta(ClasificareForm.Meta):
        fields = ("persoana", *ClasificareForm.Meta.fields)


@admin.register(Clasificare)
class ClasificareAdmin(admin.ModelAdmin):
    form = ClasificareAdminForm
    fields = (
        "persoana",
        "numar_certificat",
        "data_emitere",
        "data_expirare",
        "specialitatea_detinuta",
        "clasa_detinuta",
        "data_clasa_detinuta",
        "clasa_propusa",
        "nr_zile_activitati_aeronautice",
        "rezultat_ultima_verificare",
        "propunerea_comisiei",
        "observatii",
    )
    list_display = (
        "numar_certificat",
        "persoana",
        "data_expirare",
        "specialitatea_detinuta",
        "clasa_detinuta_data",
        "clasa_propusa",
    )
    list_filter = ("persoana__unitate", "data_expirare")
    list_select_related = ("persoana", "persoana__unitate")
    search_fields = (
        "numar_certificat",
        "persoana__nume_complet",
        "specialitatea_detinuta",
        "clasa_detinuta_data",
        "clasa_propusa",
        "rezultat_ultima_verificare",
        "propunerea_comisiei",
        "observatii",
    )


class CoadaAdmin(admin.ModelAdmin):
    """Coadă de emailuri: doar consultare; starea se poate schimba (ex. anulare)."""

    list_per_page = 100
    editabile = ("status",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields if f.name not in self.editabile]


@admin.register(NotificareExpirare)
class NotificareExpirareAdmin(CoadaAdmin):
    list_display = (
        "persoana",
        "tip",
        "data_expirare",
        "user",
        "email_destinatar",
        "send_at",
        "status",
        "attempts",
    )
    list_filter = ("status", "tip")
    list_select_related = ("persoana", "persoana__unitate", "user")
    search_fields = ("persoana__nume_complet", "email_destinatar", "user__username")


class CoadaVecheAdmin(CoadaAdmin):
    """Cozile dinainte de 1.2.0 (doar certificatul): păstrate pentru istoric."""

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(NotificareClasificare)
class NotificareClasificareAdmin(CoadaVecheAdmin):
    list_display = ("clasificare", "user", "zile_inainte", "send_at", "status", "attempts", "sent_at")
    list_filter = ("status", "zile_inainte")
    list_select_related = ("clasificare", "clasificare__persoana", "user")
    search_fields = ("user__username", "clasificare__numar_certificat", "clasificare__persoana__nume_complet")


@admin.register(NotificarePersoanaClasificare)
class NotificarePersoanaClasificareAdmin(CoadaVecheAdmin):
    list_display = (
        "persoana",
        "clasificare",
        "email_destinatar",
        "zile_inainte",
        "send_at",
        "status",
        "sent_at",
    )
    list_filter = ("status", "zile_inainte")
    list_select_related = ("persoana", "clasificare")
    search_fields = ("persoana__nume_complet", "email_destinatar", "clasificare__numar_certificat")
