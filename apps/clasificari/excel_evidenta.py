"""
Export și import Excel pentru tabelul de evidență, în macheta oficială
(xlsx_templates/evidenta.xlsx = table.xlsx: 2 rânduri de antet, 21 de coloane A-U; în grupul
„Licență”, „Nr. înregistrare P.V. al probei teoretice” stă după „Valabilitate probă teoretică”).

- Export complet: valorile actuale.
- Export pentru anul viitor: vechimea +1 an și „pentru care este propus”
  calculată după regulile de eligibilitate (evidenta.propunere_anul_viitor).
- Import (.xlsx sau .xls): aceeași machetă sau o situație a licențelor (ex. foaia „SLPCI”:
  grad, nume, nr. certificat, datele probelor); persoana se recunoaște după „grad + nume”
  (sau doar după nume, dacă gradul s-a schimbat) în unitate și subunitățile ei, certificatul
  după număr. Celulele goale (sau „-”) nu șterg nimic; persoanele noi se adaugă în unitatea
  deschisă.
"""

import contextlib
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from django.db import transaction
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter

from .evidenta import (
    ANI_CERTIFICAT,
    NR_ZILE_IMPLICIT,
    PROBE_LICENTA,
    compune_clasa,
    compune_vechime,
    erori_date_licenta,
    imparte_clasa,
    imparte_vechime,
    normalizeaza_propusa,
    propunere_anul_viitor,
    valabilitate_proba,
    vechime_anul_viitor,
)
from .models import Clasificare, PersoanaUnitate

MACHETA = Path(__file__).resolve().parent / "xlsx_templates" / "evidenta.xlsx"
PRIMUL_RAND_DATE = 3
NR_COLOANE = 21
# Coloanele P-U (grupul „Licență”); exportul pentru anul viitor se oprește la O („Observații”).
PRIMA_COLOANA_LICENTA = 16
COLOANE_DATA = {8, 16, 17, 19, 20}  # H, P, Q, S, T (numerotare de la 1)
FORMAT_DATA = "dd.mm.yyyy"

_LINIE = Side(style="thin", color="999999")
_CHENAR = Border(left=_LINIE, right=_LINIE, top=_LINIE, bottom=_LINIE)
_FONT = Font(name="Times New Roman", size=11)
_ALINIERE = Alignment(wrap_text=True, vertical="top")


# ------------------------------------------------------------------ export


def _data_text(d) -> str:
    return d.strftime("%d.%m.%Y") if d else ""


def _celula_certificate(valori: list):
    """O valoare pe certificat; mai multe certificate -> rânduri în aceeași celulă."""
    valori = [v for v in valori if v not in (None, "")]
    if not valori:
        return None
    if len(valori) == 1:
        return valori[0]
    return "\n".join(_data_text(v) if isinstance(v, date) else str(v) for v in valori)


def rand_export(persoana, clasificari, nr: int, anul_viitor: bool = False) -> list:
    """Cele 21 de valori (coloanele A-U) ale unui rând."""
    vechime = persoana.vechime_activitate_aeronautica or ""
    propuse = [
        propunere_anul_viitor(c.clasa_detinuta_data, vechime, c.clasa_propusa)
        if anul_viitor
        else c.clasa_propusa
        for c in clasificari
    ]
    return [
        nr,
        _celula_certificate([c.numar_certificat for c in clasificari]),
        persoana.nume_afisat,
        persoana.promotia or None,
        persoana.specialitatea_militara or None,
        persoana.functie or None,
        (vechime_anul_viitor(vechime) if anul_viitor else vechime) or None,
        _celula_certificate([c.data_expirare for c in clasificari]),
        _celula_certificate([c.specialitatea_detinuta for c in clasificari]),
        _celula_certificate([c.clasa_detinuta_data for c in clasificari]),
        _celula_certificate(propuse),
        _celula_certificate([c.nr_zile_activitati_aeronautice for c in clasificari]),
        _celula_certificate([c.rezultat_ultima_verificare for c in clasificari]),
        _celula_certificate([c.propunerea_comisiei for c in clasificari]),
        _celula_certificate([c.observatii for c in clasificari]),
        persoana.data_sustinere_proba_teoretica,
        persoana.valabilitate_proba_teoretica,
        persoana.nr_pv_proba_teoretica or None,
        persoana.data_sustinere_proba_practica,
        persoana.valabilitate_proba_practica,
        persoana.nr_pv_proba_practica or None,
    ]


