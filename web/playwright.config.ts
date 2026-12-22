import { defineConfig } from "@playwright/test";

const partition = process.env.GRADE_CI_PARTITION;
if (partition !== undefined && partition !== "ui" && partition !== "e2e") {
  throw new Error("Partição do navegador desconhecida");
}
const visual = "**/visual.spec.ts";

export default defineConfig({
  testDir: "./e2e",
  ...(partition === "ui" && { testMatch: visual }),
  ...(partition === "e2e" && { testIgnore: visual }),
  outputDir: "/tmp/playwright-results",
  workers: 1,
  reporter: "line",
  timeout: 45000,
  expect: { timeout: 10000 },
  use: {
    baseURL: "http://aurora.localhost:5173",
    viewport: { width: 1360, height: 810 },
    locale: "pt-BR",
    trace: "off",
    screenshot: "off",
    video: "off",
  },
});
