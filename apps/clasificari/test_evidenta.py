"""Tabelul de evidență (/unitati/<id>/) și pagina de detalii a persoanei."""

import re
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from apps.nucleu.models import UnitateMilitara
from apps.nucleu.testutils import parola_test

from .models import AccesUnitate, Clasificare, PersoanaUnitate

PAROLA = parola_test()

# Coloanele machetei (table.xlsx), în ordine; grupurile au subcoloane. În grupul „Licență”,
# „Nr. înregistrare P.V. al probei teoretice” stă după „Valabilitate probă teoretică” (ca în
# situațiile SLPCI); în table.xlsx era ultima.
COLOANE_MACHETA = [
    "Nr. Crt.",
    "Număr certificat",
    "Grad nume, prenumele tatălui, prenumele",
    "Promoția",
    "Specialitatea militară",
    "Funcția pe care este încadrat",
    "Vechimea în activitatea aeronautică",
    "Valabilitatea certificatului de atestare a calificărilor și specializărilor",
    "Specialitatea deținută",
    "Clasa",
    "Nr. zile activități aeronautice desfășurate",
    "Rezultate la ultima verificare",
    "Propunerea comisiei",
    "Observații",
    "Licență",
]
SUBCOLOANE_MACHETA = [
    "deținută și data de aplicare a acesteia",
    "pentru care este propus",
    "Data susținere probă teoretică",
    "Valabilitate probă teoretică",
    "Nr. înregistrare P.V. al probei teoretice",
    "Data susținere probă practică",
    "Valabilitate probă practică",
    "Nr. înregistrare al P.V. al probei practice",
]


def antete(html: str) -> list[list[str]]:
    thead = re.search(r"<thead>(.*?)</thead>", html, re.S).group(1)
    randuri = re.findall(r"<tr>(.*?)</tr>", thead, re.S)
    return [
        [re.sub(r"\s+", " ", t).strip() for t in re.findall(r"<th[^>]*>(.*?)</th>", r, re.S)] for r in randuri
    ]


class TabelEvidentaTests(TestCase):
    def setUp(self):
        self.parinte = UnitateMilitara.objects.create(denumire="UM Părinte")
        self.sub = UnitateMilitara.objects.create(denumire="Compania 1", parinte=self.parinte)
        self.alta = UnitateMilitara.objects.create(denumire="Altă unitate")
        self.operator = User.objects.create_user("operator", "op@ex.test", PAROLA)
        AccesUnitate.objects.create(user=self.operator, unitate=self.parinte, rol=AccesUnitate.Rol.OPERATOR)
        self.client.login(username="operator", password=PAROLA)

        self.cont = User.objects.create_user("ionescu", "ionescu@ex.test", PAROLA)
        self.p1 = PersoanaUnitate.objects.create(
            unitate=self.parinte,
            grad="Maior",
            nume_complet="Popescu Ion",
            nr_pv_proba_practica="PV-123",
            nr_pv_proba_teoretica="PV-456",
        )
        self.p2 = PersoanaUnitate.objects.create(
            unitate=self.sub,
            grad="Capitan",
            nume_complet="Ionescu Dan",
            utilizator=self.cont,
            identificator="MRC-77",
            date_suplimentare={"Telefon": "0700"},
        )
        Clasificare.objects.create(
            persoana=self.p1, numar_certificat="C-1", data_expirare=timezone.localdate() + timedelta(days=200)
        )
        Clasificare.objects.create(
            persoana=self.p1, numar_certificat="C-2", data_expirare=timezone.localdate() + timedelta(days=20)
        )

    def test_coloanele_sunt_cele_din_macheta(self):
        r = self.client.get(f"/unitati/{self.parinte.id}/")
        self.assertEqual(r.status_code, 200)
        rand1, rand2 = antete(r.content.decode())
        self.assertEqual(rand1, COLOANE_MACHETA)
        self.assertEqual(rand2, SUBCOLOANE_MACHETA)

    def test_macheta_xlsx_corespunde_testului(self):
        """Dacă macheta oficială table.xlsx e disponibilă (calea în TASKPILOT_TABLE_XLSX), antetele
        ei sunt cele de mai sus."""
        import os
        from pathlib import Path

        from openpyxl import load_workbook

        cale = Path(os.environ.get("TASKPILOT_TABLE_XLSX", "table.xlsx"))
        if not cale.is_file():
            self.skipTest("table.xlsx nu este disponibil (setați TASKPILOT_TABLE_XLSX)")
        ws = load_workbook(cale).active
        sus = [ws.cell(1, c).value for c in range(1, ws.max_column + 1) if ws.cell(1, c).value]
        jos = [ws.cell(2, c).value for c in range(1, ws.max_column + 1) if ws.cell(2, c).value]
        self.assertEqual(sus, COLOANE_MACHETA)
        # „aplciare” este o greșeală de tipar în macheta Excel; în aplicație apare corect.
        jos = [x.replace("aplciare", "aplicare") for x in jos]
        # în aplicație, P.V.-ul probei teoretice a fost mutat după valabilitatea ei
        jos.insert(4, jos.pop())
        self.assertEqual(jos, SUBCOLOANE_MACHETA)

    def test_o_persoana_pe_rand_cu_certificatele_grupate(self):
        html = self.client.get(f"/unitati/{self.parinte.id}/").content.decode()
        self.assertEqual(html.count('class="rand-clic"'), 2)
        self.assertIn("C-1", html)
        self.assertIn("C-2", html)
        self.assertIn("PV-123", html)
        self.assertIn("PV-456", html)

    def test_titluri_de_subunitate_si_numerotare_continua(self):
        html = self.client.get(f"/unitati/{self.parinte.id}/").content.decode()
        titluri = re.findall(r'<span class="grup-titlu">(.*?)</span>', html)
        self.assertEqual(titluri, ["UM Părinte", "Compania 1"])
        numere = re.findall(r'<tr class="rand-clic"[^>]*>\s*<td>(\d+)</td>', html)
        self.assertEqual(numere, ["1", "2"])

    def test_fara_titluri_cand_lista_are_o_singura_unitate(self):
        html = self.client.get(f"/unitati/{self.sub.id}/").content.decode()
        self.assertNotIn("grup-titlu", html)

    def test_coloanele_scoase_nu_mai_apar_in_tabel(self):
        html = self.client.get(f"/unitati/{self.parinte.id}/").content.decode()
        tabel = re.search(r'<table class="table evidenta-table">(.*?)</table>', html, re.S).group(1)
        for text in ("MRC-77", "Telefon", "ionescu</", "Cont TaskPilot", "Email notificări"):
            self.assertNotIn(text, tabel)

    def test_randul_duce_la_detalii(self):
        html = self.client.get(f"/unitati/{self.parinte.id}/").content.decode()
        self.assertIn(f'data-href="/personal/{self.p2.id}/"', html)
        self.assertIn(f'href="/personal/{self.p2.id}/"', html)


