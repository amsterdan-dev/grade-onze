"""Exercise the same Import Linter contracts as the source, in a synthetic package."""

import os
import subprocess
from pathlib import Path

import pytest


def run_linter(root: Path, *, source: str, statement: str) -> subprocess.CompletedProcess[str]:
    for module in ("platform", "orders"):
        base = root / "marketplace" / "modules" / module
        for layer in ("domain", "application", "presentation", "infrastructure"):
            (base / layer).mkdir(parents=True)
        (base / "public.py").write_text("from . import application\n")
    for folder in ("integrations", "bootstrap"):
        (root / "marketplace" / folder).mkdir()
    for path in root.rglob("*"):
        if path.is_dir():
            (path / "__init__.py").touch()
    (root / "marketplace" / source / "example.py").write_text(statement + "\n")
    (root / "pyproject.toml").write_bytes(Path("pyproject.toml").read_bytes())
    return subprocess.run(
        ["lint-imports", "--no-cache"],
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(root), "NO_COLOR": "1"},
        text=True,
        capture_output=True,
        check=False,
    )


@pytest.mark.parametrize(
    ("source", "statement", "broken"),
    [
        ("modules/platform/application", "from .. import domain", ""),
        ("modules/platform/infrastructure", "from .. import application", ""),
        ("integrations", "from marketplace.modules.orders import public", ""),
        ("modules/platform/domain", "import fastapi", "Dominio puro"),
        ("modules/platform/application", "from .. import infrastructure", "Aplicacao isolada"),
        ("modules/platform/presentation", "import sqlalchemy", "HTTP sem persistencia"),
        ("modules/platform/domain", "from ...orders import public", "Contextos independentes"),
        (
            "integrations",
            "from marketplace.modules.orders import domain",
            "Integracao pela interface publica",
        ),
    ],
)
def test_import_boundaries(tmp_path: Path, source: str, statement: str, broken: str) -> None:
    result = run_linter(tmp_path, source=source, statement=statement)
    log = result.stdout + result.stderr
    assert result.returncode == int(bool(broken)), log
    if broken:
        assert f"{broken} BROKEN" in log, log
