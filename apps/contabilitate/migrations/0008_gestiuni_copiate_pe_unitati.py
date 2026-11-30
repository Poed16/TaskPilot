# Gestiunile devin proprii fiecărei unități: lista comună (fără unitate, din 0006) se copiază
# la fiecare unitate principală, documentele trec pe copia unității lor, iar intrările comune
# rămase nefolosite se șterg.

from django.db import migrations


def copiaza_pe_unitati(apps, schema_editor):
    Gestiune = apps.get_model("contabilitate", "Gestiune")
    Document = apps.get_model("contabilitate", "Document")
    UnitateMilitara = apps.get_model("nucleu", "UnitateMilitara")

    comune = list(Gestiune.objects.filter(unitate__isnull=True).order_by("ordine", "id"))
    if not comune:
        return

    def copie(unitate_id, sursa):
        gestiune, _ = Gestiune.objects.get_or_create(
            unitate_id=unitate_id,
            categorie=sursa.categorie,
            denumire=sursa.denumire,
            defaults={"ordine": sursa.ordine, "activa": sursa.activa},
        )
        return gestiune

    for unitate_id in UnitateMilitara.objects.filter(parinte__isnull=True).values_list("id", flat=True):
        for sursa in comune:
            copie(unitate_id, sursa)

    # documentele trec pe gestiunea unității lor (denumirea salvată pe document nu se schimbă)
    for doc in Document.objects.filter(
        gestiune_ref__isnull=False, gestiune_ref__unitate__isnull=True, unitate_ref__isnull=False
    ).select_related(
        "gestiune_ref"
    ):
        doc.gestiune_ref = copie(doc.unitate_ref_id, doc.gestiune_ref)
        doc.save(update_fields=["gestiune_ref"])

    Gestiune.objects.filter(unitate__isnull=True, documente__isnull=True).delete()


def inapoi_la_lista_comuna(apps, schema_editor):
    Gestiune = apps.get_model("contabilitate", "Gestiune")
    Document = apps.get_model("contabilitate", "Document")

    def comuna(sursa):
        gestiune, _ = Gestiune.objects.get_or_create(
            unitate=None,
            categorie=sursa.categorie,
            denumire=sursa.denumire,
            defaults={"ordine": sursa.ordine, "activa": sursa.activa},
        )
        return gestiune

    for doc in Document.objects.filter(gestiune_ref__unitate__isnull=False).select_related("gestiune_ref"):
        doc.gestiune_ref = comuna(doc.gestiune_ref)
        doc.save(update_fields=["gestiune_ref"])
    for sursa in Gestiune.objects.filter(unitate__isnull=False).order_by("ordine"):
        comuna(sursa)
    Gestiune.objects.filter(unitate__isnull=False).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("contabilitate", "0007_gestiuni_pe_unitate_supervizor"),
    ]

    operations = [
        migrations.RunPython(copiaza_pe_unitati, inapoi_la_lista_comuna),
    ]
