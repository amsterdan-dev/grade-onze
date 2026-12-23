import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { CampaignView } from "../src/api/generated/models";
import { checkLayout } from "./team-support";

const origin = "http://aurora.localhost:5173";

async function enter(request: APIRequestContext, account: "lia" | "ana" | "vera") {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Senha de teste ausente");
  const session = await request.post(origin + "/api/session", {
    headers: { Origin: origin },
    data: { email: account + "@example.test", password },
  });
  expect(session.status()).toBe(200);
  const { csrf } = (await session.json()) as { csrf: string };
  return async (path: string, data: object) => {
    const response = await request.post(origin + "/api/campaigns" + path, {
      headers: { Origin: origin, "X-CSRF-Token": csrf, "Idempotency-Key": crypto.randomUUID() },
      data,
    });
    expect(response.status()).toBe(200);
    return (await response.json()) as CampaignView;
  };
}

async function prepare(page: Page, request: APIRequestContext, policy: "joint" | "group") {
  const captain = await enter(page.request, "lia");
  const athlete = await enter(request, "ana");
  const team = "Farol " + crypto.randomUUID().slice(0, 8);
  const { id, revision } = await captain("", {
    team,
    captain_email: "lia@example.test",
    closes_at: new Date(Date.now() + 86400000).toISOString(),
    model: "Orla 2027",
    profile: "shirts",
    exclusive: true,
    minimum: 1,
    prices: { blue: 10000, white: 11000 },
    art: { blue: "Mar aberto", white: "Espuma" },
    art_policy: policy,
  });
  const actions = "/" + id + "/actions";
  await captain(actions, { action: "accept", revision });
  await captain(actions, { action: "invite", email: "ana@example.test" });
  const entry = await athlete(actions, { action: "join" });
  const { registration_id, member_revision } = await athlete("/" + id + "/uniform", {
    registration_id: entry.registration_id,
    revision: entry.member_revision,
    choice: { name: "ANA", number: 10, role: "player", sizes: { blue: "M", white: "G" } },
  });
  await athlete(actions, { action: "order", registration_id, revision: member_revision });
  for (const event of ["issue", "capture"])
    await athlete(actions, { action: "event", registration_id, event });
  await captain(actions, { action: "close" });
  await page.goto(origin + "/time?campanha=" + id);
  return team;
}

function button(page: Page, name: string) {
  return page.getByRole("button", { name, exact: true });
}

for (const policy of ["joint", "group"] as const) {
  const mode = policy === "joint" ? "conjunto" : "por grupo";
  test("Autoria da capitã · aceite " + mode, async ({ browser, page, request }) => {
    const team = await prepare(page, request, policy);
    const blue = page.getByRole("checkbox", { name: "Conferi a camisa azul" });
    const white = page.getByRole("checkbox", { name: "Conferi a camisa branca" });
    const accept = button(page, policy === "joint" ? "Aprovar conjunto" : "Aprovar camisa azul");
    await expect(page.getByText("Você criou esta arte.")).toBeVisible();
    await expect(accept).toBeDisabled();
    await expect(blue).toHaveCount(0);
    const studio = await browser.newContext({
      reducedMotion: "reduce",
      viewport: { width: 320, height: 880 },
    });
    const creator = await studio.newPage();
    try {
      await enter(creator.request, "vera");
      await creator.goto(origin + "/time");
      const work = creator.getByRole("listitem").filter({ hasText: team });
      await work.getByRole("button", { name: "Abrir estúdio" }).press("Enter");
      const heading = creator.getByRole("heading", { name: "Provas de arte" });
      await expect(heading).toBeFocused();
      await creator.keyboard.press("Shift+Tab");
      await expect(work.getByRole("button", { name: "Fechar estúdio" })).toBeFocused();
      await expect(creator.getByLabel("Patrocinador da camisa azul")).toHaveValue("Grade Onze");
      await expect(creator.getByRole("button", { name: /^Aprovar / })).toHaveCount(0);
      if (policy === "joint") await checkLayout(creator);
      for (const color of ["azul", "branca"]) {
        const publish = button(creator, "Publicar arte da camisa " + color);
        await expect(publish).toBeEnabled();
        await publish.press("Enter");
        await expect(publish).toBeDisabled();
        await expect(heading).toBeFocused();
        await button(page, "Atualizar artes").press("Enter");
        const latest = page.getByText("Camisa " + color + " · Arte 2", { exact: true });
        await expect(latest).toBeVisible();
        if (color === "azul") {
          await expect(white).toHaveCount(0);
          if (policy === "joint") {
            await expect(accept).toBeDisabled();
            await expect(blue).toHaveCount(0);
          } else {
            await blue.check();
            await accept.press("Enter");
            await expect(page.getByText("Aceite registrado.", { exact: false })).toBeVisible();
            await button(creator, "Atualizar artes").press("Enter");
            await expect(creator.getByText("Aprovada", { exact: true })).toBeVisible();
          }
        }
      }
      await work.getByRole("button", { name: "Fechar estúdio" }).press("Enter");
      await expect(work.getByRole("button", { name: "Abrir estúdio" })).toBeFocused();
    } finally {
      await studio.close();
    }
    await expect(page.getByText("Você criou esta arte.")).toHaveCount(0);
    if (policy === "joint") await blue.check();
    await white.check();
    const finish = policy === "joint" ? accept : button(page, "Aprovar camisa branca");
    await finish.press("Enter");
    await expect(page.getByText("Todas as provas desta grade foram aprovadas.")).toBeVisible();
  });
}
