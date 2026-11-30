"""Administrare > Jurnal: activitatea utilizatorilor, evenimentele aplicației și fișierele de log.

Doar administratorii TaskPilot (rolul Admin sau superuser).
"""

import io
import logging
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import render
from django.utils import timezone
from django.utils.http import content_disposition_header

from apps.nucleu.models import UnitateMilitara
from apps.nucleu.utils import este_admin

from . import fisiere as fisiere_log
from .models import Activitate, EvenimentAplicatie, StareServiciu
from .proces import eticheta
from .servicii import stare_worker

PE_PAGINA = 50
EXPORT_MAXIM = 20000
NIVELURI = {
    "info": logging.INFO,
    "avertisment": logging.WARNING,
    "eroare": logging.ERROR,
}
LINII = (200, 1000, 5000)


def _refuz(request):
    if este_admin(request.user):
        return None
    return HttpResponseForbidden("Jurnalul este disponibil doar administratorilor.")


def _data(text):
    try:
        return date.fromisoformat((text or "").strip()[:10])
    except ValueError:
        return None


def _interval(request, qs):
    tz = timezone.get_current_timezone()
    de_la, pana_la = _data(request.GET.get("de_la")), _data(request.GET.get("pana_la"))
    if de_la:
        qs = qs.filter(moment__gte=datetime.combine(de_la, time.min, tz))
    if pana_la:
        qs = qs.filter(moment__lt=datetime.combine(pana_la + timedelta(days=1), time.min, tz))
    return qs


def _activitati(request):
    qs = Activitate.objects.all()
    g = request.GET
    if modul := g.get("modul"):
        qs = qs.filter(modul=modul)
    if actiune := g.get("actiune"):
        qs = qs.filter(actiune=actiune)
    if utilizator := g.get("utilizator"):
        qs = qs.filter(utilizator=utilizator)
    if (unitate := g.get("unitate", "")).isdigit():
        qs = qs.filter(unitate_id=int(unitate))
    if q := g.get("q", "").strip():
        qs = qs.filter(
            Q(obiect__icontains=q)
            | Q(utilizator__icontains=q)
            | Q(unitate_nume__icontains=q)
            | Q(ip__icontains=q)
        )
    return _interval(request, qs)


def _evenimente(request):
    qs = EvenimentAplicatie.objects.all()
    g = request.GET
    if nivel := NIVELURI.get(g.get("nivel", "")):
        qs = qs.filter(nivel__gte=nivel)
    if proces := g.get("proces"):
        qs = qs.filter(proces=proces)
    if q := g.get("q", "").strip():
        qs = qs.filter(
            Q(mesaj__icontains=q) | Q(sursa__icontains=q) | Q(cale__icontains=q) | Q(detalii__icontains=q)
        )
    return _interval(request, qs)


def _pagina(request, qs):
    pagina = Paginator(qs, PE_PAGINA).get_page(request.GET.get("pagina"))
    parametri = request.GET.copy()
    parametri.pop("pagina", None)
    return pagina, parametri.urlencode()


def _rezumat():
    acum = timezone.now()
    zi = acum - timedelta(hours=24)
    stare, text = stare_worker()
    web = StareServiciu.objects.filter(nume="web").first()
    recente = EvenimentAplicatie.objects.filter(moment__gte=zi)
    return {
        "worker_stare": stare,
        "worker_text": text,
        "web": web,
        "erori_24h": recente.filter(nivel__gte=logging.ERROR).count(),
        "avertismente_24h": recente.filter(nivel__gte=logging.WARNING, nivel__lt=logging.ERROR).count(),
        "activitate_azi": Activitate.objects.filter(
            moment__gte=datetime.combine(timezone.localdate(), time.min, timezone.get_current_timezone())
        ).count(),
        "esuate_24h": Activitate.objects.filter(
            moment__gte=zi, actiune=Activitate.Actiune.AUTENTIFICARE_ESUATA
        ).count(),
    }


