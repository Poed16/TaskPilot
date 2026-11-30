"""
Fluxul complet al sarcinilor, cap-coadă: creare, editare, partajare (utilizatori și
grupuri), drepturile colaboratorilor, mementourile și emailurile trimise de worker.
"""

import secrets
from datetime import timedelta
from io import StringIO

from django.contrib.auth.models import User
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.nucleu.testutils import parola_test

from .models import Notification, Task, TaskGroup, TaskGroupMember, TaskGroupShare, TaskShare

PAROLA = parola_test()
LOCMEM = "django.core.mail.backends.locmem.EmailBackend"


def local(dt):
    """Valoarea trimisă de <input type="datetime-local">."""
    return timezone.localtime(dt).strftime("%Y-%m-%dT%H:%M")


def worker():
    call_command("run_workers", once=True, stdout=StringIO())


@override_settings(EMAIL_BACKEND=LOCMEM)
class FluxSarciniTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", "owner@ex.test", PAROLA)
        self.colab = User.objects.create_user("colab", "colab@ex.test", PAROLA)
        self.altul = User.objects.create_user("altul", "altul@ex.test", PAROLA)
        # aici se numără doar mementourile și emailul către owner; anunțul de partajare are testele lui
        from apps.nucleu.models import UserProfile

        UserProfile.objects.update(notifica_partajare=False)
        self.scadenta = (timezone.now() + timedelta(days=3)).replace(second=0, microsecond=0)
        self.client.login(username="owner", password=PAROLA)

    def creeaza(self, **extra):
        date = {
            "title": "Raport lunar",
            "description": "Detalii",
            "start_at": local(self.scadenta - timedelta(hours=2)),
            "due_at": local(self.scadenta),
            "reminder_minutes": "30",
            "status": "OPEN",
            **extra,
        }
        r = self.client.post("/sarcini/adauga/", date)
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        return Task.objects.latest("id")

    def pending(self, task, user=None):
        qs = Notification.objects.filter(task=task, status="PENDING")
        return qs.filter(user=user) if user else qs

    # ---------------------------------------------------------------- creare și editare

    def test_creare_programeaza_mementoul(self):
        task = self.creeaza()
        self.assertEqual(task.user, self.owner)
        self.assertEqual(task.due_at, self.scadenta)
        n = self.pending(task).get()
        self.assertEqual((n.user, n.send_at), (self.owner, self.scadenta - timedelta(minutes=30)))

    def test_editarea_pastreaza_datele_afisate_in_formular(self):
        """Regresie: formatul românesc lăsa câmpurile goale în browser, iar salvarea ștergea scadența."""
        task = self.creeaza()
        form = self.client.get(f"/sarcini/{task.id}/").context["form"]
        html = str(form["due_at"])
        self.assertIn(f'value="{local(self.scadenta)}"', html)
        # trimitem exact ce afișează formularul, schimbând doar titlul
        r = self.client.post(
            f"/sarcini/{task.id}/",
            {
                "title": "Titlu nou",
                "description": "Detalii",
                "start_at": local(task.start_at),
                "due_at": local(task.due_at),
                "reminder_minutes": "30",
                "status": "OPEN",
            },
        )
        self.assertEqual(r.status_code, 302)
        task.refresh_from_db()
        self.assertEqual((task.title, task.due_at), ("Titlu nou", self.scadenta))
        self.assertTrue(self.pending(task).exists())

    def test_data_din_calendar_completeaza_scadenta(self):
        r = self.client.get("/sarcini/adauga/", {"date": "2027-03-15"})
        self.assertIn('value="2027-03-15T09:00"', str(r.context["form"]["due_at"]))
        r = self.client.get("/sarcini/adauga/", {"date": "nu-e-data"})
        self.assertEqual(r.status_code, 200)

    def test_inceputul_dupa_scadenta_este_refuzat(self):
        r = self.client.post(
            "/sarcini/adauga/",
            {
                "title": "X",
                "start_at": local(self.scadenta + timedelta(hours=1)),
                "due_at": local(self.scadenta),
                "status": "OPEN",
            },
        )
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Data de început nu poate fi după scadență")

    def test_fara_scadenta_sau_cu_scadenta_trecuta_nu_se_trimite_memento(self):
        fara = self.creeaza(due_at="", start_at="")
        self.assertFalse(Notification.objects.filter(task=fara).exists())
        trecuta = self.creeaza(due_at=local(timezone.now() - timedelta(days=1)), start_at="")
        self.assertFalse(Notification.objects.filter(task=trecuta).exists())

    def test_finalizarea_anuleaza_mementoul(self):
        task = self.creeaza()
        self.client.post(
            f"/sarcini/{task.id}/",
            {"title": task.title, "due_at": local(task.due_at), "reminder_minutes": "30", "status": "DONE"},
        )
        self.assertFalse(self.pending(task).exists())

    def test_stergerea(self):
        task = self.creeaza()
        self.client.post(f"/sarcini/{task.id}/sterge/")
        self.assertFalse(Task.objects.filter(id=task.id).exists())
        self.assertFalse(Notification.objects.filter(task_id=task.id).exists())

    # ---------------------------------------------------------------- partajare cu utilizatori

    def test_partajare_cu_utilizator_si_drepturile_colaboratorului(self):
        task = self.creeaza()
        r = self.client.post(
            f"/sarcini/{task.id}/partajare/", {"username": "COLAB"}
        )  # nu contează majusculele
        self.assertEqual(r.status_code, 302)
        self.assertTrue(TaskShare.objects.filter(task=task, user=self.colab).exists())
        self.assertTrue(self.pending(task, self.colab).exists())

        # listele owner-ului: sarcina partajată e la „comune”, nu și la „ale mele”
        r = self.client.get("/sarcini/")
        self.assertNotIn(task, r.context["mine_tasks"])
        self.assertIn(task, r.context["common_tasks"])
        self.assertContains(r, f"/sarcini/{task.id}/sterge/")  # owner-ul o poate șterge din „comune”

        # colaboratorul: vede sarcina, schimbă doar starea; nu partajează și nu șterge
        self.client.login(username="colab", password=PAROLA)
        r = self.client.get(f"/sarcini/{task.id}/")
        self.assertTemplateUsed(r, "sarcini/tasks/form_status.html")
        self.assertEqual(self.client.get(f"/sarcini/{task.id}/partajare/").status_code, 404)
        self.assertEqual(self.client.get(f"/sarcini/{task.id}/sterge/").status_code, 404)
        self.client.post(f"/sarcini/{task.id}/", {"status": "DONE", "title": "Încercare de schimbare"})
        task.refresh_from_db()
        self.assertEqual((task.status, task.title), ("DONE", "Raport lunar"))

        # owner-ul primește email despre schimbarea stării
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["owner@ex.test"])
        self.assertIn("colab", mail.outbox[0].body)
        self.assertIn("Finalizat", mail.outbox[0].body)
        self.assertFalse(self.pending(task).exists())  # finalizată -> fără mementouri

    def test_eliminarea_partajarii(self):
        task = self.creeaza()
        self.client.post(f"/sarcini/{task.id}/partajare/", {"username": "colab"})
        self.client.post(f"/sarcini/{task.id}/partajare/", {"remove_user_id": self.colab.id})
        self.assertFalse(self.pending(task, self.colab).exists())
        self.client.login(username="colab", password=PAROLA)
        self.assertEqual(self.client.get(f"/sarcini/{task.id}/").status_code, 404)

    def test_partajari_refuzate(self):
        task = self.creeaza()
        self.altul.is_active = False
        self.altul.save()
        for nume in ("owner", "altul", "nu-exista"):
            self.client.post(f"/sarcini/{task.id}/partajare/", {"username": nume})
        self.assertFalse(TaskShare.objects.filter(task=task).exists())
        # străinul nu vede sarcina
        self.client.login(username="colab", password=PAROLA)
        self.assertEqual(self.client.get(f"/sarcini/{task.id}/").status_code, 404)

    def test_colaboratorul_primeste_mementoul_dupa_setarea_lui(self):
        task = self.creeaza(reminder_minutes="")
        self.colab.profile.default_reminder_minutes = 120
        self.colab.profile.save()
        self.client.post(f"/sarcini/{task.id}/partajare/", {"username": "colab"})
        self.assertEqual(self.pending(task, self.owner).get().send_at, self.scadenta - timedelta(minutes=15))
        self.assertEqual(self.pending(task, self.colab).get().send_at, self.scadenta - timedelta(minutes=120))

    # ---------------------------------------------------------------- partajare cu grupuri

    def test_partajare_cu_grup(self):
        grup = TaskGroup.objects.create(name="Echipa")
        TaskGroupMember.objects.create(group=grup, user=self.colab)
        task = self.creeaza()
        self.client.post(f"/sarcini/{task.id}/partajare/", {"group": grup.id})
        self.assertTrue(TaskGroupShare.objects.filter(task=task, group=grup).exists())
        self.assertTrue(self.pending(task, self.colab).exists())

        # doar în „comune” (înainte apărea și la „ale mele”)
        r = self.client.get("/sarcini/")
        self.assertNotIn(task, r.context["mine_tasks"])
        self.assertIn(task, r.context["common_tasks"])

        # membru nou -> primește; membru scos -> nu mai primește
        TaskGroupMember.objects.create(group=grup, user=self.altul)
        self.assertTrue(self.pending(task, self.altul).exists())
        TaskGroupMember.objects.filter(group=grup, user=self.altul).delete()
        self.assertFalse(self.pending(task, self.altul).exists())

        # grup dezactivat -> fără acces și fără mementouri
        User.objects.create_superuser("admin", "admin@ex.test", PAROLA)
        self.client.login(username="admin", password=PAROLA)
        self.client.post(
            f"/administrare/grupuri/{grup.id}/", {"save_group": "1", "name": "Echipa", "description": ""}
        )
        self.assertFalse(self.pending(task, self.colab).exists())
        self.client.login(username="colab", password=PAROLA)
        self.assertEqual(self.client.get(f"/sarcini/{task.id}/").status_code, 404)

    def test_grup_dezactivat_din_admin_reprogrameaza(self):
        grup = TaskGroup.objects.create(name="Echipa")
        TaskGroupMember.objects.create(group=grup, user=self.colab)
        task = self.creeaza()
        self.client.post(f"/sarcini/{task.id}/partajare/", {"group": grup.id})
        User.objects.create_superuser("admin", "admin@ex.test", PAROLA)
        self.client.login(username="admin", password=PAROLA)
        r = self.client.post(
            f"/admin/taskapp/taskgroup/{grup.id}/change/", {"name": "Echipa", "description": ""}
        )
        self.assertEqual(r.status_code, 302)
        self.assertFalse(self.pending(task, self.colab).exists())

    # ---------------------------------------------------------------- emailuri trimise de worker

    def test_workerul_trimite_mementourile_o_singura_data(self):
        task = self.creeaza()
        self.client.post(f"/sarcini/{task.id}/partajare/", {"username": "colab"})
        Notification.objects.filter(task=task).update(send_at=timezone.now() - timedelta(minutes=1))
        worker()
        destinatari = sorted(m.to[0] for m in mail.outbox)
        self.assertEqual(destinatari, ["colab@ex.test", "owner@ex.test"])
        self.assertIn("Raport lunar", mail.outbox[0].subject)
        self.assertIn(timezone.localtime(self.scadenta).strftime("%d.%m.%Y %H:%M"), mail.outbox[0].body)
        trimise = Notification.objects.filter(task=task, status="SENT").values_list(
            "user__username", flat=True
        )
        self.assertEqual(sorted(trimise), ["colab", "owner"])
        self.assertFalse(Notification.objects.filter(task=task, status="PENDING").exists())

        # editarea după trimitere nu retrimite
        self.client.post(
            f"/sarcini/{task.id}/",
            {"title": "Alt titlu", "due_at": local(task.due_at), "reminder_minutes": "30", "status": "OPEN"},
        )
        worker()
        self.assertEqual(len(mail.outbox), 2)

    def test_sablonul_personal_al_emailului(self):
        self.owner.profile.email_subject_template = "Atenție {title}"
        self.owner.profile.email_body_template = "Salut {username}, termen {due_at}. {necunoscut}"
        self.owner.profile.save()
        task = self.creeaza()
        Notification.objects.filter(task=task).update(send_at=timezone.now())
        worker()
        self.assertEqual(mail.outbox[0].subject, "Atenție Raport lunar")
        self.assertIn("Salut owner", mail.outbox[0].body)
        self.assertIn("{necunoscut}", mail.outbox[0].body)  # câmp necunoscut: rămâne așa, fără eroare

    def test_fara_email_nu_se_programeaza_pana_la_completarea_lui(self):
        self.owner.email = ""
        self.owner.save()
        self.owner.profile.email_to = ""
        self.owner.profile.save()
        task = self.creeaza()
        self.assertFalse(self.pending(task).exists())
        self.owner.profile.email_to = "nou@ex.test"
        self.owner.profile.save()
        self.assertTrue(self.pending(task).exists())

    def test_notificarea_owner_ului_nu_blocheaza_pagina_daca_emailul_e_stricat(self):
        from apps.nucleu.models import SetariAplicatie

        task = self.creeaza()
        self.client.post(f"/sarcini/{task.id}/partajare/", {"username": "colab"})
        setari = SetariAplicatie.curente()
        setari.email_host = "mail.local"
        setari.email_host_password = secrets.token_hex(24)  # nu se poate decripta
        setari.save()
        self.client.login(username="colab", password=PAROLA)
        with override_settings(EMAIL_BACKEND="apps.nucleu.email_backend.NTLMEmailBackend", EMAIL_TIMEOUT=1):
            r = self.client.post(f"/sarcini/{task.id}/", {"status": "DONE"})
        self.assertEqual(r.status_code, 302)  # starea se salvează chiar dacă emailul nu poate pleca
        task.refresh_from_db()
        self.assertEqual(task.status, "DONE")


