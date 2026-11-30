"""Drepturile în Contabilitate, pe unitate (doar unitățile principale, fără părinte).

Niveluri:
- None      (vede)  - orice rol: vede documentele unității și le exportă;
- "scrie"           - Operator, Supervizor: creează, modifică și înregistrează documente;
- "sterge"          - Operator, Supervizor: șterge ciorne;
- "liste"           - Supervizor: vede și modifică persoanele și gestiunile unității.
Administratorul are toate drepturile pe toate unitățile.
"""

from django.db.models import Q

from apps.nucleu.models import UnitateMilitara
from apps.nucleu.utils import este_admin

from .models import AccesContabilitate

Rol = AccesContabilitate.Rol

FILTRE = {
    None: Q(),
    "scrie": Q(rol__in=[Rol.OPERATOR, Rol.SUPERVIZOR]),
    "sterge": Q(rol__in=[Rol.OPERATOR, Rol.SUPERVIZOR]),
    "liste": Q(rol=Rol.SUPERVIZOR),
}


def unitati_ids(user, nivel=None):
    if este_admin(user):
        return set(
            UnitateMilitara.objects.filter(activa=True, parinte__isnull=True).values_list("id", flat=True)
        )
    return set(
        AccesContabilitate.objects.filter(
            FILTRE[nivel], user=user, unitate__activa=True, unitate__parinte__isnull=True
        ).values_list("unitate_id", flat=True)
    )


def unitati(user, nivel=None):
    return UnitateMilitara.objects.filter(
        activa=True, parinte__isnull=True, id__in=unitati_ids(user, nivel)
    ).order_by("denumire")


def are_acces(user):
    return bool(este_admin(user) or AccesContabilitate.objects.filter(user=user).exists())


def poate(user, document, nivel=None):
    if este_admin(user):
        return True
    return bool(document.unitate_ref_id and document.unitate_ref_id in unitati_ids(user, nivel))
