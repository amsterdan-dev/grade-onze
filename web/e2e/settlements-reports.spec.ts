import { expect, test } from "@playwright/test";
import type { Problem } from "../src/api/generated/models/problem";
import { checkLayout } from "./team-support";

const origin = "http://aurora.localhost:5173";
const path = origin + "/api/settlements/exports";

test("Relatórios · autoriza o CSV por teclado e bloqueia a cópia após revogação", async ({
  page,
}) => {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Conta de ensaio indisponível");
  const session = await page.request.post(origin + "/api/session", {
    headers: { Origin: origin },
    data: { email: "lia@example.test", password },
  });
  expect(session.status()).toBe(200);
  await page.setViewportSize({ width: 320, height: 820 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  let requests = 0;
  let downloads = 0;
  page.on("request", (request) => {
    if (request.url() === path && request.method() === "POST") requests += 1;
  });
  page.on("download", () => (downloads += 1));
  await page.goto(origin + "/repasses");
  await page.getByText("Relatório de vendas e custos", { exact: true }).press("Enter");
  await page.getByLabel("Custo médio por venda em R$").fill("12,03");
  await page.getByRole("button", { name: "Consultar período" }).press("Enter");
  const button = page.getByRole("button", { name: "Exportar CSV" });
  await expect(button).toBeEnabled();
  await expect(page.getByText("Margem estimada", { exact: true })).toBeVisible();
  await checkLayout(page);
  expect(requests).toBe(0);
  const file = page.waitForEvent("download");
  const accepted = page.waitForResponse((response) => response.url() === path);
  await button.press("Enter");
  expect((await accepted).status()).toBe(200);
  const download = await file;
  expect(download.suggestedFilename()).toMatch(/^vendas-aurora\.localhost-.*\.csv$/);
  const stream = await download.createReadStream();
  const chunks: Buffer[] = [];
  for await (const chunk of stream) chunks.push(chunk);
  const contents = Buffer.concat(chunks).toString("utf8");
  expect(contents.startsWith("\ufeffloja;inicio_utc;fim_utc;moeda;")).toBe(true);
  expect(contents).not.toContain("lia@example.test");
  await download.delete();
  // A new command cannot use the on-screen rows as a substitute for a fresh grant.
  await page.route(path, (route) =>
    route.fulfill({
      status: 403,
      json: {
        type: "about:blank",
        status: 403,
        code: "denied",
        title: "Acesso revogado",
        trace_id: "00000000-0000-4000-8000-000000000403",
      } satisfies Problem,
    }),
  );
  await expect(button).toBeEnabled();
  await button.press("Enter");
  await expect(page.getByRole("alert")).toContainText("não tem acesso financeiro");
  await expect(button).toHaveCount(0);
  await expect(page.getByText("Margem estimada", { exact: true })).toHaveCount(0);
  expect(requests).toBe(2);
  expect(downloads).toBe(1);
});
