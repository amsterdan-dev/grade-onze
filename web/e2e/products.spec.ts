import { expect, test, type Page, type Request } from "@playwright/test";
import { checkLayout } from "./team-support";

const shop = "http://aurora.localhost:5173";
const endpoint = shop + "/api/catalog/items";
const sku = "VISITA-27";
const name = "Camisa visitante Orla";

function button(page: Page, label: string) {
  return page.getByRole("button", { name: label, exact: true });
}

async function otherShirts(page: Page) {
  await button(page, "Gerenciar catálogo").press("Enter");
  await button(page, "Outras camisas").press("Enter");
  await expect(page.getByRole("dialog", { name: "Outras camisas" })).toBeVisible();
}

async function startDraft(page: Page) {
  await button(page, "Nova camisa").press("Enter");
  const create = page.getByRole("dialog", { name: "Nova camisa" });
  await expect(create.getByRole("heading", { name: "Nova camisa" })).toBeFocused();
  await create.getByLabel("Código da camisa").fill(sku);
  await create.getByLabel("Nome da camisa").fill(name);
  await create.getByLabel("Preço em reais").fill("129,90");
  await button(page, "Criar rascunho").click();
  await expect(create.getByRole("alert")).toContainText("tamanho");
  for (const size of ["G", "P"]) {
    const box = create.getByRole("checkbox", { name: size, exact: true });
    await box.press("Space");
    await expect(box).toBeChecked();
  }
  for (const width of [360, 768, 1440, 320]) {
    await page.setViewportSize({ width, height: 850 });
    expect(await create.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
  }
  await checkLayout(page);
}

async function recoverDraft(page: Page) {
  const writes: Request[] = [];
  await page.route(endpoint, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    writes.push(route.request());
    if (writes.length > 1) return route.continue();
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    await route.abort();
  });
  await button(page, "Criar rascunho").click();
  const unknown = page.getByRole("dialog", { name: "Envio sem resposta" });
  await expect(unknown).toContainText(sku);
  await expect(unknown).toContainText(name);
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  expect(writes).toHaveLength(1);
  await button(page, "Repetir confirmação").click();
  await expect(page.getByText("Rascunho criado.", { exact: true })).toBeVisible();
  expect(writes).toHaveLength(2);
  const key = await writes[0]?.headerValue("idempotency-key");
  expect(Boolean(key) && key === (await writes[1]?.headerValue("idempotency-key"))).toBe(true);
  for (const request of writes) {
    expect(request.postDataJSON()).toEqual({
      sku,
      entry: { name, unit_cents: 12990 },
      sizes: ["P", "G"],
    });
  }
  await page.unroute(endpoint);
}

test.use({ viewport: { width: 320, height: 850 }, reducedMotion: "reduce" });

test("uma segunda camisa pode ser publicada e retirada sem trocar a titular", async ({
  page,
  context,
}) => {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a senha descartável do teste");
  const primary = await (await page.request.get(shop + "/api/display-offer")).json();
  await page.goto(shop + "/painel");
  await page.getByLabel("E-mail").fill("lia@example.test");
  await page.getByLabel("Senha", { exact: true }).fill(password);
  await button(page, "Entrar na loja").click();
  await otherShirts(page);
  await startDraft(page);
  await recoverDraft(page);
  const draftHTML = await (await page.request.get(shop)).text();
  expect(draftHTML.includes(sku) || draftHTML.includes(name)).toBe(false);
  await button(page, "Revisar publicação").click();
  const review = page.getByRole("dialog", { name: "Publicar na vitrine?" });
  await expect(review).toContainText(sku);
  await expect(review).toContainText("P · G");
  await button(page, "Confirmar publicação").click();
  await expect(page.getByText("Oferta publicada.", { exact: true })).toBeVisible();
  await button(page, "Fechar").click();

  const store = await context.newPage();
  const html = await (await store.goto(shop))?.text();
  expect(html?.includes(name) && html.includes(sku)).toBe(true);
  await store.getByRole("button", { name: "Ver camisa " + sku }).click();
  await expect(store.getByRole("heading", { name })).toBeVisible();
  await expect(store.locator("figcaption")).toContainText(sku);
  await expect(store.getByRole("radio")).toHaveCount(2);
  for (const size of ["P", "G"])
    await expect(store.getByRole("radio", { name: size, exact: true })).toBeEnabled();
  await expect(button(store, "Voltar à titular")).toBeVisible();
  await checkLayout(store);
  await store.getByRole("radio", { name: "P", exact: true }).check();
  await button(store, "Voltar à titular").press("Enter");
  await expect(store.getByRole("radio", { name: "P", exact: true })).not.toBeChecked();
  await store.getByRole("button", { name: "Ver camisa " + sku }).click();
  await store.getByRole("radio", { name: "G", exact: true }).check();
  await button(store, "Revisar compra de teste").press("Enter");
  const checkout = store.getByRole("dialog");
  await expect(checkout).toContainText(name);
  const [receipt] = await Promise.all([
    store.waitForResponse(
      (r) => r.url() === shop + "/api/demo-purchases" && r.request().method() === "POST",
    ),
    button(store, "Confirmar compra de teste").click(),
  ]);
  expect(receipt.status()).toBe(200);
  expect(await receipt.json()).toMatchObject({ sku, name, size: "G", total_cents: 12990 });
  await expect(checkout.getByRole("heading", { name: "Compra de teste registrada" })).toBeFocused();
  await button(store, "Fechar").click();

  await otherShirts(page);
  await button(page, "Editar camisa " + sku).click();
  await expect(page.getByLabel("Nome da camisa")).toHaveValue(name);
  await expect(page.getByRole("checkbox")).toHaveCount(0);
  await button(page, "Retirar da vitrine").click();
  await button(page, "Confirmar retirada").click();
  await expect(page.getByText("Oferta retirada.", { exact: true })).toBeVisible();
  await store.reload();
  await expect(store.locator("figcaption")).toContainText("ORLA-27");
  await expect(store.getByRole("button", { name: "Ver camisa " + sku })).toHaveCount(0);
  expect(await (await page.request.get(shop + "/api/display-offer")).json()).toEqual(primary);
});
