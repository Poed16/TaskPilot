"""
Regulile evidenței 2026 aplicate datelor existente.

1. „Nr. zile activități aeronautice desfășurate” = 30 pentru toate certificatele
   (și 30 implicit pentru cele noi).
2. „Clasa pentru care este propus”: denumiri corecte („Obtine III” / „Obține III”
   -> „Obținere III”, „Menține I” -> „Menținere I” ...); restul rămâne neschimbat.
3. „Valabilitate probă teoretică” = valabilitatea certificatului + 4 ani (cea mai
   recentă); valabilitatea certificatelor rămâne neschimbată. Persoanele fără
   certificat își păstrează valoarea.
4. Când clasa deținută este ATESTAT, data ei devine „Data susținere probă teoretică”.

Regulile sunt copiate aici (nu importate din aplicație), ca migrarea să facă
mereu exact același lucru. Nu se poate inversa automat: valorile vechi de la
pct. 1 se pierd; update.ps1 face backup complet înainte de migrare.
"""

import re
from datetime import datetime

from django.db import migrations, models

_RE_CLASA = re.compile(r"^\s*(?P<clasa>.*?)\s+din\s+(?P<data>\d{1,2}\.\d{1,2}\.\d{4})\s*$", re.IGNORECASE)
_RE_PROPUSA = re.compile(
    r"^\s*(obține|obtine|obținere|obtinere|menține|mentine|menținere|mentinere)\s+(.+?)\s*$", re.IGNORECASE
)
_CLASE = {"ATESTAT", "III", "II", "I"}


def _clasa_si_data(text):
    m = _RE_CLASA.match(text or "")
    if not m:
        return (text or "").strip(), None
    try:
        return m["clasa"].strip(), datetime.strptime(m["data"], "%d.%m.%Y").date()
    except ValueError:
        return (text or "").strip(), None


def _propusa(text):
    text = (text or "").strip()
    m = _RE_PROPUSA.match(text)
    if not m:
        return text
    actiune = "Obținere" if m[1].lower().startswith("ob") else "Menținere"
    clasa = re.sub(r"\s+", "", m[2]).upper()
    return f"{actiune} {clasa if clasa in _CLASE else m[2].strip()}"


def _plus_ani(d, ani):
    try:
        return d.replace(year=d.year + ani)
    except ValueError:  # 29 februarie
        return d.replace(year=d.year + ani, day=28)


def aplica(apps, schema_editor):
    Clasificare = apps.get_model("clasificari", "Clasificare")
    PersoanaUnitate = apps.get_model("clasificari", "PersoanaUnitate")
    db = schema_editor.connection.alias

    Clasificare.objects.using(db).update(nr_zile_activitati_aeronautice=30)

    for c in Clasificare.objects.using(db).exclude(clasa_propusa=""):
        nou = _propusa(c.clasa_propusa)
        if nou != c.clasa_propusa:
            Clasificare.objects.using(db).filter(pk=c.pk).update(clasa_propusa=nou)

    persoane = {}
    for persoana_id, valabilitate, clasa_data in Clasificare.objects.using(db).values_list(
        "persoana_id", "data_expirare", "clasa_detinuta_data"
    ):
        p = persoane.setdefault(persoana_id, {"valabilitate": [], "atestat": []})
        if valabilitate:
            p["valabilitate"].append(valabilitate)
        clasa, data = _clasa_si_data(clasa_data)
        if data and re.sub(r"\s+", "", clasa).upper() == "ATESTAT":
            p["atestat"].append(data)

    for persoana_id, p in persoane.items():
        campuri = {}
        if p["valabilitate"]:
            campuri["valabilitate_proba_teoretica"] = _plus_ani(max(p["valabilitate"]), 4)
        if p["atestat"]:
            campuri["data_sustinere_proba_teoretica"] = max(p["atestat"])
        if campuri:
            PersoanaUnitate.objects.using(db).filter(pk=persoana_id).update(**campuri)


class Migration(migrations.Migration):
    dependencies = [
        ("clasificari", "0002_persoana_nr_pv_probe"),
    ]

    operations = [
        migrations.AlterField(
            model_name="clasificare",
            name="nr_zile_activitati_aeronautice",
            field=models.PositiveIntegerField(
                blank=True, default=30, null=True, verbose_name="Nr. zile activități aeronautice desfășurate"
            ),
        ),
        migrations.RunPython(aplica, migrations.RunPython.noop),
    ]
