from io import BytesIO

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from apps.nucleu.models import UnitateMilitara
from apps.nucleu.testutils import parola_test

from .export import RANDURI_APROBARE, export_xlsx
from .models import AccesContabilitate, Document, Gestiune, Inregistrare, PersoanaDocument, Registru
from .services import inregistreaza

PAROLA = parola_test()

# blocul „APROB” adăugat deasupra fiecărui document coboară restul machetei
SUS = len(RANDURI_APROBARE)


def jos(celula, tip="BC"):
    """Adresa unei celule din machetă, în documentul exportat: sub blocul „APROB” și, de la
    coloana „Gestiune” încolo, cu o coloană mai la dreapta."""
    from openpyxl.utils import column_index_from_string, get_column_letter

    from .export import COLOANA_GESTIUNE

    coloana = celula.rstrip("0123456789")
    index = column_index_from_string(coloana)
    if index >= COLOANA_GESTIUNE[tip][0]:
        coloana = get_column_letter(index + 1)
    return f"{coloana}{int(celula[len(celula.rstrip('0123456789')) :]) + SUS}"


class ContabilitateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Pe SQL Server rândul vine din migrarea 0001; pe SQLite (fără migrări) îl creăm aici.
        Registru.objects.get_or_create(pk=1, defaults={"ultimul_numar": 0})
        cls.operator = get_user_model().objects.create_superuser(
            username="operator", email="operator@example.test", password=PAROLA
        )
        cls.unitate = UnitateMilitara.objects.create(
            denumire="UM Test",
            indicativ="TEST",
        )

    def document(self, tip):
        return Document.objects.create(
            tip=tip,
            data_document=timezone.localdate(),
            nume_document="Document test",
            unitate="UM Test",
            unitate_ref=self.unitate,
            antet={"gestionar": "Gestionar", "primitor": "Primitor"},
            pozitii=[{"denumire": "Material test", "cantitate": "2", "pret": "1.25"}],
            creat_de=self.operator,
        )

    def test_one_continuous_number_across_types_and_no_number_for_drafts(self):
        first = self.document(Document.Tip.BC)
        draft = self.document(Document.Tip.NRCD)
        second = self.document(Document.Tip.BMMF)
        self.assertFalse(Inregistrare.objects.exists())
        self.assertEqual(inregistreaza(first.pk, self.operator).numar, 1)
        self.assertEqual(inregistreaza(second.pk, self.operator).numar, 2)
        self.assertEqual(inregistreaza(first.pk, self.operator).numar, 1)
        self.assertEqual(Registru.objects.get(pk=1).ultimul_numar, 2)
        draft.refresh_from_db()
        self.assertEqual(draft.stare, Document.Stare.CIORNA)

    def test_export_populates_number_and_line_in_all_four_templates(self):
        cells = {
            Document.Tip.BC: ("A6", "B9", "O9"),
            Document.Tip.BPTR: ("A8", "B10", "P10"),
            Document.Tip.BMMF: ("A7", "B14", None),
            Document.Tip.NRCD: ("C9", "B16", "N16"),
        }
        for tip, (number_cell, name_cell, total_cell) in cells.items():
            with self.subTest(tip=tip):
                doc = self.document(tip)
                number = inregistreaza(doc.pk, self.operator).numar
                doc.refresh_from_db()
                sheet = load_workbook(BytesIO(export_xlsx(doc))).active
                self.assertIn(str(number), str(sheet[jos(number_cell, tip)].value))
                self.assertEqual(sheet[jos(name_cell, tip)].value, "Material test")
                if total_cell:
                    self.assertEqual(sheet[jos(total_cell, tip)].value, 2.5)

    def test_registered_document_cannot_be_edited(self):
        self.client.force_login(self.operator)
        doc = self.document(Document.Tip.BC)
        inregistreaza(doc.pk, self.operator)
        result = self.client.post(reverse("contabilitate:edit", args=[doc.pk]), {"unitate": "Altele"})
        self.assertRedirects(result, reverse("contabilitate:detail", args=[doc.pk]))
        doc.refresh_from_db()
        self.assertEqual(doc.unitate, "UM Test")

    def test_form_creates_draft_then_registration_allows_export(self):
        self.client.force_login(self.operator)
        result = self.client.post(
            reverse("contabilitate:create", args=["BC"]),
            {
                "data_document": "2026-09-26",
                "nume_document": "Protectie mufa RJ45",
                "unitate_ref": str(self.unitate.id),
                "gestionar": "Gestionar",
                "primitor": "Primitor",
                "pozitii-TOTAL_FORMS": "1",
                "pozitii-INITIAL_FORMS": "0",
                "pozitii-MIN_NUM_FORMS": "0",
                "pozitii-MAX_NUM_FORMS": "1000",
                "pozitii-0-denumire": "Material test",
                "pozitii-0-cantitate": "2",
                "pozitii-0-pret": "1.25",
            },
        )
        self.assertEqual(result.status_code, 302)
        doc = Document.objects.get()
        self.assertEqual(doc.stare, Document.Stare.CIORNA)
        self.assertEqual(doc.pozitii[0]["cantitate"], "2")
        self.assertEqual(self.client.get(reverse("contabilitate:export", args=[doc.pk])).status_code, 302)
        self.client.post(reverse("contabilitate:register", args=[doc.pk]))
        response = self.client.get(reverse("contabilitate:export", args=[doc.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"PK"))
        disposition = response["Content-Disposition"]
        self.assertIn('filename="20260926_N_1-Protectie mufa RJ45-[UM Test].xlsx"', disposition)

    def test_register_without_line_does_not_use_number(self):
        empty = Document.objects.create(
            tip=Document.Tip.BC,
            data_document=timezone.localdate(),
            nume_document="Document fără poziții",
            unitate="UM Test",
            unitate_ref=self.unitate,
            pozitii=[],
            creat_de=self.operator,
        )
        with self.assertRaises(ValueError):
            inregistreaza(empty.pk, self.operator)
        self.assertEqual(Registru.objects.get(pk=1).ultimul_numar, 0)

    def test_unprivileged_user_cannot_view_register_or_export(self):
        user = get_user_model().objects.create_user("fara_acces", password=PAROLA)
        doc = self.document(Document.Tip.BC)
        self.client.force_login(user)
        for url in (
            reverse("contabilitate:list"),
            reverse("contabilitate:detail", args=[doc.pk]),
            reverse("contabilitate:export", args=[doc.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(reverse("contabilitate:register", args=[doc.pk])).status_code, 403)

    # ---------- poziții nelimitate, câmpuri opționale, gestiuni, liste de persoane ----------

    def post_document(self, tip="BC", pozitii=(), **antet):
        date = {
            "unitate_ref": str(self.unitate.id),
            "pozitii-TOTAL_FORMS": str(len(pozitii)),
            "pozitii-INITIAL_FORMS": "0",
            "pozitii-MIN_NUM_FORMS": "0",
            "pozitii-MAX_NUM_FORMS": "1000",
            **antet,
        }
        for index, pozitie in enumerate(pozitii):
            for cheie, valoare in pozitie.items():
                date[f"pozitii-{index}-{cheie}"] = valoare
        return self.client.post(reverse("contabilitate:create", args=[tip]), date)

    def test_only_unit_is_required_and_empty_draft_can_be_saved(self):
        self.client.force_login(self.operator)
        result = self.post_document()
        self.assertEqual(result.status_code, 302)
        doc = Document.objects.get()
        self.assertIsNone(doc.data_document)
        self.assertEqual(doc.nume_document, "")
        self.assertEqual(doc.pozitii, [])
        # înregistrarea cere totuși cel puțin o poziție
        with self.assertRaises(ValueError):
            inregistreaza(doc.pk, self.operator)

        fara_unitate = self.client.post(
            reverse("contabilitate:create", args=["BC"]),
            {"pozitii-TOTAL_FORMS": "0", "pozitii-INITIAL_FORMS": "0"},
        )
        self.assertEqual(fara_unitate.status_code, 200)
        self.assertEqual(Document.objects.count(), 1)

    def test_position_without_name_is_kept(self):
        self.client.force_login(self.operator)
        self.post_document(pozitii=[{"cantitate": "3", "um": "buc"}, {}])
        doc = Document.objects.get()
        self.assertEqual(len(doc.pozitii), 1)
        self.assertEqual(doc.pozitii[0]["um"], "buc")
        self.assertEqual(doc.pozitii[0]["denumire"], "")

    def test_more_positions_than_template_rows_are_exported(self):
        self.client.force_login(self.operator)
        pozitii = [{"denumire": f"Material {i}", "cantitate": "1", "pret": "2"} for i in range(1, 31)]
        self.post_document(
            pozitii=pozitii, gestionar="Plt. Ion", primitor="Sg. Vasile", sef_compartiment="Mr. Șef"
        )
        doc = Document.objects.get()
        self.assertEqual(len(doc.pozitii), 30)
        inregistreaza(doc.pk, self.operator)
        doc.refresh_from_db()
        sheet = load_workbook(BytesIO(export_xlsx(doc))).active
        # BC: pozițiile încep pe rândul 9; macheta are 17 rânduri, deci 13 rânduri inserate
        self.assertEqual(sheet[jos("B9")].value, "Material 1")
        self.assertEqual(sheet[jos("B38")].value, "Material 30")
        self.assertEqual(sheet[jos("A38")].value, 30)
        self.assertEqual(sheet[jos("O38")].value, 2.0)
        # semnăturile au coborât cu 13 rânduri, iar celulele unite au rămas unite
        self.assertEqual(sheet[jos("J39")].value, "Gestionar")
        self.assertEqual(sheet[jos("F40")].value, "Mr. Șef")
        self.assertEqual(sheet[jos("J40")].value, "Plt. Ion")
        self.assertEqual(sheet[jos("N40")].value, "Sg. Vasile")
        unite = {str(r) for r in sheet.merged_cells.ranges}
        # celulele unite care traversează coloana „Gestiune” s-au lățit cu ea
        self.assertIn("B42:G42", unite)
        self.assertIn("A43:F44", unite)
        self.assertEqual(sheet.print_area, "'Sheet1'!$A$1:$P$44")

    def test_long_documents_export_for_every_type(self):
        for tip in Document.Tip.values:
            with self.subTest(tip=tip):
                doc = Document.objects.create(
                    tip=tip,
                    unitate="UM Test",
                    unitate_ref=self.unitate,
                    antet={"gestionar": "G", "primitor": "P", "membri_comisie": "A; B"},
                    pozitii=[{"denumire": f"M{i}", "cantitate": "1", "pret": "1"} for i in range(40)],
                    creat_de=self.operator,
                )
                inregistreaza(doc.pk, self.operator)
                doc.refresh_from_db()
                sheet = load_workbook(BytesIO(export_xlsx(doc))).active
                valori = [c.value for row in sheet.iter_rows() for c in row]
                self.assertIn("M39", valori)
                self.assertIn("G", valori)
                # toate pozițiile sunt vizibile (macheta NRCD ascundea rândurile 22-29)
                # și au aceleași celule unite (în BPTR unele rânduri pierdeau unirea G:H)
                from openpyxl.utils import range_boundaries

                from .export import TEMPLATES

                primul = TEMPLATES[tip][1] + SUS
                ultimul = primul + 39
                self.assertFalse([r for r in range(primul, ultimul + 1) if sheet.row_dimensions[r].hidden])
                unite = {}
                for zona in sheet.merged_cells.ranges:
                    c1, r1, c2, r2 = range_boundaries(str(zona))
                    if primul <= r1 == r2 <= ultimul:
                        unite.setdefault(r1, set()).add((c1, c2))
                self.assertEqual(len({frozenset(unite.get(r, ())) for r in range(primul, ultimul + 1)}), 1)

    def test_gestiune_is_saved_with_its_number_and_exported_in_its_own_column(self):
        # lista unității vine din semnalul de creare a unității, cu numerele din logic.txt
        gestiune = Gestiune.objects.get(unitate=self.unitate, denumire="Echipament")
        self.assertEqual(gestiune.eticheta, "2. Echipament")
        self.client.force_login(self.operator)
        self.post_document(pozitii=[{"denumire": "Bocanci"}], gestiune=str(gestiune.id))
        doc = Document.objects.get()
        self.assertEqual(doc.gestiune_ref, gestiune)
        self.assertEqual(doc.gestiune, "2. Echipament")
        inregistreaza(doc.pk, self.operator)
        doc.refresh_from_db()
        sheet = load_workbook(BytesIO(export_xlsx(doc))).active
        # coloana „Gestiune”, între „Număr document” și „Data” (BC: coloana C)
        self.assertEqual(sheet[f"C{4 + SUS}"].value, "Gestiune")
        self.assertEqual(sheet[f"C{6 + SUS}"].value, "2. Echipament")
        # numărul documentului și gestiunea nu sunt îngroșate
        self.assertFalse(sheet[f"C{6 + SUS}"].font.b)
        self.assertFalse(sheet[f"A{6 + SUS}"].font.b)
        self.assertFalse(sheet[f"A{4 + SUS}"].font.b)  # titlul „Număr document”
        self.assertFalse(sheet[f"C{4 + SUS}"].font.b)  # titlul „Gestiune”
        self.assertEqual(sheet[f"D{5 + SUS}"].value, "Ziua")
        # în celula UNITATEA: indicativul, fără gestiune
        self.assertEqual(sheet[jos("A3")].value, "UNITATEA    TEST")
        # textul rămâne pe document chiar dacă gestiunea e redenumită ulterior
        gestiune.denumire = "Echipament nou"
        gestiune.save()
        doc.refresh_from_db()
        self.assertEqual(doc.gestiune, "2. Echipament")

    def test_registry_per_type_shows_only_that_type(self):
        self.client.force_login(self.operator)
        bc = self.document(Document.Tip.BC)
        bc.nume_document = "Doar BC"
        bc.save()
        nrcd = self.document(Document.Tip.NRCD)
        nrcd.nume_document = "Doar NRCD"
        nrcd.save()
        inregistreaza(bc.pk, self.operator)
        inregistreaza(nrcd.pk, self.operator)
        general = self.client.get(reverse("contabilitate:registry"))
        self.assertContains(general, "Doar BC")
        self.assertContains(general, "Doar NRCD")
        pe_tip = self.client.get(reverse("contabilitate:registry_type", args=["nrcd"]))
        self.assertContains(pe_tip, "Doar NRCD")
        self.assertNotContains(pe_tip, "Doar BC")
        self.assertEqual(
            self.client.get(reverse("contabilitate:registry_type", args=["xx"])).status_code, 404
        )

    def utilizator(self, nume, rol, unitate=None):
        user = get_user_model().objects.create_user(nume, password=PAROLA)
        AccesContabilitate.objects.create(user=user, unitate=unitate or self.unitate, rol=rol)
        return user

    def test_lists_page_is_only_for_supervisors(self):
        url = reverse("contabilitate:lists")
        for nume, rol in (("op_fara", "OPERATOR"), ("cititor", "VIZUALIZARE")):
            self.client.force_login(self.utilizator(nume, rol))
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(
                self.client.post(url, {"actiune": "persoane_adauga", "nume": "X"}).status_code, 403
            )
            # meniul nu arată pagina
            self.assertNotContains(self.client.get(reverse("contabilitate:list")), "Persoane și gestiuni")

        self.client.force_login(self.utilizator("sup_liste", "SUPERVIZOR"))
        self.assertContains(self.client.get(reverse("contabilitate:list")), "Persoane și gestiuni")
        self.client.post(
            url, {"unitate": self.unitate.id, "actiune": "persoane_adauga", "nume": "Plt. Ion\n\nMr. Ana"}
        )
        self.assertEqual(
            sorted(PersoanaDocument.objects.filter(unitate=self.unitate).values_list("nume", flat=True)),
            ["Mr. Ana", "Plt. Ion"],
        )
        self.client.post(
            url,
            {
                "unitate": self.unitate.id,
                "actiune": "gestiune_adauga",
                "categorie": "DEPOZIT",
                "denumire": "D9",
            },
        )
        self.assertTrue(Gestiune.objects.filter(unitate=self.unitate, denumire="D9").exists())

    def test_lists_are_per_unit(self):
        alta = UnitateMilitara.objects.create(denumire="UM Alta", indicativ="ALTA")
        PersoanaDocument.objects.create(unitate=alta, nume="Nume din altă unitate")
        Gestiune.objects.create(unitate=alta, categorie="DEPOZIT", denumire="Depozit străin")
        user = self.utilizator("sup_test", AccesContabilitate.Rol.SUPERVIZOR)
        url = reverse("contabilitate:lists")
        self.client.force_login(user)
        self.assertNotContains(self.client.get(url), "Nume din altă unitate")
        self.assertNotContains(self.client.get(url, {"fila": "gestiuni"}), "Depozit străin")
        self.assertEqual(self.client.get(url, {"unitate": alta.id}).status_code, 403)
        for date in (
            {"unitate": alta.id, "actiune": "persoane_adauga", "nume": "X"},
            {"unitate": alta.id, "actiune": "gestiune_adauga", "categorie": "DEPOZIT", "denumire": "Y"},
        ):
            self.assertEqual(self.client.post(url, date).status_code, 403)
        # o gestiune a altei unități nu se poate modifica nici prin id
        strain = Gestiune.objects.get(denumire="Depozit străin")
        self.client.post(
            url, {"unitate": self.unitate.id, "actiune": "gestiune_comuta", "gestiune": strain.id}
        )
        strain.refresh_from_db()
        self.assertTrue(strain.activa)

    def test_every_unit_has_its_own_gestiuni(self):
        from .gestiuni_implicite import LISTA_IMPLICITA

        noua = UnitateMilitara.objects.create(denumire="UM Nouă", indicativ="NOUA")
        self.assertEqual(Gestiune.objects.filter(unitate=noua).count(), len(LISTA_IMPLICITA))
        self.assertEqual(len(LISTA_IMPLICITA), 51)
        # subunitățile nu au gestiuni proprii
        sub = UnitateMilitara.objects.create(denumire="Subunitate", indicativ="SUB", parinte=noua)
        self.assertFalse(Gestiune.objects.filter(unitate=sub).exists())
        # schimbarea la o unitate nu o atinge pe cealaltă
        Gestiune.objects.filter(unitate=noua, denumire="Sanitar").update(denumire="Sanitar nou")
        self.assertTrue(Gestiune.objects.filter(unitate=self.unitate, denumire="Sanitar").exists())

    def test_document_gestiune_must_belong_to_document_unit(self):
        alta = UnitateMilitara.objects.create(denumire="UM Alta", indicativ="ALTA")
        straina = Gestiune.objects.get(unitate=alta, denumire="Sanitar")
        proprie = Gestiune.objects.get(unitate=self.unitate, denumire="Sanitar")
        self.client.force_login(self.operator)
        self.post_document(gestiune=str(straina.id))
        self.assertFalse(Document.objects.exists())
        self.post_document(gestiune=str(proprie.id))
        self.assertEqual(Document.objects.get().gestiune_ref, proprie)
        formular = self.client.get(reverse("contabilitate:create", args=["BC"]))
        self.assertContains(formular, 'id="gestiuni-unitati"')

    def test_operator_and_supervisor_delete_drafts_viewer_cannot(self):
        cititor = self.utilizator("cit_sterge", AccesContabilitate.Rol.VIZUALIZARE)
        ciorna = self.document(Document.Tip.BC)
        url = reverse("contabilitate:delete", args=[ciorna.pk])
        self.client.force_login(cititor)
        self.assertNotContains(
            self.client.get(reverse("contabilitate:detail", args=[ciorna.pk])), "Șterge ciorna"
        )
        self.assertEqual(self.client.post(url).status_code, 403)

        for nume, rol in (("op_sterge", "OPERATOR"), ("sup_sterge", "SUPERVIZOR")):
            ciorna = self.document(Document.Tip.BC)
            self.client.force_login(self.utilizator(nume, rol))
            self.assertEqual(self.client.get(reverse("contabilitate:create", args=["BC"])).status_code, 200)
            self.assertContains(
                self.client.get(reverse("contabilitate:detail", args=[ciorna.pk])), "Șterge ciorna"
            )
            self.client.post(reverse("contabilitate:delete", args=[ciorna.pk]))
            self.assertFalse(Document.objects.filter(pk=ciorna.pk).exists())

            # documentele înregistrate nu se șterg
            inregistrat = self.document(Document.Tip.BC)
            inregistreaza(inregistrat.pk, self.operator)
            self.client.post(reverse("contabilitate:delete", args=[inregistrat.pk]))
            self.assertTrue(Document.objects.filter(pk=inregistrat.pk).exists())

    def test_admin_user_page_gives_supervisor_role(self):
        user = get_user_model().objects.create_user("primeste", password=PAROLA)
        self.client.force_login(self.operator)
        url = reverse("admin_utilizator", args=[user.id])
        for rol in ("OPERATOR", "SUPERVIZOR"):
            self.client.post(
                url, {"modul": "contabilitate", "actiune": "rol", "unitate": self.unitate.id, "rol": rol}
            )
            self.assertEqual(AccesContabilitate.objects.get(user=user).rol, rol)
        pagina = self.client.get(url)
        self.assertContains(pagina, "Supervizor")
        self.assertNotContains(pagina, 'name="gestioneaza_liste"')

    def test_gestiuni_used_in_documents_cannot_be_deleted(self):
        self.client.force_login(self.operator)
        url = reverse("contabilitate:lists")
        gestiune = Gestiune.objects.get(unitate=self.unitate, denumire="Sanitar")
        doc = self.document(Document.Tip.BC)
        doc.gestiune_ref = gestiune
        doc.save()
        self.client.post(
            url, {"unitate": self.unitate.id, "actiune": "gestiune_sterge", "gestiune": gestiune.id}
        )
        self.assertTrue(Gestiune.objects.filter(pk=gestiune.pk).exists())
        self.client.post(
            url, {"unitate": self.unitate.id, "actiune": "gestiune_comuta", "gestiune": gestiune.id}
        )
        gestiune.refresh_from_db()
        self.assertFalse(gestiune.activa)

    def test_users_only_see_documents_of_their_units(self):
        alta = UnitateMilitara.objects.create(denumire="UM Alta", indicativ="ALTA")
        user = get_user_model().objects.create_user("doar_test", password=PAROLA)
        AccesContabilitate.objects.create(
            user=user, unitate=self.unitate, rol=AccesContabilitate.Rol.OPERATOR
        )
        propriu = self.document(Document.Tip.BC)
        propriu.nume_document = "Document propriu"
        propriu.save()
        strain = Document.objects.create(
            tip=Document.Tip.BC,
            nume_document="Document străin",
            unitate="UM Alta",
            unitate_ref=alta,
            pozitii=[{"denumire": "X"}],
            creat_de=self.operator,
        )
        inregistreaza(propriu.pk, self.operator)
        inregistreaza(strain.pk, self.operator)
        self.client.force_login(user)
        for url in (reverse("contabilitate:list"), reverse("contabilitate:registry")):
            pagina = self.client.get(url)
            self.assertContains(pagina, "Document propriu")
            self.assertNotContains(pagina, "Document străin")
        for nume in ("detail", "export", "edit"):
            self.assertEqual(
                self.client.get(reverse(f"contabilitate:{nume}", args=[strain.pk])).status_code, 403
            )
        # nu poate crea documente pe unitatea altcuiva
        result = self.client.post(
            reverse("contabilitate:create", args=["BC"]),
            {"unitate_ref": str(alta.id), "pozitii-TOTAL_FORMS": "0", "pozitii-INITIAL_FORMS": "0"},
        )
        self.assertEqual(result.status_code, 200)
        self.assertFalse(Document.objects.filter(unitate_ref=alta, creat_de=user).exists())


class AprobareTests(TestCase):
    """Blocul „APROB” (cine aprobă documentul) din colțul fiecărui document exportat."""

    @classmethod
    def setUpTestData(cls):
        Registru.objects.get_or_create(pk=1, defaults={"ultimul_numar": 0})
        cls.admin = get_user_model().objects.create_superuser("admin_aprob", "a@ex.test", PAROLA)
        cls.unitate = UnitateMilitara.objects.create(
            denumire="UM Aprob",
            indicativ="00000",
            comandant_functie="COMANDANTUL UM 00000",
            comandant_grad="Colonel",
            comandant_nume="Mihai ENESCU",
        )
        cls.sub = UnitateMilitara.objects.create(denumire="Compania 1", parinte=cls.unitate)

    def document(self, tip, unitate=None):
        doc = Document.objects.create(
            tip=tip,
            unitate="UM Aprob",
            unitate_ref=unitate or self.unitate,
            antet={"gestionar": "G"},
            pozitii=[{"denumire": "Material", "cantitate": "1", "pret": "1"}],
            creat_de=self.admin,
        )
        inregistreaza(doc.pk, self.admin)
        doc.refresh_from_db()
        return doc

    def bloc(self, doc):
        from .export import BLOC_APROBARE

        sheet = load_workbook(BytesIO(export_xlsx(doc))).active
        coloana = BLOC_APROBARE[doc.tip][0]
        return sheet, [sheet[f"{coloana}{r}"].value for r in range(1, SUS + 1)]

    def test_every_document_type_has_the_approval_block(self):
        from .export import BLOC_APROBARE

        for tip in Document.Tip.values:
            with self.subTest(tip=tip):
                sheet, bloc = self.bloc(self.document(tip))
                # exact ca în modelul primit: 4 rânduri, gradul deasupra-stânga numelui
                self.assertEqual(
                    bloc,
                    [
                        "               APROB",
                        "COMANDANTUL UM 00000",
                        "Colonel",
                        "                 Mihai ENESCU",
                    ],
                )
                coloana = BLOC_APROBARE[tip][0]
                self.assertFalse(sheet[f"{coloana}4"].font.b)
                self.assertEqual(sheet[f"{coloana}3"].alignment.horizontal, "left")
                self.assertIn("$A$1:", sheet.print_area)
                # vechiul „APROB” cu numele de exemplu din machete nu mai apare
                valori = [c.value for row in sheet.iter_rows() for c in row if isinstance(c.value, str)]
                self.assertEqual(sum(v.strip() == "APROB" for v in valori), 1)

    def test_subunit_uses_parent_commander_and_default_function(self):
        self.assertEqual(self.sub.aprobare(), ("COMANDANTUL UM 00000", "Colonel", "Mihai ENESCU"))
        fara = UnitateMilitara.objects.create(denumire="UM Fără", indicativ="02000")
        self.assertEqual(fara.aprobare(), ("COMANDANTUL UM 02000", "", ""))
        self.assertEqual(
            UnitateMilitara(denumire="X", indicativ="UM00000").functie_comandant_implicita(),
            "COMANDANTUL UM 00000",
        )
        sheet, bloc = self.bloc(self.document("BC", unitate=self.sub))
        self.assertEqual(bloc[3].strip(), "Mihai ENESCU")
        # subunitatea fără indicativ: în celula UNITATEA apare indicativul unității
        self.assertEqual(sheet[jos("A3")].value, "UNITATEA    00000")

    def test_registered_document_keeps_the_commander_of_its_time(self):
        doc = self.document("BPTR")
        self.assertEqual(doc.antet["aprobator_nume"], "Mihai ENESCU")
        UnitateMilitara.objects.filter(pk=self.unitate.pk).update(
            comandant_grad="General de brigadă", comandant_nume="Ion POPESCU"
        )
        doc.refresh_from_db()
        _, bloc = self.bloc(doc)
        self.assertEqual([bloc[2], bloc[3].strip()], ["Colonel", "Mihai ENESCU"])
        # un document înregistrat înainte de completarea comandantului îl ia pe cel actual
        vechi = self.document("NRCD", unitate=UnitateMilitara.objects.create(denumire="UM Nouă"))
        UnitateMilitara.objects.filter(pk=vechi.unitate_ref_id).update(comandant_nume="Dan IONESCU")
        vechi.refresh_from_db()
        self.assertEqual(self.bloc(vechi)[1][3].strip(), "Dan IONESCU")

    def test_supervisor_sets_the_commander_on_the_lists_page(self):
        url = reverse("contabilitate:lists")
        operator = get_user_model().objects.create_user("op_aprob", password=PAROLA)
        AccesContabilitate.objects.create(user=operator, unitate=self.unitate, rol="OPERATOR")
        self.client.force_login(operator)
        date = {"unitate": self.unitate.id, "actiune": "comandant_salveaza", "comandant_nume": "X"}
        self.assertEqual(self.client.post(url, date).status_code, 403)

        supervizor = get_user_model().objects.create_user("sup_aprob", password=PAROLA)
        AccesContabilitate.objects.create(user=supervizor, unitate=self.unitate, rol="SUPERVIZOR")
        self.client.force_login(supervizor)
        self.assertContains(self.client.get(url), "Cine aprobă documentele")
        self.client.post(
            url,
            {
                **date,
                "comandant_functie": "",
                "comandant_grad": " General   de brigadă ",
                "comandant_nume": "Ion POPESCU",
            },
        )
        self.unitate.refresh_from_db()
        self.assertEqual(self.unitate.comandant_grad, "General de brigadă")
        self.assertEqual(self.unitate.aprobare()[0], "COMANDANTUL UM 00000")

        from apps.jurnal.models import Activitate

        self.assertIn(
            ["Numele celui care aprobă", "Mihai ENESCU", "Ion POPESCU"],
            Activitate.objects.get(obiect="Cine aprobă documentele").modificari,
        )

    def test_draft_page_has_the_registration_dialog(self):
        doc = Document.objects.create(
            tip="BC",
            unitate="UM Aprob",
            unitate_ref=self.unitate,
            pozitii=[{"denumire": "M"}],
            creat_de=self.admin,
        )
        self.client.force_login(self.admin)
        pagina = self.client.get(reverse("contabilitate:detail", args=[doc.pk]))
        self.assertContains(pagina, 'data-confirma-sablon="confirmare-inregistrare"')
        self.assertContains(pagina, f"Nr. {Registru.objects.get(pk=1).ultimul_numar + 1}")
        self.assertNotContains(pagina, "<dt>Aprobă</dt>")
        self.assertNotContains(pagina, "data-blocheaza")
        self.assertNotContains(pagina, 'onclick="return confirm(')


class NumarGestiuneTests(TestCase):
    """Numărul gestiunii din lista unității (1. Sanitar, 2. Echipament ...)."""

    @classmethod
    def setUpTestData(cls):
        Registru.objects.get_or_create(pk=1, defaults={"ultimul_numar": 0})
        cls.unitate = UnitateMilitara.objects.create(denumire="UM Numere", indicativ="UM00000")
        cls.supervizor = get_user_model().objects.create_user("sup_numere", password=PAROLA)
        AccesContabilitate.objects.create(user=cls.supervizor, unitate=cls.unitate, rol="SUPERVIZOR")

    def test_default_list_has_the_numbers_from_logic_txt(self):
        def eticheta(categorie, denumire):
            return Gestiune.objects.get(unitate=self.unitate, categorie=categorie, denumire=denumire).eticheta

        self.assertEqual(eticheta("GESTIUNE", "Sanitar"), "1. Sanitar")
        self.assertEqual(eticheta("GESTIUNE", "L.A.R.A"), "14. L.A.R.A")
        self.assertEqual(eticheta("DEPOZIT", "Depozit UZ"), "1. Depozit UZ")
        self.assertEqual(eticheta("LOC_FOLOSINTA", "Intermedia-SYS"), "27. Intermedia-SYS")

    def test_supervisor_adds_and_renumbers(self):
        url = f"{reverse('contabilitate:lists')}?fila=gestiuni&unitate={self.unitate.id}"
        self.client.force_login(self.supervizor)
        self.client.post(url, {"actiune": "gestiune_adauga", "categorie": "GESTIUNE", "denumire": "Nouă"})
        noua = Gestiune.objects.get(unitate=self.unitate, denumire="Nouă")
        self.assertEqual(noua.numar, 15)  # după ultima din categorie
        self.client.post(
            url, {"actiune": "gestiune_redenumeste", "gestiune": noua.id, "numar": "20", "denumire": "Nouă"}
        )
        noua.refresh_from_db()
        self.assertEqual(noua.eticheta, "20. Nouă")
        self.assertContains(self.client.get(url), 'value="20"')

    def test_documents_list_filters_by_gestiune(self):
        sanitar = Gestiune.objects.get(unitate=self.unitate, denumire="Sanitar")
        for nume, gestiune in (("Doc sanitar", sanitar.eticheta), ("Doc fără", "")):
            Document.objects.create(
                tip="BC",
                nume_document=nume,
                unitate="UM Numere",
                unitate_ref=self.unitate,
                gestiune=gestiune,
                creat_de=self.supervizor,
            )
        self.client.force_login(self.supervizor)
        url = reverse("contabilitate:list")
        self.assertContains(self.client.get(url), '<option value="1. Sanitar"')
        filtrat = self.client.get(url, {"gestiune": "1. Sanitar"})
        self.assertContains(filtrat, "Doc sanitar")
        self.assertNotContains(filtrat, "Doc fără")

    def test_filter_lists_gestiuni_in_number_order(self):
        from .views import gestiuni_din_documente

        for g in ("10. Geniu", "2. Echipament", "1. Sanitar", "Altă"):
            Document.objects.create(
                tip="BC", unitate="UM Numere", unitate_ref=self.unitate, gestiune=g, creat_de=self.supervizor
            )
        self.assertEqual(
            gestiuni_din_documente(Document.objects.all()),
            ["1. Sanitar", "2. Echipament", "10. Geniu", "Altă"],
        )