def export_excel(persoane, anul_viitor: bool = False) -> bytes:
    """
    Macheta oficială completată. Exportul complet are toate cele 21 de coloane;
    cel pentru anul viitor doar A-O (fără grupul „Licență”).
    """
    wb = load_workbook(MACHETA)
    ws = wb.active
    nr_coloane = NR_COLOANE
    if anul_viitor:
        nr_coloane = PRIMA_COLOANA_LICENTA - 1
        for zona in list(ws.merged_cells.ranges):
            if zona.max_col >= PRIMA_COLOANA_LICENTA:
                ws.unmerge_cells(str(zona))
        ws.delete_cols(PRIMA_COLOANA_LICENTA, NR_COLOANE - nr_coloane)
    for i, persoana in enumerate(persoane, start=1):
        clasificari = list(persoana.clasificari.all())
        r = PRIMUL_RAND_DATE + i - 1
        valori = rand_export(persoana, clasificari, i, anul_viitor)[:nr_coloane]
        for col, valoare in enumerate(valori, start=1):
            celula = ws.cell(row=r, column=col, value=valoare)
            celula.font = _FONT
            celula.alignment = _ALINIERE
            celula.border = _CHENAR
            if isinstance(valoare, date):
                celula.number_format = FORMAT_DATA
    ws.freeze_panes = "D3"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ------------------------------------------------------------------ import


def _normalizat(text) -> str:
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text).strip().casefold()


def _cheie_nume(text) -> str:
    # punctele și cratimele nu contează: „ANA-MARIA” = „Ana Maria”, „M.m. IV” = „M.m.IV”
    return re.sub(r"[\s.\-]+", " ", _normalizat(text)).strip()


# Câteva antete de control ale machetei (normalizate: fără diacritice, litere mici).
_ANTETE_ASTEPTATE = {
    (1, 2): "numar certificat",
    (1, 3): "grad nume",
    (1, 8): "valabilitatea certificatului",
    (1, 10): "clasa",
    (1, 15): "observatii",
}

# Câmpurile licenței. Coloanele lor se recunosc după antet, nu după poziție: în machetă
# (grupul „Licență”, P-U, inclusiv în fișierele exportate înainte de mutarea coloanelor) și
# în situațiile licențelor (ex. foaia „SLPCI”), oriunde ar fi ele în tabel.
CAMPURI_LICENTA = (
    "data_sustinere_proba_teoretica",
    "valabilitate_proba_teoretica",
    "nr_pv_proba_teoretica",
    "data_sustinere_proba_practica",
    "valabilitate_proba_practica",
    "nr_pv_proba_practica",
)
_CAMPURI_LICENTA_DATA = {
    "data_sustinere_proba_teoretica",
    "valabilitate_proba_teoretica",
    "data_sustinere_proba_practica",
    "valabilitate_proba_practica",
}
# Primele rânduri în care se caută antetul unei situații (deasupra pot fi titluri).
_RANDURI_ANTET = 15


def _camp_antet(antet) -> str | None:
    """
    Câmpul corespunzător antetului unei coloane, sau None. Ex.: „Data sustinere proba
    teoretica” -> data_sustinere_proba_teoretica; „VALABILITATE LICENTA PROBA PRACTICA” ->
    valabilitate_proba_practica; „Nr. Inregistrare PV” -> nr_pv_proba_teoretica (fără
    „practic” în antet, P.V.-ul este al probei teoretice).
    """
    if not isinstance(antet, str):
        return None
    a = _normalizat(antet)
    proba = "practica" if "practic" in a else "teoretica"
    if "valabilitate" in a and "certificat" in a:
        return None  # valabilitatea certificatului (coloana H a machetei)
    if "sustinere" in a:
        return f"data_sustinere_proba_{proba}"
    if a.startswith("valabilitate"):
        return f"valabilitate_proba_{proba}"
    if "inregistrare" in a:
        return f"nr_pv_proba_{proba}"
    if a == "grad":
        return "grad"
    if a.startswith("nume"):
        return "nume"
    if "certificat" in a:
        return "numar_certificat"
    return None


