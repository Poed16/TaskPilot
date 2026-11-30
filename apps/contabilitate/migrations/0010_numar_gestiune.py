# Gestiunile primesc numărul din lista unității, pe categorie (1. Sanitar, 2. Echipament ...;
# 1. Depozit UZ ...). Intrările din lista implicită primesc numărul din logic.txt, cele adăugate
# de utilizatori urmează după. Documentele cu gestiune din listă își păstrează denumirea cu număr.

from django.db import migrations, models

GESTIUNI = [
    "Sanitar", "Echipament", "Cazarmare", "Alimente, MRH", "CL Carburanți și lubrifianți", "Auto",
    "Comunicații și informatică-TRS", "ATAM", "Apărare CBRN-Chimic", "Geniu", "TOPO",
    "Patrimoniu cultural", "Intermedia-SYS", "L.A.R.A",
]
DEPOZITE = [
    "Depozit UZ", "Depozit MRH", "Depozit alimente", "Depozit materiale consumabile",
    "Depozit a IV-a uz", "Depozit stoc L", "Depozit stoc M", "Depozit folosință",
    "Depozit serviciu O", "Depozit atipice",
]
LOCURI = [
    "Compania 1", "Compania 2", "Cp. Sprijin logistic", "Cp. Protecția forței",
    "Cp. 212 Apărare CBRN uz", "Bază sportivă", "A.R.T", "Formațiune cazarmare",
    "Cazarma 940 logistică uz", "Cazarma 940 940 domeniu public", "Cazarma 940 domeniu privat",
    "Patrimoniu cultural", "Casierie uz", "C.S.C.I. Comandament SMFA-LARA", "Muzeul unității",
    "Centru de informatică", "Cp. 1 SCZ SMFA", "Custodie uz", "Custodie muzeul național",
    "Custodie 01919", "Custodie 01912 Borcea", "Custodie 01877", "Custodie 01490", "Cp. 1 LARA SMFA",
    "Cp. 1 INTRANET SMFA", "Cp. 1 Magnetotecă SMFA", "Intermedia-SYS",
]
NUMERE = {
    "GESTIUNE": {d: i for i, d in enumerate(GESTIUNI, start=1)},
    "DEPOZIT": {d: i for i, d in enumerate(DEPOZITE, start=1)},
    "LOC_FOLOSINTA": {d: i for i, d in enumerate(LOCURI, start=1)},
}


def numeroteaza(apps, schema_editor):
    Gestiune = apps.get_model("contabilitate", "Gestiune")
    Document = apps.get_model("contabilitate", "Document")

    grupuri = {}
    for g in Gestiune.objects.order_by("ordine", "id"):
        grupuri.setdefault((g.unitate_id, g.categorie), []).append(g)
    for (_, categorie), lista in grupuri.items():
        implicite = NUMERE.get(categorie, {})
        urmatorul = max(implicite.values(), default=0)
        for g in lista:
            if g.denumire in implicite:
                g.numar = implicite[g.denumire]
            else:
                urmatorul += 1
                g.numar = urmatorul
            g.save(update_fields=["numar"])

    for doc in Document.objects.filter(gestiune_ref__isnull=False).select_related("gestiune_ref"):
        doc.gestiune = f"{doc.gestiune_ref.numar}. {doc.gestiune_ref.denumire}"
        doc.save(update_fields=["gestiune"])


def inapoi(apps, schema_editor):
    Document = apps.get_model("contabilitate", "Document")
    for doc in Document.objects.filter(gestiune_ref__isnull=False).select_related("gestiune_ref"):
        doc.gestiune = doc.gestiune_ref.denumire
        doc.save(update_fields=["gestiune"])


class Migration(migrations.Migration):
    dependencies = [
        ("contabilitate", "0009_scoate_bifa_liste"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="gestiune",
            options={"ordering": ["numar", "denumire"], "verbose_name": "Gestiune", "verbose_name_plural": "Gestiuni"},
        ),
        migrations.AddField(
            model_name="gestiune",
            name="numar",
            field=models.PositiveIntegerField(default=0, verbose_name="Număr"),
        ),
        migrations.RunPython(numeroteaza, inapoi),
    ]
