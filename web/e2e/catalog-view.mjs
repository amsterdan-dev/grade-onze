export async function openCatalog(page) {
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
        published: { name: "Camisa titular Orla 2027", unit_cents: 14990 },
        draft: { name: "Camisa Orla · Edição litoral", unit_cents: 17550 },
      },
    });
  });
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto(store + "/painel");
  await page.getByRole("button", { name: "Gerenciar catálogo" }).click();
  await page.getByRole("button", { name: "Revisar publicação" }).waitFor();
}

export async function reviewOffer(page) {
  await page.setViewportSize({ width: 320, height: 850 });
  await page.getByRole("button", { name: "Revisar publicação" }).press("Enter");
  await page.getByRole("button", { name: "Confirmar publicação" }).waitFor();
}
