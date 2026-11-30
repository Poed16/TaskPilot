import base64
import hashlib
import smtplib
import ssl

from Crypto.Hash import MD4

_original_hashlib_new = hashlib.new


def _hashlib_new_with_md4(name, data=b"", **kwargs):
    if name.lower() == "md4":
        return MD4.new(data=data)
    return _original_hashlib_new(name, data, **kwargs)


hashlib.new = _hashlib_new_with_md4

# importurile de mai jos vin după înlocuirea hashlib.new (MD4 pentru NTLM pe Python 3.12+)
from django.core.mail.backends.smtp import EmailBackend as DjangoSMTPBackend  # noqa: E402
from ntlm_auth.ntlm import NtlmContext  # noqa: E402


def _setari_email():
    """Setările serverului de email din aplicație, sau None (atunci: cele din .env)."""
    try:
        from apps.nucleu.models import SetariAplicatie

        setari = SetariAplicatie.objects.filter(pk=1).first()
    except Exception:  # ex. tabela nu există încă (înainte de migrare)
        return None
    return setari if setari and setari.email_din_aplicatie else None


class NTLMEmailBackend(DjangoSMTPBackend):
    """
    SMTP cu autentificare NTLM (Exchange). Serverul, portul, contul și expeditorul vin
    din Administrare > Setări aplicație când sunt completate acolo, altfel din .env.
    """

    def __init__(self, *args, **kwargs):
        self._expeditor = ""
        setari = _setari_email()
        if setari is not None:
            parola = setari.parola()
            if parola is None:
                if kwargs.get("fail_silently"):
                    parola = ""  # emailurile „dacă se poate” nu opresc pagina; autentificarea va eșua discret
                else:
                    raise smtplib.SMTPException(
                        "Parola serverului de email nu poate fi citită (SECRET_KEY s-a schimbat); "
                        "introduceți-o din nou în Setări aplicație."
                    )
            kwargs.setdefault("host", setari.email_host.strip())
            kwargs.setdefault("port", setari.email_port)
            kwargs.setdefault("username", setari.email_host_user)
            kwargs.setdefault("password", parola)
            kwargs.setdefault("use_tls", setari.email_use_tls)
            kwargs.setdefault("use_ssl", setari.email_use_ssl)
            kwargs.setdefault("timeout", setari.email_timeout)
            self._expeditor = setari.default_from_email.strip()
        super().__init__(*args, **kwargs)

    def send_messages(self, email_messages):
        from django.conf import settings

        if self._expeditor:
            for mesaj in email_messages:
                if not mesaj.from_email or mesaj.from_email == settings.DEFAULT_FROM_EMAIL:
                    mesaj.from_email = self._expeditor
        return super().send_messages(email_messages)

    def open(self):
        if self.connection:
            return False

        try:
            if self.use_ssl:
                self.connection = smtplib.SMTP_SSL(
                    self.host, self.port, timeout=self.timeout, context=ssl.create_default_context()
                )
            else:
                self.connection = smtplib.SMTP(self.host, self.port, timeout=self.timeout)

            self.connection.ehlo()

            if self.use_tls and not self.use_ssl:
                context = ssl.create_default_context()
                self.connection.starttls(context=context)
                self.connection.ehlo()

            if self.username and self.password:
                self._ntlm_authenticate()

            return True

        except OSError:
            if not self.fail_silently:
                raise

    def _ntlm_authenticate(self):
        username = self.username
        domain = ""

        if "\\" in username:
            domain, username = username.split("\\", 1)
        elif "@" in username:
            username_only, domain_name = username.split("@", 1)
            username = username_only
            domain = domain_name.split(".")[0]

        ctx = NtlmContext(username=username, password=self.password, domain=domain)

        negotiate = ctx.step()

        negotiate64 = base64.b64encode(negotiate).decode("ascii")

        code, response = self.connection.docmd("AUTH", "NTLM " + negotiate64)

        if code != 334:
            raise smtplib.SMTPAuthenticationError(code, response)

        challenge = base64.b64decode(response)

        authenticate = ctx.step(challenge)
        authenticate64 = base64.b64encode(authenticate).decode("ascii")

        code, response = self.connection.docmd(authenticate64)

        if code != 235:
            raise smtplib.SMTPAuthenticationError(code, response)
