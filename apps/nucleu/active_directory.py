"""
Autentificare cu contul de domeniu (Active Directory, prin LDAP/LDAPS).

TaskPilot verifică parola legându-se la controlerul de domeniu chiar cu contul celui care
se autentifică („nume@domeniu” + parola lui): nu e nevoie de un cont de serviciu sau de
drepturi de administrator de domeniu. Tot cu legătura lui se citesc numele și emailul.

- Conturile locale rămân: întâi se verifică parola locală (ModelBackend), apoi cea de domeniu.
- Contul de domeniu se potrivește cu utilizatorul TaskPilot cu același nume (fără diferență
  între litere mari și mici); dacă nu există, se creează la prima autentificare, fără parolă
  locală. Drepturile în TaskPilot se dau tot din TaskPilot.
- Un superuser cu parolă locală (ex. „admin”) se autentifică doar cu ea: un cont de domeniu cu
  același nume nu poate prelua un cont local de administrator. Conturile venite din domeniu
  (fără parolă locală) se autentifică prin domeniu oricare le-ar fi rolul, inclusiv superuser.

Configurare în .env: AD_ACTIV, AD_DOMENIU, AD_SERVERE, AD_PORT, AD_SSL, AD_VERIFICA_CERTIFICAT,
AD_TIMEOUT. Diagnostic pe server: `manage.py test_ad <utilizator>`.
"""

import contextlib
import logging
import re
import ssl
from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User

logger = logging.getLogger("taskpilot.ad")

# Motivele din mesajul controlerului de domeniu („... data 775, ...”) la o legare refuzată.
MOTIVE_AD = {
    "52e": "Utilizator sau parolă incorecte.",
    "530": "Contul de domeniu nu are voie să se autentifice la această oră.",
    "531": "Contul de domeniu nu are voie să se autentifice de pe acest calculator.",
    "532": "Parola de domeniu a expirat. Schimbați-o din Windows (Ctrl+Alt+Del), apoi reveniți.",
    "533": "Contul de domeniu este dezactivat.",
    "701": "Contul de domeniu a expirat.",
    "773": "Parola de domeniu trebuie schimbată. Schimbați-o din Windows (Ctrl+Alt+Del), apoi reveniți.",
    "775": "Contul de domeniu este blocat (prea multe încercări greșite). Încercați mai târziu.",
}
_ACCOUNTDISABLE = 0x2


class EroareAD(Exception):
    """Controlerul de domeniu nu răspunde sau configurarea e greșită (nu o parolă greșită)."""


@dataclass
class ContAD:
    utilizator: str  # sAMAccountName, cu litere mici
    prenume: str = ""
    nume: str = ""
    email: str = ""
    activ: bool = True
    upn: str = ""  # userPrincipalName din AD, cu litere mici (ex. nume@exemplu.ro)


@dataclass
class Identitate:
    """Contul de domeniu așa cum l-a scris utilizatorul."""

    nume: str  # partea dinaintea „@” (de obicei sAMAccountName), cu litere mici
    upn: str  # nume@sufix, cu care se face legarea la controler
    cu_sufix: bool  # a scris și sufixul („nume@exemplu.ro”)


@dataclass
class RezultatAD:
    cont: ContAD | None = None
    motiv: str = ""  # de ce a fost refuzată legarea (pentru utilizator)
    identitate: Identitate | None = None


def activ() -> bool:
    return bool(getattr(settings, "AD_ACTIV", False) and settings.AD_DOMENIU and settings.AD_SERVERE)


def sufixe() -> list[str]:
    """Sufixele acceptate după „@”: cele din AD_SUFIXE_UPN (ex. exemplu.ro) și domeniul (domain.local)."""
    lista = [s.strip().casefold() for s in getattr(settings, "AD_SUFIXE_UPN", []) if s.strip()]
    domeniu = settings.AD_DOMENIU.strip().casefold()
    return [*dict.fromkeys([*lista, domeniu] if domeniu else lista)]


