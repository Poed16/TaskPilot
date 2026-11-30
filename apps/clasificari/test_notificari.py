"""Teste pentru notificările de expirare din evidență (certificat, probă teoretică, probă practică)."""

import importlib
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.apps import apps as registry
from django.contrib.auth.models import User
from django.core import mail
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.utils import timezone

from apps.nucleu.models import UnitateMilitara
from apps.nucleu.testutils import parola_test

from .models import (
    AccesUnitate,
    Clasificare,
    NotificareClasificare,
    NotificareExpirare,
    PersoanaUnitate,
)

PAROLA = parola_test()
SEND_MAIL = "apps.clasificari.reminders.send_mail"
Tip = NotificareExpirare.Tip


def ruleaza_worker():
    call_command("run_classification_reminders", once=True, stdout=StringIO())


def azi():
    return timezone.localdate()


class NotificariExpirareTests(TestCase):
    def setUp(self):
        self.parinte = UnitateMilitara.objects.create(denumire="UM")
        self.sub = UnitateMilitara.objects.create(denumire="Sub", parinte=self.parinte)
        self.alta = UnitateMilitara.objects.create(denumire="Alta")
        self.superior = User.objects.create_user("sup", "sup@ex.test", PAROLA)
        self.persoana = PersoanaUnitate.objects.create(
            unitate=self.sub,
            nume_complet="Pop Ion",
            email_notificari="pop@ex.test",
        )

    def clasificare(self, zile=200):
        return Clasificare.objects.create(
            persoana=self.persoana, numar_certificat="C1", data_expirare=azi() + timedelta(days=zile)
        )

    def superior_pe(self, unitate, user=None):
        return AccesUnitate.objects.create(user=user or self.superior, unitate=unitate, rol="SUPERIOR")

    def pending(self, **filtru):
        return NotificareExpirare.objects.filter(status="PENDING", **filtru)

    def pending_superior(self, user=None):
        return self.pending(user=user or self.superior)

    # ---------------------------------------------------------------- ce și când

    def test_cele_trei_date_catre_persoana_si_superior(self):
        self.superior_pe(self.parinte)
        self.persoana.valabilitate_proba_teoretica = azi() + timedelta(days=300)  # certificat = +4 ani
        self.persoana.valabilitate_proba_practica = azi() + timedelta(days=100)
        self.persoana.save()
        self.clasificare()

        randuri = set(self.pending().values_list("tip", "user_id"))
        self.assertEqual(
            randuri,
            {
                (t, u)
                for t in (Tip.CERTIFICAT, Tip.PROBA_TEORETICA, Tip.PROBA_PRACTICA)
                for u in (None, self.superior.id)
            },
        )
        practica = self.pending(tip=Tip.PROBA_PRACTICA, user=None).get()
        self.assertEqual(practica.email_destinatar, "pop@ex.test")
        moment = timezone.localtime(practica.send_at)
        self.assertEqual((moment.date(), moment.hour), (azi() + timedelta(days=40), 8))  # 100 - 60 zile
        self.assertEqual(practica.zile_inainte, 60)

    def test_numarul_de_zile_este_editabil(self):
        self.clasificare(200)
        self.persoana.zile_notificare_expirare = 90
        self.persoana.save()
        n = self.pending(tip=Tip.CERTIFICAT, user=None).get()
        self.assertEqual(timezone.localtime(n.send_at).date(), azi() + timedelta(days=110))
        self.assertEqual(n.zile_inainte, 90)

    def test_data_deja_in_fereastra_pleaca_imediat_cea_expirata_nu(self):
        self.persoana.valabilitate_proba_practica = azi() + timedelta(days=10)
        self.persoana.save()
        self.clasificare(-5)  # expirat
        n = self.pending(tip=Tip.PROBA_PRACTICA).get()
        self.assertLessEqual(n.send_at, timezone.now())
        self.assertFalse(self.pending(tip=Tip.CERTIFICAT).exists())

    def test_nu_se_retrimite_aceeasi_data_dar_data_noua_da(self):
        self.persoana.valabilitate_proba_practica = azi() + timedelta(days=10)
        self.persoana.save()
        ruleaza_worker()
        self.assertEqual(len(mail.outbox), 1)
        self.persoana.functie = "Altă funcție"
        self.persoana.save()  # reprogramare: aceeași dată, deja trimisă
        ruleaza_worker()
        self.assertEqual(len(mail.outbox), 1)
        self.assertFalse(self.pending().exists())

        self.persoana.valabilitate_proba_practica = azi() + timedelta(days=20)  # reînnoită
        self.persoana.save()
        ruleaza_worker()
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(NotificareExpirare.objects.count(), 1)  # rândul se refolosește

    def test_data_stearsa_anuleaza_notificarea(self):
        self.persoana.valabilitate_proba_practica = azi() + timedelta(days=100)
        self.persoana.save()
        self.persoana.valabilitate_proba_practica = None
        self.persoana.save()
        self.assertFalse(self.pending().exists())

    def test_superiorul_cu_acelasi_email_primeste_un_singur_email(self):
        self.superior.profile.email_to = "Pop@ex.test"  # aceeași adresă, alt format
        self.superior.profile.save()
        self.superior_pe(self.parinte)
        self.clasificare()
        self.assertEqual(self.pending(tip=Tip.CERTIFICAT).count(), 1)

    def test_emailul_spune_ce_expira(self):
        self.superior_pe(self.parinte)
        self.persoana.valabilitate_proba_teoretica = azi() + timedelta(days=30)
        self.persoana.save()
        ruleaza_worker()
        subiecte = {m.to[0]: m.subject for m in mail.outbox}
        self.assertIn("valabilitate probă teoretică expiră în 30 zile", subiecte["pop@ex.test"])
        self.assertIn("Pop Ion", subiecte["sup@ex.test"])
        self.assertIn("Valabilitate probă teoretică", mail.outbox[0].body)

    # ---------------------------------------------------------------- destinatari

    def test_superior_adaugat_pe_unitatea_parinte_primeste_subunitatile(self):
        self.clasificare()
        self.superior_pe(self.parinte)
        self.assertTrue(self.pending_superior().filter(tip=Tip.CERTIFICAT).exists())

    def test_operatorul_nu_primeste(self):
        AccesUnitate.objects.create(user=self.superior, unitate=self.parinte, rol="OPERATOR")
        self.clasificare()
        self.assertFalse(self.pending_superior().exists())

    def test_mutarea_persoanei_muta_si_notificarile(self):
        alt_superior = User.objects.create_user("sup2", "sup2@ex.test", PAROLA)
        self.superior_pe(self.parinte)
        self.superior_pe(self.alta, alt_superior)
        self.clasificare()
        self.assertTrue(self.pending_superior().exists())

        self.persoana.unitate = self.alta
        self.persoana.save()
        self.assertFalse(self.pending_superior().exists())
        self.assertTrue(self.pending_superior(alt_superior).exists())

    def test_contul_dezactivat_al_persoanei_opreste_notificarile(self):
        cont = User.objects.create_user("pop", "pop.cont@ex.test", PAROLA)
        self.persoana.utilizator = cont
        self.persoana.save()
        self.superior_pe(self.parinte)
        self.clasificare()

        cont.is_active = False
        cont.save()
        self.assertFalse(self.pending().exists())

        cont.is_active = True
        cont.save()
        self.assertTrue(self.pending_superior().exists())
        self.assertTrue(self.pending(user=None).exists())

    def test_campul_activ_din_evidenta_nu_influenteaza_notificarile(self):
        self.superior_pe(self.parinte)
        self.clasificare()
        self.persoana.activ = False
        self.persoana.save()
        self.assertTrue(self.pending_superior().exists())

    def test_email_adaugat_ulterior_de_superior(self):
        fara = User.objects.create_user("fara", "", PAROLA)
        self.superior_pe(self.parinte, fara)
        self.clasificare()
        self.assertFalse(self.pending_superior(fara).exists())
        fara.profile.email_to = "fara@ex.test"
        fara.profile.save()
        self.assertTrue(self.pending_superior(fara).exists())

    def test_superior_dezactivat_nu_mai_primeste(self):
        self.superior_pe(self.parinte)
        self.clasificare()
        self.superior.is_active = False
        self.superior.save()
        self.assertFalse(self.pending_superior().exists())

    # ---------------------------------------------------------------- worker

    def test_notificare_blocata_in_processing_este_reluata(self):
        self.superior_pe(self.parinte)
        self.clasificare()
        n = self.pending_superior().first()
        doua_ore = timezone.now() - timedelta(hours=2)
        NotificareExpirare.objects.filter(id=n.id).update(
            status="PROCESSING", send_at=doua_ore, updated_at=doua_ore
        )
        ruleaza_worker()
        n.refresh_from_db()
        self.assertEqual(n.status, "SENT")
        self.assertEqual(len(mail.outbox), 1)

    def test_reincercarea_scadenta_nu_se_pierde_la_editare(self):
        self.superior_pe(self.parinte)
        self.persoana.valabilitate_proba_practica = azi() + timedelta(days=10)
        self.persoana.save()
        asteptate = self.pending().count()
        with mock.patch(SEND_MAIL, side_effect=OSError("smtp indisponibil")):
            ruleaza_worker()  # eșec -> rămân PENDING pentru reîncercare
        momente = dict(self.pending().values_list("id", "send_at"))

        self.persoana.functie = "Altă funcție"
        self.persoana.save()  # reprogramare în timp ce așteaptă reîncercarea
        self.assertEqual(dict(self.pending().values_list("id", "send_at")), momente)
        self.assertEqual(self.pending().count(), asteptate)
        self.assertTrue(all(n.attempts == 1 for n in self.pending()))

    def test_stergerea_unitatii_cu_permisiuni_si_personal(self):
        self.superior_pe(self.sub)
        self.clasificare()
        self.sub.delete()
        self.assertFalse(Clasificare.objects.exists())
        self.assertFalse(NotificareExpirare.objects.exists())

    def test_comanda_de_reprogramare(self):
        self.clasificare()
        NotificareExpirare.objects.all().delete()
        out = StringIO()
        call_command("reprogrameaza_notificari_evidenta", stdout=out)
        self.assertIn("1 persoane", out.getvalue())
        self.assertTrue(self.pending(tip=Tip.CERTIFICAT).exists())


