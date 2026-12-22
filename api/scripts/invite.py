"""Issue or revoke a first-access invitation inside the synthetic review desk."""

import os
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.owner_invites import (
    Invitations,
    InviteLimited,
    InviteUnavailable,
)
from marketplace.modules.platform.application.sellers import DeliveryUnavailable
from marketplace.modules.platform.infrastructure.mail import LocalInbox
from marketplace.modules.platform.infrastructure.owner_invites import OwnerInvites


def main() -> None:
    if os.getenv("ENVIRONMENT") not in {"test", "development"} or not os.getenv("REVIEW_PASSWORD"):
        raise SystemExit("A simulação exige o ambiente local preparado por ./dev up.")
    register = OwnerInvites(database("grade_review", "REVIEW_PASSWORD"))
    desk = Invitations(register, LocalInbox(), frozenset(os.environ["STORE_HOSTS"].split(",")))
    print("Grade Onze · Convite da titular fictícia")
    try:
        protocol = UUID(input("Protocolo aprovado > ").strip())
        address = input("Endereço completo da loja > ").strip()
        print("Enviar substitui qualquer convite anterior. Revogar invalida o convite atual.")
        choice = input("Digite enviar ou revogar. Enter cancela > ").strip()
        if choice == "enviar":
            desk.send(protocol, address)
            print("Convite enviado à caixa local. Validade de 30 minutos. A conta segue inativa.")
        elif choice == "revogar":
            if desk.revoke(protocol, address):
                print("Convite revogado.")
            else:
                print("Nenhum convite pendente para esses dados.")
        elif not choice:
            print("Operação cancelada.")
        else:
            raise ValueError
    except InviteUnavailable:
        raise SystemExit("Confira a aprovação, o endereço e o vínculo pendente da loja.") from None
    except InviteLimited:
        raise SystemExit("Aguarde um minuto. Há um limite de três envios em 15 minutos.") from None
    except DeliveryUnavailable:
        raise SystemExit("Falha na caixa local. Este envio foi invalidado.") from None
    except EOFError, ValueError:
        raise SystemExit("Dados incompletos ou divergentes. Operação cancelada.") from None
    except SQLAlchemyError:
        raise SystemExit(
            "Resultado incerto. Confira o banco e revogue antes de reenviar."
        ) from None


if __name__ == "__main__":
    main()
