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
        self._deliver(message)

    def invite(self, recipient: str, address: str, code: str) -> None:
        if not recipient.lower().endswith(".test") or not address.endswith(".localhost"):
            raise DeliveryUnavailable
        message = EmailMessage()
        message["From"] = "Grade Onze <central@grade.example.test>"
        message["To"] = recipient
        message["Subject"] = f"Primeiro acesso da titular · {address}"
        message.set_content(
            f"Seu convite de titularidade é exclusivo da loja {address}.\n"
            "Na vitrine, abra Painel da loja e escolha Recebi um convite e Titular.\n"
            "Confira o endereço completo antes de usar o código de primeiro acesso.\n\n"
            f"{code}\n\n"
            "O convite expira em 30 minutos. Um novo convite substitui o anterior.\n"
            "Se não reconhece a loja, ignore esta mensagem. Não compartilhe o código."
        )
        self._deliver(message)

    def invite_team(self, recipient: str, address: str, code: str) -> None:
        if not recipient.lower().endswith(".test") or not address.endswith(".localhost"):
            raise DeliveryUnavailable
        message = EmailMessage()
        message["From"] = "Grade Onze <central@grade.example.test>"
        message["To"] = recipient
        message["Subject"] = f"Convite de equipe · {address}"
        message.set_content(
            f"Você recebeu um convite para consultar o painel da loja {address}.\n"
            "Confira o endereço. Na vitrine, abra Painel da loja, escolha Recebi um convite "
            "e selecione Equipe. Use o código abaixo para criar sua senha.\n\n"
            f"{code}\n\n"
            "O convite expira em 30 minutos. Um novo convite substitui o anterior.\n"
            "Se não reconhece a loja, ignore a mensagem. Não compartilhe o código."
        )
        self._deliver(message)

    def recover(self, recipient: str, address: str, code: str) -> None:
        message = self._recovery_message(recipient, address, "Recupere seu acesso")
        message.set_content(
            f"Confira o endereço da loja {address} e escolha Esqueci minha senha no painel.\n"
            "Seu código vale por 15 minutos e só pode ser usado uma vez.\n\n"
            f"{code}\n\n"
            "Não compartilhe o código. Se não pediu a troca, ignore esta mensagem."
        )
        self._deliver(message)

    def changed(self, recipient: str, address: str) -> None:
        message = self._recovery_message(recipient, address, "Senha alterada")
        message.set_content(
            f"Sua senha foi alterada e as sessões na loja {address} foram encerradas.\n"
            "Se você não fez a alteração, procure a pessoa responsável pelo ambiente de teste."
        )
        self._deliver(message)

    @staticmethod
    def _recovery_message(recipient: str, address: str, subject: str) -> EmailMessage:
        if not recipient.lower().endswith(".test") or not address.endswith(".localhost"):
            raise DeliveryUnavailable
        message = EmailMessage()
        message["From"] = "Grade Onze <central@grade.example.test>"
        message["To"] = recipient
        message["Subject"] = f"{subject} · {address}"
        return message

    @staticmethod
    def _deliver(message: EmailMessage) -> None:
        try:
            with SMTP("mailpit", 1025, timeout=5) as smtp:
                smtp.send_message(message)
        except OSError:
            raise DeliveryUnavailable from None
