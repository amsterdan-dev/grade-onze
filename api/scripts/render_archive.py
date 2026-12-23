"""Export both exact approved faces from the isolated restoration feed."""

import json
import os
import sys
from uuid import UUID

from marketplace.modules.artwork.domain.render import panel


def main() -> None:
    if os.environ.get("ENVIRONMENT") != "test":
        raise SystemExit("Use somente o banco de ensaio.")
    seen: set[str] = set()
    for line in sys.stdin:
        store, campaign, proof, revision, grid, group, sponsor, title = json.loads(line)
        ref = str(UUID(proof))
        path = f"{UUID(store)}-{UUID(campaign)}-{ref}"
        revision, grid = int(revision), int(grid)
        identity = f"{ref[:8]} · ARTE {revision} · GRADE {grid}"
        for face in ("front", "back"):
            name = f"{path}.{revision}.{grid}.{face}.svg"
            if name in seen:
                raise SystemExit("Versão de arte repetida.")
            seen.add(name)
            uri = panel(group, sponsor, title, identity, face == "back")
            print(name, uri.split(",", 1)[1])
    if not seen:
        raise SystemExit("Faltou a arte aprovada.")
    print("END", len(seen))


if __name__ == "__main__":
    main()
