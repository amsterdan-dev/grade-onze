export async function showStatement(page, width) {
  const host = "aurora.localhost";
  const url = "http://" + host + ":5173";
  const id = (i) => "00000000-0000-4000-8000-0000000000" + i;
  const personal = width === 320;
  const item = {
    id: id(10),
    intent: id(11),
    host,
    revision: 2,
    placed_at: "2026-12-22T18:10:00Z",
    expires_at: "2026-12-22T18:25:00Z",
    reservation: "committed",
    coupon: null,
    valid_until: null,
    delivery: "pickup",
    destination: null,
    lines: ["ANA 10", "BIA 12"].map((print, index) => ({
      id: id(20 + index),
      sku: "ORLA-27-AZ",
      name: "Camisa titular Orla 2027",
      offer_id: id(15),
      size: "M",
      unit_cents: 14990,
      net_cents: 14990,
      cancelled: 0,
      next_return_cents: 14990,
      print,
      quantity: 1,
      revision: 1,
      color: "blue",
    })),
    subtotal_cents: 29980,
    discount_cents: 0,
    shipping_cents: 0,
    total_cents: 29980,
    payment: {
      order_id: id(10),
      attempt_id: id(12),
      status: "paid",
      currency: "BRL",
      total_cents: 29980,
      captured_cents: 29980,
      refunded_cents: 0,
      pending_cents: 3000,
      available_cents: 26980,
      disputed_cents: 0,
      excess_cents: 0,
      commission_cents: personal ? null : 1499,
      net_cents: 29980,
      seller_cents: personal ? null : 28481,
      adjustments: [
        {
          id: id(30),
          attempt_id: id(31),
          amount_cents: 3000,
          line_id: null,
          quantity: 0,
          reason: "discount",
          status: "failed",
        },
      ],
    },
  };
  await page.route(url + "/api/session", (route) =>
    route.request().method() === "GET"
      ? route.fulfill({ json: { host, role: "editor", csrf: "visual" } })
      : route.abort(),
  );
  await page.route(url + "/api/orders**", (route) =>
    route.request().method() === "GET"
      ? route.fulfill({ json: { items: [item], next_after: null } })
      : route.abort(),
  );
  await page.setViewportSize({ width, height: width === 320 ? 850 : 1020 });
  await page.goto(url + "/loja?area=" + (personal ? "pedidos" : "vendas"));
  await page.getByRole("button", { name: "Abrir pedido " + item.id }).click();
  await page.getByRole("heading", { name: "Pedido registrado" }).waitFor();
  await page.evaluate(async () => {
    await document.fonts.ready;
    window.scrollTo(0, 0);
  });
}
