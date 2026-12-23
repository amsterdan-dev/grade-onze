import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { CampaignView } from "../src/api/generated/models";
import { checkLayout } from "./team-support";

const origin = "http://aurora.localhost:5173";
const endpoint = origin + "/api/campaigns";

test.use({ reducedMotion: "reduce", viewport: { width: 360, height: 850 } });

function button(page: Page, name: string) {
  return page.getByRole("button", { name, exact: true });
}

async function press(page: Page, name: string) {
  const control = button(page, name);
  await expect(control).toBeEnabled();
  await control.press("Enter");
}

async function account(client: APIRequestContext, who: string) {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a conta de teste");
  const login = await client.post(origin + "/api/session", {
    headers: { Origin: origin },
    data: { email: who + "@example.test", password },
  });
  expect(login.status()).toBe(200);
  const { csrf } = await login.json();
  return async (path: string, data: object) => {
    const response = await client.post(endpoint + path, {
      data,
      headers: {
        Origin: origin,
        "X-CSRF-Token": csrf,
        "Idempotency-Key": crypto.randomUUID(),
      },
    });
    expect(response.ok()).toBe(true);
    return (await response.json()) as CampaignView;
  };
}

async function teams(page: Page, request: APIRequestContext, first: string, second: string) {
  const create = await account(page.request, "lia");
  const proposal = (team: string) =>
    create("", {
      team,
      captain_email: "ana@example.test",
      closes_at: new Date(Date.now() + 86400000).toISOString(),
      model: "Orla 2027",
      profile: "shirts",
      exclusive: true,
      minimum: 10,
      prices: { blue: 10000, white: 11000 },
      art: { blue: "Listrada", white: "Clara" },
    });
  const a = await proposal(first);
  const b = await proposal(second);
  await page.context().clearCookies();
  const captain = await account(page.request, "ana");
  for (const team of [a, b])
    await captain("/" + team.id + "/actions", { action: "accept", revision: team.revision });
  await captain("/" + a.id + "/actions", { action: "invite", email: "bia@example.test" });
  const challenger = await account(request, "bia");
  const joined = await challenger("/" + a.id + "/actions", { action: "join" });
  await page.goto(origin + "/time?campanha=" + a.id);
  const form = page.locator(".roster-form");
  await form.getByLabel("Nome na camisa", { exact: true }).fill("Ana");
  await form.getByRole("textbox", { name: "Número da camisa" }).fill("10");
  await form.getByRole("combobox", { name: "Camisa azul", exact: true }).selectOption("M");
  await form.getByRole("combobox", { name: "Camisa branca", exact: true }).selectOption("P");
  // Bia wins after Ana has seen the free number. The contested 409 is genuine.
  await challenger("/" + a.id + "/uniform", {
    registration_id: joined.registration_id,
    revision: joined.member_revision,
    choice: { name: "BIA", number: 10, role: "player", sizes: { blue: "G" } },
  });
  return { a, b };
}

async function contest(
  page: Page,
  id: string,
  scenario: (release: () => Promise<void>) => Promise<void>,
) {
  const path = endpoint + "/" + id;
  const held = Promise.withResolvers<void>();
  const unblock = Promise.withResolvers<void>();
  await page.route(
    path + "/uniform",
    async (route) => {
      const response = await route.fetch();
      expect(response.status()).toBe(409);
      expect((await response.json()).code).toBe("number_taken");
      held.resolve();
      await unblock.promise;
      await route.fulfill({ response });
    },
    { times: 1 },
  );
  try {
    await press(page, "Salvar uniforme");
    await held.promise;
    await scenario(async () => {
      const reading = page.waitForResponse(
        (response) => response.url() === path && response.request().method() === "GET",
      );
      unblock.resolve();
      const view = await reading;
      expect(view.status()).toBe(200);
      await view.finished();
    });
  } finally {
    unblock.resolve();
  }
}

test("F3 · uma disputa em A revalida A sem alterar a mensagem, os campos ou o foco em B", async ({
  page,
  request,
}) => {
  const { a, b } = await teams(page, request, "Atlético do Farol", "Cais do Norte");
  const form = page.locator(".roster-form");
  const name = form.getByLabel("Nome na camisa", { exact: true });
  const number = form.getByRole("textbox", { name: "Número da camisa" });
  await contest(page, a.id, async (release) => {
    await press(page, b.team);
    await expect(page.locator(".roster-banner h2")).toHaveText(b.team);
    await number.fill("27");
    await name.fill("MARI");
    await release();
    await expect(name).toHaveValue("MARI");
    await expect(name).toBeFocused();
    await expect(number).toHaveValue("27");
    await expect(form.getByRole("alert")).toHaveCount(0);
  });
  await press(page, a.team);
  await expect(name).toHaveValue("Ana");
  await press(page, "Salvar uniforme");
  await expect(form.getByRole("alert")).toContainText(/camisa 10 já foi escolhida.*Experimente/);
  await expect(number).toBeFocused();
  await expect(name).toHaveValue("Ana");
  await expect(form.getByRole("combobox", { name: "Camisa azul", exact: true })).toHaveValue("M");
  await expect(form.getByRole("combobox", { name: "Camisa branca", exact: true })).toHaveValue("P");
  await expect(page.locator(".roster-board")).not.toContainText("BIA");
  await press(page, "Lista");
  await expect(page.locator(".roster-list li")).toHaveCount(1);
  await checkLayout(page);
});

