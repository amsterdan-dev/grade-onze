import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { ArtBoard, ArtCommand, ArtProof, CampaignView } from "../src/api/generated/models";
import { checkLayout } from "./team-support";

const origin = "http://aurora.localhost:5173";
const campaigns = origin + "/api/campaigns";
test.use({ reducedMotion: "reduce", viewport: { width: 320, height: 880 } });

async function account(request: APIRequestContext, who: "ana" | "lia" | "bia") {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Senha de teste ausente");
  const response = await request.post(origin + "/api/session", {
    headers: { Origin: origin },
    data: { email: who + "@example.test", password },
  });
  expect(response.status()).toBe(200);
  const { csrf } = (await response.json()) as { csrf: string };
  const headers = { "X-CSRF-Token": csrf, Origin: origin };
  return {
    csrf,
    send: async (path: string, data: object) => {
      const result = await request.post(campaigns + path, {
        headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
        data,
      });
      expect(result.status()).toBe(200);
      return (await result.json()) as CampaignView;
    },
    publish: async (path: string, sponsor: string, group = "blue") => {
      const result = await request.get(campaigns + path, { headers });
      expect(result.status()).toBe(200);
      const board = (await result.json()) as ArtBoard;
      const proof = board.proofs.find((item) => item.group === group);
      const tag = result.headers()["etag"];
      if (!proof || !tag) throw new Error("Prova sem identificação");
      const updated = await request.post(campaigns + path, {
        headers: { ...headers, "Idempotency-Key": crypto.randomUUID(), "If-Match": tag },
        data: {
          action: "publish",
          sponsor,
          grid_revision: board.grid_revision,
          proofs: [
            { id: proof.id, group, revision: proof.revision, quantity: board.counts[group] },
          ],
        },
      });
      expect(updated.status()).toBe(200);
    },
  };
}

async function campaign(
  ana: APIRequestContext,
  lia: APIRequestContext,
  policy: "group" | "joint",
  bia?: APIRequestContext,
) {
  const editor = await account(lia, "lia");
  const captain = await account(ana, "ana");
  const { id, revision } = await editor.send("", {
    team: "Estrela " + crypto.randomUUID().slice(0, 8),
    captain_email: "ana@example.test",
    closes_at: new Date(Date.now() + 86400000).toISOString(),
    model: "Orla 2027",
    profile: "shirts",
    exclusive: true,
    minimum: 1,
    prices: { blue: 10000, white: 11000 },
    art: { blue: "Mar aberto", white: "Espuma" },
    art_policy: policy,
  });
  const path = "/" + id + "/actions";
  const seat = await captain.send(path, { action: "accept", revision });
  async function pay(person: typeof captain, entry: CampaignView, name: string, number: number) {
    const { registration_id, member_revision } = await person.send("/" + id + "/uniform", {
      registration_id: entry.registration_id,
      revision: entry.member_revision,
      choice: { name, number, role: "player", sizes: { blue: "M", white: "G" } },
    });
    await person.send(path, { action: "order", registration_id, revision: member_revision });
    for (const event of ["issue", "capture"])
      await person.send(path, { action: "event", registration_id, event });
  }
  await pay(captain, seat, "ANA", 10);
  if (bia) {
    await captain.send(path, { action: "invite", email: "bia@example.test" });
    const person = await account(bia, "bia");
    await pay(person, await person.send(path, { action: "join" }), "BIA", 11);
  }
  const closed = await editor.send(path, { action: "close" });
  expect(closed.phase).toBe("review");
  const art = "/" + id + "/artwork";
  return {
    id,
    closed,
    path,
    csrf: captain.csrf,
    editor,
    art,
    url: campaigns + art,
    address: origin + "/time?campanha=" + id,
  };
}

function button(page: Page, name: string) {
  return page.getByRole("button", { name, exact: true });
}
async function enter(page: Page, name: string) {
  const control = button(page, name);
  await expect(control).toBeEnabled();
  await control.press("Enter");
}

