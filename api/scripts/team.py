"""Simulate a team change with a technical account in a disposable local store."""

import os
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.owner_invites import InviteUnavailable
from marketplace.modules.platform.application.team_access import (
    AccessConflict,
    TeamAccess,
    Unavailable,
)
from marketplace.modules.platform.domain.team_access import Access, Action
from marketplace.modules.platform.infrastructure.team_access import TeamAccessJournal


def main() -> None:
    if os.getenv("ENVIRONMENT") not in {"test", "development"} or not os.getenv("REVIEW_PASSWORD"):
        raise SystemExit("A simulação exige o ambiente local preparado por ./dev up.")
    journal = TeamAccessJournal(database("grade_review", "REVIEW_PASSWORD"))
    desk = TeamAccess(journal, frozenset(os.environ["STORE_HOSTS"].split(",")))
    print("Grade Onze · Equipe fictícia")
    try:
        protocol = UUID(input("Protocolo aprovado > ").strip())
        host = input("Endereço completo da loja > ").strip()
        recipient = input("E-mail fictício da pessoa afetada > ")
        principal = input("E-mail fictício da titular atual ou recibo para conferir > ").strip()
        if principal == "recibo":
            reference = input("Referência da decisão > ").strip()
            result = desk.receipt(protocol, host, recipient, reference)
            if result is None:
                print("Decisão não localizada. Confira os dados antes de repetir.")
            else:
                label = {
                    Access.OWNER: "transferência de titularidade",
                    Access.EDITOR: "edição do nome",
                    Access.READER: "somente leitura",
                    Access.INACTIVE: "remoção",
                }[result]
                print(f"Decisão registrada · {label}. O acesso atual pode ter mudado.")
            return
        preview = desk.inspect(protocol, host, principal, recipient)
        current = "edição do nome" if preview.access == Access.EDITOR else "somente leitura"
        print(f"{preview.host} · {preview.recipient} · {current}")
        choice = input("editar, consultar, remover ou transferir. Enter cancela > ").strip()
        if not choice:
            print("Operação cancelada.")
            return
        action = Action(choice)
        print(
            {
                Action.EDIT: "A pessoa poderá editar o nome público da loja.",
                Action.READ: "A pessoa voltará a ter apenas leitura.",
                Action.REMOVE: "A pessoa perderá o acesso. O vínculo inativo ficará no histórico.",
                Action.TRANSFER: (
                    "A outra pessoa assume a titularidade. Ambas ficam em leitura, "
                    "perdem as sessões e os convites pendentes da equipe são invalidados."
                ),
            }[action]
        )
        print("A mudança encerra as sessões da pessoa afetada nesta loja.")
        reference = input("Referência fictícia inédita (FIC- e seis dígitos) > ").strip()
        phrase = input("Confirme digitando a ação, a loja e o e-mail de destino, com espaços > ")
        desk.apply(preview, action, reference, phrase)
        print(f"Alteração registrada sob {reference}.")
    except Unavailable, InviteUnavailable:
        raise SystemExit("Confira a loja, a titular e o outro vínculo ativo.") from None
    except AccessConflict:
        raise SystemExit(
            "A equipe mudou ou a referência já foi usada. Confira a decisão."
        ) from None
    except ValueError, EOFError:
        raise SystemExit("Dados ou confirmação divergentes. Operação cancelada.") from None
    except SQLAlchemyError:
        raise SystemExit(
            "Resultado incerto. Confira o histórico antes de uma nova decisão."
        ) from None


if __name__ == "__main__":
    main()
