def evidence_access(request):
    """Meniul Evidență apare celor cu acces (direct, prin grupuri de evidență sau administratori)."""
    user = getattr(request, "user", None)
    if not user or not getattr(user, "is_authenticated", False):
        return {"has_evidence_access": False}

    from .drepturi import are_acces

    return {"has_evidence_access": are_acces(user)}
