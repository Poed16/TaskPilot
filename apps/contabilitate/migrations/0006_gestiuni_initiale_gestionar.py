# Lista inițială de gestiuni (din logic.txt) și redenumirea „Predător” -> „Gestionar”
# în antetul documentelor existente. La BPTR, unde existau ambele câmpuri, rămâne unul
# singur („Gestionar”): se păstrează gestionarul, iar dacă lipsea se ia predătorul.

from django.db import migrations

GESTIUNI = [
    "Sanitar",
    "Echipament",
    "Cazarmare",
    "Alimente, MRH",
    "CL Carburanți și lubrifianți",
    "Auto",
    "Comunicații și informatică-TRS",
    "ATAM",
    "Apărare CBRN-Chimic",
    "Geniu",
    "TOPO",
    "Patrimoniu cultural",
    "Intermedia-SYS",
    "L.A.R.A",
]
DEPOZITE = [
    "Depozit UZ",
    "Depozit MRH",
    "Depozit alimente",
    "Depozit materiale consumabile",
    "Depozit a IV-a uz",
    "Depozit stoc L",
    "Depozit stoc M",
    "Depozit folosință",
    "Depozit serviciu O",
    "Depozit atipice",
]
LOCURI = [
    "Compania 1",
    "Compania 2",
    "Cp. Sprijin logistic",
    "Cp. Protecția forței",
    "Cp. 212 Apărare CBRN uz",
    "Bază sportivă",
    "A.R.T",
    "Formațiune cazarmare",
    "Cazarma 940 logistică uz",
    "Cazarma 940 940 domeniu public",
    "Cazarma 940 domeniu privat",
    "Patrimoniu cultural",
    "Casierie uz",
    "C.S.C.I. Comandament SMFA-LARA",
    "Muzeul unității",
    "Centru de informatică",
    "Cp. 1 SCZ SMFA",
    "Custodie uz",
    "Custodie muzeul național",
    "Custodie 01919",
    "Custodie 01912 Borcea",
    "Custodie 01877",
    "Custodie 01490",
    "Cp. 1 LARA SMFA",
    "Cp. 1 INTRANET SMFA",
    "Cp. 1 Magnetotecă SMFA",
    "Intermedia-SYS",
]


def adauga_gestiuni(apps, schema_editor):
    Gestiune = apps.get_model("contabilitate", "Gestiune")
    ordine = 0
    for categorie, nume in (("GESTIUNE", GESTIUNI), ("DEPOZIT", DEPOZITE), ("LOC_FOLOSINTA", LOCURI)):
        for denumire in nume:
            ordine += 10
            Gestiune.objects.get_or_create(categorie=categorie, denumire=denumire, defaults={"ordine": ordine})


def predator_in_gestionar(apps, schema_editor):
    Document = apps.get_model("contabilitate", "Document")
    for doc in Document.objects.all().only("id", "antet"):
        antet = dict(doc.antet or {})
        if "predator" not in antet:
            continue
        predator = antet.pop("predator") or ""
        if not (antet.get("gestionar") or "").strip():
            antet["gestionar"] = predator
        Document.objects.filter(pk=doc.pk).update(antet=antet)


def gestionar_in_predator(apps, schema_editor):
    # înapoi: BC și BMMF aveau doar „predator”; BPTR avea ambele câmpuri
    Document = apps.get_model("contabilitate", "Document")
    for doc in Document.objects.all().only("id", "tip", "antet"):
        antet = dict(doc.antet or {})
        if doc.tip == "NRCD" or "gestionar" not in antet:
            continue
        if doc.tip == "BPTR":
            antet["predator"] = antet.get("gestionar", "")
        else:
            antet["predator"] = antet.pop("gestionar")
        Document.objects.filter(pk=doc.pk).update(antet=antet)


class Migration(migrations.Migration):
    dependencies = [
        ("contabilitate", "0005_gestiuni_persoane"),
    ]

    operations = [
        migrations.RunPython(adauga_gestiuni, migrations.RunPython.noop),
        migrations.RunPython(predator_in_gestionar, gestionar_in_predator),
    ]
