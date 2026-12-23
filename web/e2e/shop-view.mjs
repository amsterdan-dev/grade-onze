// The SSR form is visible before React has attached its handlers. The account
// lookup starts in an effect, so its response is also a hydration boundary.
export async function openShop(page, origin) {
  const [html] = await Promise.all([
    page.goto(origin + "/loja", { waitUntil: "domcontentloaded" }),
    page.waitForResponse(
      (response) =>
        response.url() === origin + "/api/session" && response.request().method() === "GET",
    ),
  ]);
  return html;
}

export async function showShop(page, host, width) {
  const origin = "http://" + host + ":5173";
  const signedIn = width === 320;
  // No account or previous exercise can affect this review. All writes are refused.
  await page.route(origin + "/api/ratings", (route) =>
    route.request().method() === "GET"
      ? route.fulfill({ json: { count: 0, stars_total: 0 } })
      : route.abort(),
  );
  await page.route(origin + "/api/session", (route) => {
    if (route.request().method() !== "GET") return route.abort();
    return signedIn
      ? route.fulfill({ json: { host, role: "viewer", csrf: "visual" } })
      : route.fulfill({
          status: 401,
          json: { code: "session_required", title: "Entre na loja", status: 401 },
        });
  });
  await page.route(origin + "/api/cart", (route) => {
    if (!signedIn || route.request().method() !== "GET") return route.abort();
    return route.fulfill({
      json: {
        host,
        intent: "00000000-0000-4000-8000-000000000050",
        revision: 1,
        lines: [],
        coupon: null,
        delivery: "pickup",
        valid_until: null,
        subtotal_cents: 0,
        discount_cents: 0,
        shipping_cents: 0,
        total_cents: 0,
      },
    });
  });
  await page.setViewportSize({ width, height: width === 320 ? 850 : 1080 });
  await openShop(page, origin);
  await page.getByText("Loja sem avaliações publicadas", { exact: true }).waitFor();
  const choice = page.locator(".shop-selection");
  if (signedIn) {
    await page.locator(".shop-cart").waitFor();
    await choice.getByRole("radio", { name: "Verde", exact: true }).check();
  }
  await choice.getByRole("radio", { name: "M", exact: true }).check();
  await choice.getByLabel("Estampa", { exact: true }).fill("ANA 10");
  const expected = signedIn ? "Verde · ORLA-27-VD" : "Azul · ORLA-27-AZ";
  await choice
    .locator(".shop-current p")
    .filter({ hasText: expected + " · M · ANA 10" })
    .waitFor();
  await page.locator(".shop-stage .shop-print text").filter({ hasText: "10" }).waitFor();
  await page.locator(".shop-stage .shop-image img").evaluate(async (image) => image.decode());
  await page.evaluate(async () => {
    await document.fonts.ready;
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    window.scrollTo(0, 0);
  });
}
