"""Fișierele de log din LOG_DIR (shared\\logs pe server): listare și citirea finalului.

Aici ajung și lucrurile care nu pot intra în baza de date: ieșirea serviciilor NSSM
(TaskPilot-Web.log, TaskPilot-Notificari.log), erorile de la pornire și cele din perioadele în
care SQL Server nu a răspuns.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.utils import timezone

CITIRE_MAXIMA = 4 * 1024 * 1024  # din finalul fișierului


@dataclass
class FisierLog:
    nume: str
    marime: int
    modificat: datetime

    @property
    def marime_text(self):
        if self.marime >= 1024 * 1024:
            return f"{self.marime / 1024 / 1024:.1f} MB"
        return f"{max(1, round(self.marime / 1024))} KB" if self.marime else "0 KB"


def director() -> Path:
    return Path(settings.LOG_DIR)


def fisiere() -> list[FisierLog]:
    d = director()
    if not d.is_dir():
        return []
    rezultat = []
    for cale in d.iterdir():
        if cale.is_file() and ".log" in cale.name.lower():
            st = cale.stat()
            rezultat.append(
                FisierLog(
                    cale.name,
                    st.st_size,
                    datetime.fromtimestamp(st.st_mtime, tz=timezone.get_current_timezone()),
                )
            )
    return sorted(rezultat, key=lambda f: f.modificat, reverse=True)


def cale_fisier(nume: str) -> Path | None:
    """Doar fișierele din listă (fără căi relative sau absolute venite din cerere)."""
    if nume not in {f.nume for f in fisiere()}:
        return None
    return director() / nume


def final(cale: Path, linii: int, filtru: str = "") -> tuple[list[str], bool]:
    """Ultimele `linii` rânduri (care conțin `filtru`, dacă e dat). Întoarce (rânduri, trunchiat)."""
    marime = cale.stat().st_size
    with cale.open("rb") as f:
        if marime > CITIRE_MAXIMA:
            f.seek(marime - CITIRE_MAXIMA)
            f.readline()  # primul rând poate fi tăiat
        continut = f.read()
    text = continut.decode("utf-8", errors="replace")
    randuri = text.splitlines()
    if filtru:
        filtru = filtru.lower()
        randuri = [r for r in randuri if filtru in r.lower()]
    return randuri[-linii:], marime > CITIRE_MAXIMA or len(randuri) > linii
