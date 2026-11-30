from .models import UnitateMilitara


def este_admin(user) -> bool:
    """Administratorul TaskPilot: superuser sau utilizator cu rolul Admin (din aplicație)."""
    if not user or not getattr(user, "is_authenticated", False) or not user.is_active:
        return False
    if user.is_superuser:
        return True
    profil = getattr(user, "profile", None)
    return bool(profil and profil.este_admin)


def email_for_user(user) -> str:
    # 1) profile.email_to
    prof = getattr(user, "profile", None)
    email_to = (getattr(prof, "email_to", "") or "").strip()
    if email_to:
        return email_to

    # 2) fallback la user.email
    return (getattr(user, "email", "") or "").strip()


def descendant_unit_ids(unitate):
    """ID-ul unității plus ale tuturor subunităților active."""
    ids = {unitate.id}
    frontier = [unitate.id]
    while frontier:
        children = list(
            UnitateMilitara.objects.filter(
                activa=True,
                parinte_id__in=frontier,
            ).values_list("id", flat=True)
        )
        children = [x for x in children if x not in ids]
        if not children:
            break
        ids.update(children)
        frontier = children
    return ids


def ancestor_unit_ids(unitate):
    """ID-ul unității plus ale tuturor unităților părinte."""
    ids = []
    current = unitate
    seen = set()
    while current and current.id not in seen:
        seen.add(current.id)
        ids.append(current.id)
        if not current.parinte_id:
            break
        current = UnitateMilitara.objects.filter(id=current.parinte_id).first()
    return ids
