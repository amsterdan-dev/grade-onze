import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { expect, test } from "vite-plus/test";

function inspect(files: Record<string, string>) {
  const cwd = mkdtempSync(join(tmpdir(), "grade-onze-imports-"));
  try {
    for (const source of ["tsconfig.json", ".dependency-cruiser.mjs"]) {
      copyFileSync(source, join(cwd, source));
    }
    for (const [name, source] of Object.entries(files)) {
      const path = join(cwd, "src", name + ".ts");
      mkdirSync(dirname(path), { recursive: true });
      writeFileSync(path, source);
    }
    const result = spawnSync(
      join(process.cwd(), "node_modules/.bin/depcruise"),
      ["src", "--config", ".dependency-cruiser.mjs", "--output-type", "err"],
      { cwd, encoding: "utf8" },
    );
    if (result.error) throw result.error;
    return { code: result.status, report: result.stdout + result.stderr };
  } finally {
    rmSync(cwd, { force: true, recursive: true });
  }
}

const legal = {
  "routes/store": 'import "@/features/edit";',
  "features/edit/index": 'import "./api/read";',
  "features/edit/api/read": 'import "@/api/generated/client";',
  "api/generated/client": "export type Store = string;",
};

test("a rota compõe a entrada pública e o adaptador usa o cliente", () => {
  const { code, report } = inspect(legal);
  expect(code, report).toBe(0);
}, 20000);

test("recusa dependências relativas, aliases, ciclos e imports apenas de tipo", () => {
  const { code, report } = inspect({
    ...legal,
    "routes/forbidden":
      'import type { Store } from "@/api/generated/client"; import "@/features/edit/api/read";',
    "shared/button": 'import "../features/edit";',
    "features/pay/index": 'import "../edit/api/read";',
    "features/edit/view": 'import "@/api/generated/client";',
    "shared/a": 'import "./b";',
    "shared/b": 'import "./a";',
  });
  expect(code, report).toBeGreaterThan(0);
  for (const rule of [
    "shared-stays-shared",
    "no-cycle",
    "route-uses-feature",
    "feature-entry",
    "independent-pay",
    "client-in-adapter",
  ]) {
    expect(report).toContain(rule);
  }
}, 20000);
