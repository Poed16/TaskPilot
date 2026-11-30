from datetime import timedelta
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.jurnal.jurnal import Actiune, Modul, activitate, compara, fotografie
from apps.nucleu.models import SetariAplicatie, UnitateMilitara
from apps.nucleu.utils import descendant_unit_ids as _descendant_unit_ids

from .drepturi import are_acces, drepturi, unitati_cu_drept, unitati_vizibile
from .excel_evidenta import export_excel, importa_excel
from .forms import GRADE_CHOICES, ClasificareForm, ImportClasificariForm, LicentaForm, PersoanaUnitateForm
from .models import Clasificare, PersoanaUnitate
from .utils import email_for_person, persoana_activa


def _has_evidence_access(user):
    return are_acces(user)


def _unitati_vizibile(user):
    return unitati_vizibile(user)


def _unit_tree_rows(user, selected_id=None):
    """
    Arborele unităților din bara laterală. Unitățile de deasupra celor accesibile
    apar și ele, doar ca structură (fără link și fără acces), ca să se vadă
    unde se încadrează unitatea.
    """
    units = list(_unitati_vizibile(user).select_related("parinte").order_by("denumire"))
    by_id = {u.id: u for u in units}
    accesibile = set(by_id)

    # părinții care nu sunt accesibili: doar pentru afișarea arborelui
    for unit in list(units):
        curent = unit.parinte
        while curent is not None and curent.id not in by_id:
            by_id[curent.id] = curent
            units.append(curent)
            curent = curent.parinte

    children = {}
    roots = []
    for unit in units:
        if unit.parinte_id and unit.parinte_id in by_id:
            children.setdefault(unit.parinte_id, []).append(unit)
        else:
            roots.append(unit)

    for values in children.values():
        values.sort(key=lambda x: x.denumire.lower())
    roots.sort(key=lambda x: x.denumire.lower())

    rows = []

    def walk(unit, nivel=0):
        rows.append(
            {
                "unitate": unit,
                "nivel": nivel,
                "selected": unit.id == selected_id,
                "has_children": bool(children.get(unit.id)),
                "doar_structura": unit.id not in accesibile,
            }
        )
        for child in children.get(unit.id, []):
            walk(child, nivel + 1)

    for root_unit in roots:
        walk(root_unit)

    return rows


def _get_unitate_pentru_user(user, unitate_id: int):
    return get_object_or_404(_unitati_vizibile(user), id=unitate_id)


def _poate_modifica_unitate(user, unitate) -> bool:
    return drepturi(user, unitate).modifica


def _interzis(actiune: str) -> HttpResponseForbidden:
    return HttpResponseForbidden(f"Nu ai dreptul să {actiune} în această unitate.")


def _unitati_pentru_formular(user, drept: str):
    ids = [u.id for u in unitati_cu_drept(user, drept)]
    return UnitateMilitara.objects.filter(id__in=ids, activa=True).order_by("denumire")


@login_required
def unitati_view(request: HttpRequest) -> HttpResponse:
    if not _has_evidence_access(request.user):
        return HttpResponseForbidden("Nu ai acces la modulul Evidență.")
    rows = _unit_tree_rows(request.user)
    return render(
        request,
        "clasificari/list.html",
        {
            "unitati_rows": rows,
            "total_unitati": len(rows),
        },
    )


# Intervalele „Expiră în N zile” (cardul din pagină și filtrul tabelului).
INTERVALE_EXPIRARE = [7, 30, 60, 90, 180, 360]
INTERVAL_IMPLICIT = 30


def _interval(valoare, implicit=None):
    """Numărul de zile dacă este unul dintre intervalele permise, altfel `implicit`."""
    try:
        zile = int(valoare)
    except TypeError, ValueError:
        return implicit
    return zile if zile in INTERVALE_EXPIRARE else implicit


