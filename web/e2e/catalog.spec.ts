import { expect, test, type Page, type Request } from "@playwright/test";
import type { DisplayOffer } from "../src/api/generated/models";
import { checkLayout } from "./team-support";

const aurora = "http://aurora.localhost:5173";
const mare = "http://mare.localhost:5173";
const title = "Camisa titular Orla 2027";
const revised = "Camisa Orla da torcida";
const manage = "Gerenciar catálogo";

function button(page: Page, name: string) {
  return page.getByRole("button", { name, exact: true });
}

async function signIn(page: Page, user: string) {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a senha descartável do teste");
  await page.getByLabel("E-mail").fill(user + "@example.test");
  await page.getByLabel("Senha", { exact: true }).fill(password);
  await button(page, "Entrar na loja").click();
}

async function open(page: Page) {
  await button(page, manage).press("Enter");
  const sheet = page.getByRole("dialog", { name: "Catálogo da loja" });
  await expect(sheet.getByLabel("Preço em reais")).toBeVisible();
  return sheet;
}

async function display(page: Page, store: string) {
  const response = await page.request.get(store + "/api/display-offer");
  expect(response.status()).toBe(200);
  return ((await response.json()) as DisplayOffer).offer;
}

async function save(page: Page, name: string, price: string) {
  await page.getByLabel("Nome da camisa").fill(name);
  await page.getByLabel("Preço em reais").fill(price);
  await button(page, "Salvar rascunho").click();
  await expect(page.getByText("Rascunho salvo.", { exact: true })).toBeVisible();
}

async function publish(page: Page) {
  await button(page, "Revisar publicação").click();
  await button(page, "Confirmar publicação").click();
  await expect(page.getByText("Oferta publicada.", { exact: true })).toBeVisible();
}

test.use({ viewport: { width: 320, height: 850 }, reducedMotion: "reduce" });

test("a leitora da Maré não consulta o catálogo e a saída em outra aba fecha a edição", async ({
  page,
  context,
}) => {
  let duplicateKey = false;
  page.on("console", (event) => {
    if (event.text().includes("same key")) duplicateKey = true;
  });
  const calls: string[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/api/catalog")) calls.push(request.method());
  });
  await page.goto(mare + "/painel");
  await signIn(page, "lia");
  await expect(page.getByRole("heading", { name: "Somente leitura" })).toBeVisible();
  await expect(button(page, manage)).toHaveCount(0);
  await button(page, "Sair").click();
  await signIn(page, "rita");
  await expect(button(page, manage)).toBeVisible();
  expect(calls).toEqual([]);
  const sheet = await open(page);
  await expect(sheet).toContainText("mare.localhost");
  await expect(sheet.getByLabel("Preço em reais")).toHaveValue("159,90");
  await sheet.getByLabel("Nome da camisa").fill("Só da Maré");
  const tab = await context.newPage();
  await tab.goto(mare + "/painel");
  const [response] = await Promise.all([
    tab.waitForResponse(
      (reply) => reply.url().endsWith("/api/session") && reply.request().method() === "DELETE",
      { timeout: 10000 },
    ),
    button(tab, "Sair").click(),
  ]);
  expect(response.status()).toBe(204);
  await expect(tab.getByLabel("Senha", { exact: true })).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByLabel("Senha", { exact: true })).toBeVisible();
  expect((await page.locator("body").innerHTML()).includes("Só da Maré")).toBe(false);
  expect(calls).toEqual(["GET"]);
  expect(duplicateKey).toBe(false);
});

test("o rascunho da Maré some mesmo quando a confirmação da saída se perde", async ({
  page,
  context,
}) => {
  await page.goto(mare + "/painel");
  await signIn(page, "rita");
  const dialog = await open(page);
  await dialog.getByLabel("Nome da camisa").fill("Rascunho da Maré");
  const tab = await context.newPage();
  await tab.goto(mare + "/painel");
  await tab.route(mare + "/api/session", async (route) => {
    if (route.request().method() !== "DELETE") return route.continue();
    const response = await route.fetch();
    expect(response.status()).toBe(204);
    await route.abort();
  });
  await button(tab, "Sair").press("Enter");
  await expect(tab.getByText(/Não recebemos a confirmação da saída/)).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByLabel("Senha", { exact: true })).toBeVisible();
  expect((await page.locator("body").innerHTML()).includes("Rascunho da Maré")).toBe(false);
});

