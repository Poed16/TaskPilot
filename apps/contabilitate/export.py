from copy import copy
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.styles import Alignment, Font
from openpyxl.utils import column_index_from_string, get_column_letter, range_boundaries

from .models import Document

TEMPLATE_DIR = Path(__file__).resolve().parent / "xlsx_templates"

# template, primul rând de poziții, capacitate (rânduri în machetă), zona de tipărire.
# Pozițiile peste capacitate primesc rânduri noi, inserate după ultimul rând al tabelului.
TEMPLATES = {
    Document.Tip.BC: ("bon_consum.xlsx", 9, 17, "A3:O27"),
    Document.Tip.BPTR: ("bptr.xlsx", 10, 20, "A1:Q31"),
    Document.Tip.BMMF: ("bmmf.xlsx", 14, 17, "A2:M36"),
    Document.Tip.NRCD: ("nrcd.xlsx", 16, 18, "A1:N37"),
}


class Randuri:
    """Rândurile din machetă după inserarea pozițiilor suplimentare.

    Celulele de sub tabel (semnături, subunități etc.) coboară cu numărul de rânduri inserate.
    """

    def __init__(self, ultimul_rand_pozitii, adaugate):
        self.ultimul = ultimul_rand_pozitii
        self.adaugate = adaugate

    def __call__(self, rand):
        return rand + self.adaugate if rand > self.ultimul else rand


def _insereaza_randuri(sheet, ultimul_rand, n):
    """Inserează n rânduri după ultimul rând de poziții, formatate la fel ca acesta.

    openpyxl mută valorile și stilurile, dar nu și celulele unite și înălțimile rândurilor,
    așa că acestea se mută aici.
    """
    if n <= 0:
        return
    de_mutat, model = [], []
    for zona in [str(r) for r in sheet.merged_cells.ranges]:
        min_col, min_row, max_col, max_row = range_boundaries(zona)
        if min_row > ultimul_rand:
            de_mutat.append((min_col, min_row, max_col, max_row))
            sheet.unmerge_cells(zona)
        elif min_row == max_row == ultimul_rand:
            model.append((min_col, max_col))

    inaltimi = {r: sheet.row_dimensions[r].height for r in range(ultimul_rand + 1, sheet.max_row + 1)}
    sheet.insert_rows(ultimul_rand + 1, n)
    for r in sorted(inaltimi, reverse=True):
        sheet.row_dimensions[r + n].height = inaltimi[r]

    for min_col, min_row, max_col, max_row in de_mutat:
        sheet.merge_cells(
            start_row=min_row + n, start_column=min_col, end_row=max_row + n, end_column=max_col
        )

    inaltime_model = sheet.row_dimensions[ultimul_rand].height
    for rand in range(ultimul_rand + 1, ultimul_rand + n + 1):
        sheet.row_dimensions[rand].height = inaltime_model
        for col in range(1, sheet.max_column + 1):
            sursa = sheet.cell(row=ultimul_rand, column=col)
            if sursa.has_style:
                sheet.cell(row=rand, column=col)._style = copy(sursa._style)
        for min_col, max_col in model:
            sheet.merge_cells(start_row=rand, start_column=min_col, end_row=rand, end_column=max_col)


def _incape(celula):
    """Textul mai lung decât celula (ex. unitatea + gestiunea) se micșorează în loc să fie tăiat."""
    celula.alignment = Alignment(
        horizontal=celula.alignment.horizontal, vertical=celula.alignment.vertical, shrink_to_fit=True
    )


