from django.contrib.auth import views as auth_views
from django.urls import path

from . import views, views_admin

urlpatterns = [
    path("", views.root, name="root"),
    path("health/", views.health_view, name="health"),
    path("panou/", views.dashboard_view, name="dashboard"),
    path("autentificare/", views.login_view, name="login"),
    path("inregistrare/", views.register_view, name="register"),
    path("delogare/", views.logout_view, name="logout"),
    path("profil/", views.profile_view, name="profile"),
    path("setari/", views.settings_view, name="settings"),
    path("administrare/permisiuni/", views.permisiuni_view, name="permisiuni_unitati"),
    path("administrare/utilizatori/", views_admin.utilizatori_view, name="admin_utilizatori"),
    path("administrare/utilizatori/nou/", views_admin.utilizator_nou_view, name="admin_utilizator_nou"),
    path("administrare/utilizatori/<int:user_id>/", views_admin.utilizator_view, name="admin_utilizator"),
    path("administrare/setari/", views.setari_aplicatie_view, name="setari_aplicatie"),
    path(
        "am-uitat-parola/",
        auth_views.PasswordResetView.as_view(
            template_name="registration/password_reset_form.html",
            email_template_name="registration/password_reset_email.txt",
            subject_template_name="registration/password_reset_subject.txt",
            success_url="/am-uitat-parola/trimis/",
        ),
        name="password_reset",
    ),
    path(
        "am-uitat-parola/trimis/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="registration/password_reset_done.html",
        ),
        name="password_reset_done",
    ),
    path(
        "resetare-parola/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="registration/password_reset_confirm.html",
            success_url="/resetare-parola/finalizat/",
        ),
        name="password_reset_confirm",
    ),
    path(
        "resetare-parola/finalizat/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="registration/password_reset_complete.html",
        ),
        name="password_reset_complete",
    ),
]
