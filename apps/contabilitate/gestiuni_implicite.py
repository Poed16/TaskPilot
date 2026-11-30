"""Lista implicită de gestiuni (din logic.txt). Fiecare unitate primește o copie a ei.

O folosesc: semnalul de la crearea unei unități (signals.py) și comanda de completare
pentru unitățile existente (migrarea 0008 copiază aceeași listă).
"""

GESTIUNI = [
    "Sanitar",
    "Echipament",
    "Cazarmare",
    "Alimente, MRH",
    "CL Carburanți și lubrifianți",
    "Auto",
    "Comunicații și informatică-TRS",
    "ATAM",
    "Apărare CBRN-Chimic",
    "Geniu",
    "TOPO",
    "Patrimoniu cultural",
    "Intermedia-SYS",
    "L.A.R.A",
]
DEPOZITE = [
    "Depozit UZ",
    "Depozit MRH",
    "Depozit alimente",
    "Depozit materiale consumabile",
    "Depozit a IV-a uz",
    "Depozit stoc L",
    "Depozit stoc M",
    "Depozit folosință",
    "Depozit serviciu O",
    "Depozit atipice",
]
LOCURI = [
    "Compania 1",
    "Compania 2",
    "Cp. Sprijin logistic",
    "Cp. Protecția forței",
    "Cp. 212 Apărare CBRN uz",
    "Bază sportivă",
    "A.R.T",
    "Formațiune cazarmare",
    "Cazarma 940 logistică uz",
    "Cazarma 940 940 domeniu public",
    "Cazarma 940 domeniu privat",
    "Patrimoniu cultural",
    "Casierie uz",
    "C.S.C.I. Comandament SMFA-LARA",
    "Muzeul unității",
    "Centru de informatică",
    "Cp. 1 SCZ SMFA",
    "Custodie uz",
    "Custodie muzeul național",
    "Custodie 01919",
    "Custodie 01912 Borcea",
    "Custodie 01877",
    "Custodie 01490",
    "Cp. 1 LARA SMFA",
    "Cp. 1 INTRANET SMFA",
    "Cp. 1 Magnetotecă SMFA",
    "Intermedia-SYS",
]

LISTA_IMPLICITA = [
    *(("GESTIUNE", d) for d in GESTIUNI),
    *(("DEPOZIT", d) for d in DEPOZITE),
    *(("LOC_FOLOSINTA", d) for d in LOCURI),
]
# cu numărul din logic.txt, pe categorie: (categorie, număr, denumire)
LISTA_NUMEROTATA = [
    *(("GESTIUNE", i, d) for i, d in enumerate(GESTIUNI, start=1)),
    *(("DEPOZIT", i, d) for i, d in enumerate(DEPOZITE, start=1)),
    *(("LOC_FOLOSINTA", i, d) for i, d in enumerate(LOCURI, start=1)),
]


def adauga_gestiuni_implicite(unitate):
    """Copiază lista implicită la o unitate; intrările deja existente rămân neatinse."""
    from .models import Gestiune

    existente = set(Gestiune.objects.filter(unitate=unitate).values_list("categorie", "denumire"))
    noi = [
        Gestiune(
            unitate=unitate,
            categorie=categorie,
            numar=numar,
            denumire=denumire,
            ordine=(index + 1) * 10,
        )
        for index, (categorie, numar, denumire) in enumerate(LISTA_NUMEROTATA)
        if (categorie, denumire) not in existente
    ]
    Gestiune.objects.bulk_create(noi)
    return len(noi)
