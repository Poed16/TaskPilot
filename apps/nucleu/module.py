"""Mecanismul prin care modulele TaskPilot (Sarcini, Clasificări, Contabilitate)
își adaugă conținutul în paginile comune, fără ca nucleul să depindă de ele.

Un modul nou moștenește ModulTaskPilot în AppConfig-ul său și suprascrie
doar metodele de care are nevoie.
"""

from dataclasses import dataclass, field

from django.apps import apps


@dataclass
class SectiuneUtilizator:
    """Partea unui modul din pagina Administrare > Utilizatori > <utilizator>."""

    cheie: str  # valoarea câmpului ascuns „modul” din formularele secțiunii
    titlu: str  # ex. „Evidență”
    template: str  # șablonul secțiunii
    context: dict = field(default_factory=dict)


class ModulTaskPilot:
    """Mixin pentru AppConfig-ul unui modul TaskPilot."""

    ordine = 100

    @property
    def nume_afisat(self) -> str:
        """Numele modulului în interfață (ex. „Evidență”, nu eticheta tehnică)."""
        return getattr(self, "nume_interfata", "") or self.verbose_name.split(" (")[0]

    def context_panou(self, user) -> dict:
        """Valori pentru panoul principal (dashboard)."""
        return {}

    def context_profil(self, user) -> dict:
        """Valori pentru pagina de profil."""
        return {}

    def sectiune_utilizator(self, request, user) -> SectiuneUtilizator | None:
        """Drepturile utilizatorului în modul, pentru pagina lui de administrare."""
        return None

    def salveaza_utilizator(self, request, user) -> str | None:
        """Tratează un formular al secțiunii (POST cu „modul” = cheia ei); întoarce mesajul de succes."""
        return None

    def rezumat_utilizator(self, user) -> str:
        """Un text scurt pentru lista de utilizatori (ex. „2 unități”)."""
        return ""

    def reprogrameaza_notificari(self) -> str | None:
        """Regenerează notificările modulului; întoarce un rezumat pentru consolă."""
        return None

    def proceseaza_notificari(self) -> int:
        """Trimite notificările scadente ale modulului (apelat de worker). Întoarce câte au fost preluate."""
        return 0


def module_taskpilot() -> list[ModulTaskPilot]:
    return sorted(
        (c for c in apps.get_app_configs() if isinstance(c, ModulTaskPilot)),
        key=lambda c: c.ordine,
    )
