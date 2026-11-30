"""Autentificarea cu contul de domeniu, cu un controler de domeniu simulat (ldap3 MOCK_SYNC)."""

from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from ldap3 import MOCK_SYNC, OFFLINE_AD_2012_R2, Connection, Server
from ldap3.core.exceptions import LDAPSocketOpenError

from apps.jurnal.models import Activitate
from apps.nucleu import active_directory as ad
from apps.nucleu.testutils import parola_test

PAROLA_AD = parola_test()
PAROLA_LOCALA = parola_test() + "-locala"
BAZA = "DC=domain,DC=local"
LEGARI = []  # cu ce nume s-a legat fiecare conexiune simulată

CONTURI = {
    # sAMAccountName: (DN, atribute)
    "ion.popescu": (
        f"CN=Popescu Ion,OU=Utilizatori,{BAZA}",
        {"givenName": "Ion", "sn": "POPESCU", "mail": "ion.popescu@domain.local", "userAccountControl": 512},
    ),
    "dezactivat": (f"CN=Dezactivat,OU=Utilizatori,{BAZA}", {"givenName": "Cont", "userAccountControl": 514}),
    "admin": (f"CN=Admin Domeniu,OU=Utilizatori,{BAZA}", {"userAccountControl": 512}),
}


def conexiune_simulata(legare, parola, gazda=None):
    """Ca ad._conexiune, dar cu un controler în memorie: legarea (nume@sufix) se face pe DN-ul contului."""
    LEGARI.append(legare)
    server = Server("dc1.domain.local", get_info=OFFLINE_AD_2012_R2)
    utilizator = legare.split("@")[0]
    dn = CONTURI.get(utilizator, (f"CN={utilizator},{BAZA}",))[0]
    conexiune = Connection(
        server, user=dn, password=parola, client_strategy=MOCK_SYNC, raise_exceptions=False
    )
    for sam, (dn_cont, atribute) in CONTURI.items():
        conexiune.strategy.add_entry(
            dn_cont,
            {
                "objectClass": ["top", "person", "organizationalPerson", "user"],
                "objectCategory": "person",
                "sAMAccountName": sam,
                "userPrincipalName": f"{sam}@exemplu.ro",
                "userPassword": PAROLA_AD,
                **atribute,
            },
        )
    return conexiune


SETARI_AD = {
    "AD_ACTIV": True,
    "AD_DOMENIU": "domain.local",
    "AD_SUFIXE_UPN": ["exemplu.ro"],
    "AD_SERVERE": ["dc1.domain.local", "dc2.domain.local"],
    "AD_SSL": True,
    "AD_PORT": 636,
    "AD_VERIFICA_CERTIFICAT": True,
    "AD_TIMEOUT": 2,
}


