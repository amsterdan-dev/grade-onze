import { expect, test, type Page } from "@playwright/test";
import { addAuthenticator, checkLayout, checkReplay, confirmIdentity } from "./team-support";

const store = "http://uniao-vale.localhost:5173";
const owner = "vale@example.test";
const member = "rede@example.test";

async function hideTab(page: Page) {
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", { configurable: true, value: true });
    try {
      document.dispatchEvent(new Event("visibilitychange"));
    } finally {
      Reflect.deleteProperty(document, "hidden");
    }
  });
}

test("somente a prova nova da titular revela a equipe da loja", async ({ page }) => {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a senha descartável do teste");
  await page.setViewportSize({ width: 320, height: 850 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const removeAuthenticator = await addAuthenticator(page);
  try {
    await page.clock.install();
    await page.goto(store + "/painel");
    const manage = page.getByRole("button", { name: "Gerenciar equipe" });
    await expect(manage).toHaveCount(0);
    await page.getByLabel("E-mail").fill(owner);
    await page.getByLabel("Senha", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Entrar na loja" }).click();
    await manage.click();
    await expect(page.getByRole("heading", { name: "Confirme sua identidade" })).toBeFocused();
    const person = page.getByText(member, { exact: true });
    await expect(person).toHaveCount(0);
    await checkLayout(page);

    const field = page.getByLabel("Senha atual");
    await field.fill("exemplo");
    await hideTab(page);
    expect((await field.inputValue()) === "").toBe(true);
    const first = await confirmIdentity(page, store, password, "register");
    await expect(page.getByRole("heading", { name: "Chave cadastrada" })).toBeFocused();
    await expect(person).toHaveCount(0);
    expect((await page.getByLabel("Senha atual").inputValue()) === "").toBe(true);

    const second = await confirmIdentity(page, store, password, "verify");
    expect(second.id !== first.id && second.challenge !== first.challenge).toBe(true);
    await expect(page.getByRole("heading", { name: "Equipe da loja" })).toBeFocused();
    await expect(person).toBeVisible();
    await checkLayout(page);

    const csrf = await checkReplay(page, second.request);
    await hideTab(page);
    await expect(person).toHaveCount(0);
    await expect(manage).toBeFocused();
    await manage.click();
    await confirmIdentity(page, store, password, "verify");
    await expect(person).toBeVisible();
    await page.clock.fastForward(61_000);
    await expect(person).toHaveCount(0);
    await expect(manage).toBeFocused();
    await manage.click();
    await page.getByRole("button", { name: "Fechar equipe" }).click();
    await expect(manage).toBeFocused();
    await expect(person).toHaveCount(0);
    expect(
      await page.evaluate(
        (values) => {
          const state =
            location.href + JSON.stringify(localStorage) + JSON.stringify(sessionStorage);
          return values.every((value) => !state.includes(value));
        },
        [owner, member, password, csrf, first.id, first.challenge, second.id, second.challenge],
      ),
    ).toBe(true);
  } finally {
    await removeAuthenticator();
  }
});
