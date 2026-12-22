"""I7. Only on the isolated test database with the previous API serving requests."""

import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection

from sqlalchemy import text

from marketplace.bootstrap.database import database

schema = database("grade_schema", "MIGRATION_PASSWORD")
target = "0003_suspension"


def read_store(host: str) -> tuple[bool, float]:
    client = HTTPConnection("previous", 8000, timeout=2)
    start = time.monotonic()
    try:
        client.request("GET", "/api/storefront", headers={"Host": host + ".localhost"})
        response = client.getresponse()
        payload = json.loads(response.read())
        ok = response.status == 200 and payload == {
            "name": {"aurora": "Aurora", "mare": "Maré"}[host]
        }
    except OSError, ValueError:
        ok = False
    finally:
        client.close()
    return ok, time.monotonic() - start


def migrate() -> int:
    result = subprocess.run(
        [sys.executable, "-m", "marketplace.bootstrap.migrate", target], timeout=23, check=False
    )
    return result.returncode


def main() -> None:
    assert os.environ["ENVIRONMENT"] == "test"
    hosts = ["aurora", "mare"] * 3
    assert all(read_store(h)[0] for h in hosts[:2])
    with ThreadPoolExecutor(max_workers=len(hosts) + 1) as pool, schema.begin() as db:
        db.execute(text("LOCK TABLE store_hosts IN ACCESS SHARE MODE"))
        started = time.monotonic()
        job = pool.submit(migrate)
        while not db.scalar(
            text("""
            SELECT EXISTS (SELECT 1 FROM pg_locks WHERE relation='store_hosts'::regclass
            AND mode='AccessExclusiveLock' AND NOT granted)
        """)
        ):
            assert not job.done(), "Não houve disputa de bloqueio"
            assert time.monotonic() - started < 12
            time.sleep(0.005)
        observed = time.monotonic()
        samples = list(pool.map(read_store, hosts))
        assert job.result(timeout=20) == 75, "Migração bloqueada deve recusar a entrega"
        errors = sum(not ok for ok, _ in samples)
        slowest = max(seconds for _, seconds in samples)
        print(
            f"I7 · {len(samples)} consultas · {errors} erros · máximo {slowest * 1000:.1f} ms · "
            f"operação {time.monotonic() - started:.2f} s"
        )
        assert time.monotonic() - observed < 3
        assert errors == 0
        assert slowest < 0.4
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0002_tasks"
        assert not db.scalar(
            text("""
            SELECT EXISTS (SELECT FROM pg_attribute WHERE attrelid='store_hosts'::regclass
            AND attname='suspension_reason' AND NOT attisdropped)
        """)
        )
    assert migrate() == 0
    with schema.begin() as db:
        first = db.scalar(
            text("SELECT xmin::text FROM alembic_version WHERE version_num=:head"), {"head": target}
        )
    assert first is not None
    assert migrate() == 0
    with schema.begin() as db:
        assert (
            db.scalar(
                text("SELECT xmin::text FROM alembic_version WHERE version_num=:head"),
                {"head": target},
            )
            == first
        )
    assert all(read_store(h)[0] for h in hosts[:2])
    print("I7 · revisão anterior preservada no bloqueio, avanço único e API anterior disponível")


if __name__ == "__main__":
    main()
