import { expect, test, type Page, type Request, type Response } from "@playwright/test";
import type { DisplayOffer, PurchaseReceipt as Receipt } from "../src/api/generated/models";
import { checkLayout } from "./team-support";

const email = "lia@example.test";
const sku = "ORLA-27";
const name = "Camisa titular Orla 2027";
const purchases = "/api/demo-purchases";
const history = "Minhas compras de teste";

const aurora = { host: "aurora.localhost", size: "M", quantity: 2, cents: 14990 };
const mare = { host: "mare.localhost", size: "G", quantity: 1, cents: 15990 };
type Choice = typeof aurora;

function origin(choice: Choice) {
  return "http://" + choice.host + ":5173";
}

function price(cents: number) {
  return new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(cents / 100);
}

async function checkPublic(response: Response | null, choice: Choice, privateValues: string[]) {
  if (!response) throw new Error("Falta o HTML da vitrine");
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html.includes(name) && html.includes(sku)).toBe(true);
  expect(html.includes((choice.cents / 100).toFixed(2).replace(".", ","))).toBe(true);
  const hidden = [email, purchases, "/api/session", ...privateValues];
  expect(hidden.every((value) => !html.includes(value))).toBe(true);
}

async function review(page: Page, choice: Choice, password: string) {
  const privateCalls: string[] = [];
  const observe = (request: Request) => {
    const path = new URL(request.url()).pathname;
    if (path === purchases || path === "/api/session") privateCalls.push(path);
  };
  page.on("request", observe);
  await checkPublic(await page.goto(origin(choice) + "/"), choice, []);
  const display = await page.request.get(origin(choice) + "/api/display-offer");
  expect(display.status()).toBe(200);
  const { offer, purchases_enabled } = (await display.json()) as DisplayOffer;
  expect(purchases_enabled).toBe(true);
  if (!offer) throw new Error("Falta a oferta da vitrine de teste");
  expect(offer).toMatchObject({
    name,
    sku,
    unit_cents: choice.cents,
    sizes: ["P", "M", "G", "GG"],
  });
  const size = page.getByRole("radio", { name: choice.size, exact: true });
  await expect(size).toBeEnabled();
  await size.press("Space");
  await expect(size).toBeChecked();
  await page.getByRole("spinbutton", { name: "Quantidade" }).fill(String(choice.quantity));
  page.off("request", observe);
  expect(privateCalls).toEqual([]);
  await page.getByRole("button", { name: "Revisar compra de teste" }).press("Enter");
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("E-mail").fill(email);
  await dialog.getByLabel("Senha", { exact: true }).fill(password);
  await dialog.getByRole("button", { name: "Entrar para comprar" }).press("Enter");
  await expect(dialog.getByRole("heading", { name: "Confira sua compra" })).toBeFocused();
  await expect(dialog).toContainText(name);
  await expect(dialog).toContainText(price(choice.cents * choice.quantity));
  for (const width of [360, 768, 1440, 320]) {
    await page.setViewportSize({ width, height: 850 });
    const fits = await dialog.evaluate((node) => {
      return (
        matchMedia("(prefers-reduced-motion: reduce)").matches &&
        document.documentElement.scrollWidth <= innerWidth &&
        node.scrollWidth <= node.clientWidth
      );
    });
    expect(fits).toBe(true);
  }
  await checkLayout(page);
  return {
    offer_id: offer.id,
    revision: offer.revision,
    sku,
    size: choice.size,
    quantity: choice.quantity,
  };
}

async function readHistory(page: Page, action: string) {
  const trigger = page.getByRole("button", { name: action, exact: true });
  await expect(trigger).toBeEnabled();
  const [response] = await Promise.all([
    page.waitForResponse(
      (reply) => reply.url().endsWith(purchases) && reply.request().method() === "GET",
    ),
    trigger.press("Enter"),
  ]);
  expect(response.status()).toBe(200);
  expect(Boolean(await response.request().headerValue("x-csrf-token"))).toBe(true);
  return ((await response.json()) as { purchases: Receipt[] }).purchases;
}

