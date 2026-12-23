import { showMarketplace } from "./marketplace-view.mjs";
import { showFulfillment } from "./fulfillment-view.mjs";
import { showSupport } from "./support-view.mjs";
import { showSettlements } from "./settlements-view.mjs";
import { showStatement } from "./order-view.mjs";
import { showWorkshop } from "./workshop-view.mjs";
import { showRoster } from "./roster-view.mjs";
import { showShop } from "./shop-view.mjs";
import { showVisitor, createShirt, openCatalog, reviewOffer } from "./catalog-view.mjs";
import { showConfirmation, showListingQueue, showHold } from "./moderation-view.mjs";
import { test, expect } from "@playwright/test";

test.use({ reducedMotion: "reduce" });

test("a vitrine e a entrada preservam a hierarquia visual", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Aurora", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Minhas compras de teste" })).toBeEnabled();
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

test("a moderação distingue as homônimas no diálogo a 320 px", async ({ page }) => {
  const dialog = await showConfirmation(page);
  await expect(dialog.getByRole("button", { name: "Cancelar" })).toBeFocused();
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("moderacao-suspensao-320.png", {
    animations: "disabled",
    maxDiffPixelRatio: 0.002,
  });

  // A delayed reply may have committed. Escape must not imply a rollback.
  const delayed = Promise.withResolvers<void>();
  await page.route("**/api/moderation-reviews", async (route) => {
    await delayed.promise;
    await route.abort();
  });
  await dialog.getByRole("radio", { name: "Segurança" }).check();
  try {
    await Promise.all([
      page.waitForRequest("**/api/moderation-reviews"),
      dialog.getByRole("button", { name: "Confirmar suspensão" }).click(),
    ]);
    await expect(dialog.getByRole("button", { name: "Interromper espera" })).toBeEnabled();
    await page.keyboard.press("Escape");
    await expect(dialog).not.toBeVisible();
    await expect(page.getByRole("alert")).toContainText("Consulte a fila");
    await expect(page.getByRole("heading", { name: "Confirme sua identidade" })).toBeFocused();
  } finally {
    delayed.resolve();
  }
});

test("a oferta da Maré e a revisão da compra exibem o preço da loja", async ({ page }) => {
  const host = "mare.localhost";
  const store = "http://" + host + ":5173";
  await page.route(store + "/api/session", (route) =>
    route.fulfill({ json: { host, role: "viewer", csrf: "visual" } }),
  );
  await page.route(store + "/api/demo-purchases", (route) => route.abort());
  await page.goto(store + "/");
  await page.getByRole("radio", { name: "G", exact: true }).check();
  await page.getByRole("spinbutton", { name: "Quantidade" }).fill("2");
  await expect(page.getByText(/Total R\$\s*319,80/)).toBeVisible();
  await page.getByRole("img").evaluate(async (element) => {
    if (element instanceof HTMLImageElement) await element.decode();
  });
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("oferta-mare.png", {
    animations: "disabled",
    fullPage: true,
    maxDiffPixelRatio: 0.002,
  });
  await page.setViewportSize({ width: 320, height: 850 });
  await page.getByRole("button", { name: "Revisar compra de teste" }).press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading", { name: "Confira sua compra" })).toBeFocused();
  await expect(dialog).toContainText(/R\$\s*319,80/);
  await page.mouse.move(0, 0);
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("compra-revisao-320.png", {
    animations: "disabled",
    maxDiffPixelRatio: 0.002,
  });
});

test("a oferta publicada e o rascunho ficam distintos até a revisão", async ({ page }) => {
  await openCatalog(page);
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("Preço em reais")).toHaveValue("175,50");
  await expect(dialog).toContainText(/R\$\s*149,90/);
  await page.evaluate(() => document.fonts.ready);
  const options = { animations: "disabled", maxDiffPixelRatio: 0.002 } as const;
  await expect(page).toHaveScreenshot("catalogo-aurora.png", options);
  await reviewOffer(page);
  await expect(dialog).toContainText("aurora.localhost");
  await expect(dialog).toContainText(/R\$\s*149,90/);
  await expect(dialog).toContainText(/R\$\s*175,50/);
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("publicar-320.png", options);
});

test("a grade da nova camisa fica legível a 320 px", async ({ page }) => {
  await createShirt(page);
  await expect(page.getByRole("button", { name: "Criar rascunho" })).toBeEnabled();
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("nova-camisa-320.png", {
    animations: "disabled",
    maxDiffPixelRatio: 0.002,
  });
});

test("a visitante exibe o próprio preço, código e grade", async ({ page }) => {
  await showVisitor(page, "VISUAL-27");
  await expect(page.getByRole("radio")).toHaveCount(2);
  const options = { fullPage: true, animations: "disabled", maxDiffPixelRatio: 0.002 } as const;
  await expect(page).toHaveScreenshot("visitante.png", options);
  await page.setViewportSize({ width: 320, height: 850 });
  await expect(page).toHaveScreenshot("visitante-320.png", options);
});