test("D5 · a disputa pela 10 chega depois de confirmar a 11 para as duas camisas", async ({
  page,
  request,
}) => {
  const { a, b } = await teams(page, request, "Azul do Cais", "Estrela do Mar");
  const form = page.locator(".roster-form");
  const name = form.getByLabel("Nome na camisa", { exact: true });
  const number = form.getByRole("textbox", { name: "Número da camisa" });
  await contest(page, a.id, async (release) => {
    await press(page, b.team);
    await expect(page.locator(".roster-banner h2")).toHaveText(b.team);
    await press(page, a.team);
    await expect(number).toHaveValue("10");
    const before = Promise.withResolvers<void>();
    const deliver = Promise.withResolvers<void>();
    const path = endpoint + "/" + a.id;
    await page.route(
      path,
      async (route) => {
        const old = await route.fetch();
        expect(((await old.json()) as CampaignView).choice).toBeNull();
        before.resolve();
        await deliver.promise;
        await route.fulfill({ response: old });
      },
      { times: 1 },
    );
    try {
      await press(page, "Atualizar elenco");
      await before.promise;
      await number.fill("11");
      const after = page.waitForResponse(
        (response) => response.request().method() === "GET" && response.url() === path,
      );
      await press(page, "Salvar uniforme");
      const current = (await (await after).json()) as CampaignView;
      expect(current.choice?.number).toBe(11);
      await expect(form.getByRole("status")).toContainText("Camisa 11 confirmada");
      await name.focus();
    } finally {
      deliver.resolve();
    }
    await release();
    await expect(form.getByRole("status")).toContainText("Camisa 11 confirmada");
    await expect(form.getByRole("alert")).toHaveCount(0);
    await expect(name).toBeFocused();
    await expect(number).toHaveValue("11");
    await expect(name).toHaveValue("Ana");
    await expect(page.locator(".roster-pitch [data-mine=true]")).toHaveCount(1);
  });
  await page.reload();
  await expect(number).toHaveValue("11");
  await expect(form.getByRole("combobox", { name: "Camisa azul", exact: true })).toHaveValue("M");
  await expect(form.getByRole("combobox", { name: "Camisa branca", exact: true })).toHaveValue("P");
  await expect(page.locator(".roster-pitch [data-mine=true]")).toHaveCount(1);
  await page.getByLabel("Filtrar campanhas", { exact: true }).fill("Estrela do Mar");
  await expect(button(page, a.team)).toHaveCount(0);
  await expect(button(page, b.team)).toBeVisible();
  await expect(number).toHaveValue("11");
});

test("D5 · ao voltar sem nova escolha a recusa da 10 ainda orienta a atleta", async ({
  page,
  request,
}) => {
  const { a, b } = await teams(page, request, "Praia da Luz", "Time da Enseada");
  await contest(page, a.id, async (release) => {
    await press(page, b.team);
    await expect(page.locator(".roster-banner h2")).toHaveText(b.team);
    await press(page, a.team);
    await expect(page.locator(".roster-banner h2")).toHaveText(a.team);
    await release();
    await expect(page.locator(".roster-form").getByRole("alert")).toContainText(/Experimente/);
    await expect(page.getByRole("textbox", { name: "Número da camisa" })).toBeFocused();
  });
});

test("a editora revisa um kit e recupera a resposta perdida com a mesma chave", async ({
  page,
}) => {
  await account(page.request, "lia");
  await page.goto(origin + "/time");
  await page.getByText("Nova proposta", { exact: true }).press("Enter");
  const form = page.locator(".proposal-new[data-mode=new] .proposal-form");
  await form.getByLabel("Nome do time").fill("Clube do Arco");
  await form.getByLabel("E-mail da capitã").fill("ana@example.test");
  await form.getByLabel("Modelo").fill("Orla 2027");
  await form
    .getByLabel("Prazo de adesão")
    .fill(new Date(Date.now() + 172800000).toISOString().slice(0, 16));
  await form.getByRole("combobox", { name: "Tipo de uniforme", exact: true }).selectOption("kit");
  await form.getByLabel("Arte do kit").fill("Arco do mar");
  await form.getByLabel("Preço do kit").fill("199,90");
  await form.getByRole("button", { name: "Revisar proposta", exact: true }).press("Enter");
  await expect(form).toContainText(/199,90/);
  const keys: (string | null)[] = [];
  const ids: string[] = [];
  await page.route(endpoint, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    keys.push(await route.request().headerValue("idempotency-key"));
    const response = await route.fetch();
    expect(response.ok()).toBe(true);
    ids.push((await response.json()).id);
    if (keys.length === 1) return route.abort();
    await route.fulfill({ response });
  });
  await press(page, "Criar proposta");
  await press(page, "Recuperar proposta");
  await expect(page.locator(".roster-banner h2")).toHaveText("Clube do Arco");
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBeTruthy();
  expect(keys[1] === keys[0]).toBe(true);
  expect(ids[0] === ids[1]).toBe(true);
  const revision = page.locator(".proposal-new[data-mode=revise]");
  await revision.locator("summary").press("Enter");
  await expect(revision.getByLabel("Nome do time")).toHaveValue("Clube do Arco");
  await expect(revision.getByLabel("Preço do kit")).toHaveValue("199,90");
  await expect(revision.getByLabel("E-mail da capitã")).toHaveValue("");
  await revision.getByLabel("E-mail da capitã").fill("ana@example.test");
  await revision.getByLabel("Modelo").fill("Orla da Enseada");
  await press(page, "Conferir alterações");
  await press(page, "Salvar revisão");
  await expect(page.locator(".roster-banner")).toContainText("Orla da Enseada");
});
