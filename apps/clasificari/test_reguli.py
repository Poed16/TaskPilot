"""Regulile evidenței (apps/clasificari/evidenta.py) - funcții pure."""

from datetime import date

from django.test import SimpleTestCase

from .evidenta import (
    NU_INDEPLINESTE,
    compune_clasa,
    compune_vechime,
    este_atestat,
    imparte_clasa,
    imparte_vechime,
    normalizeaza_propusa,
    propunere_anul_viitor,
    vechime_anul_viitor,
)


class ClasaSiDataTests(SimpleTestCase):
    def test_imparte_valorile_reale(self):
        self.assertEqual(imparte_clasa("II din 01.01.2025"), ("II", date(2025, 1, 1)))
        self.assertEqual(imparte_clasa("ATESTAT din 28.11.2024"), ("ATESTAT", date(2024, 11, 28)))
        self.assertEqual(imparte_clasa("  I   din 1.7.2021 "), ("I", date(2021, 7, 1)))
        text = "Specialist de comunicaţii aeronautice şi informatică"
        self.assertEqual(imparte_clasa(text), (text, None))
        self.assertEqual(imparte_clasa(""), ("", None))
        self.assertEqual(imparte_clasa("II din 31.02.2025"), ("II din 31.02.2025", None))  # dată imposibilă

    def test_compune_si_dus_intors(self):
        self.assertEqual(compune_clasa("III", date(2024, 1, 1)), "III din 01.01.2024")
        self.assertEqual(compune_clasa("Altă clasă", None), "Altă clasă")
        for text in ("II din 01.01.2025", "ATESTAT din 05.07.2023", "I din 13.02.2025"):
            self.assertEqual(compune_clasa(*imparte_clasa(text)), text)

    def test_atestat(self):
        self.assertTrue(este_atestat("ATESTAT din 01.01.2023"))
        self.assertTrue(este_atestat("atestat din 01.01.2023"))
        self.assertFalse(este_atestat("II din 01.01.2025"))
        self.assertFalse(este_atestat(""))


class VechimeTests(SimpleTestCase):
    def test_imparte_valorile_reale(self):
        self.assertEqual(
            imparte_vechime("5 ani PV C3- 1678 din 01.11.2021"), (5, "C3- 1678", date(2021, 11, 1))
        )
        self.assertEqual(
            imparte_vechime("14 ani PV A3-9773 din 29.11.2012"), (14, "A3-9773", date(2012, 11, 29))
        )
        self.assertEqual(imparte_vechime("1 an"), (1, "", None))
        self.assertEqual(imparte_vechime("2 ani C3-989 din 05.07.2024"), (2, "C3-989", date(2024, 7, 5)))
        self.assertEqual(imparte_vechime("text oarecare"), (None, "", None))
        self.assertEqual(imparte_vechime("Analist (programator) ajutor debutant, II-IA"), (None, "", None))
        self.assertEqual(imparte_vechime(""), (None, "", None))

    def test_compune(self):
        self.assertEqual(compune_vechime(5, "C3-1678", date(2021, 11, 1)), "5 ani PV C3-1678 din 01.11.2021")
        self.assertEqual(compune_vechime(1, "", None), "1 an")
        self.assertEqual(compune_vechime(None, "X", None), "")

    def test_anul_viitor_creste_doar_anii(self):
        self.assertEqual(
            vechime_anul_viitor("5 ani PV C3-1678 din 01.11.2021"), "6 ani PV C3-1678 din 01.11.2021"
        )
        self.assertEqual(vechime_anul_viitor("1 an PV X din 01.01.2025"), "2 ani PV X din 01.01.2025")
        self.assertEqual(vechime_anul_viitor("fără număr"), "fără număr")
        self.assertEqual(vechime_anul_viitor(""), "")


class PropunereTests(SimpleTestCase):
    def test_reguli_de_eligibilitate(self):
        # ATESTAT -> Obținere III, minim 2 ani (anul viitor = anii actuali + 1)
        self.assertEqual(propunere_anul_viitor("ATESTAT din 28.11.2024", "1 an PV X"), "Obținere III")
        self.assertEqual(propunere_anul_viitor("ATESTAT din 28.11.2024", "0 ani PV X"), NU_INDEPLINESTE)
        # III -> Obținere II, minim 3 ani
        self.assertEqual(propunere_anul_viitor("III din 01.01.2024", "2 ani PV X"), "Obținere II")
        self.assertEqual(propunere_anul_viitor("III din 01.01.2024", "1 an PV X"), NU_INDEPLINESTE)
        # II -> Obținere I, minim 4 ani
        self.assertEqual(propunere_anul_viitor("II din 01.01.2025", "3 ani PV X"), "Obținere I")
        self.assertEqual(propunere_anul_viitor("II din 01.01.2025", "2 ani PV X"), NU_INDEPLINESTE)
        # I -> Menținere I, fără condiție
        self.assertEqual(propunere_anul_viitor("I din 01.01.2019", "0 ani"), "Menținere I")

    def test_fara_date_suficiente_pastreaza_propunerea_curenta(self):
        self.assertEqual(
            propunere_anul_viitor("Specialist de comunicaţii", "5 ani", "Menținere II"), "Menținere II"
        )
        self.assertEqual(propunere_anul_viitor("II din 01.01.2025", "", "Obținere I"), "Obținere I")

    def test_normalizare(self):
        for vechi, nou in [
            ("Obtine III", "Obținere III"),
            ("Obține III", "Obținere III"),
            ("Obține II", "Obținere II"),
            ("Obtine I", "Obținere I"),
            ("Menține I", "Menținere I"),
            ("Menține II", "Menținere II"),
            ("Obținere I", "Obținere I"),
            ("II din 01.01.2025", "II din 01.01.2025"),
            ("", ""),
        ]:
            self.assertEqual(normalizeaza_propusa(vechi), nou, vechi)


class PvDublatTests(SimpleTestCase):
    def test_pv_scris_in_camp_nu_se_dubleaza(self):
        from datetime import date

        from .evidenta import compune_vechime, vechime_anul_viitor

        for pv in ("C3-1678", "PV C3-1678", "pv C3-1678", "P.V. C3-1678", "PV PV C3-1678"):
            self.assertEqual(compune_vechime(1, pv, date(2026, 11, 21)), "1 an PV C3-1678 din 21.11.2026", pv)
        self.assertEqual(compune_vechime(2, "PVX-1"), "2 ani PV PVX-1")  # „PV” doar ca prefix separat
        self.assertEqual(
            vechime_anul_viitor("1 an PV PV C3-1678 din 21.11.2026"), "2 ani PV C3-1678 din 21.11.2026"
        )
