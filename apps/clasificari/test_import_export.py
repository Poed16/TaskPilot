"""Export/import Excel, sincronizări și formulare pentru evidență (logic.txt)."""

import importlib
import io
from datetime import date, datetime
from pathlib import Path

from django.apps import apps as registry
from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase
from openpyxl import load_workbook

from apps.nucleu.models import UnitateMilitara
from apps.nucleu.testutils import parola_test

from .evidenta import NU_INDEPLINESTE
from .models import AccesUnitate, Clasificare, PersoanaUnitate

PAROLA = parola_test()


def citeste(raspuns):
    ws = load_workbook(io.BytesIO(raspuns.content)).active
    return ws, [[c for c in r] for r in ws.iter_rows(min_row=3, values_only=True)]


class Baza(TestCase):
    def setUp(self):
        self.unitate = UnitateMilitara.objects.create(denumire="UM Test")
        self.sub = UnitateMilitara.objects.create(denumire="Compania 1", parinte=self.unitate)
        self.operator = User.objects.create_user("operator", "op@ex.test", PAROLA)
        AccesUnitate.objects.create(user=self.operator, unitate=self.unitate, rol=AccesUnitate.Rol.OPERATOR)
        self.vizitator = User.objects.create_user("vizitator", "viz@ex.test", PAROLA)
        AccesUnitate.objects.create(
            user=self.vizitator, unitate=self.unitate, rol=AccesUnitate.Rol.VIZUALIZARE
        )

        self.p_atestat = PersoanaUnitate.objects.create(
            unitate=self.unitate,
            grad="P.c.c.",
            nume_complet="POPESCU Ion",
            vechime_activitate_aeronautica="1 an PV C3-1 din 05.07.2025",
        )
        self.c_atestat = Clasificare.objects.create(
            persoana=self.p_atestat,
            numar_certificat="100",
            data_expirare=date(2027, 7, 5),
            clasa_detinuta_data="ATESTAT din 05.07.2025",
            clasa_propusa="Obținere III",
        )
        self.p_iii = PersoanaUnitate.objects.create(
            unitate=self.sub,
            grad="M.m.",
            nume_complet="IONESCU Dan",
            vechime_activitate_aeronautica="1 an PV C3-2 din 01.01.2025",
        )
        self.c_iii = Clasificare.objects.create(
            persoana=self.p_iii,
            numar_certificat="200",
            data_expirare=date(2027, 1, 1),
            clasa_detinuta_data="III din 01.01.2025",
        )
        self.p_i = PersoanaUnitate.objects.create(
            unitate=self.unitate,
            grad="Col.",
            nume_complet="VASILE Ana",
            vechime_activitate_aeronautica="14 ani PV A3-9773 din 29.11.2012",
        )
        Clasificare.objects.create(
            persoana=self.p_i,
            numar_certificat="300",
            data_expirare=date(2026, 12, 31),
            clasa_detinuta_data="I din 01.01.2019",
            clasa_propusa="Menținere I",
        )

    def login(self, user="operator"):
        self.client.login(username=user, password=PAROLA)


