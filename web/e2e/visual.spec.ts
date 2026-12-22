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
