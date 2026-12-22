import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { expect, test } from "vite-plus/test";

function discover(partition?: "ui" | "e2e") {
  const env = { ...process.env };
  if (partition) env.GRADE_CI_PARTITION = partition;
  else delete env.GRADE_CI_PARTITION;
  const list = execFileSync(
    join(process.cwd(), "node_modules/.bin/playwright"),
    ["test", "--list", "--reporter=list"],
    { encoding: "utf8", env },
  );
  return list
    .split("\n")
    .filter((line) => line.includes(" › "))
    .map((line) => line.trim())
    .sort();
}

test("UI e E2E cobrem a suíte local exatamente uma vez", () => {
  const all = discover();
  const ui = discover("ui");
  const e2e = discover("e2e");
  expect(ui.length).toBeGreaterThan(0);
  expect(ui.every((line) => line.includes("visual.spec.ts:"))).toBe(true);
  expect(e2e.some((line) => line.includes("B5 e T2"))).toBe(true);
  expect([...ui, ...e2e].sort()).toEqual(all);
  expect(ui.filter((line) => e2e.includes(line))).toEqual([]);
}, 20000);
