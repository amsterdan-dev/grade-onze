"""Dados efêmeros para I3/D7. A saída vai diretamente ao PostgreSQL de teste."""

import os
import sys
from hashlib import sha256
from secrets import token_bytes

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError


def main() -> None:
    if os.environ.get("ENVIRONMENT") != "test" or sys.stdout.isatty():
        raise SystemExit("Use apenas no ensaio isolado, com saída redirecionada.")
    hasher = PasswordHasher()
    # Quatro verificadores da titular (antes, durante o intervalo, bloqueada,
    # após redefinir) e um da ex-editora cuja senha não mudou.
    previous = token_bytes(32)
    hashes = [hasher.hash(previous)]
    if not hasher.verify(hashes[0], previous):
        raise RuntimeError("Credencial inicial inválida.")
    for _ in range(4):
        secret = token_bytes(32)
        encoded = hasher.hash(secret)
        if not hasher.verify(encoded, secret):
            raise RuntimeError("Credencial de controle inválida.")
        try:
            hasher.verify(encoded, previous)
        except VerifyMismatchError:
            hashes.append(encoded)
        else:
            raise RuntimeError("A credencial anterior continuou válida.")
    # Somente verificadores. Não guardar as senhas, o cookie ou os códigos de uso único.
    print(*hashes, *(sha256(token_bytes(32)).hexdigest() for _ in range(3)), sep="\t")


if __name__ == "__main__":
    main()
