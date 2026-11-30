from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.nucleu.models import UnitateMilitara

# Drepturile unui rol din Evidență (vizualizarea este inclusă în orice rol).
DREPTURI_ROL = (
    ("poate_adauga", "Adaugă persoane"),
    ("poate_modifica", "Modifică persoane, licență și certificate"),
    ("poate_sterge", "Șterge persoane și certificate"),
    ("poate_importa", "Import Excel"),
    ("poate_exporta", "Export Excel"),
    ("primeste_notificari", "Primește notificările de expirare"),
    ("poate_gestiona_acces", "Administrează accesul pe unitățile lui"),
)

# Rolurile gata făcute (editabile). Drepturile reproduc comportamentul de până la 1.2.0.
ROLURI_PREDEFINITE = {
    "SUPERIOR": (
        "Superior",
        "Vizualizează și modifică evidența; primește notificările de expirare.",
        {
            "poate_adauga": True,
            "poate_modifica": True,
            "poate_sterge": True,
            "poate_importa": True,
            "poate_exporta": True,
            "primeste_notificari": True,
        },
    ),
    "OPERATOR": (
        "Operator",
        "Vizualizează și modifică evidența.",
        {
            "poate_adauga": True,
            "poate_modifica": True,
            "poate_sterge": True,
            "poate_importa": True,
            "poate_exporta": True,
        },
    ),
    "VIZUALIZARE": (
        "Doar vizualizare",
        "Consultă evidența și exportă tabelul, fără modificări.",
        {"poate_exporta": True},
    ),
}


