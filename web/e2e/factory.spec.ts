import { expect, test, type APIRequestContext, type Page, type Response } from "@playwright/test";
import type { CampaignView, FactoryBoard, FactoryCommand } from "../src/api/generated/models";
import { checkLayout } from "./team-support";

const origin = "http://aurora.localhost:5173";
const campaigns = origin + "/api/campaigns";
const day = 86400000;

async function openBench(page: Page, address: string, base: string) {
  const routes = new Map([
    [origin + "/api/session", "sessão"],
    [campaigns, "times"],
    [campaigns + base, "campanha"],
    [campaigns + base + "/artwork", "arte"],
    [campaigns + base + "/factory", "bancada"],
  ]);
  const statuses: string[] = [];
  const record = (response: Response) => {
    const route = routes.get(response.url());
    if (route && response.request().method() === "GET")
      statuses.push(route + " " + response.status());
  };
  page.on("response", record);
  const panel = page.getByRole("region", { name: "Bancada de produção" });
  const start = panel.getByLabel("Início em São Paulo", { exact: true });
  try {
    await page.goto(address);
    await expect(start).toBeVisible();
    return start;
  } catch {
    // Only public labels are safe for CI. Never log response bodies, URLs or the page text.
    const messages = [
      "Não foi possível consultar os times desta conta.",
      "Não foi possível consultar esta campanha. Confira seu acesso na loja.",
      "Não há campanhas disponíveis para esta conta.",
      "Escolha uma campanha para conferir o elenco.",
      "Fila indisponível. Não corte.",
    ];
    const visible: string[] = [];
    for (const message of messages)
      if (await page.getByText(message, { exact: true }).first().isVisible()) visible.push(message);
    throw new Error(
      [
        "Preparação da bancada incompleta.",
        "Consultas " + (statuses.join(", ") || "ausentes"),
        "Painéis " + (await panel.count()),
        "Campos de início " + (await start.count()),
        ...visible,
      ].join(" · "),
    );
  } finally {
    page.off("response", record);
  }
}

async function login(request: APIRequestContext, email: string) {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a conta de ensaio");
  const session = await request.post(origin + "/api/session", {
    headers: { Origin: origin },
    data: { email, password },
  });
  expect(session.status()).toBe(200);
  const { csrf } = (await session.json()) as { csrf: string };
  const headers = { Origin: origin, "X-CSRF-Token": csrf };
  return {
    read: (path: string) => request.get(campaigns + path, { headers }),
    async post(path: string, data: object, tag?: string) {
      const result = await request.post(campaigns + path, {
        data,
        headers: {
          ...headers,
          "Idempotency-Key": crypto.randomUUID(),
          ...(tag && { "If-Match": tag }),
        },
      });
      expect(result.status()).toBe(200);
      return (await result.json()) as CampaignView;
    },
  };
}

async function prepare(page: Page, request: APIRequestContext, hour: number) {
  const editor = await login(page.request, "lia@example.test");
  const captain = await login(request, "ana@example.test");
  const team = await editor.post("", {
    team: "Linha de Fundo " + hour,
    captain_email: "ana@example.test",
    closes_at: new Date(Date.now() + day).toISOString(),
    model: "Orla 2027",
    profile: "shirts",
    exclusive: true,
    minimum: 1,
    prices: { blue: 10000, white: 11000 },
    art: { blue: "Faixa", white: "Clara" },
  });
  const base = "/" + team.id;
  const actions = base + "/actions";
  const accepted = await captain.post(actions, { action: "accept", revision: team.revision });
  const registration_id = accepted.registration_id;
  const saved = await captain.post(base + "/uniform", {
    registration_id,
    revision: accepted.member_revision,
    choice: { name: "ANA", number: 10, role: "player", sizes: { blue: "G", white: "M" } },
  });
  await captain.post(actions, {
    registration_id,
    action: "order",
    revision: saved.member_revision,
  });
  for (const event of ["issue", "capture"])
    await captain.post(actions, { registration_id, action: "event", event });
  const closed = await editor.post(actions, { action: "close" });
  expect(closed.phase).toBe("review");
  const proof = await captain.read(base + "/artwork");
  expect(proof.status()).toBe(200);
  const tag = proof.headers().etag;
  if (!tag) throw new Error("A prova precisa de revisão");
  const board = (await proof.json()) as {
    grid_revision: number;
    proofs: { id: string; group: string; revision: number }[];
    counts: Record<string, number>;
  };
  await captain.post(
    base + "/artwork",
    {
      action: "approve",
      grid_revision: board.grid_revision,
      proofs: board.proofs.map(({ id, group, revision }) => ({
        id,
        group,
        revision,
        quantity: board.counts[group],
      })),
    },
    tag,
  );
  const address = origin + "/time?campanha=" + team.id;
  const endpoint = campaigns + base + "/factory";
  const start = await openBench(page, address, base);
  await start.fill(new Date(Date.now() + 14 * day).toISOString().slice(0, 10) + "T" + hour + ":00");
  await page.getByLabel("Horas de bancada", { exact: true }).fill("1");
  await press(page, "Liberar ordem");
  await submit(page, endpoint, "Confirmar liberação", 201);
  await expect(queue(page)).toHaveCount(2);
  const read = async () => {
    const result = await editor.read(base + "/factory");
    expect(result.status()).toBe(200);
    return (await result.json()) as FactoryBoard;
  };
  return { address, endpoint, read, editor, actions, closed };
}

