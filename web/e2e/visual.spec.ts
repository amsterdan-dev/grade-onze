import { test, expect } from "@playwright/test";

test.use({ reducedMotion: "reduce" });

test("a vitrine e a entrada preservam a hierarquia visual", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Aurora", { exact: true })).toBeVisible();
  await page.getByRole("img").evaluate(async (element) => {
    if (element instanceof HTMLImageElement) await element.decode();
  });
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("aurora.png", {
    animations: "disabled",
    maxDiffPixelRatio: 0.002,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("link", { name: "Painel da loja" }).click();
  await expect(page.getByLabel("Senha")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("entrar.png", {
    fullPage: true,
    animations: "disabled",
    maxDiffPixelRatio: 0.002,
  });
});

test("o painel de leitura identifica a loja a 320 px", async ({ page }) => {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a senha descartável do teste");
  await page.setViewportSize({ width: 320, height: 740 });
  await page.goto("http://mare.localhost:5173/painel");
  await page.getByLabel("E-mail").fill("lia@example.test");
  await page.getByLabel("Senha").fill(password);
  await page.getByRole("button", { name: "Entrar na loja" }).click();
  await expect(page.getByRole("heading", { name: "Somente leitura" })).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("leitura.png", {
    fullPage: true,
    animations: "disabled",
    maxDiffPixelRatio: 0.002,
  });
});

test("a confecção confere o cadastro no computador e no celular", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("http://central.localhost:5173/");
  await expect(page.getByRole("button", { name: "Enviar para análise" })).toBeEnabled();
  await page.evaluate(() => document.fonts.ready);
  const options = { fullPage: true, animations: "disabled", maxDiffPixelRatio: 0.002 } as const;
  await expect(page).toHaveScreenshot("cadastro.png", options);
  await page.setViewportSize({ width: 320, height: 840 });
  await expect(page).toHaveScreenshot("cadastro-320.png", options);
});

test("a confirmação do contato preserva foco e hierarquia a 320 px", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 840 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("http://central.localhost:5173/");
  await page.getByRole("button", { name: "Já tenho protocolo" }).click();
  await expect(page.getByRole("heading", { name: "Confirme seu e-mail" })).toBeFocused();
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("contato-320.png", {
    fullPage: true,
    animations: "disabled",
    maxDiffPixelRatio: 0.002,
  });
});

test("a loja homônima em preparação conserva o subdomínio", async ({ page }) => {
  await page.goto("http://aurora-norte.localhost:5173/");
  await expect(page.getByText("Vitrine em preparação")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  const options = { fullPage: true, animations: "disabled", maxDiffPixelRatio: 0.002 } as const;
  await expect(page).toHaveScreenshot("preparacao.png", options);
  await page.setViewportSize({ width: 320, height: 820 });
  await expect(page).toHaveScreenshot("preparacao-320.png", options);
});

test("o primeiro acesso mantém o endereço legível e a senha vazia", async ({ page }) => {
  await page.goto("http://aurora-norte.localhost:5173/primeiro-acesso");
  await expect(page.getByRole("button", { name: "Aceitar convite" })).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  const options = { fullPage: true, animations: "disabled", maxDiffPixelRatio: 0.002 } as const;
  await expect(page).toHaveScreenshot("convite.png", options);
  await page.setViewportSize({ width: 320, height: 840 });
  await expect(page).toHaveScreenshot("convite-320.png", options);
  await page.getByRole("radio", { name: "Equipe" }).check();
  await expect(page).toHaveScreenshot("equipe-320.png", options);
});

test("a recuperação identifica a loja antes e depois do pedido", async ({ page }) => {
  await page.goto("http://uniao-vale.localhost:5173/recuperar-acesso");
  await expect(page.getByRole("button", { name: "Pedir código" })).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  const options = { fullPage: true, animations: "disabled", maxDiffPixelRatio: 0.002 } as const;
  await expect(page).toHaveScreenshot("recuperar.png", options);
  await page.setViewportSize({ width: 320, height: 840 });
  await expect(page).toHaveScreenshot("recuperar-320.png", options);
  await page.getByRole("button", { name: "Já tenho o código" }).click();
  await expect(page.getByRole("button", { name: "Alterar senha" })).toBeVisible();
  await expect(page).toHaveScreenshot("nova-senha-320.png", options);
});

test("a titular confirma a identidade na loja certa", async ({ page }) => {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a senha descartável do teste");
  await page.setViewportSize({ width: 320, height: 850 });
  await page.goto("http://uniao-vale.localhost:5173/painel");
  await page.getByLabel("E-mail").fill("vale@example.test");
  await page.getByLabel("Senha", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Entrar na loja" }).click();
  await page.getByRole("button", { name: "Gerenciar equipe" }).click();
  await expect(page.getByRole("heading", { name: "Confirme sua identidade" })).toBeFocused();
  const current = page.getByLabel("Senha atual", { exact: true });
  await expect(current).toBeVisible();
  expect((await current.inputValue()) === "").toBe(true);
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("equipe-chave-320.png", {
    fullPage: true,
    animations: "disabled",
    maxDiffPixelRatio: 0.002,
  });
});
