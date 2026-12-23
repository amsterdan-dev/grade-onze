const host = "aurora.localhost";
const base = "http://" + host + ":5173";
const day = "2026-12-16";

function row(id, source, value, action) {
  const ref = id + "-f151-40ed-a201-5a8812805041";
  const revision = "a".repeat(64);
  const commission = value / 20;
  const seller = value - commission;
  const disputed = action === "release_dispute";
  const paid = action === "dispute";
  const movements = [
    {
      kind: "capture",
      reference: id + "-2a78-43d2-b9ac-af0223f27bb6",
      at: day + "T13:01:00Z",
      cents: value,
    },
  ];
  if (paid || disputed)
    movements.push({
      kind: paid ? "confirm" : "dispute",
      reference: id + "-83cf-48fc-859d-1d9c6f4c36be",
      at: day + "T16:00:00Z",
      cents: paid ? seller : value,
      actor: "00000000-0000-0000-0000-000000000065",
    });
  return {
    source,
    order_id: ref,
    revision,
    delivered: true,
    captured_cents: value,
    refunded_cents: 0,
    pending_cents: 0,
    excess_cents: 0,
    commission_cents: commission,
    seller_cents: seller,
    transferred_cents: paid ? seller : 0,
    held_cents: disputed ? seller : 0,
    disputed_cents: disputed ? value : 0,
    confirm_cents: paid || disputed ? 0 : seller,
    reverse_cents: 0,
    owner: "financeiro",
    issues: paid ? [] : disputed ? ["dispute"] : ["missing_payout"],
    movements,
    actions: [{ action, revision, amount_cents: disputed || paid ? value : seller }],
  };
}

export async function showSettlements(page, width) {
  const json = {
    day,
    currency: "BRL",
    daily: {
      captured_cents: 60000,
      refunded_cents: 0,
      commission_cents: 3000,
      seller_cents: 57000,
      transferred_cents: 19000,
    },
    rows: [
      row("838fe8c1", "team", 30000, "confirm"),
      row("ac2f892a", "direct", 10000, "release_dispute"),
      row("369b121a", "team", 20000, "dispute"),
    ],
  };
  await page.route(base + "/api/session", (route) =>
    route.request().method() === "GET"
      ? route.fulfill({ json: { host, role: "editor", csrf: "visual" } })
      : route.abort(),
  );
  await page.route(base + "/api/settlements**", (route) =>
    route.request().method() === "GET" ? route.fulfill({ json }) : route.abort(),
  );
  await page.setViewportSize({ width, height: width === 320 ? 850 : 1020 });
  await page.goto(base + "/repasses");
  const entry = page.locator(".payout-entry").first();
  await entry.locator("summary").click();
  await page.getByRole("heading", { name: "Composição do saldo" }).waitFor();
  await page.evaluate(async () => {
    await document.fonts.ready;
    window.scrollTo(0, 0);
  });
}
