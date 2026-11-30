from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_POST

from apps.jurnal.jurnal import Actiune, Modul, activitate, compara, fotografie
from apps.nucleu.models import UnitateMilitara

from . import drepturi
from .export import export_xlsx
from .forms import SCHEMAS, DocumentForm, gestiuni_pe_unitati, linii_formset, pozitii_json
from .models import Document, Gestiune, PersoanaDocument
from .services import inregistreaza


def gestiuni_din_documente(documente):
    """Gestiunile (cum sunt scrise pe documente, ex. „2. Echipament”) pentru filtre, în ordinea
    numerelor: 1, 2, ... 10, nu 1, 10, 2."""
    import re

    def cheie(text):
        potrivire = re.match(r"(\d+)\.\s*(.*)", text)
        return (0, int(potrivire.group(1)), potrivire.group(2)) if potrivire else (1, 0, text)

    return sorted(set(documente.exclude(gestiune="").values_list("gestiune", flat=True)), key=cheie)


def _accounting_unit_ids(user, write=False, nivel=None):
    return drepturi.unitati_ids(user, nivel or ("scrie" if write else None))


def _accounting_units(user, write=False, nivel=None):
    return drepturi.unitati(user, nivel or ("scrie" if write else None))


def _has_accounting_access(user):
    return drepturi.are_acces(user)


def _can_view_document(user, document):
    return drepturi.poate(user, document)


def _can_edit_document(user, document):
    return drepturi.poate(user, document, "scrie")


@login_required
def lista(request):
    if not _has_accounting_access(request.user):
        return HttpResponseForbidden("Nu ai acces la modulul Contabilitate.")

    visible_unit_ids = _accounting_unit_ids(request.user)
    docs = (
        Document.objects.filter(unitate_ref_id__in=visible_unit_ids)
        .select_related("creat_de", "inregistrare", "inregistrare__operator")
        .order_by("-creat_la")
    )
    tip = request.GET.get("tip", "").strip().upper()
    stare = request.GET.get("stare", "").strip().upper()
    unitate_id = request.GET.get("unitate", "").strip()
    gestiune = request.GET.get("gestiune", "").strip()
    q = request.GET.get("q", "").strip()
    gestiuni = gestiuni_din_documente(docs)

    if unitate_id.isdigit() and int(unitate_id) in visible_unit_ids:
        selected_unit = UnitateMilitara.objects.filter(
            id=int(unitate_id),
            activa=True,
            parinte__isnull=True,
        ).first()
        if selected_unit:
            docs = docs.filter(unitate_ref_id=selected_unit.id)

    if tip in SCHEMAS:
        docs = docs.filter(tip=tip)
    if stare in Document.Stare.values:
        docs = docs.filter(stare=stare)
    if gestiune:
        docs = docs.filter(gestiune=gestiune)
    if q:
        from django.db.models import Q

        docs = docs.filter(
            Q(nume_document__icontains=q)
            | Q(unitate__icontains=q)
            | Q(gestiune__icontains=q)
            | Q(creat_de__username__icontains=q)
            | Q(inregistrare__numar__icontains=q)
        )

    return render(
        request,
        "contabilitate/lista.html",
        {
            "documente": docs[:500],
            "tipuri": Document.Tip.choices,
            "stari": Document.Stare.choices,
            "tip_ales": tip,
            "stare_aleasa": stare,
            "unitate_aleasa": unitate_id,
            "unitati": _accounting_units(request.user),
            "gestiuni": gestiuni,
            "gestiune_aleasa": gestiune,
            "q": q,
            "poate_crea": bool(_accounting_unit_ids(request.user, write=True)),
        },
    )


