import { expect, test, type Page, type Request } from "@playwright/test";
import type { CartState, OrderPage, OrderReceipt } from "../src/api/generated/models";
import { openShop } from "./shop-view.mjs";
import { checkLayout } from "./team-support";

const aurora = "http://aurora.localhost:5173";
const mare = "http://mare.localhost:5173";
const orders = "/api/orders";

test.use({ viewport: { width: 360, height: 850 }, reducedMotion: "reduce" });

function button(page: Page, name: string) {
  return page.getByRole("button", { name, exact: true });
}

async function press(page: Page, name: string) {
  const control = button(page, name);
  await expect(control).toBeEnabled();
  await control.press("Enter");
}

async function login(page: Page, host: string) {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Conta de teste indisponível");
  const response = await page.request.post(host + "/api/session", {
    headers: { Origin: host },
    data: { email: "lia@example.test", password },
  });
  expect(response.status()).toBe(200);
  const { csrf } = await response.json();
  const headers = { Origin: host, "X-CSRF-Token": csrf };
  const cart = await page.request.get(host + "/api/cart", { headers });
  expect(cart.status()).toBe(200);
  expect(((await cart.json()) as CartState).lines).toHaveLength(0);
  return headers;
}

async function add(page: Page, print: string) {
  await page.getByRole("radio", { name: "M", exact: true }).check();
  await page.getByLabel("Estampa", { exact: true }).fill(print);
  const [response] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith("/api/cart") && r.request().method() === "POST"),
    press(page, "Adicionar ao carrinho"),
  ]);
  expect(response.status()).toBe(200);
  const cart = (await response.json()) as CartState;
  await expect(page.locator(".cart-line")).toHaveCount(cart.lines.length);
  return cart;
}

async function submit(page: Page, label: string, suffix: string, status = 200) {
  const [response] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith(suffix) && r.request().method() === "POST"),
    press(page, label),
  ]);
  expect(response.status()).toBe(status);
  for (const header of ["x-csrf-token", "idempotency-key"])
    expect(Boolean(await response.request().headerValue(header))).toBe(true);
  return (await response.json()) as OrderReceipt;
}

async function pay(page: Page, receipt: OrderReceipt) {
  await expect(page.getByRole("heading", { name: "Pedido registrado" })).toBeVisible();
  const path = orders + "/" + receipt.id + "/events";
  const issued = await submit(page, "Emitir cobrança de teste", path);
  expect(issued.payment.status).toBe("pending");
  const paid = await submit(page, "Simular pagamento", path);
  expect(paid.payment).toMatchObject({
    status: "paid",
    captured_cents: receipt.total_cents,
    attempt_id: receipt.payment.attempt_id,
  });
  await expect(page.getByText(/Pagamento confirmado/).first()).toBeVisible();
}

async function find(page: Page, id: string, scope = "Vendas da loja") {
  let cartReads = 0;
  function count(request: Request) {
    if (request.method() === "GET" && request.url().endsWith("/api/cart")) cartReads++;
  }
  page.on("request", count);
  try {
    await press(page, scope);
    await press(page, "Abrir pedido " + id);
    expect(cartReads).toBe(0);
  } finally {
    page.off("request", count);
  }
}

