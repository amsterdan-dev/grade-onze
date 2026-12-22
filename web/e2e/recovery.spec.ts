import { randomBytes } from "node:crypto";
import { test, expect, type APIRequestContext } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const store = "http://uniao-vale.localhost:5173";
const email = "rede@example.test";
const mailbox = "http://mailpit:8025/api/v1/";

async function letter(request: APIRequestContext, subject: string) {
  const response = await request.get(mailbox + "messages");
  const data = (await response.json()) as {
    messages: { ID: string; To: { Address: string }[]; Subject: string }[];
  };
  const item = data.messages.find(
    (entry) => entry.Subject.startsWith(subject) && entry.To.some((to) => to.Address === email),
  );
  if (!item) return;
  const message = await request.get(mailbox + "message/" + item.ID);
  return ((await message.json()) as { Text: string }).Text;
}

test("a recuperação encerra a sessão em outra aba e exige nova entrada", async ({
  page,
  request,
  context,
}) => {
  const old = process.env.DEMO_PASSWORD;
  if (!old) throw new Error("Falta a senha descartável");
  const url = store + "/recuperar-acesso";
  const html = await (await request.get(url)).text();
  expect(html.includes(email) || html.includes("recovery-mail")).toBe(false);
  await page.setViewportSize({ width: 320, height: 850 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(store + "/painel");
  await page.getByRole("link", { name: "Esqueci minha senha" }).click();
  await expect(page).toHaveURL(url);
  await expect(page.getByText("uniao-vale.localhost", { exact: true })).toBeVisible();

  const tab = await context.newPage();
  await tab.goto(store + "/painel");
  await tab.getByLabel("E-mail").fill(email);
  await tab.getByLabel("Senha").fill(old);
  const access = tab.waitForResponse(store + "/api/team-access");
  await tab.getByRole("button", { name: "Entrar na loja" }).click();
  expect(await (await access).json()).toEqual({ owner: false });
  await expect(tab.getByRole("button", { name: "Gerenciar equipe" })).toHaveCount(0);
  await expect(tab.getByRole("heading", { name: "Somente leitura" })).toBeVisible();
  await page.bringToFront();

  await page.getByLabel("E-mail").fill(email);
  await page.getByRole("button", { name: "Pedir código" }).click();
  await expect(page.getByRole("heading", { name: "Crie outra senha" })).toBeFocused();
  await expect(page.getByText(/Se houver uma conta/)).toBeVisible();
  const axe = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(axe.violations.map((v) => v.id)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await expect.poll(async () => Boolean(await letter(request, "Recupere seu acesso"))).toBe(true);
  const body = await letter(request, "Recupere seu acesso");
  const code = body?.match(/^[A-Za-z0-9_-]{43}\r?$/m)?.[0]?.trim();
  if (!code) throw new Error("Mensagem sem código de recuperação");
  const password = randomBytes(24).toString("base64url");
  const proof = page.getByLabel("Código de recuperação", { exact: true });
  await proof.fill(randomBytes(32).toString("base64url"));
  const first = page.getByLabel("Nova senha", { exact: true });
  const repeat = page.getByLabel("Repita a senha", { exact: true });
  const reset = page.getByRole("button", { name: "Alterar senha" });
  await first.fill(password);
  await repeat.fill(password);
  await reset.click();
  await expect(page.getByRole("alert")).toContainText("Código inválido");
  await expect(proof).toBeFocused();
  await proof.fill(code);
  await first.fill(password);
  await repeat.fill(password);
  await reset.click();
  await expect(page.getByRole("heading", { name: "Senha alterada" })).toBeFocused();
  await expect(tab.getByRole("button", { name: "Entrar na loja" })).toBeVisible();
  await tab.close();
  expect(
    await page.evaluate(
      (values) => {
        const content =
          document.body.innerHTML +
          location.href +
          JSON.stringify(localStorage) +
          JSON.stringify(sessionStorage);
        return !values.some((value) => content.includes(value));
      },
      [email, password, code],
    ),
  ).toBe(true);
  const notice = await letter(request, "Senha alterada");
  expect(Boolean(notice) && !notice?.includes(password) && !notice?.includes(code)).toBe(true);
  const replay = await request.post(store + "/api/password-resets", {
    headers: { Origin: store },
    data: { code, password },
  });
  expect(replay.status()).toBe(422);
  await page.getByRole("link", { name: "Ir para a entrada" }).click();
  await page.getByLabel("E-mail").fill(email);
  await page.getByLabel("Senha").fill(password);
  await page.getByRole("button", { name: "Entrar na loja" }).click();
  await expect(page.getByRole("heading", { name: "Somente leitura" })).toBeVisible();
});
