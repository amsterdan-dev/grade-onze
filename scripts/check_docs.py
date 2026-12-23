"""Check local Markdown targets and critical test markers on a read-only mount."""
import re
from pathlib import Path

from route_coverage import check_inventory

try:
    check_inventory()
except ValueError as error:
    raise SystemExit(str(error)) from error

for path in [*Path().glob("*.md"), *Path("docs").rglob("*.md")]:
    markdown = path.read_text(encoding="utf-8")
    if "\x00" in markdown:
        raise SystemExit(f"{path}: Markdown contém bytes nulos")
    for link in re.findall(r"\]\(([^\s)]+)", markdown):
        dest = link.partition("#")[0]
        if dest and "://" not in dest and not (path.parent / dest).exists():
            raise SystemExit(f"{path}: destino inexistente {dest}")
for root in ("api/src", "api/tests", "web/src", "web/tests", "web/e2e"):
    for path in Path(root).rglob("*"):
        if path.suffix in {".py", ".ts", ".tsx"} and re.search(
            r"pytest\.(?:mark\.)?(?:skip|xfail)|\b(?:test|describe|it)\.(?:skip|only|fixme|todo)\b",
            path.read_text(),
        ):
            raise SystemExit(f"Revise o teste desabilitado ou exclusivo em {path}")

template = Path(".github/pull_request_template.md").read_text()
for field in ("Entrega", "Critérios", "Pré-requisitos", "Resultados", "Documentos"):
    if template.splitlines().count(f"## {field}") != 1:
        raise SystemExit(f"Revise a seção {field} no modelo de PR")

decisions = Path("docs/decisoes.md").read_text()
numbers = re.findall(r"^## ADR (\d+)\b", decisions, re.MULTILINE)
duplicates = sorted({number for number in numbers if numbers.count(number) > 1})
if duplicates:
    raise SystemExit("ADRs duplicados " + ", ".join(duplicates))
