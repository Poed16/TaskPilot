"""Setări aplicație > Conexiunea la SQL Server (scrisă în .env, cu test înainte)."""

import tempfile
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from apps.nucleu.testutils import parola_test

PAROLA = parola_test()
TESTEAZA = "apps.nucleu.conexiune_db.testeaza"


class ConexiuneDbTests(TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.cale_env = Path(self.dir.name) / ".env"
        self.parola_veche = parola_test()
        self.parola_noua = parola_test()
        self.cale_env.write_text(
            "# configurare\nSECRET_KEY=abc\nDB_HOST=vechi.local\nDB_PORT=1433\nDB_NAME=TaskPilot\n"
            f"DB_USER=app\nDB_PASSWORD={self.parola_veche}\nDB_DRIVER=ODBC Driver 18 for SQL Server\nDEBUG=0\n",
            encoding="utf-8",
        )
        self.override = override_settings(ENV_FILE=self.cale_env)
        self.override.enable()
        User.objects.create_superuser("admin", "admin@ex.test", PAROLA)
        self.client.login(username="admin", password=PAROLA)

    def tearDown(self):
        self.override.disable()
        self.dir.cleanup()

    def trimite(self, actiune, **valori):
        date = {
            "sectiune": "db",
            "actiune_db": actiune,
            "host": "srv-sql.local",
            "port": 1444,
            "nume": "TaskPilotNou",
            "utilizator": "app2",
            "driver": "ODBC Driver 18 for SQL Server",
            **valori,
        }
        return self.client.post("/administrare/setari/", date)

    def env(self):
        return dict(
            linie.split("=", 1)
            for linie in self.cale_env.read_text(encoding="utf-8").splitlines()
            if "=" in linie
        )

    def test_pagina_arata_conexiunea(self):
        r = self.client.get("/administrare/setari/")
        self.assertContains(r, "Conexiunea la SQL Server")
        self.assertEqual(r.context["form_db"]["host"].value(), "vechi.local")  # din fișier
        self.assertNotContains(r, self.parola_veche)

    def test_testarea_nu_scrie_nimic(self):
        with mock.patch(TESTEAZA, return_value=(True, "Conectat")):
            self.trimite("testeaza")
        self.assertEqual(self.env()["DB_HOST"], "vechi.local")

    def test_salvare_dupa_test_reusit_pastreaza_restul_fisierului(self):
        with mock.patch(TESTEAZA, return_value=(True, "Conectat")) as test:
            self.trimite("salveaza")
        conexiune = test.call_args[0][0]
        self.assertEqual(conexiune.parola, self.parola_veche)  # parola goală = cea actuală
        env = self.env()
        self.assertEqual(
            (env["DB_HOST"], env["DB_PORT"], env["DB_NAME"], env["DB_USER"], env["DB_PASSWORD"]),
            ("srv-sql.local", "1444", "TaskPilotNou", "app2", self.parola_veche),
        )
        self.assertEqual((env["SECRET_KEY"], env["DEBUG"]), ("abc", "0"))  # celelalte rânduri rămân
        self.assertIn("# configurare", self.cale_env.read_text(encoding="utf-8"))
        copii = list(Path(self.dir.name).glob(".env.bak-*"))
        self.assertEqual(len(copii), 1)
        self.assertIn("DB_HOST=vechi.local", copii[0].read_text(encoding="utf-8"))
        # pagina anunță că trebuie repornit
        self.assertContains(self.client.get("/administrare/setari/"), "repornește serviciile")

    def test_testul_esuat_nu_salveaza_decat_cu_bifa(self):
        with mock.patch(TESTEAZA, return_value=(False, "Login failed")):
            self.trimite("salveaza", parola=self.parola_noua)
        self.assertEqual(self.env()["DB_HOST"], "vechi.local")
        with mock.patch(TESTEAZA, return_value=(False, "Login failed")):
            self.trimite("salveaza", parola=self.parola_noua, salveaza_oricum="on")
        self.assertEqual(
            (self.env()["DB_HOST"], self.env()["DB_PASSWORD"]), ("srv-sql.local", self.parola_noua)
        )

    def test_doar_administratorul(self):
        User.objects.create_user("simplu", "s@ex.test", PAROLA)
        self.client.login(username="simplu", password=PAROLA)
        r = self.trimite("salveaza")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.env()["DB_HOST"], "vechi.local")
