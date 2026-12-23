import { expect, test, type Page } from "@playwright/test";

async function withDelayedTitleFont<T>(page: Page, url: string, read: () => Promise<T>) {
  const font = /barlow-condensed[^/]*\.woff2/;
  const { promise, resolve } = Promise.withResolvers<void>();
  await page.route(font, async (route) => {
    await promise;
    await route.continue();
  });
  let before: T;
  try {
    await Promise.all([
      page.waitForRequest(font),
      page.goto(url, { waitUntil: "domcontentloaded" }),
    ]);
    await page.evaluate(() => document.fonts.load('500 16px "DM Sans Variable"'));
    expect(await page.evaluate(() => document.fonts.check('800 64px "Barlow Condensed"'))).toBe(
      false,
    );
    before = await read();
  } finally {
    resolve();
  }
  await page.evaluate(() => document.fonts.ready);
  expect(await page.evaluate(() => document.fonts.check('800 64px "Barlow Condensed"'))).toBe(true);
  return [before, await read()] as const;
}

for (const width of [390, 400, 1440]) {
  test(`Vitrine · preço e compra preservam a posição a ${width} px com a fonte atrasada`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: width < 500 ? 850 : 1080 });
    const [before, after] = await withDelayedTitleFont(page, "/", async () => {
      await page.getByRole("button", { name: "Minhas compras de teste" }).waitFor();
      return page.locator(".offer-price strong").evaluate((price) => {
        const form = document.querySelector(".purchase");
        if (!form) throw new Error("Faltou o formulário de compra");
        const { x, y } = price.getBoundingClientRect();
        return { x, y, form: form.getBoundingClientRect().top };
      });
    });
    expect(Math.abs(after.form - before.form)).toBeLessThanOrEqual(2);
    expect(Math.abs(after.y - before.y)).toBeLessThanOrEqual(2);
    expect(Math.abs(after.x - before.x)).toBeLessThanOrEqual(12);
  });
}

test("Coleções · a busca não salta quando o título termina de carregar", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1080 });
  const [before, after] = await withDelayedTitleFont(
    page,
    "http://central.localhost:5173/colecoes",
    () =>
      page
        .getByRole("searchbox", { name: "Buscar camisas" })
        .evaluate((box) => box.getBoundingClientRect().top),
  );
  expect(Math.abs(after - before)).toBeLessThanOrEqual(2);
});
