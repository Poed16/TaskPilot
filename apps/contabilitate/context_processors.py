from apps.nucleu.utils import este_admin


def accounting_access(request):
    user = getattr(request, "user", None)
    has_accounting = has_lists = False

    if user and getattr(user, "is_authenticated", False):
        has_accounting = bool(este_admin(user) or user.acces_contabilitate.exists())
        # „Persoane și gestiuni” apare doar supervizorilor (pe cel puțin o unitate) și administratorului
        has_lists = bool(este_admin(user) or user.acces_contabilitate.filter(rol="SUPERVIZOR").exists())

    return {"has_accounting_access": has_accounting, "has_accounting_lists": has_lists}