test("B5 e T2 · o cliente gerado vincula uma confirmação à prova e à única revisão conferida", async ({
  page,
  request,
}) => {
  const { address, id, csrf, editor, art } = await campaign(page.request, request, "joint");
  await editor.publish(art, "Orla Nova");
  await page.goto(address);
  await expect(blueCheck(page)).toBeEnabled();
  const { results, replayed, partial, original } = await page.evaluate(
    async ({ id, csrf }) => {
      const path = "/src/api/generated/platform.ts";
      const client: typeof import("../src/api/generated/platform") = await import(
        /* @vite-ignore */ path
      );
      const read = () => client.readArtwork(id, { "x-csrf-token": csrf });
      const initial = await read();
      const tag = initial.headers.get("etag");
      if (initial.status !== 200 || !tag) throw new Error("Falta a leitura para conferência");
      const { grid_revision, counts } = initial.data;
      const body: ArtCommand = {
        action: "approve",
        grid_revision,
        proofs: initial.data.proofs.map(({ id, revision, group }) => {
          if (group !== "blue" && group !== "white") throw new Error("Grupo inesperado");
          return { id, revision, group, quantity: counts[group] ?? 0 };
        }),
      };
      const key = crypto.randomUUID();
      let replayed = false;
      const send = async (match: string | undefined, operation: string, command = body) => {
        const headers = { "x-csrf-token": csrf, "idempotency-key": operation, "if-match": match };
        if (!match) Reflect.deleteProperty(headers, "if-match");
        try {
          const result = await client.changeArtwork(
            id,
            command,
            headers as typeof headers & { "if-match": string },
          );
          if (result.status === 200) replayed ||= result.data.replay;
          return result.status;
        } catch (error) {
          if (error instanceof Error && "status" in error) return error.status;
          throw error;
        }
      };
      const partial = await send(tag, crypto.randomUUID(), {
        ...body,
        proofs: body.proofs.slice(0, 1),
      });
      const results = [];
      for (const match of [undefined, "*", tag + ', "other"', "W/" + tag, '"old"']) {
        results.push(await send(match, crypto.randomUUID()));
        const fresh = await read();
        if (
          fresh.status !== 200 ||
          fresh.headers.get("etag") !== tag ||
          fresh.data.proofs.some((p) => p.approved)
        )
          throw new Error("Confirmação indevida");
      }
      results.push(await send(tag, key));
      const next = (await read()).headers.get("etag");
      if (!next || next === tag) throw new Error("Revisão inalterada");
      results.push(
        await send(tag, key),
        await send(next, key),
        await send(tag, crypto.randomUUID()),
      );
      return { results, replayed, partial, original: { tag, key, body } };
    },
    { id, csrf },
  );
  expect(results).toEqual([428, 400, 400, 412, 412, 200, 200, 409, 412]);
  expect(replayed).toBe(true);
  expect(partial).toBe(409);
  // The editor may publish, but cannot retrieve the captain's decision by key.
  const next = await account(page.request, "lia");
  const denied = await page.evaluate(
    async ({ id, original, csrf }) => {
      const path = "/src/api/generated/platform.ts";
      const client: typeof import("../src/api/generated/platform") = await import(
        /* @vite-ignore */ path
      );
      try {
        const result = await client.changeArtwork(id, original.body, {
          "x-csrf-token": csrf,
          "if-match": original.tag,
          "idempotency-key": original.key,
        });
        return result.status;
      } catch (error) {
        if (error instanceof Error && "status" in error) return error.status;
        throw error;
      }
    },
    { id, original, csrf: next.csrf },
  );
  expect(denied).toBe(403);
});

const blueCheck = (page: Page) =>
  page.getByRole("checkbox", { name: "Conferi a camisa azul", exact: true });
const whiteCheck = (page: Page) =>
  page.getByRole("checkbox", { name: "Conferi a camisa branca", exact: true });
