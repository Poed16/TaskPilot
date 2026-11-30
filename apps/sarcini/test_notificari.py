"""Teste de regresie pentru logica mementourilor (sarcini)."""

from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.core.management import call_command
from django.db import OperationalError
from django.test import TestCase
from django.utils import timezone

from apps.nucleu.testutils import parola_test

from .models import Notification, Task, TaskGroup, TaskGroupMember, TaskGroupShare, TaskShare
from .utils import reschedule_notification

PAROLA = parola_test()
SEND_MAIL = "apps.sarcini.reminders.send_mail"


def ruleaza_worker():
    call_command("run_reminders", once=True, stdout=StringIO())


class MementouriTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user("alice", "alice@ex.test", PAROLA)
        self.bob = User.objects.create_user("bob", "bob@ex.test", PAROLA)

    def sarcina(self, minute=10, inainte=15, user=None):
        task = Task.objects.create(
            user=user or self.alice,
            title="T",
            due_at=timezone.now() + timedelta(minutes=minute),
            reminder_minutes=inainte,
        )
        reschedule_notification(task)
        return task

    def pending(self, task, user):
        return Notification.objects.filter(task=task, user=user, status="PENDING")

    def test_reincercarea_nu_duce_la_retrimitere_dupa_editare(self):
        task = self.sarcina()
        with mock.patch(SEND_MAIL, side_effect=OSError("smtp indisponibil")):
            ruleaza_worker()
        Notification.objects.filter(task=task, status="PENDING").update(send_at=timezone.now())
        ruleaza_worker()
        self.assertEqual(len(mail.outbox), 1)

        task.title = "T modificat"
        task.save()
        reschedule_notification(task)
        ruleaza_worker()
        self.assertEqual(len(mail.outbox), 1)

    def test_editarea_in_timpul_trimiterii_nu_dubleaza(self):
        task = self.sarcina()
        from django.core.mail import send_mail as trimite

        def editeaza_in_timp_ce_trimite(*args, **kwargs):
            reschedule_notification(task)
            return trimite(*args, **kwargs)

        with mock.patch(SEND_MAIL, side_effect=editeaza_in_timp_ce_trimite):
            ruleaza_worker()
        ruleaza_worker()
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            list(Notification.objects.filter(task=task).values_list("status", flat=True)), ["SENT"]
        )

    def test_mutarea_scadentei_programeaza_memento_nou(self):
        task = self.sarcina()
        ruleaza_worker()
        task.due_at = timezone.now() + timedelta(hours=3)
        task.save()
        reschedule_notification(task)
        self.assertEqual(self.pending(task, self.alice).count(), 1)

    def test_email_adaugat_ulterior_programeaza_mementoul(self):
        fara = User.objects.create_user("fara", "", PAROLA)
        task = self.sarcina(minute=120, user=fara)
        self.assertFalse(self.pending(task, fara).exists())
        fara.profile.email_to = "nou@ex.test"
        fara.profile.save()
        self.assertTrue(self.pending(task, fara).exists())

    def test_minutele_implicite_schimbate_reprogrameaza(self):
        task = Task.objects.create(user=self.alice, title="T", due_at=timezone.now() + timedelta(days=1))
        reschedule_notification(task)
        self.alice.profile.default_reminder_minutes = 120
        self.alice.profile.save()
        self.assertEqual(self.pending(task, self.alice).get().send_at, task.due_at - timedelta(minutes=120))

    def test_schimbarea_setarilor_nu_atinge_sarcinile_vechi(self):
        fara = User.objects.create_user("fara", "", PAROLA)
        veche = Task.objects.create(user=fara, title="Veche", due_at=timezone.now() - timedelta(days=30))
        fara.profile.email_to = "nou@ex.test"
        fara.profile.save()
        self.assertFalse(Notification.objects.filter(task=veche).exists())

    def test_stergerea_grupului_anuleaza_mementourile_membrilor(self):
        grup = TaskGroup.objects.create(name="G")
        TaskGroupMember.objects.create(group=grup, user=self.bob)
        task = Task.objects.create(user=self.alice, title="T", due_at=timezone.now() + timedelta(hours=10))
        TaskGroupShare.objects.create(task=task, group=grup)
        reschedule_notification(task)
        self.assertTrue(self.pending(task, self.bob).exists())
        grup.delete()
        self.assertFalse(self.pending(task, self.bob).exists())
        self.assertTrue(self.pending(task, self.alice).exists())

    def test_stergerea_unui_utilizator_cu_sarcini_partajate_in_grup(self):
        grup = TaskGroup.objects.create(name="G")
        TaskGroupMember.objects.create(group=grup, user=self.alice)
        TaskGroupMember.objects.create(group=grup, user=self.bob)
        task = Task.objects.create(user=self.alice, title="T", due_at=timezone.now() + timedelta(hours=10))
        TaskGroupShare.objects.create(task=task, group=grup)
        reschedule_notification(task)
        self.alice.delete()  # cascada nu trebuie să creeze mementouri pentru sarcina ștearsă
        self.assertFalse(Task.objects.filter(id=task.id).exists())
        self.assertFalse(Notification.objects.filter(task_id=task.id).exists())

    def test_contul_dezactivat_nu_mai_primeste_mementouri(self):
        task = Task.objects.create(user=self.alice, title="T", due_at=timezone.now() + timedelta(hours=10))
        TaskShare.objects.create(task=task, user=self.bob)
        reschedule_notification(task)
        self.assertTrue(self.pending(task, self.bob).exists())
        self.bob.is_active = False
        self.bob.save()
        self.assertFalse(self.pending(task, self.bob).exists())

    def test_rebuild_anuleaza_mementourile_sarcinilor_inchise(self):
        task = self.sarcina(minute=600)
        Task.objects.filter(id=task.id).update(status=Task.Status.DONE)  # fără reprogramare
        call_command("rebuild_all_reminders", stdout=StringIO())
        self.assertFalse(self.pending(task, self.alice).exists())

    def test_workerul_supravietuieste_erorilor_de_baza_de_date(self):
        with (
            mock.patch(
                "apps.sarcini.reminders.proceseaza_coada",
                side_effect=OperationalError("conexiune pierdută"),
            ),
            mock.patch("apps.nucleu.worker.time.sleep", side_effect=KeyboardInterrupt),
        ):
            out, err = StringIO(), StringIO()
            # Eroarea e jurnalizată, bucla ajunge la pauză (nu se oprește), iar oprirea
            # serviciului (Ctrl+C, simulat de pauză) închide worker-ul curat.
            call_command("run_reminders", stdout=out, stderr=err)
        self.assertIn("conexiune pierdută", err.getvalue())
        self.assertIn("Worker oprit", out.getvalue())
