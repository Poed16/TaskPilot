"""Ce proces TaskPilot rulează: serverul web, worker-ul de notificări sau o comandă.

Fără dependențe de Django: îl folosesc și setările (numele fișierului de log), înainte de
pornirea aplicației.
"""

import os
import sys

WEB = "web"
WORKER = "worker"

ETICHETE = {WEB: "Server web", WORKER: "Notificări"}


def proces_curent() -> str:
    """„web”, „worker” sau numele comenzii manage.py (ex. „migrate”)."""
    if explicit := os.getenv("TASKPILOT_PROCES"):
        return explicit
    argumente = [os.path.basename(a).lower() for a in sys.argv]
    if any("waitress" in a for a in argumente[:1]) or "runserver" in argumente:
        return WEB
    if "run_workers" in argumente:
        return WORKER
    if argumente and argumente[0] in {"manage.py", "django-admin", "django-admin.exe"} and len(argumente) > 1:
        return argumente[1][:40]
    return "aplicatie"


def eticheta(proces: str) -> str:
    return ETICHETE.get(proces, proces)