@login_required
def registru(request, tip=""):
    """Registrul documente (toate tipurile) sau registrul unui singur tip de document.

    Numerotarea e una singură, cronologică, pentru toate tipurile; registrul pe tip
    arată doar documentele acelui tip, cu numerele lor din registrul general.
    """
    if not _has_accounting_access(request.user):
        return HttpResponseForbidden("Nu ai acces la modulul Contabilitate.")

    tip = (tip or "").upper()
    if tip and tip not in SCHEMAS:
        raise Http404("Tip de document necunoscut.")

    visible_unit_ids = _accounting_unit_ids(request.user)
    toate = Document.objects.filter(unitate_ref_id__in=visible_unit_ids, stare=Document.Stare.INREGISTRAT)

    unitate_id = request.GET.get("unitate", "").strip()
    gestiune_id = request.GET.get("gestiune", "").strip()
    q = request.GET.get("q", "").strip()

    if unitate_id.isdigit() and int(unitate_id) in visible_unit_ids:
        toate = toate.filter(unitate_ref_id=int(unitate_id))
    if gestiune_id:
        toate = toate.filter(gestiune=gestiune_id)
    if q:
        from django.db.models import Q

        toate = toate.filter(
            Q(nume_document__icontains=q)
            | Q(unitate__icontains=q)
            | Q(gestiune__icontains=q)
            | Q(creat_de__username__icontains=q)
            | Q(inregistrare__operator__username__icontains=q)
            | Q(inregistrare__numar__icontains=q)
        )

    # numărul de documente pe fiecare tip, cu aceleași filtre (pentru filele de sus)
    from django.db.models import Count

    # order_by() gol: ordonarea implicită (creat_la) ar intra în GROUP BY
    pe_tip = dict(toate.order_by().values("tip").annotate(n=Count("id")).values_list("tip", "n"))
    file = [
        {"tip": valoare, "eticheta": eticheta, "numar": pe_tip.get(valoare, 0)}
        for valoare, eticheta in Document.Tip.choices
    ]

    docs = toate.filter(tip=tip) if tip else toate
    docs = docs.select_related(
        "creat_de",
        "unitate_ref",
        "inregistrare",
        "inregistrare__operator",
    ).order_by("-inregistrare__numar")

    return render(
        request,
        "contabilitate/registru.html",
        {
            "documente": docs[:1000],
            "unitati": _accounting_units(request.user),
            # denumirile gestiunilor din documentele înregistrate vizibile
            "gestiuni": gestiuni_din_documente(
                Document.objects.filter(unitate_ref_id__in=visible_unit_ids, stare=Document.Stare.INREGISTRAT)
            ),
            "file": file,
            "total_general": sum(pe_tip.values()),
            "unitate_aleasa": unitate_id,
            "gestiune_aleasa": gestiune_id,
            "tip_ales": tip,
            "denumire_tip": Document.Tip(tip).label if tip else "",
            "q": q,
            "total": docs.count(),
        },
    )


def persoane_pe_unitati(unitati):
    rezultat = {str(u.id): [] for u in unitati}
    for unitate_id, nume in PersoanaDocument.objects.filter(unitate__in=unitati, activa=True).values_list(
        "unitate_id", "nume"
    ):
        rezultat[str(unitate_id)].append(nume)
    return rezultat


def descriere(doc):
    """Cum apare documentul în jurnal: „BC Bon materiale (nr. 12)”."""
    text = f"{doc.tip} {doc.nume_document or 'fără nume'}"
    numar = getattr(getattr(doc, "inregistrare", None), "numar", None)
    return f"{text} (nr. {numar})" if numar else text


CAMPURI_FARA_JURNAL = ("unitate", "gestiune_ref", "creat_de", "tip", "stare")


def _fotografie(doc):
    return fotografie(doc, excluse=CAMPURI_FARA_JURNAL, etichete=dict(SCHEMAS[doc.tip]["header"]))


