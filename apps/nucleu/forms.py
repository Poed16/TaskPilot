from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import SetariAplicatie, UserProfile

EMAIL_TOKEN_TO_INTERNAL = {
    "[Utilizator]": "{username}",
    "[Titlu sarcină]": "{title}",
    "[Scadență]": "{due_at}",
    "[Descriere]": "{description}",
}
EMAIL_TOKEN_TO_UI = {v: k for k, v in EMAIL_TOKEN_TO_INTERNAL.items()}


def _email_template_to_ui(value: str) -> str:
    result = value or ""
    for internal, ui in EMAIL_TOKEN_TO_UI.items():
        result = result.replace(internal, ui)
    return result


def _email_template_to_internal(value: str) -> str:
    result = value or ""
    for ui, internal in EMAIL_TOKEN_TO_INTERNAL.items():
        result = result.replace(ui, internal)
    return result


class RegisterForm(UserCreationForm):
    full_name = forms.CharField(label="Nume complet", required=True)
    email = forms.EmailField(label="Email", required=True)

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def save(self, commit=True):
        user = super().save(commit=False)
        # "Nume complet" -> first_name / last_name
        parts = self.cleaned_data["full_name"].strip().split(" ", 1)
        user.first_name = parts[0][:150]
        user.last_name = parts[1][:150] if len(parts) > 1 else ""
        if commit:
            user.save()
        return user


class SettingsForm(forms.ModelForm):
    email_subject_template_ui = forms.CharField(
        label="Subiect email",
        max_length=200,
        required=False,
        widget=forms.TextInput(),
        help_text="Poți insera câmpurile disponibile de mai jos.",
    )
    email_body_template_ui = forms.CharField(
        label="Conținut email",
        required=False,
        widget=forms.Textarea(attrs={"rows": 10}),
        help_text="Folosește etichetele simple din listă, de exemplu [Titlu sarcină].",
    )

    class Meta:
        model = UserProfile
        fields = (
            "email_to",
            "default_reminder_minutes",
            "notifica_partajare",
            "email_subject_template_ui",
            "email_body_template_ui",
        )
        widgets = {
            "default_reminder_minutes": forms.NumberInput(attrs={"min": 0, "step": 1}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["email_subject_template_ui"].initial = _email_template_to_ui(
                self.instance.email_subject_template
            )
            self.fields["email_body_template_ui"].initial = _email_template_to_ui(
                self.instance.email_body_template
            )

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.email_subject_template = _email_template_to_internal(
            self.cleaned_data.get("email_subject_template_ui", "")
        )
        obj.email_body_template = _email_template_to_internal(
            self.cleaned_data.get("email_body_template_ui", "")
        )
        if commit:
            obj.save()
        return obj


class SetariAplicatieForm(forms.ModelForm):
    """Setările globale (Administrare > Setări aplicație). Parola nu se afișează niciodată."""

    parola_noua = forms.CharField(
        label="Parolă",
        required=False,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
        help_text="Lăsați gol pentru a păstra parola salvată.",
    )
    sterge_parola = forms.BooleanField(label="Șterge parola salvată", required=False)

    class Meta:
        model = SetariAplicatie
        fields = (
            "email_host",
            "email_port",
            "email_use_tls",
            "email_use_ssl",
            "email_host_user",
            "default_from_email",
            "email_timeout",
            "zile_notificare_implicit",
        )
        help_texts = {
            "email_host": "Gol = se folosesc setările din fișierul .env de pe server.",
            "default_from_email": "Adresa care apare ca expeditor (ex. taskpilot@unitate.local).",
        }

    def clean(self):
        data = super().clean()
        if data.get("email_use_tls") and data.get("email_use_ssl"):
            self.add_error("email_use_ssl", "Alegeți STARTTLS sau SSL, nu amândouă.")
        return data

    def save(self, commit=True):
        setari = super().save(commit=False)
        if self.cleaned_data.get("sterge_parola"):
            setari.seteaza_parola("")
        elif self.cleaned_data.get("parola_noua"):
            setari.seteaza_parola(self.cleaned_data["parola_noua"])
        if commit:
            setari.save()
        return setari


class ConexiuneDbForm(forms.Form):
    """Conexiunea la SQL Server (se scrie în .env; se aplică după repornirea serviciilor)."""

    host = forms.CharField(
        label="Server SQL", max_length=255, help_text="Nume sau IP (ex. 127.0.0.1 sau SRV-SQL\\INSTANTA)."
    )
    port = forms.IntegerField(label="Port", min_value=1, max_value=65535, initial=1433)
    nume = forms.CharField(label="Baza de date", max_length=128)
    utilizator = forms.CharField(label="Utilizator SQL", max_length=128)
    parola = forms.CharField(
        label="Parolă",
        required=False,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
        help_text="Gol = rămâne parola actuală.",
    )
    driver = forms.ChoiceField(label="Driver ODBC")
    salveaza_oricum = forms.BooleanField(
        label="Salvează chiar dacă testul conexiunii nu reușește", required=False
    )

    def __init__(self, *args, drivere=(), **kwargs):
        super().__init__(*args, **kwargs)
        alegeri = list(drivere)
        curent = self.initial.get("driver")
        if curent and curent not in alegeri:
            alegeri.append(curent)
        self.fields["driver"].choices = [(d, d) for d in alegeri]