def _harta(antete) -> dict:
    """{câmp: indexul coloanei (de la 0)} pentru un rând de antet; prima coloană câștigă."""
    harta = {}
    for i, antet in enumerate(antete):
        camp = _camp_antet(antet)
        if camp and camp not in harta:
            harta[camp] = i
    return harta


def _text(valoare) -> str:
    if valoare is None:
        return ""
    if isinstance(valoare, float) and valoare.is_integer():
        valoare = int(valoare)
    text = str(valoare).strip()
    return "" if text in {"-", "—", "–"} else text


def _data(valoare, eticheta: str, erori: list) -> date | None:
    if valoare is None or _text(valoare) == "":
        return None
    if isinstance(valoare, datetime):
        return valoare.date()
    if isinstance(valoare, date):
        return valoare
    text = _text(valoare)
    for fmt in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    erori.append(f"{eticheta}: „{text}” nu este o dată (folosiți zz.ll.aaaa)")
    return None


@dataclass
class RezultatImport:
    persoane_noi: int = 0
    persoane_actualizate: int = 0
    certificate_noi: int = 0
    certificate_actualizate: int = 0
    erori: list = field(default_factory=list)
    avertismente: list = field(default_factory=list)


_ROMAN = {"I", "II", "III", "IV", "V", "VI"}


def _e_nume_de_familie(cuvant: str) -> bool:
    litere = [ch for ch in cuvant if ch.isalpha()]
    return len(litere) >= 2 and all(ch.isupper() for ch in litere) and cuvant.strip("()") not in _ROMAN


def _imparte_grad(text: str, grade_cunoscute: list[str]) -> tuple[str, str]:
    """
    "P.c.c. POPESCU Ion" -> ("P.c.c.", "POPESCU Ion").

    Întâi după cel mai lung grad cunoscut (gradele din evidență + lista oficială);
    altfel gradul este tot ce precedă numele de familie (primul cuvânt scris cu
    majuscule, ex. „Plt.maj. NOU Petre”). Fără nume de familie recunoscut,
    totul rămâne nume.
    """
    for grad in grade_cunoscute:
        if text.casefold().startswith(grad.casefold() + " "):
            return grad, text[len(grad) :].strip()
    cuvinte = text.split()
    for i, cuvant in enumerate(cuvinte):
        if _e_nume_de_familie(cuvant):
            return " ".join(cuvinte[:i]), " ".join(cuvinte[i:])
    return "", text


def _pe_certificate(valoare, n: int) -> list:
    """Valorile unei celule pentru n certificate (câte un rând de text pentru fiecare)."""
    if n > 1 and isinstance(valoare, str):
        bucati = [x.strip() for x in valoare.splitlines()]
        return (bucati + [""] * n)[:n]
    return [valoare] + [None] * (n - 1)


def _valori_licenta(valori: list, harta: dict, idx: int, erori: list) -> dict:
    """Câmpurile licenței dintr-un rând; coloanele lipsă dau valori goale (nu șterg nimic)."""
    rezultat = {}
    for camp in CAMPURI_LICENTA:
        i = harta.get(camp)
        valoare = valori[i] if i is not None and i < len(valori) else None
        if camp in _CAMPURI_LICENTA_DATA:
            rezultat[camp] = _data(valoare, f"Rândul {idx}, coloana {get_column_letter((i or 0) + 1)}", erori)
        else:
            rezultat[camp] = _text(valoare)
    return rezultat