def _formular(request, tip, document=None):
    Formset = linii_formset(tip)
    inainte = _fotografie(document) if document else None
    unitati_modificabile = _accounting_units(request.user, write=True)
    if request.method == "POST":
        form = DocumentForm(
            request.POST,
            tip=tip,
            instance=document,
            unitate_queryset=unitati_modificabile,
        )
        formset = Formset(request.POST, prefix="pozitii", form_kwargs={"tip": tip})
        if form.is_valid() and formset.is_valid():
            # ciorna se poate salva și goală; pozițiile se cer doar la înregistrare
            doc = form.save(commit=False)
            doc.tip = tip
            doc.unitate = doc.unitate_ref.denumire
            gestiune = form.cleaned_data.get("gestiune")
            doc.gestiune_ref = gestiune
            doc.gestiune = gestiune.eticheta if gestiune else ""  # „1. Sanitar”, rămâne pe document
            doc.antet = form.antet_json()
            doc.pozitii = pozitii_json(formset, tip)
            if not doc.pk:
                doc.creat_de = request.user
            doc.save()
            if inainte is None:
                activitate(
                    Modul.CONTABILITATE,
                    Actiune.ADAUGARE,
                    descriere(doc),
                    unitate=doc.unitate_ref,
                    text=f"Ciornă nouă, {len(doc.pozitii)} poziții.",
                )
            elif modificari := compara(inainte, _fotografie(doc)):
                activitate(
                    Modul.CONTABILITATE,
                    Actiune.MODIFICARE,
                    descriere(doc),
                    unitate=doc.unitate_ref,
                    modificari=modificari,
                )
            messages.success(request, "Ciorna a fost salvată. Numărul se atribuie la înregistrare.")
            return redirect("contabilitate:detail", pk=doc.pk)
    else:
        form = DocumentForm(
            tip=tip,
            instance=document,
            unitate_queryset=unitati_modificabile,
            initial={"data_document": timezone.localdate()} if document is None else None,
        )
        formset = Formset(
            prefix="pozitii",
            form_kwargs={"tip": tip},
            initial=document.pozitii if document else None,
        )
    return render(
        request,
        "contabilitate/formular.html",
        {
            "form": form,
            "formset": formset,
            "tip": tip,
            "denumire_tip": Document.Tip(tip).label,
            "schema": SCHEMAS[tip],
            "document": document,
            # numele propuse în câmpurile de persoane, pe unitate: {id_unitate: [nume, ...]}
            "persoane_unitati": persoane_pe_unitati(unitati_modificabile),
            # gestiunile fiecărei unități: lista se schimbă odată cu unitatea aleasă
            "gestiuni_unitati": gestiuni_pe_unitati(unitati_modificabile, document),
        },
    )


@login_required
def creare(request, tip):
    if not _accounting_unit_ids(request.user, write=True):
        return HttpResponseForbidden("Nu ai drepturi de operator în Contabilitate.")
    tip = tip.upper()
    if tip not in SCHEMAS:
        raise Http404("Tip de document necunoscut.")
    return _formular(request, tip)


@login_required
def detaliu(request, pk):
    doc = get_object_or_404(
        Document.objects.select_related("creat_de", "inregistrare", "inregistrare__operator", "unitate_ref"),
        pk=pk,
    )
    if not _can_view_document(request.user, doc):
        return HttpResponseForbidden("Nu ai acces la acest document.")
    confirmare = {}
    if doc.stare == Document.Stare.CIORNA:
        from .models import Registru

        # pentru fereastra de confirmare a înregistrării: numărul se atribuie definitiv abia la
        # înregistrare, deci aici e doar „următorul liber acum”
        ultimul = Registru.objects.filter(pk=1).values_list("ultimul_numar", flat=True).first() or 0
        confirmare = {"numar_urmator": ultimul + 1}
    return render(
        request,
        "contabilitate/detaliu.html",
        {
            **confirmare,
            "document": doc,
            "schema": SCHEMAS[doc.tip],
            "poate_modifica": _can_edit_document(request.user, doc),
            "poate_sterge": doc.stare == Document.Stare.CIORNA
            and drepturi.poate(request.user, doc, "sterge"),
        },
    )


@login_required
def editare(request, pk):
    doc = get_object_or_404(Document.objects.select_related("unitate_ref"), pk=pk)
    if not _can_edit_document(request.user, doc):
        return HttpResponseForbidden("Nu ai drepturi de modificare pentru această unitate.")
    if doc.stare != Document.Stare.CIORNA:
        messages.error(request, "Documentele înregistrate nu pot fi modificate.")
        return redirect("contabilitate:detail", pk=pk)
    return _formular(request, doc.tip, doc)