class ExportTests(Baza):
    def test_export_complet_valori_actuale_in_macheta(self):
        self.login("vizitator")  # exportul e permis oricui vede unitatea
        r = self.client.get(f"/unitati/{self.unitate.id}/export/complet/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r["Content-Disposition"])
        ws, randuri = citeste(r)
        self.assertEqual(ws["B1"].value, "Număr certificat")
        self.assertEqual(ws["J2"].value, "deținută și data de aplicare a acesteia")
        # P.V.-ul probei teoretice stă după valabilitatea ei; cel al probei practice, la final
        self.assertEqual(ws["R2"].value, "Nr. înregistrare P.V. al probei teoretice")
        self.assertEqual(ws["U2"].value, "Nr. înregistrare al P.V. al probei practice")
        self.assertEqual(len(randuri), 3)
        rand = next(r for r in randuri if r[1] == "100")
        self.assertEqual(rand[2], "P.c.c. POPESCU Ion")
        self.assertEqual(rand[6], "1 an PV C3-1 din 05.07.2025")
        self.assertEqual(rand[7].date() if isinstance(rand[7], datetime) else rand[7], date(2027, 7, 5))
        self.assertEqual(rand[9], "ATESTAT din 05.07.2025")
        self.assertEqual(rand[10], "Obținere III")
        self.assertEqual(rand[11], 30)  # nr. zile implicit
        self.assertEqual(len(rand), 21)

    def test_export_anul_viitor_vechime_si_eligibilitate(self):
        self.login()
        _, randuri = citeste(self.client.get(f"/unitati/{self.unitate.id}/export/anul-viitor/"))
        dupa_cert = {r[1]: r for r in randuri}
        # ATESTAT + 1 an -> anul viitor 2 ani -> Obținere III
        self.assertEqual(dupa_cert["100"][6], "2 ani PV C3-1 din 05.07.2025")
        self.assertEqual(dupa_cert["100"][10], "Obținere III")
        # III + 1 an -> 2 ani < 3 -> nu îndeplinește
        self.assertEqual(dupa_cert["200"][10], NU_INDEPLINESTE)
        # I -> Menținere I
        self.assertEqual(dupa_cert["300"][6], "15 ani PV A3-9773 din 29.11.2012")
        self.assertEqual(dupa_cert["300"][10], "Menținere I")
        # aplicația nu se schimbă
        self.p_atestat.refresh_from_db()
        self.assertEqual(self.p_atestat.vechime_activitate_aeronautica, "1 an PV C3-1 din 05.07.2025")

    def test_export_anul_viitor_fara_licenta(self):
        self.login()
        ws, randuri = citeste(self.client.get(f"/unitati/{self.unitate.id}/export/anul-viitor/"))
        self.assertEqual(ws.max_column, 15)  # A-O, până la „Observații”
        self.assertEqual(ws["O1"].value, "Observații")
        self.assertIsNone(ws["P1"].value)
        self.assertFalse([z for z in ws.merged_cells.ranges if z.max_col > 15])
        self.assertTrue(all(len(r) == 15 for r in randuri))

    def test_exportul_pentru_anul_viitor_se_poate_importa(self):
        self.login()
        self.p_atestat.valabilitate_proba_practica = date(2027, 2, 2)
        self.p_atestat.save()
        fisier = SimpleUploadedFile(
            "anul-viitor.xlsx", self.client.get(f"/unitati/{self.unitate.id}/export/anul-viitor/").content
        )
        r = self.client.post(f"/unitati/{self.unitate.id}/import/", {"fisier": fisier})
        self.assertEqual(r.status_code, 302)
        self.p_atestat.refresh_from_db()
        self.assertEqual(self.p_atestat.vechime_activitate_aeronautica, "2 ani PV C3-1 din 05.07.2025")
        self.assertEqual(self.p_atestat.valabilitate_proba_practica, date(2027, 2, 2))  # licența rămâne

    def test_exportul_respecta_cautarea_din_pagina(self):
        self.login()
        _, randuri = citeste(self.client.get(f"/unitati/{self.unitate.id}/export/complet/?q=IONESCU"))
        self.assertEqual([r[1] for r in randuri], ["200"])


class ImportTests(Baza):
    def _fisier(self, ws_modificare):
        r = self.client.get(f"/unitati/{self.unitate.id}/export/complet/")
        wb = load_workbook(io.BytesIO(r.content))
        ws_modificare(wb.active)
        out = io.BytesIO()
        wb.save(out)
        return SimpleUploadedFile("evidenta.xlsx", out.getvalue())

    def _importa(self, fisier):
        return self.client.post(f"/unitati/{self.unitate.id}/import/", {"fisier": fisier})

    def test_dus_intors_actualizeaza_si_adauga(self):
        self.login()

        def modifica(ws):
            for row in ws.iter_rows(min_row=3):
                if row[1].value == "200":
                    row[5].value = "Funcție nouă"  # F
                    row[3].value = "-"  # D: „-” nu șterge
            ws.append(
                [
                    4,
                    "400",
                    "Plt.maj. NOU Petre",
                    "2015",
                    "019",
                    "Tehnician",
                    "3 ani PV X-9 din 01.02.2023",
                    "01.03.2028",
                    "Spec",
                    "II din 01.01.2025",
                    "Obtine I",
                    None,
                    "FB",
                    "ADMIS",
                    None,
                    None,
                    None,
                    "PV-8",  # R: P.V. probă teoretică
                    None,
                    None,
                    "PV-7",  # U: P.V. probă practică
                ]
            )

        r = self._importa(self._fisier(modifica))
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context.get("rezultat"))

        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.functie, "Funcție nouă")
        nou = PersoanaUnitate.objects.get(nume_complet="NOU Petre")
        self.assertEqual((nou.grad, nou.unitate_id), ("Plt.maj.", self.unitate.id))
        self.assertEqual(nou.vechime_activitate_aeronautica, "3 ani PV X-9 din 01.02.2023")
        self.assertEqual((nou.nr_pv_proba_practica, nou.nr_pv_proba_teoretica), ("PV-7", "PV-8"))
        c = nou.clasificari.get()
        self.assertEqual(c.data_expirare, date(2028, 3, 1))  # din fișier: rămâne
        self.assertEqual(c.clasa_detinuta_data, "II din 01.01.2025")
        self.assertEqual(c.clasa_propusa, "Obținere I")  # normalizat
        self.assertEqual(c.nr_zile_activitati_aeronautice, 30)  # gol -> 30
        self.assertIsNone(nou.valabilitate_proba_teoretica)  # fără dată de susținere: nimic calculat
        self.assertEqual(PersoanaUnitate.objects.count(), 4)  # nimic duplicat

    def test_structura_gresita_nu_salveaza_nimic(self):
        self.login()

        def strica(ws):
            ws["C1"].value = "Altceva"

        r = self._importa(self._fisier(strica))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "nu are structura machetei")

    def test_data_invalida_opreste_tot_importul(self):
        self.login()

        def modifica(ws):
            for row in ws.iter_rows(min_row=3):
                if row[1].value == "200":
                    row[5].value = "Nu trebuie salvat"
                if row[1].value == "300":
                    row[18].value = "31.02.2026"  # S: dată imposibilă

        r = self._importa(self._fisier(modifica))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "coloana S")
        self.p_iii.refresh_from_db()
        self.assertNotEqual(self.p_iii.functie, "Nu trebuie salvat")

    def test_clasa_fara_data_e_importata_cu_avertisment(self):
        self.login()

        def modifica(ws):
            for row in ws.iter_rows(min_row=3):
                if row[1].value == "300":
                    row[9].value = "Specialist"

        r = self._importa(self._fisier(modifica))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Clasificare.objects.get(numar_certificat="300").clasa_detinuta_data, "Specialist")

    def test_certificat_fara_numar_este_actualizat(self):
        Clasificare.objects.filter(id=self.c_iii.id).update(numar_certificat="")
        self.login()

        def modifica(ws):
            for row in ws.iter_rows(min_row=3):
                if row[2].value == "M.m. IONESCU Dan":
                    row[14].value = "Observație nouă"

        r = self._importa(self._fisier(modifica))
        self.assertEqual(r.status_code, 302)
        self.c_iii.refresh_from_db()
        self.assertEqual(self.c_iii.observatii, "Observație nouă")
        self.assertEqual(self.p_iii.clasificari.count(), 1)  # nu s-a creat altul

    def test_export_vechi_cu_pv_teoretic_la_final_se_importa_corect(self):
        """Fișierele exportate înainte de mutarea coloanei: licența se citește după antete."""
        self.login()

        def ordine_veche(ws):
            vechi = [
                "Data susținere probă teoretică",
                "Valabilitate probă teoretică",
                "Data susținere probă practică",
                "Valabilitate probă practică",
                "Nr. înregistrare al P.V. al probei practice",
                "Nr. înregistrare P.V. al probei teoretice",
            ]
            for col, text in zip("PQRSTU", vechi, strict=True):
                ws[f"{col}2"].value = text
            for row in ws.iter_rows(min_row=3):
                if row[1].value == "200":
                    row[17].value = "20.05.2026"  # R (vechi): data probei practice
                    row[18].value = "20.05.2028"  # S (vechi): valabilitatea ei
                    row[19].value = "PV-PRACTIC"  # T (vechi)
                    row[20].value = "PV-TEORETIC"  # U (vechi)

        r = self._importa(self._fisier(ordine_veche))
        self.assertEqual(r.status_code, 302)
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.data_sustinere_proba_practica, date(2026, 5, 20))
        self.assertEqual(self.p_iii.valabilitate_proba_practica, date(2028, 5, 20))
        self.assertEqual(self.p_iii.nr_pv_proba_practica, "PV-PRACTIC")
        self.assertEqual(self.p_iii.nr_pv_proba_teoretica, "PV-TEORETIC")

    def test_exportul_modificat_se_reimporta_corect(self):
        """Export complet -> modificări în Excel -> import: fiecare modificare ajunge la locul ei,
        iar valorile calculate se recalculează din datele lor."""
        self.login()
        self.p_iii.data_sustinere_proba_teoretica = date(2025, 5, 5)
        self.p_iii.save()

        def modifica(ws):
            antet = {ws.cell(2, c).value or ws.cell(1, c).value: c for c in range(1, 22)}
            for row in ws.iter_rows(min_row=3):
                if row[1].value == "200":
                    row[2].value = "Plt. IONESCU Dan"  # gradul schimbat (avansare)
                    row[5].value = "Funcție nouă"
                    # clasa nouă, valabilitatea lăsată cea exportată -> se recalculează din clasă
                    row[9].value = "II din 15.03.2026"
                    # doar data schimbată: valabilitatea (rămasă cea exportată) se recalculează
                    row[antet["Data susținere probă teoretică"] - 1].value = "10.10.2026"
                    row[antet["Nr. înregistrare P.V. al probei teoretice"] - 1].value = "PV-T"
                    # probă nouă, fără valabilitate: + 2 ani
                    row[antet["Data susținere probă practică"] - 1].value = "11.10.2026"
                    row[antet["Nr. înregistrare al P.V. al probei practice"] - 1].value = "PV-P"
                if row[1].value == "100":
                    row[14].value = "Observație"
                    row[7].value = "20.12.2030"  # valabilitatea certificatului scrisă de mână: rămâne
                    # valabilitate scrisă de mână: rămâne
                    row[antet["Data susținere probă practică"] - 1].value = "01.06.2026"
                    row[antet["Valabilitate probă practică"] - 1].value = "15.06.2027"

        r = self._importa(self._fisier(modifica))
        self.assertEqual(r.status_code, 302)
        self.p_iii.refresh_from_db()
        self.c_iii.refresh_from_db()
        self.assertEqual((self.p_iii.grad, self.p_iii.nume_complet), ("Plt.", "IONESCU Dan"))
        self.assertEqual(self.p_iii.functie, "Funcție nouă")
        self.assertEqual(self.c_iii.clasa_detinuta_data, "II din 15.03.2026")
        self.assertEqual(self.c_iii.data_expirare, date(2030, 3, 15))
        self.assertEqual(self.p_iii.data_sustinere_proba_teoretica, date(2026, 10, 10))
        self.assertEqual(self.p_iii.valabilitate_proba_teoretica, date(2030, 10, 10))
        self.assertEqual(self.p_iii.nr_pv_proba_teoretica, "PV-T")
        self.assertEqual(self.p_iii.data_sustinere_proba_practica, date(2026, 10, 11))
        self.assertEqual(self.p_iii.valabilitate_proba_practica, date(2028, 10, 11))
        self.assertEqual(self.p_iii.nr_pv_proba_practica, "PV-P")
        self.assertEqual(Clasificare.objects.get(numar_certificat="100").observatii, "Observație")
        self.assertEqual(Clasificare.objects.get(numar_certificat="100").data_expirare, date(2030, 12, 20))
        self.p_atestat.refresh_from_db()
        self.assertEqual(self.p_atestat.data_sustinere_proba_practica, date(2026, 6, 1))
        self.assertEqual(self.p_atestat.valabilitate_proba_practica, date(2027, 6, 15))
        self.assertEqual(PersoanaUnitate.objects.count(), 3)  # nicio persoană dublată

        # al doilea export al acelorași date, importat neschimbat: nimic nu se schimbă
        inainte = list(PersoanaUnitate.objects.order_by("id").values())
        certificate = list(
            Clasificare.objects.order_by("id").values("id", "data_expirare", "clasa_detinuta_data")
        )
        r = self._importa(self._fisier(lambda ws: None))
        self.assertEqual(r.status_code, 302)
        dupa = list(PersoanaUnitate.objects.order_by("id").values())
        for a, b in zip(inainte, dupa, strict=True):
            a.pop("updated_at"), b.pop("updated_at")
        self.assertEqual(inainte, dupa)
        self.assertEqual(
            certificate,
            list(Clasificare.objects.order_by("id").values("id", "data_expirare", "clasa_detinuta_data")),
        )

    def test_doar_vizualizare_nu_poate_importa(self):
        self.login("vizitator")
        self.assertEqual(self.client.get(f"/unitati/{self.unitate.id}/import/").status_code, 403)