const queue = (page: Page) => page.locator(".factory-queue [data-piece]");
const notice = (page: Page) => page.locator(".factory-notice");

async function press(page: Page, name: string) {
  const button = page.getByRole("button", { name, exact: true });
  await expect(button).toBeEnabled();
  await button.press("Enter");
}

async function submit(page: Page, endpoint: string, name: string, status = 200) {
  const [result] = await Promise.all([
    page.waitForResponse((r) => r.url() === endpoint && r.request().method() === "POST"),
    press(page, name),
  ]);
  expect(result.status()).toBe(status);
  return result.request().postDataJSON() as FactoryCommand;
}

for (const reducedMotion of ["reduce", "no-preference"] as const) {
  test(
    "F5 · as duas últimas peças saem pelo teclado · " + reducedMotion,
    async ({ page, request }) => {
      await page.emulateMedia({ reducedMotion });
      await page.setViewportSize({ width: 360, height: 850 });
      const { endpoint, read } = await prepare(page, request, reducedMotion === "reduce" ? 10 : 11);
      const initial = await read();
      const [first, last] = initial.pieces;
      if (!first || !last || !initial.order_id) throw new Error("A ordem requer duas peças");
      await expect(queue(page).first()).toHaveAttribute("data-piece", first.id);
      await page.emulateMedia({ media: "print" });
      const paper = page.locator(".factory-print");
      await expect(paper).toBeVisible();
      for (const id of [first.id, last.id, initial.order_id, first.proof_id])
        await expect(paper).toContainText(id);
      await expect(paper).toContainText(/não autoriza o corte/i);
      await expect(page.locator(".team-payments")).toBeHidden();
      await page.emulateMedia({ media: "screen", reducedMotion });
      await checkLayout(page);
      const next = queue(page)
        .last()
        .getByRole("button", { name: /Iniciar corte/ });
      await queue(page)
        .first()
        .getByRole("button", { name: /Iniciar corte/ })
        .press("Enter");
      await expect(page.getByRole("dialog")).toContainText(first.id);
      const issued = await submit(page, endpoint, "Confirmar início");
      expect(issued.pieces).toEqual([first.id]);
      await expect(queue(page)).toHaveCount(1);
      await expect(next).toBeFocused();
      await expect(notice(page)).toContainText("Início confirmado");
      await next.press("Enter");
      const final = await submit(page, endpoint, "Confirmar início");
      expect(final.pieces).toEqual([last.id]);
      await expect(queue(page)).toHaveCount(0);
      await expect(page.getByRole("heading", { name: "Fila de corte" })).toBeFocused();
      await expect(page.getByRole("button", { name: "Pendentes", exact: true })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
      await expect(notice(page)).toHaveCount(1);
      await expect(notice(page)).toContainText("Início confirmado");
      const after = await read();
      expect(after.pieces.map((piece) => piece.state)).toEqual(["started", "started"]);
      expect(after.events.filter((event) => event.action === "start")).toHaveLength(2);
    },
  );
}

test("D3 e F5 · a outra estação inicia a peça do diálogo e a próxima fica pendente", async ({
  page,
  request,
  context,
}) => {
  const { address, endpoint, read } = await prepare(page, request, 12);
  const second = await context.newPage();
  await second.goto(address);
  await expect(queue(second)).toHaveCount(2);
  const [first, next] = (await read()).pieces;
  if (!first || !next) throw new Error("A fila precisa de duas peças");
  for (const station of [page, second]) {
    await queue(station)
      .first()
      .getByRole("button", { name: /Iniciar corte/ })
      .press("Enter");
    await expect(station.getByRole("dialog")).toContainText(first.id);
  }
  await submit(second, endpoint, "Confirmar início");
  await expect(notice(second)).toContainText("Início confirmado");
  const refused = await submit(page, endpoint, "Confirmar início", 409);
  expect(refused.pieces).toEqual([first.id]);
  await expect(notice(page)).toContainText(/fila mudou/i);
  await expect(queue(page)).toHaveCount(1);
  await expect(queue(page)).toHaveAttribute("data-piece", next.id);
  await expect(queue(page).getByRole("button", { name: /Iniciar corte/ })).toBeFocused();
  const state = await read();
  expect(state.pieces.find((piece) => piece.id === next.id)?.state).toBe("pending");
  expect(state.events.filter((event) => event.action === "start")).toHaveLength(1);
});

test("D3 · recuperar a resposta perdida preserva a chave e não autoriza outro corte", async ({
  page,
  request,
}) => {
  const { endpoint, read } = await prepare(page, request, 13);
  const first = (await read()).pieces[0];
  if (!first) throw new Error("Falta uma peça para o ensaio");
  await queue(page)
    .first()
    .getByRole("button", { name: /Iniciar corte/ })
    .press("Enter");
  let key: string | null = null;
  await page.route(
    endpoint,
    async (route) => {
      key = await route.request().headerValue("idempotency-key");
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      await route.abort();
    },
    { times: 1 },
  );
  await press(page, "Confirmar início");
  await expect(notice(page)).toContainText("A confirmação não chegou. Não corte.");
  await expect(queue(page)).toHaveCount(1);
  const [repeat] = await Promise.all([
    page.waitForResponse(
      (response) => response.url() === endpoint && response.request().method() === "POST",
    ),
    press(page, "Recuperar registro de início"),
  ]);
  expect(Boolean(key && key === (await repeat.request().headerValue("idempotency-key")))).toBe(
    true,
  );
  expect(await repeat.json()).toMatchObject({ replay: true, pieces: [first.id] });
  await expect(notice(page)).toContainText("A repetição não autoriza um novo corte.");
  await expect(notice(page)).toContainText(first.id);
  const current = await read();
  expect(current.events.filter((event) => event.action === "start")).toHaveLength(1);
  expect(current.pieces.filter((item) => item.state === "pending")).toHaveLength(1);
});

test("B7 · suspensão, retirada da cópia e nova revisão após conferir a peça sem corte", async ({
  page,
  request,
}) => {
  const { endpoint, read } = await prepare(page, request, 14);
  const original = await read();
  const first = original.pieces[0];
  if (!first) throw new Error("Falta uma peça para o ensaio");
  await queue(page)
    .first()
    .getByRole("button", { name: /Iniciar corte/ })
    .press("Enter");
  await submit(page, endpoint, "Confirmar início");
  await expect(notice(page)).toContainText("Início confirmado");
  await press(page, "Suspender ordem");
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Motivo da decisão").fill("Bancada parada para inspeção");
  await submit(page, endpoint, "Confirmar suspensão");
  await expect(notice(page)).toContainText("Ordem suspensa");
  await expect(page.getByRole("button", { name: "Retomar ordem" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Imprimir ordem" })).toHaveCount(0);
  await page.emulateMedia({ media: "print" });
  await expect(page.locator(".factory-print")).toHaveText(/Pare a bancada/);
  await page.emulateMedia({ media: "screen" });
  await queue(page)
    .getByRole("button", { name: /Registrar sem corte/ })
    .press("Enter");
  await expect(dialog).toContainText(first.id);
  await dialog.getByLabel("Motivo da decisão").fill("Material conferido e íntegro");
  await dialog.getByRole("checkbox").check();
  const uncut = await submit(page, endpoint, "Confirmar peça sem corte");
  expect(uncut).toMatchObject({ confirmed: true, pieces: [first.id] });
  await press(page, "Retomar ordem");
  await dialog.getByRole("checkbox").check();
  const resumed = await submit(page, endpoint, "Confirmar retomada");
  expect(resumed).toMatchObject({ confirmed: true, order_id: original.order_id });
  await expect(notice(page)).toContainText("Ordem retomada");
  const current = await read();
  expect(current.order_id).toBe(original.order_id);
  expect(current.revision).toBe(original.revision + 1);
  expect(current.pieces.find((piece) => piece.id === first.id)).toMatchObject({
    state: "pending",
    origin: original.revision,
  });
});

test("B7 · após cancelar uma camisa cortada, registrar a perda sem fabricar substituta", async ({
  page,
  request,
}) => {
  const { endpoint, read, editor, actions, closed } = await prepare(page, request, 15);
  const original = await read();
  const first = original.pieces[0];
  const sale = closed.receipts[0];
  const line = sale?.lines.find((item) => item.id === first?.line);
  if (!first || !sale || !line) throw new Error("A peça precisa de uma venda");
  await queue(page)
    .first()
    .getByRole("button", { name: /Iniciar corte/ })
    .press("Enter");
  await submit(page, endpoint, "Confirmar início");
  await expect(notice(page)).toContainText("Início confirmado");
  await press(page, "Em corte");
  await queue(page)
    .getByRole("button", { name: /Concluir peça/ })
    .press("Enter");
  await submit(page, endpoint, "Confirmar conclusão");
  await expect(notice(page)).toContainText("Peça concluída");
  const registration_id = sale.member_id;
  const adjusted = await editor.post(actions, {
    action: "adjust",
    registration_id,
    line_id: line.id,
    amount_cents: line.unit_cents,
  });
  const adjustment_id = adjusted.receipts[0]?.payment.adjustments[0]?.id;
  if (!adjustment_id) throw new Error("Falta o ajuste");
  await editor.post(actions, { action: "event", event: "refund", registration_id, adjustment_id });
  await press(page, "Consultar fila");
  await expect(notice(page)).toContainText("Fila consultada");
  await expect(page.locator(".factory-stop")).toBeVisible();
  await press(page, "Em conferência");
  const row = queue(page);
  await expect(row).toHaveAttribute("data-piece", first.id);
  await expect(row.getByRole("button", { name: /Reaproveitar|sem corte|Refazer/ })).toHaveCount(0);
  const loss = row.getByRole("button", { name: /Registrar perda de material/ });
  await expect(loss).toBeEnabled();
  await loss.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("sem reposição");
  await dialog.getByLabel("Motivo da decisão").fill("Cancelamento após corte e inspeção");
  await dialog.getByLabel("Custo em reais").fill("18,75");
  await dialog.getByRole("checkbox").check();
  const waste = await submit(page, endpoint, "Confirmar perda");
  expect(waste).toMatchObject({
    action: "remake",
    confirmed: true,
    pieces: [first.id],
    cents: 1875,
  });
  await expect(notice(page)).toContainText("Perda registrada");
  await page.getByText(/Histórico de bancada/).press("Enter");
  await expect(page.locator(".factory-trail")).toContainText(
    "Redução da margem por custos adicionais · R$ 18,75",
  );
  const current = await read();
  expect(current.order_id).toBe(original.order_id);
  expect(current.pieces).toHaveLength(original.pieces.length);
  expect(current.pieces.find((piece) => piece.id === first.id)).toMatchObject({
    required: false,
    state: "retired",
    origin: original.revision,
  });
  expect(current.events.at(-1)).toMatchObject({ pieces: [first.id], cents: 1875 });
  expect(current.capacity.materials).toEqual(original.capacity.materials);
  await expect(page.getByRole("button", { name: "Cancelar conjunto" })).toHaveCount(0);
});
