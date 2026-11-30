"""Roluri definibile și grupuri în Evidență: drepturi, moștenire, notificări, administrarea accesului."""

import importlib
from datetime import timedelta

from django.apps import apps as registry
from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.utils import timezone

from apps.nucleu.models import UnitateMilitara
from apps.nucleu.testutils import parola_test

from .drepturi import drepturi
from .evidenta import adauga_ani
from .models import (
    AccesGrupUnitate,
    AccesUnitate,
    Clasificare,
    GrupEvidenta,
    NotificareExpirare,
    PersoanaUnitate,
    RolEvidenta,
)

PAROLA = parola_test()


class Baza(TestCase):
    def setUp(self):
        self.centru = UnitateMilitara.objects.create(denumire="Unitatea Exemplu")
        self.c1 = UnitateMilitara.objects.create(denumire="Compania 1", parinte=self.centru)
        self.c2 = UnitateMilitara.objects.create(denumire="Compania 2", parinte=self.centru)
        self.ana = User.objects.create_user("ana", "ana@ex.test", PAROLA)
        self.dan = User.objects.create_user("dan", "dan@ex.test", PAROLA)
        self.persoana = PersoanaUnitate.objects.create(
            unitate=self.c1, nume_complet="POP Ion", email_notificari="pop@ex.test"
        )
        self.cert = Clasificare.objects.create(
            persoana=self.persoana,
            numar_certificat="1",
            # valabilitatea = data clasei + 4 ani: expiră peste 200 de zile
            clasa_detinuta_data=f"III din {adauga_ani(timezone.localdate() + timedelta(days=200), -4):%d.%m.%Y}",
        )
        self.doar_adauga = RolEvidenta.objects.create(nume="Doar adăugare", poate_adauga=True)

    def rol(self, cod):
        return RolEvidenta.predefinit_pentru(cod)

    def grup(self, nume="Compania 1 - echipă", membri=(), activ=True):
        g = GrupEvidenta.objects.create(nume=nume, activ=activ)
        g.membri.add(*membri)
        return g


class DrepturiTests(Baza):
    def test_rolurile_predefinite_pastreaza_comportamentul_vechi(self):
        AccesUnitate.objects.create(user=self.ana, unitate=self.c1, rol="VIZUALIZARE")
        d = drepturi(self.ana, self.c1)
        self.assertEqual(
            (d.vizualizare, d.exporta, d.adauga, d.modifica, d.notificari), (True, True, False, False, False)
        )
        acces = AccesUnitate.objects.get(user=self.ana)
        self.assertEqual(acces.rol_evidenta, self.rol("VIZUALIZARE"))  # completat din coloana veche

        acces.rol_evidenta = self.rol("SUPERIOR")
        acces.save()
        acces.refresh_from_db()
        self.assertEqual(acces.rol, "SUPERIOR")  # coloana veche ținută la zi (revenire la 1.1)
        self.assertTrue(drepturi(self.ana, self.c1).notificari)

    def test_rolul_se_mosteneste_in_jos_nu_in_sus_si_nu_lateral(self):
        AccesUnitate.objects.create(user=self.ana, unitate=self.centru, rol_evidenta=self.rol("OPERATOR"))
        self.assertTrue(drepturi(self.ana, self.c1).modifica)
        AccesUnitate.objects.create(user=self.dan, unitate=self.c1, rol_evidenta=self.rol("OPERATOR"))
        self.assertFalse(drepturi(self.dan, self.centru).vizualizare)
        self.assertFalse(drepturi(self.dan, self.c2).vizualizare)

    def test_rolul_personalizat_permite_doar_ce_are_bifat(self):
        AccesUnitate.objects.create(user=self.ana, unitate=self.c1, rol_evidenta=self.doar_adauga)
        self.client.login(username="ana", password=PAROLA)
        c1 = f"/unitati/{self.c1.id}/"
        self.assertEqual(self.client.get(f"{c1}personal/adauga/").status_code, 200)
        self.assertEqual(self.client.get(f"/personal/{self.persoana.id}/editeaza/").status_code, 403)
        self.assertEqual(self.client.get(f"/personal/{self.persoana.id}/sterge/").status_code, 403)
        self.assertEqual(self.client.get(f"{c1}import/").status_code, 403)
        self.assertEqual(self.client.get(f"{c1}export/complet/").status_code, 403)
        pagina = self.client.get(c1)
        self.assertContains(pagina, "+ Persoană")
        self.assertNotContains(pagina, "Import Excel")
        self.assertNotContains(pagina, "Export complet")

    def test_drepturile_din_mai_multe_roluri_se_aduna(self):
        AccesUnitate.objects.create(user=self.ana, unitate=self.centru, rol_evidenta=self.doar_adauga)
        g = self.grup(membri=[self.ana])
        sterge = RolEvidenta.objects.create(nume="Ștergere", poate_sterge=True)
        AccesGrupUnitate.objects.create(grup=g, unitate=self.c1, rol=sterge)
        d = drepturi(self.ana, self.c1)
        self.assertEqual((d.adauga, d.sterge, d.modifica), (True, True, False))