class SincronizareTests(Baza):
    def test_proba_teoretica_este_data_sustinerii_plus_4_ani(self):
        self.p_iii.data_sustinere_proba_teoretica = date(2026, 1, 23)
        self.p_iii.save()
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.valabilitate_proba_teoretica, date(2030, 1, 23))
        # valabilitatea certificatului nu o mai schimbă
        self.c_iii.data_expirare = date(2029, 5, 5)
        self.c_iii.save()
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.valabilitate_proba_teoretica, date(2030, 1, 23))

    def test_29_februarie(self):
        self.p_iii.data_sustinere_proba_teoretica = date(2024, 2, 29)
        self.p_iii.save()
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.valabilitate_proba_teoretica, date(2028, 2, 29))

    def test_fara_data_de_sustinere_ramane_valoarea_existenta(self):
        self.p_iii.valabilitate_proba_teoretica = date(2029, 9, 9)
        self.p_iii.save()
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.valabilitate_proba_teoretica, date(2029, 9, 9))

    def test_atestat_completeaza_data_probei_teoretice(self):
        self.c_atestat.save()
        self.p_atestat.refresh_from_db()
        self.assertEqual(self.p_atestat.data_sustinere_proba_teoretica, date(2025, 7, 5))
        self.assertEqual(self.p_atestat.valabilitate_proba_teoretica, date(2029, 7, 5))

    def test_alta_clasa_nu_atinge_data_probei_teoretice(self):
        self.p_iii.data_sustinere_proba_teoretica = date(2020, 1, 1)
        self.p_iii.save()
        self.c_iii.save()
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.data_sustinere_proba_teoretica, date(2020, 1, 1))


