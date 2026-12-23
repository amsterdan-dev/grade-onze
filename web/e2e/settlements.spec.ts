import { expect, test, type Page } from "@playwright/test";
import type {
  CartState,
  ShopPage,
  OrderReceipt,
  DispatchBoard,
  DispatchReceipt,
  SettlementReport,
} from "../src/api/generated/models";
import { checkLayout } from "./team-support";

const host = "http://aurora.localhost:5173";

async function delivered(page: Page) {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Conta de ensaio indisponível");
  const session = await page.request.post(host + "/api/session", {
    headers: { Origin: host },
    data: { email: "lia@example.test", password },
  });
  expect(session.status()).toBe(200);
  const { csrf } = (await session.json()) as { csrf: string };
  const headers = { Origin: host, "X-CSRF-Token": csrf };
  async function get<T>(path: string): Promise<T> {
    const response = await page.request.get(host + path, { headers });
    expect(response.status()).toBe(200);
    return response.json() as Promise<T>;
  }
  async function post<T>(path: string, data: object): Promise<T> {
    const response = await page.request.post(host + path, {
      data,
      headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
    });
    expect(response.ok()).toBe(true);
    return response.json() as Promise<T>;
  }
  const current = await get<CartState>("/api/cart");
  expect(current.lines).toHaveLength(0);
  const inventory = await get<ShopPage>("/api/shop?q=ORLA-27");
  const shirt = inventory.items.find((item) => item.sku === "ORLA-27");
  if (!shirt) throw new Error("Modelo de ensaio indisponível");
  const cart = await post<CartState>("/api/cart", {
    action: "add",
    intent: current.intent,
    revision: current.revision,
    line_id: null,
    delivery: null,
    coupon: null,
    selection: {
      offer_id: shirt.offer_id,
      revision: shirt.revision,
      sku: "ORLA-27-AZ",
      size: "M",
      quantity: 1,
      print: "SOL 08",
    },
  });
  const sale = await post<OrderReceipt>("/api/orders", {
    intent: cart.intent,
    revision: cart.revision,
    total_cents: cart.total_cents,
    destination: null,
  });
  for (const action of ["issue", "capture"])
    await post("/api/orders/" + sale.id + "/events", { action, adjustment_id: null });
  const path = "/api/fulfillment/order/" + sale.id;
  const plan = await get<DispatchBoard>(path);
  const pieces = plan.pieces.map((p) => p.id);
  const checked = await post<DispatchReceipt>(path, {
    action: "check",
    revision: plan.revision,
    pieces,
  });
  await post(path, {
    action: "pickup",
    revision: checked.revision,
    pieces,
    proof: "REC-" + crypto.randomUUID().toUpperCase(),
  });
  return { id: sale.id, get };
}

test("Repasses · da entrega ao saldo e à reversão, só com decisões explícitas", async ({
  page,
  context,
}) => {
  await page.setViewportSize({ width: 360, height: 840 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const { id, get } = await delivered(page);
  const endpoint = host + "/api/settlements/" + id + "/events";
  let writes = 0;
  page.on("request", (request) => {
    if (request.url() === endpoint && request.method() === "POST") writes++;
  });
  const firstRead = page.waitForResponse(
    (response) =>
      response.url().split("?")[0] === host + "/api/settlements" &&
      response.request().method() === "GET",
  );
  await page.goto(host + "/repasses");
  const initial = await firstRead;
  expect(initial.status()).toBe(200);
  const report = (await initial.json()) as SettlementReport;
  expect(report.rows.some((entry) => entry.order_id === id)).toBe(true);
  const row = page.locator('[data-order="' + id + '"]');
  await row.locator("summary").press("Enter");
  const composition = row.getByRole("heading", { name: "Composição do saldo" });
  await expect(composition).toBeVisible();
  await checkLayout(page);
  async function decide(action: RegExp) {
    const choose = row.getByRole("button", { name: action });
    await expect(choose).toBeEnabled();
    await choose.press("Enter");
    const ok = row.getByRole("button", { name: "Confirmar simulação" });
    await expect(ok).toBeEnabled();
    const answer = page.waitForResponse(
      (r) => r.url() === endpoint && r.request().method() === "POST",
    );
    await ok.press("Enter");
    expect((await answer).status()).toBe(200);
    await expect(ok).toHaveCount(0);
    await expect(composition).toBeVisible();
  }
  await decide(/^Confirmar repasse/);
  await expect(row.locator("summary")).toContainText("Conciliado");
  await decide(/^Abrir contestação/);
  await expect(row.locator("summary")).toContainText("Em contestação");
  await decide(/^Reverter repasse/);
  await expect(row.getByText("Reversão", { exact: true })).toBeVisible();
  await context.setOffline(true);
  await context.setOffline(false);
  // Hold the real response to distinguish the old enabled button from the
  // one authorized by the refreshed statement. A reconnect alone cannot write.
  const update = page.getByRole("button", { name: "Atualizar", exact: true });
  const release = row.getByRole("button", { name: /^Encerrar contestação/ });
  await expect(update).toBeEnabled();
  const held = Promise.withResolvers<void>();
  const requested = Promise.withResolvers<void>();
  await page.route(
    host + "/api/settlements",
    async (route) => {
      requested.resolve();
      await held.promise;
      await route.continue();
    },
    { times: 1 },
  );
  const refreshed = page.waitForResponse(
    (r) => r.url() === host + "/api/settlements" && r.request().method() === "GET",
  );
  try {
    await update.press("Enter");
    await requested.promise;
    await expect(release).toBeDisabled();
    await expect(update).toBeDisabled();
    expect(writes).toBe(3);
  } finally {
    held.resolve();
  }
  expect((await refreshed).status()).toBe(200);
  await expect(release).toBeEnabled();
  expect(writes).toBe(3);
  await decide(/^Encerrar contestação/);
  await expect(row.locator("summary")).toContainText("A repassar");
  const result = await get<SettlementReport>("/api/settlements");
  const item = result.rows.find((position) => position.order_id === id);
  expect(item?.transferred_cents).toBe(0);
  expect(item?.confirm_cents).toBe(item?.seller_cents);
  expect(writes).toBe(4);
});
