"""
Regulile evidenței clasificărilor (funcții pure, fără bază de date).

Câteva coloane ale machetei oficiale țin mai multe informații într-o singură
celulă; în baza de date rămân tot într-un singur câmp text, exact ca în Excel:

- „deținută și data de aplicare a acesteia”: ``"II din 01.01.2025"``
  (clasa + data); la editare se aleg separat clasa și data.
- „Vechimea în activitatea aeronautică”: ``"5 ani PV C3-1678 din 01.11.2021"``
  (numărul de ani + numărul procesului-verbal + data lui).

Tot aici: propunerea de clasă pentru anul viitor (eligibilitatea după
vechime) și normalizarea valorilor „pentru care este propus”.
"""

import re
from datetime import date, datetime

# ---------------------------------------------------------------- clase

CLASA_ATESTAT = "ATESTAT"
CLASE_DETINUTE = [CLASA_ATESTAT, "III", "II", "I"]

OBTINERE_III = "Obținere III"
OBTINERE_II = "Obținere II"
OBTINERE_I = "Obținere I"
MENTINERE_I = "Menținere I"
CLASE_PROPUSE = [OBTINERE_III, OBTINERE_II, OBTINERE_I, MENTINERE_I]
NU_INDEPLINESTE = "Nu îndeplinește nr. ani de vechime în activitatea aeronautică"

# clasa deținută -> (propunerea pentru anul viitor, ani minimi de vechime)
URMATOAREA_CLASA = {
    CLASA_ATESTAT: (OBTINERE_III, 2),
    "III": (OBTINERE_II, 3),
    "II": (OBTINERE_I, 4),
    "I": (MENTINERE_I, 0),
}

NR_ZILE_IMPLICIT = 30

# Valabilitatea probelor licenței, implicit: data susținerii + 4 ani (teoretică), + 2 ani
# (practică). Se completează singure, dar se pot modifica.
ANI_PROBA_TEORETICA = 4
ANI_PROBA_PRACTICA = 2
# Valabilitatea certificatului, implicit: data de aplicare a clasei deținute + 4 ani (modificabilă).
ANI_CERTIFICAT = 4


def adauga_ani(d: date | None, ani: int) -> date | None:
    """Aceeași zi și lună, cu `ani` ani mai târziu (29 februarie -> 28 februarie)."""
    if d is None:
        return None
    try:
        return d.replace(year=d.year + ani)
    except ValueError:  # 29 februarie într-un an nebisect
        return d.replace(year=d.year + ani, day=28)


def valabilitate_certificat(clasa_detinuta_data: str) -> date | None:
    """Valabilitatea implicită a certificatului: data de aplicare a clasei deținute + 4 ani
    („II din 01.01.2025” -> 01.01.2029); fără dată în clasă: None."""
    return adauga_ani(imparte_clasa(clasa_detinuta_data or "")[1], ANI_CERTIFICAT)


def valabilitate_proba_teoretica(data_sustinere: date | None) -> date | None:
    """Valabilitatea implicită a probei teoretice: data susținerii + 4 ani."""
    return adauga_ani(data_sustinere, ANI_PROBA_TEORETICA)


def valabilitate_proba_practica(data_sustinere: date | None) -> date | None:
    """Valabilitatea implicită a probei practice: data susținerii + 2 ani."""
    return adauga_ani(data_sustinere, ANI_PROBA_PRACTICA)


# (câmpul datei de susținere, câmpul valabilității, ani)
PROBE_LICENTA = (
    ("data_sustinere_proba_teoretica", "valabilitate_proba_teoretica", ANI_PROBA_TEORETICA),
    ("data_sustinere_proba_practica", "valabilitate_proba_practica", ANI_PROBA_PRACTICA),
)


def valabilitate_proba(data_noua, valabilitate_noua, data_veche, valabilitate_veche, ani: int):
    """
    Valabilitatea de salvat pentru o probă: cea introdusă de utilizator, iar dacă lipsește sau
    s-a schimbat doar data susținerii (valabilitatea a rămas cea veche), data susținerii + `ani`.
    """
    if not data_noua:
        return valabilitate_noua
    if valabilitate_noua is None or (data_noua != data_veche and valabilitate_noua == valabilitate_veche):
        return adauga_ani(data_noua, ani)
    return valabilitate_noua


def erori_date_licenta(date_licenta: dict) -> dict:
    """
    Valabilitatea unei probe nu poate fi înaintea datei de susținere a ei.
    Primește valorile (date sau None) după numele câmpurilor; întoarce {câmp: mesaj}.
    """
    erori = {}
    for proba, sustinere, valabilitate in (
        ("teoretice", "data_sustinere_proba_teoretica", "valabilitate_proba_teoretica"),
        ("practice", "data_sustinere_proba_practica", "valabilitate_proba_practica"),
    ):
        d_s, d_v = date_licenta.get(sustinere), date_licenta.get(valabilitate)
        if d_s and d_v and d_v < d_s:
            erori[valabilitate] = (
                f"Valabilitatea probei {proba} ({d_v:%d.%m.%Y}) nu poate fi înaintea datei "
                f"de susținere ({d_s:%d.%m.%Y})."
            )
    return erori