class FormulareTests(Baza):
    def _date_persoana(self, persoana, **extra):
        date_ = {
            "unitate": persoana.unitate_id,
            "grad_0": "__alta__",
            "grad_1": persoana.grad,
            "nume_complet": persoana.nume_complet,
            "zile_notificare_expirare": 30,
            "activ": "on",
        }
        date_.update(extra)
        return date_

    def test_certificat_compune_clasa_si_data(self):
        self.login()
        r = self.client.post(
            f"/clasificari/{self.c_iii.id}/editeaza/",
            {
                "numar_certificat": "200",
                "clasa_detinuta_0": "II",
                "data_clasa_detinuta": "2026-03-01",
                "clasa_propusa_0": "__alta__",
                "clasa_propusa_1": "Menținere II",
                "nr_zile_activitati_aeronautice": 30,
            },
        )
        self.assertEqual(r.status_code, 302)
        self.c_iii.refresh_from_db()
        self.assertEqual(self.c_iii.clasa_detinuta_data, "II din 01.03.2026")
        self.assertEqual(self.c_iii.clasa_propusa, "Menținere II")

    def test_data_clasei_este_obligatorie(self):
        self.login()
        r = self.client.post(
            f"/clasificari/{self.c_iii.id}/editeaza/",
            {
                "numar_certificat": "200",
                "clasa_detinuta_0": "II",
            },
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("data_clasa_detinuta", r.context["form"].errors)

    def test_certificat_nou_are_30_de_zile(self):
        self.login()
        r = self.client.get(f"/personal/{self.p_i.id}/clasificari/adauga/")
        self.assertEqual(r.context["form"]["nr_zile_activitati_aeronautice"].value(), 30)

    def test_vechimea_se_compune_din_bucati(self):
        self.login()
        r = self.client.post(
            f"/personal/{self.p_iii.id}/editeaza/",
            self._date_persoana(
                self.p_iii, vechime_ani="4", vechime_pv="C3-55", vechime_pv_data="2022-10-04"
            ),
        )
        self.assertEqual(r.status_code, 302)
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.vechime_activitate_aeronautica, "4 ani PV C3-55 din 04.10.2022")

    def test_vechimea_in_alta_forma_ramane_text(self):
        self.p_iii.vechime_activitate_aeronautica = "Text vechi"
        self.p_iii.save()
        self.login()
        r = self.client.get(f"/personal/{self.p_iii.id}/editeaza/")
        self.assertEqual(r.context["form"]["vechime_text"].value(), "Text vechi")
        self.client.post(
            f"/personal/{self.p_iii.id}/editeaza/", self._date_persoana(self.p_iii, vechime_text="Text vechi")
        )
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.vechime_activitate_aeronautica, "Text vechi")

    def test_valabilitatile_implicite_se_pot_modifica(self):
        self.login()
        url = f"/personal/{self.p_iii.id}/licenta/"
        # goale: data susținerii + 4 ani (teoretică), + 2 ani (practică)
        self.client.post(
            url,
            {"data_sustinere_proba_teoretica": "2026-01-23", "data_sustinere_proba_practica": "2026-01-23"},
        )
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.valabilitate_proba_teoretica, date(2030, 1, 23))
        self.assertEqual(self.p_iii.valabilitate_proba_practica, date(2028, 1, 23))
        # modificate de mână: rămân
        self.client.post(
            url,
            {
                "data_sustinere_proba_teoretica": "2026-01-23",
                "valabilitate_proba_teoretica": "2029-12-31",
                "data_sustinere_proba_practica": "2026-01-23",
                "valabilitate_proba_practica": "2027-06-30",
            },
        )
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.valabilitate_proba_teoretica, date(2029, 12, 31))
        self.assertEqual(self.p_iii.valabilitate_proba_practica, date(2027, 6, 30))
        # doar data schimbată (valabilitatea trimisă e cea veche): se recalculează
        self.client.post(
            url,
            {
                "data_sustinere_proba_teoretica": "2026-03-01",
                "valabilitate_proba_teoretica": "2029-12-31",
                "data_sustinere_proba_practica": "2026-01-23",
                "valabilitate_proba_practica": "2027-06-30",
            },
        )
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.valabilitate_proba_teoretica, date(2030, 3, 1))
        self.assertEqual(self.p_iii.valabilitate_proba_practica, date(2027, 6, 30))
        # pagina are legăturile pentru completarea automată în browser
        pagina = self.client.get(url).content.decode()
        self.assertIn('data-valabilitate-din="data_sustinere_proba_practica" data-ani="2"', pagina)

    def test_valabilitatea_certificatului_implicita_se_poate_modifica(self):
        self.login()
        url = f"/clasificari/{self.c_iii.id}/editeaza/"
        baza = {"numar_certificat": "200", "clasa_detinuta_0": "III", "nr_zile_activitati_aeronautice": "30"}
        # goală: data clasei + 4 ani
        self.client.post(url, {**baza, "data_clasa_detinuta": "2025-06-01", "data_expirare": ""})
        self.c_iii.refresh_from_db()
        self.assertEqual(self.c_iii.data_expirare, date(2029, 6, 1))
        # modificată de mână: rămâne
        self.client.post(url, {**baza, "data_clasa_detinuta": "2025-06-01", "data_expirare": "2028-12-31"})
        self.c_iii.refresh_from_db()
        self.assertEqual(self.c_iii.data_expirare, date(2028, 12, 31))
        # doar data clasei schimbată (valabilitatea trimisă e cea veche): se recalculează
        self.client.post(url, {**baza, "data_clasa_detinuta": "2026-02-02", "data_expirare": "2028-12-31"})
        self.c_iii.refresh_from_db()
        self.assertEqual(self.c_iii.data_expirare, date(2030, 2, 2))
        pagina = self.client.get(url).content.decode()
        self.assertIn('data-valabilitate-din="data_clasa_detinuta" data-ani="4"', pagina)

    def test_licenta_calculeaza_proba_teoretica(self):
        self.login()
        r = self.client.post(
            f"/personal/{self.p_iii.id}/licenta/",
            {"data_sustinere_proba_teoretica": "2026-09-15", "nr_pv_proba_teoretica": "C3-1360"},
        )
        self.assertEqual(r.status_code, 302, r.context and r.context["form"].errors)
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.valabilitate_proba_teoretica, date(2030, 9, 15))

    def test_valabilitatea_nu_poate_fi_inaintea_sustinerii(self):
        self.login()
        r = self.client.post(
            f"/personal/{self.p_iii.id}/licenta/",
            {"data_sustinere_proba_practica": "2026-05-01", "valabilitate_proba_practica": "2026-04-01"},
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("valabilitate_proba_practica", r.context["form"].errors)

    def test_formularele_sunt_separate(self):
        self.login()
        persoana = self.client.get(f"/personal/{self.p_iii.id}/editeaza/").context["form"]
        certificat = self.client.get(f"/clasificari/{self.c_iii.id}/editeaza/").context["form"]
        licenta = self.client.get(f"/personal/{self.p_iii.id}/licenta/").context["form"]
        for camp in ("valabilitate_proba_teoretica", "nr_pv_proba_practica", "identificator"):
            self.assertNotIn(camp, persoana.fields)
        self.assertNotIn("grad_specialist", certificat.fields)
        self.assertIn("data_expirare", certificat.fields)  # implicită (data clasei + 4 ani), modificabilă
        self.assertIn("valabilitate_proba_teoretica", licenta.fields)  # implicită, dar modificabilă

    def test_doar_vizualizare_nu_editeaza_licenta(self):
        self.login("vizitator")
        self.assertEqual(self.client.get(f"/personal/{self.p_iii.id}/licenta/").status_code, 403)

    def test_adaugare_si_stergere_persoana(self):
        self.login()
        r = self.client.post(
            f"/unitati/{self.unitate.id}/personal/adauga/",
            {
                "unitate": self.unitate.id,
                "grad_0": "Maior",
                "nume_complet": "NOUĂ Persoană",
                "zile_notificare_expirare": 30,
                "activ": "on",
            },
        )
        self.assertEqual(r.status_code, 302)
        p = PersoanaUnitate.objects.get(nume_complet="NOUĂ Persoană")
        self.assertEqual(p.grad, "Maior")
        r = self.client.post(f"/personal/{p.id}/sterge/")
        self.assertEqual(r.status_code, 302)
        self.assertFalse(PersoanaUnitate.objects.filter(id=p.id).exists())

    def test_vizitatorul_nu_poate_adauga_sau_sterge(self):
        self.login("vizitator")
        self.assertEqual(self.client.get(f"/unitati/{self.unitate.id}/personal/adauga/").status_code, 403)
        self.assertEqual(self.client.post(f"/personal/{self.p_i.id}/sterge/").status_code, 403)


class ImparteGradTests(TestCase):
    def test_grade_cunoscute_si_necunoscute(self):
        from .excel_evidenta import _imparte_grad

        grade = ["M.m. IV", "M.m.", "P.c.c."]
        self.assertEqual(_imparte_grad("P.c.c. DINU Gina", grade), ("P.c.c.", "DINU Gina"))
        self.assertEqual(_imparte_grad("M.m. IV CERNEA Toma", grade), ("M.m. IV", "CERNEA Toma"))
        self.assertEqual(_imparte_grad("Plt.maj. NOU Petre", grade), ("Plt.maj.", "NOU Petre"))
        self.assertEqual(
            _imparte_grad("Cap.cls.III(P) MUNTEANU Costel", grade), ("Cap.cls.III(P)", "MUNTEANU Costel")
        )
        self.assertEqual(_imparte_grad("Lt. ing. BARBU Tudor", grade), ("Lt. ing.", "BARBU Tudor"))
        self.assertEqual(_imparte_grad("ion popescu", grade), ("", "ion popescu"))


class MigrareTests(Baza):
    def test_migrarea_0003_pe_date_vechi(self):
        Clasificare.objects.filter(id=self.c_iii.id).update(
            nr_zile_activitati_aeronautice=120, clasa_propusa="Obtine II"
        )
        Clasificare.objects.filter(id=self.c_atestat.id).update(clasa_propusa="Menține I")
        PersoanaUnitate.objects.update(valabilitate_proba_teoretica=None, data_sustinere_proba_teoretica=None)
        # datele de dinainte de regula „data clasei + 4 ani”
        Clasificare.objects.filter(id=self.c_atestat.id).update(data_expirare=date(2027, 7, 5))
        Clasificare.objects.filter(id=self.c_iii.id).update(data_expirare=date(2027, 1, 1))
        persoana_fara_certificat = PersoanaUnitate.objects.create(
            unitate=self.unitate,
            nume_complet="FARA Certificat",
            valabilitate_proba_teoretica=date(2025, 1, 1),
        )

        migrare = importlib.import_module("apps.clasificari.migrations.0003_evidenta_reguli_2026")

        class _Editor:  # migrarea folosește doar editor.connection.alias
            pass

        _Editor.connection = connection
        migrare.aplica(registry, _Editor())

        self.assertEqual(
            set(Clasificare.objects.values_list("nr_zile_activitati_aeronautice", flat=True)), {30}
        )
        self.assertEqual(Clasificare.objects.get(id=self.c_iii.id).clasa_propusa, "Obținere II")
        self.assertEqual(Clasificare.objects.get(id=self.c_atestat.id).clasa_propusa, "Menținere I")
        self.p_atestat.refresh_from_db()
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_atestat.data_sustinere_proba_teoretica, date(2025, 7, 5))
        # probă teoretică = certificat + 4 ani; certificatul rămâne neschimbat
        self.assertEqual(self.p_atestat.valabilitate_proba_teoretica, date(2031, 7, 5))
        self.assertEqual(Clasificare.objects.get(id=self.c_atestat.id).data_expirare, date(2027, 7, 5))
        self.assertIsNone(self.p_iii.data_sustinere_proba_teoretica)  # III, nu ATESTAT
        self.assertEqual(self.p_iii.valabilitate_proba_teoretica, date(2031, 1, 1))
        # fără certificat: valoarea rămâne
        persoana_fara_certificat.refresh_from_db()
        self.assertEqual(persoana_fara_certificat.valabilitate_proba_teoretica, date(2025, 1, 1))


