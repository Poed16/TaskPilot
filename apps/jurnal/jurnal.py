"""Scrierea în jurnalul de activitate.

Din view-uri:

    inainte = fotografie(persoana)
    ...salvare...
    activitate(Modul.EVIDENTA, Actiune.MODIFICARE, persoana, unitate=persoana.unitate,
               modificari=compara(inainte, fotografie(persoana)))

Utilizatorul și adresa IP se iau din cererea curentă (JurnalMiddleware). Scrierea nu ridică
niciodată excepții: o problemă a jurnalului nu are voie să blocheze acțiunea utilizatorului.
"""

import contextvars
import datetime
import logging
from decimal import Decimal

from django.db import models, transaction
from django.utils import formats, timezone

from .models import Activitate

log = logging.getLogger(__name__)

Modul = Activitate.Modul
Actiune = Activitate.Actiune

_cerere = contextvars.ContextVar("taskpilot_cerere", default=None)

CAMPURI_IGNORATE = {"id", "created_at", "updated_at", "creat_la", "modificat_la", "modificat_de"}
LUNGIME_VALOARE = 300
SECRET = "••••"  # valoarea parolelor nu ajunge în jurnal, doar faptul că s-au schimbat


def cerere_curenta():
    return _cerere.get()


class JurnalMiddleware:
    """Ține minte cererea curentă, ca jurnalul să știe cine și de unde a făcut acțiunea."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        jeton = _cerere.set(request)
        try:
            return self.get_response(request)
        finally:
            _cerere.reset(jeton)


def adresa_ip(request):
    return (request.META.get("REMOTE_ADDR") or None) if request is not None else None


def _text(valoare) -> str:
    if valoare is None or valoare == "":
        return ""
    if isinstance(valoare, bool):
        return "Da" if valoare else "Nu"
    if isinstance(valoare, datetime.datetime):
        return formats.date_format(
            timezone.localtime(valoare) if timezone.is_aware(valoare) else valoare, "d.m.Y H:i"
        )
    if isinstance(valoare, datetime.date):
        return formats.date_format(valoare, "d.m.Y")
    if isinstance(valoare, Decimal):
        return format(valoare.normalize(), "f")
    return str(valoare)[:LUNGIME_VALOARE]


def _secret(nume: str) -> bool:
    return any(cuvant in nume for cuvant in ("parola", "password", "secret"))


def fotografie(obj, excluse=(), etichete=None) -> dict:
    """Valorile afișabile ale câmpurilor unui model: {eticheta: (text, valoare_bruta)}.

    Câmpurile JSON de tip dicționar se desfac pe chei („Antet › gestionar”); listele apar ca
    număr de rânduri. Parolele nu se păstrează (doar faptul că s-au schimbat).
    """
    etichete = etichete or {}
    rezultat = {}
    for camp in obj._meta.concrete_fields:
        if (
            camp.name in CAMPURI_IGNORATE
            or camp.name in excluse
            or isinstance(camp, models.AutoField | models.BigAutoField)
            or getattr(camp, "auto_now", False)
            or getattr(camp, "auto_now_add", False)
        ):
            continue
        eticheta = str(camp.verbose_name)
        eticheta = eticheta[:1].upper() + eticheta[1:]
        if camp.is_relation:
            cheie = getattr(obj, camp.attname)
            rezultat[eticheta] = (_text(getattr(obj, camp.name)) if cheie else "", cheie)
            continue
        valoare = getattr(obj, camp.attname)
        if _secret(camp.name):
            rezultat[eticheta] = (SECRET if valoare else "", valoare)
        elif camp.choices:
            rezultat[eticheta] = (_text(getattr(obj, f"get_{camp.name}_display")()), valoare)
        elif isinstance(valoare, dict):
            for cheie, val in valoare.items():
                rezultat[f"{eticheta} › {etichete.get(cheie, cheie)}"] = (_text(val), val)
        elif isinstance(valoare, list):
            rezultat[eticheta] = (f"{len(valoare)} rânduri", valoare)
        else:
            rezultat[eticheta] = (_text(valoare), valoare)
    return rezultat


def compara(inainte: dict, dupa: dict) -> list:
    """Diferențele dintre două fotografii: [[câmp, înainte, după], ...]."""
    modificari = []
    for eticheta in list(dict.fromkeys([*inainte, *dupa])):
        vechi_text, vechi = inainte.get(eticheta, ("", None))
        nou_text, nou = dupa.get(eticheta, ("", None))
        if (vechi in (None, "") and nou in (None, "")) or vechi == nou:
            continue
        if SECRET in (vechi_text, nou_text):
            modificari.append([eticheta, "", "(schimbată)"])
        elif vechi_text == nou_text:
            modificari.append([eticheta, vechi_text, f"{nou_text} (conținut modificat)"])
        else:
            modificari.append([eticheta, vechi_text, nou_text])
    return modificari


def activitate(
    modul,
    actiune,
    obiect="",
    *,
    unitate=None,
    modificari=None,
    text="",
    request=None,
    user=None,
    utilizator="",
):
    """Scrie o intrare în jurnalul de activitate. Întoarce intrarea sau None."""
    request = request if request is not None else cerere_curenta()
    if user is None and request is not None:
        candidat = getattr(request, "user", None)
        user = candidat if getattr(candidat, "is_authenticated", False) else None
    detalii = {}
    if modificari:
        detalii["modificari"] = modificari
    if text:
        detalii["text"] = str(text)[:2000]
    try:
        with transaction.atomic():  # punct de salvare: o eroare aici nu strică tranzacția acțiunii
            return Activitate.objects.create(
                user=user,
                utilizator=(utilizator or (user.get_username() if user else ""))[:150],
                modul=modul,
                actiune=actiune,
                obiect=str(obiect or "")[:300],
                unitate=unitate,
                unitate_nume=str(unitate)[:200] if unitate else "",
                detalii=detalii,
                ip=adresa_ip(request),
            )
    except Exception:
        log.exception("Nu am putut scrie în jurnalul de activitate (%s %s %s)", modul, actiune, obiect)
        return None
