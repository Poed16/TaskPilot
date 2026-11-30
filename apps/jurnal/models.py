"""Jurnalul TaskPilot (îl văd doar administratorii).

- Activitate: ce au făcut utilizatorii în Evidență, Contabilitate și Administrare, plus
  autentificările. Se scrie explicit din view-uri, în aceeași tranzacție cu acțiunea.
- EvenimentAplicatie: comportamentul aplicației (pornirea serviciilor, emailuri, avertismente,
  erori cu traceback), din logging-ul Python, prin HandlerBazaDeDate.
- StareServiciu: ultimul semn de viață al fiecărui serviciu (server web, worker).
"""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.nucleu.models import UnitateMilitara


class Activitate(models.Model):
    class Modul(models.TextChoices):
        EVIDENTA = "EVIDENTA", "Evidență"
        CONTABILITATE = "CONTABILITATE", "Contabilitate"
        ADMINISTRARE = "ADMINISTRARE", "Administrare"
        AUTENTIFICARE = "AUTENTIFICARE", "Autentificare"

    class Actiune(models.TextChoices):
        ADAUGARE = "ADAUGARE", "Adăugare"
        MODIFICARE = "MODIFICARE", "Modificare"
        STERGERE = "STERGERE", "Ștergere"
        INREGISTRARE = "INREGISTRARE", "Înregistrare"
        EXPORT = "EXPORT", "Export"
        IMPORT = "IMPORT", "Import"
        DREPTURI = "DREPTURI", "Drepturi"
        SETARI = "SETARI", "Setări"
        AUTENTIFICARE = "AUTENTIFICARE", "Autentificare"
        AUTENTIFICARE_ESUATA = "AUTENTIFICARE_ESUATA", "Autentificare eșuată"
        DELOGARE = "DELOGARE", "Delogare"

    moment = models.DateTimeField(default=timezone.now, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    # numele rămâne și dacă utilizatorul e șters; la autentificare eșuată e numele încercat
    utilizator = models.CharField(max_length=150, blank=True)
    modul = models.CharField(max_length=20, choices=Modul.choices)
    actiune = models.CharField(max_length=30, choices=Actiune.choices)
    obiect = models.CharField("Ce", max_length=300, blank=True)
    unitate = models.ForeignKey(
        UnitateMilitara, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    unitate_nume = models.CharField(max_length=200, blank=True)
    # {"modificari": [[câmp, înainte, după], ...], "text": "..."}
    detalii = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        verbose_name = "Activitate"
        verbose_name_plural = "Jurnal activitate"
        ordering = ["-moment", "-id"]
        indexes = [
            models.Index(fields=["modul", "-moment"], name="jurnal_act_modul"),
            models.Index(fields=["utilizator", "-moment"], name="jurnal_act_utilizator"),
        ]

    def __str__(self):
        return f"{self.moment:%d.%m.%Y %H:%M} {self.utilizator} {self.get_actiune_display()} {self.obiect}"

    @property
    def modificari(self):
        return (self.detalii or {}).get("modificari") or []

    @property
    def text(self):
        return (self.detalii or {}).get("text") or ""


class EvenimentAplicatie(models.Model):
    moment = models.DateTimeField(default=timezone.now, db_index=True)
    nivel = models.PositiveSmallIntegerField(db_index=True)  # logging.INFO / WARNING / ERROR ...
    sursa = models.CharField(max_length=200)  # numele logger-ului
    proces = models.CharField(max_length=40, blank=True)  # web / worker / comanda
    mesaj = models.TextField()
    detalii = models.TextField(blank=True)  # traceback
    cale = models.CharField(max_length=500, blank=True)  # adresa cererii, dacă e cazul
    utilizator = models.CharField(max_length=150, blank=True)

    class Meta:
        verbose_name = "Eveniment aplicație"
        verbose_name_plural = "Jurnal aplicație"
        ordering = ["-moment", "-id"]

    def __str__(self):
        return f"{self.moment:%d.%m.%Y %H:%M} {self.nume_nivel} {self.mesaj[:80]}"

    @property
    def nume_nivel(self):
        if self.nivel >= 40:
            return "Eroare"
        if self.nivel >= 30:
            return "Avertisment"
        return "Info"


class StareServiciu(models.Model):
    nume = models.CharField(max_length=40, unique=True)  # web / worker
    pornit_la = models.DateTimeField(null=True, blank=True)
    ultimul_semnal = models.DateTimeField(null=True, blank=True)
    oprit_la = models.DateTimeField(null=True, blank=True)
    versiune = models.CharField(max_length=40, blank=True)
    gazda = models.CharField(max_length=100, blank=True)
    pid = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = "Stare serviciu"
        verbose_name_plural = "Stare servicii"

    def __str__(self):
        return self.nume
