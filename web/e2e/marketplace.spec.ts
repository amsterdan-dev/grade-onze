import { expect, test } from "@playwright/test";
import { checkLayout } from "./team-support";
import { showMarketplace } from "./marketplace-view.mjs";

const central = "http://central.localhost:5173";
const address = central + "/colecoes";

test("C2 · limpar ou refazer a busca retira a camisa anterior do endereço", async ({ page }) => {
  const direct = "/loja?camisa=ORLA-27";
  await page.goto(direct);
  const input = page.getByRole("searchbox", { name: "Buscar camisas" });
  await expect(input).toHaveValue("ORLA-27");
  const clear = page.getByRole("button", { name: "Limpar filtros" });
  await expect(clear).toBeEnabled();
  await clear.press("Enter");
  await expect(page).toHaveURL("/loja");
  await page.reload();
  await expect(input).toHaveValue("");
  await expect(page.locator(".shop-code")).toContainText("ORLA-27-");
  await page.goto(direct);
  await input.fill("SEM-RESULTADO-000");
  await input.press("Enter");
  await expect(page).toHaveURL("/loja");
  await expect(input).toHaveValue("SEM-RESULTADO-000");
  await expect(page.getByText("Nenhuma camisa encontrada.")).toBeVisible();
});

test("C2 · o link da central exibe a camisa exata e o guia sem JavaScript", async ({ browser }) => {
  const page = await browser.newPage({ javaScriptEnabled: false });
  try {
    await page.goto(address);
    await page.locator('a[href="//mare.localhost:5173/loja?camisa=ORLA-27"]').click();
    await expect(page).toHaveURL("http://mare.localhost:5173/loja?camisa=ORLA-27");
    await expect(page.locator(".shop-code")).toContainText("ORLA-27-");
    await expect(page.locator(".shop-price")).toContainText(/R\$\s*159,90/);
    await page.getByText("Guia de medidas", { exact: true }).press("Enter");
    await expect(page.getByRole("table")).toBeVisible();
    await expect(page.getByRole("button", { name: "Entrar para comprar" })).toBeDisabled();
    await page.goto("http://mare.localhost:5173/loja?camisa=SEM-RESULTADO-000");
    await expect(page.getByText(/Esta camisa não está disponível/)).toBeVisible();
    await expect(page.locator(".shop-code")).toHaveCount(0);
    await page.getByRole("link", { name: "Ver a coleção", exact: true }).click();
    await expect(page).toHaveURL("http://mare.localhost:5173/loja");
    await expect(page.locator(".shop-code")).toBeVisible();
  } finally {
    await page.close();
  }
});

test("coleções · SSR público, duas lojas e o código exato no pedido", async ({ page, request }) => {
  const response = await request.get(address);
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html).toContain("Coleções de camisas de futebol");
  expect(html).toContain(central + "/images/shop/kit.webp");
  expect(html).toContain("/favicon.svg");
  const kit = await request.get(central + "/images/shop/kit.webp");
  expect(kit.status()).toBe(200);
  expect(kit.headers()["content-type"]).toContain("image/webp");
  for (const shop of ["aurora", "mare"])
    expect(html).toContain("//" + shop + ".localhost:5173/loja?camisa=ORLA-27");
  expect((await request.get("/colecoes")).status()).toBe(404);
  await page.goto(central + "/");
  await page.getByRole("link", { name: "Coleções", exact: true }).press("Enter");
  const search = page.getByRole("searchbox", { name: "Buscar camisas" });
  await expect(search).toBeEnabled();
  await search.fill("ORLA-27");
  await Promise.all([
    page.waitForResponse(central + "/api/marketplace?q=ORLA-27"),
    search.press("Enter"),
  ]);
  const products = page.locator(".market-offer");
  await expect(products).toHaveCount(2);
  const mare = products.filter({ hasText: "mare.localhost" });
  await expect(mare).toHaveAttribute("href", "//mare.localhost:5173/loja?camisa=ORLA-27");
  await mare.press("Enter");
  await expect(page).toHaveURL("http://mare.localhost:5173/loja?camisa=ORLA-27");
  await expect(search).toHaveValue("ORLA-27");
  await expect(page.locator(".shop-code")).toContainText("ORLA-27-");
  await page.getByRole("button", { name: "Limpar filtros" }).click();
  await expect(search).toHaveValue("");
  await page.goto("/");
  await page.getByRole("link", { name: "Todas as coleções" }).press("Enter");
  await expect(page).toHaveURL(address);
});