@override_settings(**SETARI_AD)
@mock.patch("apps.nucleu.active_directory._conexiune", conexiune_simulata)
class AutentificareADTests(TestCase):
    def autentifica(self, utilizator, parola):
        return self.client.post("/autentificare/", {"username": utilizator, "password": parola})

    def test_prima_autentificare_creeaza_contul(self):
        r = self.autentifica("ion.popescu", PAROLA_AD)
        self.assertRedirects(r, "/panou/", fetch_redirect_response=False)
        user = User.objects.get(username="ion.popescu")
        self.assertEqual(
            (user.first_name, user.last_name, user.email), ("Ion", "POPESCU", "ion.popescu@domain.local")
        )
        self.assertFalse(user.has_usable_password())  # doar parola de domeniu
        self.assertEqual(user.profile.email_to, "ion.popescu@domain.local")
        self.assertTrue(Activitate.objects.filter(obiect="Contul ion.popescu").exists())
        # a doua oară: același cont, nu altul
        self.client.logout()
        self.autentifica("DOMAIN\\Ion.Popescu", PAROLA_AD)
        self.assertEqual(User.objects.filter(username__iexact="ion.popescu").count(), 1)

    def test_contul_local_cu_acelasi_nume_merge_cu_ambele_parole(self):
        user = User.objects.create_user("Ion.Popescu", "", PAROLA_LOCALA, first_name="Nelu")
        self.assertRedirects(
            self.autentifica("ion.popescu@domain.local", PAROLA_AD), "/panou/", fetch_redirect_response=False
        )
        self.client.logout()
        self.assertRedirects(
            self.autentifica("Ion.Popescu", PAROLA_LOCALA), "/panou/", fetch_redirect_response=False
        )
        user.refresh_from_db()
        # din AD se completează doar câmpurile goale
        self.assertEqual(
            (user.first_name, user.last_name, user.email), ("Nelu", "POPESCU", "ion.popescu@domain.local")
        )
        self.assertEqual(User.objects.count(), 1)

    def test_parola_gresita_sau_goala_nu_intra(self):
        r = self.autentifica("ion.popescu", PAROLA_AD + "x")
        self.assertContains(r, "Utilizator sau parolă incorecte.")
        self.assertFalse(User.objects.exists())
        # parola goală ar fi o legare anonimă, acceptată de AD: nu trebuie să conteze ca parolă bună
        self.assertIsNone(ad.verifica("ion.popescu", "").cont)
        self.assertIsNone(ad.ActiveDirectoryBackend().authenticate(None, username="ion.popescu", password=""))

    def test_cont_dezactivat_in_ad(self):
        r = self.autentifica("dezactivat", PAROLA_AD)
        self.assertContains(r, "dezactivat")
        self.assertFalse(User.objects.exists())

    def test_superuserul_cu_parola_locala_ramane_doar_local(self):
        User.objects.create_superuser("admin", "", PAROLA_LOCALA)
        self.assertContains(self.autentifica("admin", PAROLA_AD), "doar cu parola locală")
        self.assertRedirects(
            self.autentifica("admin", PAROLA_LOCALA), "/panou/", fetch_redirect_response=False
        )

    def test_contul_venit_din_domeniu_facut_superuser_intra_in_continuare(self):
        self.autentifica("ion.popescu@exemplu.ro", PAROLA_AD)
        user = User.objects.get(username="ion.popescu@exemplu.ro")
        user.is_superuser = user.is_staff = True  # ca din /admin/
        user.save()
        self.client.logout()
        r = self.autentifica("ion.popescu@exemplu.ro", PAROLA_AD)
        self.assertRedirects(r, "/panou/", fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_contul_inactiv_in_taskpilot_nu_intra(self):
        User.objects.create_user("ion.popescu", "", None, is_active=False)
        self.assertContains(self.autentifica("ion.popescu", PAROLA_AD), "incorecte")

    def test_motivul_dat_de_controler_ajunge_la_utilizator(self):
        mesaj = "80090308: LdapErr: DSID-0C09044E, comment: AcceptSecurityContext error, data 775, v4563"
        refuzata = mock.Mock(**{"bind.return_value": False, "result": {"result": 49, "message": mesaj}})
        with mock.patch("apps.nucleu.active_directory._conexiune", return_value=refuzata):
            r = self.autentifica("ion.popescu", PAROLA_AD)
        self.assertContains(r, "blocat")

    def test_controlerul_nu_raspunde_conturile_locale_merg(self):
        User.objects.create_user("local", "", PAROLA_LOCALA)
        with mock.patch.object(Connection, "bind", side_effect=LDAPSocketOpenError("timeout")) as bind:
            r = self.autentifica("ion.popescu", PAROLA_AD)
            self.assertContains(r, "Controlerul de domeniu nu răspunde")
            self.assertEqual(bind.call_count, 2)  # au fost încercate ambele controlere
            self.assertRedirects(
                self.autentifica("local", PAROLA_LOCALA), "/panou/", fetch_redirect_response=False
            )

    def test_pagina_de_autentificare_mentioneaza_domeniul(self):
        self.assertContains(self.client.get("/autentificare/"), "contul de domeniu (ex. nume@exemplu.ro)")

    def test_cu_sufixul_upn(self):
        LEGARI.clear()
        r = self.autentifica("Ion.Popescu@EXEMPLU.RO", PAROLA_AD)
        self.assertRedirects(r, "/panou/", fetch_redirect_response=False)
        self.assertEqual(LEGARI, ["ion.popescu@exemplu.ro"])  # legarea cu UPN-ul scris
        # contul nou primește numele scris, ca cele existente („andrei.stan2@exemplu.ro”)
        self.assertTrue(User.objects.filter(username="ion.popescu@exemplu.ro").exists())
        self.assertEqual(User.objects.get().email, "ion.popescu@domain.local")

    def test_conturile_existente_cu_si_fara_sufix(self):
        cu_sufix = User.objects.create_user("ion.popescu@exemplu.ro", "", PAROLA_LOCALA)
        self.autentifica("ion.popescu@exemplu.ro", PAROLA_AD)
        self.assertEqual(int(self.client.session["_auth_user_id"]), cu_sufix.pk)
        self.client.logout()
        cu_sufix.delete()
        fara_sufix = User.objects.create_user("ion.popescu", "", PAROLA_LOCALA)
        self.autentifica("ion.popescu@exemplu.ro", PAROLA_AD)
        self.assertEqual(int(self.client.session["_auth_user_id"]), fara_sufix.pk)
        self.assertEqual(User.objects.count(), 1)

    def test_alt_sufix_nu_ajunge_la_controler(self):
        LEGARI.clear()
        self.assertContains(self.autentifica("ion.popescu@alt.ro", PAROLA_AD), "incorecte")
        self.assertEqual(LEGARI, [])


class AutentificareADOpritaTests(TestCase):
    @override_settings(**{**SETARI_AD, "AD_ACTIV": False})
    @mock.patch("apps.nucleu.active_directory._conexiune", conexiune_simulata)
    def test_fara_ad_activ_parola_de_domeniu_nu_conteaza(self):
        r = self.client.post("/autentificare/", {"username": "ion.popescu", "password": PAROLA_AD})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.exists())
        self.assertNotContains(self.client.get("/autentificare/"), "contul de domeniu")