async function buy(page: Page, choice: Choice, password: string, loss: "before" | "after") {
  const command = await review(page, choice, password);
  const url = origin(choice) + purchases;
  const attempts: Request[] = [];
  let saved: Receipt | undefined;
  await page.route(url, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    attempts.push(route.request());
    if (attempts.length > 1) return route.continue();
    if (loss === "after") {
      const reply = await route.fetch();
      expect(reply.status()).toBe(200);
      saved = (await reply.json()) as Receipt;
    }
    await route.abort();
  });

  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Confirmar compra de teste" }).press("Enter");
  await expect(dialog.getByRole("heading", { name: "Confira o registro" })).toBeFocused();
  if (loss === "after") {
    if (!saved) throw new Error("A compra deveria estar registrada antes da falha");
    await dismissSessionCheck(page, choice, saved);
    await page.getByRole("button", { name: "Revisar compra de teste" }).press("Enter");
    await expect(dialog.getByRole("heading", { name: "Confira o registro" })).toBeFocused();
  }
  const prior = await readHistory(page, "Consultar compras");
  expect(attempts.length).toBe(1);
  if (loss === "before") {
    expect(prior.length).toBe(0);
    const [confirmed] = await Promise.all([
      page.waitForResponse(url),
      dialog.getByRole("button", { name: "Repetir confirmação" }).press("Enter"),
    ]);
    expect(confirmed.status()).toBe(200);
    saved = (await confirmed.json()) as Receipt;
    expect(attempts.length).toBe(2);
  }
  if (!saved?.id || !saved.operation) throw new Error("Compra sem comprovante");
  if (loss === "after") expect(prior.length === 1 && prior[0]?.id === saved.id).toBe(true);
  const total = choice.cents * choice.quantity;
  expect(saved).toMatchObject({ ...command, name, unit_cents: choice.cents, total_cents: total });
  for (const attempt of attempts) {
    expect(attempt.postDataJSON()).toEqual(command);
    expect((await attempt.headerValue("idempotency-key")) === saved.operation).toBe(true);
    expect(Boolean(await attempt.headerValue("x-csrf-token"))).toBe(true);
  }
  await expect(dialog.getByRole("heading", { name: "Compra de teste registrada" })).toBeFocused();
  await expect(dialog).toContainText(price(total));
  expect((await dialog.innerText()).includes(saved.id)).toBe(true);
  await checkLayout(page);
  await page.unroute(url);

  // Re-send the exact committed operation. The server must return the same receipt.
  const csrf = await attempts[0]?.headerValue("x-csrf-token");
  if (!csrf) throw new Error("Confirmação sem proteção da sessão");
  const replay = await page.request.post(url, {
    headers: {
      Origin: origin(choice),
      "X-CSRF-Token": csrf,
      "Idempotency-Key": saved.operation,
    },
    data: command,
  });
  expect(replay.status()).toBe(200);
  const repeat = (await replay.json()) as Receipt;
  expect(repeat.id === saved.id && repeat.placed_at === saved.placed_at).toBe(true);
  return { receipt: saved, csrf };
}

type RecordOfSale = Awaited<ReturnType<typeof buy>>;

async function reopen(page: Page, choice: Choice, own: RecordOfSale, other: RecordOfSale) {
  const { receipt } = own;
  const hidden = [
    own.csrf,
    receipt.id,
    receipt.operation,
    other.receipt.id,
    other.receipt.operation,
  ];
  await checkPublic(await page.reload(), choice, hidden);
  const records = await readHistory(page, history);
  expect(records.length === 1 && records[0]?.id === receipt.id).toBe(true);
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading", { name: history })).toBeFocused();
  await expect(dialog).toContainText(price(receipt.total_cents));
  const text = await dialog.innerText();
  expect(text.includes(receipt.id) && !text.includes(other.receipt.id)).toBe(true);
  expect(
    await page.evaluate(
      (values) => {
        const state = location.href + JSON.stringify(localStorage) + JSON.stringify(sessionStorage);
        return values.every((value) => !state.includes(value));
      },
      [email, ...hidden],
    ),
  ).toBe(true);
}