for (const preference of ["reduce", "no-preference"] as const) {
  test("coleções · teclado e movimento " + preference, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: preference });
    await showMarketplace(page, preference === "reduce" ? 320 : 1440);
    await checkLayout(page);
    const first = page.locator(".market-offer").first();
    await first.hover();
    const offset = () =>
      first
        .locator(".market-garment")
        .evaluate((node) => new DOMMatrix(getComputedStyle(node).transform).m42);
    if (preference === "reduce") expect(await offset()).toBe(0);
    else await expect.poll(offset).toBeLessThan(-2);
    for (const width of [360, 768]) {
      await page.setViewportSize({ width, height: 880 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
        true,
      );
    }
  });
}

test("coleções · consulta vazia, falha e retomada preservam a busca e paginam por cursor", async ({
  page,
}) => {
  await page.goto(address);
  const input = page.getByRole("searchbox", { name: "Buscar camisas" });
  await expect(input).toBeEnabled();
  await input.fill("inexistente-2027");
  await input.press("Enter");
  await expect(page.getByText("Nenhuma camisa encontrada.")).toBeVisible();
  const { items } = await (await page.request.get(central + "/api/marketplace?q=ORLA-27")).json();
  const endpoint = central + "/api/marketplace?q=ORLA";
  await page.route(endpoint, (route) =>
    route.fulfill({ json: { items: [items[0]], next_after: "item/opaco" } }),
  );
  await page.route(endpoint, (route) => route.abort(), { times: 1 });
  await page.route(endpoint + "&after=item%2Fopaco", (route) =>
    route.fulfill({ json: { items: [items[1]], next_after: null } }),
  );
  await input.fill("ORLA");
  await input.press("Enter");
  await page.getByRole("button", { name: "Tentar novamente" }).press("Enter");
  await expect(input).toHaveValue("ORLA");
  const results = page.locator(".market-offer");
  await expect(results).toHaveCount(1);
  await page.getByRole("button", { name: "Ver mais camisas" }).press("Enter");
  await expect(results).toHaveCount(2);
  await expect(results.nth(1)).toBeFocused();
});

test("coleções · destino removido não oferece uma substituta com nome semelhante", async ({
  page,
}) => {
  await page.route("**/api/shop?q=ORLA-27", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const product = data.items[0];
    await route.fulfill({ response, json: { ...data, items: [{ ...product, sku: "OUTRA-27" }] } });
  });
  await page.goto("/loja?camisa=ORLA-27");
  await expect(page.getByText(/Esta camisa não está disponível/)).toBeVisible();
  await expect(page.getByRole("region", { name: "Personalizar camisa" })).toHaveCount(0);
});

test("coleções · mesmo nome da camisa na página anterior não substitui o SKU procurado", async ({
  page,
}) => {
  const queries: string[] = [];
  await page.route("**/api/shop?q=ORLA-27**", async (route) => {
    const url = new URL(route.request().url());
    const code = url.searchParams.get("after");
    queries.push(code ?? "primeira");
    const response = await route.fetch({ url: url.origin + "/api/shop?q=ORLA-27" });
    const data = await response.json();
    const product = data.items[0];
    if (code)
      return route.fulfill({
        response,
        json: { ...data, items: [{ ...product, name: "Titular atualizada ORLA-27" }] },
      });
    return route.fulfill({
      response,
      json: {
        ...data,
        items: [{ ...product, sku: "ANTERIOR-1", name: "Modelo anterior ORLA-27" }],
        next_after: "ANTERIOR-1",
      },
    });
  });
  await page.goto("/loja?camisa=ORLA-27");
  await expect(page.getByRole("heading", { name: "Titular atualizada ORLA-27" })).toBeVisible();
  await expect(page.locator(".shop-code")).toContainText("ORLA-27-");
  await expect(page.getByText("Modelo anterior ORLA-27")).toHaveCount(0);
  expect(queries).toEqual(["primeira", "ANTERIOR-1"]);
});