def _persoane_tabel(request, unitate):
    """Persoanele din tabelul unității (cu filtrele din pagină), în ordinea din arbore.
    Folosit de pagină și de exporturi, ca Excelul să conțină exact ce se vede."""
    q = request.GET.get("q", "").strip()
    expirare = request.GET.get("expirare", "").strip()

    scope_unit_ids = _descendant_unit_ids(unitate)

    persoane = (
        PersoanaUnitate.objects.filter(unitate_id__in=scope_unit_ids)
        .select_related("unitate", "utilizator")
        .prefetch_related("clasificari")
        .order_by("unitate__denumire", "nume_complet")
    )

    if q:
        persoane = persoane.filter(
            Q(nume_complet__icontains=q)
            | Q(grad__icontains=q)
            | Q(functie__icontains=q)
            | Q(unitate__denumire__icontains=q)
            | Q(promotia__icontains=q)
            | Q(specialitatea_militara__icontains=q)
            | Q(clasificari__numar_certificat__icontains=q)
            | Q(clasificari__specialitatea_detinuta__icontains=q)
            | Q(clasificari__clasa_detinuta_data__icontains=q)
            | Q(clasificari__clasa_propusa__icontains=q)
            | Q(clasificari__rezultat_ultima_verificare__icontains=q)
            | Q(clasificari__propunerea_comisiei__icontains=q)
            | Q(clasificari__observatii__icontains=q)
        ).distinct()

    azi = timezone.localdate()
    if expirare == "expirate":
        persoane = persoane.filter(clasificari__data_expirare__lt=azi).distinct()
    elif zile := _interval(expirare):
        persoane = persoane.filter(
            clasificari__data_expirare__gte=azi,
            clasificari__data_expirare__lte=azi + timedelta(days=zile),
        ).distinct()
    else:
        expirare = ""

    persoane_list = list(persoane[:1000])

    # Grupăm persoanele pe unitate/subunitate, în ordinea din arborele de unități,
    # cu numerotare continuă (Nr. Crt.) peste toate grupurile.
    unitati_rows = _unit_tree_rows(request.user, selected_id=unitate.id)
    ordine = {r["unitate"].id: i for i, r in enumerate(unitati_rows)}
    persoane_list.sort(key=lambda p: (ordine.get(p.unitate_id, len(ordine)), p.nume_complet.lower()))

    return persoane_list, unitati_rows, q, expirare


@login_required
def unitate_evidenta_view(request: HttpRequest, unitate_id: int) -> HttpResponse:
    if not _has_evidence_access(request.user):
        return HttpResponseForbidden("Nu ai acces la modulul Evidență.")

    unitate = _get_unitate_pentru_user(request.user, unitate_id)
    persoane_list, unitati_rows, q, expirare = _persoane_tabel(request, unitate)
    scope_unit_ids = _descendant_unit_ids(unitate)
    azi = timezone.localdate()

    grupuri = []
    for nr, persoana in enumerate(persoane_list, start=1):
        if not grupuri or grupuri[-1]["unitate"].id != persoana.unitate_id:
            grupuri.append({"unitate": persoana.unitate, "randuri": []})
        grupuri[-1]["randuri"].append(
            {"nr": nr, "persoana": persoana, "clasificari": list(persoana.clasificari.all())}
        )
    # Titlurile de grup apar doar când lista cuprinde și subunități.
    arata_grupuri = len(grupuri) > 1 or (bool(grupuri) and grupuri[0]["unitate"].id != unitate.id)

    total_personal = PersoanaUnitate.objects.filter(
        unitate_id__in=scope_unit_ids,
        activ=True,
    ).count()
    total_clasificari = Clasificare.objects.filter(persoana__unitate_id__in=scope_unit_ids).count()
    expirate = Clasificare.objects.filter(
        persoana__unitate_id__in=scope_unit_ids,
        data_expirare__lt=azi,
    ).count()
    # cardul „Expiră în N zile”: intervalul ales în card, altfel cel al filtrului, altfel 30
    interval = _interval(request.GET.get("interval"), _interval(expirare, INTERVAL_IMPLICIT))
    expira_in_interval = Clasificare.objects.filter(
        persoana__unitate_id__in=scope_unit_ids,
        data_expirare__gte=azi,
        data_expirare__lte=azi + timedelta(days=interval),
    ).count()

    return render(
        request,
        "clasificari/evidenta.html",
        {
            "unitate": unitate,
            "grupuri": grupuri,
            "arata_grupuri": arata_grupuri,
            "total_randuri": len(persoane_list),
            "q": q,
            "expirare": expirare,
            "unitati_rows": unitati_rows,
            "drepturi": drepturi(request.user, unitate),
            "total_personal": total_personal,
            "total_clasificari": total_clasificari,
            "expirate": expirate,
            "interval": interval,
            "intervale": INTERVALE_EXPIRARE,
            "expira_in_interval": expira_in_interval,
        },
    )