def _verifica_licenta(rand: dict, erori: list) -> None:
    """Valabilitatea unei probe nu poate fi înaintea datei de susținere."""
    verificare = {camp: rand[camp] for camp in _CAMPURI_LICENTA_DATA}
    erori.extend(f"Rândul {rand['idx']}: {mesaj}" for mesaj in erori_date_licenta(verificare).values())


def _e_macheta(ws) -> bool:
    return all(
        _normalizat(ws.cell(row=r, column=c).value).startswith(_ANTETE_ASTEPTATE[(r, c)])
        for r, c in ((1, 2), (1, 3))
    )


def _antet_situatie(ws) -> tuple[int, dict] | None:
    """
    (rândul antetului, harta coloanelor) pentru o situație a licențelor: un tabel cu numele
    persoanei și cel puțin trei coloane ale licenței, cu antetul în primele rânduri ale foii
    (deasupra pot fi titluri). Altfel None.
    """
    for r, antete in enumerate(ws.iter_rows(max_row=_RANDURI_ANTET, values_only=True), start=1):
        harta = _harta(antete)
        if "nume" in harta and sum(camp in harta for camp in CAMPURI_LICENTA) >= 3:
            return r, harta
    return None


def _alege_foaia(wb):
    """
    Foaia de importat: întâi macheta de evidență, apoi situația licențelor cu cele mai multe
    coloane recunoscute (foaia deschisă în Excel are prioritate). Fără niciuna: foaia activă,
    iar verificarea machetei explică ce lipsește.
    """
    foi = [wb.active] + [ws for ws in wb.worksheets if ws is not wb.active]
    for ws in foi:
        if _e_macheta(ws):
            return ws, None
    situatii = [(ws, antet) for ws in foi if (antet := _antet_situatie(ws))]
    if situatii:
        return max(situatii, key=lambda s: len(s[1][1]))
    return foi[0], None