test("um rascunho da Aurora só vira oferta após revisão e suporta a perda da confirmação", async ({
  page,
  context,
}) => {
  await page.goto(aurora);
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await page.getByRole("link", { name: "Painel da loja" }).click();
  await signIn(page, "lia");
  const sheet = await open(page);
  const initial = await display(page, aurora);
  expect(initial).toMatchObject({ name: title, unit_cents: 14990 });
  await sheet.getByLabel("Preço em reais").fill("123,456");
  await button(page, "Salvar rascunho").click();
  await expect(sheet.getByRole("alert")).toContainText("centavos");
  const second = await context.newPage();
  await second.goto(aurora + "/painel");
  const other = await open(second);
  await save(page, revised, "173,09");
  await other.getByLabel("Nome da camisa").fill("Minha segunda versão");
  await button(second, "Salvar rascunho").click();
  await expect(other.getByRole("alert")).toContainText("outra revisão");
  await expect(other.getByLabel("Nome da camisa")).toHaveValue("Minha segunda versão");
  await expect(other).toContainText(revised);
  await expect(button(second, "Revisar publicação")).toHaveCount(0);
  await second.close();
  expect(await display(page, aurora)).toEqual(initial);
  const html = await (await page.request.get(aurora)).text();
  expect(html.includes(revised)).toBe(false);

  await button(page, "Revisar publicação").click();
  const review = page.getByRole("dialog", { name: "Publicar na vitrine?" });
  await expect(review.getByRole("heading", { name: "Publicar na vitrine?" })).toBeFocused();
  await expect(review).toContainText("aurora.localhost");
  await expect(review).toContainText(revised);
  await expect(review).toContainText(/R\$\s*173,09/);
  for (const width of [360, 768, 1440, 320]) {
    await page.setViewportSize({ width, height: 850 });
    expect(await review.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
  }
  await checkLayout(page);
  await page.keyboard.press("Escape");
  await expect(button(page, "Revisar publicação")).toBeFocused();
  expect(await display(page, aurora)).toEqual(initial);
  const endpoint = aurora + "/api/catalog";
  const attempts: Request[] = [];
  await page.route(endpoint, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    attempts.push(route.request());
    if (attempts.length > 1) return route.continue();
    const recorded = await route.fetch();
    expect(recorded.status()).toBe(200);
    await route.abort();
  });
  await button(page, "Revisar publicação").click();
  await button(page, "Confirmar publicação").click();
  await expect(button(page, "Repetir confirmação")).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  expect(attempts).toHaveLength(1);
  await button(page, "Repetir confirmação").click();
  await expect(page.getByText("Oferta publicada.", { exact: true })).toBeVisible();
  expect(attempts).toHaveLength(2);
  const key = await attempts[0]?.headerValue("idempotency-key");
  expect(Boolean(key) && key === (await attempts[1]?.headerValue("idempotency-key"))).toBe(true);
  expect(attempts[0]?.postDataJSON()).toEqual(attempts[1]?.postDataJSON());
  await page.unroute(endpoint);
  await page.keyboard.press("Escape");
  await expect(button(page, manage)).toBeFocused();
  await page.getByRole("link", { name: "Vitrine", exact: true }).click();
  await expect(page.getByRole("heading", { name: revised })).toBeVisible();
  expect(await display(page, mare)).toMatchObject({ name: title, unit_cents: 15990 });
  await page.getByRole("link", { name: "Painel da loja" }).click();
  await open(page);
  await button(page, "Retirar da vitrine").click();
  await button(page, "Confirmar retirada").click();
  await expect(page.getByText("Oferta retirada.", { exact: true })).toBeVisible();
  expect(await display(page, aurora)).toBeNull();
  await expect(sheet.getByLabel("Nome da camisa")).toHaveValue(revised);
  await save(page, title, "149,90");
  await publish(page);
  expect(await display(page, aurora)).toMatchObject({ name: title, unit_cents: 14990 });
});