test("a fila de catálogo distingue lojas com o mesmo SKU", async ({ page }) => {
  await showListingQueue(page);
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("fila-catalogo-1440.png", {
    fullPage: true,
    animations: "disabled",
    maxDiffPixelRatio: 0.002,
  });
});

test("a retenção da oferta preserva o foco e o contexto a 320 px", async ({ page }) => {
  const dialog = await showHold(page);
  await expect(dialog.getByRole("button", { name: "Cancelar" })).toBeFocused();
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("retencao-320.png", {
    animations: "disabled",
    maxDiffPixelRatio: 0.002,
  });
  await page.keyboard.press("Escape");
  await expect(
    page.getByRole("button", { name: "Reter ORLA-27 · aurora.localhost" }),
  ).toBeFocused();
});

test("a oferta retida mantém o rascunho privado a 320 px", async ({ page }) => {
  await openCatalog(page, true);
  await expect(page.getByRole("button", { name: "Revisar publicação" })).toHaveCount(0);
  await page.evaluate(() => document.fonts.ready);
  await expect(page).toHaveScreenshot("retida-320.png", {
    fullPage: true,
    animations: "disabled",
    maxDiffPixelRatio: 0.002,
  });
});

for (const preference of ["no-preference", "reduce"] as const) {
  test("vitrine e dois painéis com movimento " + preference, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: preference });
    await page.goto("/");
    await expect(page.getByRole("button", { name: "Minhas compras de teste" })).toBeEnabled();
    const shirt = page.getByRole("img");
    await shirt.hover();
    const scale = () =>
      shirt.evaluate((image) => new DOMMatrix(getComputedStyle(image).transform).a);
    if (preference === "reduce") expect(await scale()).toBe(1);
    else await expect.poll(scale).toBeGreaterThan(1);

    await openCatalog(page, true);
    await expect(page.locator("#catalog-title")).toBeFocused();
    await expect(page.locator(".catalog-sheet > div")).toHaveCSS("transform", "none");
    const dialog = await showHold(page);
    await expect(dialog.getByRole("button", { name: "Cancelar" })).toBeFocused();
    await expect(dialog.locator("form")).toHaveCSS("transform", "none");
    expect(await dialog.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
  });
}

for (const width of [320, 1440]) {
  for (const role of ["captain", "editor"] as const) {
    const atelier = role === "captain";
    test(
      "ateliê e bancada em " + width + " px · " + (atelier ? "capitã" : "editora"),
      async ({ page }) => {
        await showWorkshop(page, width, role);
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
          true,
        );
        const panel = page.getByRole("region", {
          name: atelier ? "Provas de arte" : "Bancada de produção",
          exact: true,
        });
        if (atelier) {
          await expect(
            panel.getByRole("checkbox", { name: "Conferi a camisa azul" }),
          ).toBeChecked();
          await expect(panel.getByRole("button", { name: "Aprovar conjunto" })).toBeDisabled();
        } else {
          await expect(panel.getByRole("button", { name: /Iniciar corte/ })).toHaveCount(3);
        }
        await expect(panel).toHaveScreenshot((atelier ? "atelie-" : "bancada-") + width + ".png", {
          animations: "disabled",
          maxDiffPixelRatio: 0.002,
        });
      },
    );
  }
  test("elenco de uniformes em " + width + " px", async ({ page }) => {
    await showRoster(page, width === 320 ? "mare.localhost" : "aurora.localhost", width);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await expect(page).toHaveScreenshot("elenco-" + width + ".png", {
      fullPage: true,
      animations: "disabled",
      maxDiffPixelRatio: 0.002,
    });
  });
  test("venda direta e estampa em " + width + " px", async ({ page }) => {
    await showShop(page, width === 320 ? "mare.localhost" : "aurora.localhost", width);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await expect(page).toHaveScreenshot("venda-direta-" + width + ".png", {
      fullPage: true,
      animations: "disabled",
      maxDiffPixelRatio: 0.002,
    });
  });
  test("extrato da venda direta em " + width + " px", async ({ page }) => {
    await showStatement(page, width);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await expect(page).toHaveScreenshot("extrato-" + width + ".png", {
      fullPage: true,
      animations: "disabled",
      maxDiffPixelRatio: 0.002,
    });
  });
}

for (const [name, open] of [
  ["expedicao", showFulfillment],
  ["atendimento", showSupport],
  ["repasses", showSettlements],
] as const) {
  for (const width of [320, 1440] as const) {
    test("pós-venda · " + name + " em " + width + " px", async ({ page }) => {
      await open(page, width);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
        true,
      );
      await expect(page).toHaveScreenshot(name + "-" + width + ".png", {
        fullPage: true,
        animations: "disabled",
        maxDiffPixelRatio: 0.002,
      });
    });
  }
}

for (const width of [320, 1440]) {
  test("coleções públicas em " + width + " px", async ({ page }) => {
    await showMarketplace(page, width);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await expect(page).toHaveScreenshot("colecoes-" + width + ".png", {
      animations: "disabled",
      fullPage: true,
      maxDiffPixelRatio: 0.002,
    });
  });
}