@require_POST
@login_required
def stergere(request, pk):
    """Doar ciornele; operatorii și supervizorii unității (și administratorul)."""
    doc = get_object_or_404(Document.objects.select_related("unitate_ref"), pk=pk)
    if not drepturi.poate(request.user, doc, "sterge"):
        return HttpResponseForbidden("Nu ai dreptul să ștergi ciorne pe această unitate.")
    if doc.stare != Document.Stare.CIORNA:
        messages.error(request, "Documentele înregistrate nu pot fi șterse.")
        return redirect("contabilitate:detail", pk=pk)
    denumire = doc.nume_document or doc.get_tip_display()
    text, unitate = descriere(doc), doc.unitate_ref
    doc.delete()
    activitate(Modul.CONTABILITATE, Actiune.STERGERE, text, unitate=unitate, text="Ciornă ștearsă.")
    messages.success(request, f"Ciorna „{denumire}” a fost ștearsă.")
    return redirect("contabilitate:list")


@require_POST
@login_required
def inregistrare(request, pk):
    doc = get_object_or_404(Document.objects.select_related("unitate_ref"), pk=pk)
    if not _can_edit_document(request.user, doc):
        return HttpResponseForbidden("Nu ai drepturi de înregistrare pentru această unitate.")
    try:
        registration = inregistreaza(doc.pk, request.user)
    except ValueError as exc:
        messages.error(request, str(exc))
    else:
        doc.refresh_from_db()
        activitate(Modul.CONTABILITATE, Actiune.INREGISTRARE, descriere(doc), unitate=doc.unitate_ref)
        messages.success(request, f"Document înregistrat cu numărul {registration.numar}.")
    return redirect("contabilitate:detail", pk=pk)


def _filename_part(value):
    """Elimină caracterele interzise în numele de fișiere Windows."""
    import re

    value = str(value or "").strip()
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value)
    value = re.sub(r"\s+", " ", value).strip(" .")
    return value or "Document"


