"""Ajutoare pentru teste."""

import secrets


def parola_test() -> str:
    """
    O parolă aleatoare, generată la rularea testelor.

    În cod nu se scriu parole, nici măcar de test: scanerele de secrete (ex. GitGuardian)
    nu le pot deosebi de cele reale și le semnalează.
    """
    return "Tp!" + secrets.token_urlsafe(18)
