"""Run the synthetic team desk with the development-only review role."""

import os
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.owner_invites import InviteLimited, InviteUnavailable
from marketplace.modules.platform.application.sellers import DeliveryUnavailable
from marketplace.modules.platform.application.team_invites import TeamInvitations, TeamTarget
from marketplace.modules.platform.infrastructure.mail import LocalInbox
from marketplace.modules.platform.infrastructure.team_invites import TeamInvites


def main() -> None:
    if os.getenv("ENVIRONMENT") not in {"test", "development"} or not os.getenv("REVIEW_PASSWORD"):
        raise SystemExit("A simulação exige o ambiente local preparado por ./dev up.")
    register = TeamInvites(database("grade_review", "REVIEW_PASSWORD"))
    desk = TeamInvitations(register, LocalInbox(), frozenset(os.environ["STORE_HOSTS"].split(",")))
    print("Grade Onze · Convite de equipe fictícia para consulta")
    try:
        target = TeamTarget(
            UUID(input("Protocolo aprovado > ").strip()),
            input("Endereço completo da loja > ").strip(),
            input("E-mail fictício da pessoa convidada (.test) > "),
        )
        print(f"Loja {target.host} · Somente leitura. Reenviar substitui o convite anterior.")
        choice = input("Digite enviar ou revogar. Enter cancela > ").strip()
        if choice == "enviar":
            desk.send(target)
            print("Convite enviado à caixa local. Validade de 30 minutos.")
        elif choice == "revogar":
            if desk.revoke(target):
                print("Convite revogado.")
            else:
                print("Nenhum convite pendente para esses dados.")
        elif not choice:
            print("Operação cancelada.")
        else:
            raise ValueError
    except InviteUnavailable:
        raise SystemExit("Confira a loja, a titular ativa e o novo contato .test.") from None
    except InviteLimited:
        raise SystemExit("Limite de envios atingido. Aguarde antes de tentar novamente.") from None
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