@login_required
def persoana_detail_view(request: HttpRequest, persoana_id: int) -> HttpResponse:
    """Toate datele unei persoane: cele din tabel, contul, notificările, certificatele."""
    if not _has_evidence_access(request.user):
        return HttpResponseForbidden("Nu ai acces la modulul Evidență.")

    persoana = get_object_or_404(
        PersoanaUnitate.objects.select_related(
            "unitate", "unitate__parinte", "utilizator", "utilizator__profile"
        ),
        id=persoana_id,
    )
    unitate = _get_unitate_pentru_user(request.user, persoana.unitate_id)

    return render(
        request,
        "clasificari/persoana_detaliu.html",
        {
            "persoana": persoana,
            "unitate": unitate,
            "clasificari": list(persoana.clasificari.order_by("data_expirare", "numar_certificat")),
            "email_notificari": email_for_person(persoana),
            "cont_activ": persoana_activa(persoana),
            "drepturi": drepturi(request.user, unitate),
        },
    )


@login_required
def persoana_create_view(request: HttpRequest, unitate_id: int) -> HttpResponse:
    unitate = _get_unitate_pentru_user(request.user, unitate_id)
    if not drepturi(request.user, unitate).adauga:
        return _interzis("adaugi persoane")

    form = PersoanaUnitateForm(
        request.POST or None,
        unitate_queryset=_unitati_pentru_formular(request.user, "adauga"),
        initial={
            "unitate": unitate,
            "zile_notificare_expirare": SetariAplicatie.curente().zile_notificare_implicit,
        },
    )
    if request.method == "POST" and form.is_valid():
        persoana = form.save()
        activitate(
            Modul.EVIDENTA, Actiune.ADAUGARE, f"Persoana {persoana.nume_afisat}", unitate=persoana.unitate
        )
        messages.success(request, "Persoana a fost adăugată în evidență.")
        return redirect("persoana_detail", persoana_id=persoana.id)

    return render(
        request,
        "clasificari/persoana_form.html",
        {
            "form": form,
            "unitate": unitate,
            "mode": "create",
        },
    )


@login_required
def persoana_edit_view(request: HttpRequest, persoana_id: int) -> HttpResponse:
    persoana = get_object_or_404(
        PersoanaUnitate.objects.select_related("unitate"),
        id=persoana_id,
    )
    unitate = _get_unitate_pentru_user(request.user, persoana.unitate_id)
    if not drepturi(request.user, unitate).modifica:
        return _interzis("modifici persoane")

    inainte = fotografie(persoana, excluse=PersoanaUnitate.CAMPURI_LICENTA)
    form = PersoanaUnitateForm(
        request.POST or None,
        instance=persoana,
        unitate_queryset=_unitati_pentru_formular(request.user, "modifica"),
    )
    if request.method == "POST" and form.is_valid():
        persoana = form.save()
        modificari = compara(inainte, fotografie(persoana, excluse=PersoanaUnitate.CAMPURI_LICENTA))
        if modificari:
            activitate(
                Modul.EVIDENTA,
                Actiune.MODIFICARE,
                f"Persoana {persoana.nume_afisat}",
                unitate=persoana.unitate,
                modificari=modificari,
            )
        messages.success(request, "Datele persoanei au fost actualizate.")
        return redirect("persoana_detail", persoana_id=persoana.id)

    return render(
        request,
        "clasificari/persoana_form.html",
        {
            "form": form,
            "unitate": unitate,
            "persoana": persoana,
            "mode": "edit",
            "poate_sterge": drepturi(request.user, unitate).sterge,
        },
    )