@override_settings(**SETARI_AD)
class NumeContTests(TestCase):
    def test_formele_numelui(self):
        self.assertEqual(ad.nume_cont("DOMAIN\\Ion.Popescu"), "ion.popescu")
        self.assertEqual(ad.nume_cont("ion.popescu@DOMAIN.local"), "ion.popescu")
        self.assertEqual(ad.nume_cont(" ion.popescu "), "ion.popescu")
        self.assertEqual(ad.nume_cont("ion.popescu@alt.domeniu"), "")  # alt domeniu
        ident = ad.identitate("Ion.Popescu@EXEMPLU.ro")
        self.assertEqual(
            (ident.nume, ident.upn, ident.cu_sufix), ("ion.popescu", "ion.popescu@exemplu.ro", True)
        )
        self.assertEqual(ad.identitate("ion.popescu").upn, "ion.popescu@domain.local")
        self.assertEqual(ad.sufixe(), ["exemplu.ro", "domain.local"])
        self.assertEqual(ad.nume_cont("*)(sAMAccountName=*"), "")  # caractere de filtru LDAP
        self.assertEqual(ad.dn_domeniu(), "DC=domain,DC=local")


@override_settings(**SETARI_AD)
@mock.patch("apps.nucleu.active_directory._conexiune", conexiune_simulata)
class ComandaTestADTests(TestCase):
    def ruleaza(self, utilizator, parola):
        iesire = StringIO()
        with (
            mock.patch("getpass.getpass", return_value=parola),
            mock.patch("apps.nucleu.management.commands.test_ad.Command._server", return_value=True),
        ):
            call_command("test_ad", utilizator, stdout=iesire)
        return iesire.getvalue()

    def test_cont_nou_si_cont_existent(self):
        self.assertIn(
            "se creează contul „ion.popescu@exemplu.ro”", self.ruleaza("ion.popescu@exemplu.ro", PAROLA_AD)
        )
        User.objects.create_user("ion.popescu", "", None)
        self.assertIn("Se folosește contul existent", self.ruleaza("ion.popescu", PAROLA_AD))
        self.assertFalse(User.objects.filter(username="admin").exists())  # comanda nu creează nimic

    def test_parola_gresita(self):
        self.assertIn("Parola sau contul nu sunt corecte", self.ruleaza("ion.popescu", PAROLA_AD + "x"))


