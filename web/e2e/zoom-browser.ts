import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium, expect, type Page } from "@playwright/test";

// Only this disposable profile can change zoom, and only on the local central host.
const manifest = {
  manifest_version: 3,
  name: "Grade Onze · ensaio de ampliação",
  version: "1.0",
  host_permissions: ["http://central.localhost/*"],
  background: { service_worker: "zoom.js" },
};

const worker = `
globalThis.zoomReview = async () => {
  const [tab] = await chrome.tabs.query({ url: "http://central.localhost/*" });
  if (!tab?.id) throw new Error("Aba de moderação ausente");
  await chrome.tabs.setZoom(tab.id, 4);
  return chrome.tabs.getZoom(tab.id);
};
`;

export async function withZoomBrowser(
  run: (page: Page, zoom: () => Promise<void>) => Promise<void>,
) {
  const extension = await mkdtemp(join(tmpdir(), "grade-zoom-"));
  try {
    await writeFile(join(extension, "manifest.json"), JSON.stringify(manifest));
    await writeFile(join(extension, "zoom.js"), worker);
    const context = await chromium.launchPersistentContext("", {
      channel: "chromium",
      locale: "pt-BR",
      reducedMotion: "reduce",
      viewport: { width: 320, height: 850 },
      args: [
        "--window-size=1280,1000",
        "--disable-extensions-except=" + extension,
        "--load-extension=" + extension,
      ],
    });
    try {
      const page = context.pages()[0] ?? (await context.newPage());
      const control = context.serviceWorkers()[0] ?? (await context.waitForEvent("serviceworker"));
      await run(page, async () => {
        // Remove viewport emulation before measuring native desktop browser zoom.
        await page.setViewportSize({ width: 1280, height: 1000 });
        const session = await context.newCDPSession(page);
        await session.send("Emulation.clearDeviceMetricsOverride");
        // Keep the CDP session alive until the disposable profile closes.
        const width = () => page.evaluate(() => innerWidth);
        await expect.poll(width).toBe(1280);
        expect(await control.evaluate("globalThis.zoomReview()")).toBeCloseTo(4, 10);
        await expect.poll(width).toBe(320);
      });
    } finally {
      await context.close();
    }
  } finally {
    await rm(extension, { recursive: true, force: true });
  }
}