@login_required
def persoana_licenta_view(request: HttpRequest, persoana_id: int) -> HttpResponse:
    """Licența persoanei, editată separat de datele persoanei și de certificat."""
    persoana = get_object_or_404(PersoanaUnitate.objects.select_related("unitate"), id=persoana_id)
    unitate = _get_unitate_pentru_user(request.user, persoana.unitate_id)
    if not drepturi(request.user, unitate).modifica:
        return _interzis("modifici licența")

    campuri_licenta = [
        c.name for c in persoana._meta.concrete_fields if c.name not in PersoanaUnitate.CAMPURI_LICENTA
    ]
    inainte = fotografie(persoana, excluse=campuri_licenta)
    form = LicentaForm(request.POST or None, instance=persoana)
    if request.method == "POST" and form.is_valid():
        form.save()
        modificari = compara(inainte, fotografie(persoana, excluse=campuri_licenta))
        if modificari:
            activitate(
                Modul.EVIDENTA,
                Actiune.MODIFICARE,
                f"Licența - {persoana.nume_afisat}",
                unitate=persoana.unitate,
                modificari=modificari,
            )
        messages.success(request, "Licența a fost actualizată.")
        return redirect("persoana_detail", persoana_id=persoana.id)

    return render(
        request,
        "clasificari/licenta_form.html",
        {
            "form": form,
            "unitate": unitate,
            "persoana": persoana,
            "mode": "edit" if persoana.are_licenta else "create",
        },
    )


@login_required
def persoana_licenta_delete_view(request: HttpRequest, persoana_id: int) -> HttpResponse:
    """Șterge licența (golește câmpurile ei, inclusiv valabilitatea probei teoretice)."""
    persoana = get_object_or_404(PersoanaUnitate.objects.select_related("unitate"), id=persoana_id)
    unitate = _get_unitate_pentru_user(request.user, persoana.unitate_id)
    if not drepturi(request.user, unitate).sterge:
        return _interzis("ștergi licența")

    if request.method == "POST":
        for camp in PersoanaUnitate.CAMPURI_LICENTA:
            setattr(persoana, camp, "" if camp.startswith("nr_pv") else None)
        persoana.valabilitate_proba_teoretica = None
        persoana.save()  # semnalul reprogramează notificările (probele nu mai au dată)
        activitate(Modul.EVIDENTA, Actiune.STERGERE, f"Licența - {persoana.nume_afisat}", unitate=unitate)
        messages.success(request, "Licența a fost ștearsă.")
        return redirect("persoana_detail", persoana_id=persoana.id)

    return render(
        request,
        "clasificari/confirm_delete.html",
        {
            "unitate": unitate,
            "titlu": "Ștergere licență",
            "obiect": f"Licența - {persoana.nume_afisat}",
            "mesaj": "Se golesc datele probelor și numerele P.V. Valabilitatea probei teoretice "
            "calculată din certificat rămâne.",
        },
    )


@login_required
def persoana_delete_view(request: HttpRequest, persoana_id: int) -> HttpResponse:
    persoana = get_object_or_404(
        PersoanaUnitate.objects.select_related("unitate"),
        id=persoana_id,
    )
    unitate = _get_unitate_pentru_user(request.user, persoana.unitate_id)
    if not drepturi(request.user, unitate).sterge:
        return _interzis("ștergi persoane")

    if request.method == "POST":
        certificate = persoana.clasificari.count()
        nume = persoana.nume_afisat
        persoana.delete()
        activitate(
            Modul.EVIDENTA,
            Actiune.STERGERE,
            f"Persoana {nume}",
            unitate=unitate,
            text=f"Împreună cu {certificate} certificate." if certificate else "",
        )
        messages.success(request, "Persoana și clasificările asociate au fost șterse.")
        return redirect("unitate_evidenta", unitate_id=unitate.id)

    return render(
        request,
        "clasificari/confirm_delete.html",
        {
            "unitate": unitate,
            "titlu": "Ștergere persoană",
            "obiect": persoana.nume_afisat,
            "mesaj": "Vor fi șterse și toate clasificările/certificatele asociate.",
        },
    )


@login_required
def clasificare_create_view(request: HttpRequest, persoana_id: int) -> HttpResponse:
    persoana = get_object_or_404(
        PersoanaUnitate.objects.select_related("unitate"),
        id=persoana_id,
    )
    unitate = _get_unitate_pentru_user(request.user, persoana.unitate_id)
    if not drepturi(request.user, unitate).modifica:
        return _interzis("adaugi certificate")

    form = ClasificareForm(request.POST or None, persoana=persoana)
    if request.method == "POST" and form.is_valid():
        clasificare = form.save(commit=False)
        clasificare.persoana = persoana
        clasificare.save()
        activitate(
            Modul.EVIDENTA,
            Actiune.ADAUGARE,
            f"Certificat {clasificare.numar_certificat} - {persoana.nume_afisat}",
            unitate=persoana.unitate,
        )
        messages.success(request, "Clasificarea a fost adăugată.")
        return redirect("persoana_detail", persoana_id=persoana.id)

    return render(
        request,
        "clasificari/clasificare_form.html",
        {
            "form": form,
            "unitate": unitate,
            "persoana": persoana,
            "mode": "create",
        },
    )


