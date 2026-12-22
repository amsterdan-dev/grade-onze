const central = "http://central.localhost:5173";
async function openDirectory(page, width = 320) {
  const stores = ["campo.localhost", "campo-sul.localhost"].map((host, index) => ({
    id: "00000000-0000-4000-8000-00000000000" + (index + 1),
    host,
    name: "Campo FC",
    revision: 1,
  }));
  // This screenshot never signs in to the shared database, even in the combined suite.
  await page.route(central + "/api/moderation-session", (route) =>
    route.fulfill({ json: { csrf: "visual" } }),
  );
  await page.route(central + "/api/{moderation,listing}-challenges", (route) =>
    route.fulfill({
      json: {
        id: "00000000-0000-4000-8000-000000000003",
        mode: "verify",
        options: {
          rpId: "central.localhost",
          challenge: Buffer.alloc(32, 1).toString("base64url"),
          userVerification: "required",
        },
      },
    }),
  );
  await page.route(central + "/api/moderation-reviews", (route) =>
    route.fulfill({ json: { status: "verified", stores, receipt: null } }),
  );
  await page.addInitScript(() => {
    Object.defineProperty(navigator.credentials, "get", {
      value: async () =>
        Object.create(PublicKeyCredential.prototype, { toJSON: { value: () => ({}) } }),
    });
  });
  await page.setViewportSize({ width, height: width === 320 ? 850 : 960 });
  await page.goto(central + "/moderacao");
  await page.getByLabel("E-mail").fill("visual@example.test");
  await page.getByLabel("Senha", { exact: true }).fill("visual");
  await page.getByRole("button", { name: "Entrar na moderação" }).click();
  await page.getByRole("button", { name: "Usar chave de acesso" }).click();
}

export async function showConfirmation(page) {
  await openDirectory(page);
  const name = "Suspender Campo FC · campo.localhost";
  await page.getByRole("button", { name, exact: true }).press("Enter");
  const dialog = page.getByRole("dialog", { name, exact: true });
  return dialog;
}

export async function showListingQueue(page, width = 1440) {
  const items = ["aurora.localhost", "mare.localhost"].map((host, index) => ({
    store: {
      host,
      name: index ? "Maré" : "Aurora",
      revision: 1,
      id: "00000000-0000-4000-8000-00000000000" + (index + 4),
    },
    id: "00000000-0000-4000-8000-00000000000" + (index + 6),
    sku: "ORLA-27",
    revision: 2,
    name: "Camisa titular Orla 2027",
    sizes: ["P", "M", "G", "GG"],
    unit_cents: index ? 15990 : 14990,
    held: index === 1,
    reason: index ? "description" : null,
    receipt: index ? "00000000-0000-4000-8000-000000000008" : null,
  }));
  await page.route(central + "/api/listing-reviews", (route) =>
    route.fulfill({ json: { items, next_after: null, receipt: null } }),
  );
  await openDirectory(page, width);
  await page.getByRole("button", { name: "Moderar catálogo" }).click();
  await page.getByRole("button", { name: "Liberar ORLA-27 · mare.localhost" }).waitFor();
}

export async function showHold(page) {
  await showListingQueue(page, 320);
  const name = "Reter ORLA-27 · aurora.localhost";
  await page.getByRole("button", { name }).press("Enter");
  return page.getByRole("dialog", { name });
}
