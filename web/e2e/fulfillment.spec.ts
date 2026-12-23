import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { CartState, ShopPage, OrderReceipt, DispatchBoard } from "../src/api/generated/models";
import { checkLayout } from "./team-support";

const store = "http://aurora.localhost:5173";
async function account(api: APIRequestContext, email: string) {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a conta de teste");
  const session = await api.post(store + "/api/session", {
    headers: { Origin: store },
    data: { email, password },
  });
  expect(session.status()).toBe(200);
  const { csrf } = (await session.json()) as { csrf: string };
  const headers = { Origin: store, "X-CSRF-Token": csrf };
  return async <T>(path: string, body?: object): Promise<T> => {
    const result = body
      ? await api.post(store + "/api/" + path, {
          headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
          data: body,
        })
      : await api.get(store + "/api/" + path, { headers });
    expect(result.status()).toBe(200);
    return result.json() as Promise<T>;
  };
}
async function press(page: Page, label: string) {
  const button = page.getByRole("button", { name: label, exact: true });
  await expect(button).toBeEnabled();
  await button.press("Enter");
}
async function submit(page: Page, button: string, notice: string) {
  await press(page, button);
  await expect(page.locator(".dispatch-notice")).toContainText(notice);
}
test("D8 · despacho, comprovante externo, pacote incompleto e reposição vinculada", async ({
  page,
  request,
}) => {
  await page.setViewportSize({ width: 320, height: 850 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const buyer = await account(request, "bia@example.test");
  await account(page.request, "lia@example.test");
  let cart = await buyer<CartState>("cart");
  expect(cart.lines).toHaveLength(0);
  const item = (await buyer<ShopPage>("shop?q=ORLA-27")).items.find(
    (product) => product.sku === "ORLA-27",
  );
  if (!item) throw new Error("Produto de teste indisponível");
  cart = await buyer<CartState>("cart", {
    intent: cart.intent,
    revision: cart.revision,
    action: "add",
    line_id: null,
    selection: {
      offer_id: item.offer_id,
      revision: item.revision,
      sku: "ORLA-27-AZ",
      size: "G",
      quantity: 2,
      print: "BIA 7",
    },
    delivery: null,
    coupon: null,
  });
  cart = await buyer<CartState>("cart", {
    intent: cart.intent,
    revision: cart.revision,
    action: "terms",
    line_id: null,
    selection: null,
    delivery: "shipping",
    coupon: null,
  });
  const sale = await buyer<OrderReceipt>("orders", {
    intent: cart.intent,
    revision: cart.revision,
    total_cents: cart.total_cents,
    destination: "centro",
  });
  for (const action of ["issue", "capture"])
    await buyer("orders/" + sale.id + "/events", { action, adjustment_id: null });
  const path = "fulfillment/order/" + sale.id;
  const address = store + "/expedicao?kind=order&id=" + sale.id;
  await page.goto(address);
  const rows = page.locator(".dispatch [data-unit]");
  await expect(rows).toHaveCount(2);
  await checkLayout(page);
  for (const row of await rows.all()) await row.getByRole("checkbox").press("Space");
  await press(page, "Conferir peças");
  await submit(page, "Confirmar conferência", "Conferência registrada");
  for (const row of await rows.all()) await row.getByRole("checkbox").press("Space");
  await press(page, "Registrar despacho");
  const proof = "D8-" + crypto.randomUUID().slice(0, 8).toUpperCase();
  await page.getByLabel("Protocolo do comprovante").fill(proof);
  await submit(page, "Confirmar despacho", "Despacho registrado");
  const sent = await buyer<DispatchBoard>(path);
  const [first, second] = sent.pieces;
  if (!first || !second || !first.shipment) throw new Error("Remessa ausente");
  expect(first.id).not.toBe(second.id);
  expect(first.line).toBe(second.line);
  expect(first.shipment).toBe(second.shipment);
  await page.evaluate(() => {
    window.print = () => {
      const paper = document.querySelector(".dispatch-paper");
      document.body.dataset.inspected = paper?.textContent ?? "";
    };
  });
  await press(page, "Imprimir comprovante " + proof);
  const copy = await page.locator("body").getAttribute("data-inspected");
  for (const id of [first.id, second.id, first.shipment, proof, sale.id])
    expect(copy).toContain(id);
  expect(copy).toContain("Não autoriza outro envio");
  await buyer(path, {
    action: "missing",
    revision: sent.revision,
    pieces: [first.id],
    reason: "Primeiro pacote vazio",
  });
  await buyer(path, {
    action: "missing",
    revision: sent.revision + 1,
    pieces: [second.id],
    reason: "Pacote incompleto",
  });
  await submit(page, "Atualizar rastreio", "Histórico atualizado");
  await expect(page.locator(".dispatch-focus")).toContainText("0 de 2 peças recebidas");
  await rows.first().getByRole("checkbox").press("Space");
  await press(page, "Registrar recebimento");
  await expect(page.getByRole("dialog")).toContainText(first.shipment);
  await submit(page, "Confirmar recebimento", "Recebimento registrado");
  const late = await buyer<DispatchBoard>(path);
  expect(late.events.at(-1)).toMatchObject({
    action: "receive",
    pieces: [first.id],
    shipment: first.shipment,
  });
  await expect(page.locator(".dispatch-focus")).toContainText("1 de 2 peças recebidas");
  await rows.last().getByRole("checkbox").press("Space");
  await press(page, "Abrir reposição");
  await page.getByLabel("Motivo").fill("Extravio confirmado");
  await page.getByLabel("Custo em reais").fill("12,35");
  await submit(page, "Confirmar reposição", "Reposição vinculada");
  await expect(rows).toHaveCount(3);
  const current = await buyer<DispatchBoard>(path);
  expect(current.pieces.at(-1)).toMatchObject({ source: second.id, state: "ready" });
  expect(current.events.at(-1)?.cents).toBeNull();
  await expect(page.locator(".dispatch-focus")).toContainText("1 de 2 peças recebidas");
});
