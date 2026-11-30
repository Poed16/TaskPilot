"""Rolul Admin și pagina Administrare > Utilizatori."""

from django.contrib.auth.models import User
from django.test import TestCase

from apps.clasificari.models import AccesUnitate, GrupEvidenta, RolEvidenta
from apps.nucleu.testutils import parola_test
from apps.sarcini.models import TaskGroup

from .models import UnitateMilitara, UserProfile
from .utils import este_admin

PAROLA = parola_test()


class RolAdminTests(TestCase):
    def setUp(self):
        self.ana = User.objects.create_user("ana", "ana@ex.test", PAROLA)
        self.dan = User.objects.create_user("dan", "dan@ex.test", PAROLA)
        self.um = UnitateMilitara.objects.create(denumire="UM")
        UserProfile.objects.filter(user=self.ana).update(este_admin=True)
        self.ana.refresh_from_db()

    def test_adminul_vede_administrarea_si_toate_unitatile(self):
        self.assertTrue(este_admin(self.ana))
        self.assertFalse(este_admin(self.dan))
        self.client.login(username="ana", password=PAROLA)
        r = self.client.get("/panou/")
        self.assertContains(r, "ADMINISTRARE")
        self.assertContains(r, "/administrare/utilizatori/")
        self.assertEqual(self.client.get(f"/unitati/{self.um.id}/").status_code, 200)  # fără rol pe unitate
        for url in (
            "/administrare/utilizatori/",
            "/administrare/acces/",
            "/administrare/roluri/",
            "/administrare/setari/",
            "/administrare/grupuri/",
        ):
            self.assertEqual(self.client.get(url).status_code, 200, url)

        self.client.login(username="dan", password=PAROLA)
        self.assertNotContains(self.client.get("/panou/"), "ADMINISTRARE")

    def test_adminul_inactiv_nu_mai_este_admin(self):
        self.ana.is_active = False
        self.ana.save()
        self.assertFalse(este_admin(self.ana))

    def test_lista_si_pagina_utilizatorului(self):
        self.client.login(username="ana", password=PAROLA)
        r = self.client.get("/administrare/utilizatori/", {"filtru": "admin"})
        self.assertEqual([x["user"].username for x in r.context["randuri"]], ["ana"])
        r = self.client.get(f"/administrare/utilizatori/{self.dan.id}/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Acces în Evidență")
        self.assertContains(r, "Acces în Contabilitate")
        self.assertContains(r, "Grupuri pentru sarcini")

    def test_face_pe_altcineva_admin_dar_nu_isi_ia_singur_rolul(self):
        self.client.login(username="ana", password=PAROLA)
        url = f"/administrare/utilizatori/{self.dan.id}/"
        self.client.post(
            url, {"modul": "cont", "email": "dan@ex.test", "is_active": "on", "este_admin": "on"}
        )
        self.dan.refresh_from_db()
        self.assertTrue(este_admin(self.dan))

        # pe propriul cont, bifele „activ” și „admin” sunt blocate
        url = f"/administrare/utilizatori/{self.ana.id}/"
        self.client.post(url, {"modul": "cont", "email": "ana@ex.test"})
        self.ana.refresh_from_db()
        self.assertTrue(self.ana.is_active)
        self.assertTrue(este_admin(self.ana))

    def test_dezactivare_si_parola_noua(self):
        self.client.login(username="ana", password=PAROLA)
        self.parola_noua = parola_test()
        url = f"/administrare/utilizatori/{self.dan.id}/"
        self.client.post(url, {"modul": "cont", "email": "dan@ex.test", "parola_noua": self.parola_noua})
        self.dan.refresh_from_db()
        self.assertFalse(self.dan.is_active)
        self.assertTrue(self.dan.check_password(self.parola_noua))

    def test_creare_utilizator(self):
        self.client.login(username="ana", password=PAROLA)
        r = self.client.post(
            "/administrare/utilizatori/nou/",
            {"username": "nou", "email": "n@ex.test", "parola": parola_test()},
        )
        nou = User.objects.get(username="nou")
        self.assertRedirects(r, f"/administrare/utilizatori/{nou.id}/")
        self.assertFalse(este_admin(nou))

    def test_grupurile_din_pagina_utilizatorului(self):
        grup = GrupEvidenta.objects.create(nume="Echipa")
        task = TaskGroup.objects.create(name="Sarcini comune")
        self.client.login(username="ana", password=PAROLA)
        url = f"/administrare/utilizatori/{self.dan.id}/"
        self.client.post(url, {"modul": "evidenta", "actiune": "grupuri", "grupuri": [grup.id]})
        self.client.post(url, {"modul": "sarcini", "actiune": "grupuri", "grupuri": [task.id]})
        self.assertEqual(list(self.dan.grupuri_evidenta.all()), [grup])
        self.assertTrue(self.dan.task_group_memberships.filter(group=task).exists())
        self.client.post(url, {"modul": "evidenta", "actiune": "grupuri"})  # nicio bifă -> scos
        self.assertFalse(self.dan.grupuri_evidenta.exists())

    def test_rol_pe_unitate_din_pagina_utilizatorului(self):
        self.client.login(username="ana", password=PAROLA)
        rol = RolEvidenta.predefinit_pentru("SUPERIOR")
        url = f"/administrare/utilizatori/{self.dan.id}/"
        self.client.post(url, {"modul": "evidenta", "actiune": "rol", "unitate": self.um.id, "rol": rol.id})
        self.assertEqual(AccesUnitate.objects.get(user=self.dan).rol_evidenta, rol)
