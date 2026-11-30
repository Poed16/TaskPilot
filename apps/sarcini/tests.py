from io import StringIO

from django.contrib.auth.models import User
from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.nucleu.testutils import parola_test

from .models import Notification, Task

PAROLA = parola_test()


class SarciniTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user("alice", "alice@ex.test", PAROLA)
        self.bob = User.objects.create_user("bob", "bob@ex.test", PAROLA)
        self.client.login(username="alice", password=PAROLA)

    def _ruleaza_worker(self):
        call_command("run_reminders", once=True, stdout=StringIO())

    def test_paginile_modulului(self):
        for url in [
            "/calendar/",
            "/calendar/2026/10/",
            "/calendar/2026/10/31/",
            "/sarcini/",
            "/sarcini-comune/",
            "/sarcini/adauga/",
            "/mementouri/",
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_date_invalide_in_calendar_dau_404(self):
        self.assertEqual(self.client.get("/calendar/2026/13/").status_code, 404)
        self.assertEqual(self.client.get("/calendar/2026/2/30/").status_code, 404)

    def test_mementourile_nu_se_retrimit(self):
        due = timezone.localtime() + timezone.timedelta(minutes=5)
        date_sarcina = {
            "title": "T1",
            "description": "d",
            "due_at": due.strftime("%Y-%m-%dT%H:%M"),
            "reminder_minutes": "15",
            "status": "OPEN",
        }
        self.client.post("/sarcini/adauga/", date_sarcina)
        task = Task.objects.get(title="T1")
        self._ruleaza_worker()
        self.assertEqual(len(mail.outbox), 1)

        self.client.post(f"/sarcini/{task.id}/partajare/", {"username": "bob"})
        self.assertEqual(len(mail.outbox), 2)  # anunțul de partajare către bob
        self.assertIn("a partajat cu tine", mail.outbox[1].subject)
        self._ruleaza_worker()
        self.assertEqual(len(mail.outbox), 3)  # mementoul: doar bob e nou

        self.client.post(f"/sarcini/{task.id}/", {**date_sarcina, "title": "T1 modificat"})
        self._ruleaza_worker()
        self.assertEqual(len(mail.outbox), 3)  # editarea nu retrimite

        mai_tarziu = due + timezone.timedelta(hours=2)
        self.client.post(
            f"/sarcini/{task.id}/", {**date_sarcina, "due_at": mai_tarziu.strftime("%Y-%m-%dT%H:%M")}
        )
        self.assertEqual(Notification.objects.filter(task=task, status="PENDING").count(), 2)
