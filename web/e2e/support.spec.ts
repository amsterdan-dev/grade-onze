import { expect, test, type Page } from "@playwright/test";
import type {
  CartState,
  DispatchBoard,
  DispatchReceipt,
  OrderReceipt,
  ShopPage,
  SupportItem,
  SupportOrder,
  SupportQueue,
} from "../src/api/generated/models";
import { openSupport, supportSamples } from "./support-view.mjs";
import { checkLayout } from "./team-support";

const central = "http://central.localhost:5173";
const shop = "http://aurora.localhost:5173";
test.use({ viewport: { width: 320, height: 850 }, reducedMotion: "reduce" });

function password(agent: boolean) {
  const value = agent ? process.env.SUPPORT_PASSWORD : process.env.DEMO_PASSWORD;
  if (!value) throw new Error("Credenciais fictícias indisponíveis");
  return value;
}

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
async function press(page: Page, name: string) {
  await expect(button(page, name)).toBeEnabled();
  await button(page, name).press("Enter");
}

async function paid(page: Page, amounts: number[]) {
  const login = await page.request.post(shop + "/api/session", {
    headers: { Origin: shop },
    data: { email: "lia@example.test", password: password(false) },
  });
  expect(login.status()).toBe(200);
  const session = (await login.json()) as { csrf: string };
  const headers = { Origin: shop, "X-CSRF-Token": session.csrf };
  async function post<T>(path: string, data: object) {
    const response = await page.request.post(shop + "/api/" + path, {
      headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
      data,
    });
    expect(response.ok()).toBe(true);
    return (await response.json()) as T;
  }
  let cart = (await (await page.request.get(shop + "/api/cart", { headers })).json()) as CartState;
  expect(cart.lines).toHaveLength(0);
  const published: string[] = [];
  try {
    for (const amount of amounts) {
      const sku = "POS-" + crypto.randomUUID().slice(0, 8).toUpperCase();
      await post("catalog/items", {
        sku,
        sizes: ["M"],
        entry: { name: "Camisa " + sku, unit_cents: amount },
      });
      await post("catalog/items/" + sku, { action: "publish", revision: 1, entry: null });
      published.push(sku);
      const catalog = (await (
        await page.request.get(shop + "/api/shop?q=" + sku)
      ).json()) as ShopPage;
      const item = catalog.items.find((product) => product.sku === sku);
      if (!item) throw new Error("Oferta ausente");
      cart = await post<CartState>("cart", {
        action: "add",
        intent: cart.intent,
        revision: cart.revision,
        line_id: null,
        delivery: null,
        coupon: null,
        selection: {
          offer_id: item.offer_id,
          revision: item.revision,
          sku: sku + "-AZ",
          size: "M",
          quantity: 1,
          print: null,
        },
      });
    }
    const order = await post<OrderReceipt>("orders", {
      intent: cart.intent,
      revision: cart.revision,
      total_cents: cart.total_cents,
      destination: null,
    });
    const path = "orders/" + order.id + "/events";
    await post(path, { action: "issue", adjustment_id: null });
    const receipt = await post<OrderReceipt>(path, { action: "capture", adjustment_id: null });
    expect(receipt.payment).toMatchObject({ status: "paid", captured_cents: 10000 });
    return {
      id: order.id,
      pickup: async () => {
        const endpoint = "fulfillment/order/" + order.id;
        const response = await page.request.get(shop + "/api/" + endpoint, { headers });
        expect(response.status()).toBe(200);
        const board = (await response.json()) as DispatchBoard;
        const pieces = board.pieces.map((row) => row.id);
        const checked = await post<DispatchReceipt>(endpoint, {
          action: "check",
          revision: board.revision,
          pieces,
        });
        await post(endpoint, {
          action: "pickup",
          revision: checked.revision,
          pieces,
          proof: "RET-" + crypto.randomUUID().slice(0, 8).toUpperCase(),
        });
      },
    };
  } finally {
    for (const sku of published)
      await post("catalog/items/" + sku, { action: "withdraw", revision: 2, entry: null });
  }
}

function endpoint(item: SupportItem) {
  return central + "/api/support/" + item.store_id + "/" + item.order_id;
}

