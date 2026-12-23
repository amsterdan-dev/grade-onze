"""Máquinas idênticas e testemunha de rede do ensaio I4. Nenhum dado real."""

import errno
import socket
import sys
from collections import Counter
from pathlib import Path
from socketserver import StreamRequestHandler, TCPServer
from time import monotonic, sleep
from typing import ClassVar

PORT = 8080
PENDING = Path("/tmp/grade-pending")
SERVICES = ("storage", "queue", "payment", "email")
OPERATIONS = ("write", *SERVICES)


class Witness(StreamRequestHandler):
    attempts: ClassVar[Counter[tuple[str, str]]] = Counter()
    effects: ClassVar[set[str]] = set()

    def handle(self) -> None:
        address = self.client_address[0]
        operation = self.rfile.readline(64).decode("ascii").strip()
        if operation.startswith("counts ") and address == "127.0.0.1":
            # Não aceitar uma origem autodeclarada na requisição de escrita.
            peer = operation.split()[1]
            attempts = [self.attempts[peer, name] for name in OPERATIONS]
            unexpected = self.attempts.total() - sum(attempts)
            values = [*attempts, unexpected, len(self.effects)]
            self.wfile.write((" ".join(map(str, values)) + "\n").encode("ascii"))
        elif operation in OPERATIONS:
            # Há um único pedido no ensaio. Mesmo o reenvio conta por origem TCP.
            self.attempts[address, operation] += 1
            self.effects.add(operation)
            self.wfile.write(b"ok\n")


def send(host: str, operation: str) -> str:
    socket.inet_pton(socket.AF_INET, host)
    with socket.create_connection((host, PORT), timeout=1) as connection:
        connection.sendall((operation + "\n").encode("ascii"))
        with connection.makefile("rb") as response:
            return response.readline(128).decode("ascii").strip()


def attempt(host: str, operation: str) -> bool:
    try:
        result = send(host, operation)
    except OSError as error:
        if isinstance(error, TimeoutError) or error.errno in (
            errno.ENETUNREACH,
            errno.EHOSTUNREACH,
        ):
            return False
        raise
    if result != "ok":
        raise RuntimeError("Resposta inválida na prova de isolamento.")
    return True


def counts(peer: str) -> str:
    socket.inet_pton(socket.AF_INET, peer)
    deadline = monotonic() + 5
    while True:
        try:
            return send("127.0.0.1", f"counts {peer}")
        except ConnectionRefusedError:
            if monotonic() >= deadline:
                raise
            sleep(0.05)


def main(args: list[str]) -> None:
    match args:
        case ["serve"]:
            with TCPServer(("0.0.0.0", PORT), Witness) as server:
                server.serve_forever()
        case ["seed"]:
            PENDING.touch(exist_ok=False)
        case ["write", host]:
            print(1, int(not attempt(host, "write")))
        case ["work", host]:
            if not PENDING.exists():
                raise RuntimeError("A tarefa pendente foi perdida.")
            # Simular uma resposta perdida. Repetir inclusive depois do primeiro sucesso.
            results = [attempt(host, service) for _ in range(2) for service in SERVICES]
            if all(results):
                PENDING.unlink()
            print(len(results), results.count(False), int(PENDING.exists()))
        case ["counts", peer]:
            print(counts(peer))
        case _:
            raise SystemExit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