async function dismissSessionCheck(page: Page, choice: Choice, receipt: Receipt) {
  await page.getByRole("button", { name: "Fechar", exact: true }).click();
  const session = origin(choice) + "/api/session";
  const release = Promise.withResolvers<void>();
  const finished = Promise.withResolvers<void>();
  await page.route(
    session,
    async (route) => {
      try {
        const response = await route.fetch();
        await release.promise;
        await route.fulfill({ response });
      } finally {
        finished.resolve();
      }
    },
    { times: 1 },
  );
  const trigger = page.getByRole("button", { name: history, exact: true });
  try {
    await Promise.all([page.waitForRequest(session), trigger.press("Enter")]);
    await expect(page.getByRole("dialog", { name: /Consultando a sessão/ })).toBeVisible();
    await expect(page.getByRole("dialog")).not.toContainText(name);
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
  } finally {
    release.resolve();
  }
  await finished.promise;
  await expect(trigger).toBeFocused();
  expect((await page.locator("body").innerText()).includes(receipt.id)).toBe(false);
}

async function unpublished(page: Page, receipt: Receipt) {
  // Enter via the panel so the router requests the offer without reusing SSR data.
  const display = origin(mare) + "/api/display-offer";
  await page.route(display, (route) =>
    route.fulfill({ json: { purchases_enabled: true, offer: null } satisfies DisplayOffer }),
  );
  await page.goto(origin(mare) + "/painel");
  await expect(page.getByRole("heading", { name: "Somente leitura" })).toBeVisible();
  await Promise.all([
    page.waitForResponse(display),
    page.getByRole("link", { name: "Vitrine", exact: true }).click(),
  ]);
  await expect(page.getByRole("button", { name: history })).toBeVisible();
  await expect(page.getByRole("button", { name: "Revisar compra de teste" })).toHaveCount(0);
  await expect(page.getByRole("radio")).toHaveCount(0);
  await expect(page.getByText(price(mare.cents))).toHaveCount(0);
  const records = await readHistory(page, history);
  expect(records.length === 1 && records[0]?.id === receipt.id).toBe(true);
  const dialog = page.getByRole("dialog", { name: history });
  await expect(dialog).toContainText(price(receipt.total_cents));
  expect((await dialog.innerText()).includes(receipt.id)).toBe(true);
}

async function loseLogout(page: Page, tab: Page, receipt: Receipt) {
  const session = origin(mare) + "/api/session";
  await page.route(session, async (route) => {
    if (route.request().method() !== "DELETE") return route.continue();
    const response = await route.fetch();
    expect(response.status()).toBe(204);
    await route.abort();
  });
  await page.getByRole("button", { name: "Sair", exact: true }).press("Enter");
  await expect(page.getByText(/Não recebemos a confirmação da saída/)).toBeVisible();
  await expect(tab.getByText("A sessão mudou em outra aba.", { exact: true })).toBeVisible();
  for (const current of [page, tab]) {
    await expect(current.getByRole("dialog")).toHaveCount(0);
    expect((await current.locator("body").innerHTML()).includes(receipt.id)).toBe(false);
  }
  expect((await tab.request.get(session)).status()).toBe(401);
}

test.use({ reducedMotion: "reduce", viewport: { width: 320, height: 850 } });

test("a compra de teste sobrevive à perda da resposta e permanece na loja certa", async ({
  page,
  context,
}) => {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a senha descartável do teste");
  const neighbor = await context.newPage();
  const first = await buy(page, aurora, password, "after");
  const second = await buy(neighbor, mare, password, "before");
  expect(first.receipt.id !== second.receipt.id).toBe(true);
  await reopen(page, aurora, first, second);
  await reopen(neighbor, mare, second, first);
  await checkLayout(neighbor);

  const panel = await context.newPage();
  await panel.goto(origin(aurora) + "/painel");
  await panel.getByRole("button", { name: "Sair", exact: true }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByText("A sessão mudou em outra aba.", { exact: true })).toBeVisible();
  expect((await page.locator("body").innerText()).includes(first.receipt.id)).toBe(false);
  expect((await neighbor.getByRole("dialog").innerText()).includes(second.receipt.id)).toBe(true);

  await unpublished(panel, second.receipt);
  await loseLogout(neighbor, panel, second.receipt);
});