@login_required
def jurnal(request, fila="activitate"):
    if refuz := _refuz(request):
        return refuz
    context = {
        "fila": fila,
        "rezumat": _rezumat(),
        "pastrare_activitate": settings.JURNAL_ACTIVITATE_ZILE,
        "pastrare_aplicatie": settings.JURNAL_APLICATIE_ZILE,
        "g": request.GET,
    }

    if fila == "activitate":
        if request.GET.get("format") == "xlsx":
            return _export_activitate(_activitati(request))
        pagina, parametri = _pagina(request, _activitati(request).select_related("unitate"))
        context.update(
            pagina=pagina,
            parametri=parametri,
            module=Activitate.Modul.choices,
            actiuni=Activitate.Actiune.choices,
            utilizatori=Activitate.objects.exclude(utilizator="")
            .order_by("utilizator")
            .values_list("utilizator", flat=True)
            .distinct(),
            unitati=UnitateMilitara.objects.filter(
                id__in=Activitate.objects.exclude(unitate=None).values("unitate_id")
            ).order_by("denumire"),
        )
    elif fila == "aplicatie":
        pagina, parametri = _pagina(request, _evenimente(request))
        procese = EvenimentAplicatie.objects.order_by("proces").values_list("proces", flat=True).distinct()
        context.update(
            pagina=pagina,
            parametri=parametri,
            procese=[(p, eticheta(p)) for p in procese if p],
        )
    elif fila == "fisiere":
        lista = fisiere_log.fisiere()
        ales = request.GET.get("fisier") or (lista[0].nume if lista else "")
        cale = fisiere_log.cale_fisier(ales) if ales else None
        if ales and cale is None:
            raise Http404("Fișierul nu există în directorul de loguri.")
        if cale is not None and request.GET.get("descarca"):
            return FileResponse(cale.open("rb"), as_attachment=True, filename=cale.name)
        linii = int(request.GET.get("linii")) if request.GET.get("linii", "").isdigit() else LINII[0]
        linii = linii if linii in LINII else LINII[0]
        randuri, trunchiat = fisiere_log.final(cale, linii, request.GET.get("q", "")) if cale else ([], False)
        context.update(
            fisiere=lista,
            ales=ales,
            randuri=randuri,
            trunchiat=trunchiat,
            linii=linii,
            optiuni_linii=LINII,
            director=fisiere_log.director(),
        )
    else:
        raise Http404()
    return render(request, "jurnal/jurnal.html", context)


def _export_activitate(qs):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Activitate"
    antet = [
        "Data și ora",
        "Utilizator",
        "Modul",
        "Acțiune",
        "Ce",
        "Unitate",
        "Modificări",
        "Detalii",
        "Adresă IP",
    ]
    ws.append(antet)
    for celula in ws[1]:
        celula.font = Font(bold=True)
    for a in qs[:EXPORT_MAXIM]:
        modificari = "\n".join(f"{c}: {v or '—'} → {n or '—'}" for c, v, n in a.modificari)
        ws.append(
            [
                timezone.localtime(a.moment).replace(tzinfo=None),
                a.utilizator,
                a.get_modul_display(),
                a.get_actiune_display(),
                a.obiect,
                a.unitate_nume,
                modificari,
                a.text,
                a.ip or "",
            ]
        )
    for rand in ws.iter_rows(min_row=2):
        rand[0].number_format = "dd.mm.yyyy hh:mm:ss"
        for celula in rand[6:8]:
            celula.alignment = Alignment(wrap_text=True, vertical="top")
    for coloana, latime in zip("ABCDEFGHI", (19, 16, 14, 18, 40, 30, 60, 40, 15), strict=True):
        ws.column_dimensions[coloana].width = latime
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    continut = io.BytesIO()
    wb.save(continut)
    raspuns = HttpResponse(
        continut.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    raspuns["Content-Disposition"] = content_disposition_header(
        True, f"Jurnal activitate {timezone.localdate():%Y-%m-%d}.xlsx"
    )
    return raspuns