class GrupuriTests(Baza):
    def test_membrii_grupului_primesc_rolul_pe_unitate(self):
        g = self.grup(membri=[self.ana])
        AccesGrupUnitate.objects.create(grup=g, unitate=self.c1, rol=self.doar_adauga)
        self.client.login(username="ana", password=PAROLA)
        self.assertEqual(self.client.get(f"/unitati/{self.c1.id}/personal/adauga/").status_code, 200)
        self.client.login(username="dan", password=PAROLA)  # nu e membru
        self.assertEqual(self.client.get(f"/unitati/{self.c1.id}/").status_code, 403)

    def test_grupul_inactiv_nu_da_acces(self):
        g = self.grup(membri=[self.ana], activ=False)
        AccesGrupUnitate.objects.create(grup=g, unitate=self.c1, rol=self.rol("OPERATOR"))
        self.assertFalse(drepturi(self.ana, self.c1).vizualizare)

    def test_grupul_cu_rol_de_superior_primeste_notificarile(self):
        g = self.grup(membri=[self.ana, self.dan])
        AccesGrupUnitate.objects.create(grup=g, unitate=self.centru, rol=self.rol("SUPERIOR"))
        pending = NotificareExpirare.objects.filter(status="PENDING", tip="CERTIFICAT")
        self.assertEqual(set(pending.values_list("user_id", flat=True)), {None, self.ana.id, self.dan.id})

        g.membri.remove(self.dan)  # scos din grup -> nu mai primește
        self.assertEqual(set(pending.values_list("user_id", flat=True)), {None, self.ana.id})

        g.activ = False
        g.save()
        self.assertEqual(set(pending.values_list("user_id", flat=True)), {None})

    def test_rolul_care_primeste_notificari_dupa_editare(self):
        AccesUnitate.objects.create(user=self.ana, unitate=self.c1, rol_evidenta=self.doar_adauga)
        pending = NotificareExpirare.objects.filter(status="PENDING", user=self.ana)
        self.assertFalse(pending.exists())
        self.doar_adauga.primeste_notificari = True
        self.doar_adauga.save()
        self.assertTrue(pending.exists())