const desk = (page: Page) => page.getByRole("region", { name: "Provas de arte", exact: true });
const blueProof = (page: Page) => desk(page).getByRole("region", { name: /mar aberto/i });
const whiteProof = (page: Page) => desk(page).getByRole("region", { name: /espuma/i });

function select(board: ArtBoard): ArtProof {
  const proof = board.proofs.find((p) => p.group === "blue");
  if (!proof) throw new Error("Ausência da azul");
  return proof;
}

test("F1 · a resposta da arte 2 não completa a 3, e a descrição precisa acompanhar a grade", async ({
  page,
  request,
}) => {
  const { editor, art, address, url } = await campaign(page.request, request, "group");
  await editor.publish(art, "Clube Norte");
  let stale = true;
  const slow = Promise.withResolvers<void>();
  const arrived = Promise.withResolvers<void>();
  const missing = Promise.withResolvers<void>();
  const second = "/fixtures/artwork/second.svg";
  const third = "/fixtures/artwork/third.svg";
  await page.route(origin + second, async (route) => {
    await slow.promise;
    await route.fulfill({
      contentType: "image/svg+xml",
      body: '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="240"><text x="10" y="80">2</text></svg>',
    });
    arrived.resolve();
  });
  await page.route(origin + third, async (route) => {
    await missing.promise;
    await route.abort("failed");
  });
  await page.route(url, async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    const board = (await response.json()) as ArtBoard;
    const proof = select(board);
    if (proof.revision === 2) proof.back = second;
    else if (!proof.approved) {
      proof.back = third;
      if (stale) proof.description_revision = 2;
    }
    await route.fulfill({ response, json: board });
  });
  try {
    const requested = page.waitForRequest(origin + second);
    await page.goto(address, { waitUntil: "domcontentloaded" });
    await requested;
    await expect(blueProof(page)).toContainText("Carregando costas da arte 2.");
    await expect(blueCheck(page)).toBeDisabled();
    await editor.publish(art, "Clube Sul");
    const loading = page.waitForRequest(origin + third);
    await enter(page, "Atualizar artes");
    await loading;
    await expect(blueProof(page)).toContainText("Carregando costas da arte 3.");
    await expect(blueProof(page)).toContainText("Clube Sul");
    slow.resolve();
    await arrived.promise;
    await expect(blueCheck(page)).toBeDisabled();
    missing.resolve();
    await expect(blueProof(page)).toContainText("Uma imagem falhou");
    await enter(page, "Ver descrição da camisa azul");
    await expect(blueProof(page)).toContainText("A descrição não corresponde");
    await expect(blueCheck(page)).toBeDisabled();
    await expect(button(page, "Aprovar camisa azul")).toBeDisabled();
    stale = false;
    await enter(page, "Atualizar artes");
    await expect(blueProof(page)).toContainText("Uma imagem falhou");
    await enter(page, "Ver descrição da camisa azul");
    await expect(blueProof(page)).toContainText("Descrição da arte 3");
    await blueCheck(page).press("Space");
    await checkLayout(page);
    await enter(page, "Aprovar camisa azul");
    await expect(blueProof(page)).toContainText("Aprovada");
    await expect(whiteProof(page)).toContainText("Aguardando aceite");
  } finally {
    slow.resolve();
    missing.resolve();
  }
});