test("F2 e D6 · recuperar o protocolo da Aurora e pagar uma vez preserva as duas estampas", async ({
  page,
}) => {
  const headers = await login(page, aurora);
  await openShop(page, aurora);
  await add(page, "ANA 10");
  await add(page, "BIA 11");
  await press(page, "Editar peça 2");
  await page.getByLabel("Editar estampa", { exact: true }).fill("BIA 12");
  await press(page, "Salvar peça");
  await expect(button(page, "Salvar peça")).toHaveCount(0);
  await page.reload();
  await expect(page.locator(".cart-line").nth(1)).toContainText("BIA 12");
  await press(page, "Revisar pedido");
  await expect(page.getByRole("heading", { name: "Revisar pedido" })).toBeFocused();
  await checkLayout(page);
  const writes: OrderReceipt[] = [];
  await page.route(aurora + orders, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    const accepted = await route.fetch();
    expect(accepted.status()).toBe(200);
    writes.push((await accepted.json()) as OrderReceipt);
    await route.abort();
  });
  await press(page, "Confirmar pedido");
  await expect(page.getByText(/Confirmação pendente/).first()).toBeVisible();
  const order = writes[0];
  if (!order) throw new Error("A confirmação não chegou à API");
  expect(order.lines.map((item) => [item.sku, item.size, item.print])).toEqual([
    ["ORLA-27-AZ", "M", "ANA 10"],
    ["ORLA-27-AZ", "M", "BIA 12"],
  ]);
  expect(order.total_cents).toBe(29980);
  await page.reload();
  await expect(button(page, "Consultar pedido")).toBeVisible();
  await expect(page.getByRole("main").getByRole("heading", { level: 1 })).toHaveText(
    "Resultado da compra",
  );
  await checkLayout(page);
  await expect(button(page, "Revisar pedido")).toHaveCount(0);
  await press(page, "Consultar pedido");
  await press(page, "Abrir pedido " + order.id);
  await expect(page.getByRole("heading", { name: "Pedido registrado" })).toBeFocused();
  await expect(page.getByText("ANA 10", { exact: false }).first()).toBeVisible();
  await expect(page.getByText("BIA 12", { exact: false }).first()).toBeVisible();
  await pay(page, order);
  await find(page, order.id, "Meus pedidos");
  await expect(page.getByText(/Pagamento confirmado/).first()).toBeVisible();
  expect(writes).toHaveLength(1);
  const check = await page.request.get(aurora + orders + "?intent=" + order.intent, { headers });
  const result = (await check.json()) as OrderPage;
  expect(result.items.map((entry) => entry.id)).toEqual([order.id]);
});

test("T5 · o retorno antigo sem resultado não reabre a compra confirmada em outra aba", async ({
  page,
  context,
}) => {
  await login(page, mare);
  await openShop(page, mare);
  const cart = await add(page, "MARI 27");
  await press(page, "Revisar pedido");
  const other = await context.newPage();
  const submitNow = Promise.withResolvers<void>();
  const old = Promise.withResolvers<void>();
  const held = Promise.withResolvers<void>();
  const started = Promise.withResolvers<void>();
  const requests: Request[] = [];
  const counts: number[] = [];
  for (const tab of [page, other]) {
    tab.on("request", (req) => {
      if (req.method() === "POST" && req.url() === mare + orders) requests.push(req);
    });
  }
  await page.route(mare + orders, async (route) => {
    if (route.request().method() === "POST") {
      started.resolve();
      await submitNow.promise;
    }
    await route.continue();
  });
  await other.route(
    (url) => url.pathname === orders && url.searchParams.get("intent") === cart.intent,
    async (route) => {
      const response = await route.fetch();
      const found = (await response.json()) as OrderPage;
      counts.push(found.items.length);
      if (counts.length === 1) {
        held.resolve();
        await old.promise;
      }
      await route.fulfill({ response });
    },
  );
  try {
    await press(page, "Confirmar pedido");
    await started.promise;
    await openShop(other, mare);
    await press(other, "Consultar pedido");
    await held.promise;
    await expect(button(other, "Revisar pedido")).toHaveCount(0);
    expect(counts).toEqual([0]);
    const response = page.waitForResponse(
      (reply) => reply.url() === mare + orders && reply.request().method() === "POST",
    );
    submitNow.resolve();
    const order = (await (await response).json()) as OrderReceipt;
    expect(order).toMatchObject({
      host: "mare.localhost",
      total_cents: 15990,
      intent: cart.intent,
    });
    await expect.poll(() => counts.includes(1)).toBe(true);
    old.resolve();
    await expect(button(other, "Abrir pedido " + order.id)).toBeVisible();
    await expect(button(other, "Confirmar pedido")).toHaveCount(0);
    await expect(button(other, "Revisar carrinho")).toHaveCount(0);
    await pay(page, order);
    expect(requests).toHaveLength(1);
  } finally {
    submitNow.resolve();
    old.resolve();
  }
});

async function withShirts(
  page: Page,
  prices: Record<string, number>,
  exercise: () => Promise<void>,
) {
  const headers = await login(page, aurora);
  const endpoint = aurora + "/api/catalog/items";
  const published: string[] = [];
  const send = async (suffix: string, data: object) => {
    const response = await page.request.post(endpoint + suffix, {
      headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
      data,
    });
    expect(response.ok()).toBe(true);
  };
  try {
    for (const [sku, amount] of Object.entries(prices)) {
      await send("", { sku, sizes: ["M"], entry: { name: "Camisa " + sku, unit_cents: amount } });
      await send("/" + sku, { action: "publish", revision: 1, entry: null });
      published.push(sku);
    }
    await openShop(page, aurora);
    for (const sku of published) {
      await page.getByLabel("Buscar camisas").fill(sku);
      await press(page, "Buscar");
      await expect(page.locator(".shop-selection h1")).toHaveText("Camisa " + sku);
      await expect(page.getByRole("radio", { name: /Verde.*indisponível/ })).toBeDisabled();
      await add(page, "SOL 08");
    }
    await press(page, "Revisar pedido");
    await exercise();
  } finally {
    for (const sku of published)
      await send("/" + sku, { action: "withdraw", revision: 2, entry: null });
  }
}

