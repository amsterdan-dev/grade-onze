import { expect, test, type APIRequestContext } from "@playwright/test";
import type { CampaignView } from "../src/api/generated/models";
import { checkLayout } from "./team-support";

const origin = "http://aurora.localhost:5173";

async function actor(client: APIRequestContext, who: string) {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a conta de teste");
  const login = await client.post(origin + "/api/session", {
    headers: { Origin: origin },
    data: { email: who + "@example.test", password },
  });
  expect(login.status()).toBe(200);
  const { csrf } = (await login.json()) as { csrf: string };
  return async (path: string, data: object) => {
    const response = await client.post(origin + "/api/campaigns" + path, {
      headers: { Origin: origin, "X-CSRF-Token": csrf, "Idempotency-Key": crypto.randomUUID() },
      data,
    });
    expect(response.status()).toBe(200);
    return (await response.json()) as CampaignView;
  };
}

test("A capitã identifica quem precisa agir sem consultar o recibo de outra atleta", async ({
  page,
  request,
}) => {
  await page.setViewportSize({ width: 320, height: 850 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const shop = await actor(request, "lia");
  const team = await shop("", {
    team: "Clube da Praia",
    captain_email: "ana@example.test",
    closes_at: new Date(Date.now() + 86400000).toISOString(),
    model: "Orla 2027",
    profile: "shirts",
    exclusive: true,
    minimum: 10,
    prices: { blue: 10000, white: 11000 },
    art: { blue: "Listrada", white: "Clara" },
  });
  const path = "/" + team.id + "/actions";
  const captain = await actor(page.request, "ana");
  await captain(path, { action: "accept", revision: team.revision });
  await captain(path, { action: "invite", email: "bia@example.test" });
  const player = await actor(request, "bia");
  const { registration_id, member_revision } = await player(path, { action: "join" });
  await page.goto(origin + "/time?campanha=" + team.id);
  const tasks = page.locator(".roster-tasks");
  await tasks.locator("summary").press("Enter");
  const second = tasks.getByRole("listitem").filter({ hasText: "Inscrição 2" });
  await expect(second).toContainText("escolher o uniforme");
  const selected = await player("/" + team.id + "/uniform", {
    registration_id,
    revision: member_revision,
    choice: { name: "BIA", number: 12, role: "player", sizes: { blue: "G" } },
  });
  const refresh = page.getByRole("button", { name: "Atualizar elenco", exact: true });
  await refresh.press("Enter");
  await expect(second).toContainText("camisa 12");
  await expect(second).toContainText("confirmar o pedido");
  await player(path, { action: "order", registration_id, revision: selected.member_revision });
  await player(path, { action: "event", registration_id, event: "issue" });
  await refresh.press("Enter");
  await expect(second).toContainText("conferir o pedido");
  await expect(tasks).not.toContainText(/BIA|R\$|recibo|pagamento|@example/i);
  await checkLayout(page);
  await player(path, { action: "event", registration_id, event: "capture" });
  await refresh.press("Enter");
  await expect(tasks.locator("summary")).toContainText("Pendências do time (1)");
  await expect(tasks).not.toContainText("Inscrição 2");
});
