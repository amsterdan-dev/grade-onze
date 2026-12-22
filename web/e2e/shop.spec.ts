import { expect, test, type Page, type Request } from "@playwright/test";
import { pendingOrderKey } from "../src/api/session";
import { openShop } from "./shop-view.mjs";
import { checkLayout } from "./team-support";

const aurora = "http://aurora.localhost:5173";
const mare = "http://mare.localhost:5173";

function button(page: Page, name: string) {
  return page.getByRole("button", { name, exact: true });
}

function option(page: Page, name: string) {
  return page.getByRole("radio", { name, exact: true });
}

async function signIn(page: Page, store: string) {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Conta de teste indisponível");
  const response = await page.request.post(store + "/api/session", {
    headers: { Origin: store },
    data: { email: "lia@example.test", password },
  });
  expect(response.status()).toBe(200);
  const { csrf } = await response.json();
  const state = await page.request.get(store + "/api/cart", {
    headers: { Origin: store, "X-CSRF-Token": csrf },
  });
  expect(state.status()).toBe(200);
  expect((await state.json()).lines).toHaveLength(0);
}

async function include(page: Page, print: string) {
  await page.getByLabel("Estampa", { exact: true }).fill(print);
  await expect(button(page, "Adicionar ao carrinho")).toBeEnabled();
  const [written] = await Promise.all([
    page.waitForResponse(
      (response) => response.url().endsWith("/api/cart") && response.request().method() === "POST",
    ),
    button(page, "Adicionar ao carrinho").press("Enter"),
  ]);
  expect(written.status()).toBe(200);
  const state = await written.json();
  await expect(page.locator(".cart-line")).toHaveCount(state.lines.length);
  return written.request().postDataJSON().selection;
}

async function remove(page: Page, position: number) {
  const count = await page.locator(".cart-line").count();
  await button(page, "Remover peça " + position).press("Enter");
  await expect(page.locator(".cart-line")).toHaveCount(count - 1);
}

test("a loja renderiza o catálogo público e permite consultar medidas sem ler o carrinho", async ({
  page,
}) => {
  const privateRequests: Request[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/api/cart")) privateRequests.push(request);
  });
  await page.setViewportSize({ width: 360, height: 820 });
  const html = await (await openShop(page, aurora))?.text();
  expect(html?.includes("ORLA-27") && !html.includes("lia@example.test")).toBe(true);
  await page.getByText("Guia de medidas", { exact: true }).press("Enter");
  await expect(page.getByRole("table", { name: "Medidas da camisa em centímetros" })).toBeVisible();
  await page.getByLabel("Buscar camisas", { exact: true }).fill("SEM-RESULTADO-000");
  await button(page, "Buscar").click();
  await expect(page.getByText("Nenhuma camisa encontrada.")).toBeVisible();
  await button(page, "Limpar filtros").press("Enter");
  await expect(option(page, "Azul")).toBeVisible();
  expect(privateRequests).toHaveLength(0);
  await checkLayout(page);
});

test("F4 · a cor anunciada e o SKU sobrevivem à inversão e à falha das imagens", async ({
  page,
}) => {
  await signIn(page, aurora);
  await page.setViewportSize({ width: 768, height: 900 });
  const pending = new Map(
    ["blue", "white", "green"].map((color) => [color, Promise.withResolvers<void>()]),
  );
  const seen = new Set<string>();
  await page.route(/\/images\/shop\/(blue|white|green)\.svg$/, async (route) => {
    const color = route.request().url().split("/").at(-1)?.split(".")[0];
    if (!color) throw new Error("Cor indefinida");
    seen.add(color);
    await pending.get(color)?.promise;
    if (color === "green") await route.abort();
    else await route.continue();
  });
  try {
    await openShop(page, aurora);
    await expect(button(page, "Adicionar ao carrinho")).toBeVisible();
    await expect(option(page, "Azul")).toBeChecked();
    await option(page, "Branca").check();
    await expect.poll(() => seen.has("white")).toBe(true);
    await option(page, "Verde").check();
    await option(page, "M").check();
    await expect.poll(() => seen.size).toBe(3);
    pending.get("white")?.resolve();
    pending.get("blue")?.resolve();
    await expect(page.locator(".shop-current")).toContainText("Verde");
    expect(await include(page, "LU 07")).toMatchObject({
      sku: "ORLA-27-VD",
      size: "M",
      print: "LU 07",
    });
    pending.get("green")?.resolve();
    await expect(page.getByText("Imagem indisponível.")).toBeVisible();
    await expect(option(page, "Verde")).toBeChecked();
    await expect(page.locator(".shop-current")).toContainText("ORLA-27-VD");
    expect(await include(page, "ANA 10")).toMatchObject({
      sku: "ORLA-27-VD",
      size: "M",
      print: "ANA 10",
    });
    await remove(page, 2);
    await remove(page, 1);
  } finally {
    for (const signal of pending.values()) signal.resolve();
  }
});

