import json

from django import forms

from apps.nucleu.utils import este_admin

from .evidenta import (
    ANI_CERTIFICAT,
    CLASE_DETINUTE,
    CLASE_PROPUSE,
    PROBE_LICENTA,
    compune_clasa,
    compune_vechime,
    erori_date_licenta,
    imparte_clasa,
    imparte_vechime,
    valabilitate_proba,
)
from .models import (
    DREPTURI_ROL,
    AccesGrupUnitate,
    AccesUnitate,
    Clasificare,
    GrupEvidenta,
    PersoanaUnitate,
    RolEvidenta,
)

ALTA_OPTIUNE = "__alta__"


class AlegereCuTextWidget(forms.MultiWidget):
    """Listă de opțiuni + „Altă opțiune…” care deschide un câmp de text liber."""

    def __init__(self, optiuni, attrs=None):
        alegeri = [("", "---------"), *[(o, o) for o in optiuni], (ALTA_OPTIUNE, "Altă opțiune…")]
        super().__init__(
            [
                forms.Select(choices=alegeri, attrs={"data-alegere": "1"}),
                forms.TextInput(attrs={"data-alegere-text": "1", "placeholder": "Scrieți valoarea"}),
            ],
            attrs,
        )
        self.optiuni = list(optiuni)

    def decompress(self, value):
        value = (value or "").strip()
        if not value:
            return ["", ""]
        if value in self.optiuni:
            return [value, ""]
        return [ALTA_OPTIUNE, value]


class AlegereCuText(forms.MultiValueField):
    """Valoare dintr-o listă sau text liber; rezultatul este un singur text."""

    def __init__(self, optiuni, **kwargs):
        self.optiuni = list(optiuni)
        super().__init__(
            fields=[forms.CharField(required=False), forms.CharField(required=False, max_length=180)],
            widget=AlegereCuTextWidget(self.optiuni),
            require_all_fields=False,
            **kwargs,
        )

    def compress(self, data_list):
        alegere, text = [*list(data_list), "", ""][:2]
        if alegere == ALTA_OPTIUNE:
            return (text or "").strip()
        return (alegere or "").strip()

    def clean(self, value):
        rezultat = super().clean(value)
        if isinstance(value, list | tuple) and value and value[0] == ALTA_OPTIUNE and not rezultat:
            raise forms.ValidationError("Scrieți valoarea pentru „Altă opțiune”.")
        if self.required and not rezultat:
            raise forms.ValidationError("Câmp obligatoriu.")
        return rezultat


DATA_WIDGET = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")

GRADE_CHOICES = [
    ("", "---------"),
    ("General", "General"),
    ("General-locotenent", "General-locotenent"),
    ("General-maior", "General-maior"),
    ("General de flotila aeriana", "General de flotila aeriana"),
    ("Colonel", "Colonel"),
    ("Locotenent-colonel", "Locotenent-colonel"),
    ("Maior", "Maior"),
    ("Capitan", "Capitan"),
    ("Locotenent", "Locotenent"),
    ("Sublocotenent", "Sublocotenent"),
    ("Maistru militar principal", "Maistru militar principal"),
    ("Maistru militar clasa I", "Maistru militar clasa I"),
    ("Maistru militar clasa a II-a", "Maistru militar clasa a II-a"),
    ("Maistru militar clasa a III-a", "Maistru militar clasa a III-a"),
    ("Maistru militar clasa a IV-a", "Maistru militar clasa a IV-a"),
    ("Maistru militar clasa a V-a", "Maistru militar clasa a V-a"),
    ("Plutonier adjutant principal", "Plutonier adjutant principal"),
    ("Plutonier adjutant", "Plutonier adjutant"),
    ("Plutonier major", "Plutonier major"),
    ("Plutonier", "Plutonier"),
    ("Sergent major", "Sergent major"),
    ("Sergent", "Sergent"),
    ("Caporal clasa I", "Caporal clasa I"),
    ("Caporal clasa a II-a", "Caporal clasa a II-a"),
    ("Caporal clasa a III-a", "Caporal clasa a III-a"),
    ("Soldat", "Soldat"),
    ("Personal civil contractual", "Personal civil contractual"),
]


