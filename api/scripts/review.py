"""Review a synthetic ownership case in the isolated Docker environment."""

import os
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.review import (
    AddressTaken,
    ReviewConflict,
    Reviews,
    ReviewUnavailable,
)
from marketplace.modules.platform.domain.review import Verdict
from marketplace.modules.platform.infrastructure.review import ReviewTransactions


def local_desk() -> Reviews:
    if os.getenv("ENVIRONMENT") not in {"test", "development"} or not os.getenv("REVIEW_PASSWORD"):
        raise SystemExit("A simulação exige o ambiente local preparado por ./dev up.")
    hosts = frozenset(os.environ["STORE_HOSTS"].split(","))
    gateway = ReviewTransactions(database("grade_review", "REVIEW_PASSWORD"))
    return Reviews(gateway.transaction, hosts)


def main() -> None:
    desk = local_desk()
    print("Grade Onze · Análise de titularidade fictícia")
    try:
        protocol = UUID(input("Protocolo da solicitação > ").strip())
        dossier = desk.inspect(protocol)
        print(f"Confecção {dossier.name} · {dossier.address} · contato confirmado")
        print("A aprovação publica o nome e o endereço. O acesso da titular ficará bloqueado.")
        address = input("Confirme o endereço completo > ").strip()
        evidence = input("Referência do parecer fictício (FIC- e seis dígitos) > ").strip()
        choice = input("Digite aprovar ou recusar. Enter cancela > ").strip()
        if not choice:
            print("Análise cancelada.")
            return
        result = desk.submit(dossier, address, evidence, choice)
    except ReviewUnavailable:
        raise SystemExit(
            "Confira o protocolo, a confirmação do contato e os hosts configurados."
        ) from None
    except ReviewConflict:
        raise SystemExit("A solicitação mudou ou já tem outra decisão. Reabra a análise.") from None
    except AddressTaken:
        raise SystemExit("O endereço já foi atribuído. A solicitação permanece pendente.") from None
    except ValueError, EOFError:
        raise SystemExit("Dados incompletos ou divergentes. Análise cancelada.") from None
    except SQLAlchemyError:
        raise SystemExit("Resultado incerto. Confira a conexão e repita os mesmos dados.") from None
    if result.verdict == Verdict.APPROVE:
        print(
            f"Aprovação registrada para {dossier.address}. Acesse a vitrine na porta de ./dev up."
        )
    else:
        print("Recusa registrada. Esta solicitação não abriu uma loja.")


if __name__ == "__main__":
    main()
