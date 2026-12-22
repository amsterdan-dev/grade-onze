import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { addAuthenticator, checkChallenge, checkLayout, checkReplay } from "./team-support";
import { reviewListings } from "./listings";
import { withZoomBrowser } from "./zoom-browser";

const central = "http://central.localhost:5173";
const session = central + "/api/moderation-session";
const challenges = central + "/api/moderation-challenges";
const reviews = central + "/api/moderation-reviews";
const selected = "campo.localhost";
const neighbor = "campo-sul.localhost";
const label = "Suspender Campo FC · " + selected;
const operator = "operadora@example.test";

type Store = { host: string; name: string; id: string; revision: number };

async function checkStores(request: APIRequestContext, suspended: boolean) {
  for (const host of [selected, neighbor]) {
    const base = "http://" + host + ":5173";
    const closed = suspended && host === selected;
    const expected = closed ? 404 : 200;
    const [html, storefront, access] = await Promise.all([
      request.get(base + "/"),
      request.get(base + "/api/storefront"),
      request.get(base + "/api/session"),
    ]);
    expect([html.status(), storefront.status(), access.status()]).toEqual([
      expected,
      expected,
      expected,
    ]);
    if (closed) {
      expect((await html.text()).includes("Campo FC")).toBe(false);
    } else {
      expect((await html.text()).includes("Campo FC")).toBe(true);
      expect(((await storefront.json()) as { name: string }).name === "Campo FC").toBe(true);
      expect(((await access.json()) as { host: string }).host === host).toBe(true);
    }
  }
}

async function authorize(
  page: Page,
  seen: Set<string>,
  status: "registered" | "verified" | "suspended",
  target?: Store,
) {
  const [issued, completed] = await Promise.all([
    page.waitForResponse(challenges),
    page.waitForResponse(reviews),
    page.keyboard.press("Enter"),
  ]);
  expect(issued.status()).toBe(200);
  expect(completed.status()).toBe(200);
  const proof = await checkChallenge(issued, status === "registered" ? "register" : "verify");
  for (const value of [proof.id, proof.challenge]) {
    expect(seen.has(value)).toBe(false);
    seen.add(value);
  }
  for (const response of [issued, completed]) {
    const request = response.request();
    const csrf = await request.headerValue("x-csrf-token");
    if (!csrf) throw new Error("Falta a proteção da sessão central");
    seen.add(csrf);
    if (target) {
      const { intent } = request.postDataJSON() as { intent: { target: Store; reason: string } };
      expect(intent).toEqual({ target, reason: "commercial" });
    }
  }
  const result = (await completed.json()) as {
    status: string;
    stores: Store[];
    receipt: string | null;
  };
  expect(result.status === status).toBe(true);
  if (status === "suspended") {
    if (!result.receipt) throw new Error("Falta o recibo da suspensão");
    seen.add(result.receipt);
    await checkReplay(page, completed.request());
  } else {
    expect(result.receipt === null).toBe(true);
  }
  return result.stores;
}

async function openDirectory(page: Page, password: string, seen: Set<string>) {
  await page.getByLabel("E-mail").fill(operator);
  await page.getByLabel("Senha", { exact: true }).fill(password);
  const [login] = await Promise.all([
    page.waitForResponse(session),
    page.getByRole("button", { name: "Entrar na moderação" }).press("Enter"),
  ]);
  expect(login.status()).toBe(200);
  const key = page.getByRole("button", { name: "Usar chave de acesso" });
  await key.focus();
  expect((await authorize(page, seen, "registered")).length).toBe(0);
  await expect(page.getByRole("heading", { name: "Chave cadastrada" })).toBeFocused();
  await key.focus();
  const stores = await authorize(page, seen, "verified");
  await expect(page.getByRole("heading", { name: "Diretório de lojas" })).toBeFocused();
  const target = stores.find((store) => store.host === selected);
  const other = stores.find((store) => store.host === neighbor);
  if (!target || !other) throw new Error("Faltam as duas lojas da conferência");
  expect([target.name, other.name]).toEqual(["Campo FC", "Campo FC"]);
  expect(Boolean(target.id && other.id && target.id !== other.id)).toBe(true);
  const otherButton = page.getByRole("button", { name: "Suspender Campo FC · " + neighbor });
  await expect(otherButton).toBeVisible();
  await checkLayout(page);
  return target;
}

async function visibleFocus(control: Locator) {
  await expect(control).toBeFocused();
  await expect(control).toBeInViewport({ ratio: 1 });
  expect(
    await control.evaluate((node) => {
      const style = getComputedStyle(node);
      const box = node.getBoundingClientRect();
      const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
      return (
        node.matches(":focus-visible") &&
        style.outlineStyle !== "none" &&
        parseFloat(style.outlineWidth) > 0 &&
        node.contains(hit)
      );
    }),
  ).toBe(true);
}