test("D6 · editar uma estampa e recuperar o carrinho não modifica a outra linha", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 850 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await signIn(page, aurora);
  await openShop(page, aurora);
  await option(page, "M").check();
  const pending = Promise.withResolvers<void>();
  const previews: string[] = [];
  await page.route(/\/images\/shop\/blue\.svg\?view=/, async (route) => {
    previews.push(route.request().url());
    if (previews.length <= 2) await pending.promise;
    await route.continue();
  });
  try {
    for (const text of ["ANA 10", "BIA 11"])
      expect(await include(page, text)).toMatchObject({ sku: "ORLA-27-AZ", print: text });
    await button(page, "Editar peça 2").press("Enter");
    await page.getByLabel("Editar estampa", { exact: true }).fill("BIA 12");
    await button(page, "Salvar peça").press("Enter");
    await expect(button(page, "Salvar peça")).toHaveCount(0);
    await expect(page.locator(".cart-line").nth(1)).toContainText("BIA 12");
    await expect.poll(() => previews.length).toBeGreaterThanOrEqual(3);
  } finally {
    pending.resolve();
  }
  await page.reload();
  const lines = page.locator(".cart-line");
  await expect(lines).toHaveCount(2);
  await expect(lines.first()).toContainText("ANA 10");
  await expect(lines.nth(1)).toContainText("BIA 12");
  await expect(lines.nth(1)).not.toContainText("BIA 11");
  expect(previews.every((url) => !url.includes("ANA") && !url.includes("BIA"))).toBe(true);
  await expect(button(page, "Revisar pedido")).toBeEnabled();
  await checkLayout(page);
  await remove(page, 2);
  await expect(lines.first()).toContainText("ANA 10");
  await remove(page, 1);
});

test("D6 · a Maré explica sua restrição antes de adicionar outra estampa", async ({ page }) => {
  await signIn(page, mare);
  await openShop(page, mare);
  await option(page, "M").check();
  await include(page, "ANA 10");
  await page.getByLabel("Estampa", { exact: true }).fill("BIA 11");
  await expect(button(page, "Adicionar ao carrinho")).toBeDisabled();
  await expect(page.getByText(/Já existe uma peça/)).toBeVisible();
  await expect(page.locator(".cart-line")).toHaveCount(1);
  await expect(page.locator(".cart-line")).toContainText("ANA 10");
  await remove(page, 1);
});

test("a reconexão não duplica uma peça adicionada com resposta perdida", async ({
  page,
  context,
}) => {
  await signIn(page, aurora);
  await openShop(page, aurora);
  await option(page, "M").check();
  const add = button(page, "Adicionar ao carrinho");
  const sent: Request[] = [];
  await page.route(aurora + "/api/cart", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    sent.push(route.request());
    expect((await route.fetch()).status()).toBe(200);
    await route.abort();
  });
  await expect(add).toBeEnabled();
  await context.setOffline(true);
  try {
    await add.click();
    await expect(page.locator(".shop-selection")).toContainText("A alteração não foi enviada");
  } finally {
    await context.setOffline(false);
  }
  await expect(button(page, "Atualizar carrinho")).toBeEnabled();
  expect(sent).toHaveLength(0);
  await add.click();
  await expect(page.locator(".shop-selection")).toContainText("A confirmação não chegou");
  await expect(add).toBeDisabled();
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await button(page, "Atualizar carrinho").press("Enter");
  await expect(page.locator(".cart-line")).toHaveCount(1);
  expect(sent).toHaveLength(1);
  await page.unroute(aurora + "/api/cart");
  await remove(page, 1);
});

test("a entrada preserva a escolha e uma saída em outra aba descarta o carrinho atrasado", async ({
  page,
  context,
}) => {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Conta de teste indisponível");
  await page.goto(aurora + "/");
  await Promise.all([
    page.waitForResponse(
      (response) =>
        response.url() === aurora + "/api/session" && response.request().method() === "GET",
    ),
    page.getByRole("link", { name: "Personalizar minha camisa" }).press("Enter"),
  ]);
  await option(page, "Verde").check();
  await option(page, "G").check();
  await button(page, "Entrar para comprar").press("Enter");
  await page.getByLabel("E-mail").fill("lia@example.test");
  await page.getByLabel("Senha", { exact: true }).fill(password);
  await button(page, "Entrar na loja").press("Enter");
  await expect(button(page, "Adicionar ao carrinho")).toBeEnabled();
  await expect(option(page, "Verde")).toBeChecked();
  await expect(option(page, "G")).toBeChecked();

  await page.evaluate((key) => localStorage.setItem(key, crypto.randomUUID()), pendingOrderKey);
  const other = await context.newPage();
  await openShop(other, aurora);
  await expect(button(other, "Sair")).toBeVisible();
  const pending = Promise.withResolvers<void>();
  const started = Promise.withResolvers<void>();
  await page.route(aurora + "/api/cart", async (route) => {
    const response = await route.fetch();
    started.resolve();
    await pending.promise;
    await route.fulfill({ response });
  });
  try {
    await button(page, "Atualizar carrinho").click();
    await started.promise;
    await button(other, "Sair").press("Enter");
    await expect(page.locator(".shop-cart")).toHaveCount(0);
    await expect(button(page, "Entrar para comprar")).toBeVisible();
  } finally {
    pending.resolve();
  }
  await expect(page.getByText(/A sessão mudou em outra aba/)).toBeVisible();
  expect(await page.evaluate((key) => localStorage.getItem(key), pendingOrderKey)).toBeNull();
  await expect(page.locator(".shop-cart")).toHaveCount(0);
});

test("a vitrine pré-renderizada exibe a camisa e o guia sem aceitar escolhas sem JavaScript", async ({
  browser,
}) => {
  const page = await browser.newPage({ javaScriptEnabled: false });
  try {
    await page.goto(aurora + "/loja");
    await expect(page.getByRole("heading", { name: "Camisa titular Orla 2027" })).toBeVisible();
    await expect(page.locator(".shop-price")).toContainText(/R\$\s*149,90/);
    await page.getByText("Guia de medidas", { exact: true }).press("Enter");
    await expect(
      page.getByRole("table", { name: "Medidas da camisa em centímetros" }),
    ).toBeVisible();
    await expect(option(page, "M")).toBeDisabled();
    await expect(page.getByLabel("Estampa", { exact: true })).toBeDisabled();
    await expect(button(page, "Buscar")).toBeDisabled();
    await expect(button(page, "Entrar para comprar")).toBeDisabled();
  } finally {
    await page.close();
  }
});
