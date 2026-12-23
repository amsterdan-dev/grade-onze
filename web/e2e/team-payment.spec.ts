import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { CampaignAction, CampaignView } from "../src/api/generated/models";
import { checkLayout } from "./team-support";

const origin = "http://aurora.localhost:5173";
const campaigns = origin + "/api/campaigns";

test.use({ reducedMotion: "reduce", viewport: { width: 360, height: 850 } });

async function account(client: APIRequestContext, who: "ana" | "bia" | "lia") {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("A conta de teste precisa de uma senha local");
  const response = await client.post(origin + "/api/session", {
    headers: { Origin: origin },
    data: { email: who + "@example.test", password },
  });
  expect(response.status()).toBe(200);
  const { csrf } = (await response.json()) as { csrf: string };
  return async (path: string, data?: object) => {
    const headers = { Origin: origin, "X-CSRF-Token": csrf };
    const result = data
      ? await client.post(campaigns + path, {
          headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
          data,
        })
      : await client.get(campaigns + path, { headers });
    expect(result.status()).toBe(200);
    return (await result.json()) as CampaignView;
  };
}

async function prepare(page: Page, request: APIRequestContext) {
  const editor = await account(request, "lia");
  const proposal = await editor("", {
    team: "União da Enseada",
    captain_email: "ana@example.test",
    closes_at: new Date(Date.now() + 86400000).toISOString(),
    model: "Orla 2027",
    profile: "shirts",
    exclusive: true,
    minimum: 1,
    prices: { blue: 10000, white: 11000 },
    art: { blue: "Listrada", white: "Clara" },
  });
  const captain = await account(request, "ana");
  const id = proposal.id;
  const path = "/" + id + "/actions";
  await captain(path, { action: "accept", revision: proposal.revision });
  await captain(path, { action: "invite", email: "bia@example.test" });
  const buyer = await account(page.request, "bia");
  const joined = await buyer(path, { action: "join" });
  await buyer("/" + id + "/uniform", {
    registration_id: joined.registration_id,
    revision: joined.member_revision,
    choice: { name: "BIA", number: 10, role: "player", sizes: { blue: "G", white: "M" } },
  });
  return { id, captain, member: joined.registration_id, actions: campaigns + path };
}

function button(page: Page, name: string) {
  return page.getByRole("button", { name, exact: true });
}

async function enter(page: Page, name: string) {
  const control = button(page, name);
  await expect(control).toBeEnabled();
  await control.press("Enter");
}

async function post(page: Page, actions: string, name: string) {
  const [result] = await Promise.all([
    page.waitForResponse((r) => r.url() === actions && r.request().method() === "POST"),
    enter(page, name),
  ]);
  expect(result.status()).toBe(200);
  for (const header of ["x-csrf-token", "idempotency-key"])
    expect(Boolean(await result.request().headerValue(header))).toBe(true);
  return (await result.json()) as CampaignView;
}

function receipt(view: CampaignView) {
  expect(view.receipts).toHaveLength(1);
  const sale = view.receipts[0];
  if (!sale) throw new Error("Falta o recibo da inscrição");
  return sale;
}

test("Time · pagamento sem resposta, cancelamento só da branca e estorno pela editora", async ({
  page,
  request,
}) => {
  const { id, captain, member, actions } = await prepare(page, request);
  const address = origin + "/time?campanha=" + id;
  await page.goto(address);
  await enter(page, "Revisar pedido do time");
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("BIA");
  await expect(dialog).toContainText("210,00");
  await enter(page, "Voltar sem alterar");
  await expect(button(page, "Revisar pedido do time")).toBeFocused();
  await enter(page, "Revisar pedido do time");
  // Reopen before the browser dispatches the previous dialog's queued close event.
  await button(page, "Voltar sem alterar").evaluate((back) => {
    if (!(back instanceof HTMLButtonElement)) throw new Error("Falta o botão de retorno");
    back.click();
    const trigger = document.activeElement;
    if (
      !(trigger instanceof HTMLButtonElement) ||
      trigger.textContent !== "Revisar pedido do time"
    ) {
      throw new Error("Foco não voltou ao pedido");
    }
    trigger.click();
  });
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText("BIA");
  await expect(dialog).toContainText("210,00");
  const order = receipt(await post(page, actions, "Confirmar pedido do time"));
  expect(order.member_id).toBe(member);
  expect(order.payment).toMatchObject({ status: "queued", total_cents: 21000 });
  const issued = receipt(await post(page, actions, "Emitir cobrança de teste"));
  expect(issued.payment.status).toBe("pending");

  // The server accepts the payment. Only the response to the buyer is lost.
  let captures = 0;
  page.on("request", (attempt) => {
    if (attempt.url() === actions && attempt.method() === "POST") {
      const command = attempt.postDataJSON() as CampaignAction;
      if (command.event === "capture") captures++;
    }
  });
  await page.route(
    actions,
    async (route) => {
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      const saved = (await response.json()) as CampaignView;
      expect(receipt(saved).payment).toMatchObject({ status: "paid", captured_cents: 21000 });
      await route.abort();
    },
    { times: 1 },
  );
  await enter(page, "Simular pagamento");
  await enter(page, "Confirmar pagamento simulado");
  await expect(page.getByText(/Confira o resultado antes de tentar outra vez/)).toBeVisible();
  await enter(page, "Atualizar campanha");
  const ticket = page.getByRole("article", { name: "Pedido " + order.payment.order_id });
  await expect(ticket).toContainText("Pagamento confirmado");
  await expect(button(page, "Simular pagamento")).toHaveCount(0);
  await expect(button(page, "Cancelar camisa branca")).toHaveCount(0);
  expect(captures).toBe(1);
  const aggregate = await captain("/" + id);
  expect(aggregate.counts).toEqual({ blue: 1, white: 1 });
  expect(aggregate.receipts).toHaveLength(0);

  await page.goto("about:blank");
  await page.context().clearCookies();
  await account(page.request, "lia");
  await page.goto(address);
  await expect(ticket).toContainText("Pagamento confirmado");
  await enter(page, "Cancelar camisa branca");
  await expect(dialog).toContainText("110,00");
  const changed = await post(page, actions, "Confirmar cancelamento");
  expect(changed.counts).toEqual({ blue: 1, white: 0 });
  expect(changed.missing.white).toBe(1);
  const sale = receipt(changed);
  expect(sale.lines.find((line) => line.group === "white")?.cancelled).toBe(true);
  expect(sale.lines.find((line) => line.group === "blue")?.cancelled).toBe(false);
  expect(sale.payment.pending_cents).toBe(11000);
  await expect(ticket).toContainText("Estorno pendente");
  await expect(button(page, "Cancelar camisa branca")).toHaveCount(0);
  await enter(page, "Simular estorno");
  const resolved = await post(page, actions, "Confirmar estorno simulado");
  expect(receipt(resolved).payment).toMatchObject({ pending_cents: 0, refunded_cents: 11000 });
  expect(resolved.counts).toEqual(changed.counts);
  expect(resolved.grid_revision).toBe(changed.grid_revision);
  await expect(ticket).toContainText("Estorno confirmado");
  await checkLayout(page);
});
