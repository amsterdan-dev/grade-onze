import { expect, type Page, type Request } from "@playwright/test";
import type { DisplayOffer, Listing, ListingReview } from "../src/api/generated/models";
import { checkChallenge, checkLayout, checkReplay } from "./team-support";

const central = "http://central.localhost:5173";
const challenges = central + "/api/listing-challenges";
const reviews = central + "/api/listing-reviews";
const host = "aurora.localhost";
const other = "mare.localhost";
const sku = "ORLA-27";
const hold = "Reter " + sku + " · " + host;
const release = "Liberar " + sku + " · " + host;

function button(page: Page, name: string) {
  return page.getByRole("button", { name, exact: true });
}

async function offer(page: Page, store: string) {
  const response = await page.request.get("http://" + store + ":5173/api/display-offer");
  expect(response.status()).toBe(200);
  return ((await response.json()) as DisplayOffer).offer;
}

async function confirm(page: Page, seen: Set<string>, label: string, releaseTarget?: Listing) {
  const [issued, completed] = await Promise.all([
    page.waitForResponse(challenges),
    page.waitForResponse(reviews),
    button(page, label).press("Enter"),
  ]);
  expect([issued.status(), completed.status()]).toEqual([200, 200]);
  const proof = await checkChallenge(issued, "verify");
  for (const value of [proof.id, proof.challenge]) {
    expect(seen.has(value)).toBe(false);
    seen.add(value);
  }
  const decision = releaseTarget
    ? { target: releaseTarget, action: "release", reason: "resolved" }
    : null;
  const query = issued.request().postDataJSON();
  expect(query).toEqual({ after: null, decision });
  expect(completed.request().postDataJSON().query).toEqual(query);
  for (const response of [issued, completed])
    expect(Boolean(await response.request().headerValue("x-csrf-token"))).toBe(true);
  const result = (await completed.json()) as ListingReview;
  if (releaseTarget) {
    if (!result.receipt) throw new Error("Falta o recibo de liberação");
    expect(result.receipt === proof.id).toBe(true);
    await checkReplay(page, completed.request());
  } else expect(result.receipt).toBeNull();
  return result.items;
}

async function loseHold(page: Page, seen: Set<string>, target: Listing) {
  const active = button(page, hold);
  await active.press("Enter");
  const dialog = page.getByRole("dialog", { name: hold });
  await expect(button(page, "Cancelar")).toBeFocused();
  await expect(dialog).toContainText(host);
  await expect(dialog).not.toContainText(other);
  await expect(dialog).toContainText(target.name);
  await expect(dialog).toContainText("revisão " + target.revision);
  await expect(dialog).toContainText(/R\$\s*149,90/);
  await expect(dialog).toContainText("P · M · G · GG");
  await expect(button(page, "Confirmar retenção")).toBeDisabled();
  expect(await dialog.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
  await checkLayout(page);
  await page.keyboard.press("Escape");
  await expect(active).toBeFocused();
  const attempts: Request[] = [];
  let retainedReceipt = "";
  await page.route(reviews, async (route) => {
    attempts.push(route.request());
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    const { receipt } = (await response.json()) as ListingReview;
    if (!receipt) throw new Error("Falta o recibo de retenção");
    retainedReceipt = receipt;
    await route.abort();
  });
  await active.press("Enter");
  await dialog.getByRole("radio", { name: "Descrição incorreta" }).press("Space");
  const [issued] = await Promise.all([
    page.waitForResponse(challenges),
    button(page, "Confirmar retenção").press("Enter"),
  ]);
  const proof = await checkChallenge(issued, "verify");
  for (const value of [proof.id, proof.challenge]) {
    expect(seen.has(value)).toBe(false);
    seen.add(value);
  }
  await expect(page.getByRole("alert")).toContainText("Consulte a fila");
  await expect(active).toHaveCount(0);
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  expect(attempts).toHaveLength(1);
  expect(retainedReceipt === proof.id).toBe(true);
  const query = { after: null, decision: { target, action: "hold", reason: "description" } };
  expect(issued.request().postDataJSON()).toEqual(query);
  expect(attempts[0]?.postDataJSON().query).toEqual(query);
  await page.unroute(reviews);
  return retainedReceipt;
}

export async function reviewListings(page: Page, seller: Page, seen: Set<string>, demo: string) {
  const neighbor = await offer(page, other);
  expect(neighbor).toMatchObject({ sku, unit_cents: 15990 });
  const items = await confirm(page, seen, "Moderar catálogo");
  const target = items.find((item) => item.store.host === host && item.sku === sku);
  if (!target || target.held) throw new Error("Falta a camisa da Aurora");
  await expect(button(page, "Reter " + sku + " · " + other)).toBeVisible();
  await checkLayout(page);
  const receipt = await loseHold(page, seen, target);
  const current = await confirm(page, seen, "Consultar fila");
  const held = current.find((item) => item.id === target.id && item.store.host === host);
  if (!held || !held.held || held.reason !== "description" || held.receipt !== receipt)
    throw new Error("A nova consulta não recuperou a retenção");
  expect(await offer(page, host)).toBeNull();
  expect(await offer(page, other)).toEqual(neighbor);

  await seller.goto("http://" + host + ":5173/painel");
  await seller.getByLabel("E-mail").fill("lia@example.test");
  await seller.getByLabel("Senha", { exact: true }).fill(demo);
  await button(seller, "Entrar na loja").click();
  await button(seller, "Gerenciar catálogo").click();
  await expect(
    seller.getByText("Publicação retida pela plataforma.", { exact: true }),
  ).toBeVisible();
  await expect(button(seller, "Revisar publicação")).toHaveCount(0);

  await page.bringToFront();
  await button(page, release).press("Enter");
  const dialog = page.getByRole("dialog", { name: release });
  await expect(dialog).toContainText("não republica");
  await expect(dialog).toContainText("Descrição incorreta");
  await dialog.getByRole("radio", { name: "Pendência resolvida" }).press("Space");
  const after = await confirm(page, seen, "Confirmar liberação", held);
  expect(after.some((item) => item.id === target.id && item.store.host === host)).toBe(false);
  await expect(page.getByRole("status")).toContainText("Liberação confirmada");
  expect(await offer(page, host)).toBeNull();
  expect(await offer(page, other)).toEqual(neighbor);

  await seller.reload();
  await button(seller, "Gerenciar catálogo").click();
  await button(seller, "Revisar publicação").click();
  await button(seller, "Confirmar publicação").click();
  await expect(seller.getByText("Oferta publicada.", { exact: true })).toBeVisible();
  expect(await offer(page, host)).toMatchObject({ sku, unit_cents: 14990 });
  await page.bringToFront();
  await button(page, "Voltar às lojas").press("Enter");
  await expect(page.getByRole("heading", { name: "Diretório de lojas" })).toBeFocused();
}
