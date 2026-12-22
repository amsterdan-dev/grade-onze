import argparse
import json
from pathlib import Path

from marketplace.bootstrap.api import app


def export() -> str:
    return json.dumps(app.openapi(), sort_keys=True, ensure_ascii=False, indent=2) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    target = Path("/app/contracts/openapi.json")
    data = export()
    if args.check:
        if target.read_text(encoding="utf-8") != data:
            raise SystemExit("Contrato desatualizado. Execute ./dev contract e revise o diff.")
    else:
        target.write_text(data, encoding="utf-8")
