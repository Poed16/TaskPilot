from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from apps.nucleu.models import UnitateMilitara
from apps.nucleu.testutils import parola_test

from .models import AccesUnitate, Clasificare, PersoanaUnitate

PAROLA = parola_test()


class ClasificariTests(TestCase):
    def setUp(self):
        self.parinte = UnitateMilitara.objects.create(denumire="UM Părinte")
        self.sub = UnitateMilitara.objects.create(denumire="Subunitate", parinte=self.parinte)
        self.alta = UnitateMilitara.objects.create(denumire="Altă unitate")

        self.operator = User.objects.create_user("operator", "op@ex.test", PAROLA)
        AccesUnitate.objects.create(user=self.operator, unitate=self.parinte, rol=AccesUnitate.Rol.OPERATOR)
        self.vizualizare = User.objects.create_user("vizitator", "viz@ex.test", PAROLA)
        AccesUnitate.objects.create(
            user=self.vizualizare, unitate=self.parinte, rol=AccesUnitate.Rol.VIZUALIZARE
        )
        self.fara_acces = User.objects.create_user("fara", "fara@ex.test", PAROLA)

        self.persoana = PersoanaUnitate.objects.create(unitate=self.sub, nume_complet="Popescu Ion")
        Clasificare.objects.create(
            persoana=self.persoana,
            numar_certificat="C-1",
            data_expirare=timezone.localdate() + timedelta(days=10),
        )

    def test_paginile_modulului(self):
        self.client.login(username="operator", password=PAROLA)
        for url in [
            "/unitati/",
            f"/unitati/{self.parinte.id}/",
            f"/unitati/{self.sub.id}/",
            "/evidenta/expirari/",
            f"/unitati/{self.parinte.id}/personal/adauga/",
            f"/personal/{self.persoana.id}/editeaza/",
            f"/unitati/{self.parinte.id}/import/",
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_accesul_se_mosteneste_doar_in_jos(self):
        self.client.login(username="operator", password=PAROLA)
        self.assertEqual(self.client.get(f"/unitati/{self.alta.id}/").status_code, 404)

    def test_fara_acces_la_modul(self):
        self.client.login(username="fara", password=PAROLA)
        self.assertEqual(self.client.get("/unitati/").status_code, 403)
        self.assertNotContains(self.client.get("/panou/"), "/unitati/")

    def test_vizualizare_nu_poate_modifica(self):
        self.client.login(username="vizitator", password=PAROLA)
        self.assertEqual(self.client.get(f"/personal/{self.persoana.id}/editeaza/").status_code, 403)

    def test_panoul_numara_clasificarile_care_expira(self):
        self.client.login(username="operator", password=PAROLA)
        ctx = self.client.get("/panou/").context
        self.assertEqual((ctx["unit_count"], ctx["classification_30"]), (2, 1))

    def test_worker_trimite_notificarile_scadente(self):
        from io import StringIO

        from django.core import mail
        from django.core.management import call_command

        from .models import NotificareExpirare

        superior = User.objects.create_user("superior", "sup@ex.test", PAROLA)
        AccesUnitate.objects.create(user=superior, unitate=self.parinte, rol=AccesUnitate.Rol.SUPERIOR)
        self.persoana.email_notificari = "pers@ex.test"
        self.persoana.save()
        clasificare = self.persoana.clasificari.get()
        clasificare.data_expirare = timezone.localdate() + timedelta(days=60)
        clasificare.save()  # reprogramează notificările

        trecut = timezone.now() - timedelta(minutes=1)
        NotificareExpirare.objects.filter(clasificare=clasificare).update(send_at=trecut)
        asteptate = NotificareExpirare.objects.filter(clasificare=clasificare).count()
        self.assertEqual(asteptate, 2)  # persoana + superiorul

        call_command("run_classification_reminders", once=True, stdout=StringIO())
        self.assertEqual(len(mail.outbox), asteptate)
        self.assertFalse(
            NotificareExpirare.objects.filter(clasificare=clasificare, status="PENDING").exists()
        )
        self.assertIn("sup@ex.test", {to for m in mail.outbox for to in m.to})
        self.assertIn("pers@ex.test", {to for m in mail.outbox for to in m.to})

    def test_adaugare_clasificare(self):
        self.client.login(username="operator", password=PAROLA)
        r = self.client.post(
            f"/personal/{self.persoana.id}/clasificari/adauga/",
            {
                "numar_certificat": "C-2",
                "clasa_detinuta_0": "II",
                "data_clasa_detinuta": "2025-01-01",
                "data_expirare": (timezone.localdate() + timedelta(days=400)).isoformat(),
            },
        )
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Clasificare.objects.filter(numar_certificat="C-2").exists())
