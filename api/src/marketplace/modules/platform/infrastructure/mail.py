from email.message import EmailMessage
from smtplib import SMTP
from uuid import UUID

from ..application.sellers import DeliveryUnavailable


class LocalInbox:
    """SMTP sink for disposable contacts in Docker. Never select a relay from user input."""

    def send(self, recipient: str, protocol: UUID, code: str) -> None:
        if not recipient.lower().endswith(".test"):
            raise DeliveryUnavailable
        message = EmailMessage()
        message["From"] = "Grade Onze <central@grade.example.test>"
        message["To"] = recipient
        message["Subject"] = "Confirme seu contato no Grade Onze"
        message.set_content(
            "Você solicitou uma loja de uniformes. Confira o protocolo antes de continuar.\n"
            f"Protocolo {protocol}\n\nCódigo de uso único\n{code}\n\n"
            "O código vale por 15 minutos. Digite-o somente na central do Grade Onze.\n"
            "Se não reconhece a solicitação, ignore esta mensagem. Não compartilhe o código."
        )
        try:
            with SMTP("mailpit", 1025, timeout=5) as smtp:
                smtp.send_message(message)
        except OSError:
            raise DeliveryUnavailable from None
