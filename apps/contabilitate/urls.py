from django.urls import path

from . import views

app_name = "contabilitate"

urlpatterns = [
    path("", views.lista, name="list"),
    path("registru/", views.registru, name="registry"),
    path("registru/<str:tip>/", views.registru, name="registry_type"),
    path("liste/", views.liste, name="lists"),
    path("nou/<str:tip>/", views.creare, name="create"),
    path("<int:pk>/", views.detaliu, name="detail"),
    path("<int:pk>/editeaza/", views.editare, name="edit"),
    path("<int:pk>/inregistreaza/", views.inregistrare, name="register"),
    path("<int:pk>/sterge/", views.stergere, name="delete"),
    path("<int:pk>/export.xlsx", views.export, name="export"),
]