@override_settings(**SETARI_AD)
@mock.patch("apps.nucleu.active_directory._conexiune", conexiune_simulata)
class ConversieConturiTests(TestCase):
    """Conturile locale cu corespondent în AD devin conturi de domeniu, fără să-și piardă datele."""

    def setUp(self):
        from apps.sarcini.models import Task, TaskShare

        self.maria = User.objects.create_superuser("ion.popescu", "", PAROLA_LOCALA)  # ca maria.ionescu
        self.local = User.objects.create_user("local.only", "", PAROLA_LOCALA)
        self.dezactivat = User.objects.create_user("dezactivat", "", PAROLA_LOCALA)
        self.rezerva = User.objects.create_superuser("rezerva", "", PAROLA_LOCALA)  # nu e în AD
        self.task = Task.objects.create(user=self.maria, title="Sarcina Ariannei")
        self.partajata = Task.objects.create(user=self.local, title="Partajată cu ea")
        TaskShare.objects.create(task=self.partajata, user=self.maria)

    def ruleaza(self, *argumente):
        iesire = StringIO()
        with mock.patch("getpass.getpass", return_value=PAROLA_AD):
            call_command(
                "converteste_conturi_ad", "--cont", "ion.popescu@exemplu.ro", *argumente, stdout=iesire
            )
        return iesire.getvalue()

    def test_fara_aplica_nu_schimba_nimic(self):
        iesire = self.ruleaza()
        self.assertIn("ion.popescu@exemplu.ro", iesire)
        self.assertIn("Nu s-a schimbat nimic", iesire)
        self.maria.refresh_from_db()
        self.assertEqual(self.maria.username, "ion.popescu")
        self.assertTrue(self.maria.has_usable_password())

    def test_transformarea_pastreaza_contul_si_datele(self):
        from apps.sarcini.views import visible_tasks_queryset

        iesire = self.ruleaza("--aplica")
        self.assertIn("Transformate: 1", iesire)
        self.maria.refresh_from_db()
        self.assertEqual(self.maria.username, "ion.popescu@exemplu.ro")  # același cont (același id)
        self.assertFalse(self.maria.has_usable_password())
        self.assertTrue(self.maria.is_superuser)
        self.assertEqual((self.maria.first_name, self.maria.email), ("Ion", "ion.popescu@domain.local"))
        self.assertEqual(
            set(visible_tasks_queryset(self.maria).values_list("id", flat=True)),
            {self.task.id, self.partajata.id},
        )
        # cele fără corespondent activ în AD rămân locale
        self.local.refresh_from_db()
        self.dezactivat.refresh_from_db()
        self.assertTrue(self.local.has_usable_password() and self.dezactivat.has_usable_password())
        self.assertIn("dezactivat în AD", iesire)
        # de acum intră cu domeniul, ca administrator; parola locală veche nu mai merge
        r = self.client.post("/autentificare/", {"username": "ion.popescu@exemplu.ro", "password": PAROLA_AD})
        self.assertRedirects(r, "/panou/", fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.maria.pk)
        self.client.logout()
        r = self.client.post("/autentificare/", {"username": "ion.popescu", "password": PAROLA_LOCALA})
        self.assertEqual(r.status_code, 200)

    def test_ramane_mereu_un_administrator_local(self):
        self.rezerva.delete()
        with self.assertRaisesMessage(CommandError, "niciun superuser cu parolă locală"):
            self.ruleaza("--aplica")
        self.maria.refresh_from_db()
        self.assertTrue(self.maria.has_usable_password())
        self.assertIn("Transformate: 1", self.ruleaza("--aplica", "--fara-cont-local"))

    def test_numele_de_domeniu_ocupat_de_alt_cont(self):
        alt = User.objects.create_user("ion.popescu@exemplu.ro", "", None)
        alt.set_unusable_password()
        alt.save()
        iesire = self.ruleaza("--aplica")
        self.assertIn("este deja al altui cont TaskPilot", iesire)
        self.maria.refresh_from_db()
        self.assertEqual(self.maria.username, "ion.popescu")
