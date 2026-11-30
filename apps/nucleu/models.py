from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    email_to = models.EmailField("Email pentru notificări", blank=True)
    default_reminder_minutes = models.PositiveIntegerField("Cu câte minute înainte", default=15)
    notifica_partajare = models.BooleanField(
        "Notifică-mă atunci când cineva partajează o sarcină cu mine",
        default=True,
        help_text="Primești un email când o sarcină este partajată cu tine sau cu un grup din care faci parte.",
    )
    # Administrator TaskPilot: vede și modifică tot (toate unitățile, toate modulele) și
    # administrează utilizatorii, accesul și setările. Superuser-ul este administrator implicit.
    este_admin = models.BooleanField("Administrator TaskPilot", default=False)

    email_subject_template = models.CharField(
        "Subiect email",
        max_length=200,
        blank=True,
        default="Memento: {title} (scadență {due_at})",
    )

    email_body_template = models.TextField(
        "Conținut email",
        blank=True,
        default=(
            "Bună, {username},\n\n"
            "Ai un memento pentru o sarcină:\n"
            "- Titlu: {title}\n"
            "- Scadență: {due_at}\n\n"
            "Descriere:\n{description}\n\n"
            "— TaskPilot (rețea locală)\n"
        ),
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "taskapp_userprofile"  # tabela existentă, creată când modelul era în taskapp
        verbose_name = "Profil utilizator"
        verbose_name_plural = "Profiluri utilizatori"

    def __str__(self):
        return f"Profil({self.user.username})"


class UnitateMilitara(models.Model):
    denumire = models.CharField("Denumire unitate", max_length=200)
    indicativ = models.CharField("Indicativ", max_length=50, blank=True)
    parinte = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="subunitati",
        verbose_name="Unitate părinte",
    )
    activa = models.BooleanField("Activă", default=True)
    # cine aprobă documentele unității („APROB” din colțul documentelor tipărite);
    # subunitățile fără date proprii îl folosesc pe al unității de deasupra
    comandant_functie = models.CharField(
        "Funcția celui care aprobă",
        max_length=150,
        blank=True,
        help_text="Ex. COMANDANTUL UM 00000. Gol = „COMANDANTUL”, urmat de indicativ, dacă există.",
    )
    comandant_grad = models.CharField("Gradul celui care aprobă", max_length=80, blank=True)
    comandant_nume = models.CharField("Numele celui care aprobă", max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "taskapp_unitatemilitara"
        verbose_name = "Unitate militară"
        verbose_name_plural = "Unități militare"
        ordering = ["denumire"]
        constraints = [
            models.UniqueConstraint(
                fields=["parinte", "denumire"],
                name="uq_unitate_parinte_denumire",
            )
        ]

    def __str__(self):
        if self.parinte_id:
            return f"{self.parinte} / {self.denumire}"
        return self.denumire

    def clean(self):
        # Unitatea nu poate fi pusă sub ea însăși sau sub una dintre subunitățile ei
        # (arborele ar deveni o buclă: meniul, accesul moștenit și notificările s-ar bloca).
        from django.core.exceptions import ValidationError

        vazute, curent = set(), self.parinte
        while curent is not None and curent.pk not in vazute:
            if self.pk and curent.pk == self.pk:
                raise ValidationError(
                    {"parinte": "Unitatea nu poate fi subordonată ei înseși sau unei subunități proprii."}
                )
            vazute.add(curent.pk)
            curent = curent.parinte

    @property
    def este_subunitate(self):
        return self.parinte_id is not None

    def cod(self):
        """Indicativul unității (ex. UM00000); o subunitate fără indicativ îl ia pe al unității de
        deasupra. Fără indicativ nicăieri: denumirea."""
        vazute, unitate = set(), self
        while unitate is not None and unitate.pk not in vazute:
            if (unitate.indicativ or "").strip():
                return unitate.indicativ.strip()
            vazute.add(unitate.pk)
            unitate = unitate.parinte
        return self.denumire

    def functie_comandant_implicita(self):
        indicativ = (self.indicativ or "").strip()
        if indicativ[:2].upper() == "UM":  # indicativul poate fi scris și „UM00000”
            indicativ = indicativ[2:].strip()
        return f"COMANDANTUL UM {indicativ}" if indicativ else "COMANDANTUL"

    def aprobare(self):
        """(funcție, grad, nume) ale celui care aprobă documentele unității.

        O subunitate fără date proprii le folosește pe ale primei unități de deasupra care le are.
        Dacă nu le are nimeni, gradul și numele rămân goale (se completează de mână, pe hârtie).
        """
        vazute, unitate, ultima = set(), self, self
        while unitate is not None and unitate.pk not in vazute:
            if unitate.comandant_functie or unitate.comandant_grad or unitate.comandant_nume:
                return (
                    unitate.comandant_functie or unitate.functie_comandant_implicita(),
                    unitate.comandant_grad,
                    unitate.comandant_nume,
                )
            vazute.add(unitate.pk)
            ultima, unitate = unitate, unitate.parinte
        return ultima.functie_comandant_implicita(), "", ""


class SetariAplicatie(models.Model):
    """
    Setările globale ale aplicației, modificabile de administratorul global din
    pagina Administrare > Setări aplicație (un singur rând).

    Serverul de email: când „Server SMTP” este completat aici, se folosesc valorile
    de aici; altfel cele din fișierul .env (ca până acum).
    """

    email_host = models.CharField("Server SMTP", max_length=255, blank=True)
    email_port = models.PositiveIntegerField("Port", default=25)
    email_use_tls = models.BooleanField("STARTTLS", default=False)
    email_use_ssl = models.BooleanField("SSL (SMTPS)", default=False)
    email_host_user = models.CharField(
        "Utilizator",
        max_length=255,
        blank=True,
        help_text="Pentru autentificare NTLM: DOMENIU\\utilizator sau utilizator@domeniu.",
    )
    email_host_password = models.TextField("Parolă (criptată)", blank=True, editable=False)
    default_from_email = models.CharField("Expeditor", max_length=255, blank=True)
    email_timeout = models.PositiveIntegerField("Timp maxim de așteptare (secunde)", default=20)
    zile_notificare_implicit = models.PositiveIntegerField(
        "Notificare implicită (zile înainte de expirare)",
        default=60,
        help_text="Valoarea cu care pornesc persoanele noi din evidență; fiecare persoană o poate avea diferit.",
    )
    modificat_la = models.DateTimeField(auto_now=True)
    modificat_de = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "Setări aplicație"
        verbose_name_plural = "Setări aplicație"

    def __str__(self):
        return "Setări aplicație"

    @classmethod
    def curente(cls) -> SetariAplicatie:
        setari, _ = cls.objects.get_or_create(pk=1)
        return setari

    @property
    def email_din_aplicatie(self) -> bool:
        return bool(self.email_host.strip())

    def seteaza_parola(self, parola: str) -> None:
        from .secrete import cripteaza

        self.email_host_password = cripteaza(parola)

    def parola(self) -> str | None:
        from .secrete import decripteaza

        return decripteaza(self.email_host_password)
