import { expect, test, type Page } from "@playwright/test";
import type {
  CartState,
  DispatchBoard,
  DispatchReceipt,
  OrderReceipt,
  RatingCheck,
  RatingReview,
  RatingSummary,
  ShopPage,
  SupportCommand,
  SupportQueue,
} from "../src/api/generated/models";
import { openSupport } from "./support-view.mjs";
import { addAuthenticator, checkChallenge, checkLayout, checkReplay } from "./team-support";

const central = "http://central.localhost:5173";
const store = "http://aurora.localhost:5173";
const neighbor = "http://mare.localhost:5173";

test.use({ viewport: { width: 320, height: 850 }, reducedMotion: "reduce" });

async function press(page: Page, name: string) {
  const button = page.getByRole("button", { name, exact: true });
  await expect(button).toBeEnabled();
  await button.press("Enter");
}

async function supplier(page: Page, password: string) {
  const api = page.request;
  const login = await api.post(store + "/api/session", {
    headers: { Origin: store },
    data: { email: "lia@example.test", password },
  });
  expect(login.status()).toBe(200);
  const { csrf } = (await login.json()) as { csrf: string };
  const headers = { Origin: store, "X-CSRF-Token": csrf };
  return async function call<T>(path: string, data?: object) {
    const url = store + "/api/" + path;
    const response = data
      ? await api.post(url, {
          headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
          data,
        })
      : await api.get(url, { headers });
    expect(response.ok()).toBe(true);
    return response.json() as Promise<T>;
  };
}

async function delivery(call: Awaited<ReturnType<typeof supplier>>) {
  const product = (await call<ShopPage>("shop?q=ORLA-27")).items.find((p) => p.sku === "ORLA-27");
  if (!product) throw new Error("Camisa de demonstração indisponível");
  const empty = await call<CartState>("cart");
  expect(empty.lines).toHaveLength(0);
  const cart = await call<CartState>("cart", {
    intent: empty.intent,
    revision: empty.revision,
    action: "add",
    selection: {
      offer_id: product.offer_id,
      revision: product.revision,
      sku: "ORLA-27-AZ",
      size: "M",
      quantity: 1,
      print: null,
    },
    delivery: null,
    coupon: null,
    line_id: null,
  });
  const order = await call<OrderReceipt>("orders", {
    intent: cart.intent,
    revision: cart.revision,
    total_cents: cart.total_cents,
    destination: null,
  });
  for (const action of ["issue", "capture"]) {
    await call("orders/" + order.id + "/events", { action, adjustment_id: null });
  }
  const path = "fulfillment/order/" + order.id;
  const board = await call<DispatchBoard>(path);
  const pieces = board.pieces.map((piece) => piece.id);
  const checked = await call<DispatchReceipt>(path, {
    action: "check",
    revision: board.revision,
    pieces,
  });
  await call(path, {
    action: "pickup",
    revision: checked.revision,
    pieces,
    proof: "RET-" + crypto.randomUUID().slice(0, 8).toUpperCase(),
  });
  return order.id;
}

async function rate(page: Page, id: string, password: string, share: boolean) {
  const queue = page.waitForResponse(central + "/api/support");
  await page.goto(central + "/atendimento");
  if (!share) {
    await page.getByLabel("Endereço da loja").fill("aurora.localhost");
    await page.getByLabel("E-mail").fill("lia@example.test");
    await page.getByLabel("Senha", { exact: true }).fill(password);
    await press(page, "Entrar no atendimento");
  }
  const result = (await (await queue).json()) as SupportQueue;
  const item = result.items.find((row) => row.order_id === id);
  if (!item) throw new Error("Pedido de teste ausente");
  await openSupport(page, item.number, item.host);
  const optIn = page.getByRole("checkbox", { name: /Contribuir com a média da loja/ });
  const stars = share ? 4 : 2;
  await expect(optIn).toBeVisible();
  await expect(optIn).not.toBeChecked();
  await page.getByRole("radio", { name: String(stars), exact: true }).press("Space");
  if (share) await optIn.press("Space");
  const [response] = await Promise.all([
    page.waitForResponse(
      (res) => res.url().endsWith("/" + id) && res.request().method() === "POST",
    ),
    press(page, "Avaliar entrega"),
  ]);
  expect(response.status()).toBe(202);
  expect(response.request().postDataJSON() as SupportCommand).toEqual({
    action: "rate",
    stars,
    share,
  });
  await expect(page.locator(".support-detail")).toContainText(
    "Avaliação da entrega · " + stars + " de 5",
  );
}

async function queue(page: Page, button: string, action: "hold" | "publish" | null) {
  const [issued, completed] = await Promise.all([
    page.waitForResponse(central + "/api/rating-challenges"),
    page.waitForResponse(central + "/api/rating-reviews"),
    press(page, button),
  ]);
  expect([issued.status(), completed.status()]).toEqual([200, 200]);
  const challenge = await checkChallenge(issued, "verify");
  const check = issued.request().postDataJSON() as RatingCheck;
  const { query } = completed.request().postDataJSON() as { query: RatingCheck };
  expect(check).toEqual(query);
  expect(query.decision?.action ?? null).toEqual(action);
  const review = (await completed.json()) as RatingReview;
  expect(review.receipt === (action ? challenge.id : null)).toBe(true);
  if (action) await checkReplay(page, completed.request());
  return review.items;
}