test("T7 · duas artes 3 exigem conferências distintas para o aceite conjunto", async ({
  page,
  request,
}) => {
  const { editor, art, address, url } = await campaign(page.request, request, "joint");
  for (const group of ["blue", "white"]) {
    await editor.publish(art, "Farol", group);
    await editor.publish(art, "Lanterna", group);
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto(address);
  for (const proof of [blueProof(page), whiteProof(page)])
    await expect(proof).toContainText("Frente e costas disponíveis.");
  await blueCheck(page).press("Space");
  await expect(button(page, "Aprovar conjunto")).toBeDisabled();
  await enter(page, "Ver descrição da camisa branca");
  await whiteCheck(page).press("Space");
  await checkLayout(page);
  const [requestSent] = await Promise.all([
    page.waitForRequest((r) => r.url() === url && r.method() === "POST"),
    enter(page, "Aprovar conjunto"),
  ]);
  const { proofs } = requestSent.postDataJSON() as ArtCommand;
  expect(proofs).toHaveLength(2);
  expect(new Set(proofs.map((p) => p.id)).size).toBe(2);
  expect(proofs.map((p) => p.group).sort()).toEqual(["blue", "white"]);
  expect(proofs.every((p) => p.revision === 3 && p.quantity === 1)).toBe(true);
  await expect(desk(page)).toContainText("Todas as provas desta grade foram aprovadas.");
});

test("T2 · a recuperação do aceite da 2 não aprova a 3", async ({ page, request }) => {
  const { editor, art, address, url } = await campaign(page.request, request, "group");
  await editor.publish(art, "Costa");
  const identifiers: string[] = [];
  await page.route(url, async (route) => {
    const post = route.request();
    if (post.method() !== "POST") return route.continue();
    const key = await post.headerValue("idempotency-key");
    const tag = await post.headerValue("if-match");
    if (!key || !tag) throw new Error("Falta a chave ou a revisão");
    identifiers.push(key + tag + (post.postData() ?? ""));
    if (identifiers.length === 1) {
      const result = await route.fetch();
      expect(result.status()).toBe(200);
      await editor.publish(art, "Costa Nova");
      return route.abort("failed");
    }
    await route.continue();
  });
  await page.goto(address);
  await expect(blueCheck(page)).toBeEnabled();
  await blueCheck(page).press("Space");
  await enter(page, "Aprovar camisa azul");
  await expect(blueProof(page)).toContainText("Costa Nova");
  await enter(page, "Repetir a mesma operação");
  await expect(desk(page)).toContainText("Resposta recuperada");
  expect(identifiers).toHaveLength(2);
  expect(identifiers[0] === identifiers[1]).toBe(true);
  await expect(blueProof(page)).toContainText("Aguardando aceite");
  await expect(blueCheck(page)).not.toBeChecked();
  await expect(button(page, "Aprovar camisa azul")).toBeDisabled();
  await blueCheck(page).press("Space");
  await enter(page, "Aprovar camisa azul");
  await expect(blueProof(page)).toContainText("Aprovada");
  expect(identifiers).toHaveLength(3);
  expect(identifiers[0] === identifiers[2]).toBe(false);
});

test("B5 · a editora preserva o rascunho após conflito e publica contra a nova leitura", async ({
  page,
  request,
}) => {
  const { editor, art, address } = await campaign(request, page.request, "group");
  await page.goto(address);
  const sponsor = page.getByRole("textbox", { name: "Patrocinador da camisa azul", exact: true });
  await sponsor.fill("Baía Norte");
  await editor.publish(art, "Baía Sul");
  await enter(page, "Publicar arte da camisa azul");
  await expect(desk(page)).toContainText("A prova ou a grade mudou.");
  await expect(sponsor).toHaveValue("Baía Norte");
  await expect(blueProof(page)).toContainText("Baía Sul");
  await checkLayout(page);
  await enter(page, "Publicar arte da camisa azul");
  await expect(blueProof(page)).toContainText("Baía Norte");
  await expect(blueProof(page)).toContainText("Arte 3");
  await expect(whiteProof(page)).toContainText("Arte 1");
});

test("F1 · um cancelamento durante a conferência invalida o aceite das duas cores", async ({
  page,
  request,
  browser,
}) => {
  const extra = await browser.newContext();
  const { editor, address, url, closed, path } = await campaign(
    page.request,
    request,
    "joint",
    extra.request,
  ).finally(() => extra.close());
  await page.goto(address);
  await expect(blueProof(page)).toContainText("2 unidades");
  await expect(blueCheck(page)).toBeEnabled();
  await blueCheck(page).press("Space");
  await expect(whiteCheck(page)).toBeEnabled();
  await whiteCheck(page).press("Space");
  await expect(button(page, "Aprovar conjunto")).toBeEnabled();
  const sale = closed.receipts[0];
  const line = sale?.lines.find((item) => item.group === "blue");
  if (!sale || !line) throw new Error("Camisa ausente na venda");
  const registration_id = sale.member_id;
  const refund = await editor.send(path, {
    action: "adjust",
    registration_id,
    line_id: line.id,
    amount_cents: line.unit_cents,
  });
  const adjustment_id = refund.receipts.find((item) => item.member_id === registration_id)?.payment
    .adjustments[0]?.id;
  if (!adjustment_id) throw new Error("Falta a devolução da azul");
  const current = await editor.send(path, {
    action: "event",
    event: "refund",
    registration_id,
    adjustment_id,
  });
  expect(current.grid_revision).toBeGreaterThan(closed.grid_revision);
  const [declined] = await Promise.all([
    page.waitForResponse((result) => result.url() === url && result.request().method() === "POST"),
    enter(page, "Aprovar conjunto"),
  ]);
  expect(declined.status()).toBe(412);
  await expect(blueProof(page)).toContainText("1 unidade");
  await expect(whiteProof(page)).toContainText("2 unidades");
  for (const proof of [blueProof(page), whiteProof(page)])
    await expect(proof).toContainText("Grade " + current.grid_revision);
  await expect(blueCheck(page)).not.toBeChecked();
  await expect(whiteCheck(page)).not.toBeChecked();
  await expect(button(page, "Aprovar conjunto")).toBeDisabled();
});

test("D3 · trocar a arte de uma ordem liberada exige suspensão e novo aceite", async ({
  page,
  browser,
}) => {
  const editorContext = await browser.newContext({ reducedMotion: "reduce" });
  try {
    const editor = await editorContext.newPage();
    const { address } = await campaign(page.request, editor.request, "joint");
    await page.goto(address);
    async function approveBoth() {
      for (const checkbox of [blueCheck(page), whiteCheck(page)]) {
        await expect(checkbox).toBeEnabled();
        await checkbox.press("Space");
      }
      await enter(page, "Aprovar conjunto");
      await expect(desk(page)).toContainText("Todas as provas desta grade foram aprovadas.");
    }
    await approveBoth();
    await editor.goto(address);
    const date = new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10);
    await editor.getByLabel("Início em São Paulo", { exact: true }).fill(date + "T16:00");
    await editor.getByLabel("Horas de bancada", { exact: true }).fill("1");
    await enter(editor, "Liberar ordem");
    await enter(editor, "Confirmar liberação");
    await expect(editor.locator(".factory-queue [data-piece]")).toHaveCount(2);
    await expect(desk(editor)).toContainText("A ordem já foi liberada.");
    await editor.getByRole("textbox", { name: "Patrocinador da camisa azul" }).fill("Costa Sul");
    await expect(button(editor, "Publicar arte da camisa azul")).toBeDisabled();
    await editor
      .getByRole("checkbox", {
        name: "Confirmo a suspensão da ordem para trocar a arte da camisa azul",
      })
      .press("Space");
    await enter(editor, "Publicar arte da camisa azul");
    await expect(editor.locator(".factory-stop")).toContainText("Ordem suspensa");
    await expect(blueProof(editor)).toContainText("Costa Sul");
    await enter(page, "Atualizar artes");
    await expect(blueProof(page)).toContainText("Costa Sul");
    await approveBoth();
    await enter(editor, "Consultar fila");
    await expect(button(editor, "Retomar ordem")).toBeEnabled();
    await expect(editor.locator(".factory-stop")).toContainText("Ordem suspensa");
    await enter(editor, "Pendentes");
    await expect(editor.locator(".factory-queue [data-piece]")).toHaveCount(2);
    await expect(editor.getByRole("button", { name: /Iniciar corte/ })).toHaveCount(0);
  } finally {
    await editorContext.close();
  }
});
