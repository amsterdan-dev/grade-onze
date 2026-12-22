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

test("o comprovante do contato só vale uma vez e não abre a loja", async ({ page, request }) => {
  const mailbox = "pedido-verificacao@example.test";
  await page.goto(central);
  await page.getByLabel("Nome da confecção").fill("União da Serra");
  await page.getByLabel("Endereço da loja").fill("uniao-serra");
  await page.getByLabel("E-mail de contato").fill(mailbox);
  await page.getByRole("button", { name: "Enviar para análise" }).click();
  await expect(page.getByRole("heading", { name: "Solicitação recebida" })).toBeFocused();
  const protocol = await page.locator("dd").last().innerText();
  await page.getByRole("button", { name: "Confirmar meu e-mail" }).click();
  await expect(page.getByLabel("Protocolo da solicitação")).toHaveValue(protocol);
  await page.getByRole("button", { name: "Enviar código" }).click();
  await expect(page.getByRole("status")).toContainText("Confira seu e-mail");
  const letters = await request.get("http://mailpit:8025/api/v1/messages");
  const data = (await letters.json()) as { messages: { ID: string; To: { Address: string }[] }[] };
  const entry = data.messages.find((item) =>
    item.To.some((address) => address.Address === mailbox),
  );
  if (!entry) throw new Error("Mensagem ausente na caixa de teste");
  const reply = await request.get("http://mailpit:8025/api/v1/message/" + entry.ID);
  const message = (await reply.json()) as { Text: string };
  const proof = message.Text.match(/\b[a-f0-9]{32}\b/)?.[0];
  if (!proof || !message.Text.includes(protocol)) throw new Error("Mensagem incompleta");
  await page.reload();
  await page.getByRole("button", { name: "Já tenho protocolo" }).click();
  await page.getByLabel("Protocolo da solicitação").fill(protocol);
  const field = page.getByLabel("Código do e-mail");
  await field.fill("0".repeat(32));
  await page.getByRole("button", { name: "Confirmar código" }).click();
  await expect(page.getByRole("alert")).toContainText("inválido ou vencido");
  await expect(field).toBeFocused();
  await field.fill(proof);
  await field.press("Enter");
  await expect(page.getByRole("heading", { name: "Contato confirmado" })).toBeFocused();
  await expect(page).toHaveURL(central);
  const persisted = await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]));
  expect([mailbox, proof, protocol].some((value) => persisted.includes(value))).toBe(false);
  const html = await page.content();
  expect([mailbox, proof].some((value) => html.includes(value))).toBe(false);
  const replay = await request.post(central + "api/seller-confirmations", {
    headers: { Origin: central.slice(0, -1) },
    data: { protocol, code: proof },
  });
  expect(replay.status()).toBe(422);
  expect((await request.get("http://uniao-serra.localhost:5173/api/storefront")).status()).toBe(
    404,
  );
});

test("retomar a confirmação cabe a 320 px e mantém a ordem de tabulação", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 840 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(central);
  await page.getByRole("button", { name: "Já tenho protocolo" }).click();
  await expect(page.getByRole("heading", { name: "Confirme seu e-mail" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Protocolo da solicitação")).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Enviar código" })).toBeFocused();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([]);
});