def identitate(text: str) -> Identitate | None:
    """
    „ion.popescu@exemplu.ro”, „DOMAIN\\ion.popescu” sau „ion.popescu” -> contul de domeniu;
    None pentru un nume care nu poate fi cont de domeniu (alt sufix, caractere interzise).
    Fără sufix, legarea se face cu „nume@domeniu” (UPN-ul implicit, valabil pentru orice cont).
    """
    text = (text or "").strip()
    if "\\" in text:
        text = text.split("\\", 1)[1]
    sufix, cu_sufix = settings.AD_DOMENIU.casefold(), False
    if "@" in text:
        text, sufix = text.rsplit("@", 1)
        sufix, cu_sufix = sufix.casefold(), True
        if sufix not in sufixe():
            return None
    # caracterele interzise în conturile de domeniu (și cele speciale în filtrele LDAP)
    if not text or len(text) > 64 or re.search(r'["/\\\[\]:;|=,+*?<>()@\x00-\x1f]', text):
        return None
    nume = text.casefold()
    return Identitate(nume=nume, upn=f"{nume}@{sufix}", cu_sufix=cu_sufix)


def nume_cont(text: str) -> str:
    """Partea de cont (fără domeniu și sufix), sau "" dacă nu poate fi cont de domeniu."""
    ident = identitate(text)
    return ident.nume if ident else ""


def dn_domeniu() -> str:
    """„domain.local” -> „DC=domain,DC=local”."""
    return ",".join(f"DC={parte}" for parte in settings.AD_DOMENIU.split(".") if parte)


def _conexiune(legare: str, parola: str, gazda: str):
    from ldap3 import NONE, SIMPLE, Connection, Server, Tls

    tls = None
    if settings.AD_SSL:
        tls = Tls(validate=ssl.CERT_REQUIRED if settings.AD_VERIFICA_CERTIFICAT else ssl.CERT_NONE)
    server = Server(
        gazda,
        port=settings.AD_PORT,
        use_ssl=settings.AD_SSL,
        tls=tls,
        get_info=NONE,
        connect_timeout=settings.AD_TIMEOUT,
    )
    return Connection(
        server,
        user=legare,  # nume@sufix (UPN)
        password=parola,
        authentication=SIMPLE,
        read_only=True,
        receive_timeout=settings.AD_TIMEOUT,
        raise_exceptions=False,
    )


def _motiv(rezultat: dict) -> str:
    mesaj = str((rezultat or {}).get("message", ""))
    gasit = re.search(r"data ([0-9a-f]{3})", mesaj, re.IGNORECASE)
    return MOTIVE_AD.get(gasit.group(1).lower(), "") if gasit else ""


def _valoare(intrare, atribut: str) -> str:
    try:
        valoare = intrare[atribut].value
    except KeyError, IndexError:
        return ""
    return str(valoare or "").strip()


def verifica(utilizator: str, parola: str) -> RezultatAD:
    """
    Verifică utilizatorul și parola la controlerul de domeniu. Întoarce contul (cu numele și
    emailul din AD) sau un rezultat fără cont, cu motivul refuzului. EroareAD dacă niciun
    controler nu răspunde.
    """
    # parolă goală = legare anonimă, pe care AD o acceptă: nu trebuie să însemne „parolă corectă”
    if not parola:
        return RezultatAD()
    ident = identitate(utilizator)
    if ident is None:
        return RezultatAD()

    # primul controler care răspunde (fiecare cu AD_TIMEOUT secunde); dacă nu răspunde, următorul
    erori = []
    for gazda in settings.AD_SERVERE:
        try:
            rezultat = _verifica_la(gazda, ident, parola)
            rezultat.identitate = ident
            return rezultat
        except EroareAD as e:
            logger.warning("AD: %s nu răspunde: %s", gazda, e)
            erori.append(f"{gazda}: {e}")
    raise EroareAD("; ".join(erori) or "niciun controler de domeniu configurat")