class AdministrareAccesTests(Baza):
    """Un rol cu „Administrează accesul” lucrează din pagina unității lui, cu limite."""

    def setUp(self):
        super().setUp()
        self.manager = RolEvidenta.objects.create(
            nume="Comandant companie", poate_adauga=True, poate_modifica=True, poate_gestiona_acces=True
        )
        AccesUnitate.objects.create(user=self.ana, unitate=self.c1, rol_evidenta=self.manager)
        self.client.login(username="ana", password=PAROLA)

    def post_user(self, user, unitate, rol):
        return self.client.post(
            f"/administrare/acces/?unitate={unitate.id}",
            {"tip": "utilizator", "u-user": user.id, "u-rol_evidenta": rol.id},
        )

    def test_pagina_unitatii_are_butonul_acces_si_meniul_nu(self):
        r = self.client.get(f"/unitati/{self.c1.id}/")
        self.assertContains(r, f"/administrare/acces/?unitate={self.c1.id}")
        self.assertNotContains(r, "ADMINISTRARE")  # meniul de administrare doar pentru Admin
        r = self.client.get("/administrare/acces/")
        self.assertEqual(r.context["unitate"], self.c1)  # pornește de la unitatea lui

    def test_poate_da_un_rol_cu_mai_putine_drepturi_pe_unitatea_lui(self):
        r = self.post_user(self.dan, self.c1, self.doar_adauga)
        self.assertEqual(r.status_code, 302)
        self.assertTrue(drepturi(self.dan, self.c1).adauga)

    def test_nu_poate_da_mai_mult_decat_are(self):
        r = self.post_user(self.dan, self.c1, self.rol("SUPERIOR"))  # are ștergere, notificări...
        self.assertEqual(r.status_code, 200)
        self.assertFalse(AccesUnitate.objects.filter(user=self.dan).exists())

    def test_nu_poate_lucra_pe_alta_unitate_si_nici_pe_el_insusi(self):
        r = self.post_user(self.dan, self.c2, self.doar_adauga)
        self.assertEqual(r.status_code, 403)
        self.assertFalse(AccesUnitate.objects.filter(user=self.dan).exists())
        r = self.post_user(self.ana, self.c1, self.doar_adauga)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(AccesUnitate.objects.get(user=self.ana).rol_evidenta, self.manager)
        acces = AccesUnitate.objects.get(user=self.ana)
        r = self.client.post(f"/administrare/acces/?unitate={self.c1.id}", {"sterge_utilizator": acces.id})
        self.assertEqual(r.status_code, 403)

    def test_paginile_de_administrare_doar_pentru_admin(self):
        for url in (
            "/administrare/roluri/",
            "/administrare/roluri/nou/",
            "/administrare/grupuri-evidenta/",
            "/administrare/grupuri-evidenta/nou/",
            "/administrare/utilizatori/",
            "/administrare/setari/",
            "/administrare/grupuri/",
        ):
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.client.login(username="dan", password=PAROLA)
        self.assertEqual(self.client.get("/administrare/acces/").status_code, 403)

    def test_administratorul_creeaza_rol_si_grup(self):
        User.objects.create_superuser("admin", "admin@ex.test", PAROLA)
        self.client.login(username="admin", password=PAROLA)
        r = self.client.post(
            "/administrare/roluri/nou/",
            {"nume": "Adăugare persoane", "poate_adauga": "on", "primeste_notificari": "on"},
        )
        self.assertEqual(r.status_code, 302)
        rol = RolEvidenta.objects.get(nume="Adăugare persoane")
        r = self.client.post(
            "/administrare/grupuri-evidenta/nou/",
            {"nume": "Compania 1", "activ": "on", "membri": [self.dan.id]},
        )
        self.assertEqual(r.status_code, 302)
        grup = GrupEvidenta.objects.get(nume="Compania 1")
        r = self.client.post(
            f"/administrare/acces/?unitate={self.c1.id}", {"tip": "grup", "g-grup": grup.id, "g-rol": rol.id}
        )
        self.assertEqual(r.status_code, 302)
        self.assertTrue(drepturi(self.dan, self.c1).adauga)
        self.assertTrue(NotificareExpirare.objects.filter(user=self.dan, status="PENDING").exists())
        # pagina subunității arată accesul moștenit
        sub = UnitateMilitara.objects.create(denumire="Pluton 1", parinte=self.c1)
        r = self.client.get(f"/administrare/acces/?unitate={sub.id}")
        self.assertEqual([a.grup for a in r.context["mostenite_g"]], [grup])
        # rolul folosit nu se poate șterge; cel predefinit nici atât
        self.client.post("/administrare/roluri/", {"sterge_rol": rol.id})
        self.assertTrue(RolEvidenta.objects.filter(id=rol.id).exists())
        self.client.post("/administrare/roluri/", {"sterge_rol": self.rol("OPERATOR").id})
        self.assertTrue(RolEvidenta.objects.filter(cod="OPERATOR").exists())
        for url in (
            "/administrare/acces/",
            "/administrare/roluri/",
            f"/administrare/roluri/{rol.id}/",
            "/administrare/grupuri-evidenta/",
            f"/administrare/grupuri-evidenta/{grup.id}/",
        ):
            self.assertEqual(self.client.get(url).status_code, 200, url)