class Migrare0006Tests(Baza):
    def test_valabilitatile_probelor_pornesc_de_la_data_sustinerii(self):
        PersoanaUnitate.objects.filter(id=self.p_atestat.id).update(
            data_sustinere_proba_teoretica=date(2026, 1, 23),
            valabilitate_proba_teoretica=date(2031, 7, 5),  # vechea regulă: certificat + 4 ani
            data_sustinere_proba_practica=date(2026, 1, 23),
            valabilitate_proba_practica=None,
        )
        PersoanaUnitate.objects.filter(id=self.p_iii.id).update(
            data_sustinere_proba_teoretica=None,
            valabilitate_proba_teoretica=date(2031, 1, 1),  # din certificat, fără dată de susținere
            data_sustinere_proba_practica=date(2025, 5, 5),
            valabilitate_proba_practica=date(2026, 6, 6),  # introdusă: rămâne
        )
        fara_certificat = PersoanaUnitate.objects.create(unitate=self.unitate, nume_complet="FARA Certificat")
        PersoanaUnitate.objects.filter(id=fara_certificat.id).update(
            valabilitate_proba_teoretica=date(2028, 8, 8)
        )

        migrare = importlib.import_module("apps.clasificari.migrations.0006_proba_teoretica_din_sustinere")
        migrare.inainte(registry, None)

        self.p_atestat.refresh_from_db()
        self.p_iii.refresh_from_db()
        fara_certificat.refresh_from_db()
        self.assertEqual(self.p_atestat.valabilitate_proba_teoretica, date(2030, 1, 23))
        self.assertEqual(self.p_atestat.valabilitate_proba_practica, date(2028, 1, 23))
        self.assertIsNone(self.p_iii.valabilitate_proba_teoretica)
        self.assertEqual(self.p_iii.valabilitate_proba_practica, date(2026, 6, 6))
        self.assertEqual(fara_certificat.valabilitate_proba_teoretica, date(2028, 8, 8))