_DATA = r"\d{1,2}\.\d{1,2}\.\d{4}"
_RE_CLASA = re.compile(rf"^\s*(?P<clasa>.*?)\s+din\s+(?P<data>{_DATA})\s*$", re.IGNORECASE)
# „PV” e opțional: în date există și „2 ani C3-989 din 05.07.2024”.
_RE_VECHIME = re.compile(
    rf"^\s*(?P<ani>\d+)\s*(?:ani|an)\b\s*(?:PV\b\s*)?(?P<pv>.*?)\s*(?:din\s+(?P<data>{_DATA}))?\s*$",
    re.IGNORECASE,
)


def _data(text: str) -> date | None:
    try:
        return datetime.strptime(text, "%d.%m.%Y").date()
    except TypeError, ValueError:
        return None


def _format(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def imparte_clasa(text: str) -> tuple[str, date | None]:
    """ "II din 01.01.2025" -> ("II", date(2025, 1, 1)); fără dată -> (text, None)."""
    text = (text or "").strip()
    m = _RE_CLASA.match(text)
    if m and (d := _data(m["data"])):
        return m["clasa"].strip(), d
    return text, None


def compune_clasa(clasa: str, data_aplicare: date | None) -> str:
    clasa = (clasa or "").strip()
    if not clasa:
        return ""
    return f"{clasa} din {_format(data_aplicare)}" if data_aplicare else clasa


def clasa_standard(clasa: str) -> str | None:
    """ATESTAT / III / II / I indiferent de majuscule și spații; altceva -> None."""
    valoare = re.sub(r"\s+", "", (clasa or "")).upper()
    return valoare if valoare in CLASE_DETINUTE else None


def este_atestat(text_clasa_si_data: str) -> bool:
    return clasa_standard(imparte_clasa(text_clasa_si_data)[0]) == CLASA_ATESTAT


# ---------------------------------------------------------------- vechime


def imparte_vechime(text: str) -> tuple[int | None, str, date | None]:
    """ "5 ani PV C3-1678 din 01.11.2021" -> (5, "C3-1678", date(2021, 11, 1)).
    Text în altă formă -> (None, "", None) (rămâne text liber)."""
    m = _RE_VECHIME.match(text or "")
    if not m:
        return None, "", None
    return int(m["ani"]), (m["pv"] or "").strip(), _data(m["data"]) if m["data"] else None


def compune_vechime(ani: int | None, pv: str = "", data_pv: date | None = None) -> str:
    if ani is None:
        return ""
    text = f"{ani} {'an' if ani == 1 else 'ani'}"
    # „PV” se adaugă aici; dacă a fost scris și în câmp („PV C3-1678”), nu se dublează
    pv = re.sub(r"^(?:\s*P\.?\s*V\.?(?![A-Za-z0-9])[\s.:]*)+", "", pv or "", flags=re.IGNORECASE).strip()
    if pv:
        text += f" PV {pv}"
    if data_pv:
        text += f" din {_format(data_pv)}"
    return text


def vechime_anul_viitor(text: str) -> str:
    """Același text cu un an în plus (doar numărul de ani se schimbă)."""
    ani, pv, data_pv = imparte_vechime(text)
    if ani is None:
        return text or ""
    return compune_vechime(ani + 1, pv, data_pv)


# ---------------------------------------------------------------- propunere


def propunere_anul_viitor(clasa_detinuta_data: str, vechime: str, propusa_curenta: str = "") -> str:
    """
    Clasa pentru care este propusă persoana în anul viitor.

    Clasa următoare se stabilește după clasa deținută (ATESTAT -> Obținere III,
    III -> Obținere II, II -> Obținere I, I -> Menținere I), iar condiția este
    vechimea în activitatea aeronautică de anul viitor (anii actuali + 1):
    minimum 2 / 3 / 4 ani. Fără vechimea minimă: NU_INDEPLINESTE.

    Clasă deținută necunoscută (text liber) sau vechime fără număr de ani:
    nu se poate calcula, se păstrează propunerea curentă.
    """
    clasa = clasa_standard(imparte_clasa(clasa_detinuta_data)[0])
    if clasa is None:
        return propusa_curenta or ""
    propunere, ani_minimi = URMATOAREA_CLASA[clasa]
    if ani_minimi == 0:
        return propunere
    ani, _, _ = imparte_vechime(vechime)
    if ani is None:
        return propusa_curenta or ""
    return propunere if ani + 1 >= ani_minimi else NU_INDEPLINESTE


_RE_PROPUSA = re.compile(
    r"^\s*(obține|obtine|obținere|obtinere|menține|mentine|menținere|mentinere)\s+(.+?)\s*$", re.I
)


def normalizeaza_propusa(text: str) -> str:
    """ "Obtine III" / "Obține III" -> "Obținere III"; "Menține II" -> "Menținere II".
    Ce nu are această formă rămâne neschimbat (text liber)."""
    text = (text or "").strip()
    m = _RE_PROPUSA.match(text)
    if not m:
        return text
    actiune = "Obținere" if m[1].lower().startswith("ob") else "Menținere"
    clasa = clasa_standard(m[2]) or m[2].strip()
    return f"{actiune} {clasa}"
