"""
Conexiunea la SQL Server, modificabilă din Administrare > Setări aplicație.

Setările bazei de date nu pot sta chiar în baza de date (aplicația are nevoie de ele
ca să se conecteze), deci se scriu în fișierul .env al serverului (TASKPILOT_ENV_FILE),
cel citit de servicii la pornire. Înainte de salvare se testează conexiunea, iar
fișierul vechi se păstrează într-o copie cu data în nume. Valorile noi se aplică
după repornirea serviciilor TaskPilot (web și notificări).
"""

import shutil
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.utils import timezone

CHEI = {
    "host": "DB_HOST",
    "port": "DB_PORT",
    "nume": "DB_NAME",
    "utilizator": "DB_USER",
    "parola": "DB_PASSWORD",
    "driver": "DB_DRIVER",
}


@dataclass
class Conexiune:
    host: str
    port: str
    nume: str
    utilizator: str
    parola: str
    driver: str


def fisier_env() -> Path:
    return Path(getattr(settings, "ENV_FILE", Path(settings.BASE_DIR) / ".env"))


def curenta() -> Conexiune:
    """Conexiunea cu care rulează aplicația acum."""
    db = settings.DATABASES["default"]
    return Conexiune(
        host=str(db.get("HOST", "")),
        port=str(db.get("PORT", "")),
        nume=str(db.get("NAME", "")),
        utilizator=str(db.get("USER", "")),
        parola=str(db.get("PASSWORD", "")),
        driver=str(db.get("OPTIONS", {}).get("driver", "")),
    )


def din_fisier() -> Conexiune | None:
    """Ce scrie acum în .env (poate diferi de cea curentă până la repornire)."""
    cale = fisier_env()
    if not cale.exists():
        return None
    valori = {}
    for linie in cale.read_text(encoding="utf-8-sig").splitlines():
        if "=" in linie and not linie.lstrip().startswith("#"):
            cheie, valoare = linie.split("=", 1)
            valori[cheie.strip()] = valoare.strip()
    actuala = curenta()
    return Conexiune(**{camp: valori.get(cheie, getattr(actuala, camp)) for camp, cheie in CHEI.items()})


def drivere() -> list[str]:
    """Driverele ODBC pentru SQL Server instalate pe server (cel mai nou întâi)."""
    try:
        import pyodbc

        gasite = [d for d in pyodbc.drivers() if "SQL Server" in d]
    except Exception:  # pyodbc lipsă/defect: lista rămâne goală, se păstrează driverul curent
        gasite = []
    return sorted(gasite, key=lambda d: ("ODBC Driver" in d, d), reverse=True)


def testeaza(c: Conexiune) -> tuple[bool, str]:
    """Încearcă o conexiune reală (5 secunde) și verifică dacă baza este una TaskPilot."""
    try:
        import pyodbc

        sir = (
            f"DRIVER={{{c.driver}}};SERVER={c.host},{c.port or 1433};DATABASE={c.nume};"
            f"UID={c.utilizator};PWD={c.parola};TrustServerCertificate=yes;"
        )
        with pyodbc.connect(sir, timeout=5) as conexiune:
            cursor = conexiune.cursor()
            cursor.execute("SELECT @@VERSION")
            versiune = (cursor.fetchone()[0] or "").splitlines()[0]
            cursor.execute("SELECT COUNT(*) FROM sys.tables WHERE name = 'django_migrations'")
            are_tabele = cursor.fetchone()[0] > 0
    except Exception as ex:
        return False, f"Conexiunea nu a reușit: {ex}"
    if not are_tabele:
        return True, (
            f"Conectat ({versiune}), dar baza „{c.nume}” nu conține încă tabelele TaskPilot: "
            "după repornire trebuie rulat „manage.py migrate” (install.ps1 / update.ps1 o fac)."
        )
    return True, f"Conectat: {versiune}, baza „{c.nume}” conține datele TaskPilot."


def salveaza(c: Conexiune) -> Path | None:
    """Scrie valorile în .env (celelalte rânduri rămân neschimbate). Întoarce copia de siguranță."""
    cale = fisier_env()
    copie = None
    linii = []
    if cale.exists():
        copie = cale.with_name(f"{cale.name}.bak-{timezone.localtime():%Y%m%d-%H%M%S}")
        shutil.copy2(cale, copie)
        linii = cale.read_text(encoding="utf-8-sig").splitlines()
    de_scris = {cheie: getattr(c, camp) for camp, cheie in CHEI.items()}
    rezultat = []
    for linie in linii:
        cheie = (
            linie.split("=", 1)[0].strip() if "=" in linie and not linie.lstrip().startswith("#") else None
        )
        if cheie in de_scris:
            rezultat.append(f"{cheie}={de_scris.pop(cheie)}")
        else:
            rezultat.append(linie)
    rezultat += [f"{cheie}={valoare}" for cheie, valoare in de_scris.items()]
    cale.write_text("\n".join(rezultat) + "\n", encoding="utf-8")
    return copie