@login_required
def clasificare_edit_view(request: HttpRequest, clasificare_id: int) -> HttpResponse:
    clasificare = get_object_or_404(
        Clasificare.objects.select_related("persoana", "persoana__unitate"),
        id=clasificare_id,
    )
    unitate = _get_unitate_pentru_user(
        request.user,
        clasificare.persoana.unitate_id,
    )
    if not drepturi(request.user, unitate).modifica:
        return _interzis("modifici certificate")

    inainte = fotografie(clasificare, excluse=("persoana",))
    form = ClasificareForm(request.POST or None, instance=clasificare, persoana=clasificare.persoana)
    if request.method == "POST" and form.is_valid():
        form.save()
        modificari = compara(inainte, fotografie(clasificare, excluse=("persoana",)))
        if modificari:
            activitate(
                Modul.EVIDENTA,
                Actiune.MODIFICARE,
                f"Certificat {clasificare.numar_certificat} - {clasificare.persoana.nume_afisat}",
                unitate=clasificare.persoana.unitate,
                modificari=modificari,
            )
        messages.success(request, "Clasificarea a fost actualizată.")
        return redirect("persoana_detail", persoana_id=clasificare.persoana_id)

    return render(
        request,
        "clasificari/clasificare_form.html",
        {
            "form": form,
            "unitate": unitate,
            "persoana": clasificare.persoana,
            "clasificare": clasificare,
            "mode": "edit",
            "poate_sterge": drepturi(request.user, unitate).sterge,
        },
    )


@login_required
def clasificare_delete_view(request: HttpRequest, clasificare_id: int) -> HttpResponse:
    clasificare = get_object_or_404(
        Clasificare.objects.select_related("persoana", "persoana__unitate"),
        id=clasificare_id,
    )
    unitate = _get_unitate_pentru_user(
        request.user,
        clasificare.persoana.unitate_id,
    )
    if not drepturi(request.user, unitate).sterge:
        return _interzis("ștergi certificate")

    if request.method == "POST":
        persoana_id = clasificare.persoana_id
        descriere = f"Certificat {clasificare.numar_certificat} - {clasificare.persoana.nume_afisat}"
        clasificare.delete()
        activitate(Modul.EVIDENTA, Actiune.STERGERE, descriere, unitate=unitate)
        messages.success(request, "Clasificarea a fost ștearsă.")
        return redirect("persoana_detail", persoana_id=persoana_id)

    return render(
        request,
        "clasificari/confirm_delete.html",
        {
            "unitate": unitate,
            "titlu": "Ștergere clasificare",
            "obiect": f"Certificat {clasificare.numar_certificat} - {clasificare.persoana.nume_afisat}",
            "mesaj": "Înregistrarea va fi eliminată definitiv din evidență.",
        },
    )