class DetaliiPersoanaTests(TestCase):
    def setUp(self):
        self.unitate = UnitateMilitara.objects.create(denumire="UM")
        self.alta = UnitateMilitara.objects.create(denumire="Altă unitate")
        self.operator = User.objects.create_user("operator", "op@ex.test", PAROLA)
        AccesUnitate.objects.create(user=self.operator, unitate=self.unitate, rol=AccesUnitate.Rol.OPERATOR)
        self.vizitator = User.objects.create_user("vizitator", "viz@ex.test", PAROLA)
        AccesUnitate.objects.create(
            user=self.vizitator, unitate=self.unitate, rol=AccesUnitate.Rol.VIZUALIZARE
        )
        self.strain = User.objects.create_user("strain", "strain@ex.test", PAROLA)
        AccesUnitate.objects.create(user=self.strain, unitate=self.alta, rol=AccesUnitate.Rol.OPERATOR)

        self.cont = User.objects.create_user("ionescu", "ionescu@ex.test", PAROLA)
        self.p = PersoanaUnitate.objects.create(
            unitate=self.unitate,
            grad="Capitan",
            nume_complet="Ionescu Dan",
            utilizator=self.cont,
            identificator="MRC-77",
            date_suplimentare={"Telefon": "0700"},
            nr_pv_proba_practica="PV-123",
            zile_notificare_expirare=45,
        )
        self.c = Clasificare.objects.create(
            persoana=self.p, numar_certificat="C-9", data_expirare=timezone.localdate() + timedelta(days=100)
        )

    def test_detaliile_contin_tot_ce_a_iesit_din_tabel(self):
        self.client.login(username="operator", password=PAROLA)
        r = self.client.get(f"/personal/{self.p.id}/")
        self.assertEqual(r.status_code, 200)
        for text in (
            "Ionescu Dan",
            "ionescu",
            "ionescu@ex.test",
            "din contul TaskPilot",
            "45 zile",
            "Telefon",
            "0700",
            "PV-123",
            "C-9",
            "Editează persoana",
            "/licenta/sterge/",
        ):
            self.assertContains(r, text)
        self.assertNotContains(r, "MRC-77")  # identificatorul nu mai e folosit
        self.assertNotContains(r, "Gradul de specialist")

    def test_doar_vizualizare_nu_vede_butoanele_de_modificare(self):
        self.client.login(username="vizitator", password=PAROLA)
        r = self.client.get(f"/personal/{self.p.id}/")
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "Editează persoana")
        self.assertNotContains(r, "Șterge persoana")

    def test_alta_unitate_nu_are_acces(self):
        self.client.login(username="strain", password=PAROLA)
        self.assertEqual(self.client.get(f"/personal/{self.p.id}/").status_code, 404)

    def test_dupa_editare_revine_la_detalii(self):
        self.client.login(username="operator", password=PAROLA)
        r = self.client.post(
            f"/clasificari/{self.c.id}/editeaza/",
            {
                "numar_certificat": "C-9",
                "clasa_detinuta_0": "II",
                "data_clasa_detinuta": "2025-01-01",
                "data_expirare": (timezone.localdate() + timedelta(days=50)).isoformat(),
            },
        )
        self.assertRedirects(r, f"/personal/{self.p.id}/", fetch_redirect_response=False)

    def test_campurile_noi_se_salveaza_din_formular(self):
        self.client.login(username="operator", password=PAROLA)
        # datele persoanei și licența se editează separat
        r = self.client.post(
            f"/personal/{self.p.id}/editeaza/",
            {
                "unitate": self.unitate.id,
                "nume_complet": "Ionescu Dan",
                "grad_0": "Capitan",
                "nr_pv_proba_practica": "ignorat",
                "zile_notificare_expirare": 30,
                "activ": "on",
            },
        )
        self.assertRedirects(r, f"/personal/{self.p.id}/", fetch_redirect_response=False)
        self.p.refresh_from_db()
        self.assertEqual(self.p.nr_pv_proba_practica, "PV-123")  # neatins de formularul persoanei

        r = self.client.post(
            f"/personal/{self.p.id}/licenta/",
            {"nr_pv_proba_practica": "PV-1/2026", "nr_pv_proba_teoretica": "PV-2/2026"},
        )
        self.assertRedirects(r, f"/personal/{self.p.id}/", fetch_redirect_response=False)
        self.p.refresh_from_db()
        self.assertEqual(
            (self.p.nr_pv_proba_practica, self.p.nr_pv_proba_teoretica), ("PV-1/2026", "PV-2/2026")
        )
        self.assertEqual(self.p.grad, "Capitan")
