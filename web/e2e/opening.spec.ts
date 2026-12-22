import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const opening = "http://aurora-norte.localhost:5173/";
test("a nova Aurora mostra o próprio endereço sem herdar produtos da homônima", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 820 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const response = await page.goto(opening);
  expect(response?.status()).toBe(200);
  const html = await response?.text();
  expect(html).toContain("aurora-norte.localhost");
  expect(html).not.toContain("@example.test");
  expect(html).not.toContain("aurora-720.webp");
  await expect(page.getByRole("heading", { name: /^Aurora$/i })).toBeVisible();
  await expect(page.getByText("aurora-norte.localhost", { exact: true })).toBeVisible();
  await expect(page.getByText("Vitrine em preparação")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(violations.map((v) => v.id)).toEqual([]);
  await page.goto("/");
  await expect(page.locator("figcaption")).toContainText("Camisa titular");
  await expect(page.getByRole("img")).toBeVisible();
  await expect(page.getByText("Vitrine em preparação")).toHaveCount(0);
});
