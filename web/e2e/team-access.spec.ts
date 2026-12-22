import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const store = "http://uniao-vale.localhost:5173";
const owner = "vale@example.test";
const member = "rede@example.test";

async function checkLayout(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(violations.map((violation) => violation.id)).toEqual([]);
}

async function confirmIdentity(page: Page, password: string, mode: "register" | "verify") {
  await page.getByLabel("Senha atual", { exact: true }).fill(password);
  const [issued, completed] = await Promise.all([
    page.waitForResponse(store + "/api/team-challenges"),
    page.waitForResponse(store + "/api/team-roster"),
    page.getByRole("button", { name: "Confirmar identidade" }).click(),
  ]);
  expect(issued.status()).toBe(200);
  expect(completed.status()).toBe(200);
  const {
    options,
    id,
    mode: action,
  } = (await issued.json()) as {
    mode: string;
    id: string;
    options: {
      challenge: string;
      userVerification?: string;
      authenticatorSelection?: { userVerification?: string };
    };
  };
  expect(action === mode).toBe(true);
  expect(Boolean(id && options.challenge)).toBe(true);
  const verification =
    mode === "register"
      ? options.authenticatorSelection?.userVerification
      : options.userVerification;
  expect(verification === "required").toBe(true);
  const result = (await completed.json()) as { status: string; members: unknown[] };
  if (mode === "register") {
    expect(result.status === "registered" && result.members.length === 0).toBe(true);
  } else {
    expect(result.status === "verified").toBe(true);
  }
  return { challenge: options.challenge, id, request: completed.request() };
}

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

test("somente a prova nova da titular revela a equipe da loja", async ({ page, context }) => {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a senha descartável do teste");
  await page.setViewportSize({ width: 320, height: 850 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const device = await context.newCDPSession(page);
  await device.send("WebAuthn.enable");
  const { authenticatorId } = await device.send("WebAuthn.addVirtualAuthenticator", {
    options: {
      protocol: "ctap2",
      transport: "internal",
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
      automaticPresenceSimulation: true,
    },
  });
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
    const first = await confirmIdentity(page, password, "register");
    await expect(page.getByRole("heading", { name: "Chave cadastrada" })).toBeFocused();
    await expect(person).toHaveCount(0);
    expect((await page.getByLabel("Senha atual").inputValue()) === "").toBe(true);

    const second = await confirmIdentity(page, password, "verify");
    expect(second.id !== first.id && second.challenge !== first.challenge).toBe(true);
    await expect(page.getByRole("heading", { name: "Equipe da loja" })).toBeFocused();
    await expect(person).toBeVisible();
    await checkLayout(page);

    const body = second.request.postData();
    const csrf = await second.request.headerValue("x-csrf-token");
    if (!body || !csrf) throw new Error("A confirmação não incluiu ambos os campos obrigatórios");
    const status = await page.evaluate(
      async ({ body, csrf }) => {
        const response = await fetch("/api/team-roster", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
          body,
        });
        return response.status;
      },
      { body, csrf },
    );
    expect(status).toBe(403);
    await hideTab(page);
    await expect(person).toHaveCount(0);
    await expect(manage).toBeFocused();
    await manage.click();
    await confirmIdentity(page, password, "verify");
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
    await device.send("WebAuthn.removeVirtualAuthenticator", { authenticatorId });
    await device.detach();
  }
});
