from decimal import Decimal

from django import forms
from django.db.models import Q
from django.forms import formset_factory

from apps.nucleu.models import UnitateMilitara

from .models import AccesContabilitate, Document, Gestiune

# câmpuri cu nume de persoane: listă din „Persoane în documente” a unității + text liber
CAMPURI_PERSOANE = {"gestionar", "primitor"}
CAMPURI_PERSOANE_MULTIPLE = {"membri_comisie"}

# Structura este preluată din cele patru machete Excel furnizate.
# Numărul de poziții nu e limitat: exportul adaugă rânduri în machetă (export.py).
SCHEMAS = {
    Document.Tip.BC: {
        "short": "BC",
        "header": [
            ("produs_lucrare", "Produs, lucrare (comandă)"),
            ("gestionar", "Gestionar"),
            ("primitor", "Primitor"),
            ("nr_comanda", "Nr. comandă"),
            ("cod_produs", "Cod produs"),
            ("cda_nr", "CDA nr."),
            ("sef_compartiment", "Șef compartiment"),
        ],
        "items": [
            ("denumire", "Denumirea materialelor", "text"),
            ("cantitate_necesara", "Cantitate necesară", "decimal"),
            ("um", "U/M", "text"),
            ("nr_fisa", "Număr fișă", "text"),
            ("categorie", "Categorie", "text"),
            ("cantitate", "Cantitate eliberată", "decimal"),
            ("pret", "Preț unitar", "decimal"),
        ],
        "money": True,
    },
    Document.Tip.BPTR: {
        "short": "BPTR",
        "header": [
            ("produs_lucrare", "Produs, lucrare (comandă)"),
            ("gestionar", "Gestionar"),
            ("primitor", "Primitor"),
            ("nr_comanda", "Nr. comandă"),
            ("cod_produs", "Cod produs"),
            ("sef_compartiment", "Șef compartiment"),
        ],
        "items": [
            ("denumire", "Denumirea materialelor", "text"),
            ("cantitate_necesara", "Cantitate necesară", "decimal"),
            ("um", "U/M", "text"),
            ("nr_fisa", "Număr fișă", "text"),
            ("categorie", "Categorie", "text"),
            ("cantitate", "Cantitate eliberată", "decimal"),
            ("pret", "Preț unitar", "decimal"),
        ],
        "money": True,
    },
    Document.Tip.BMMF: {
        "short": "BMMF",
        "header": [
            ("gestionar", "Gestionar"),
            ("primitor", "Primitor"),
            ("parte", "Subsemnații din partea"),
            ("temei", "Mijloacele fixe se predau/primesc în baza"),
            ("temei_data", "Data documentului de bază"),
            ("subunitate_predatoare", "Subunitatea predătoare"),
            ("subunitate_primitoare", "Subunitatea primitoare"),
        ],
        "items": [
            ("denumire", "Denumirea mijlocului fix", "text"),
            ("nr_inventar", "Număr de inventar", "text"),
            ("categorie", "Categorie", "text"),
            ("bucati", "Buc./cpl.", "decimal"),
            ("valoare", "Valoarea de inventar", "decimal"),
        ],
        "money": False,
    },
    Document.Tip.NRCD: {
        "short": "NRCD",
        "header": [
            ("cod_furnizor", "Cod furnizor"),
            ("cod_primitor", "Cod primitor"),
            ("nr_contract", "Nr. contract / comandă"),
            ("nr_factura", "Nr. factură / aviz de însoțire a mărfii"),
            ("cod_creditor", "Cod creditor"),
            ("membri_comisie", "Membrii comisiei de recepție"),
            ("furnizor", "Furnizor"),
            ("localitate_furnizor", "Localitatea furnizorului"),
            ("transport", "Vagon / auto nr."),
            ("documente_insotitoare", "Documente însoțitoare"),
            ("delegat", "Delegat"),
            ("gestionar", "Primit în gestiune de"),
        ],
        "items": [
            ("denumire", "Denumirea bunurilor recepționate", "text"),
            ("durata_folosinta", "Durată folosință", "text"),
            ("cod_fisa", "Cod / fișă", "text"),
            ("um", "U/M", "text"),
            ("cantitate_documente", "Cantitatea conform documentelor", "decimal"),
            ("cantitate", "Cantitate recepționată", "decimal"),
            ("pret", "Preț unitar", "decimal"),
        ],
        "money": True,
    },
}


class DocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ["data_document", "nume_document", "unitate_ref"]
        widgets = {
            "data_document": forms.DateInput(
                attrs={"type": "date"},
                format="%Y-%m-%d",
            ),
        }

    def __init__(self, *args, tip, unitate_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.tip = tip
        self.fields["nume_document"].widget.attrs.update(
            {
                "placeholder": "Ex.: Protecție mufă RJ45 CDA52",
                "autocomplete": "off",
            }
        )
        if unitate_queryset is not None:
            self.fields["unitate_ref"].queryset = unitate_queryset
        # singurul câmp obligatoriu: accesul la document se dă pe unitate
        self.fields["unitate_ref"].required = True
        self.fields["unitate_ref"].empty_label = "Selectează unitatea / subunitatea"

        actuala = self.instance.gestiune_ref if self.instance and self.instance.pk else None
        self.fields["gestiune"] = forms.ChoiceField(
            label="Gestiune",
            required=False,
            # toate gestiunile unităților permise; în pagină, campuri.js le arată doar pe ale unității alese
            choices=alegeri_gestiune(self.fields["unitate_ref"].queryset, actuala),
            initial=actuala.pk if actuala else "",
        )

        for key, label in SCHEMAS[tip]["header"]:
            attrs = {"autocomplete": "off"}
            if key in CAMPURI_PERSOANE_MULTIPLE:
                # rămâne text simplu (fără JavaScript); app.js îl transformă în listă de nume
                widget = forms.Textarea(attrs={"rows": 3, "data-persoane-multiple": "", **attrs})
                self.fields[key] = forms.CharField(
                    label=label,
                    required=False,
                    max_length=1000,
                    widget=widget,
                    help_text="Alege din listă sau scrie un nume nou și apasă Enter.",
                )
            else:
                if key in CAMPURI_PERSOANE:
                    attrs.update({"data-persoane": "", "placeholder": "Alege din listă sau scrie numele"})
                self.fields[key] = forms.CharField(
                    label=label,
                    required=False,
                    max_length=300,
                    widget=forms.TextInput(attrs=attrs),
                )

            if self.instance and self.instance.pk:
                self.fields[key].initial = self.instance.antet.get(key, "")

    def clean_gestiune(self):
        valoare = self.cleaned_data.get("gestiune")
        if not valoare:
            return None
        gestiune = Gestiune.objects.filter(pk=valoare).first()
        if gestiune is None:
            raise forms.ValidationError("Gestiunea aleasă nu mai există.")
        return gestiune

    def clean(self):
        date = super().clean()
        gestiune, unitate = date.get("gestiune"), date.get("unitate_ref")
        if gestiune and unitate and gestiune.unitate_id != unitate.id:
            self.add_error("gestiune", "Gestiunea aleasă nu aparține unității documentului.")
        return date

    def antet_json(self):
        return {key: self.cleaned_data.get(key, "") for key, _ in SCHEMAS[self.tip]["header"]}


def _gestiuni(unitati, actuala=None):
    """Gestiunile active ale unităților; cea deja aleasă rămâne și dacă a fost dezactivată."""
    filtru = Q(unitate__in=unitati, activa=True)
    if actuala is not None:
        filtru |= Q(pk=actuala.pk)
    return Gestiune.objects.filter(filtru).order_by("numar", "denumire")


def alegeri_gestiune(unitati, actuala=None):
    """Lista grupată pe categorii (Gestiuni / Depozite / Locuri de folosință)."""
    gestiuni = list(_gestiuni(unitati, actuala))
    grupuri = []
    for categorie, eticheta in Gestiune.Categorie.choices:
        optiuni = [(g.pk, g.eticheta) for g in gestiuni if g.categorie == categorie]
        if optiuni:
            grupuri.append((eticheta, optiuni))
    return [("", "Fără gestiune"), *grupuri]


def gestiuni_pe_unitati(unitati, document=None):
    """{id_unitate: [[eticheta_categorie, [[id, denumire], ...]], ...]} pentru formularul documentului."""
    actuala = document.gestiune_ref if document is not None else None
    rezultat = {str(u.id): [] for u in unitati}
    pe_unitate = {}
    for g in _gestiuni(unitati, actuala):
        pe_unitate.setdefault(str(g.unitate_id), []).append(g)
    for unitate_id, gestiuni in pe_unitate.items():
        rezultat[unitate_id] = [
            [eticheta, [[g.pk, g.eticheta] for g in gestiuni if g.categorie == categorie]]
            for categorie, eticheta in Gestiune.Categorie.choices
            if any(g.categorie == categorie for g in gestiuni)
        ]
    return rezultat


class LinieForm(forms.Form):
    def __init__(self, *args, tip, **kwargs):
        super().__init__(*args, **kwargs)
        for key, label, kind in SCHEMAS[tip]["items"]:
            if kind == "decimal":
                self.fields[key] = forms.DecimalField(
                    label=label,
                    required=False,
                    min_value=Decimal("0"),
                    max_digits=16,
                    decimal_places=4,
                    widget=forms.NumberInput(
                        attrs={
                            "min": "0",
                            "step": "any",
                            "inputmode": "decimal",
                            "autocomplete": "off",
                        }
                    ),
                )
            else:
                self.fields[key] = forms.CharField(
                    label=label,
                    required=False,
                    max_length=300,
                    widget=forms.TextInput(attrs={"autocomplete": "off"}),
                )


def _linie_goala(date):
    return all(value in (None, "", False) for key, value in date.items() if key != "DELETE")


def linii_formset(tip):
    # fără limită de poziții (Django păstrează doar plafonul tehnic de 1000 de rânduri)
    return formset_factory(LinieForm, can_delete=True, extra=1)


def pozitii_json(formset, tip):
    rows = []
    for form in formset:
        # orice câmp al poziției poate rămâne gol; se sar doar rândurile complet goale
        if not form.cleaned_data or form.cleaned_data.get("DELETE") or _linie_goala(form.cleaned_data):
            continue

        row = {}
        for key, _, _ in SCHEMAS[tip]["items"]:
            value = form.cleaned_data.get(key)
            row[key] = str(value) if isinstance(value, Decimal) else value or ""
        rows.append(row)

    return rows


class AccesContabilitateForm(forms.ModelForm):
    class Meta:
        model = AccesContabilitate
        fields = ("user", "unitate", "rol")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["unitate"].queryset = UnitateMilitara.objects.filter(
            activa=True,
            parinte__isnull=True,
        ).order_by("denumire")
