export async function showConfirmation(page) {
  const central = "http://central.localhost:5173";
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
  await page.route(central + "/api/moderation-challenges", (route) =>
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
  await page.setViewportSize({ width: 320, height: 850 });
  await page.goto(central + "/moderacao");
  await page.getByLabel("E-mail").fill("visual@example.test");
  await page.getByLabel("Senha", { exact: true }).fill("visual");
  await page.getByRole("button", { name: "Entrar na moderação" }).click();
  await page.getByRole("button", { name: "Usar chave de acesso" }).click();
  const name = "Suspender Campo FC · campo.localhost";
  await page.getByRole("button", { name, exact: true }).press("Enter");
  const dialog = page.getByRole("dialog", { name, exact: true });
  return dialog;
}