def _citeste_randuri(ws, rezultat: RezultatImport) -> list[dict]:
    """Rândurile machetei de evidență (2 rânduri de antet, coloanele A-U)."""
    cu_licenta = _text(ws.cell(row=1, column=PRIMA_COLOANA_LICENTA).value) != ""
    antete = {**_ANTETE_ASTEPTATE, **({(1, PRIMA_COLOANA_LICENTA): "licenta"} if cu_licenta else {})}
    for (r, c), asteptat in antete.items():
        gasit = _normalizat(ws.cell(row=r, column=c).value)
        if not gasit.startswith(asteptat):
            rezultat.erori.append(
                "Fișierul nu are structura machetei de evidență (table.xlsx): "
                f"pe rândul {r}, coloana {c} se aștepta „{asteptat}”. Se mai poate importa o "
                "situație a licențelor (ex. foaia „SLPCI”), cu coloanele Grad, Nume și prenume, "
                "Data susținere și Valabilitate pentru probele teoretică și practică, Nr. înregistrare PV."
            )
            return []

    # Grupul „Licență” lipsește din exportul pentru anul viitor: atunci datele de licență ale
    # persoanelor rămân neschimbate.
    licenta = {}
    if cu_licenta:
        sub = [ws.cell(row=2, column=c).value for c in range(PRIMA_COLOANA_LICENTA, NR_COLOANE + 1)]
        licenta = {
            camp: PRIMA_COLOANA_LICENTA - 1 + i for camp, i in _harta(sub).items() if camp in CAMPURI_LICENTA
        }
        lipsa = [camp for camp in CAMPURI_LICENTA if camp not in licenta]
        if lipsa:
            rezultat.erori.append(
                "Grupul „Licență” (coloanele P-U) nu are antetele machetei pe rândul 2 "
                f"(lipsesc: {', '.join(lipsa)})."
            )
            return []

    randuri = []
    for idx, row in enumerate(
        ws.iter_rows(min_row=PRIMUL_RAND_DATE, max_col=NR_COLOANE, values_only=True), start=PRIMUL_RAND_DATE
    ):
        valori = list(row) + [None] * (NR_COLOANE - len(row))
        if not cu_licenta:
            valori[PRIMA_COLOANA_LICENTA - 1 :] = [None] * (NR_COLOANE - PRIMA_COLOANA_LICENTA + 1)
        if not any(_text(v) for v in valori[1:]):
            continue
        erori = []
        nume = _text(valori[2])
        if not nume:
            rezultat.erori.append(f"Rândul {idx}: lipsește „Grad nume, prenumele tatălui, prenumele”.")
            continue

        # Certificatele: un rând poate avea mai multe, pe rânduri separate în aceeași celulă.
        numere = [x.strip() for x in _text(valori[1]).splitlines() if x.strip() and x.strip() != "-"]
        if not numere and any(_text(valori[c]) for c in range(7, 15)):
            # Date de certificat fără număr (există astfel de certificate în evidență):
            # se actualizează certificatul fără număr al persoanei.
            numere = [""]
        n = max(len(numere), 1)
        # coloanele H-O (index 7-14), împărțite pe certificate
        col = {c: _pe_certificate(valori[c], n) for c in range(7, 15)}

        certificate = []
        for i, numar in enumerate(numere):
            certificate.append(
                {
                    "numar": numar,
                    "valabilitate": _data(col[7][i], f"Rândul {idx}, coloana H", erori),
                    "specialitate": _text(col[8][i]),
                    "clasa": _text(col[9][i]),
                    "propusa": normalizeaza_propusa(_text(col[10][i])),
                    "nr_zile": _text(col[11][i]),
                    "rezultat": _text(col[12][i]),
                    "propunere": _text(col[13][i]),
                    "observatii": _text(col[14][i]),
                }
            )

        for cert in certificate:
            if cert["nr_zile"] and not cert["nr_zile"].isdigit():
                erori.append(f"Rândul {idx}: „Nr. zile” trebuie să fie un număr („{cert['nr_zile']}”)")
            clasa, data_clasa = imparte_clasa(cert["clasa"])
            if cert["clasa"]:
                if data_clasa:
                    cert["clasa"] = compune_clasa(clasa, data_clasa)
                else:
                    rezultat.avertismente.append(
                        f"Rândul {idx} ({nume}): „deținută și data de aplicare” fără dată "
                        f"(„{cert['clasa']}”) - importat ca text, completați data la editare."
                    )

        vechime = _text(valori[6])
        ani, pv, data_pv = imparte_vechime(vechime)
        if ani is not None:
            vechime = compune_vechime(ani, pv, data_pv)

        rand = {
            "idx": idx,
            "nume": nume,
            "promotia": _text(valori[3]),
            "specialitatea_militara": _text(valori[4]),
            "functie": _text(valori[5]),
            "vechime_activitate_aeronautica": vechime,
            **_valori_licenta(valori, licenta, idx, erori),
            "certificate": certificate,
            "certificate_h": [c["valabilitate"] for c in certificate if c["valabilitate"]],
            "numar_certificat_licenta": "",
        }
        _verifica_licenta(rand, erori)
        if erori:
            rezultat.erori.extend(erori)
        else:
            randuri.append(rand)
    return randuri


def _citeste_situatie(ws, rand_antet: int, harta: dict, rezultat: RezultatImport) -> list[dict]:
    """
    Rândurile unei situații a licențelor (ex. foaia „SLPCI”): grad, nume, număr certificat și
    datele probelor. Se actualizează doar licența persoanelor; certificatele nu se modifică.
    Rândurile fără nume (titluri, rânduri goale, legendă) sunt sărite.
    """
    randuri = []
    for idx, row in enumerate(ws.iter_rows(min_row=rand_antet + 1, values_only=True), start=rand_antet + 1):
        valori = list(row)

        def ia(camp, valori=valori):
            i = harta.get(camp)
            return valori[i] if i is not None and i < len(valori) else None

        nume, grad = _text(ia("nume")), _text(ia("grad"))
        numar = _text(ia("numar_certificat"))
        are_licenta = any(_text(ia(camp)) for camp in CAMPURI_LICENTA)
        if not nume:
            if are_licenta:
                rezultat.erori.append(f"Rândul {idx}: are date de licență, dar lipsește numele.")
            continue
        if not are_licenta and not numar:
            continue
        erori = []
        rand = {
            "idx": idx,
            "nume": f"{grad} {nume}".strip(),
            "grad": grad,
            "nume_fara_grad": nume,
            **_valori_licenta(valori, harta, idx, erori),
            "certificate": [],
            "certificate_h": [],
            "numar_certificat_licenta": numar,
            "situatie": True,
        }
        _verifica_licenta(rand, erori)
        if erori:
            rezultat.erori.extend(erori)
        else:
            randuri.append(rand)
    return randuri