def _uniformizeaza_pozitii(sheet, primul, ultimul):
    """Toate rândurile de poziții: vizibile și formatate la fel.

    Machetele primite au rânduri ascunse (NRCD: rândurile 22-29, adică pozițiile 7-14)
    și câteva rânduri formatate diferit (centrate, îngroșate, fără celulele unite ale
    celorlalte: în BPTR, la unele rânduri „Cantitate necesară” ajungea într-o coloană
    aproape invizibilă). Fiecare rând primește celulele unite cele mai frecvente în tabel,
    fiecare coloană stilul cel mai frecvent și fiecare rând înălțimea cea mai frecventă.
    """
    from collections import Counter

    pe_rand = {}
    for zona in [str(r) for r in sheet.merged_cells.ranges]:
        min_col, min_row, max_col, max_row = range_boundaries(zona)
        if primul <= min_row and max_row <= ultimul and min_row == max_row:
            pe_rand.setdefault(min_row, set()).add((min_col, max_col))
    tipare = Counter(frozenset(pe_rand.get(r, ())) for r in range(primul, ultimul + 1))
    model = tipare.most_common(1)[0][0]
    for rand in range(primul, ultimul + 1):
        existente = pe_rand.get(rand, set())
        if existente == model:
            continue
        for min_col, max_col in existente:
            sheet.unmerge_cells(start_row=rand, start_column=min_col, end_row=rand, end_column=max_col)
        for min_col, max_col in model:
            sheet.merge_cells(start_row=rand, start_column=min_col, end_row=rand, end_column=max_col)

    inaltimi = Counter(sheet.row_dimensions[r].height for r in range(primul, ultimul + 1))
    inaltime = inaltimi.most_common(1)[0][0]
    for col in range(1, sheet.max_column + 1):
        stiluri = Counter()
        exemple = {}
        for rand in range(primul, ultimul + 1):
            celula = sheet.cell(row=rand, column=col)
            if isinstance(celula, MergedCell) or getattr(celula, "_style", None) is None:
                continue
            cheie = tuple(celula._style)
            stiluri[cheie] += 1
            exemple.setdefault(cheie, celula._style)
        if not stiluri:
            continue
        stil = exemple[stiluri.most_common(1)[0][0]]
        for rand in range(primul, ultimul + 1):
            celula = sheet.cell(row=rand, column=col)
            if not isinstance(celula, MergedCell):
                celula._style = copy(stil)
    for rand in range(primul, ultimul + 1):
        sheet.row_dimensions[rand].hidden = False
        sheet.row_dimensions[rand].height = inaltime


def _cod_unitate(document):
    """În celula UNITATEA: indicativul (ex. UM00000), nu denumirea lungă."""
    return document.unitate_ref.cod() if document.unitate_ref_id else document.unitate


# „APROB” în colțul din dreapta-sus al fiecărui document: coloanele blocului și rândurile de
# deasupra documentului din machetă care nu se mai tipăresc (goale sau vechiul „APROB” cu
# numele de exemplu, la BPTR și NRCD).
# Coloanele sunt cele de după inserarea coloanei „Gestiune” (BPTR: deasupra titlului, ca în model).
BLOC_APROBARE = {
    Document.Tip.BC: ("M", (1, 2)),
    Document.Tip.BPTR: ("M", (1, 2, 3, 4)),
    Document.Tip.BMMF: ("K", (1,)),
    Document.Tip.NRCD: ("M", (1, 2, 3, 4)),
}
# rândurile blocului, ca în model: (text, înălțime); semnătura și ștampila se pun peste ele
RANDURI_APROBARE = (
    ("               APROB", 15),
    ("functie", 15),
    ("grad", 15),
    ("nume", 16.5),
)
SPATII_NUME = " " * 17


def aprobare_document(document):
    """(funcție, grad, nume) tipărite la „APROB”.

    Întâi cele păstrate pe document la înregistrare; dacă atunci unitatea nu avea încă
    comandantul completat, cele de acum ale unității.
    """
    antet = document.antet or {}
    if antet.get("aprobator_grad") or antet.get("aprobator_nume"):
        functie = _value(antet, "aprobator_functie")
        if not functie and document.unitate_ref_id:
            functie = document.unitate_ref.aprobare()[0]
        return functie or "COMANDANTUL", _value(antet, "aprobator_grad"), _value(antet, "aprobator_nume")
    if document.unitate_ref_id:
        return document.unitate_ref.aprobare()
    return _value(antet, "aprobator_functie") or "COMANDANTUL", "", ""


