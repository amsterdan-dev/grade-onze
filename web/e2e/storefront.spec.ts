import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

async function login(page: Page) {
  await page.goto("/painel");
  await page.getByLabel("E-mail").fill("lia@example.test");
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a senha descartável do teste");
  await page.getByLabel("Senha").fill(password);
  await page.getByRole("button", { name: "Entrar na loja" }).click();
  await expect(page.getByLabel("Nome público")).toBeVisible();
}

async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([]);
}

test("HTML, hidratação, navegação e foco ficam na loja certa", async ({ page, context }) => {
  const neighbor = await context.newPage();
  await Promise.all(
    [
      [page, "aurora", "Aurora", "Maré"],
      [neighbor, "mare", "Maré", "Aurora"],
    ].map(async (tuple) => {
      const [p, host, label, other] = tuple as [Page, string, string, string];
      const errors: string[] = [];
      p.on("pageerror", (e) => errors.push(e.name));
      const response = await p.goto("http://" + host + ".localhost:5173/");
      const html = await response?.text();
      expect(response?.status()).toBe(200);
      expect(html).toContain(">" + label + "<");
      expect(html).not.toContain(">" + other + "<");
      expect(html).not.toContain("lia@example.test");
      const club = p.getByText(label, { exact: true });
      await expect(club).toBeVisible();
      await p.getByRole("link", { name: "Painel da loja" }).click();
      await expect(p.getByLabel("Senha")).toBeVisible();
      await p.getByRole("link", { name: "Vitrine" }).click();
      await expect(club).toBeVisible();
      expect(errors).toEqual([]);
    }),
  );
  await accessible(page);
  await page.setViewportSize({ width: 360, height: 820 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(page.getByRole("img")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("link", { name: "Vitrine" }).focus();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Painel da loja" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Senha")).toBeVisible();
  await accessible(page);
});

test("uma alteração concorrente preserva o rascunho e exige reconferência", async ({
  page,
  context,
}) => {
  await login(page);
  await accessible(page);
  const second = await context.newPage();
  await second.goto("/painel");
  await second.getByLabel("Nome público").fill("Orla Azul");
  await page.getByLabel("Nome público").fill("Aurora FC");
  await page.getByRole("button", { name: "Salvar nome" }).click();
  await expect(page.getByRole("status")).toContainText("Alteração confirmada");
  await second.getByRole("button", { name: "Salvar nome" }).click();
  await expect(second.getByRole("status")).toContainText("outra sessão");
  await expect(second.getByLabel("Nome público")).toHaveValue("Orla Azul");
  await second.getByRole("button", { name: /Conferi a revisão/ }).click();
  await expect(second.getByLabel("Nome público")).toBeFocused();
  await second.getByRole("button", { name: "Salvar nome" }).click();
  await expect(second.getByRole("status")).toContainText("Alteração confirmada");
  await second.getByRole("button", { name: "Sair" }).click();
  await expect(second.getByLabel("Senha")).toBeVisible();
  await expect(page.getByLabel("Senha")).toBeVisible();
  await second.getByRole("link", { name: "Vitrine" }).click();
  await expect(second.getByText("Orla Azul", { exact: true })).toBeVisible();
});

test("B5 e T2 com os métodos do cliente gerado", async ({ page }) => {
  await login(page);
  const codes = await page.evaluate(async () => {
    // Load the very same Vite module as the browser, via the development server.
    const path = "/src/api/generated/platform.ts";
    const client: typeof import("../src/api/generated/platform") = await import(
      /* @vite-ignore */ path
    );
    const initial = await client.readSettings();
    const tag = initial.headers.get("etag");
    const csrf = initial.headers.get("x-csrf-token");
    if (!tag || !csrf) throw new Error("Cabeçalhos ausentes");
    const key = crypto.randomUUID();
    const send = async (match: string | undefined, id: string) => {
      const headers = { "idempotency-key": id, "x-csrf-token": csrf, "if-match": match };
      if (!match) Reflect.deleteProperty(headers, "if-match");
      try {
        const result = await client.editStoreName(
          { name: "Aurora" },
          headers as typeof headers & { "if-match": string },
        );
        return result.status;
      } catch (error) {
        if (error instanceof Error && "status" in error) return error.status;
        throw error;
      }
    };
    const results = [];
    for (const value of [undefined, "*", tag + ', "old"', "W/" + tag, '"old"', tag])
      results.push(await send(value, key));
    const updated = await client.readSettings();
    const next = updated.headers.get("etag");
    if (!next || next === tag) throw new Error("Revisão inalterada");
    results.push(await send(tag, key), await send(next, key), await send(tag, crypto.randomUUID()));
    return results;
  });
  expect(codes).toEqual([428, 400, 400, 412, 412, 200, 200, 409, 412]);
});

test("uma resposta privada atrasada não reaparece após sair na aba vizinha", async ({
  page,
  context,
}) => {
  await login(page);
  const other = await context.newPage();
  let release!: () => void;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  let loaded!: () => void;
  const started = new Promise<void>((resolve) => {
    loaded = resolve;
  });
  await other.route(
    "**/api/store",
    async (route) => {
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      loaded();
      await held;
      await route.fulfill({ response });
    },
    { times: 1 },
  );
  await other.goto("/painel");
  await started;
  await page.getByRole("button", { name: "Sair" }).click();
  await expect(page.getByLabel("Senha")).toBeVisible();
  release();
  await expect(other.getByLabel("Senha")).toBeVisible();
  await expect(other.getByLabel("Nome público")).toHaveCount(0);
});
