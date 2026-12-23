export async function showMarketplace(page, width) {
  const url = "http://central.localhost:5173";
  const items = ["Aurora", "Maré"].map((store, index) => ({
    host: index ? "mare.localhost" : "aurora.localhost",
    store,
    product: {
      sku: "ORLA-27",
      name: "Camisa titular Orla 2027",
      revision: 1,
      unit_cents: index ? 15990 : 14990,
      offer_id: "00000000-0000-4000-8000-00000000000" + index,
      variants: ["blue", "white", "green"].map((color, i) => ({
        color,
        sku: "ORLA-27-" + ["AZ", "BR", "VD"][i],
        sizes: i === 0 && index ? ["M", "G"] : ["P", "M", "G", "GG"],
      })),
    },
  }));
  await page.route(url + "/api/marketplace", (route) =>
    route.fulfill({ json: { items, next_after: null } }),
  );
  await page.setViewportSize({ width, height: width === 320 ? 850 : 1020 });
  await Promise.all([page.waitForResponse(url + "/api/marketplace"), page.goto(url + "/colecoes")]);
  await page.locator(".market-offer").nth(1).waitFor();
  await page.locator(".market-results[aria-busy='false']").waitFor();
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all([...document.images].map((image) => image.decode()));
  });
}
