from django.urls import path

from . import views

app_name = "jurnal"

urlpatterns = [
    path("", views.jurnal, name="activitate"),
    path("aplicatie/", views.jurnal, {"fila": "aplicatie"}, name="aplicatie"),
    path("fisiere/", views.jurnal, {"fila": "fisiere"}, name="fisiere"),
]