def _verifica_la(gazda: str, ident: Identitate, parola: str) -> RezultatAD:
    from ldap3.core.exceptions import LDAPException
    from ldap3.utils.conv import escape_filter_chars

    sam = ident.nume
    conexiune = _conexiune(ident.upn, parola, gazda)
    try:
        if not conexiune.bind():
            rezultat = conexiune.result or {}
            if rezultat.get("result") == 49:  # invalidCredentials: parolă, cont blocat, expirat...
                return RezultatAD(motiv=_motiv(rezultat))
            raise EroareAD(
                f"legarea a eșuat: {rezultat.get('description')} {rezultat.get('message', '')}".strip()
            )
        # contul: după UPN (nume@exemplu.ro) sau, dacă UPN-ul e altul, după numele de cont
        conexiune.search(
            dn_domeniu(),
            "(&(objectCategory=person)(objectClass=user)"
            f"(|(userPrincipalName={escape_filter_chars(ident.upn)})(sAMAccountName={escape_filter_chars(sam)})))",
            attributes=["sAMAccountName", "givenName", "sn", "displayName", "mail", "userAccountControl"],
            size_limit=2,
        )
        if not conexiune.entries:
            # legat, dar contul nu se găsește (ex. alt arbore): se folosește numele introdus
            logger.warning("AD: %s s-a autentificat, dar nu a fost găsit în %s.", sam, dn_domeniu())
            return RezultatAD(cont=ContAD(utilizator=sam))
        return RezultatAD(cont=_cont_din(conexiune.entries[0], sam))
    except LDAPException as e:
        raise EroareAD(f"{type(e).__name__}: {e}") from e
    finally:
        with contextlib.suppress(Exception):  # conexiunea poate fi deja închisă
            conexiune.unbind()


_ATRIBUTE = [
    "sAMAccountName",
    "userPrincipalName",
    "givenName",
    "sn",
    "displayName",
    "mail",
    "userAccountControl",
]


def _cont_din(intrare, sam: str) -> ContAD:
    try:
        uac = int(_valoare(intrare, "userAccountControl") or 0)
    except ValueError:
        uac = 0
    prenume, nume = _valoare(intrare, "givenName"), _valoare(intrare, "sn")
    if not (prenume or nume):
        nume = _valoare(intrare, "displayName")
    return ContAD(
        utilizator=(_valoare(intrare, "sAMAccountName") or sam).casefold(),
        prenume=prenume[:150],
        nume=nume[:150],
        email=_valoare(intrare, "mail")[:254],
        activ=not uac & _ACCOUNTDISABLE,
        upn=_valoare(intrare, "userPrincipalName").casefold(),
    )


def cauta_conturi(utilizator: str, parola: str, nume: list[str]) -> dict[str, ContAD]:
    """
    Caută în AD conturile cu numele date (sAMAccountName sau UPN), legat cu contul
    `utilizator` (orice cont de domeniu poate citi conturile). Întoarce {nume: cont} pentru
    cele găsite. EroareAD dacă legarea nu reușește sau niciun controler nu răspunde.
    """
    from ldap3.core.exceptions import LDAPException
    from ldap3.utils.conv import escape_filter_chars

    ident = identitate(utilizator)
    if ident is None or not parola:
        raise EroareAD("cont de domeniu sau parolă lipsă")
    erori = []
    for gazda in settings.AD_SERVERE:
        conexiune = _conexiune(ident.upn, parola, gazda)
        try:
            if not conexiune.bind():
                rezultat = conexiune.result or {}
                raise EroareAD(_motiv(rezultat) or f"legarea a eșuat: {rezultat.get('description')}")
            gasite = {}
            for n in nume:
                sam = n.split("@", 1)[0]
                upn = "".join(
                    f"(userPrincipalName={escape_filter_chars(f'{sam}@{sufix}')})" for sufix in sufixe()
                )
                conexiune.search(
                    dn_domeniu(),
                    f"(&(objectCategory=person)(objectClass=user)(|(sAMAccountName={escape_filter_chars(sam)}){upn}))",
                    attributes=_ATRIBUTE,
                    size_limit=2,
                )
                if len(conexiune.entries) == 1:
                    gasite[n] = _cont_din(conexiune.entries[0], sam)
            return gasite
        except LDAPException as e:
            logger.warning("AD: %s nu răspunde: %s", gazda, e)
            erori.append(f"{gazda}: {type(e).__name__}: {e}")
        finally:
            with contextlib.suppress(Exception):
                conexiune.unbind()
    raise EroareAD("; ".join(erori) or "niciun controler de domeniu configurat")


