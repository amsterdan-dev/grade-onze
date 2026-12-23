"""Contraprovas do inventário em memória, sem alterar a árvore do projeto."""

import unittest

from route_coverage import check_routes

TREE = """export interface FileRoutesById {
  __root__: typeof rootRouteImport
  '/': typeof IndexRoute
}"""
SOURCE = 'export const Route = createFileRoute("/")({ component: Page })'
HEADER = """## Rotas de página

| Rota | Responsável | Tarefa principal | Cenário visual | Conferência |
| --- | --- | --- | --- | --- |
"""
ROW = (
    "| `/` | Vitrine | Escolher uma camisa "
    "| [Aurora](../web/e2e/visual.spec.ts-snapshots/aurora-linux.png) "
    "| Compare o nome e o endereço |"
)


def verify(row: str, tree: str = TREE, source: str = SOURCE) -> None:
    check_routes(tree, source, HEADER + row, {"aurora-linux.png"})


class InventoryTests(unittest.TestCase):
    def test_root_page(self) -> None:
        verify(ROW)

    def test_dynamic_page(self) -> None:
        tree = TREE.replace("'/'", "'/pedido/$id'")
        source = 'export const Route = createFileRoute(\n  "/pedido/$id",\n)({})'
        verify(ROW.replace("`/`", "`/pedido/$id`"), tree, source)

    def test_new_page(self) -> None:
        source = SOURCE + '\nexport const Route = createFileRoute("/nova")({})'
        tree = TREE.replace("}", "  '/nova': typeof NovaRoute\n}")
        with self.assertRaisesRegex(ValueError, "/nova"):
            verify(ROW, tree, source)
        with self.assertRaisesRegex(ValueError, "/nova"):
            verify(ROW, TREE, source)

    def test_missing_fields(self) -> None:
        for field in ("Vitrine", "Escolher uma camisa", "Compare o nome e o endereço"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(ROW.replace(field, ""))
        with self.assertRaises(ValueError):
            verify(ROW.replace("aurora-linux.png", "inexistente-linux.png"))
        with self.assertRaises(ValueError):
            verify(ROW.replace(ROW.split("|")[4], " "))
        with self.assertRaises(ValueError):
            verify(ROW.replace("Vitrine", "TODO"))

    def test_duplicate_and_orphaned_rows(self) -> None:
        for other in (ROW, ROW.replace("`/`", "`/antiga`")):
            with self.subTest(other=other), self.assertRaises(ValueError):
                verify(ROW + "\n" + other)

    def test_unexpected_router_format(self) -> None:
        with self.assertRaises(ValueError):
            verify(ROW, "export const routes = {}")


if __name__ == "__main__":
    unittest.main()