def _insereaza_sus(sheet, n):
    """Inserează n rânduri goale la începutul foii, cu tot ce e dedesubt mutat în jos
    (valori, stiluri, celule unite, înălțimi și rânduri ascunse)."""
    dimensiuni = {
        r: (d.height, d.hidden) for r, d in list(sheet.row_dimensions.items()) if d.height or d.hidden
    }
    zone = list(sheet.merged_cells.ranges)
    sheet.insert_rows(1, n)
    for zona in zone:
        zona.shift(row_shift=n)
    sheet.merged_cells.ranges = set(zone)
    for r in list(sheet.row_dimensions):
        sheet.row_dimensions[r].height = None
        sheet.row_dimensions[r].hidden = False
    for r, (inaltime, ascuns) in dimensiuni.items():
        sheet.row_dimensions[r + n].height = inaltime
        sheet.row_dimensions[r + n].hidden = ascuns


def _bloc_aprobare(sheet, document):
    """Adaugă „APROB” deasupra documentului. Întoarce câte rânduri au fost adăugate sus."""
    coloana, vechi = BLOC_APROBARE[document.tip]
    for rand in vechi:  # vechiul bloc din machetă (cu numele de exemplu) nu se mai tipărește
        for celula in sheet[rand]:
            if not isinstance(celula, MergedCell):
                celula.value = None
    font_macheta = sheet.cell(row=max(vechi) + 1, column=1).font
    n = len(RANDURI_APROBARE)
    _insereaza_sus(sheet, n)
    for rand in vechi:
        sheet.row_dimensions[rand + n].hidden = True

    functie, grad, nume = aprobare_document(document)
    texte = {"functie": functie, "grad": grad, "nume": f"{SPATII_NUME}{nume}" if nume else ""}
    for index, (cheie, inaltime) in enumerate(RANDURI_APROBARE, start=1):
        sheet.row_dimensions[index].height = inaltime
        celula = sheet[f"{coloana}{index}"]
        celula.value = texte.get(cheie, cheie) or None
        celula.font = Font(name=font_macheta.name or "Calibri", size=11)
        celula.alignment = Alignment(horizontal="left", vertical="bottom")
    return n


# Coloana „Gestiune”, inserată între „Număr document” și „Data”:
# (coloana nouă, rândurile etichetei, rândurile valorii, celula etichetei „Număr document”,
#  celula valorii numărului) - adresele din machetă, înainte de inserare.
COLOANA_GESTIUNE = {
    Document.Tip.BC: (3, (4, 5), (6, 7), "A4", "A6"),
    Document.Tip.BPTR: (3, (6, 7), (8, 8), "A6", "A8"),
    Document.Tip.BMMF: (3, (6, 6), (7, 8), "A6", "A7"),
    Document.Tip.NRCD: (5, (7, 8), (9, 9), "C7", "C9"),
}
LATIME_GESTIUNE = 17


def _insereaza_coloana(sheet, col):
    """Inserează o coloană goală înaintea coloanei `col`. Celulele unite care o traversează se
    lățesc (tabelul rămâne întreg), cele din dreapta se mută; lățimile coloanelor se mută și ele."""
    latimi = {}
    for cheie, dim in list(sheet.column_dimensions.items()):
        inceput = dim.min or column_index_from_string(cheie)
        sfarsit = dim.max or inceput
        for index in range(inceput, sfarsit + 1):
            latimi[index] = (dim.width, dim.hidden)
    zone = list(sheet.merged_cells.ranges)
    sheet.insert_cols(col)
    for zona in zone:
        if zona.min_col >= col:
            zona.shift(col_shift=1)
        elif zona.max_col >= col:
            zona.max_col += 1
    sheet.merged_cells.ranges = set(zone)
    for cheie in list(sheet.column_dimensions):
        del sheet.column_dimensions[cheie]
    for index, (latime, ascunsa) in latimi.items():
        nou = index + 1 if index >= col else index
        dim = sheet.column_dimensions[get_column_letter(nou)]
        dim.width, dim.hidden = latime, ascunsa
    # celulele noi iau stilul vecinului din dreapta (chenarele din tabele continuă)
    for rand in range(1, sheet.max_row + 1):
        vecin = sheet.cell(row=rand, column=col + 1)
        if vecin.has_style:
            sheet.cell(row=rand, column=col)._style = copy(vecin._style)


