export async function openCatalog(page, held = false) {
  const host = "aurora.localhost";
  const store = "http://" + host + ":5173";
  // The visual review never reads a member's draft or changes the storefront.
  await page.route(store + "/api/session", (route) =>
    route.fulfill({ json: { host, role: "editor", csrf: "visual" } }),
  );
  await page.route(store + "/api/store", (route) =>
    route.fulfill({
      headers: { etag: '"1"', "x-csrf-token": "visual" },
      json: { name: "Aurora", revision: 1 },
    }),
  );
  await page.route(store + "/api/catalog", (route) => {
    if (route.request().method() !== "GET") return route.abort();
    return route.fulfill({
      json: {
        host,
        revision: 2,
        sku: "ORLA-27",
        held,
        sizes: ["P", "M", "G", "GG"],
        published: held ? null : { name: "Camisa titular Orla 2027", unit_cents: 14990 },
        draft: { name: "Camisa Orla · Edição litoral", unit_cents: 17550 },
      },
    });
  });
  await page.setViewportSize({ width: held ? 320 : 1440, height: 960 });
  await page.goto(store + "/painel");
  await page.getByRole("button", { name: "Gerenciar catálogo" }).click();
  if (held) await page.locator(".catalog-held").waitFor();
  else await page.getByRole("button", { name: "Revisar publicação" }).waitFor();
}

export async function reviewOffer(page) {
  await page.setViewportSize({ width: 320, height: 850 });
  await page.getByRole("button", { name: "Revisar publicação" }).press("Enter");
  await page.getByRole("button", { name: "Confirmar publicação" }).waitFor();
}

export async function createShirt(page) {
  await page.route("http://aurora.localhost:5173/api/catalog/items", (route) =>
    route.request().method() === "GET"
      ? route.fulfill({ json: { host: "aurora.localhost", items: [], next_after: null } })
      : route.abort(),
  );
  await openCatalog(page);
  await page.setViewportSize({ width: 320, height: 850 });
  await page.getByRole("button", { name: "Outras camisas" }).click();
  await page.getByRole("button", { name: "Nova camisa" }).click();
  await page.getByLabel("Código da camisa").fill("VISITA-27");
  await page.getByLabel("Nome da camisa").fill("Camisa visitante Orla");
  await page.getByLabel("Preço em reais").fill("129,90");
  for (const size of ["P", "G"])
    await page.getByRole("checkbox", { name: size, exact: true }).check();
}

export async function showVisitor(page, sku) {
  const origin = "http://aurora.localhost:5173";
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Conta de ensaio indisponível");
  const session = await page.request.post(origin + "/api/session", {
    headers: { Origin: origin },
    data: { email: "lia@example.test", password },
  });
  if (!session.ok()) throw new Error("A sessão de ensaio não abriu");
  const { csrf } = await session.json();
  async function write(path, data) {
    const result = await page.request.post(origin + "/api/catalog/items" + path, {
      headers: { Origin: origin, "X-CSRF-Token": csrf, "Idempotency-Key": crypto.randomUUID() },
      data,
    });
    if (!result.ok()) throw new Error("Falha na preparação da camisa de ensaio " + result.status());
  }
  await write("", {
    sku,
    entry: { name: "Camisa visitante Orla", unit_cents: 12990 },
    sizes: ["P", "G"],
  });
  await write("/" + sku, { action: "publish", revision: 1, entry: null });
  try {
    await page.setViewportSize({ width: 1440, height: 960 });
    const html = await (await page.goto(origin + "/"))?.text();
    if (!html?.includes(sku)) throw new Error("A segunda camisa não aparece no HTML da loja");
    await page.getByRole("button", { name: "Ver camisa " + sku }).click({ timeout: 10_000 });
    await page.getByRole("heading", { name: "Camisa visitante Orla" }).waitFor({ timeout: 10_000 });
    await page.evaluate(() => document.fonts.ready);
  } finally {
    await write("/" + sku, { action: "withdraw", revision: 2, entry: null });
  }
}