async function login(page: Page, order: string, agent = false) {
  if (agent) await page.getByRole("radio", { name: "Atendimento" }).check();
  else await page.getByLabel("Endereço da loja").fill("aurora.localhost");
  await page.getByLabel("E-mail").fill(agent ? "atendimento@example.test" : "lia@example.test");
  await page.getByLabel("Senha", { exact: true }).fill(password(agent));
  const [response] = await Promise.all([
    page.waitForResponse(central + "/api/support"),
    press(page, "Entrar no atendimento"),
  ]);
  expect(response.status()).toBe(200);
  const queue = (await response.json()) as SupportQueue;
  const item = queue.items.find((candidate) => candidate.order_id === order);
  if (!item) throw new Error("Pedido ausente da fila");
  expect(item.host).toBe("aurora.localhost");
  await openSupport(page, item.number, item.host);
  return item;
}

async function decision(page: Page, item: SupportItem, name: string) {
  const [response] = await Promise.all([
    page.waitForResponse((r) => r.url() === endpoint(item) && r.request().method() === "POST"),
    press(page, name),
  ]);
  expect(response.status()).toBe(202);
  const result = (await response.json()) as SupportOrder;
  expect(result.item.order_id).toBe(item.order_id);
  expect(result.item.store_id).toBe(item.store_id);
  expect(result.payment).not.toHaveProperty("commission_cents");
  expect(result.payment).not.toHaveProperty("seller_cents");
  return result;
}

async function attend(page: Page, amounts: number[]) {
  const { id: order } = await paid(page, amounts);
  await page.goto(central + "/atendimento");
  const buyer = await login(page, order);
  await page.getByLabel("Assunto").selectOption("return");
  await page.getByLabel("O que aconteceu?").fill("Quero devolver uma camisa.");
  const opened = await decision(page, buyer, "Abrir ocorrência");
  expect(opened.item.case_state).toBe("open");
  await expect(page.locator(".support-detail")).toContainText("Quero devolver uma camisa.");
  await press(page, "Sair do atendimento");
  const target = await login(page, order, true);
  expect(target.case_id).toBe(opened.item.case_id);
  expect(target.accessible).toBe(false);
  await expect(page.locator(".support-detail")).toHaveCount(0);
  await page.getByLabel("Motivo do acesso").fill("Conferir a devolução solicitada.");
  await page.getByLabel("Confirme sua senha").fill(password(true));
  const allowed = await decision(page, target, "Autorizar acesso");
  expect(allowed.item.accessible).toBe(true);
  await expect(page.locator(".support-detail")).toContainText("Quero devolver uma camisa.");
  return allowed;
}

async function discount(page: Page) {
  await press(page, "Novo abatimento");
  await page.getByLabel("Abatimento em reais").fill("30,00");
}

test("B4, D4 e T6 · conferir o ajuste após perder o 202 antes de autorizar outro de mesmo valor", async ({
  page,
  context,
}) => {
  const { item } = await attend(page, [10000]);
  const path = endpoint(item);
  const posted: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url() === path)
      posted.push(request.headers()["idempotency-key"] ?? "");
  });
  await discount(page);
  try {
    await context.setOffline(true);
    await press(page, "Confirmar abatimento");
    await expect(page.getByText(/A ação não foi enviada/)).toBeVisible();
  } finally {
    await context.setOffline(false);
  }
  expect(posted).toHaveLength(0);
  await page.route(
    path,
    async (route) => {
      expect(route.request().method()).toBe("POST");
      const response = await route.fetch();
      expect(response.status()).toBe(202);
      await route.abort();
    },
    { times: 1 },
  );
  await press(page, "Confirmar abatimento");
  await expect(page.getByText(/Resposta não confirmada/)).toBeVisible();
  await expect(button(page, "Novo abatimento")).toHaveCount(0);
  await page.reload();
  await openSupport(page, item.number, item.host);
  expect(posted).toHaveLength(1);
  const id = posted[0];
  if (!id) throw new Error("Referência ausente");
  await expect(page.getByRole("region", { name: "Ajuste " + id })).toContainText("R$ 30,00");
  const result = await decision(page, item, "Simular estorno " + id);
  expect(result.payment).toMatchObject({ refunded_cents: 3000, net_cents: 7000 });
  await discount(page);
  const second = await decision(page, item, "Confirmar abatimento");
  expect(second.payment.adjustments).toHaveLength(2);
  const next = second.payment.adjustments.find((row) => row.id !== id);
  if (!next) throw new Error("A nova decisão exige outra referência");
  expect(next.id).toBe(posted[2]);
  const done = await decision(page, item, "Simular estorno " + next.id);
  expect(done.payment).toMatchObject({ refunded_cents: 6000, net_cents: 4000, pending_cents: 0 });
  expect(
    done.payment.adjustments.every((row) => row.quantity === 0 && row.status === "refunded"),
  ).toBe(true);
  await expect(page.locator(".support-detail")).toContainText("R$ 40,00");
  await page.getByLabel("Resposta à titular").fill("Os dois abatimentos foram confirmados.");
  const resolved = await decision(page, item, "Resolver ocorrência");
  expect(resolved.item.case_state).toBe("resolved");
  await expect(page.locator(".support-detail")).toContainText(
    "Os dois abatimentos foram confirmados.",
  );
  await expect(button(page, "Novo abatimento")).toHaveCount(0);
});

