import logging
import tempfile
from datetime import timedelta
from io import BytesIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from apps.clasificari.models import AccesUnitate, PersoanaUnitate
from apps.contabilitate.models import AccesContabilitate, Document, Registru
from apps.nucleu.models import UnitateMilitara
from apps.nucleu.testutils import parola_test

from .handler import HandlerBazaDeDate
from .jurnal import Actiune, Modul, activitate, compara, fotografie
from .models import Activitate, EvenimentAplicatie, StareServiciu
from .servicii import curata, oprit, pornit, semnal, stare_worker

PAROLA = parola_test()
User = get_user_model()


class JurnalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        Registru.objects.get_or_create(pk=1, defaults={"ultimul_numar": 0})
        cls.admin = User.objects.create_superuser("admin_jurnal", "admin@ex.test", PAROLA)
        cls.unitate = UnitateMilitara.objects.create(denumire="UM Jurnal", indicativ="JRN")
        cls.operator = User.objects.create_user("op_jurnal", "op@ex.test", PAROLA)
        AccesUnitate.objects.create(user=cls.operator, unitate=cls.unitate, rol=AccesUnitate.Rol.OPERATOR)
        AccesContabilitate.objects.create(
            user=cls.operator, unitate=cls.unitate, rol=AccesContabilitate.Rol.OPERATOR
        )
        cls.persoana = PersoanaUnitate.objects.create(
            unitate=cls.unitate, grad="Maior", nume_complet="Popescu Ion"
        )

    # ------------------------------------------------------------------ acces

    def test_only_admins_see_the_log(self):
        urls = [reverse("jurnal:activitate"), reverse("jurnal:aplicatie"), reverse("jurnal:fisiere")]
        self.client.force_login(self.operator)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertNotContains(self.client.get(reverse("dashboard")), reverse("jurnal:activitate"))

        self.client.force_login(self.admin)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertContains(self.client.get(reverse("dashboard")), reverse("jurnal:activitate"))

    # ------------------------------------------------------------------ autentificare

    def test_logins_logouts_and_failed_logins(self):
        self.client.post(reverse("login"), {"username": "op_jurnal", "password": "gresita"})
        esuata = Activitate.objects.get(actiune=Actiune.AUTENTIFICARE_ESUATA)
        self.assertEqual(esuata.utilizator, "op_jurnal")
        self.assertIsNone(esuata.user)
        self.assertEqual(esuata.ip, "127.0.0.1")

        self.client.post(reverse("login"), {"username": "op_jurnal", "password": PAROLA})
        self.client.post(reverse("logout"))
        self.assertEqual(
            list(Activitate.objects.filter(user=self.operator).values_list("actiune", flat=True)),
            [Actiune.DELOGARE, Actiune.AUTENTIFICARE],
        )

    # ------------------------------------------------------------------ Evidență

    def test_evidenta_edit_records_old_and_new_values(self):
        self.client.force_login(self.operator)
        self.client.post(
            reverse("persoana_edit", args=[self.persoana.id]),
            {
                "unitate": self.unitate.id,
                "nume_complet": "Popescu Ion Vasile",
                "grad_0": "Maior",
                "zile_notificare_expirare": 30,
                "activ": "on",
            },
        )
        a = Activitate.objects.get(modul=Modul.EVIDENTA, actiune=Actiune.MODIFICARE)
        self.assertEqual(a.user, self.operator)
        self.assertEqual(a.unitate, self.unitate)
        self.assertIn(["Nume complet", "Popescu Ion", "Popescu Ion Vasile"], a.modificari)

        # o salvare fără schimbări nu umple jurnalul
        self.client.post(
            reverse("persoana_edit", args=[self.persoana.id]),
            {
                "unitate": self.unitate.id,
                "nume_complet": "Popescu Ion Vasile",
                "grad_0": "Maior",
                "zile_notificare_expirare": 30,
                "activ": "on",
            },
        )
        self.assertEqual(Activitate.objects.filter(actiune=Actiune.MODIFICARE).count(), 1)

    def test_evidenta_export_and_delete(self):
        self.client.force_login(self.admin)
        self.client.get(reverse("export_complet", args=[self.unitate.id]))
        export = Activitate.objects.get(actiune=Actiune.EXPORT)
        self.assertEqual(export.text, "1 persoane.")

        self.client.post(reverse("persoana_delete", args=[self.persoana.id]))
        sters = Activitate.objects.get(actiune=Actiune.STERGERE)
        self.assertEqual(sters.obiect, "Persoana Maior Popescu Ion")
        self.assertEqual(sters.unitate_nume, "UM Jurnal")

    # ------------------------------------------------------------------ Contabilitate

    def test_contabilitate_document_lifecycle(self):
        self.client.force_login(self.operator)
        date = {
            "unitate_ref": str(self.unitate.id),
            "nume_document": "Bon test",
            "gestionar": "Plt. Ion",
            "pozitii-TOTAL_FORMS": "1",
            "pozitii-INITIAL_FORMS": "0",
            "pozitii-MIN_NUM_FORMS": "0",
            "pozitii-MAX_NUM_FORMS": "1000",
            "pozitii-0-denumire": "Hârtie",
            "pozitii-0-cantitate": "2",
            "pozitii-0-pret": "1.5",
        }
        self.client.post(reverse("contabilitate:create", args=["BC"]), date)
        doc = Document.objects.get()
        self.client.post(reverse("contabilitate:edit", args=[doc.pk]), {**date, "gestionar": "Mr. Ana"})
        self.client.post(reverse("contabilitate:register", args=[doc.pk]))
        self.client.get(reverse("contabilitate:export", args=[doc.pk]))

        actiuni = list(
            Activitate.objects.filter(modul=Modul.CONTABILITATE)
            .order_by("id")
            .values_list("actiune", flat=True)
        )
        self.assertEqual(
            actiuni, [Actiune.ADAUGARE, Actiune.MODIFICARE, Actiune.INREGISTRARE, Actiune.EXPORT]
        )
        modificare = Activitate.objects.get(actiune=Actiune.MODIFICARE)
        self.assertEqual(modificare.modificari, [["Date antet › Gestionar", "Plt. Ion", "Mr. Ana"]])
        self.assertEqual(Activitate.objects.get(actiune=Actiune.INREGISTRARE).obiect, "BC Bon test (nr. 1)")

        ciorna = Document.objects.create(
            tip="BC", unitate="UM Jurnal", unitate_ref=self.unitate, creat_de=self.operator
        )
        self.client.post(reverse("contabilitate:delete", args=[ciorna.pk]))
        self.assertEqual(Activitate.objects.get(actiune=Actiune.STERGERE).obiect, "BC fără nume")

    # ------------------------------------------------------------------ Administrare

    def test_admin_changes_are_logged_without_passwords(self):
        self.client.force_login(self.admin)
        url = reverse("admin_utilizator", args=[self.operator.id])
        parola_noua = parola_test()
        self.client.post(
            url,
            {
                "modul": "cont",
                "first_name": "Ion",
                "last_name": "",
                "email": "op@ex.test",
                "email_to": "",
                "is_active": "on",
                "parola_noua": parola_noua,
            },
        )
        a = Activitate.objects.get(modul=Modul.ADMINISTRARE, actiune=Actiune.MODIFICARE)
        self.assertIn(["Prenume", "", "Ion"], a.modificari)
        self.assertIn(["Parolă", "", "(schimbată)"], a.modificari)
        self.assertNotIn(parola_noua, str(a.detalii))

        self.client.post(
            url, {"modul": "contabilitate", "actiune": "rol", "unitate": self.unitate.id, "rol": "SUPERVIZOR"}
        )
        drepturi = Activitate.objects.get(actiune=Actiune.DREPTURI)
        self.assertIn("Supervizor", drepturi.text)
        self.assertEqual(drepturi.obiect, "Utilizatorul op_jurnal")

    def test_snapshot_hides_secrets(self):
        inainte = {"Parolă (criptată)": ("••••", "abc"), "Port": ("25", 25)}
        dupa = {"Parolă (criptată)": ("••••", "xyz"), "Port": ("587", 587)}
        self.assertEqual(
            compara(inainte, dupa), [["Parolă (criptată)", "", "(schimbată)"], ["Port", "25", "587"]]
        )
        self.assertIn("Nume complet", fotografie(self.persoana))

    # ------------------------------------------------------------------ pagina

    def test_filters_and_excel_export(self):
        activitate(Modul.EVIDENTA, Actiune.EXPORT, "Primul", user=self.operator)
        activitate(Modul.CONTABILITATE, Actiune.STERGERE, "Al doilea", user=self.admin)
        self.client.force_login(self.admin)
        url = reverse("jurnal:activitate")
        pagina = self.client.get(url, {"modul": "CONTABILITATE"})
        self.assertContains(pagina, "Al doilea")
        self.assertNotContains(pagina, "Primul")
        self.assertContains(self.client.get(url, {"q": "Primul"}), "<td>Primul</td>")
        self.assertNotContains(
            self.client.get(url, {"utilizator": "admin_jurnal", "q": "Primul"}), "<td>Primul</td>"
        )
        maine = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.assertNotContains(self.client.get(url, {"de_la": maine}), "<td>Al doilea</td>")

        raspuns = self.client.get(url, {"modul": "EVIDENTA", "format": "xlsx"})
        ws = load_workbook(BytesIO(raspuns.content)).active
        self.assertEqual(ws["B2"].value, "op_jurnal")
        self.assertEqual(ws["E2"].value, "Primul")
        self.assertIsNone(ws["E3"].value)

    # ------------------------------------------------------------------ jurnalul aplicației

    def test_db_handler_keeps_warnings_and_app_info_skips_noise(self):
        handler = HandlerBazaDeDate()
        logger = logging.getLogger("apps.test_jurnal")
        logger.addHandler(handler)
        zgomot = logging.getLogger("django.db.backends")
        zgomot.addHandler(handler)
        terta = logging.getLogger("biblioteca.terta")
        terta.addHandler(handler)
        # în producție nivelul general e INFO (LOG_LEVEL); în teste rămâne WARNING
        # fără propagare: cu setările dev, handler-ul configurat pe root le-ar scrie a doua oară
        for lg in (logger, terta):
            lg.setLevel(logging.INFO)
        for lg in (logger, terta, zgomot):
            lg.propagate = False
        try:
            logger.info("Pornire test")
            terta.info("Mesaj informativ străin")
            terta.warning("Avertisment străin")
            zgomot.warning("Interogare lentă")
            try:
                raise ValueError("ceva")
            except ValueError:
                logger.exception("A apărut o eroare")
            cerere = RequestFactory().get("/inexistent/")
            logging.getLogger("django.request").addHandler(handler)
            logging.getLogger("django.request").warning(
                "Not Found", extra={"status_code": 404, "request": cerere}
            )
        finally:
            for lg in (logger, zgomot, terta, logging.getLogger("django.request")):
                lg.removeHandler(handler)
            for lg in (logger, terta):
                lg.setLevel(logging.NOTSET)
            for lg in (logger, terta, zgomot):
                lg.propagate = True

        mesaje = list(EvenimentAplicatie.objects.order_by("id").values_list("mesaj", flat=True))
        self.assertEqual(mesaje, ["Pornire test", "Avertisment străin", "A apărut o eroare"])
        eroare = EvenimentAplicatie.objects.get(nivel=logging.ERROR)
        self.assertIn("ValueError: ceva", eroare.detalii)

    def test_errors_page_shows_traceback(self):
        EvenimentAplicatie.objects.create(
            nivel=logging.ERROR, sursa="django.request", mesaj="Eroare 500", detalii="Traceback X"
        )
        EvenimentAplicatie.objects.create(nivel=logging.INFO, sursa="apps.x", mesaj="Doar informativ")
        self.client.force_login(self.admin)
        pagina = self.client.get(reverse("jurnal:aplicatie"), {"nivel": "eroare"})
        self.assertContains(pagina, "Traceback X")
        self.assertNotContains(pagina, "Doar informativ")

    def test_worker_status_and_cleanup(self):
        self.assertEqual(stare_worker()[0], "necunoscut")
        pornit("worker")
        self.assertEqual(stare_worker()[0], "activ")
        StareServiciu.objects.filter(nume="worker").update(ultimul_semnal=timezone.now() - timedelta(hours=1))
        self.assertEqual(stare_worker()[0], "oprit")
        semnal("worker")
        self.assertEqual(stare_worker()[0], "activ")
        oprit("worker")
        self.assertEqual(stare_worker()[0], "oprit")

        vechi = activitate(Modul.EVIDENTA, Actiune.EXPORT, "Vechi")
        Activitate.objects.filter(pk=vechi.pk).update(moment=timezone.now() - timedelta(days=800))
        activitate(Modul.EVIDENTA, Actiune.EXPORT, "Nou")
        EvenimentAplicatie.objects.create(
            nivel=30, sursa="x", mesaj="vechi", moment=timezone.now() - timedelta(days=100)
        )
        sterse_activitate, sterse_aplicatie = curata()
        self.assertEqual((sterse_activitate, sterse_aplicatie), (1, 1))
        self.assertEqual(list(Activitate.objects.values_list("obiect", flat=True)), ["Nou"])

    def test_log_files_tab(self):
        with tempfile.TemporaryDirectory() as director:
            Path(director, "taskpilot-web.log").write_text(
                "\n".join(f"rand {i} {'ERROR' if i % 10 == 0 else 'INFO'}" for i in range(1, 501)),
                encoding="utf-8",
            )
            Path(director, "altceva.txt").write_text("nu e log", encoding="utf-8")
            self.client.force_login(self.admin)
            url = reverse("jurnal:fisiere")
            with override_settings(LOG_DIR=director):
                pagina = self.client.get(url)
                self.assertContains(pagina, "taskpilot-web.log")
                self.assertNotContains(pagina, "altceva.txt")
                self.assertContains(pagina, "rand 500")
                self.assertNotContains(pagina, "rand 300 ")
                filtrat = self.client.get(url, {"fisier": "taskpilot-web.log", "q": "error"})
                self.assertContains(filtrat, "rand 300 ERROR")
                self.assertNotContains(filtrat, "rand 301")
                descarcat = self.client.get(url, {"fisier": "taskpilot-web.log", "descarca": "1"})
                self.assertIn(b"rand 1 INFO", b"".join(descarcat.streaming_content))
                self.assertEqual(self.client.get(url, {"fisier": "../settings.py"}).status_code, 404)
                self.assertEqual(self.client.get(url, {"fisier": "altceva.txt"}).status_code, 404)