@login_required
def export(request, pk):
    doc = get_object_or_404(
        Document.objects.select_related("inregistrare", "unitate_ref"),
        pk=pk,
    )
    if not _can_view_document(request.user, doc):
        return HttpResponseForbidden("Nu ai acces la acest document.")
    if doc.stare != Document.Stare.INREGISTRAT:
        messages.error(request, "Înregistrați documentul înainte de export.")
        return redirect("contabilitate:detail", pk=pk)
    content = export_xlsx(doc)
    activitate(Modul.CONTABILITATE, Actiune.EXPORT, descriere(doc), unitate=doc.unitate_ref, text="Excel.")
    response = HttpResponse(
        content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    # data documentului e opțională: fără ea, numele fișierului folosește ziua înregistrării
    data = doc.data_document or timezone.localtime(doc.inregistrare.data_ora).date()
    filename = (
        f"{data:%Y%m%d}_N_{doc.inregistrare.numar}-"
        f"{_filename_part(doc.nume_document)}-[{_filename_part(doc.unitate)}].xlsx"
    )
    response["Content-Disposition"] = content_disposition_header(True, filename)
    return response


@login_required
def liste(request):
    """Persoane și gestiuni, pe unitate.

    Pagina o văd și o folosesc doar supervizorii și administratorul; fiecare supervizor
    lucrează doar pe unitățile pe care e supervizor.
    """
    unitati = list(drepturi.unitati(request.user, "liste"))
    if not unitati:
        return HttpResponseForbidden("„Persoane și gestiuni” este doar pentru supervizori.")

    fila = "gestiuni" if request.GET.get("fila") == "gestiuni" else "persoane"
    unitate = unitati[0]
    cerut = request.POST.get("unitate") or request.GET.get("unitate")
    if cerut:
        unitate = next((u for u in unitati if str(u.id) == str(cerut)), None)
        if unitate is None:
            return HttpResponseForbidden("Nu ești supervizor pe această unitate.")

    if request.method == "POST":
        actiune = request.POST.get("actiune", "")
        if actiune == "comandant_salveaza":
            _salveaza_comandant(request, unitate)
            fila_param = "fila=gestiuni&" if request.POST.get("fila") == "gestiuni" else ""
            return redirect(f"{request.path}?{fila_param}unitate={unitate.id}")
        if actiune.startswith("gestiune_"):
            _salveaza_gestiune(request, actiune, unitate)
            return redirect(f"{request.path}?fila=gestiuni&unitate={unitate.id}")
        _salveaza_persoana(request, actiune, unitate)
        return redirect(f"{request.path}?unitate={unitate.id}")

    context = {
        "fila": fila,
        "unitati": unitati,
        "unitate": unitate,
        "persoane": PersoanaDocument.objects.filter(unitate=unitate).order_by("-activa", "nume"),
    }
    if fila == "gestiuni":
        from django.db.models import Count

        gestiuni = (
            Gestiune.objects.filter(unitate=unitate)
            .annotate(nr_documente=Count("documente"))
            .order_by("numar", "denumire")
        )
        context["categorii"] = [
            (valoare, eticheta, [g for g in gestiuni if g.categorie == valoare])
            for valoare, eticheta in Gestiune.Categorie.choices
        ]
    return render(request, "contabilitate/liste.html", context)


def _salveaza_persoana(request, actiune, unitate):
    if actiune == "persoane_adauga":
        # un nume pe rând; numele deja existente sunt doar reactivate
        adaugate = 0
        for rand in request.POST.get("nume", "").splitlines():
            nume = " ".join(rand.split())[:150]
            if not nume:
                continue
            persoana, creata = PersoanaDocument.objects.get_or_create(unitate=unitate, nume=nume)
            if not creata and not persoana.activa:
                persoana.activa = True
                persoana.save(update_fields=["activa"])
            if creata:
                activitate(
                    Modul.CONTABILITATE, Actiune.ADAUGARE, f"Persoana „{nume}” (listă)", unitate=unitate
                )
            adaugate += 1
        if adaugate:
            messages.success(request, f"Lista pentru {unitate.denumire} a fost actualizată.")
        return
    persoana = get_object_or_404(PersoanaDocument, pk=request.POST.get("persoana"), unitate=unitate)
    if actiune == "persoana_comuta":
        persoana.activa = not persoana.activa
        persoana.save(update_fields=["activa"])
        activitate(
            Modul.CONTABILITATE,
            Actiune.MODIFICARE,
            f"Persoana „{persoana.nume}” (listă)",
            unitate=unitate,
            modificari=[["Activă", "Nu" if persoana.activa else "Da", "Da" if persoana.activa else "Nu"]],
        )
    elif actiune == "persoana_redenumeste":
        nume = " ".join(request.POST.get("nume", "").split())[:150]
        if not nume:
            return
        if PersoanaDocument.objects.filter(unitate=unitate, nume=nume).exclude(pk=persoana.pk).exists():
            messages.error(request, f"„{nume}” există deja în listă.")
            return
        activitate(
            Modul.CONTABILITATE,
            Actiune.MODIFICARE,
            f"Persoana „{nume}” (listă)",
            unitate=unitate,
            modificari=[["Nume", persoana.nume, nume]],
        )
        persoana.nume = nume
        persoana.save(update_fields=["nume"])
    elif actiune == "persoana_sterge":
        # documentele păstrează numele ca text, deci ștergerea nu le afectează
        persoana.delete()
        activitate(
            Modul.CONTABILITATE, Actiune.STERGERE, f"Persoana „{persoana.nume}” (listă)", unitate=unitate
        )
        messages.success(request, f"„{persoana.nume}” a fost scos din listă.")


def _salveaza_comandant(request, unitate):
    """Cine aprobă documentele unității (blocul „APROB” din documentele tipărite)."""
    inainte = fotografie(unitate)
    for camp, lungime in (("comandant_functie", 150), ("comandant_grad", 80), ("comandant_nume", 150)):
        setattr(unitate, camp, " ".join(request.POST.get(camp, "").split())[:lungime])
    unitate.save(update_fields=["comandant_functie", "comandant_grad", "comandant_nume", "updated_at"])
    if modificari := compara(inainte, fotografie(unitate)):
        activitate(
            Modul.CONTABILITATE,
            Actiune.MODIFICARE,
            "Cine aprobă documentele",
            unitate=unitate,
            modificari=modificari,
        )
    messages.success(request, f"Datele pentru „APROB” la {unitate.denumire} au fost salvate.")


def _numar(request):
    """Numărul gestiunii din formular (1-9999) sau None."""
    text = request.POST.get("numar", "").strip()
    return int(text) if text.isdigit() and 0 < int(text) < 10000 else None


def _salveaza_gestiune(request, actiune, unitate):
    from django.db.models import Max, ProtectedError

    lista = Gestiune.objects.filter(unitate=unitate)
    if actiune == "gestiune_adauga":
        categorie = request.POST.get("categorie")
        denumire = " ".join(request.POST.get("denumire", "").split())[:150]
        if categorie not in Gestiune.Categorie.values or not denumire:
            messages.error(request, "Alege categoria și scrie denumirea.")
            return
        if lista.filter(categorie=categorie, denumire=denumire).exists():
            messages.error(request, f"„{denumire}” există deja în {Gestiune.Categorie(categorie).label}.")
            return
        ultima = lista.filter(categorie=categorie).aggregate(m=Max("ordine"))["m"]
        if ultima is None:
            ultima = lista.aggregate(m=Max("ordine"))["m"] or 0
        numar = _numar(request) or (lista.filter(categorie=categorie).aggregate(m=Max("numar"))["m"] or 0) + 1
        Gestiune.objects.create(
            unitate=unitate, categorie=categorie, numar=numar, denumire=denumire, ordine=ultima + 1
        )
        activitate(
            Modul.CONTABILITATE,
            Actiune.ADAUGARE,
            f"Gestiunea „{numar}. {denumire}”",
            unitate=unitate,
            text=Gestiune.Categorie(categorie).label,
        )
        messages.success(request, f"„{denumire}” a fost adăugată.")
        return
    gestiune = get_object_or_404(lista, pk=request.POST.get("gestiune"))
    if actiune == "gestiune_comuta":
        gestiune.activa = not gestiune.activa
        gestiune.save(update_fields=["activa"])
        activitate(
            Modul.CONTABILITATE,
            Actiune.MODIFICARE,
            f"Gestiunea „{gestiune.denumire}”",
            unitate=unitate,
            modificari=[["Activă", "Nu" if gestiune.activa else "Da", "Da" if gestiune.activa else "Nu"]],
        )
    elif actiune == "gestiune_redenumeste":
        denumire = " ".join(request.POST.get("denumire", "").split())[:150]
        if not denumire:
            return
        if lista.filter(categorie=gestiune.categorie, denumire=denumire).exclude(pk=gestiune.pk).exists():
            messages.error(request, f"„{denumire}” există deja în această categorie.")
            return
        numar = _numar(request) or gestiune.numar
        modificari = [
            [camp, vechi, nou]
            for camp, vechi, nou in (
                ("Număr", str(gestiune.numar), str(numar)),
                ("Denumire", gestiune.denumire, denumire),
            )
            if vechi != nou
        ]
        if not modificari:
            return
        activitate(
            Modul.CONTABILITATE,
            Actiune.MODIFICARE,
            f"Gestiunea „{numar}. {denumire}”",
            unitate=unitate,
            modificari=modificari,
        )
        gestiune.numar, gestiune.denumire = numar, denumire
        gestiune.save(update_fields=["numar", "denumire"])
    elif actiune == "gestiune_sterge":
        try:
            gestiune.delete()
        except ProtectedError:
            messages.error(
                request,
                f"„{gestiune.denumire}” apare în documente și nu poate fi ștearsă; o poți dezactiva.",
            )
        else:
            activitate(
                Modul.CONTABILITATE, Actiune.STERGERE, f"Gestiunea „{gestiune.denumire}”", unitate=unitate
            )
            messages.success(request, f"„{gestiune.denumire}” a fost ștearsă.")