class PersoanaUnitateForm(forms.ModelForm):
    grad = AlegereCuText([v for v, _ in GRADE_CHOICES if v], label="Grad", required=False)

    # „Vechimea în activitatea aeronautică” = o singură celulă („5 ani PV C3-1678 din 01.11.2021”),
    # editată pe bucăți. Valorile în altă formă rămân editabile ca text liber.
    vechime_ani = forms.IntegerField(label="Vechime: număr de ani", min_value=0, required=False)
    vechime_pv = forms.CharField(label="Nr. PV", max_length=120, required=False)
    vechime_pv_data = forms.DateField(label="Data PV", required=False, widget=DATA_WIDGET)
    vechime_text = forms.CharField(
        label="Vechime în altă formă (text liber)",
        max_length=500,
        required=False,
        help_text="Folosit doar dacă numărul de ani nu este completat.",
    )

    date_suplimentare_json = forms.CharField(
        required=False,
        widget=forms.HiddenInput(),
    )

    class Meta:
        model = PersoanaUnitate
        fields = (
            "unitate",
            "grad",
            "nume_complet",
            "promotia",
            "specialitatea_militara",
            "functie",
            "utilizator",
            "email_notificari",
            "zile_notificare_expirare",
            "activ",
            "date_suplimentare_json",
        )

    def __init__(self, *args, unitate_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["unitate"].label = "Unitate / subunitate"
        if unitate_queryset is not None:
            self.fields["unitate"].queryset = unitate_queryset

        if self.instance and self.instance.pk:
            ani, pv, data_pv = imparte_vechime(self.instance.vechime_activitate_aeronautica)
            if ani is not None:
                self.initial.update(vechime_ani=ani, vechime_pv=pv, vechime_pv_data=data_pv)
            else:
                self.initial["vechime_text"] = self.instance.vechime_activitate_aeronautica

        if self.instance and self.instance.pk:
            self.fields["date_suplimentare_json"].initial = json.dumps(
                self.instance.date_suplimentare or {},
                ensure_ascii=False,
            )

    def clean_date_suplimentare_json(self):
        raw = (self.cleaned_data.get("date_suplimentare_json") or "").strip()
        if not raw:
            return {}
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            raise forms.ValidationError("Datele suplimentare nu au putut fi citite.") from None
        if not isinstance(value, dict):
            raise forms.ValidationError("Datele suplimentare trebuie să conțină perechi câmp/valoare.")

        cleaned = {}
        for key, val in value.items():
            key = str(key).strip()
            val = str(val).strip()
            if not key:
                continue
            if len(key) > 100:
                raise forms.ValidationError("Numele unui câmp suplimentar este prea lung.")
            cleaned[key] = val
        return cleaned

    def clean(self):
        data = super().clean()
        if data.get("vechime_ani") is None and (data.get("vechime_pv") or data.get("vechime_pv_data")):
            self.add_error("vechime_ani", "Completați numărul de ani de vechime.")
        return data

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.date_suplimentare = self.cleaned_data.get("date_suplimentare_json", {})
        ani = self.cleaned_data.get("vechime_ani")
        if ani is not None:
            obj.vechime_activitate_aeronautica = compune_vechime(
                ani, self.cleaned_data.get("vechime_pv", ""), self.cleaned_data.get("vechime_pv_data")
            )
        else:
            obj.vechime_activitate_aeronautica = (self.cleaned_data.get("vechime_text") or "").strip()
        if commit:
            obj.save()
            self.save_m2m()
        return obj


class LicentaForm(forms.ModelForm):
    """Licența persoanei - formular separat de datele persoanei și de certificat."""

    class Meta:
        model = PersoanaUnitate
        fields = (
            "data_sustinere_proba_teoretica",
            "valabilitate_proba_teoretica",
            "nr_pv_proba_teoretica",
            "data_sustinere_proba_practica",
            "valabilitate_proba_practica",
            "nr_pv_proba_practica",
        )
        # valabilitățile se completează singure din data susținerii (js/campuri.js), dar se pot
        # modifica; fără JavaScript le completează serverul (clean)
        widgets = {
            "data_sustinere_proba_teoretica": DATA_WIDGET,
            "valabilitate_proba_teoretica": forms.DateInput(
                attrs={
                    "type": "date",
                    "data-valabilitate-din": "data_sustinere_proba_teoretica",
                    "data-ani": "4",
                },
                format="%Y-%m-%d",
            ),
            "data_sustinere_proba_practica": DATA_WIDGET,
            "valabilitate_proba_practica": forms.DateInput(
                attrs={
                    "type": "date",
                    "data-valabilitate-din": "data_sustinere_proba_practica",
                    "data-ani": "2",
                },
                format="%Y-%m-%d",
            ),
        }
        help_texts = {
            "data_sustinere_proba_teoretica": "La clasa ATESTAT se completează automat cu data clasei.",
            "valabilitate_proba_teoretica": "Implicit: data susținerii + 4 ani; se poate modifica.",
            "valabilitate_proba_practica": "Implicit: data susținerii + 2 ani; se poate modifica.",
        }

    def clean(self):
        data = super().clean()
        for camp_data, camp_valabilitate, ani in PROBE_LICENTA:
            if camp_data in self.fields and camp_valabilitate in self.fields:
                data[camp_valabilitate] = valabilitate_proba(
                    data.get(camp_data),
                    data.get(camp_valabilitate),
                    getattr(self.instance, camp_data),
                    getattr(self.instance, camp_valabilitate),
                    ani,
                )
        for camp, mesaj in erori_date_licenta(data).items():
            if camp in self.fields:
                self.add_error(camp, mesaj)
            else:
                self.add_error("data_sustinere_proba_teoretica", mesaj)
        return data


class ClasificareForm(forms.ModelForm):
    # „deținută și data de aplicare a acesteia” = o singură celulă („II din 01.01.2025”),
    # editată ca două câmpuri: clasa și data (obligatorie).
    clasa_detinuta = AlegereCuText(CLASE_DETINUTE, label="Clasa deținută")
    data_clasa_detinuta = forms.DateField(
        label="Data de aplicare a clasei",
        widget=DATA_WIDGET,
    )
    clasa_propusa = AlegereCuText(CLASE_PROPUSE, label="Clasa pentru care este propus", required=False)

    field_order = [
        "numar_certificat",
        "data_emitere",
        "specialitatea_detinuta",
        "clasa_detinuta",
        "data_clasa_detinuta",
        "data_expirare",
        "clasa_propusa",
        "nr_zile_activitati_aeronautice",
        "rezultat_ultima_verificare",
        "propunerea_comisiei",
        "observatii",
    ]

    class Meta:
        model = Clasificare
        fields = (
            "numar_certificat",
            "data_emitere",
            "data_expirare",
            "specialitatea_detinuta",
            "clasa_propusa",
            "nr_zile_activitati_aeronautice",
            "rezultat_ultima_verificare",
            "propunerea_comisiei",
            "observatii",
        )
        labels = {
            "data_expirare": "Valabilitatea certificatului de atestare a calificărilor și specializărilor"
        }
        help_texts = {"data_expirare": "Implicit: data de aplicare a clasei + 4 ani; se poate modifica."}
        widgets = {
            "data_emitere": DATA_WIDGET,
            # se completează singură din data clasei (js/campuri.js), cât timp nu e schimbată de mână
            "data_expirare": forms.DateInput(
                attrs={"type": "date", "data-valabilitate-din": "data_clasa_detinuta", "data-ani": "4"},
                format="%Y-%m-%d",
            ),
            "propunerea_comisiei": forms.TextInput(
                attrs={
                    "list": "propunere-comisie-optiuni",
                    "placeholder": "Selectează sau introdu o valoare",
                    "autocomplete": "off",
                }
            ),
        }

    def __init__(self, *args, persoana=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.persoana = persoana
        if self.instance and self.instance.pk:
            clasa, data_clasa = imparte_clasa(self.instance.clasa_detinuta_data)
            self.initial.update(clasa_detinuta=clasa, data_clasa_detinuta=data_clasa)

    def clean(self):
        data = super().clean()
        emisa = data.get("data_emitere")
        if emisa and emisa.year < 2000:
            raise forms.ValidationError("Data emiterii certificatului nu este validă.")
        data_clasa = data.get("data_clasa_detinuta")
        if data_clasa and data_clasa.year < 2000:
            self.add_error("data_clasa_detinuta", "Data de aplicare a clasei nu este validă.")
        # valabilitatea: cea introdusă; lipsă sau cu doar data clasei schimbată -> data clasei + 4 ani
        data["data_expirare"] = valabilitate_proba(
            data_clasa,
            data.get("data_expirare"),
            self.instance.data_clasa_detinuta if self.instance.pk else None,
            self.instance.data_expirare if self.instance.pk else None,
            ANI_CERTIFICAT,
        )
        expira = data["data_expirare"]
        if expira and expira.year < 2000:
            self.add_error("data_expirare", "Valabilitatea certificatului nu este validă.")
        return data

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.clasa_detinuta_data = compune_clasa(
            self.cleaned_data.get("clasa_detinuta"), self.cleaned_data.get("data_clasa_detinuta")
        )
        if commit:
            obj.save()
            self.save_m2m()
        return obj


class ImportClasificariForm(forms.Form):
    fisier = forms.FileField(
        label="Fișier Excel (.xlsx sau .xls)",
    )


class _AccesForm(forms.ModelForm):
    """
    Bază pentru acordarea unui rol pe o unitate.

    Administratorul global poate orice. Un utilizator cu „Administrează accesul”
    poate lucra doar pe unitățile pe care le administrează, poate da doar roluri cu
    cel mult drepturile lui pe acea unitate și nu își poate modifica propriul acces.
    """

    camp_rol = "rol"

    def __init__(self, *args, autor=None, unitati=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.autor = autor
        if unitati is not None:
            self.fields["unitate"].queryset = unitati
        self.fields[self.camp_rol].queryset = RolEvidenta.objects.order_by("nume")
        self.fields[self.camp_rol].empty_label = None
        self.fields[self.camp_rol].label = "Rol"

    def clean(self):
        from .drepturi import Drepturi, drepturi

        data = super().clean()
        unitate, rol = data.get("unitate"), data.get(self.camp_rol)
        if self.autor is None or este_admin(self.autor) or not unitate or not rol:
            return data
        ale_mele = drepturi(self.autor, unitate)
        if not ale_mele.gestioneaza_acces:
            raise forms.ValidationError("Nu administrezi accesul pe această unitate.")
        if not ale_mele.include(Drepturi.din_rol(rol)):
            raise forms.ValidationError(
                "Rolul ales are drepturi pe care nu le ai pe această unitate; alege un rol cu mai puține drepturi."
            )
        return data


class AccesUtilizatorForm(_AccesForm):
    camp_rol = "rol_evidenta"

    class Meta:
        model = AccesUnitate
        fields = ("user", "unitate", "rol_evidenta")
        labels = {"user": "Utilizator", "unitate": "Unitate / subunitate"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from django.contrib.auth import get_user_model

        self.fields["user"].queryset = get_user_model().objects.filter(is_active=True).order_by("username")
        self.fields["rol_evidenta"].required = True

    def validate_unique(self):
        # utilizator + unitate există deja -> se actualizează rolul (în view), nu e eroare
        pass

    def clean(self):
        data = super().clean()
        if self.autor is not None and not este_admin(self.autor) and data.get("user") == self.autor:
            raise forms.ValidationError("Nu îți poți modifica propriul acces.")
        return data


class AccesGrupForm(_AccesForm):
    class Meta:
        model = AccesGrupUnitate
        fields = ("grup", "unitate", "rol")
        labels = {"grup": "Grup", "unitate": "Unitate / subunitate"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["grup"].queryset = GrupEvidenta.objects.filter(activ=True).order_by("nume")

    def validate_unique(self):
        pass


class RolEvidentaForm(forms.ModelForm):
    class Meta:
        model = RolEvidenta
        fields = ("nume", "descriere", *[camp for camp, _ in DREPTURI_ROL])


class GrupEvidentaForm(forms.ModelForm):
    class Meta:
        model = GrupEvidenta
        fields = ("nume", "descriere", "activ", "membri")
        widgets = {"membri": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from django.contrib.auth import get_user_model

        self.fields["membri"].queryset = get_user_model().objects.filter(is_active=True).order_by("username")
        self.fields[
            "membri"
        ].help_text = "Membrii primesc rolurile grupului pe unitățile lui (inclusiv notificările)."