test("D4 e T6 · uma resposta perdida não duplica o abatimento de trinta reais", async ({
  page,
  context,
}) => {
  await withShirts(page, { "SOL-100": 10000 }, async () => {
    const order = await submit(page, "Confirmar pedido", orders);
    expect(order.total_cents).toBe(10000);
    await pay(page, order);
    await find(page, order.id);
    await press(page, "Abatimento");
    await page.getByLabel("Valor do abatimento em reais", { exact: true }).fill("30,00");
    const path = orders + "/" + order.id;
    const pending: OrderReceipt[] = [];
    const sent: Request[] = [];
    await page.route(aurora + path + "/adjustments", async (route) => {
      sent.push(route.request());
      const response = await route.fetch();
      expect(response.status()).toBe(202);
      pending.push((await response.json()) as OrderReceipt);
      await route.abort();
    });
    await context.setOffline(true);
    try {
      await press(page, "Confirmar abatimento");
      await expect(page.getByText(/A ação não foi enviada/)).toBeVisible();
    } finally {
      await context.setOffline(false);
    }
    await expect(button(page, "Confirmar abatimento")).toBeEnabled();
    expect(sent).toHaveLength(0);
    await press(page, "Confirmar abatimento");
    await expect.poll(() => pending.length).toBe(1);
    const receipt = pending[0];
    const adjustment = receipt?.payment.adjustments[0];
    if (!adjustment) throw new Error("Faltou o protocolo do abatimento");
    expect(adjustment).toMatchObject({
      reason: "discount",
      quantity: 0,
      amount_cents: 3000,
      status: "queued",
    });
    expect(await sent[0]?.headerValue("idempotency-key")).toBe(adjustment.id);
    expect(receipt?.payment.pending_cents).toBe(3000);
    await page.evaluate(() => window.dispatchEvent(new Event("online")));
    await expect(page.getByText(/Não foi possível confirmar a situação/)).toBeVisible();
    await expect(button(page, "Atualizar pedido")).toBeVisible();
    await page.reload();
    await press(page, "Abrir pedido " + order.id);
    const settle = "Simular estorno " + adjustment.id;
    await expect(button(page, settle)).toBeVisible();
    await checkLayout(page);
    const confirmed = await submit(page, settle, path + "/events");
    expect(confirmed.payment).toMatchObject({
      pending_cents: 0,
      refunded_cents: 3000,
      available_cents: 7000,
    });
    expect(confirmed.payment.adjustments).toHaveLength(1);
    expect(confirmed.lines[0]?.cancelled).toBe(0);
    expect(confirmed.lines[0]?.next_return_cents).toBe(7000);
    await press(page, "Cancelar uma unidade de SOL-100-AZ · SOL 08");
    await expect(page.getByText(/Valor a devolver · R\$\s*70,00/)).toBeVisible();
    await press(page, "Voltar sem alterar");
    expect(sent).toHaveLength(1);
  });
});

test("um abatimento integral permite cancelar a peça sem outro estorno", async ({ page }) => {
  await withShirts(page, { "RIO-100": 10000 }, async () => {
    const order = await submit(page, "Confirmar pedido", orders);
    await pay(page, order);
    await find(page, order.id);
    await press(page, "Abatimento");
    await page.getByLabel("Valor do abatimento em reais", { exact: true }).fill("100,00");
    const path = orders + "/" + order.id + "/adjustments";
    const granted = await submit(page, "Confirmar abatimento", path, 202);
    expect(granted.lines[0]?.next_return_cents).toBe(0);
    await expect(button(page, "Abatimento")).toHaveCount(0);
    await press(page, "Cancelar uma unidade de RIO-100-AZ · SOL 08");
    await expect(page.getByText(/sem gerar outro estorno/)).toBeVisible();
    const cancelled = await submit(page, "Confirmar cancelamento", path, 202);
    expect(cancelled.lines[0]?.cancelled).toBe(1);
    expect(cancelled.payment.adjustments).toEqual(granted.payment.adjustments);
    await expect(button(page, "Confirmar cancelamento")).toHaveCount(0);
    await expect(page.getByText(/Nenhum estorno adicional é necessário/)).toBeVisible();
    await expect(page.getByText("Unidades canceladas · 1")).toBeVisible();
  });
});