async function score(page: Page, origin: string) {
  const result = await page.request.get(origin + "/api/ratings");
  expect(result.status()).toBe(200);
  return result.json() as Promise<RatingSummary>;
}

test("a autorização da compradora e a moderação limitam a média à loja de origem", async ({
  page,
}) => {
  // Duas compras completas, duas avaliações e quatro assinaturas em uma única fila.
  test.slow();
  const password = process.env.DEMO_PASSWORD;
  const operator = process.env.MODERATOR_PASSWORD;
  if (!password || !operator) throw new Error("Credenciais de demonstração indisponíveis");
  const empty = { count: 0, stars_total: 0 };
  expect(await score(page, store)).toEqual(empty);
  const other = await score(page, neighbor);
  expect(other).toEqual(empty);
  const buyer = await page.context().newPage();
  const remove = await addAuthenticator(page);
  try {
    const call = await supplier(buyer, password);
    await rate(buyer, await delivery(call), password, false);
    await page.goto(central + "/moderacao");
    await page.getByLabel("E-mail").fill("notas@example.test");
    await page.getByLabel("Senha", { exact: true }).fill(operator);
    await press(page, "Entrar na moderação");
    await press(page, "Usar chave de acesso");
    await expect(page.getByRole("heading", { name: "Chave cadastrada" })).toBeFocused();
    expect(await queue(page, "Moderar avaliações", null)).toHaveLength(0);
    await rate(buyer, await delivery(call), password, true);
    expect(await score(page, store)).toEqual(empty);
    const pending = await queue(page, "Atualizar fila", null);
    expect(pending).toHaveLength(1);
    expect(pending[0]).toMatchObject({
      status: "pending",
      stars: 4,
      store: { host: "aurora.localhost" },
    });
    expect(Object.keys(pending[0] ?? {}).sort()).toEqual([
      "id",
      "reason",
      "revision",
      "stars",
      "status",
      "store",
    ]);
    const publish = page.getByRole("button", { name: /^Publicar avaliação/ });
    await publish.press("Enter");
    const modal = page.getByRole("dialog");
    await expect(modal).toContainText("aurora.localhost");
    await expect(modal.getByRole("button", { name: "Cancelar" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(publish).toBeFocused();
    await publish.press("Enter");
    await expect(modal.getByRole("button", { name: "Confirmar publicação" })).toBeDisabled();
    await modal.getByRole("radio", { name: "Compra verificada" }).press("Space");
    await checkLayout(page);
    const published = await queue(page, "Confirmar publicação", "publish");
    expect(published[0]).toMatchObject({ id: pending[0]?.id, status: "published" });
    await expect(page.getByRole("status")).toContainText("Publicação confirmada");
    expect(await score(page, store)).toEqual({ count: 1, stars_total: 4 });
    expect(await score(page, neighbor)).toEqual(other);
    await buyer.goto(store + "/loja");
    await expect(buyer.getByText("Loja · 4,0 de 5 · 1 avaliação")).toBeVisible();
    await buyer.goto(neighbor + "/loja");
    await expect(buyer.getByText("Loja sem avaliações publicadas")).toBeVisible();
    await expect(buyer.getByText("Loja · 4,0 de 5 · 1 avaliação")).toHaveCount(0);
    await page.getByRole("button", { name: /^Reter avaliação/ }).press("Enter");
    await modal.getByRole("radio", { name: "Avaliação inválida" }).press("Space");
    const held = await queue(page, "Confirmar retenção", "hold");
    expect(held[0]).toMatchObject({ id: pending[0]?.id, status: "held", reason: "invalid" });
    await expect(publish).toBeEnabled();
    await checkLayout(page);
    expect(await score(page, store)).toEqual(empty);
    await press(page, "Sair");
    await expect(page.getByRole("button", { name: "Entrar na moderação" })).toBeVisible();
  } finally {
    await remove();
    await buyer.close();
  }
});

test("uma média inválida não impede consultar a coleção e permite tentar de novo", async ({
  page,
}) => {
  let calls = 0;
  await page.route(store + "/api/ratings", (route) =>
    route.fulfill({ json: calls++ ? { count: 0, stars_total: 0 } : { count: 1, stars_total: 6 } }),
  );
  await page.goto(store + "/loja");
  await expect(page.getByRole("searchbox")).toBeEnabled();
  await press(page, "Consultar avaliações da loja");
  await expect(page.getByText("Loja sem avaliações publicadas")).toBeVisible();
});

test("sem JavaScript a vitrine nunca anuncia uma consulta que não começou", async ({ browser }) => {
  const page = await browser.newPage({ javaScriptEnabled: false });
  try {
    await page.goto(store + "/loja");
    await expect(page.locator(".shop-account-row")).toContainText("aurora.localhost");
    await expect(page.getByText("Consultando avaliações da loja…")).toHaveCount(0);
    await expect(page.getByText("Avaliações disponíveis com JavaScript.")).toBeVisible();
  } finally {
    await page.close();
  }
});