def _raspuns_excel(continut: bytes, nume_fisier: str) -> HttpResponse:
    raspuns = HttpResponse(
        continut,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    raspuns["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(nume_fisier)}"
    return raspuns


def _export(request: HttpRequest, unitate_id: int, anul_viitor: bool) -> HttpResponse:
    if not _has_evidence_access(request.user):
        return HttpResponseForbidden("Nu ai acces la modulul Evidență.")
    unitate = _get_unitate_pentru_user(request.user, unitate_id)
    if not drepturi(request.user, unitate).exporta:
        return _interzis("exporți")
    persoane, _, _, _ = _persoane_tabel(request, unitate)
    an = timezone.localdate().year + (1 if anul_viitor else 0)
    sufix = f"anul {an}" if anul_viitor else f"complet {timezone.localdate():%d.%m.%Y}"
    activitate(
        Modul.EVIDENTA,
        Actiune.EXPORT,
        f"Evidență {sufix}",
        unitate=unitate,
        text=f"{len(persoane)} persoane.",
    )
    return _raspuns_excel(
        export_excel(persoane, anul_viitor=anul_viitor), f"Evidență {unitate.denumire} - {sufix}.xlsx"
    )


@login_required
def export_anul_viitor_view(request: HttpRequest, unitate_id: int) -> HttpResponse:
    """Macheta oficială pentru anul viitor: vechime +1, clasa propusă calculată."""
    return _export(request, unitate_id, anul_viitor=True)


@login_required
def export_complet_view(request: HttpRequest, unitate_id: int) -> HttpResponse:
    """Macheta oficială cu valorile actuale."""
    return _export(request, unitate_id, anul_viitor=False)


@login_required
def import_clasificari_view(request: HttpRequest, unitate_id: int) -> HttpResponse:
    unitate = _get_unitate_pentru_user(request.user, unitate_id)
    if not drepturi(request.user, unitate).importa:
        return _interzis("imporți")

    form = ImportClasificariForm(request.POST or None, request.FILES or None)
    rezultat = None
    if request.method == "POST" and form.is_valid():
        fisier = form.cleaned_data["fisier"]
        if not fisier.name.lower().endswith((".xlsx", ".xls")):
            form.add_error("fisier", "Fișierul trebuie să fie Excel (.xlsx sau .xls).")
        else:
            grade = set(PersoanaUnitate.objects.exclude(grad="").values_list("grad", flat=True))
            grade.update(v for v, _ in GRADE_CHOICES if v)
            rezultat = importa_excel(fisier, unitate, _descendant_unit_ids(unitate), list(grade))
            if rezultat.erori:
                activitate(
                    Modul.EVIDENTA,
                    Actiune.IMPORT,
                    f"Fișierul {fisier.name} (respins)",
                    unitate=unitate,
                    text=f"{len(rezultat.erori)} erori; nu s-a importat nimic. Prima: {rezultat.erori[0]}",
                )
            else:
                activitate(
                    Modul.EVIDENTA,
                    Actiune.IMPORT,
                    f"Fișierul {fisier.name}",
                    unitate=unitate,
                    text=(
                        f"{rezultat.persoane_noi} persoane noi, {rezultat.persoane_actualizate} actualizate, "
                        f"{rezultat.certificate_noi} certificate noi, "
                        f"{rezultat.certificate_actualizate} actualizate."
                    ),
                )
                messages.success(
                    request,
                    f"Import finalizat: {rezultat.persoane_noi} persoane noi, "
                    f"{rezultat.persoane_actualizate} actualizate, "
                    f"{rezultat.certificate_noi} certificate noi, "
                    f"{rezultat.certificate_actualizate} actualizate.",
                )
                for avertisment in rezultat.avertismente[:20]:
                    messages.warning(request, avertisment)
                return redirect("unitate_evidenta", unitate_id=unitate.id)

    return render(
        request,
        "clasificari/import.html",
        {"form": form, "unitate": unitate, "rezultat": rezultat},
    )


@login_required
def expirari_anuale_view(request: HttpRequest, year: int | None = None) -> HttpResponse:
    if not _has_evidence_access(request.user):
        return HttpResponseForbidden("Nu ai acces la modulul Evidență.")
    target_year = year or (timezone.localdate().year + 1)
    visible_units = _unitati_vizibile(request.user)
    visible_ids = list(visible_units.values_list("id", flat=True))

    clasificari = (
        Clasificare.objects.filter(
            persoana__unitate_id__in=visible_ids,
            data_expirare__year=target_year,
        )
        .select_related("persoana", "persoana__unitate")
        .order_by("data_expirare", "persoana__nume_complet")
    )

    q = request.GET.get("q", "").strip()
    if q:
        clasificari = clasificari.filter(
            Q(persoana__nume_complet__icontains=q)
            | Q(persoana__grad__icontains=q)
            | Q(persoana__functie__icontains=q)
            | Q(persoana__unitate__denumire__icontains=q)
            | Q(numar_certificat__icontains=q)
            | Q(specialitatea_detinuta__icontains=q)
        )

    return render(
        request,
        "clasificari/expirari_anuale.html",
        {
            "clasificari": clasificari[:2000],
            "target_year": target_year,
            "prev_year": target_year - 1,
            "next_year": target_year + 1,
            "q": q,
            "total": clasificari.count(),
        },
    )