class LicentaOptionalaTests(Baza):
    """Licența e opțională, ca certificatul: se adaugă, se modifică și se șterge."""

    def test_fara_licenta_se_poate_adauga(self):
        self.login()
        r = self.client.get(f"/personal/{self.p_iii.id}/")
        self.assertContains(r, "Persoana nu are încă licență")
        self.assertContains(r, "+ Licență")
        continut = r.content.decode()
        self.assertLess(
            continut.index("CERTIFICAT DE ATESTARE"), continut.index("LICENȚĂ")
        )  # certificatul întâi
        self.assertContains(self.client.get(f"/personal/{self.p_iii.id}/licenta/"), "Adaugă licență")

        self.client.post(f"/personal/{self.p_iii.id}/licenta/", {"nr_pv_proba_practica": "PV-9"})
        self.p_iii.refresh_from_db()
        self.assertTrue(self.p_iii.are_licenta)
        r = self.client.get(f"/personal/{self.p_iii.id}/")
        self.assertNotContains(r, "+ Licență")
        self.assertContains(r, f"/personal/{self.p_iii.id}/licenta/sterge/")

    def test_stergerea_goleste_toata_licenta(self):
        self.login()
        PersoanaUnitate.objects.filter(id=self.p_iii.id).update(
            data_sustinere_proba_teoretica=date(2026, 1, 1),
            valabilitate_proba_teoretica=date(2030, 1, 1),
            nr_pv_proba_practica="PV-1",
            valabilitate_proba_practica=date(2027, 1, 1),
        )
        r = self.client.post(f"/personal/{self.p_iii.id}/licenta/sterge/")
        self.assertRedirects(r, f"/personal/{self.p_iii.id}/", fetch_redirect_response=False)
        self.p_iii.refresh_from_db()
        self.assertFalse(self.p_iii.are_licenta)
        self.assertEqual(
            (self.p_iii.nr_pv_proba_practica, self.p_iii.valabilitate_proba_practica), ("", None)
        )
        self.assertIsNone(self.p_iii.valabilitate_proba_teoretica)

    def test_vizitatorul_nu_sterge_licenta(self):
        self.login("vizitator")
        self.assertEqual(self.client.post(f"/personal/{self.p_iii.id}/licenta/sterge/").status_code, 403)


