import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { CampaignView } from "../src/api/generated/models";
import { checkLayout } from "./team-support";

const origin = "http://aurora.localhost:5173";
const team = "Onda Serena";
const campaigns = origin + "/api/campaigns";

test.use({ viewport: { width: 360, height: 850 }, reducedMotion: "reduce" });

function demoPassword() {
  const value = process.env.DEMO_PASSWORD;
  if (!value) throw new Error("Falta a conta descartável da loja");
  return value;
}

async function prepare(request: APIRequestContext) {
  const login = await request.post(origin + "/api/session", {
    headers: { Origin: origin },
    data: { email: "lia@example.test", password: demoPassword() },
  });
  expect(login.status()).toBe(200);
  const { csrf } = await login.json();
  const response = await request.post(campaigns, {
    headers: { Origin: origin, "X-CSRF-Token": csrf, "Idempotency-Key": crypto.randomUUID() },
    data: {
      team,
      captain_email: "ana@example.test",
      closes_at: new Date(Date.now() + 86400000).toISOString(),
      model: "Onda 2027",
      profile: "kit",
      exclusive: true,
      minimum: 1,
      prices: { kit: 19990 },
      art: { kit: "Espuma do mar" },
    },
  });
  expect(response.status()).toBe(200);
  return (await response.json()) as CampaignView;
}

async function press(page: Page, name: string) {
  const button = page.getByRole("button", { name, exact: true });
  await expect(button).toBeEnabled();
  await button.press("Enter");
}

async function enter(page: Page, link: string, account: "ana" | "bia") {
  const response = await page.goto(link);
  expect((await response?.text())?.includes(team)).toBe(false);
  await expect(page.locator(".roster")).toHaveCount(0);
  await press(page, "Entrar");
  const modal = page.getByRole("dialog", { name: "Sua conta" });
  await modal.getByLabel("E-mail", { exact: true }).fill(account + "@example.test");
  await modal.getByLabel("Senha", { exact: true }).fill(demoPassword());
  await press(page, "Entrar na loja");
  await expect(page.locator(".roster-banner h2")).toHaveText(team);
  await expect(page.getByRole("button", { name: team, exact: true })).toHaveCount(1);
}

test("uma capitã convida pela loja e a goleira escolhe os três tamanhos do kit", async ({
  page,
  request,
  browser,
}) => {
  const proposal = await prepare(request);
  const link = origin + "/time?campanha=" + proposal.id;
  const path = campaigns + "/" + proposal.id;
  await enter(page, link, "ana");
  await press(page, "Aceitar proposta 1");
  await page.getByLabel("E-mail da atleta", { exact: true }).fill("bia@example.test");
  const [invite] = await Promise.all([
    page.waitForResponse(
      (response) =>
        response.url() === path + "/actions" &&
        response.request().postDataJSON()?.action === "invite",
    ),
    press(page, "Convidar atleta"),
  ]);
  expect(invite.status()).toBe(200);

  const athlete = await browser.newContext({
    viewport: { width: 320, height: 850 },
    reducedMotion: "reduce",
  });
  try {
    const keeper = await athlete.newPage();
    await enter(keeper, link, "bia");
    await expect(keeper.locator(".roster-form")).toHaveCount(0);
    await press(keeper, "Entrar no time");
    const form = keeper.locator(".roster-form");
    await press(keeper, "Ir para seu uniforme");
    await expect(form.getByRole("heading", { name: "Seu uniforme" })).toBeFocused();
    const kit = form.getByRole("combobox", { name: "Camisa do kit", exact: true });
    const shorts = form.getByRole("combobox", { name: "Calção", exact: true });
    const socks = form.getByRole("combobox", { name: "Meião", exact: true });
    await form.getByLabel("Nome na camisa", { exact: true }).fill("Bia");
    await form.getByRole("textbox", { name: "Número da camisa" }).fill("01");
    await form.getByRole("combobox", { name: "Função", exact: true }).selectOption("keeper");
    await expect(form).toContainText("Camisa verde de goleira");
    await kit.selectOption("G");
    await shorts.selectOption("GG");
    await expect(form.getByRole("button", { name: "Salvar uniforme" })).toBeDisabled();
    await socks.selectOption("P");
    await expect(form.locator(".roster-price")).toContainText(/R\$\s*199,90/);
    const [saved] = await Promise.all([
      keeper.waitForResponse((response) => response.url() === path + "/uniform"),
      press(keeper, "Salvar uniforme"),
    ]);
    expect(saved.status()).toBe(200);
    const result = (await saved.json()) as CampaignView;
    expect(result.choice).toEqual({
      name: "BIA",
      role: "keeper",
      number: 1,
      sizes: { kit: "G", shorts: "GG", socks: "P" },
    });
    expect(result.counts.kit).toBe(0);
    expect(result.missing.kit).toBe(1);
    await expect(form.getByRole("status")).toContainText("Camisa 1 confirmada");
    await keeper.reload();
    await expect(kit).toHaveValue("G");
    await expect(shorts).toHaveValue("GG");
    await expect(socks).toHaveValue("P");
    await checkLayout(keeper);
    await press(page, "Atualizar elenco");
    const board = page.locator(".roster-board");
    await expect(board).toContainText("Goleira");
    await expect(board).not.toContainText("BIA");
    await expect(board.locator(".roster-shirt strong")).toHaveText("1");
  } finally {
    await athlete.close();
  }
});