test("D1 e D4 · uma recusa mantém os setenta reais devidos sem recolocar a camisa", async ({
  page,
}) => {
  await withShirts(page, { "AREIA-70": 7000, "AREIA-30": 3000 }, async () => {
    const order = await submit(page, "Confirmar pedido", orders);
    expect(order.total_cents).toBe(10000);
    await pay(page, order);
    await find(page, order.id);
    await press(page, "Cancelar uma unidade de AREIA-70-AZ · SOL 08");
    const path = orders + "/" + order.id;
    const accepted = await submit(page, "Confirmar cancelamento", path + "/adjustments", 202);
    const adjustment = accepted.payment.adjustments[0];
    if (!adjustment) throw new Error("O cancelamento não tem referência");
    expect(adjustment).toMatchObject({ reason: "cancel", quantity: 1, amount_cents: 7000 });
    const events = path + "/events";
    const refused = await submit(page, "Simular recusa " + adjustment.id, events);
    expect(refused.payment).toMatchObject({
      pending_cents: 7000,
      available_cents: 3000,
      refunded_cents: 0,
    });
    await expect(page.getByText(/R\$\s*70,00/).first()).toBeVisible();
    await expect(page.getByText(/R\$\s*30,00/).first()).toBeVisible();
    const resumed = await submit(page, "Retomar estorno " + adjustment.id, events);
    expect(resumed.payment.adjustments[0]?.id).toBe(adjustment.id);
    expect(resumed.payment.adjustments[0]?.attempt_id).not.toBe(adjustment.attempt_id);
    const confirmed = await submit(page, "Simular estorno " + adjustment.id, events);
    expect(confirmed.payment).toMatchObject({
      pending_cents: 0,
      refunded_cents: 7000,
      available_cents: 3000,
    });
    expect(confirmed.payment.adjustments).toHaveLength(1);
    expect(confirmed.lines.map((line) => line.cancelled)).toEqual([1, 0]);
  });
});

test("F2 · após uma consulta indisponível, só uma ausência confirmada permite rever a entrega", async ({
  page,
}) => {
  await login(page, aurora);
  await openShop(page, aurora);
  await add(page, "SOL 27");
  await page.getByRole("radio", { name: /Entrega por/ }).check();
  await page.getByLabel("Cupom", { exact: true }).fill("torcida10");
  await expect(button(page, "Revisar pedido")).toBeDisabled();
  await press(page, "Aplicar condições");
  await expect(page.locator(".shop-total")).toContainText(/R\$\s*149,91/);
  await press(page, "Revisar pedido");
  await page.getByLabel("Destino fictício").selectOption("centro");
  let writes = 0;
  let reads = 0;
  await page.route(
    (url) => url.pathname === orders,
    async (route) => {
      if (route.request().method() === "POST") {
        writes++;
        expect(route.request().postDataJSON()).toMatchObject({
          destination: "centro",
          total_cents: 14991,
        });
        return route.abort();
      }
      reads++;
      if (reads === 1) return route.abort();
      await route.continue();
    },
  );
  await press(page, "Confirmar pedido");
  await press(page, "Consultar pedido");
  await expect(page.getByText(/Não foi possível confirmar o pedido/)).toBeVisible();
  await expect(button(page, "Revisar carrinho")).toHaveCount(0);
  await expect(button(page, "Confirmar pedido")).toHaveCount(0);
  await press(page, "Consultar pedido");
  await expect(page.getByText("Pedido ainda não registrado")).toBeVisible();
  await press(page, "Revisar carrinho");
  await expect(page.getByLabel("Cupom", { exact: true })).toHaveValue("TORCIDA10");
  await expect(page.getByRole("radio", { name: /Entrega por/ })).toBeChecked();
  await expect(page.locator(".cart-line")).toContainText("SOL 27");
  expect(writes).toBe(1);
  await press(page, "Remover peça 1");
  await expect(page.locator(".cart-line")).toHaveCount(0);
  await add(page, "SOL 27");
  await expect(page.getByRole("radio", { name: "Retirada grátis" })).toBeChecked();
  await expect(page.getByLabel("Cupom", { exact: true })).toHaveValue("");
  await press(page, "Remover peça 1");
  await expect(page.locator(".cart-line")).toHaveCount(0);
});
