from django.urls import path

from . import views, views_acces

urlpatterns = [
    path("unitati/", views.unitati_view, name="unitati"),
    # Administrare: acces pe unități, roluri și grupuri (Evidență)
    path("administrare/acces/", views_acces.acces_view, name="evidenta_acces"),
    path("administrare/roluri/", views_acces.roluri_grupuri_view, {"fila": "roluri"}, name="evidenta_roluri"),
    path("administrare/roluri/nou/", views_acces.rol_form_view, name="evidenta_rol_nou"),
    path("administrare/roluri/<int:rol_id>/", views_acces.rol_form_view, name="evidenta_rol"),
    path(
        "administrare/grupuri-evidenta/",
        views_acces.roluri_grupuri_view,
        {"fila": "grupuri"},
        name="evidenta_grupuri",
    ),
    path("administrare/grupuri-evidenta/nou/", views_acces.grup_form_view, name="evidenta_grup_nou"),
    path("administrare/grupuri-evidenta/<int:grup_id>/", views_acces.grup_form_view, name="evidenta_grup"),
    path("evidenta/expirari/", views.expirari_anuale_view, name="expirari_anuale"),
    path("evidenta/expirari/<int:year>/", views.expirari_anuale_view, name="expirari_anuale_year"),
    path("unitati/<int:unitate_id>/", views.unitate_evidenta_view, name="unitate_evidenta"),
    path("unitati/<int:unitate_id>/personal/adauga/", views.persoana_create_view, name="persoana_create"),
    path("personal/<int:persoana_id>/", views.persoana_detail_view, name="persoana_detail"),
    path("personal/<int:persoana_id>/editeaza/", views.persoana_edit_view, name="persoana_edit"),
    path("personal/<int:persoana_id>/licenta/", views.persoana_licenta_view, name="persoana_licenta"),
    path(
        "personal/<int:persoana_id>/licenta/sterge/",
        views.persoana_licenta_delete_view,
        name="persoana_licenta_delete",
    ),
    path("personal/<int:persoana_id>/sterge/", views.persoana_delete_view, name="persoana_delete"),
    path(
        "personal/<int:persoana_id>/clasificari/adauga/",
        views.clasificare_create_view,
        name="clasificare_create",
    ),
    path("clasificari/<int:clasificare_id>/editeaza/", views.clasificare_edit_view, name="clasificare_edit"),
    path(
        "clasificari/<int:clasificare_id>/sterge/", views.clasificare_delete_view, name="clasificare_delete"
    ),
    path("unitati/<int:unitate_id>/import/", views.import_clasificari_view, name="import_clasificari"),
    path(
        "unitati/<int:unitate_id>/export/anul-viitor/",
        views.export_anul_viitor_view,
        name="export_anul_viitor",
    ),
    path("unitati/<int:unitate_id>/export/complet/", views.export_complet_view, name="export_complet"),
]
