from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from .forms import RegisterForm, SettingsForm
from .module import module_taskpilot
from .utils import este_admin


@never_cache
def health_view(request: HttpRequest) -> JsonResponse:
    """
    Verificare de sănătate pentru scripturile de instalare/actualizare și monitorizare.
    Fără autentificare; nu expune date, doar starea aplicației și a bazei de date.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        db_ok = True
    except Exception:
        db_ok = False
    return JsonResponse(
        {"status": "ok" if db_ok else "eroare", "database": db_ok, "version": settings.TASKPILOT_VERSION},
        status=200 if db_ok else 503,
    )


def root(request: HttpRequest) -> HttpResponse:
    return redirect("dashboard") if request.user.is_authenticated else redirect("login")


@login_required
def dashboard_view(request: HttpRequest) -> HttpResponse:
    context = {}
    for modul in module_taskpilot():
        context.update(modul.context_panou(request.user))
    return render(request, "nucleu/dashboard.html", context)


def login_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect("dashboard")
        messages.error(
            request, getattr(request, "motiv_autentificare", "") or "Utilizator sau parolă incorecte."
        )

    from .active_directory import activ, sufixe

    return render(request, "nucleu/login.html", {"ad_activ": activ(), "ad_sufix": (sufixe() or [""])[0]})


def register_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Cont creat. Te poți autentifica.")
            return redirect("login")
    else:
        form = RegisterForm()

    return render(request, "nucleu/register.html", {"form": form})


@login_required
def logout_view(request: HttpRequest) -> HttpResponse:
    # doar POST (cu CSRF), ca un link extern să nu poată deloga utilizatorul
    if request.method == "POST":
        logout(request)
        return redirect("login")
    return redirect("dashboard")


@login_required
def profile_view(request: HttpRequest) -> HttpResponse:
    context = {}
    for modul in module_taskpilot():
        context.update(modul.context_profil(request.user))
    return render(request, "nucleu/profile.html", context)


@login_required
def settings_view(request: HttpRequest) -> HttpResponse:
    profile = request.user.profile
    if request.method == "POST":
        form = SettingsForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Setările au fost salvate.")
            return redirect("settings")
    else:
        form = SettingsForm(instance=profile)

    return render(request, "nucleu/settings.html", {"form": form})


@login_required
def permisiuni_view(request: HttpRequest) -> HttpResponse:
    """Vechea pagină „Permisiuni”: drepturile se administrează acum din Utilizatori."""
    if not este_admin(request.user):
        return HttpResponseForbidden("Doar administratorii au acces aici.")
    return redirect("admin_utilizatori")


@login_required
def setari_aplicatie_view(request: HttpRequest) -> HttpResponse:
    """Setările globale ale aplicației (doar administratorul global)."""
    if not este_admin(request.user):
        return HttpResponseForbidden("Doar administratorul global poate modifica setările aplicației.")

    from django.conf import settings as django_settings
    from django.core.mail import send_mail

    from apps.jurnal.jurnal import Actiune, Modul, activitate, compara, fotografie

    from . import conexiune_db
    from .forms import ConexiuneDbForm, SetariAplicatieForm
    from .models import SetariAplicatie
    from .utils import email_for_user

    # ---- conexiunea la SQL Server (formular separat, scris în .env)
    in_fisier = conexiune_db.din_fisier() or conexiune_db.curenta()
    initial_db = {
        "host": in_fisier.host,
        "port": in_fisier.port or 1433,
        "nume": in_fisier.nume,
        "utilizator": in_fisier.utilizator,
        "driver": in_fisier.driver,
    }
    este_db = request.method == "POST" and request.POST.get("sectiune") == "db"
    form_db = ConexiuneDbForm(
        request.POST if este_db else None, initial=initial_db, drivere=conexiune_db.drivere()
    )
    if este_db and form_db.is_valid():
        d = form_db.cleaned_data
        noua = conexiune_db.Conexiune(
            host=d["host"].strip(),
            port=str(d["port"]),
            nume=d["nume"].strip(),
            utilizator=d["utilizator"].strip(),
            parola=d["parola"] or in_fisier.parola,
            driver=d["driver"],
        )
        reusit, mesaj = conexiune_db.testeaza(noua)
        (messages.success if reusit else messages.error)(request, mesaj)
        if request.POST.get("actiune_db") == "salveaza":
            if reusit or d["salveaza_oricum"]:
                copie = conexiune_db.salveaza(noua)
                activitate(
                    Modul.ADMINISTRARE,
                    Actiune.SETARI,
                    "Conexiunea la baza de date",
                    text=f"{noua.host}:{noua.port} / {noua.nume} (utilizator {noua.utilizator})"
                    + ("" if reusit else "; salvată deși testul nu a reușit"),
                )
                messages.success(
                    request,
                    f"Conexiunea a fost salvată în {conexiune_db.fisier_env()}"
                    + (f" (copia veche: {copie.name})" if copie else "")
                    + ". Se aplică după repornirea serviciilor TaskPilot (web și notificări).",
                )
            else:
                messages.error(
                    request,
                    "Nu am salvat: conexiunea nu a reușit. Verifică datele sau bifează „Salvează chiar dacă…”.",
                )
        return redirect(f"{request.path}#baza-de-date")

    setari = SetariAplicatie.curente()
    inainte = fotografie(setari)
    form = SetariAplicatieForm(
        request.POST if not este_db and request.method == "POST" else None, instance=setari
    )
    if request.method == "POST" and not este_db and form.is_valid():
        setari = form.save(commit=False)
        setari.modificat_de = request.user
        setari.save()
        if modificari := compara(inainte, fotografie(setari)):
            activitate(Modul.ADMINISTRARE, Actiune.SETARI, "Setări aplicație", modificari=modificari)
        messages.success(request, "Setările au fost salvate.")
        if request.POST.get("actiune") == "test":
            destinatar = email_for_user(request.user)
            if not destinatar:
                messages.error(request, "Contul tău nu are adresă de email: completează-o în Setări.")
            else:
                try:
                    send_mail(
                        "TaskPilot: email de test",
                        "Acesta este un email de test trimis din Setări aplicație.\n\n— TaskPilot",
                        django_settings.DEFAULT_FROM_EMAIL,
                        [destinatar],
                        fail_silently=False,
                    )
                    messages.success(request, f"Emailul de test a fost trimis la {destinatar}.")
                except Exception as ex:  # afișăm motivul (server, port, autentificare...)
                    messages.error(request, f"Emailul de test nu a putut fi trimis: {ex}")
        return redirect("setari_aplicatie")

    return render(
        request,
        "nucleu/setari_aplicatie.html",
        {
            "form": form,
            "setari": setari,
            "are_parola": bool(setari.email_host_password),
            "parola_citibila": setari.parola() is not None,
            "env_host": django_settings.EMAIL_HOST,
            "form_db": form_db,
            "db_curenta": conexiune_db.curenta(),
            "db_fisier": in_fisier,
            "db_cale": conexiune_db.fisier_env(),
            "db_repornire": (
                in_fisier.host,
                str(in_fisier.port),
                in_fisier.nume,
                in_fisier.utilizator,
                in_fisier.driver,
            )
            != (
                conexiune_db.curenta().host,
                str(conexiune_db.curenta().port),
                conexiune_db.curenta().nume,
                conexiune_db.curenta().utilizator,
                conexiune_db.curenta().driver,
            ),
        },
    )