def nume_de_domeniu(cont: ContAD) -> str:
    """Numele contului TaskPilot pentru un cont de domeniu: UPN-ul (ex. nume@exemplu.ro), dacă are
    un sufix acceptat; altfel numele de cont + primul sufix."""
    if cont.upn and cont.upn.rsplit("@", 1)[-1] in sufixe():
        return cont.upn
    return f"{cont.utilizator}@{sufixe()[0]}" if sufixe() else cont.utilizator


def doar_local(user) -> bool:
    """Superuser cu parolă locală: contul local de administrator nu se folosește prin domeniu."""
    return user.is_superuser and user.has_usable_password()


class ActiveDirectoryBackend(ModelBackend):
    """Autentificare cu contul de domeniu; după ModelBackend în AUTHENTICATION_BACKENDS."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not activ() or not username or not password:
            return None
        try:
            rezultat = verifica(username, password)
        except EroareAD as e:
            logger.error("Active Directory nu răspunde (%s): %s", ", ".join(settings.AD_SERVERE), e)
            if request is not None:
                request.motiv_autentificare = (
                    "Controlerul de domeniu nu răspunde; conturile locale funcționează în continuare."
                )
            return None
        cont = rezultat.cont
        if cont is None or not cont.activ:
            if request is not None and (rezultat.motiv or (cont and not cont.activ)):
                request.motiv_autentificare = rezultat.motiv or MOTIVE_AD["533"]
            return None

        # contul TaskPilot: cu numele scris (ex. „andrei.stan2@exemplu.ro”), fără sufix
        # („ion.popescu”) sau cu numele de cont din AD; altfel unul nou, cu numele scris
        ident = rezultat.identitate or identitate(username)
        candidati = [
            ident.upn if ident and ident.cu_sufix else "",
            ident.nume if ident else "",
            cont.utilizator,
        ]
        user = None
        for nume in dict.fromkeys(c for c in candidati if c):
            user = User.objects.filter(username__iexact=nume).first()
            if user is not None:
                break
        if user is None:
            cont.utilizator = ident.upn if ident and ident.cu_sufix else cont.utilizator
            user = self._cont_nou(cont)
        elif doar_local(user):
            logger.warning(
                "AD: %s este superuser cu parolă locală; se autentifică doar cu ea.", user.username
            )
            if request is not None:
                request.motiv_autentificare = "Acest cont de administrator se autentifică doar cu parola locală TaskPilot, nu cu cea de domeniu."
            return None
        else:
            self._completeaza(user, cont)
        return user if self.user_can_authenticate(user) else None

    @staticmethod
    def _cont_nou(cont: ContAD) -> User:
        from apps.jurnal.jurnal import Actiune, Modul, activitate

        user = User(username=cont.utilizator, first_name=cont.prenume, last_name=cont.nume, email=cont.email)
        user.set_unusable_password()  # doar parola de domeniu
        user.save()  # semnalul creează profilul, cu emailul pentru notificări
        logger.info("AD: cont TaskPilot creat pentru %s la prima autentificare.", user.username)
        activitate(
            Modul.AUTENTIFICARE,
            Actiune.ADAUGARE,
            f"Contul {user.username}",
            text="Creat la prima autentificare cu contul de domeniu.",
            user=user,
        )
        return user

    @staticmethod
    def _completeaza(user: User, cont: ContAD) -> None:
        """Numele și emailul din AD completează doar câmpurile goale (cele din TaskPilot rămân)."""
        campuri = [
            camp
            for camp, valoare in (
                ("first_name", cont.prenume),
                ("last_name", cont.nume),
                ("email", cont.email),
            )
            if valoare and not getattr(user, camp)
        ]
        for camp in campuri:
            setattr(
                user,
                camp,
                getattr(cont, {"first_name": "prenume", "last_name": "nume", "email": "email"}[camp]),
            )
        if campuri:
            user.save(update_fields=campuri)
        profil = getattr(user, "profile", None)
        if cont.email and profil is not None and not profil.email_to:
            profil.email_to = cont.email
            profil.save(update_fields=["email_to"])
