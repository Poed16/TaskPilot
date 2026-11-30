"""
Criptarea valorilor secrete păstrate în baza de date (ex. parola serverului de email).

AES-GCM cu o cheie derivată din SECRET_KEY: cine are doar baza de date (ex. un
backup) nu vede parola. Dacă SECRET_KEY se schimbă, parola nu mai poate fi
citită și trebuie introdusă din nou în Setări aplicație.
"""

import base64
import hashlib

from Crypto.Cipher import AES
from django.conf import settings


def _cheie() -> bytes:
    return hashlib.sha256(("taskpilot-setari:" + settings.SECRET_KEY).encode()).digest()


def cripteaza(text: str) -> str:
    if not text:
        return ""
    cifru = AES.new(_cheie(), AES.MODE_GCM)
    date, eticheta = cifru.encrypt_and_digest(text.encode("utf-8"))
    return base64.b64encode(cifru.nonce + eticheta + date).decode("ascii")


def decripteaza(valoare: str) -> str | None:
    """Textul inițial; None dacă nu poate fi citit (ex. SECRET_KEY schimbat)."""
    if not valoare:
        return ""
    try:
        brut = base64.b64decode(valoare)
        nonce, eticheta, date = brut[:16], brut[16:32], brut[32:]
        return AES.new(_cheie(), AES.MODE_GCM, nonce=nonce).decrypt_and_verify(date, eticheta).decode("utf-8")
    except ValueError, KeyError:
        return None
