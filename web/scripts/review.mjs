import { chromium } from "playwright";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { execFileSync } from "node:child_process";

const folder = await mkdtemp(join(tmpdir(), "grade-review-"));
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ reducedMotion: "reduce" });
  for (const [name, path, selector] of [
    ["vitrine", "/", "figure"],
    ["entrada", "/painel", "form"],
  ]) {
    await page.goto("http://aurora.localhost:5173" + path);
    await page.locator(selector).waitFor({ timeout: 10000 });
    const html = await page.evaluate(() => {
      const css = Array.from(document.styleSheets, (s) =>
        Array.from(s.cssRules, (r) => r.cssText).join("\n"),
      ).join("\n");
      const body = document.body.cloneNode(true);
      for (const element of body.querySelectorAll("script,style,link")) element.remove();
      return (
        '<!doctype html><html lang="pt-BR"><head><title>Grade Onze</title><style>' +
        css +
        "</style></head>" +
        body.outerHTML +
        "</html>"
      );
    });
    await writeFile(join(folder, name + ".html"), html);
  }
  execFileSync("node_modules/.bin/impeccable", ["detect", folder], { stdio: "inherit" });
} finally {
  await browser.close();
  await rm(folder, { force: true, recursive: true });
}
