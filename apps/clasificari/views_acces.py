"""
Accesul în Evidență: roluri definibile, grupuri și atribuirea lor pe unități.

- Acces pe unități (Administrare): arborele unităților; pentru unitatea aleasă se văd
  cine are acces direct (utilizatori și grupuri) și ce se moștenește de deasupra.
  Administratorii văd toate unitățile. Un rol cu „Administrează accesul” ajunge aici
  din pagina unității lui (butonul „Acces”) și lucrează doar pe unitățile pe care le
  administrează, fără să poată da mai mult decât are (vezi forms._AccesForm).
- Roluri și grupuri (Administrare): o singură pagină cu două file; doar administratorii.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, ProtectedError
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from apps.jurnal.jurnal import Actiune, Modul, activitate, compara, fotografie
from apps.nucleu.models import UnitateMilitara
from apps.nucleu.utils import ancestor_unit_ids, este_admin

from .drepturi import Drepturi, drepturi, unitati_cu_drept
from .forms import AccesGrupForm, AccesUtilizatorForm, GrupEvidentaForm, RolEvidentaForm
from .models import AccesGrupUnitate, AccesUnitate, GrupEvidenta, RolEvidenta


def _doar_admin(user):
    return None if este_admin(user) else HttpResponseForbidden("Doar administratorii au acces aici.")


def _poate_sterge(autor, acces, rol, user_id=None) -> bool:
    """Un administrator de unitate nu poate scoate un acces cu mai multe drepturi decât are el
    și nici propriul acces; administratorii pot orice."""
    if este_admin(autor):
        return True
    ale_mele = drepturi(autor, acces.unitate)
    return ale_mele.gestioneaza_acces and ale_mele.include(Drepturi.din_rol(rol)) and user_id != autor.id


def _arbore(user, administrabile_ids, selectata_id):
    """Arborele unităților: cele administrabile au link; restul apar doar ca structură."""
    from .views import _unit_tree_rows

    randuri = _unit_tree_rows(user, selected_id=selectata_id)
    for r in randuri:
        r["doar_structura"] = r["unitate"].id not in administrabile_ids
    return randuri


# ---------------------------------------------------------------- acces pe unități


@login_required
def acces_view(request: HttpRequest) -> HttpResponse:
    administrabile = unitati_cu_drept(request.user, "gestioneaza_acces")
    if not administrabile:
        return HttpResponseForbidden("Nu administrezi accesul pe nicio unitate.")
    ids = {u.id for u in administrabile}

    cerut = request.GET.get("unitate", "")
    unitate = None
    if cerut:
        if not cerut.isdigit() or int(cerut) not in ids:
            return HttpResponseForbidden("Nu administrezi accesul pe această unitate.")
        unitate = next(u for u in administrabile if u.id == int(cerut))
    elif not este_admin(request.user):
        unitate = administrabile[0]  # administratorul de unitate pornește direct de la unitatea lui
    url_unitate = (
        f"{reverse('evidenta_acces')}?unitate={unitate.id}" if unitate else reverse("evidenta_acces")
    )

    unitati_qs = UnitateMilitara.objects.filter(id__in=ids)
    if request.method == "POST" and unitate is not None:
        if sterge_id := request.POST.get("sterge_utilizator"):
            acces = get_object_or_404(AccesUnitate, id=sterge_id, unitate=unitate)
            if not _poate_sterge(request.user, acces, acces.rol_efectiv, acces.user_id):
                return HttpResponseForbidden("Nu poți scoate acest acces.")
            acces.delete()
            activitate(
                Modul.EVIDENTA,
                Actiune.DREPTURI,
                f"Utilizatorul {acces.user.username}",
                unitate=unitate,
                text="Accesul pe unitate a fost scos.",
            )
            messages.success(request, f"{acces.user.username} nu mai are acces pe {unitate.denumire}.")
            return redirect(url_unitate)
        if sterge_id := request.POST.get("sterge_grup"):
            acces = get_object_or_404(AccesGrupUnitate, id=sterge_id, unitate=unitate)
            if not _poate_sterge(request.user, acces, acces.rol):
                return HttpResponseForbidden("Nu poți scoate acest acces.")
            acces.delete()
            activitate(
                Modul.EVIDENTA,
                Actiune.DREPTURI,
                f"Grupul {acces.grup}",
                unitate=unitate,
                text="Accesul pe unitate a fost scos.",
            )
            messages.success(request, f"Grupul {acces.grup} nu mai are acces pe {unitate.denumire}.")
            return redirect(url_unitate)

    tip = request.POST.get("tip") if request.method == "POST" and unitate is not None else None
    date_user = date_grup = None
    if tip == "utilizator":
        date_user = request.POST.copy()
        date_user["u-unitate"] = unitate.id
    elif tip == "grup":
        date_grup = request.POST.copy()
        date_grup["g-unitate"] = unitate.id
    form_user = AccesUtilizatorForm(date_user, autor=request.user, unitati=unitati_qs, prefix="u")
    form_grup = AccesGrupForm(date_grup, autor=request.user, unitati=unitati_qs, prefix="g")

    if tip == "utilizator" and form_user.is_valid():
        d = form_user.cleaned_data
        acces = AccesUnitate.objects.filter(user=d["user"], unitate=unitate).first()
        if acces and not _poate_sterge(request.user, acces, acces.rol_efectiv, acces.user_id):
            return HttpResponseForbidden("Nu poți modifica acest acces.")
        acces = acces or AccesUnitate(user=d["user"], unitate=unitate)
        rol_vechi = acces.rol_evidenta if acces.pk else None
        acces.rol_evidenta = d["rol_evidenta"]
        acces.save()
        activitate(
            Modul.EVIDENTA,
            Actiune.DREPTURI,
            f"Utilizatorul {d['user'].username}",
            unitate=unitate,
            modificari=[["Rol", str(rol_vechi or ""), str(d["rol_evidenta"])]],
        )
        messages.success(request, f"{d['user'].username}: {d['rol_evidenta']} pe {unitate.denumire}.")
        return redirect(url_unitate)
    if tip == "grup" and form_grup.is_valid():
        d = form_grup.cleaned_data
        acces = AccesGrupUnitate.objects.filter(grup=d["grup"], unitate=unitate).first()
        if acces and not _poate_sterge(request.user, acces, acces.rol):
            return HttpResponseForbidden("Nu poți modifica acest acces.")
        acces = acces or AccesGrupUnitate(grup=d["grup"], unitate=unitate)
        rol_vechi = acces.rol if acces.pk else None
        acces.rol = d["rol"]
        acces.save()
        activitate(
            Modul.EVIDENTA,
            Actiune.DREPTURI,
            f"Grupul {d['grup']}",
            unitate=unitate,
            modificari=[["Rol", str(rol_vechi or ""), str(d["rol"])]],
        )
        messages.success(request, f"Grupul {d['grup']}: {d['rol']} pe {unitate.denumire}.")
        return redirect(url_unitate)

    context = {
        "unitate": unitate,
        "arbore": _arbore(request.user, ids, unitate.id if unitate else None),
        "form_user": form_user,
        "form_grup": form_grup,
        "este_admin_pagina": este_admin(request.user),
    }
    if unitate is not None:
        deasupra = [i for i in ancestor_unit_ids(unitate) if i != unitate.id]
        directe_u = list(
            AccesUnitate.objects.filter(unitate=unitate)
            .select_related("user", "rol_evidenta")
            .order_by("user__username")
        )
        directe_g = list(
            AccesGrupUnitate.objects.filter(unitate=unitate)
            .select_related("grup", "rol")
            .annotate(nr_membri=Count("grup__membri"))
            .order_by("grup__nume")
        )
        for a in directe_u:
            a.se_poate_sterge = _poate_sterge(request.user, a, a.rol_efectiv, a.user_id)
        for a in directe_g:
            a.se_poate_sterge = _poate_sterge(request.user, a, a.rol)
        context.update(
            directe_u=directe_u,
            directe_g=directe_g,
            mostenite_u=AccesUnitate.objects.filter(unitate_id__in=deasupra).select_related(
                "user", "unitate", "rol_evidenta"
            ),
            mostenite_g=AccesGrupUnitate.objects.filter(unitate_id__in=deasupra).select_related(
                "grup", "unitate", "rol"
            ),
        )
    return render(request, "clasificari/acces.html", context)


# ---------------------------------------------------------------- roluri și grupuri (o pagină, două file)


@login_required
def roluri_grupuri_view(request: HttpRequest, fila: str = "roluri") -> HttpResponse:
    if refuz := _doar_admin(request.user):
        return refuz
    if request.method == "POST" and (sterge_id := request.POST.get("sterge_rol")):
        rol = get_object_or_404(RolEvidenta, id=sterge_id)
        if rol.predefinit:
            messages.error(request, "Rolurile predefinite nu se pot șterge (se pot modifica).")
        else:
            try:
                rol.delete()
                activitate(Modul.EVIDENTA, Actiune.DREPTURI, f"Rolul „{rol}”", text="Rol șters.")
                messages.success(request, f"Rolul „{rol}” a fost șters.")
            except ProtectedError:
                messages.error(request, f"Rolul „{rol}” este folosit pe unități; scoate-l întâi de acolo.")
        return redirect("evidenta_roluri")
    if request.method == "POST" and (sterge_id := request.POST.get("sterge_grup")):
        grup = get_object_or_404(GrupEvidenta, id=sterge_id)
        grup.delete()
        activitate(Modul.EVIDENTA, Actiune.DREPTURI, f"Grupul „{grup}”", text="Grup șters.")
        messages.success(request, f"Grupul „{grup}” a fost șters (împreună cu accesul lui pe unități).")
        return redirect("evidenta_grupuri")

    roluri = RolEvidenta.objects.annotate(
        nr_useri=Count("accese_utilizatori", distinct=True), nr_grupuri=Count("accese_grupuri", distinct=True)
    ).order_by("nume")
    grupuri = (
        GrupEvidenta.objects.prefetch_related("membri", "accese__unitate", "accese__rol")
        .annotate(nr_membri=Count("membri", distinct=True))
        .order_by("nume")
    )
    return render(
        request, "clasificari/roluri_grupuri.html", {"fila": fila, "roluri": roluri, "grupuri": grupuri}
    )


@login_required
def rol_form_view(request: HttpRequest, rol_id: int | None = None) -> HttpResponse:
    if refuz := _doar_admin(request.user):
        return refuz
    rol = get_object_or_404(RolEvidenta, id=rol_id) if rol_id else None
    inainte = fotografie(rol) if rol else {}
    form = RolEvidentaForm(request.POST or None, instance=rol)
    if request.method == "POST" and form.is_valid():
        rol = form.save()
        activitate(
            Modul.EVIDENTA,
            Actiune.DREPTURI,
            f"Rolul „{rol}”",
            text="" if inainte else "Rol nou.",
            modificari=compara(inainte, fotografie(rol)) if inainte else None,
        )
        messages.success(request, f"Rolul „{rol}” a fost salvat.")
        return redirect("evidenta_roluri")
    return render(request, "clasificari/rol_form.html", {"form": form, "rol": rol})


@login_required
def grup_form_view(request: HttpRequest, grup_id: int | None = None) -> HttpResponse:
    if refuz := _doar_admin(request.user):
        return refuz
    grup = get_object_or_404(GrupEvidenta, id=grup_id) if grup_id else None
    membri_inainte = set(grup.membri.values_list("username", flat=True)) if grup else set()
    form = GrupEvidentaForm(request.POST or None, instance=grup)
    if request.method == "POST" and form.is_valid():
        nou = grup is None
        grup = form.save()
        membri = set(grup.membri.values_list("username", flat=True))
        text = [] if not nou else ["Grup nou."]
        if adaugati := sorted(membri - membri_inainte):
            text.append("Membri adăugați: " + ", ".join(adaugati) + ".")
        if scosi := sorted(membri_inainte - membri):
            text.append("Membri scoși: " + ", ".join(scosi) + ".")
        activitate(Modul.EVIDENTA, Actiune.DREPTURI, f"Grupul „{grup}”", text=" ".join(text))
        messages.success(request, f"Grupul „{grup}” a fost salvat.")
        return redirect("evidenta_grupuri")
    accese = grup.accese.select_related("unitate", "rol") if grup else []
    return render(request, "clasificari/grup_form.html", {"form": form, "grup": grup, "accese": accese})