class ImportSituatieLicenteTests(Baza):
    """Situația licențelor (ca foaia „SLPCI” primită), în .xls și .xlsx."""

    FISIER_XLS = Path(__file__).resolve().parent / "test_fisiere" / "situatie_slpci.xls"

    def _importa(self, nume, continut):
        self.login()
        return self.client.post(
            f"/unitati/{self.unitate.id}/import/", {"fisier": SimpleUploadedFile(nume, continut)}
        )

    def test_xls_cu_titlu_deasupra_actualizeaza_licentele(self):
        r = self._importa("situatie.xls", self.FISIER_XLS.read_bytes())
        self.assertEqual(r.status_code, 302)
        # grad și nume ca în evidență (literele mari nu contează)
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.data_sustinere_proba_teoretica, date(2026, 9, 15))
        self.assertEqual(self.p_iii.nr_pv_proba_teoretica, "C3-1360 din 24.09.2026")
        self.assertEqual(self.p_iii.data_sustinere_proba_practica, date(2026, 9, 16))
        self.assertEqual(self.p_iii.valabilitate_proba_practica, date(2028, 9, 16))
        self.assertEqual(self.p_iii.nr_pv_proba_practica, "C3-1426 din 02.10.2026")
        # valabilitatea teoretică = data susținerii + 4 ani (și certificatul nu contează)
        self.assertEqual(self.p_iii.valabilitate_proba_teoretica, date(2030, 9, 15))
        # alt grad în fișier (Lt.col. față de Col.): găsită după certificat, gradul se actualizează
        self.p_i.refresh_from_db()
        self.assertEqual(self.p_i.grad, "Lt.col.")
        self.assertEqual(self.p_i.nr_pv_proba_practica, "C3-1426 din 02.10.2026")
        # persoana nouă, fără certificat: valabilitatea teoretică din fișier
        noua = PersoanaUnitate.objects.get(nume_complet="NOUA MARIA")
        self.assertEqual((noua.grad, noua.unitate_id), ("Sg.", self.unitate.id))
        self.assertEqual(noua.valabilitate_proba_teoretica, date(2030, 1, 22))
        # certificatele nu se modifică, nu apar altele
        self.assertEqual(Clasificare.objects.count(), 3)
        self.assertEqual(PersoanaUnitate.objects.count(), 4)
        avertismente = [str(m) for m in get_messages(r.wsgi_request)]
        self.assertTrue(
            any("Gradul a fost actualizat" in m and "Lt.col." in m for m in avertismente), avertismente
        )
        self.assertTrue(any("Persoane noi" in m and "NOUA MARIA" in m for m in avertismente), avertismente)

    def test_xlsx_cu_foaia_slpci_si_alta_foaie_inainte(self):
        from openpyxl import Workbook

        wb = Workbook()
        wb.active.title = "Desfasurator"
        wb.active.append(["Nr. Crt.", "Grad", "Nume și prenume", "Funcția"])
        ws = wb.create_sheet("SLPCI")
        ws.append(
            [
                "Nr. Crt.",
                "Grad",
                "Nume și prenume",
                "Nr. Certificat",
                "Data sustinere proba teoretica",
                "VALABILITATE  LICENTA PROBA TEORETICA",
                "Nr. Inregistrare PV",
                "Data sustinere proba practica",
                "VALABILITATE  LICENTA PROBA PRACTICA",
                "nr. Inregistrare PV practic",
            ]
        )
        ws.append([1, "M.m.", "IONESCU-DAN", "999", "01.02.2026", "01.02.2030", "PV-T", None, None, None])
        out = io.BytesIO()
        wb.save(out)
        r = self._importa("situatie.xlsx", out.getvalue())
        self.assertEqual(r.status_code, 302)
        self.p_iii.refresh_from_db()
        self.assertEqual(self.p_iii.data_sustinere_proba_teoretica, date(2026, 2, 1))
        self.assertEqual(self.p_iii.nr_pv_proba_teoretica, "PV-T")
        # certificatul din fișier nu e al persoanei: avertisment, nu certificat nou
        avertismente = [str(m) for m in get_messages(r.wsgi_request)]
        self.assertTrue(
            any("Certificatul din fișier" in m and "nr. 999" in m for m in avertismente), avertismente
        )
        self.assertFalse(Clasificare.objects.filter(numar_certificat="999").exists())

    def test_dupa_numarul_certificatului_si_fara_prenumele_tatalui(self):
        """Ca în evidența reală: „ENESCU Petru MIHAI” în aplicație, „ENESCU MIHAI” în situație."""
        from openpyxl import Workbook

        PersoanaUnitate.objects.filter(id=self.p_i.id).update(nume_complet="VASILE Petre ANA-MARIA")
        fara_numar = PersoanaUnitate.objects.create(
            unitate=self.sub, grad="Slt.", nume_complet="RUSU Luca MARIA"
        )
        cert_fara_numar = Clasificare.objects.create(persoana=fara_numar, numar_certificat="")
        wb = Workbook()
        ws = wb.active
        ws.append(
            [
                "Grad",
                "Nume și prenume",
                "Nr. Certificat",
                "Data sustinere proba teoretica",
                "Nr. Inregistrare PV",
                "Data sustinere proba practica",
                "nr. Inregistrare PV practic",
            ]
        )
        # alt nume (fără prenumele tatălui), dar certificatul 300 este al ei
        ws.append(["Col.", "VASILE ANA", 300, "01.03.2026", "PV-1", None, None])
        # fără certificat cu număr în evidență: după cuvintele numelui; primește numărul din fișier
        ws.append(["Slt.", "RUSU MARIA", 2040, "02.03.2026", "PV-2", None, None])
        out = io.BytesIO()
        wb.save(out)
        r = self._importa("situatie.xlsx", out.getvalue())
        self.assertEqual(r.status_code, 302)
        self.p_i.refresh_from_db()
        self.assertEqual(self.p_i.nr_pv_proba_teoretica, "PV-1")
        fara_numar.refresh_from_db()
        self.assertEqual(fara_numar.nr_pv_proba_teoretica, "PV-2")
        cert_fara_numar.refresh_from_db()
        self.assertEqual(cert_fara_numar.numar_certificat, "2040")
        self.assertEqual(PersoanaUnitate.objects.count(), 4)  # nicio persoană nouă

    def test_gradul_scris_partial_in_nume_se_curata(self):
        from openpyxl import Workbook

        PersoanaUnitate.objects.filter(id=self.p_iii.id).update(grad="M.m.", nume_complet="IV IONESCU Dan")
        wb = Workbook()
        wb.active.append(
            [
                "Grad",
                "Nume și prenume",
                "Nr. Certificat",
                "Data sustinere proba teoretica",
                "Nr. Inregistrare PV",
                "Data sustinere proba practica",
            ]
        )
        wb.active.append(["M.M.III", "IONESCU DAN", 200, "01.02.2026", "PV-1", None])
        out = io.BytesIO()
        wb.save(out)
        self.assertEqual(self._importa("s.xlsx", out.getvalue()).status_code, 302)
        self.p_iii.refresh_from_db()
        self.assertEqual((self.p_iii.grad, self.p_iii.nume_complet), ("M.M.III", "IONESCU Dan"))

    def test_fisier_nerecunoscut_explica_formatele(self):
        from openpyxl import Workbook

        wb = Workbook()
        wb.active.append(["Ceva", "Altceva"])
        out = io.BytesIO()
        wb.save(out)
        r = self._importa("oarecare.xlsx", out.getvalue())
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "nu are structura machetei")
        self.assertContains(r, "SLPCI")

    def test_alt_tip_de_fisier_este_refuzat(self):
        r = self._importa("evidenta.csv", b"a;b")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Excel (.xlsx sau .xls)")
