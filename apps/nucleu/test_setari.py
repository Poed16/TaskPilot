"""Setări aplicație: serverul de email modificabil din aplicație (parola criptată) și valorile implicite."""

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings

from apps.nucleu.testutils import parola_test

from .email_backend import NTLMEmailBackend
from .models import SetariAplicatie, UnitateMilitara

PAROLA = parola_test()


class SetariAplicatieTests(TestCase):
    def setUp(self):
        self.parola_smtp = parola_test()
        self.admin = User.objects.create_superuser("admin", "admin@ex.test", PAROLA)
        self.client.login(username="admin", password=PAROLA)

    def salveaza(self, **valori):
        date = {
            "email_host": "mail.unitate.local",
            "email_port": 587,
            "email_use_tls": "on",
            "email_host_user": "UNITATE\\taskpilot",
            "default_from_email": "taskpilot@unitate.local",
            "email_timeout": 15,
            "zile_notificare_implicit": 45,
            "actiune": "salveaza",
        }
        date.update(valori)
        return self.client.post("/administrare/setari/", date)

    def test_doar_administratorul_global(self):
        User.objects.create_user("simplu", "s@ex.test", PAROLA)
        self.client.login(username="simplu", password=PAROLA)
        self.assertEqual(self.client.get("/administrare/setari/").status_code, 403)

    def test_salvare_parola_criptata_si_backend(self):
        self.assertEqual(self.client.get("/administrare/setari/").status_code, 200)
        r = self.salveaza(parola_noua=self.parola_smtp)
        self.assertEqual(r.status_code, 302)
        setari = SetariAplicatie.curente()
        self.assertNotIn(self.parola_smtp, setari.email_host_password)  # nu se păstrează în clar
        self.assertEqual(setari.parola(), self.parola_smtp)
        self.assertNotContains(self.client.get("/administrare/setari/"), self.parola_smtp)

        backend = NTLMEmailBackend()
        self.assertEqual(
            (
                backend.host,
                backend.port,
                backend.username,
                backend.password,
                backend.use_tls,
                backend.timeout,
            ),
            ("mail.unitate.local", 587, "UNITATE\\taskpilot", self.parola_smtp, True, 15),
        )

        # parola goală la o nouă salvare -> rămâne cea veche; bifa o șterge
        self.salveaza(email_port=25)
        self.assertEqual(SetariAplicatie.curente().parola(), self.parola_smtp)
        self.salveaza(sterge_parola="on")
        self.assertEqual(SetariAplicatie.curente().parola(), "")

    @override_settings(EMAIL_HOST="din-env.local", EMAIL_PORT=25)
    def test_fara_server_in_aplicatie_se_folosesc_setarile_din_env(self):
        backend = NTLMEmailBackend()
        self.assertEqual(backend.host, "din-env.local")

    def test_parola_ilizibila_dupa_schimbarea_cheii(self):
        self.salveaza(parola_noua=self.parola_smtp)
        with override_settings(SECRET_KEY="alta-cheie-complet-diferita-pentru-test-0123456789"):
            self.assertIsNone(SetariAplicatie.curente().parola())
            with self.assertRaisesMessage(Exception, "SECRET_KEY"):
                NTLMEmailBackend()

    def test_tls_si_ssl_nu_impreuna(self):
        r = self.salveaza(email_use_ssl="on")
        self.assertEqual(r.status_code, 200)
        self.assertIn("email_use_ssl", r.context["form"].errors)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_email_de_test(self):
        r = self.salveaza(actiune="test")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["admin@ex.test"])

    def test_persoanele_noi_pornesc_cu_zilele_implicite(self):
        self.salveaza()
        unitate = UnitateMilitara.objects.create(denumire="UM")
        r = self.client.get(f"/unitati/{unitate.id}/personal/adauga/")
        self.assertEqual(r.context["form"]["zile_notificare_expirare"].value(), 45)