async function openDialog(page: Page) {
  const trigger = page.getByRole("button", { name: label, exact: true });
  await trigger.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: label, exact: true });
  await expect(dialog).toHaveAccessibleDescription(/vitrine.*sessões.*vendas/i);
  await expect(dialog).toContainText("Campo FC");
  await expect(dialog).toContainText(selected);
  await expect(dialog).not.toContainText(neighbor);
  await expect(dialog.getByRole("radio", { name: "Segurança" })).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Confirmar suspensão" })).toBeDisabled();
  await visibleFocus(dialog.getByRole("button", { name: "Cancelar" }));
  expect(
    await dialog.evaluate((node) => {
      const box = node.getBoundingClientRect();
      return (
        innerWidth === 320 &&
        matchMedia("(prefers-reduced-motion: reduce)").matches &&
        node.scrollWidth <= node.clientWidth &&
        box.left >= 0 &&
        box.right <= innerWidth
      );
    }),
  ).toBe(true);
  await checkLayout(page);
  return { dialog, trigger };
}

async function reorder(page: Page) {
  // A background update changes the queue while the native dialog keeps it inert.
  const order = () =>
    page
      .locator('button[aria-label^="Suspender Campo FC · "]')
      .evaluateAll((buttons) => buttons.map((button) => button.getAttribute("aria-label")));
  const initial = await order();
  expect(initial).toHaveLength(2);
  await page
    .locator("button")
    .filter({ hasText: /^Inverter ordem$/ })
    .dispatchEvent("click");
  await expect.poll(order).toEqual(initial.reverse());
}

test("F6 e T4 preservam a loja escolhida com zoom real e mudança na ordem", async ({
  request,
  page: seller,
}) => {
  const password = process.env.MODERATOR_PASSWORD;
  const demo = process.env.DEMO_PASSWORD;
  if (!password || !demo) throw new Error("Faltam as credenciais descartáveis do teste");
  for (const host of [selected, neighbor]) {
    const base = "http://" + host + ":5173";
    const response = await request.post(base + "/api/session", {
      headers: { Origin: base },
      data: { email: "lia@example.test", password: demo },
    });
    expect(response.status()).toBe(200);
  }
  await checkStores(request, false);

  await withZoomBrowser(async (page, zoom) => {
    await page.goto(central + "/moderacao");
    const removeAuthenticator = await addAuthenticator(page);
    const seen = new Set<string>();
    const target = await openDirectory(page, password, seen);
    await reviewListings(page, seller, seen, demo);
    const first = await openDialog(page);
    await page.keyboard.press("Enter");
    await expect(first.dialog).not.toBeVisible();
    await visibleFocus(first.trigger);
    await checkStores(request, false);

    for (const width of [360, 768, 1440]) {
      await page.setViewportSize({ width, height: 850 });
      await checkLayout(page);
    }
    await zoom();
    const { dialog } = await openDialog(page);
    await expect(dialog.locator(".mod-host")).toBeInViewport({ ratio: 1 });
    await reorder(page);
    await expect(dialog).toHaveAccessibleName(label);
    await visibleFocus(dialog.getByRole("button", { name: "Cancelar" }));
    const commercial = dialog.getByRole("radio", { name: "Comercial" });
    await commercial.focus();
    await page.keyboard.press("Space");
    await expect(commercial).toBeChecked();
    await page.keyboard.press("Tab");
    await visibleFocus(dialog.getByRole("button", { name: "Cancelar" }));
    await page.keyboard.press("Tab");
    await visibleFocus(dialog.getByRole("button", { name: "Confirmar suspensão" }));
    await expect(dialog.locator(".mod-host")).toBeInViewport({ ratio: 1 });
    await authorize(page, seen, "suspended", target);
    await expect(page.getByRole("heading", { name: "Suspensão confirmada" })).toBeFocused();
    await checkStores(request, true);
    const [logout] = await Promise.all([
      page.waitForResponse(session),
      page.getByRole("button", { name: "Sair", exact: true }).press("Enter"),
    ]);
    expect(logout.status()).toBe(204);
    await expect(page.getByRole("button", { name: "Entrar na moderação" })).toBeVisible();
    expect(
      await page.evaluate(
        (privateValues) => {
          const state =
            location.href + JSON.stringify(localStorage) + JSON.stringify(sessionStorage);
          return privateValues.every((value) => !state.includes(value));
        },
        [operator, password, target.id, ...seen],
      ),
    ).toBe(true);
    // The isolated browser closes in a finally block even when the assertion fails.
    await removeAuthenticator();
  });
});