@override_settings(EMAIL_BACKEND=LOCMEM)
class AnuntPartajareTests(TestCase):
    """„Notifică-mă atunci când cineva partajează o sarcină cu mine.”"""

    def setUp(self):
        self.owner = User.objects.create_user("owner", "owner@ex.test", PAROLA)
        self.colab = User.objects.create_user("colab", "colab@ex.test", PAROLA)
        self.altul = User.objects.create_user("altul", "altul@ex.test", PAROLA)
        self.task = Task.objects.create(
            user=self.owner,
            title="Inventar",
            description="Camera 3",
            due_at=timezone.now() + timedelta(days=2),
        )
        self.client.login(username="owner", password=PAROLA)
        self.url = f"/sarcini/{self.task.id}/partajare/"

    def test_utilizatorul_partajat_primeste_email(self):
        self.client.post(self.url, {"username": "colab"})
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ["colab@ex.test"])
        self.assertIn("owner a partajat cu tine", m.subject)
        self.assertIn("Inventar", m.subject)
        self.assertIn("Camera 3", m.body)
        # a doua oară (avea deja acces) nu se mai trimite
        self.client.post(self.url, {"username": "colab"})
        self.assertEqual(len(mail.outbox), 1)

    def test_optiunea_se_poate_dezactiva_din_setari(self):
        self.client.login(username="colab", password=PAROLA)
        r = self.client.get("/setari/")
        self.assertContains(r, "Notifică-mă atunci când cineva partajează o sarcină cu mine")
        self.assertTrue(r.context["form"]["notifica_partajare"].value())  # implicit pornită
        self.client.post(
            "/setari/", {"email_to": "colab@ex.test", "default_reminder_minutes": 15}
        )  # bifa lipsă = oprită
        self.colab.profile.refresh_from_db()
        self.assertFalse(self.colab.profile.notifica_partajare)

        self.client.login(username="owner", password=PAROLA)
        self.client.post(self.url, {"username": "colab"})
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(
            TaskShare.objects.filter(task=self.task, user=self.colab).exists()
        )  # partajarea s-a făcut

    def test_grupul_anunta_membrii_fara_owner_si_fara_cei_cu_acces(self):
        grup = TaskGroup.objects.create(name="Logistica")
        for u in (self.owner, self.colab, self.altul):
            TaskGroupMember.objects.create(group=grup, user=u)
        self.altul.profile.notifica_partajare = False
        self.altul.profile.save()
        inactiv = User.objects.create_user("inactiv", "inactiv@ex.test", PAROLA, is_active=False)
        TaskGroupMember.objects.create(group=grup, user=inactiv)
        TaskShare.objects.create(task=self.task, user=self.colab)  # colab avea deja acces direct
        self.client.post(self.url, {"group": grup.id})
        self.assertEqual(mail.outbox, [])  # owner, colab (deja), altul (oprit), inactiv: nimeni

        nou = User.objects.create_user("nou", "nou@ex.test", PAROLA)
        grup2 = TaskGroup.objects.create(name="Echipa 2")
        TaskGroupMember.objects.create(group=grup2, user=nou)
        self.client.post(self.url, {"group": grup2.id})
        self.assertEqual([m.to for m in mail.outbox], [["nou@ex.test"]])
        self.assertIn("prin grupul „Echipa 2”", mail.outbox[0].body)


class CalendarTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("cal", "cal@ex.test", PAROLA)
        self.client.login(username="cal", password=PAROLA)

    def test_luna_in_romana_cu_zilele_lunilor_vecine_si_sarcinile(self):
        due = timezone.make_aware(timezone.datetime(2027, 3, 10, 9, 30))
        Task.objects.create(user=self.user, title="Raport", due_at=due)
        r = self.client.get("/calendar/2027/3/")
        self.assertContains(r, "Martie 2027")
        self.assertEqual(r.context["total_luna"], 1)
        zile = [c for w in r.context["weeks"] for c in w]
        self.assertTrue(
            any(not c.in_luna for c in zile)
        )  # 1 martie 2027 e luni, dar luna se termină miercuri
        self.assertEqual([t.title for c in zile if c.tasks for t in c.tasks], ["Raport"])
        self.assertContains(r, "09:30")

    def test_ziua_in_romana(self):
        r = self.client.get("/calendar/2027/3/10/")
        self.assertContains(r, "Miercuri, 10 martie 2027")
