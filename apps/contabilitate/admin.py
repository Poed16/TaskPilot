from django.contrib import admin

from .models import AccesContabilitate, Document, Gestiune, Inregistrare, PersoanaDocument, Registru


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "tip",
        "nume_document",
        "data_document",
        "unitate_ref",
        "gestiune",
        "stare",
        "creat_de",
        "creat_la",
    )
    list_filter = ("tip", "stare", "data_document", "gestiune_ref")
    search_fields = ("nume_document", "unitate", "unitate_ref__denumire", "unitate_ref__indicativ")
    readonly_fields = (
        "tip",
        "data_document",
        "nume_document",
        "unitate",
        "unitate_ref",
        "gestiune",
        "gestiune_ref",
        "antet",
        "pozitii",
        "stare",
        "creat_de",
        "creat_la",
        "modificat_la",
    )

    def has_add_permission(self, request):
        return False  # Formularul dedicat verifică pozițiile și antetul.

    def has_delete_permission(self, request, obj=None):
        return bool(obj and obj.stare == Document.Stare.CIORNA and request.user.is_superuser)


@admin.register(Inregistrare)
class InregistrareAdmin(admin.ModelAdmin):
    list_display = ("numar", "document", "data_ora", "operator")
    ordering = ("-numar",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Registru)
class RegistruAdmin(admin.ModelAdmin):
    list_display = ("id", "ultimul_numar")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        # Numărul inițial poate fi corectat înaintea primei înregistrări.
        return bool(request.user.is_superuser and not Inregistrare.objects.exists())


@admin.register(AccesContabilitate)
class AccesContabilitateAdmin(admin.ModelAdmin):
    list_display = ("user", "unitate", "rol", "created_at")
    list_filter = ("rol", "unitate")
    search_fields = ("user__username", "unitate__denumire", "unitate__indicativ")


@admin.register(Gestiune)
class GestiuneAdmin(admin.ModelAdmin):
    list_display = ("denumire", "unitate", "categorie", "ordine", "activa")
    list_filter = ("unitate", "categorie", "activa")
    list_editable = ("ordine", "activa")
    search_fields = ("denumire",)


@admin.register(PersoanaDocument)
class PersoanaDocumentAdmin(admin.ModelAdmin):
    list_display = ("nume", "unitate", "activa")
    list_filter = ("activa", "unitate")
    search_fields = ("nume", "unitate__denumire")
