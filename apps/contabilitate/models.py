from django.conf import settings
from django.db import models

from apps.nucleu.models import UnitateMilitara


class Document(models.Model):
    class Tip(models.TextChoices):
        BC = "BC", "Bon de consum colectiv"
        BPTR = "BPTR", "Bon de predare-transfer restituire"
        BMMF = "BMMF", "Bon de mișcare a mijloacelor fixe"
        NRCD = "NRCD", "Notă de recepție și constatare diferențe"

    class Stare(models.TextChoices):
        CIORNA = "CIORNA", "Ciornă"
        INREGISTRAT = "INREGISTRAT", "Înregistrat"

    tip = models.CharField("Tip document", max_length=4, choices=Tip.choices)
    # toate câmpurile documentului sunt opționale, în afară de unitate (accesul e pe unitate)
    data_document = models.DateField("Data documentului", null=True, blank=True)
    nume_document = models.CharField("Nume document", max_length=180, blank=True)
    unitate = models.CharField("Unitatea", max_length=120)
    unitate_ref = models.ForeignKey(
        UnitateMilitara,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="documente_contabilitate",
        verbose_name="Unitate / subunitate",
    )
    # denumirea gestiunii la salvare: rămâne pe document și dacă lista se schimbă ulterior
    gestiune = models.CharField("Gestiune", max_length=150, blank=True)
    gestiune_ref = models.ForeignKey(
        "Gestiune",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="documente",
        verbose_name="Gestiune (listă)",
    )
    antet = models.JSONField("Date antet", default=dict)
    pozitii = models.JSONField("Poziții", default=list)
    stare = models.CharField("Stare", max_length=12, choices=Stare.choices, default=Stare.CIORNA)
    creat_de = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="documente_contabilitate"
    )
    creat_la = models.DateTimeField(auto_now_add=True)
    modificat_la = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-creat_la"]
        verbose_name = "Document contabilitate"
        verbose_name_plural = "Documente contabilitate"
        permissions = [("register_document", "Poate înregistra documente contabilitate")]

    def __str__(self):
        return f"{self.get_tip_display()} ({self.pk or 'ciornă'})"


class Gestiune(models.Model):
    """Gestiunile, depozitele și locurile de folosință ale unei unități.

    Fiecare unitate are lista ei (pornește de la lista implicită din GESTIUNI_IMPLICITE);
    o modifică supervizorii unității.
    """

    class Categorie(models.TextChoices):
        GESTIUNE = "GESTIUNE", "Gestiuni"
        DEPOZIT = "DEPOZIT", "Depozite"
        LOC_FOLOSINTA = "LOC_FOLOSINTA", "Locuri de folosință"

    # null doar pentru înregistrările vechi, fără unitate (lista comună de dinainte); nu se mai folosesc
    unitate = models.ForeignKey(
        UnitateMilitara,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="gestiuni_contabilitate",
        verbose_name="Unitate",
    )
    categorie = models.CharField("Categorie", max_length=20, choices=Categorie.choices)
    # numărul din lista unității, pe categorie (1. Sanitar, 2. Echipament ... ; 1. Depozit UZ ...)
    numar = models.PositiveIntegerField("Număr", default=0)
    denumire = models.CharField("Denumire", max_length=150)
    ordine = models.PositiveIntegerField("Ordine", default=0)
    activa = models.BooleanField("Activă", default=True)

    class Meta:
        ordering = ["numar", "denumire"]
        verbose_name = "Gestiune"
        verbose_name_plural = "Gestiuni"
        constraints = [
            models.UniqueConstraint(
                fields=["unitate", "categorie", "denumire"], name="contabilitate_gestiune_unica_unitate"
            ),
        ]

    def __str__(self):
        return self.eticheta

    @property
    def eticheta(self):
        """Cum apare în documente: „1. Sanitar”."""
        return f"{self.numar}. {self.denumire}" if self.numar else self.denumire


class PersoanaDocument(models.Model):
    """Numele propuse în documentele unei unități (gestionar, primitor, comisia de recepție)."""

    unitate = models.ForeignKey(
        UnitateMilitara,
        on_delete=models.CASCADE,
        related_name="persoane_contabilitate",
        verbose_name="Unitate",
    )
    nume = models.CharField("Nume", max_length=150)
    activa = models.BooleanField("Activă", default=True)

    class Meta:
        ordering = ["nume"]
        verbose_name = "Persoană în documente"
        verbose_name_plural = "Persoane în documente"
        constraints = [
            models.UniqueConstraint(fields=["unitate", "nume"], name="contabilitate_persoana_unica"),
        ]

    def __str__(self):
        return f"{self.nume} ({self.unitate})"


class Registru(models.Model):
    """Unicul rând de secvență, creat la migrare. Se blochează la înregistrare."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    ultimul_numar = models.PositiveBigIntegerField(default=0)

    class Meta:
        verbose_name = "Contor registru contabilitate"
        verbose_name_plural = "Contor registru contabilitate"

    def __str__(self):
        return f"Următorul număr: {self.ultimul_numar + 1}"


class Inregistrare(models.Model):
    document = models.OneToOneField(Document, on_delete=models.PROTECT, related_name="inregistrare")
    numar = models.PositiveBigIntegerField("Număr înregistrare", unique=True)
    data_ora = models.DateTimeField("Data și ora înregistrării")
    operator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        ordering = ["numar"]
        verbose_name = "Înregistrare contabilitate"
        verbose_name_plural = "Înregistrări contabilitate"

    def __str__(self):
        return f"Nr. {self.numar}"


class AccesContabilitate(models.Model):
    class Rol(models.TextChoices):
        # Supervizor: tot ce face operatorul + Persoane și gestiuni
        SUPERVIZOR = "SUPERVIZOR", "Supervizor"
        OPERATOR = "OPERATOR", "Operator"
        VIZUALIZARE = "VIZUALIZARE", "Doar vizualizare"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="acces_contabilitate",
    )
    unitate = models.ForeignKey(
        UnitateMilitara,
        on_delete=models.CASCADE,
        related_name="acces_contabilitate",
    )
    rol = models.CharField(
        "Rol",
        max_length=20,
        choices=Rol.choices,
        default=Rol.VIZUALIZARE,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "taskapp_accescontabilitate"
        verbose_name = "Permisiune contabilitate"
        verbose_name_plural = "Permisiuni contabilitate"
        unique_together = ("user", "unitate")
        ordering = ["unitate__denumire", "user__username"]

    def __str__(self):
        return f"{self.user.username} - {self.unitate.denumire} ({self.get_rol_display()})"
