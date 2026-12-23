"""Confronta a árvore gerada, as declarações locais e o inventário de páginas."""

import re
from pathlib import Path

HEADING = "## Rotas de página"
COLUMNS = "| Rota | Responsável | Tarefa principal | Cenário visual | Conferência |"
DIVIDER = "| --- | --- | --- | --- | --- |"
REFERENCE = re.compile(
    r"\[[^\]]+\]\(\.\./web/e2e/visual\.spec\.ts-snapshots/([\w-]+-linux\.png)\)"
)


def pages(tree: str, source: str) -> set[str]:
    section = re.search(r"export interface FileRoutesById\s*\{(.*?)\n\}", tree, re.S)
    if not section or "__root__:" not in section[1]:
        raise ValueError("Árvore do TanStack Router ausente ou em formato desconhecido")
    ids = set(re.findall(r"""^\s*['"](/[^'"]*)['"]\s*:\s*typeof """, section[1], re.M))
    declaration = r"""\bcreate(?:Lazy)?FileRoute\s*\(\s*['"](/[^'"]*)['"]\s*,?\s*\)"""
    declared = set(re.findall(declaration, source))
    if not ids or ids != declared:
        raise ValueError(f"Atualize routeTree.gen.ts para as rotas {sorted(ids ^ declared)}")
    return ids


def check_routes(tree: str, source: str, inventory: str, snapshots: set[str]) -> None:
    routes = pages(tree, source)
    lines = inventory.splitlines()
    if lines.count(HEADING) != 1 or lines.count(COLUMNS) != 1:
        raise ValueError("Confira o título e as colunas do inventário em docs/interface.md")
    start = lines.index(COLUMNS)
    if lines.index(HEADING) >= start or lines[start + 1 : start + 2] != [DIVIDER]:
        raise ValueError("Tabela de rotas inválida")
    seen: set[str] = set()
    for row in lines[start + 2 :]:
        if not row.startswith("|"):
            break
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        if len(cells) != 5 or not re.fullmatch(r"`/[^\s`]*`", cells[0]):
            raise ValueError(f"Linha de rota inválida {row}")
        route = cells[0][1:-1]
        if route in seen:
            raise ValueError(f"Rota repetida no inventário {route}")
        for value in cells[1:]:
            empty = not any(c.isalpha() for c in value)
            if empty or value.casefold() in {"todo", "pendente", "tbd"}:
                raise ValueError(f"Falta preencher o inventário da rota {route}")
        reference = REFERENCE.fullmatch(cells[3])
        if not reference or reference[1] not in snapshots:
            raise ValueError(f"Falta referência visual para a rota {route}")
        seen.add(route)
    if seen != routes:
        raise ValueError(
            f"Rotas sem inventário {sorted(routes - seen)}. "
            f"Entradas sem rota {sorted(seen - routes)}"
        )


def check_inventory() -> None:
    web = Path("web")
    code = web / "src"
    sources = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (code / "routes").rglob("*")
        if path.suffix in {".tsx", ".ts", ".jsx", ".js"} and path.is_file()
    )
    snapshots = web / "e2e/visual.spec.ts-snapshots"
    check_routes(
        (code / "routeTree.gen.ts").read_text(encoding="utf-8"),
        sources,
        Path("docs/interface.md").read_text(encoding="utf-8"),
        {path.name for path in snapshots.glob("*-linux.png") if path.is_file()},
    )