def _fara_ingrosare(font):
    nou = copy(font)
    nou.b = False
    return nou


def _coloana_gestiune(sheet, document):
    col, (e1, e2), (v1, v2), eticheta_numar, valoare_numar = COLOANA_GESTIUNE[document.tip]
    stil_eticheta = copy(sheet[eticheta_numar]._style)
    stil_valoare = copy(sheet[valoare_numar]._style)
    _insereaza_coloana(sheet, col)
    # „Număr document” și „Gestiune” (titluri și valori) nu sunt îngroșate
    for adresa in (eticheta_numar, valoare_numar):
        sheet[adresa].font = _fara_ingrosare(sheet[adresa].font)
    # rândul se poate înălța pentru o gestiune lungă: numărul rămâne centrat pe verticală
    numar = sheet[valoare_numar]
    numar.alignment = Alignment(horizontal=numar.alignment.horizontal or "center", vertical="center")
    sheet.column_dimensions[get_column_letter(col)].width = LATIME_GESTIUNE

    for (r1, r2), text, stil in (
        ((e1, e2), "Gestiune", stil_eticheta),
        ((v1, v2), document.gestiune or None, stil_valoare),
    ):
        for rand in range(r1, r2 + 1):
            sheet.cell(row=rand, column=col)._style = copy(stil)
        if r2 > r1:
            sheet.merge_cells(start_row=r1, start_column=col, end_row=r2, end_column=col)
        celula = sheet.cell(row=r1, column=col)
        celula.value = text
        celula.font = _fara_ingrosare(celula.font)
        # pe un singur rând, o denumire lungă trece pe două rânduri (rândul se înalță),
        # ca să nu fie micșorată până devine ilizibilă
        doua_randuri = r2 == r1 and len(text or "") > 18
        if doua_randuri:
            sheet.row_dimensions[r1].height = max(sheet.row_dimensions[r1].height or 15, 30)
        celula.alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=r2 > r1 or doua_randuri
        )


# capul de tabel, repetat pe fiecare pagină tipărită a unui document lung
HEADER_ROWS = {
    Document.Tip.BC: "8:8",
    Document.Tip.BPTR: "9:9",
    Document.Tip.BMMF: "12:13",
    Document.Tip.NRCD: "14:15",
}


def _value(data, key):
    return str(data.get(key) or "").strip()


def _decimal(data, key):
    raw = data.get(key)
    return Decimal(str(raw)) if raw not in (None, "") else None


