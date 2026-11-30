"""
Valabilitatea probelor licenței pornește de la data susținerii (implicit, apoi modificabilă):
„Valabilitate probă teoretică” = data susținerii + 4 ani (până acum: valabilitatea
certificatului + 4 ani, aplicată de 0003); „Valabilitate probă practică” = data susținerii + 2 ani.

- proba teoretică: valoarea venea din certificat, deci se recalculează la persoanele cu dată de
  susținere; la cele fără dată, dar cu certificat, se golește; fără certificat, rămâne;
- proba practică: se completează doar unde lipsește și există data susținerii (valorile
  introduse rămân).

Notificările se reprogramează după migrare (update.ps1: reprogrameaza_notificari_evidenta).
Reversibilă: înapoi, proba teoretică se recalculează din certificat, ca în 0003 (completările
probei practice rămân).
"""

from datetime import date

from django.db import migrations


def _plus_ani(d: date, ani: int) -> date:
    try:
        return d.replace(year=d.year + ani)
    except ValueError:  # 29 februarie
        return d.replace(year=d.year + ani, day=28)


def inainte(apps, schema_editor):
    Persoana = apps.get_model("clasificari", "PersoanaUnitate")
    Clasificare = apps.get_model("clasificari", "Clasificare")
    cu_certificat = set(
        Clasificare.objects.filter(data_expirare__isnull=False).values_list("persoana_id", flat=True)
    )
    for p in Persoana.objects.only(
        "id",
        "data_sustinere_proba_teoretica",
        "valabilitate_proba_teoretica",
        "data_sustinere_proba_practica",
        "valabilitate_proba_practica",
    ):
        campuri = {}
        if p.data_sustinere_proba_teoretica:
            teoretica = _plus_ani(p.data_sustinere_proba_teoretica, 4)
        elif p.id in cu_certificat:
            teoretica = None
        else:
            teoretica = p.valabilitate_proba_teoretica
        if teoretica != p.valabilitate_proba_teoretica:
            campuri["valabilitate_proba_teoretica"] = teoretica
        if p.data_sustinere_proba_practica and not p.valabilitate_proba_practica:
            campuri["valabilitate_proba_practica"] = _plus_ani(p.data_sustinere_proba_practica, 2)
        if campuri:
            Persoana.objects.filter(id=p.id).update(**campuri)


def inapoi(apps, schema_editor):
    Persoana = apps.get_model("clasificari", "PersoanaUnitate")
    Clasificare = apps.get_model("clasificari", "Clasificare")
    maxime = {}
    for persoana_id, expira in Clasificare.objects.filter(data_expirare__isnull=False).values_list(
        "persoana_id", "data_expirare"
    ):
        maxime[persoana_id] = max(expira, maxime.get(persoana_id, expira))
    for persoana_id, expira in maxime.items():
        Persoana.objects.filter(id=persoana_id).update(valabilitate_proba_teoretica=_plus_ani(expira, 4))


class Migration(migrations.Migration):
    dependencies = [
        ("clasificari", "0005_roluri_grupuri_evidenta"),
    ]

    operations = [migrations.RunPython(inainte, inapoi)]