class MigrareNotificariTests(TestCase):
    def test_migrarea_0004(self):
        unitate = UnitateMilitara.objects.create(denumire="UM")
        p30 = PersoanaUnitate.objects.create(unitate=unitate, nume_complet="A", zile_notificare_expirare=30)
        p45 = PersoanaUnitate.objects.create(unitate=unitate, nume_complet="B", zile_notificare_expirare=45)
        c = Clasificare.objects.create(
            persoana=p30, numar_certificat="1", data_expirare=azi() + timedelta(days=9)
        )
        user = User.objects.create_user("sup", "sup@ex.test", PAROLA)
        vechi = NotificareClasificare.objects.create(
            clasificare=c, user=user, zile_inainte=7, send_at=timezone.now(), status="PENDING"
        )

        migrare = importlib.import_module("apps.clasificari.migrations.0004_notificari_expirare")

        class _Editor:  # migrarea folosește doar editor.connection.alias
            pass

        _Editor.connection = connection
        migrare.aplica(registry, _Editor())

        p30.refresh_from_db()
        p45.refresh_from_db()
        vechi.refresh_from_db()
        self.assertEqual((p30.zile_notificare_expirare, p45.zile_notificare_expirare), (60, 45))
        self.assertEqual(vechi.status, "CANCELED")  # coada veche nu mai trimite
