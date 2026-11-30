from django.conf import settings

from .utils import este_admin


def taskpilot(request):
    """Valori disponibile în toate șabloanele (subsolul: organizația și versiunea; rolul Admin)."""
    return {
        "TASKPILOT_VERSION": settings.TASKPILOT_VERSION,
        "ORGANIZATIE": settings.ORGANIZATIE,
        "este_admin": este_admin(getattr(request, "user", None)),
    }