def _deschide(fisier):
    """
    Registrul de lucru: .xlsx cu openpyxl; .xls (Excel 97-2003) citit cu xlrd și copiat într-un
    registru openpyxl, ca restul importului să fie același pentru ambele formate.
    """
    fisier.seek(0)
    inceput = fisier.read(8)
    fisier.seek(0)
    if not inceput.startswith(b"\xd0\xcf\x11\xe0"):  # semnătura fișierelor .xls
        return load_workbook(fisier, data_only=True)

    import xlrd
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    carte = xlrd.open_workbook(file_contents=fisier.read())
    wb = Workbook()
    wb.remove(wb.active)
    activa = 0
    for nr, foaie in enumerate(carte.sheets()):
        ws = wb.create_sheet(foaie.name[:31])
        if getattr(foaie, "sheet_visible", 0):  # în xlrd, „sheet_visible” = foaia deschisă în Excel
            activa = nr
        for r in range(foaie.nrows):
            for c in range(foaie.ncols):
                tip, valoare = foaie.cell_type(r, c), foaie.cell_value(r, c)
                if tip in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR) or valoare == "":
                    continue
                if tip == xlrd.XL_CELL_DATE:
                    with contextlib.suppress(ValueError, OverflowError, xlrd.xldate.XLDateError):
                        valoare = xlrd.xldate_as_datetime(valoare, carte.datemode)
                elif tip == xlrd.XL_CELL_BOOLEAN:
                    valoare = bool(valoare)
                elif isinstance(valoare, str):
                    valoare = ILLEGAL_CHARACTERS_RE.sub("", valoare)
                ws.cell(row=r + 1, column=c + 1, value=valoare)
    wb.active = activa
    return wb


CAMPURI_PERSOANA = (
    "promotia",
    "specialitatea_militara",
    "functie",
    "vechime_activitate_aeronautica",
    *CAMPURI_LICENTA,
)


