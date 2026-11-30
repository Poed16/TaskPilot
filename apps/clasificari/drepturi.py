"""
Drepturile în Evidență: ce poate face un utilizator pe o unitate.

Un utilizator primește roluri pe unități direct (AccesUnitate) sau prin grupurile
de evidență din care face parte (AccesGrupUnitate, doar grupurile active). Un rol
pe o unitate se moștenește de toate subunitățile ei. Drepturile efective sunt
reuniunea tuturor rolurilor de pe unitate și de pe unitățile de deasupra.
Administratorul TaskPilot (rolul Admin sau superuser) are toate drepturile peste tot.
"""

from dataclasses import dataclass, fields

from apps.nucleu.models import UnitateMilitara
from apps.nucleu.utils import ancestor_unit_ids, descendant_unit_ids, este_admin

from .models import AccesGrupUnitate, AccesUnitate, RolEvidenta


@dataclass(frozen=True)
class Drepturi:
    vizualizare: bool = False
    adauga: bool = False
    modifica: bool = False
    sterge: bool = False
    importa: bool = False
    exporta: bool = False
    notificari: bool = False
    gestioneaza_acces: bool = False

    @classmethod
    def din_rol(cls, rol: RolEvidenta) -> Drepturi:
        return cls(
            vizualizare=True,
            adauga=rol.poate_adauga,
            modifica=rol.poate_modifica,
            sterge=rol.poate_sterge,
            importa=rol.poate_importa,
            exporta=rol.poate_exporta,
            notificari=rol.primeste_notificari,
            gestioneaza_acces=rol.poate_gestiona_acces,
        )

    def __or__(self, other: Drepturi) -> Drepturi:
        return Drepturi(**{f.name: getattr(self, f.name) or getattr(other, f.name) for f in fields(self)})

    def include(self, other: Drepturi) -> bool:
        """Are toate drepturile lui `other` (folosit ca nimeni să nu dea mai mult decât are)."""
        return all(getattr(self, f.name) or not getattr(other, f.name) for f in fields(self))


TOATE = Drepturi(**{f.name: True for f in fields(Drepturi)})
NICIUNUL = Drepturi()


def _roluri_pe_unitati(user, unit_ids):
    """(unitate_id, rol) din permisiunile directe și din grupurile active ale utilizatorului."""
    for acces in AccesUnitate.objects.filter(user=user, unitate_id__in=unit_ids).select_related(
        "rol_evidenta"
    ):
        yield acces.unitate_id, acces.rol_efectiv
    for acces in AccesGrupUnitate.objects.filter(
        grup__membri=user, grup__activ=True, unitate_id__in=unit_ids
    ).select_related("rol"):
        yield acces.unitate_id, acces.rol


def drepturi(user, unitate) -> Drepturi:
    """Drepturile utilizatorului pe unitate (moștenite de la unitățile de deasupra)."""
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return NICIUNUL
    if este_admin(user):
        return TOATE
    rezultat = NICIUNUL
    for _, rol in _roluri_pe_unitati(user, ancestor_unit_ids(unitate)):
        rezultat |= Drepturi.din_rol(rol)
    return rezultat


def unitati_cu_rol(user) -> set:
    """Unitățile pe care utilizatorul are un rol direct sau prin grup (fără subunități)."""
    ids = set(AccesUnitate.objects.filter(user=user).values_list("unitate_id", flat=True))
    ids |= set(
        AccesGrupUnitate.objects.filter(grup__membri=user, grup__activ=True).values_list(
            "unitate_id", flat=True
        )
    )
    return ids


def are_acces(user) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    return este_admin(user) or bool(unitati_cu_rol(user))


def unitati_vizibile(user):
    """Unitățile active pe care le vede: cele cu rol și toate subunitățile lor."""
    if este_admin(user):
        return UnitateMilitara.objects.filter(activa=True)
    vizibile = set()
    for unitate in UnitateMilitara.objects.filter(id__in=unitati_cu_rol(user), activa=True):
        vizibile.update(descendant_unit_ids(unitate))
    return UnitateMilitara.objects.filter(activa=True, id__in=vizibile)


def unitati_cu_drept(user, drept: str):
    """Unitățile vizibile pe care utilizatorul are dreptul dat (ex. „adauga”, „gestioneaza_acces”)."""
    vizibile = list(unitati_vizibile(user).select_related("parinte").order_by("denumire"))
    if este_admin(user):
        return vizibile
    return [u for u in vizibile if getattr(drepturi(user, u), drept)]


def utilizatori_notificati(unitate) -> list:
    """
    Utilizatorii activi care primesc notificările de expirare pentru persoanele unității:
    rol cu „Primește notificările” pe unitate sau deasupra, direct sau prin grup activ.
    """
    from django.contrib.auth import get_user_model

    unit_ids = ancestor_unit_ids(unitate)
    ids = set()
    for acces in AccesUnitate.objects.filter(unitate_id__in=unit_ids, user__is_active=True).select_related(
        "rol_evidenta"
    ):
        if acces.rol_efectiv.primeste_notificari:
            ids.add(acces.user_id)
    ids |= set(
        AccesGrupUnitate.objects.filter(
            unitate_id__in=unit_ids, grup__activ=True, rol__primeste_notificari=True
        ).values_list("grup__membri", flat=True)
    )
    ids.discard(None)
    return list(
        get_user_model().objects.filter(id__in=ids, is_active=True).select_related("profile").order_by("id")
    )


def unitati_notificate_pentru(user) -> set:
    """Unitățile (cu subunități) pentru care utilizatorul primește notificările de expirare."""
    radacini = set()
    for acces in AccesUnitate.objects.filter(user=user).select_related("rol_evidenta"):
        if acces.rol_efectiv.primeste_notificari:
            radacini.add(acces.unitate_id)
    radacini |= set(
        AccesGrupUnitate.objects.filter(
            grup__membri=user, grup__activ=True, rol__primeste_notificari=True
        ).values_list("unitate_id", flat=True)
    )
    ids = set()
    for unitate in UnitateMilitara.objects.filter(id__in=radacini):
        ids.update(descendant_unit_ids(unitate))
    return ids