test("D1 e D4 · recusa mantém a peça cancelada, a obrigação e o saldo livre", async ({ page }) => {
  const { item, lines } = await attend(page, [7000, 3000]);
  const line = lines.find((row) => row.next_return_cents === 7000);
  if (!line) throw new Error("Faltou a camisa de setenta reais");
  await press(page, "Cancelar unidade de " + line.title);
  const adjusted = await decision(page, item, "Confirmar cancelamento");
  const adjustment = adjusted.payment.adjustments[0];
  if (!adjustment) throw new Error("Ajuste ausente");
  const failed = await decision(page, item, "Simular recusa " + adjustment.id);
  expect(failed.payment).toMatchObject({ available_cents: 3000, pending_cents: 7000 });
  expect(failed.lines.find((row) => row.id === line.id)?.cancelled).toBe(1);
  const row = page.getByRole("region", { name: "Ajuste " + adjustment.id });
  await expect(row).toContainText("Tentativa recusada");
  await expect(row).toContainText("R$ 70,00");
  await expect(page.locator(".support-detail")).toContainText("R$ 30,00");
  await expect(button(page, "Cancelar unidade de " + line.title)).toHaveCount(0);
  await checkLayout(page);
  const resumed = await decision(page, item, "Retomar estorno " + adjustment.id);
  expect(resumed.payment.adjustments[0]?.attempt_id).not.toBe(adjustment.attempt_id);
  const done = await decision(page, item, "Simular estorno " + adjustment.id);
  expect(done.payment.adjustments).toHaveLength(1);
  expect(done.payment).toMatchObject({ refunded_cents: 7000, net_cents: 3000, pending_cents: 0 });
  await expect(row).toContainText("Estorno confirmado");
  const other = await page.context().newPage();
  try {
    await other.goto(central + "/atendimento");
    await openSupport(other, item.number, item.host);
    await expect(other.locator(".support-detail")).toContainText("Estorno confirmado");
    await press(other, "Sair do atendimento");
    await expect(page.getByText(/A sessão mudou em outra aba/)).toBeVisible();
    await expect(page.locator(".support-detail")).toHaveCount(0);
  } finally {
    await other.close();
  }
});

test("B4 · pedidos 42 homônimos e confirmação independente em incidente", async ({ page }) => {
  const reads: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/api/support/")) reads.push(r.url());
  });
  await supportSamples(page, true);
  await openSupport(page, 42, "aurora.localhost");
  await expect(page.locator(".support-detail")).toContainText("Camisa titular");
  await openSupport(page, 42, "mare.localhost");
  await expect(page.getByText(/Camisa titular/)).toHaveCount(0);
  await page.getByLabel("Motivo do acesso").fill("Conferir a devolução.");
  await page.getByLabel("Confirme sua senha").fill("amostra");
  await expect(button(page, "Autorizar acesso")).toBeDisabled();
  await page.getByRole("checkbox", { name: /verificação independente/ }).check();
  await expect(button(page, "Autorizar acesso")).toBeEnabled();
  expect(reads).toHaveLength(1);
  await checkLayout(page);
});

test("D2 · sem link de pagamento durante a expiração ou a retenção", async ({ page }) => {
  await supportSamples(page, false);
  await openSupport(page, 18, "aurora.localhost");
  await expect(page.locator(".support-detail")).toContainText("expiração");
  await openSupport(page, 27, "aurora.localhost");
  await expect(page.locator(".support-detail")).toContainText("Cobrança retida");
  await press(page, "Atualizar pedido");
  await expect(page.locator(".support-detail")).toContainText(
    "Pagamento recebido. A entrega está impedida.",
  );
  await expect(page.locator(".support-adjustment")).toHaveCount(1);
  await expect(page.locator(".support-adjustment")).toContainText("Entrega impedida · R$ 100,00");
  await expect(page.locator(".support-detail a")).toHaveCount(0);
  await expect(button(page, "Novo abatimento")).toHaveCount(0);
});