def importa_excel(fisier, unitate, unitati_ids, grade_cunoscute: list[str]) -> RezultatImport:
    """
    Importă fișierul în unitate: macheta de evidență sau o situație a licențelor (.xlsx sau
    .xls). Totul sau nimic: la orice eroare nu se salvează nimic, iar erorile sunt raportate
    pe rânduri.
    """
    rezultat = RezultatImport()
    try:
        wb = _deschide(fisier)
    except Exception:
        rezultat.erori.append("Fișierul nu poate fi citit ca Excel (.xlsx sau .xls).")
        return rezultat

    ws, situatie = _alege_foaia(wb)
    randuri = _citeste_situatie(ws, *situatie, rezultat) if situatie else _citeste_randuri(ws, rezultat)
    if rezultat.erori:
        return rezultat
    if not randuri:
        rezultat.erori.append(f"Foaia „{ws.title}” nu conține niciun rând de date.")
        return rezultat

    existente = list(
        PersoanaUnitate.objects.filter(unitate_id__in=list(unitati_ids)).select_related("unitate")
    )
    dupa_id = {p.id: p for p in existente}
    dupa_cheie, dupa_nume = {}, {}
    for p in existente:
        for cheie in {_cheie_nume(p.nume_afisat), _cheie_nume(p.nume_complet)}:
            dupa_cheie.setdefault(cheie, []).append(p)
        dupa_nume.setdefault(_cheie_nume(p.nume_complet), []).append(p)
    # pentru situațiile licențelor: numărul certificatului și cuvintele numelui
    dupa_certificat = {}
    for persoana_id, numar in (
        Clasificare.objects.filter(persoana__unitate_id__in=list(unitati_ids))
        .exclude(numar_certificat="")
        .values_list("persoana_id", "numar_certificat")
    ):
        dupa_certificat.setdefault(numar.strip(), set()).add(persoana_id)
    cuvinte = {p.id: set(_cheie_nume(p.nume_afisat).split()) for p in existente}
    grade = sorted({g for g in grade_cunoscute if g}, key=len, reverse=True)
    alt_grad = []

    # potrivire înainte de orice scriere, ca erorile să oprească tot importul
    for rand in randuri:
        if "nume_fara_grad" not in rand:
            rand["grad"], rand["nume_fara_grad"] = _imparte_grad(rand["nume"], grade)
        gasite = {}
        if rand.get("situatie") and rand["numar_certificat_licenta"]:
            # situația licențelor: întâi după numărul certificatului (unic, scris la fel peste tot)
            gasite = {
                i: dupa_id[i]
                for i in dupa_certificat.get(rand["numar_certificat_licenta"], ())
                if i in dupa_id
            }
        if not gasite:
            gasite = {p.id: p for p in dupa_cheie.get(_cheie_nume(rand["nume"]), [])}
        if not gasite:
            # gradul s-a putut schimba între timp (avansare): persoana se caută și doar după nume
            gasite = {p.id: p for p in dupa_nume.get(_cheie_nume(rand["nume_fara_grad"]), [])}
        if not gasite and rand.get("situatie"):
            # în situații numele apare fără prenumele tatălui („ENESCU MIHAI” pentru
            # „ENESCU Petru MIHAI”): toate cuvintele din fișier se regăsesc în numele din evidență
            cautate = set(_cheie_nume(rand["nume_fara_grad"]).split())
            if len(cautate) >= 2:
                gasite = {i: dupa_id[i] for i, c in cuvinte.items() if cautate <= c}
        if len(gasite) == 1:
            p = next(iter(gasite.values()))
            if rand["grad"] and _cheie_nume(rand["grad"]) != _cheie_nume(p.grad):
                rand["grad_nou"] = True  # gradul din fișier îl înlocuiește pe cel din evidență
                alt_grad.append(f"{p.nume_afisat}: {p.grad or '-'} -> {rand['grad']}")
        if len(gasite) > 1:
            rezultat.erori.append(
                f"Rândul {rand['idx']}: „{rand['nume']}” se potrivește cu mai multe persoane "
                f"({', '.join(p.unitate.denumire for p in gasite.values())})."
            )
        rand["persoana"] = next(iter(gasite.values()), None)
    if rezultat.erori:
        return rezultat

    from apps.nucleu.models import SetariAplicatie

    zile_implicite = SetariAplicatie.curente().zile_notificare_implicit
    noi, numere_completate, certificate_lipsa = [], [], []
    with transaction.atomic():
        for rand in randuri:
            persoana = rand["persoana"]
            if persoana is None:
                persoana = PersoanaUnitate(
                    unitate=unitate,
                    grad=rand["grad"],
                    nume_complet=rand["nume_fara_grad"],
                    zile_notificare_expirare=zile_implicite,
                )
                rezultat.persoane_noi += 1
                noi.append(rand["nume"])
            else:
                rezultat.persoane_actualizate += 1
            numar = rand["numar_certificat_licenta"]
            if numar and not (persoana.pk and persoana.clasificari.filter(numar_certificat=numar).exists()):
                certificate = list(persoana.clasificari.all()) if persoana.pk else []
                if len(certificate) == 1 and not certificate[0].numar_certificat.strip():
                    # singurul certificat al persoanei nu avea număr: îl primește pe cel din fișier
                    certificate[0].numar_certificat = numar
                    certificate[0].save(update_fields=["numar_certificat"])
                    rezultat.certificate_actualizate += 1
                    numere_completate.append(f"{persoana.nume_afisat} (nr. {numar})")
                else:
                    certificate_lipsa.append(f"{rand['nume']} (nr. {numar})")
            if rand.get("grad_nou"):
                persoana.grad = rand["grad"]
                # gradul vechi era scris parțial în nume („M.m.” + „IV SAVA Gelu MIHAI”)
                cuvinte = persoana.nume_complet.split()
                if len(cuvinte) > 2 and cuvinte[0].strip(".") in _ROMAN:
                    persoana.nume_complet = " ".join(cuvinte[1:])
            vechi = {camp: getattr(persoana, camp) for camp in _CAMPURI_LICENTA_DATA}
            for camp in CAMPURI_PERSOANA:
                valoare = rand.get(camp)  # situația licențelor are doar câmpurile licenței
                if valoare not in (None, ""):
                    setattr(persoana, camp, valoare)
            # valabilitatea din fișier rămâne; dacă lipsește sau s-a schimbat doar data
            # susținerii, devine data + 4 ani (teoretică) / + 2 ani (practică)
            for camp_data, camp_valabilitate, ani in PROBE_LICENTA:
                setattr(
                    persoana,
                    camp_valabilitate,
                    valabilitate_proba(
                        getattr(persoana, camp_data),
                        getattr(persoana, camp_valabilitate),
                        vechi[camp_data],
                        vechi[camp_valabilitate],
                        ani,
                    ),
                )
            persoana.save()

            for cert in rand["certificate"]:
                c = Clasificare.objects.filter(persoana=persoana, numar_certificat=cert["numar"]).first()
                if c is None:
                    c = Clasificare(persoana=persoana, numar_certificat=cert["numar"])
                    rezultat.certificate_noi += 1
                else:
                    rezultat.certificate_actualizate += 1
                data_clasa_veche, valabilitate_veche = c.data_clasa_detinuta, c.data_expirare
                for camp, cheie in (
                    ("specialitatea_detinuta", "specialitate"),
                    ("clasa_detinuta_data", "clasa"),
                    ("clasa_propusa", "propusa"),
                    ("rezultat_ultima_verificare", "rezultat"),
                    ("propunerea_comisiei", "propunere"),
                    ("observatii", "observatii"),
                ):
                    if cert[cheie]:
                        setattr(c, camp, cert[cheie])
                # valabilitatea din fișier rămâne; lipsă sau cu doar data clasei schimbată:
                # data clasei + 4 ani
                c.data_expirare = valabilitate_proba(
                    c.data_clasa_detinuta,
                    cert["valabilitate"] or valabilitate_veche,
                    data_clasa_veche,
                    valabilitate_veche,
                    ANI_CERTIFICAT,
                )
                if cert["nr_zile"]:
                    c.nr_zile_activitati_aeronautice = int(cert["nr_zile"])
                elif c.nr_zile_activitati_aeronautice is None:
                    c.nr_zile_activitati_aeronautice = NR_ZILE_IMPLICIT
                c.save()  # semnalele: notificări + sincronizarea persoanei (valabilitate, ATESTAT)

    # mesajele care privesc multe persoane, câte unul pe tip (pagina arată cel mult 20)
    for lista, mesaj in (
        (alt_grad, "Gradul a fost actualizat din fișier"),
        (numere_completate, "Numărul certificatului a fost completat"),
        (
            certificate_lipsa,
            "Certificatul din fișier nu este în evidența persoanei (licența a fost importată; "
            "certificatul se adaugă din fișa persoanei)",
        ),
        (noi if randuri[0].get("situatie") else [], f"Persoane noi, adăugate în {unitate.denumire}"),
    ):
        if lista:
            rezultat.avertismente.append(f"{mesaj}, {len(lista)}: {'; '.join(lista)}.")
    return rezultat
