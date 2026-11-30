from django.db import transaction
from django.utils import timezone

from .models import Document, Inregistrare, Registru

CHEI_APROBARE = ("aprobator_functie", "aprobator_grad", "aprobator_nume")


@transaction.atomic
def inregistreaza(document_id, operator):
    """Numărul devine definitiv doar după salvarea întregii tranzacții."""
    document = Document.objects.select_for_update().get(pk=document_id)
    if document.stare == Document.Stare.INREGISTRAT:
        return document.inregistrare
    if not document.pozitii:
        raise ValueError("Documentul trebuie să conțină cel puțin o poziție.")

    # rândul e creat de migrarea 0001; get_or_create doar pentru baze create fără migrări (teste)
    registru, _ = Registru.objects.select_for_update().get_or_create(pk=1, defaults={"ultimul_numar": 0})
    registru.ultimul_numar += 1
    registru.save(update_fields=["ultimul_numar"])
    inregistrare = Inregistrare.objects.create(
        document=document,
        numar=registru.ultimul_numar,
        data_ora=timezone.now(),
        operator=operator,
    )
    # cine aprobă (din datele unității) rămâne pe document: un document vechi se tipărește
    # cu comandantul de atunci, chiar dacă între timp s-a schimbat
    if document.unitate_ref_id:
        functie, grad, nume = document.unitate_ref.aprobare()
        if grad or nume or not any(document.antet.get(k) for k in CHEI_APROBARE):
            document.antet = {
                **document.antet,
                "aprobator_functie": functie,
                "aprobator_grad": grad,
                "aprobator_nume": nume,
            }
    document.stare = Document.Stare.INREGISTRAT
    document.save(update_fields=["stare", "antet", "modificat_la"])
    return inregistrare