test("B4 · retornar à aba após o vencimento remove o extrato da tela", async ({ page }) => {
  await supportSamples(page, true);
  await openSupport(page, 42, "aurora.localhost");
  await expect(page.locator(".support-detail")).toContainText("Camisa titular");
  await page.clock.setFixedTime(new Date("2027-06-05T14:05:01Z"));
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await expect(page.locator(".support-detail")).toHaveCount(0);
  await expect(button(page, "Entrar no atendimento")).toBeVisible();
});

test("B4 · a titular avalia uma vez após a retirada sem ter de abrir uma ocorrência", async ({
  page,
}) => {
  const { id, pickup } = await paid(page, [10000]);
  await page.goto(central + "/atendimento");
  const item = await login(page, id);
  await expect(page.locator(".support-detail")).toContainText("Pagamento confirmado");
  await expect(button(page, "Avaliar entrega")).toHaveCount(0);
  await pickup();
  await press(page, "Atualizar pedido");
  const group = page.getByRole("group", { name: /Como foi a entrega/ });
  await group.getByRole("radio", { name: "5" }).press("Space");
  const rated = await decision(page, item, "Avaliar entrega");
  expect(rated).toMatchObject({ delivered: true, stars: 5, item: { case_id: null } });
  await expect(page.locator(".support-detail")).toContainText("Avaliação da entrega · 5 de 5");
  await expect(button(page, "Avaliar entrega")).toHaveCount(0);
});

test("B4 e D2 · primeiro contato por canal independente e cobrança ainda sem baixa", async ({
  page,
}) => {
  const sequence: string[] = [];
  page.on("request", (r) => {
    const path = new URL(r.url()).pathname;
    if (path === "/api/support" || path.startsWith("/api/support/"))
      sequence.push(r.method() + " " + path);
  });
  await supportSamples(page, true, true);
  await expect(page.getByText("Nenhum pedido disponível nesta conta.")).toBeVisible();
  const open = page.getByText("Primeiro atendimento de segurança");
  await open.press("Enter");
  await page.getByLabel("Endereço da loja").fill("aurora.localhost");
  await page.getByLabel("Número do pedido").fill("42");
  await page.getByLabel("Assunto").selectOption("return");
  await page.getByLabel("Motivo interno").fill("Contato pelo canal independente.");
  await page.getByLabel("Confirme sua senha").fill("amostra");
  await expect(button(page, "Abrir ocorrência de segurança")).toBeDisabled();
  await page.getByRole("checkbox", { name: /verificação independente/ }).check();
  await expect(button(page, "Abrir ocorrência de segurança")).toBeEnabled();
  await page.getByLabel("Número do pedido").fill("43");
  await page.getByLabel("Número do pedido").fill("42");
  await expect(page.getByRole("checkbox", { name: /verificação independente/ })).not.toBeChecked();
  await expect(page.getByLabel("Confirme sua senha")).toHaveValue("");
  await page.getByRole("checkbox", { name: /verificação independente/ }).check();
  await page.getByLabel("Confirme sua senha").fill("amostra");
  await expect(page.locator(".support-detail")).toHaveCount(0);
  expect(sequence).toEqual(["GET /api/support"]);
  const [request] = await Promise.all([
    page.waitForRequest(central + "/api/support/incident"),
    press(page, "Abrir ocorrência de segurança"),
  ]);
  const { host, number, topic, verified } = request.postDataJSON() as {
    host: string;
    number: number;
    topic: string;
    verified: boolean;
  };
  expect({ host, number, topic, verified }).toEqual({
    host: "aurora.localhost",
    number: 42,
    topic: "return",
    verified: true,
  });
  expect(Boolean(await request.headerValue("idempotency-key"))).toBe(true);
  expect(Boolean(await request.headerValue("x-csrf-token"))).toBe(true);
  await expect(page.locator(".support-detail")).toContainText("Aguarde a baixa da cobrança");
  expect(sequence).toEqual([
    "GET /api/support",
    "POST /api/support/incident",
    "GET /api/support",
    expect.stringMatching(/^GET \/api\/support\/[^/]+\/[^/]+$/),
  ]);
  await expect(button(page, "Resolver ocorrência")).toHaveCount(0);
  await expect(page.getByLabel("Motivo interno")).toHaveCount(0);
  await checkLayout(page);
});
