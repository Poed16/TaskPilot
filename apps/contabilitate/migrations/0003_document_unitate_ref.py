from django.db import migrations, models
import django.db.models.deletion


def map_existing_units(apps, schema_editor):
    Document = apps.get_model("contabilitate", "Document")
    Unitate = apps.get_model("taskapp", "UnitateMilitara")

    for doc in Document.objects.filter(unitate_ref__isnull=True):
        raw = (doc.unitate or "").strip()
        if not raw:
            continue

        candidates = [raw]
        compact = raw.upper().replace(" ", "")
        if compact.startswith("UM") and len(compact) > 2:
            candidates.append(compact[2:])

        unit = (
            Unitate.objects.filter(denumire__iexact=raw).first()
            or Unitate.objects.filter(indicativ__iexact=raw).first()
        )
        if unit is None:
            for candidate in candidates:
                unit = Unitate.objects.filter(indicativ__iexact=candidate).first()
                if unit:
                    break

        if unit:
            doc.unitate_ref_id = unit.id
            doc.save(update_fields=["unitate_ref"])


class Migration(migrations.Migration):

    dependencies = [
        ("taskapp", "0016_acces_contabilitate"),
        ("contabilitate", "0002_document_nume_document"),
    ]

    operations = [
        migrations.AddField(
            model_name="document",
            name="unitate_ref",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="documente_contabilitate",
                to="taskapp.unitatemilitara",
                verbose_name="Unitate / subunitate",
            ),
        ),
        migrations.RunPython(map_existing_units, migrations.RunPython.noop),
    ]
