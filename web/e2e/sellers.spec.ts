import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const central = "http://central.localhost:5173/";
const endpoint = "**/api/seller-applications";

test("a proposta permanece privada e o protocolo sobrevive à perda da resposta", async ({
  page,
}) => {
  const operations: string[] = [];
  let previousProtocol = "";
  await page.route(endpoint, async (route) => {
    operations.push(route.request().headers()["idempotency-key"] ?? "");
    const response = await route.fetch();
    if (response.status() === 201 && !previousProtocol) {
      previousProtocol = (await response.json()).protocol;
      return route.abort();
    }
    return route.fulfill({ response });
  });
  const reply = await page.goto(central);
  expect(reply?.status()).toBe(200);
  const html = await reply?.text();
  expect(html).toContain("Nome da confecção");
  expect(html).not.toContain("@example.test");
  const name = page.getByLabel("Nome da confecção");
  const address = page.getByLabel("Endereço da loja");
  const email = page.getByLabel("E-mail de contato");
  await name.fill("União do Vale");
  await address.fill("aurora");
  await email.fill("contato@uniao.example.test");
  await page.getByRole("button", { name: "Enviar para análise" }).click();
  await expect(page.getByRole("alert")).toContainText("outro endereço");
  await expect(address).toBeFocused();
  await expect(name).toHaveValue("União do Vale");
  await address.fill("uniao-do-vale");
  await email.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("alert")).toContainText("confirmação");
  await expect(address).not.toBeEditable();
  await page.getByRole("button", { name: "Conferir envio" }).click();
  await expect(page.getByRole("heading", { name: "Solicitação recebida" })).toBeFocused();
  expect(previousProtocol.length).toBe(36);
  await expect(page.getByText(previousProtocol, { exact: true })).toBeVisible();
  await expect(page.getByText("uniao-do-vale.localhost", { exact: true })).toBeVisible();
  expect(operations.length).toBe(3);
  expect(operations[1]).toBeTruthy();
  expect(operations[1]).toBe(operations[2]);
  expect(operations[0]).not.toBe(operations[1]);
  await expect(page).toHaveURL(central);
  await expect(page.getByText("contato@uniao.example.test")).toHaveCount(0);
  expect(await page.evaluate(() => Object.keys(localStorage).length)).toBe(0);
});

test("cadastro da confecção cabe a 320 px e aceita teclado", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 850 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(central);
  await expect(page.getByLabel("Nome da confecção")).toBeVisible();
  await page.getByLabel("Nome da confecção").focus();
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Endereço da loja")).toBeFocused();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([]);
});