class ArboreTests(Baza):
    def test_unitatea_de_deasupra_apare_doar_ca_structura(self):
        AccesUnitate.objects.create(user=self.ana, unitate=self.c1, rol_evidenta=self.rol("VIZUALIZARE"))
        self.client.login(username="ana", password=PAROLA)
        r = self.client.get(f"/unitati/{self.c1.id}/")
        randuri = {row["unitate"].id: row for row in r.context["unitati_rows"]}
        self.assertTrue(randuri[self.centru.id]["doar_structura"])
        self.assertFalse(randuri[self.c1.id]["doar_structura"])
        self.assertNotIn(self.c2.id, randuri)  # unitățile vecine nu apar
        self.assertNotContains(r, f'href="/unitati/{self.centru.id}/"')
        self.assertEqual(self.client.get(f"/unitati/{self.centru.id}/").status_code, 404)


class MigrareRoluriTests(TestCase):
    def test_migrarea_0005_leaga_permisiunile_existente(self):
        unitate = UnitateMilitara.objects.create(denumire="UM")
        u = User.objects.create_user("vechi", "v@ex.test", PAROLA)
        acces = AccesUnitate.objects.create(user=u, unitate=unitate, rol="OPERATOR")
        AccesUnitate.objects.filter(id=acces.id).update(rol_evidenta=None)  # ca înainte de 1.2.0
        RolEvidenta.objects.all().delete()

        migrare = importlib.import_module("apps.clasificari.migrations.0005_roluri_grupuri_evidenta")

        class _Editor:
            pass

        _Editor.connection = connection
        migrare.aplica(registry, _Editor())

        acces.refresh_from_db()
        self.assertEqual(acces.rol_evidenta.cod, "OPERATOR")
        self.assertEqual(
            set(RolEvidenta.objects.values_list("cod", flat=True)), {"SUPERIOR", "OPERATOR", "VIZUALIZARE"}
        )


class PaginiTests(Baza):
    def setUp(self):
        super().setUp()
        AccesUnitate.objects.create(user=self.ana, unitate=self.centru, rol_evidenta=self.rol("SUPERIOR"))
        self.client.login(username="ana", password=PAROLA)

    def test_alegerea_intervalului_filtreaza_tabelul(self):
        r = self.client.get(f"/unitati/{self.centru.id}/", {"expirare": "7"})
        self.assertEqual((r.context["interval"], r.context["total_randuri"]), (7, 0))
        r = self.client.get(f"/unitati/{self.centru.id}/", {"expirare": "360"})
        self.assertEqual((r.context["interval"], r.context["total_randuri"]), (360, 1))

    def test_expirari_fara_titlul_dublat(self):
        r = self.client.get("/evidenta/expirari/")
        self.assertNotContains(r, "<h1>Expirări")
        self.assertContains(r, "Clasificări care expiră în")

    def test_profilul_imparte_datele_ca_evidenta(self):
        self.persoana.utilizator = self.ana
        self.persoana.save()
        r = self.client.get("/profil/")
        for titlu in ("Date personale", "Licență", "Certificat de atestare"):
            self.assertContains(r, titlu)