def _amount(sheet, cell, amount):
    if amount is None:
        return
    sheet[cell] = float(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    sheet[cell].number_format = "#,##0.00"


def _quantity(sheet, cell, value):
    if value is None:
        return
    sheet[cell] = float(value)
    # „#,##0.####” afișa „2.” pentru numerele întregi
    sheet[cell].number_format = "#,##0" if value == value.to_integral_value() else "#,##0.####"


def _money_line(sheet, row, line, qty_col, price_col, value_col):
    qty = _decimal(line, "cantitate")
    price = _decimal(line, "pret")
    _quantity(sheet, f"{qty_col}{row}", qty)
    _amount(sheet, f"{price_col}{row}", price)
    if qty is not None and price is not None:
        _amount(sheet, f"{value_col}{row}", qty * price)


def _document_date_parts(document):
    d = document.data_document
    if d is None:  # data documentului e opțională: căsuțele rămân goale
        return None, None, None
    return d.day, d.month, d.year


def _prepare_workbook(document):
    filename, _, _, _ = TEMPLATES[document.tip]
    path = TEMPLATE_DIR / filename
    if not path.exists():
        raise ValueError(f"Lipsește macheta Excel pentru {document.get_tip_display()}.")
    workbook = load_workbook(path)
    return workbook, workbook.worksheets[0]


def _export_bc(document, sheet, R):
    header = document.antet
    day, month, year = _document_date_parts(document)
    number = document.inregistrare.numar

    sheet["A3"] = f"UNITATEA    {_cod_unitate(document)}"
    _incape(sheet["A3"])
    sheet["F3"] = f"Produs, lucrare (comanda): {_value(header, 'produs_lucrare')}"

    sheet["A6"] = number
    sheet["C6"] = day
    sheet["D6"] = month
    sheet["E6"] = year
    sheet["F4"] = "Gestionar"
    sheet["F6"] = _value(header, "gestionar")
    sheet["H6"] = _value(header, "primitor")

    order_parts = []
    if _value(header, "nr_comanda"):
        order_parts.append(f"Nr. comandă {_value(header, 'nr_comanda')}")
    if _value(header, "cod_produs"):
        order_parts.append(f"Cod produs {_value(header, 'cod_produs')}")
    if _value(header, "cda_nr"):
        order_parts.append(f"CDA nr. {_value(header, 'cda_nr')}")
    sheet["J4"] = "\n".join(order_parts)

    for index, line in enumerate(document.pozitii):
        row = 9 + index
        sheet[f"A{row}"] = index + 1
        sheet[f"B{row}"] = _value(line, "denumire")
        _quantity(
            sheet,
            f"G{row}",
            _decimal(line, "cantitate_necesara"),
        )
        sheet[f"I{row}"] = _value(line, "um")
        sheet[f"J{row}"] = _value(line, "nr_fisa")
        sheet[f"K{row}"] = _value(line, "categorie")
        _money_line(sheet, row, line, "L", "N", "O")

    # Rândul inferior este destinat semnăturilor pe exemplarul tipărit.
    sheet[f"J{R(26)}"] = "Gestionar"
    sheet[f"F{R(27)}"] = _value(header, "sef_compartiment")
    sheet[f"J{R(27)}"] = _value(header, "gestionar")
    sheet[f"N{R(27)}"] = _value(header, "primitor")

    # Unele versiuni ale machetei conțin formule reziduale în afara formularului.
    if sheet[f"L{R(57)}"].value is not None:
        sheet[f"L{R(57)}"] = None


def _export_bptr(document, sheet, R):
    header = document.antet
    day, month, year = _document_date_parts(document)
    number = document.inregistrare.numar

    sheet["A5"] = f"UNITATEA    {_cod_unitate(document)}"
    _incape(sheet["A5"])
    sheet["F5"] = f"Produs, lucrare (comanda): {_value(header, 'produs_lucrare')}"
    sheet["A8"] = number
    sheet["C8"] = day
    sheet["D8"] = month
    sheet["E8"] = year
    sheet["F6"] = "Gestionar"
    sheet["F8"] = _value(header, "gestionar")
    sheet["H8"] = _value(header, "primitor")

    order_parts = []
    if _value(header, "nr_comanda"):
        order_parts.append(f"Nr. comandă {_value(header, 'nr_comanda')}")
    if _value(header, "cod_produs"):
        order_parts.append(f"Cod produs {_value(header, 'cod_produs')}")
    sheet["J6"] = "\n".join(order_parts)

    # Elimină textul demonstrativ existent în modelul primit.
    if sheet["H15"].value:
        sheet["H15"] = None

    for index, line in enumerate(document.pozitii):
        row = 10 + index
        sheet[f"A{row}"] = index + 1
        sheet[f"B{row}"] = _value(line, "denumire")
        _quantity(
            sheet,
            f"G{row}",
            _decimal(line, "cantitate_necesara"),
        )
        sheet[f"I{row}"] = _value(line, "um")
        sheet[f"J{row}"] = _value(line, "nr_fisa")
        sheet[f"K{row}"] = _value(line, "categorie")
        _money_line(sheet, row, line, "L", "N", "P")

    sheet[f"F{R(31)}"] = _value(header, "sef_compartiment")
    sheet[f"J{R(31)}"] = _value(header, "gestionar")
    sheet[f"N{R(31)}"] = _value(header, "primitor")


def _export_bmmf(document, sheet, R):
    header = document.antet
    day, month, year = _document_date_parts(document)
    number = document.inregistrare.numar

    # Datele se completează în rândul liber aflat sub antet.
    # În machetă aceste zone sunt celule unite; se scrie în celula
    # din stânga-sus a fiecărei zone (A7:B8, H7:J8, K7:M8).
    sheet["A7"] = number
    sheet["C8"] = day
    sheet["D8"] = month
    sheet["E8"] = year
    sheet["H6"] = "Gestionar"
    sheet["H7"] = _value(header, "gestionar")
    sheet["K7"] = _value(header, "primitor")

    parte = _value(header, "parte")
    if parte:
        sheet["A9"] = f"Subsemnații din partea {parte}"

    temei = _value(header, "temei")
    temei_data = _value(header, "temei_data")
    if temei or temei_data:
        text = "mijloacelor fixe în baza"
        if temei:
            text += f" {temei}"
        if temei_data:
            text += f" din {temei_data}"
        sheet["A11"] = text

    for index, line in enumerate(document.pozitii):
        row = 14 + index
        sheet[f"A{row}"] = index + 1
        sheet[f"B{row}"] = _value(line, "denumire")
        sheet[f"F{row}"] = _value(line, "nr_inventar")
        sheet[f"G{row}"] = _value(line, "categorie")
        _quantity(sheet, f"J{row}", _decimal(line, "bucati"))
        _amount(sheet, f"K{row}", _decimal(line, "valoare"))

    sub_pred = _value(header, "subunitate_predatoare")
    sub_prim = _value(header, "subunitate_primitoare")
    if sub_pred:
        sheet[f"A{R(31)}"] = f"SUBUNITATEA PREDĂTOARE: {sub_pred}"
    if sub_prim:
        sheet[f"A{R(34)}"] = f"SUBUNITATEA PRIMITOARE: {sub_prim}"

    # Numele sunt completate în zonele prevăzute; semnăturile rămân olografe.
    sheet[f"A{R(33)}"] = _value(header, "gestionar")
    sheet[f"A{R(36)}"] = _value(header, "primitor")


def _export_nrcd(document, sheet, R):
    header = document.antet
    day, month, year = _document_date_parts(document)
    number = document.inregistrare.numar

    sheet["A5"] = f"Unitatea      {_cod_unitate(document)}"

    sheet["C9"] = number
    sheet["E9"] = day
    sheet["F9"] = month
    sheet["G9"] = year
    sheet["I9"] = _value(header, "cod_furnizor")
    sheet["J9"] = _value(header, "cod_primitor")
    sheet["K9"] = _value(header, "nr_contract")
    sheet["L9"] = _value(header, "nr_factura")
    sheet["N9"] = _value(header, "cod_creditor")

    membri = _value(header, "membri_comisie")
    furnizor = _value(header, "furnizor")
    sheet["A10"] = (
        f"Subsemnații {membri}, membri ai comisiei de recepție, "
        f"am procedat la recepționarea valorilor materiale furnizate de {furnizor}"
    )
    sheet["D11"] = (
        f"din {_value(header, 'localitate_furnizor')}" if _value(header, "localitate_furnizor") else "din"
    )
    sheet["I11"] = (
        f"cu vagonul/auto nr. {_value(header, 'transport')}"
        if _value(header, "transport")
        else "cu vagonul/auto nr."
    )
    sheet["A12"] = f"documente însoțitoare {_value(header, 'documente_insotitoare')}"
    sheet["E12"] = f"delegat {_value(header, 'delegat')}"

    for index, line in enumerate(document.pozitii):
        row = 16 + index
        sheet[f"A{row}"] = index + 1
        sheet[f"B{row}"] = _value(line, "denumire")
        sheet[f"H{row}"] = _value(line, "durata_folosinta")
        sheet[f"I{row}"] = _value(line, "cod_fisa")
        sheet[f"J{row}"] = _value(line, "um")
        _quantity(
            sheet,
            f"K{row}",
            _decimal(line, "cantitate_documente"),
        )
        _money_line(sheet, row, line, "L", "M", "N")

    # Zona de comisie permite text pe mai multe rânduri într-o singură celulă.
    members = [x.strip() for x in membri.replace(";", ",").split(",") if x.strip()]
    if members:
        # zona comisiei are două rânduri (36 și 37): numele se împart pe ele
        jumatate = (len(members) + 1) // 2 if len(members) > 2 else 1
        for rand, nume in ((R(36), members[:jumatate]), (R(37), members[jumatate:])):
            if not nume:
                continue
            celula = sheet[f"A{rand}"]
            celula.value = ", ".join(nume)
            celula.alignment = Alignment(
                horizontal=celula.alignment.horizontal, vertical="center", shrink_to_fit=True
            )

    sheet[f"I{R(36)}"] = _value(header, "gestionar")
    if document.data_document:
        sheet[f"M{R(36)}"] = document.data_document
        sheet[f"M{R(36)}"].number_format = "dd.mm.yyyy"


def export_xlsx(document):
    if document.stare != Document.Stare.INREGISTRAT:
        raise ValueError("Înregistrează documentul înainte de export.")

    _, first_row, capacity, print_area = TEMPLATES[document.tip]
    workbook, sheet = _prepare_workbook(document)

    # pozițiile peste capacitatea machetei primesc rânduri noi în același tabel
    extra = max(0, len(document.pozitii) - capacity)
    last_row = first_row + capacity - 1
    _insereaza_randuri(sheet, last_row, extra)
    _uniformizeaza_pozitii(sheet, first_row, last_row + extra)
    R = Randuri(last_row, extra)

    exporters = {
        Document.Tip.BC: _export_bc,
        Document.Tip.BPTR: _export_bptr,
        Document.Tip.BMMF: _export_bmmf,
        Document.Tip.NRCD: _export_nrcd,
    }
    exporters[document.tip](document, sheet, R)
    _coloana_gestiune(sheet, document)
    sus = _bloc_aprobare(sheet, document)

    # Foile goale din modelele primite nu sunt necesare în export.
    for blank in list(workbook.worksheets[1:]):
        if blank.max_row == 1 and blank.max_column == 1 and blank["A1"].value is None:
            workbook.remove(blank)

    # zona de tipărire începe acum cu blocul „APROB” (rândul 1)
    _, end = print_area.split(":")
    end_col = end.rstrip("0123456789")
    end_row = int(end[len(end_col) :])
    # o coloană în plus („Gestiune”)
    end_col = get_column_letter(column_index_from_string(end_col) + 1)
    sheet.print_area = f"A1:{end_col}{R(end_row) + sus}"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    if extra:
        # documentul lung se tipărește pe mai multe pagini, cu capul de tabel repetat
        sheet.page_setup.fitToHeight = 0
        prim, ultim = (int(x) + sus for x in HEADER_ROWS[document.tip].split(":"))
        sheet.print_title_rows = f"{prim}:{ultim}"
    else:
        sheet.page_setup.fitToHeight = 1

    result = BytesIO()
    workbook.save(result)
    return result.getvalue()
