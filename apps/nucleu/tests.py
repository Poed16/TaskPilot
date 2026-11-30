from django.contrib.auth.models import User
from django.test import TestCase

from apps.clasificari.models import AccesUnitate
from apps.contabilitate.models import AccesContabilitate
from apps.nucleu.testutils import parola_test

from .models import UnitateMilitara, UserProfile
from .module import module_taskpilot

PAROLA = parola_test()


class NucleuTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "admin@ex.test", PAROLA)
        self.user = User.objects.create_user("ion", "ion@ex.test", PAROLA)
        self.unitate = UnitateMilitara.objects.create(denumire="UM Test")

    def test_modulele_sunt_inregistrate_in_ordine(self):
        self.assertEqual(
            [m.label for m in module_taskpilot()],
            ["taskapp", "clasificari", "contabilitate"],
        )

    def test_rebuild_all_reminders_ruleaza_pentru_toate_modulele(self):
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("rebuild_all_reminders", stdout=out)
        self.assertIn("task-uri", out.getvalue())
        self.assertIn("persoane din evidență", out.getvalue())

    def test_inregistrare_creeaza_profil_si_salveaza_numele(self):
        r = self.client.post(
            "/inregistrare/",
            {
                "username": "maria",
                "full_name": "Maria Pop",
                "email": "maria@ex.test",
                "password1": PAROLA,
                "password2": PAROLA,
            },
        )
        self.assertEqual(r.status_code, 302)
        maria = User.objects.get(username="maria")
        self.assertEqual((maria.first_name, maria.last_name), ("Maria", "Pop"))
        self.assertEqual(UserProfile.objects.get(user=maria).email_to, "maria@ex.test")

    def test_paginile_comune(self):
        self.client.login(username="ion", password=PAROLA)
        for url in ["/", "/panou/", "/profil/", "/setari/"]:
            self.assertEqual(self.client.get(url, follow=True).status_code, 200, url)

    def test_panoul_aduna_datele_tuturor_modulelor(self):
        self.client.login(username="ion", password=PAROLA)
        ctx = self.client.get("/panou/").context
        for cheie in ["task_open", "task_shared", "pending_notifs", "unit_count", "classification_30"]:
            self.assertIn(cheie, ctx)

    def test_delogare_doar_prin_post(self):
        self.client.login(username="ion", password=PAROLA)
        self.client.get("/delogare/")
        self.assertEqual(self.client.get("/profil/").status_code, 200)
        self.client.post("/delogare/")
        self.assertEqual(self.client.get("/profil/").status_code, 302)

    def test_permisiuni_doar_pentru_administrator(self):
        self.client.login(username="ion", password=PAROLA)
        self.assertEqual(self.client.get("/administrare/permisiuni/").status_code, 403)

    def test_permisiunile_ambelor_module_din_pagina_utilizatorului(self):
        from apps.clasificari.models import RolEvidenta

        self.client.login(username="admin", password=PAROLA)
        self.assertRedirects(self.client.get("/administrare/permisiuni/"), "/administrare/utilizatori/")
        url = f"/administrare/utilizatori/{self.user.id}/"
        r = self.client.get(url)
        self.assertEqual([s.cheie for s in r.context["sectiuni"]], ["sarcini", "evidenta", "contabilitate"])

        operator = RolEvidenta.predefinit_pentru("OPERATOR")
        self.client.post(
            url, {"modul": "evidenta", "actiune": "rol", "unitate": self.unitate.id, "rol": operator.id}
        )
        self.client.post(
            url,
            {"modul": "contabilitate", "actiune": "rol", "unitate": self.unitate.id, "rol": "VIZUALIZARE"},
        )
        acces_ev = AccesUnitate.objects.get(user=self.user)
        acces_ct = AccesContabilitate.objects.get(user=self.user)
        self.assertEqual(
            (acces_ev.rol, acces_ev.rol_evidenta, acces_ct.rol), ("OPERATOR", operator, "VIZUALIZARE")
        )

        self.client.post(url, {"modul": "evidenta", "actiune": "sterge", "acces": acces_ev.id})
        self.assertFalse(AccesUnitate.objects.exists())
        self.assertTrue(AccesContabilitate.objects.exists())


class RunWorkersTests(TestCase):
    """Worker-ul unic trimite notificările tuturor modulelor (serviciul din producție)."""

    def test_run_workers_trimite_pentru_toate_modulele(self):
        from datetime import timedelta
        from io import StringIO

        from django.core import mail
        from django.core.management import call_command
        from django.utils import timezone

        from apps.clasificari.models import AccesUnitate, Clasificare, NotificareExpirare, PersoanaUnitate
        from apps.sarcini.models import Task
        from apps.sarcini.utils import reschedule_notification

        user = User.objects.create_user("worker", "worker@ex.test", PAROLA)
        task = Task.objects.create(
            user=user, title="T", due_at=timezone.now() + timedelta(minutes=5), reminder_minutes=15
        )
        reschedule_notification(task)

        unitate = UnitateMilitara.objects.create(denumire="UM W")
        AccesUnitate.objects.create(user=user, unitate=unitate, rol="SUPERIOR")
        persoana = PersoanaUnitate.objects.create(unitate=unitate, nume_complet="Pop Ion")
        c = Clasificare.objects.create(
            persoana=persoana, numar_certificat="W1", data_expirare=timezone.localdate() + timedelta(days=200)
        )
        NotificareExpirare.objects.filter(clasificare=c).update(send_at=timezone.now())
        asteptate = 1 + NotificareExpirare.objects.filter(clasificare=c).count()

        call_command("run_workers", once=True, stdout=StringIO())
        self.assertEqual(len(mail.outbox), asteptate)
        subiecte = {m.subject for m in mail.outbox}
        self.assertTrue(any(s.startswith("Memento: T") for s in subiecte))
        self.assertTrue(any("valabilitatea certificatului" in s for s in subiecte))


class HealthTests(TestCase):
    def test_health_raporteaza_versiunea_si_baza_de_date(self):
        from django.conf import settings

        r = self.client.get("/health/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"status": "ok", "database": True, "version": settings.TASKPILOT_VERSION})
