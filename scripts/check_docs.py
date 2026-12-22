"""Check local Markdown targets and critical test markers on a read-only mount."""
import re
from pathlib import Path

for path in [*Path().glob("*.md"), *Path("docs").rglob("*.md")]:
    for link in re.findall(r"\]\(([^\s)]+)", path.read_text()):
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