class RolEvidenta(models.Model):
    """Rol definibil pentru Evidență: un set de drepturi pe o unitate și subunitățile ei."""

    nume = models.CharField("Nume", max_length=80, unique=True)
    descriere = models.CharField("Descriere", max_length=255, blank=True)
    # SUPERIOR / OPERATOR / VIZUALIZARE la rolurile predefinite (nu se pot șterge); gol la cele noi
    cod = models.CharField("Cod rol predefinit", max_length=20, blank=True, editable=False)
    poate_adauga = models.BooleanField("Adaugă persoane", default=False)
    poate_modifica = models.BooleanField("Modifică persoane, licență și certificate", default=False)
    poate_sterge = models.BooleanField("Șterge persoane și certificate", default=False)
    poate_importa = models.BooleanField("Import Excel", default=False)
    poate_exporta = models.BooleanField("Export Excel", default=False)
    primeste_notificari = models.BooleanField("Primește notificările de expirare", default=False)
    poate_gestiona_acces = models.BooleanField("Administrează accesul pe unitățile lui", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Rol evidență"
        verbose_name_plural = "Roluri evidență"
        ordering = ["nume"]

    def __str__(self):
        return self.nume

    @property
    def predefinit(self) -> bool:
        return bool(self.cod)

    def drepturi(self) -> dict:
        return {camp: getattr(self, camp) for camp, _ in DREPTURI_ROL}

    def cod_compatibil(self) -> str:
        """Valoarea vechii coloane AccesUnitate.rol (păstrată pentru revenirea la 1.1)."""
        if self.cod:
            return self.cod
        if self.primeste_notificari:
            return "SUPERIOR"
        if self.poate_adauga or self.poate_modifica or self.poate_sterge or self.poate_importa:
            return "OPERATOR"
        return "VIZUALIZARE"

    @classmethod
    def predefinit_pentru(cls, cod: str) -> RolEvidenta:
        """Rolul predefinit cu acest cod (creat dacă lipsește)."""
        cod = cod if cod in ROLURI_PREDEFINITE else "VIZUALIZARE"
        nume, descriere, drepturi = ROLURI_PREDEFINITE[cod]
        rol = cls.objects.filter(cod=cod).first()
        if rol is None:
            rol = cls.objects.create(cod=cod, nume=nume, descriere=descriere, **drepturi)
        return rol


class AccesUnitate(models.Model):
    """Rolul unui utilizator pe o unitate (moștenit de subunități)."""

    class Rol(models.TextChoices):
        SUPERIOR = "SUPERIOR", "Superior"
        OPERATOR = "OPERATOR", "Operator"
        VIZUALIZARE = "VIZUALIZARE", "Doar vizualizare"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="acces_unitati")
    unitate = models.ForeignKey(UnitateMilitara, on_delete=models.CASCADE, related_name="acces_utilizatori")
    # Coloana veche (păstrată sincronizată, ca versiunea 1.1 să funcționeze după o revenire).
    rol = models.CharField("Rol", max_length=20, choices=Rol.choices, default=Rol.VIZUALIZARE)
    rol_evidenta = models.ForeignKey(
        RolEvidenta,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="accese_utilizatori",
        verbose_name="Rol",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "taskapp_accesunitate"
        verbose_name = "Permisiune unitate"
        verbose_name_plural = "Permisiuni unități"
        unique_together = ("user", "unitate")
        ordering = ["unitate__denumire", "user__username"]

    def __str__(self):
        return f"{self.user.username} - {self.unitate.denumire} ({self.rol_efectiv})"

    def save(self, *args, **kwargs):
        if self.rol_evidenta_id is None:
            self.rol_evidenta = RolEvidenta.predefinit_pentru(self.rol)
        self.rol = self.rol_evidenta.cod_compatibil()
        super().save(*args, **kwargs)

    @property
    def rol_efectiv(self) -> RolEvidenta:
        return self.rol_evidenta or RolEvidenta.predefinit_pentru(self.rol)


class GrupEvidenta(models.Model):
    """Grup de utilizatori pentru Evidență (separat de grupurile pentru sarcini)."""

    nume = models.CharField("Nume", max_length=120, unique=True)
    descriere = models.CharField("Descriere", max_length=255, blank=True)
    activ = models.BooleanField("Activ", default=True)
    membri = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="grupuri_evidenta", verbose_name="Membri"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Grup evidență"
        verbose_name_plural = "Grupuri evidență"
        ordering = ["nume"]

    def __str__(self):
        return self.nume


class AccesGrupUnitate(models.Model):
    """Rolul unui grup pe o unitate: toți membrii activi îl primesc (moștenit de subunități)."""

    grup = models.ForeignKey(GrupEvidenta, on_delete=models.CASCADE, related_name="accese")
    unitate = models.ForeignKey(UnitateMilitara, on_delete=models.CASCADE, related_name="acces_grupuri")
    rol = models.ForeignKey(
        RolEvidenta, on_delete=models.PROTECT, related_name="accese_grupuri", verbose_name="Rol"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Permisiune grup pe unitate"
        verbose_name_plural = "Permisiuni grupuri pe unități"
        unique_together = ("grup", "unitate")
        ordering = ["unitate__denumire", "grup__nume"]

    def __str__(self):
        return f"{self.grup.nume} - {self.unitate.denumire} ({self.rol})"


class PersoanaUnitate(models.Model):
    unitate = models.ForeignKey(UnitateMilitara, on_delete=models.CASCADE, related_name="personal")
    utilizator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inregistrari_personal",
        verbose_name="Cont TaskPilot asociat",
    )
    email_notificari = models.EmailField("Email pentru notificări", blank=True)
    zile_notificare_expirare = models.PositiveIntegerField(
        "Notificare cu câte zile înainte",
        default=60,
        help_text="Pentru valabilitatea certificatului, a probei teoretice și a probei practice: "
        "email către persoană și către superiorii unității.",
    )
    grad = models.CharField("Grad", max_length=80, blank=True)
    nume_complet = models.CharField("Nume complet", max_length=220)
    promotia = models.CharField("Promoția", max_length=20, blank=True)
    specialitatea_militara = models.CharField("Specialitatea militară", max_length=120, blank=True)
    functie = models.CharField("Funcția pe care este încadrat", max_length=350, blank=True)
    vechime_activitate_aeronautica = models.TextField("Vechimea în activitatea aeronautică", blank=True)
    identificator = models.CharField("Identificator / marcă", max_length=80, blank=True)
    data_sustinere_proba_teoretica = models.DateField(
        "Data susținere probă teoretică",
        null=True,
        blank=True,
    )
    valabilitate_proba_teoretica = models.DateField(
        "Valabilitate probă teoretică",
        null=True,
        blank=True,
    )
    data_sustinere_proba_practica = models.DateField(
        "Data susținere probă practică",
        null=True,
        blank=True,
    )
    valabilitate_proba_practica = models.DateField(
        "Valabilitate probă practică",
        null=True,
        blank=True,
    )
    nr_pv_proba_practica = models.CharField(
        "Nr. înregistrare al P.V. al probei practice",
        max_length=80,
        blank=True,
    )
    nr_pv_proba_teoretica = models.CharField(
        "Nr. înregistrare P.V. al probei teoretice",
        max_length=80,
        blank=True,
    )
    date_suplimentare = models.JSONField(
        "Date suplimentare",
        default=dict,
        blank=True,
        help_text="Câmpuri suplimentare configurabile pentru persoană.",
    )
    activ = models.BooleanField("Activ", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "taskapp_persoanaunitate"
        verbose_name = "Persoană"
        verbose_name_plural = "Personal"
        ordering = ["nume_complet"]
        indexes = [
            models.Index(fields=["unitate", "nume_complet"], name="idx_pers_unit_nume"),
            models.Index(fields=["unitate", "identificator"], name="idx_pers_unit_ident"),
        ]

    def __str__(self):
        return self.nume_afisat

    # câmpurile licenței
    CAMPURI_LICENTA = (
        "data_sustinere_proba_teoretica",
        "valabilitate_proba_teoretica",
        "nr_pv_proba_teoretica",
        "data_sustinere_proba_practica",
        "valabilitate_proba_practica",
        "nr_pv_proba_practica",
    )

    def save(self, *args, **kwargs):
        """Valabilitatea unei probe lipsă, cu dată de susținere: se completează implicit (data
        + 4 ani la cea teoretică, + 2 ani la cea practică). O valoare introdusă rămâne."""
        from .evidenta import PROBE_LICENTA, adauga_ani

        for camp_data, camp_valabilitate, ani in PROBE_LICENTA:
            data = getattr(self, camp_data)
            if data and not getattr(self, camp_valabilitate):
                setattr(self, camp_valabilitate, adauga_ani(data, ani))
                if kwargs.get("update_fields") is not None:
                    kwargs["update_fields"] = {*kwargs["update_fields"], camp_valabilitate}
        super().save(*args, **kwargs)

    @property
    def are_licenta(self) -> bool:
        """Licența e opțională (ca certificatul): există dacă are cel puțin o dată completată."""
        return any(getattr(self, camp) for camp in self.CAMPURI_LICENTA)

    @property
    def nume_afisat(self):
        return f"{self.grad} {self.nume_complet}".strip()


class Clasificare(models.Model):
    persoana = models.ForeignKey(PersoanaUnitate, on_delete=models.CASCADE, related_name="clasificari")
    numar_certificat = models.CharField("Număr certificat", max_length=100)
    data_emitere = models.DateField("Data emiterii certificatului", null=True, blank=True)
    data_expirare = models.DateField("Valabilitatea certificatului de atestare", null=True, blank=True)
    grad_specialist = models.CharField("Gradul de specialist obținut", max_length=180, blank=True)
    specialitatea_detinuta = models.CharField("Specialitatea deținută", max_length=300, blank=True)
    clasa_detinuta_data = models.CharField("Clasa deținută și data de aplicare", max_length=180, blank=True)
    clasa_propusa = models.CharField("Clasa pentru care este propus", max_length=120, blank=True)
    nr_zile_activitati_aeronautice = models.PositiveIntegerField(
        "Nr. zile activități aeronautice desfășurate", null=True, blank=True, default=30
    )
    rezultat_ultima_verificare = models.CharField(
        "Rezultate la ultima verificare", max_length=120, blank=True
    )
    propunerea_comisiei = models.CharField("Propunerea comisiei", max_length=120, blank=True)
    observatii = models.TextField("Observații", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "taskapp_clasificare"
        verbose_name = "Clasificare"
        verbose_name_plural = "Clasificări"
        ordering = ["data_expirare", "persoana__nume_complet"]
        indexes = [
            models.Index(fields=["data_expirare"], name="idx_clas_expira"),
            models.Index(fields=["numar_certificat"], name="idx_clas_cert"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["persoana", "numar_certificat"],
                name="uq_clasificare_persoana_certificat",
            )
        ]

    def __str__(self):
        return f"{self.numar_certificat} - {self.persoana}"

    def save(self, *args, **kwargs):
        """„Valabilitatea certificatului” lipsă, cu clasă datată: se completează implicit (data
        clasei deținute + 4 ani). O valoare introdusă rămâne."""
        from .evidenta import valabilitate_certificat

        calculata = valabilitate_certificat(self.clasa_detinuta_data)
        if calculata and not self.data_expirare:
            self.data_expirare = calculata
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "data_expirare"}
        super().save(*args, **kwargs)

    @property
    def clasa_detinuta(self) -> str:
        """Clasa din „deținută și data de aplicare” (ex. „II” din „II din 01.01.2025”)."""
        from .evidenta import imparte_clasa

        return imparte_clasa(self.clasa_detinuta_data)[0]

    @property
    def data_clasa_detinuta(self):
        """Data din „deținută și data de aplicare” sau None."""
        from .evidenta import imparte_clasa

        return imparte_clasa(self.clasa_detinuta_data)[1]

    @property
    def zile_ramase(self):
        if not self.data_expirare:
            return None
        return (self.data_expirare - timezone.localdate()).days

    @property
    def stare_expirare(self):
        zile = self.zile_ramase
        if zile is None:
            return "necunoscut"
        if zile < 0:
            return "expirat"
        if zile <= 30:
            return "critic"
        if zile <= 90:
            return "atentie"
        return "ok"


class NotificareClasificare(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "În așteptare"
        PROCESSING = "PROCESSING", "În curs"
        SENT = "SENT", "Trimis"
        FAILED = "FAILED", "Eșuat"
        CANCELED = "CANCELED", "Anulat"

    clasificare = models.ForeignKey(Clasificare, on_delete=models.CASCADE, related_name="notificari")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notificari_clasificari"
    )
    zile_inainte = models.PositiveIntegerField("Cu câte zile înainte")
    send_at = models.DateTimeField("De trimis la")
    status = models.CharField("Stare", max_length=16, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "taskapp_notificareclasificare"
        verbose_name = "Notificare clasificare (vechi)"
        verbose_name_plural = "Notificări clasificări (vechi, până la 1.2.0)"
        constraints = [
            models.UniqueConstraint(
                fields=["clasificare", "user", "zile_inainte"],
                name="uq_notif_clasif_user_prag",
            )
        ]
        indexes = [
            models.Index(fields=["status", "send_at"], name="idx_ncl_status_send"),
            models.Index(fields=["user", "status"], name="idx_ncl_user_status"),
        ]

    def __str__(self):
        return f"NotifClasif({self.user.username}, {self.clasificare_id}, {self.zile_inainte} zile)"


class NotificarePersoanaClasificare(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "În așteptare"
        PROCESSING = "PROCESSING", "În curs"
        SENT = "SENT", "Trimis"
        FAILED = "FAILED", "Eșuat"
        CANCELED = "CANCELED", "Anulat"

    clasificare = models.ForeignKey(
        Clasificare,
        on_delete=models.CASCADE,
        related_name="notificari_persoana",
    )
    persoana = models.ForeignKey(
        PersoanaUnitate,
        on_delete=models.CASCADE,
        related_name="notificari_clasificari",
    )
    email_destinatar = models.EmailField("Email destinatar")
    zile_inainte = models.PositiveIntegerField("Cu câte zile înainte")
    send_at = models.DateTimeField("De trimis la")
    status = models.CharField(
        "Stare",
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "taskapp_notificarepersoanaclasificare"
        verbose_name = "Notificare personal (vechi)"
        verbose_name_plural = "Notificări personal (vechi, până la 1.2.0)"
        constraints = [
            models.UniqueConstraint(
                fields=["clasificare", "persoana", "zile_inainte"],
                name="uq_notif_pers_clasif_prag",
            )
        ]
        indexes = [
            models.Index(fields=["status", "send_at"], name="idx_npc_status_send"),
            models.Index(fields=["persoana", "status"], name="idx_npc_pers_status"),
        ]

    def __str__(self):
        return f"NotifPers({self.persoana_id}, {self.clasificare_id}, {self.zile_inainte} zile)"


class NotificareExpirare(models.Model):
    """
    Notificare de expirare pentru una dintre datele urmărite ale unei persoane
    din evidență, către persoană (user gol, email_destinatar) sau către un
    superior al unității (user). Un rând pentru fiecare (persoană, tip,
    certificat, destinatar); se refolosește când data se schimbă.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "În așteptare"
        PROCESSING = "PROCESSING", "În curs"
        SENT = "SENT", "Trimis"
        FAILED = "FAILED", "Eșuat"
        CANCELED = "CANCELED", "Anulat"

    class Tip(models.TextChoices):
        CERTIFICAT = (
            "CERTIFICAT",
            "Valabilitatea certificatului de atestare a calificărilor și specializărilor",
        )
        PROBA_TEORETICA = "PROBA_TEORETICA", "Valabilitate probă teoretică"
        PROBA_PRACTICA = "PROBA_PRACTICA", "Valabilitate probă practică"

    persoana = models.ForeignKey(
        PersoanaUnitate, on_delete=models.CASCADE, related_name="notificari_expirare"
    )
    clasificare = models.ForeignKey(
        Clasificare, on_delete=models.CASCADE, null=True, blank=True, related_name="notificari_expirare"
    )
    tip = models.CharField("Ce expiră", max_length=20, choices=Tip.choices)
    data_expirare = models.DateField("Data expirării")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notificari_expirare_evidenta",
        verbose_name="Superior (gol = persoana)",
    )
    email_destinatar = models.EmailField("Email destinatar")
    zile_inainte = models.PositiveIntegerField("Cu câte zile înainte")
    send_at = models.DateTimeField("De trimis la")
    status = models.CharField("Stare", max_length=16, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Notificare expirare"
        verbose_name_plural = "Notificări expirare"
        indexes = [
            models.Index(fields=["status", "send_at"], name="idx_nexp_status_send"),
            models.Index(fields=["persoana", "tip"], name="idx_nexp_pers_tip"),
        ]

    def __str__(self):
        catre = self.user.username if self.user_id else "persoana"
        return f"NotifExpirare({self.persoana_id}, {self.tip}, {catre}, {self.data_expirare})"
