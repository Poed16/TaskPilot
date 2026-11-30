"""
Administrare > Utilizatori: toți utilizatorii și, pe pagina fiecăruia, tot ce ține de el
(cont, rolul Admin, drepturile din fiecare modul).

Secțiunile modulelor vin din ModulTaskPilot.sectiune_utilizator / salveaza_utilizator,
astfel încât nucleul nu depinde de module. Doar administratorii (rolul Admin sau superuser).
"""

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from apps.jurnal.jurnal import Actiune, Modul, activitate

from .models import UserProfile
from .module import module_taskpilot
from .utils import email_for_user, este_admin

User = get_user_model()


def _valoare(v):
    if isinstance(v, bool):
        return "Da" if v else "Nu"
    return str(v or "")


def _refuz(request):
    return None if este_admin(request.user) else HttpResponseForbidden("Doar administratorii au acces aici.")


class ContForm(forms.Form):
    first_name = forms.CharField(label="Prenume", max_length=150, required=False)
    last_name = forms.CharField(label="Nume", max_length=150, required=False)
    email = forms.EmailField(label="Email cont", required=False)
    email_to = forms.EmailField(
        label="Email pentru notificări", required=False, help_text="Gol = se folosește emailul contului."
    )
    is_active = forms.BooleanField(label="Cont activ", required=False)
    este_admin = forms.BooleanField(
        label="Administrator TaskPilot",
        required=False,
        help_text="Vede și modifică tot și administrează utilizatorii, accesul și setările.",
    )
    parola_noua = forms.CharField(
        label="Parolă nouă",
        required=False,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
        help_text="Gol = parola rămâne aceeași.",
    )

    def __init__(self, *args, user=None, autor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user, self.autor = user, autor
        if user is not None and user.is_superuser:
            self.fields["este_admin"].disabled = True
            self.fields["este_admin"].help_text = "Superuser: este administrator implicit."
        if user is not None and user == autor:
            # nimeni nu își poate lua singur accesul de administrator
            self.fields["is_active"].disabled = True
            self.fields["este_admin"].disabled = True

    def clean_parola_noua(self):
        parola = self.cleaned_data.get("parola_noua")
        if parola:
            validate_password(parola, self.user)
        return parola


class UtilizatorNouForm(forms.Form):
    username = forms.CharField(label="Utilizator", max_length=150)
    email = forms.EmailField(label="Email", required=False)
    parola = forms.CharField(
        label="Parolă", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"})
    )
    este_admin = forms.BooleanField(label="Administrator TaskPilot", required=False)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Există deja un utilizator cu acest nume.")
        return username

    def clean_parola(self):
        parola = self.cleaned_data["parola"]
        validate_password(parola)
        return parola


@login_required
def utilizatori_view(request: HttpRequest) -> HttpResponse:
    if refuz := _refuz(request):
        return refuz
    q = request.GET.get("q", "").strip()
    filtru = request.GET.get("filtru", "")
    useri = User.objects.select_related("profile").order_by("username")
    if q:
        useri = useri.filter(
            Q(username__icontains=q)
            | Q(first_name__icontains=q)
            | Q(last_name__icontains=q)
            | Q(email__icontains=q)
        )
    if filtru == "admin":
        useri = useri.filter(Q(is_superuser=True) | Q(profile__este_admin=True))
    elif filtru == "inactivi":
        useri = useri.filter(is_active=False)

    module = list(module_taskpilot())
    randuri = [
        {
            "user": u,
            "admin": u.is_superuser or bool(getattr(getattr(u, "profile", None), "este_admin", False)),
            "email": email_for_user(u),
            "module": [(m.nume_afisat, m.rezumat_utilizator(u)) for m in module],
        }
        for u in useri[:500]
    ]
    return render(
        request,
        "nucleu/admin/utilizatori.html",
        {
            "randuri": randuri,
            "q": q,
            "filtru": filtru,
            "module": [m.nume_afisat for m in module],
        },
    )


@login_required
def utilizator_nou_view(request: HttpRequest) -> HttpResponse:
    if refuz := _refuz(request):
        return refuz
    form = UtilizatorNouForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        user = User.objects.create_user(d["username"], d["email"], d["parola"])
        if d["este_admin"]:
            UserProfile.objects.filter(user=user).update(este_admin=True)
        activitate(
            Modul.ADMINISTRARE,
            Actiune.ADAUGARE,
            f"Utilizatorul {user.username}",
            text="Cont nou" + (", administrator." if d["este_admin"] else "."),
        )
        messages.success(
            request, f"Utilizatorul {user.username} a fost creat. Dă-i acum accesul de care are nevoie."
        )
        return redirect("admin_utilizator", user_id=user.id)
    return render(request, "nucleu/admin/utilizator_nou.html", {"form": form})


@login_required
def utilizator_view(request: HttpRequest, user_id: int) -> HttpResponse:
    if refuz := _refuz(request):
        return refuz
    user = get_object_or_404(User.objects.select_related("profile"), id=user_id)
    profil, _ = UserProfile.objects.get_or_create(user=user)
    module = list(module_taskpilot())

    initial = {
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "email_to": profil.email_to,
        "is_active": user.is_active,
        "este_admin": profil.este_admin or user.is_superuser,
    }
    trimis = request.method == "POST" and request.POST.get("modul") == "cont"
    form = ContForm(request.POST if trimis else None, initial=initial, user=user, autor=request.user)

    if trimis and form.is_valid():
        d = form.cleaned_data
        user.first_name, user.last_name, user.email = d["first_name"], d["last_name"], d["email"]
        if user != request.user:
            user.is_active = d["is_active"]
        if d["parola_noua"]:
            user.set_password(d["parola_noua"])
        user.save()  # semnalele reprogramează notificările dacă emailul / starea s-au schimbat
        profil.email_to = d["email_to"]
        if user != request.user and not user.is_superuser:
            profil.este_admin = d["este_admin"]
        profil.save()
        modificari = [
            [str(form.fields[camp].label), _valoare(initial.get(camp)), _valoare(d.get(camp))]
            for camp in form.changed_data
            if camp != "parola_noua" and not form.fields[camp].disabled
        ]
        if d["parola_noua"]:
            modificari.append(["Parolă", "", "(schimbată)"])
        if modificari:
            activitate(
                Modul.ADMINISTRARE, Actiune.MODIFICARE, f"Utilizatorul {user.username}", modificari=modificari
            )
        messages.success(request, "Contul a fost actualizat.")
        return redirect("admin_utilizator", user_id=user.id)

    if request.method == "POST" and not trimis:
        cheie = request.POST.get("modul")
        for modul in module:
            sectiune = modul.sectiune_utilizator(request, user)
            if sectiune and sectiune.cheie == cheie:
                mesaj = modul.salveaza_utilizator(request, user)
                if mesaj:
                    activitate(
                        Modul.ADMINISTRARE, Actiune.DREPTURI, f"Utilizatorul {user.username}", text=mesaj
                    )
                    messages.success(request, mesaj)
                break
        return redirect(f"{request.path}#{cheie}")

    sectiuni = [s for m in module if (s := m.sectiune_utilizator(request, user))]
    return render(
        request,
        "nucleu/admin/utilizator.html",
        {"u": user, "profil": profil, "form": form, "sectiuni": sectiuni, "u_admin": este_admin(user)},
    )
