from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("contabilitate/", include("apps.contabilitate.urls")),
    path("administrare/jurnal/", include("apps.jurnal.urls")),
    path("", include("apps.nucleu.urls")),
    path("", include("apps.sarcini.urls")),
    path("", include("apps.clasificari.urls")),
]
