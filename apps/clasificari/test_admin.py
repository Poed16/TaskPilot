"""Interfața Django (/admin/): pagini, reguli și reprogramări, plus cardul „Expiră în N zile”."""

from datetime import date, timedelta

from django.contrib import admin
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.nucleu.models import UnitateMilitara
from apps.nucleu.testutils import parola_test
from apps.sarcini.models import Notification, Task

from .models import AccesUnitate, Clasificare, NotificareExpirare, PersoanaUnitate

PAROLA = parola_test()


class AdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "admin@ex.test", PAROLA)
        self.client.login(username="admin", password=PAROLA)
        self.um = UnitateMilitara.objects.create(denumire="UM")
        self.sub = UnitateMilitara.objects.create(denumire="Sub", parinte=self.um)
        self.alta = UnitateMilitara.objects.create(denumire="Alta")
        self.persoana = PersoanaUnitate.objects.create(
            unitate=self.sub,
            grad="Lt.",
            nume_complet="POP Ion",
            email_notificari="pop@ex.test",
            valabilitate_proba_teoretica=timezone.localdate() + timedelta(days=100),
            vechime_activitate_aeronautica="3 ani PV C3-1 din 01.01.2023",
        )
        self.c = Clasificare.objects.create(
            persoana=self.persoana, numar_certificat="1", clasa_detinuta_data="III din 01.01.2024"
        )
        self.task = Task.objects.create(
            user=self.admin, title="T", due_at=timezone.now() + timedelta(days=2), reminder_minutes=15
        )

    def test_toate_paginile_admin_se_deschid(self):
        obiecte = {
            Clasificare: self.c,
            PersoanaUnitate: self.persoana,
            UnitateMilitara: self.um,
            Task: self.task,
            User: self.admin,
        }
        for model, model_admin in admin.site._registry.items():
            info = (model._meta.app_label, model._meta.model_name)
            r = self.client.get(reverse("admin:{}_{}_changelist".format(*info)))
            self.assertEqual(r.status_code, 200, info)
            if model_admin.has_add_permission(r.wsgi_request):
                self.assertEqual(
                    self.client.get(reverse("admin:{}_{}_add".format(*info))).status_code, 200, info
                )
            obj = obiecte.get(model) or model.objects.first()
            if obj is not None:
                r = self.client.get(reverse("admin:{}_{}_change".format(*info), args=[obj.pk]))
                self.assertEqual(r.status_code, 200, info)

    def test_certificatul_respecta_regulile_aplicatiei(self):
        url = reverse("admin:clasificari_clasificare_change", args=[self.c.pk])
        r = self.client.get(url)
        form = r.context["adminform"].form
        self.assertIn("data_expirare", form.fields)  # implicită (data clasei + 4 ani), modificabilă
        self.assertNotIn("grad_specialist", form.fields)
        self.assertEqual(form["clasa_detinuta"].value(), "III")

        r = self.client.post(
            url,
            {
                "persoana": self.persoana.pk,
                "numar_certificat": "1",
                "clasa_detinuta_0": "II",
                "data_clasa_detinuta": "2025-03-01",
                "clasa_propusa_0": "",
                "nr_zile_activitati_aeronautice": "30",
                "data_expirare": "2027-05-05",
            },
        )
        self.assertEqual(r.status_code, 302, r.context and r.context["adminform"].form.errors)
        self.c.refresh_from_db()
        self.assertEqual(self.c.clasa_detinuta_data, "II din 01.03.2025")
        self.assertEqual(self.c.data_expirare, date(2027, 5, 5))  # introdusă: rămâne
        # certificatul nu mai schimbă valabilitatea probei teoretice (vine din data susținerii)
        self.persoana.refresh_from_db()
        self.assertNotEqual(self.persoana.valabilitate_proba_teoretica, date(2031, 5, 5))

    def test_persoana_fara_identificator_cu_vechimea_pe_bucati(self):
        r = self.client.get(reverse("admin:clasificari_persoanaunitate_change", args=[self.persoana.pk]))
        form = r.context["adminform"].form
        self.assertNotIn("identificator", form.fields)
        self.assertEqual(form["vechime_ani"].value(), 3)
        self.assertIn("valabilitate_proba_practica", form.fields)

    def test_unitatea_nu_poate_fi_pusa_sub_subunitatea_ei(self):
        url = reverse("admin:nucleu_unitatemilitara_change", args=[self.um.pk])
        r = self.client.post(url, {"denumire": "UM", "indicativ": "", "parinte": self.sub.pk, "activa": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("parinte", r.context["adminform"].form.errors)
        self.um.refresh_from_db()
        self.assertIsNone(self.um.parinte_id)

    def test_mutarea_unitatii_reprogrameaza_superiorii(self):
        sup = User.objects.create_user("sup", "sup@ex.test", PAROLA)
        AccesUnitate.objects.create(user=sup, unitate=self.alta, rol="SUPERIOR")
        self.assertFalse(NotificareExpirare.objects.filter(user=sup, status="PENDING").exists())
        url = reverse("admin:nucleu_unitatemilitara_change", args=[self.sub.pk])
        r = self.client.post(
            url, {"denumire": "Sub", "indicativ": "", "parinte": self.alta.pk, "activa": "on"}
        )
        self.assertEqual(r.status_code, 302)
        self.assertTrue(NotificareExpirare.objects.filter(user=sup, status="PENDING").exists())

    def test_sarcina_editata_in_admin_isi_reprogrameaza_mementoul(self):
        url = reverse("admin:taskapp_task_change", args=[self.task.pk])
        form = self.client.get(url).context["adminform"].form
        date_ = {k: v for k, v in form.initial.items() if v is not None and k in form.fields}
        noua = timezone.localtime(timezone.now() + timedelta(days=5)).replace(second=0, microsecond=0)
        date_.update(
            {
                "user": self.admin.pk,
                "due_at_0": noua.strftime("%Y-%m-%d"),
                "due_at_1": noua.strftime("%H:%M:%S"),
            }
        )
        date_.pop("due_at", None)
        r = self.client.post(url, date_)
        self.assertEqual(r.status_code, 302, r.context and r.context["adminform"].form.errors)
        pending = Notification.objects.get(task=self.task, status="PENDING")
        self.assertEqual(pending.send_at, noua - timedelta(minutes=15))

    def test_cozile_de_notificari_nu_se_sterg_si_nu_se_adauga(self):
        for model in (NotificareExpirare, Notification):
            model_admin = admin.site._registry[model]
            cerere = self.client.get("/admin/").wsgi_request
            self.assertFalse(model_admin.has_add_permission(cerere))
            self.assertFalse(model_admin.has_delete_permission(cerere))


class IntervalExpirareTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user("op", "op@ex.test", PAROLA)
        self.um = UnitateMilitara.objects.create(denumire="UM")
        AccesUnitate.objects.create(user=self.operator, unitate=self.um, rol="OPERATOR")
        azi = timezone.localdate()
        for i, zile in enumerate((5, 50, 150, 300)):
            p = PersoanaUnitate.objects.create(unitate=self.um, nume_complet=f"P{i}")
            Clasificare.objects.create(
                persoana=p, numar_certificat=str(i), data_expirare=azi + timedelta(days=zile)
            )
        self.client.login(username="op", password=PAROLA)

    def test_cardul_numara_pe_intervalul_ales(self):
        url = f"/unitati/{self.um.id}/"
        asteptat = {None: 1, 7: 1, 30: 1, 60: 2, 90: 2, 180: 3, 360: 4}
        for interval, numar in asteptat.items():
            r = self.client.get(url, {"interval": interval} if interval else {})
            self.assertEqual(r.context["expira_in_interval"], numar, interval)
        r = self.client.get(url, {"interval": 999})  # nepermis -> 30
        self.assertEqual(r.context["interval"], 30)

    def test_filtrul_tabelului_foloseste_aceleasi_intervale(self):
        r = self.client.get(f"/unitati/{self.um.id}/", {"expirare": "180"})
        self.assertEqual(r.context["total_randuri"], 3)
        self.assertEqual(r.context["interval"], 180)  # cardul urmează filtrul
        r = self.client.get(f"/unitati/{self.um.id}/", {"expirare": "abc"})
        self.assertEqual(r.context["total_randuri"], 4)


_ = date  # folosit indirect în aserțiuni
