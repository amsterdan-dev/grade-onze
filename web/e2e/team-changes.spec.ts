import { expect, test, type Page, type Request } from "@playwright/test";
import {
  addAuthenticator,
  checkChallenge,
  checkLayout,
  checkReplay,
  confirmIdentity,
} from "./team-support";

const host = "campeiras.localhost";
const store = "http://" + host + ":5173";
const owner = "campeiras@example.test";
const recipient = "ala@example.test";
const mobile = { viewport: { width: 320, height: 850 }, reducedMotion: "reduce" } as const;
const changeTrial = store + "/api/team-change-challenges";
const change = store + "/api/team-changes";

const decisions = {
  editar: ["Permitir edição", "Confirmar edição", "editor"],
  consultar: ["Retirar edição", "Confirmar somente leitura", "reader"],
  transferir: ["Transferir titularidade", "Confirmar transferência", "owner"],
} as const;

async function login(page: Page, email: string, password: string, isOwner: boolean) {
  await page.getByLabel("E-mail").fill(email);
  await page.getByLabel("Senha", { exact: true }).fill(password);
  const [access] = await Promise.all([
    page.waitForResponse(store + "/api/team-access"),
    page.getByRole("button", { name: "Entrar na loja" }).click(),
  ]);
  expect(access.status()).toBe(200);
  expect(((await access.json()) as { owner: boolean }).owner).toBe(isOwner);
  const manage = page.getByRole("button", { name: "Gerenciar equipe" });
  if (isOwner) await expect(manage).toBeVisible();
  else await expect(manage).toHaveCount(0);
}

async function requireLogin(page: Page) {
  const [session] = await Promise.all([
    page.waitForResponse(store + "/api/session"),
    page.reload(),
  ]);
  expect(session.status()).toBe(401);
  await expect(page.getByRole("button", { name: "Entrar na loja" })).toBeVisible();
}

async function cancelRemoval(page: Page) {
  let requests = 0;
  const count = (request: Request) => {
    if ([changeTrial, change].includes(request.url())) requests++;
  };
  page.on("request", count);
  const remove = page.getByRole("button", { name: "Remover da equipe" });
  await remove.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Revisar alteração" })).toBeFocused();
  for (const width of [360, 768, 1440, 320]) {
    await page.setViewportSize({ width, height: 850 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    const review = await page.getByRole("region", { name: "Gestão da equipe" }).ariaSnapshot();
    expect(review.includes(host) && review.includes(recipient)).toBe(true);
  }
  await page.getByLabel("Endereço da loja").fill("uniao-vale.localhost");
  await page.getByLabel("Senha atual").fill("exemplo");
  await expect(page.getByRole("button", { name: "Confirmar remoção" })).toBeDisabled();
  await checkLayout(page);
  await page.getByRole("button", { name: "Cancelar" }).press("Enter");
  await expect(page.getByRole("heading", { name: "Equipe da loja" })).toBeFocused();
  page.off("request", count);
  expect(requests).toBe(0);
}

async function decide(
  page: Page,
  password: string,
  action: keyof typeof decisions,
  seen: Set<string>,
) {
  const [button, confirm, access] = decisions[action];
  await page.bringToFront();
  await page.getByRole("button", { name: "Gerenciar equipe" }).click();
  if (action === "editar") {
    const key = await confirmIdentity(page, store, password, "register");
    await expect(page.getByRole("heading", { name: "Chave cadastrada" })).toBeFocused();
    seen.add(key.id).add(key.challenge);
  }
  const roster = await confirmIdentity(page, store, password, "verify");
  const member = roster.members.find((item) => item.email === recipient);
  if (!member?.preview) throw new Error("Falta a prévia da integrante");
  expect(member.role === (action === "consultar" ? "editor" : "viewer")).toBe(true);
  if (action === "editar") await cancelRemoval(page);

  await page.getByRole("button", { name: button }).click();
  await expect(page.getByRole("heading", { name: "Revisar alteração" })).toBeFocused();
  if (action === "transferir") await page.getByLabel("Endereço da loja").fill(host);
  const field = page.getByLabel("Senha atual");
  expect((await field.inputValue()) === "").toBe(true);
  await field.fill(password);
  const [issued, completed] = await Promise.all([
    page.waitForResponse(changeTrial),
    page.waitForResponse(change),
    page.getByRole("button", { name: confirm }).click(),
  ]);
  expect(issued.status()).toBe(200);
  expect(completed.status()).toBe(200);
  const proof = await checkChallenge(issued, "verify");
  for (const response of [issued, completed]) {
    const { intent } = response.request().postDataJSON() as {
      intent: { preview: string; host: string; recipient: string; action: string };
    };
    expect(
      intent.preview === member.preview &&
        intent.host === host &&
        intent.recipient === recipient &&
        intent.action === action,
    ).toBe(true);
  }
  const receipt = (await completed.json()) as { reference: string; access: string };
  expect(receipt.access === access).toBe(true);
  for (const value of [
    roster.id,
    roster.challenge,
    member.preview,
    proof.id,
    proof.challenge,
    receipt.reference,
  ]) {
    expect(Boolean(value) && !seen.has(value)).toBe(true);
    seen.add(value);
  }
  const transfer = action === "transferir";
  const title = transfer ? "Titularidade transferida" : "Alteração confirmada";
  await expect(page.getByRole("heading", { name: title })).toBeFocused();
  const displayed = await page.evaluate(
    (ref) => document.body.innerText.includes(ref),
    receipt.reference,
  );
  expect(displayed).toBe(true);
  await checkLayout(page);
  if (!transfer) {
    seen.add(await checkReplay(page, completed.request()));
    await page.getByRole("button", { name: "Fechar equipe" }).click();
    await expect(page.getByRole("button", { name: "Gerenciar equipe" })).toBeFocused();
  }
  expect(
    await page.evaluate(
      (values) => {
        const state = location.href + JSON.stringify(localStorage) + JSON.stringify(sessionStorage);
        return values.every((value) => !state.includes(value));
      },
      [owner, recipient, password, ...seen],
    ),
  ).toBe(true);
}

test.use(mobile);

test("a titular concede e retira a edição com provas independentes", async ({ page, browser }) => {
  const password = process.env.DEMO_PASSWORD;
  if (!password) throw new Error("Falta a senha descartável do teste");
  const member = await browser.newPage(mobile);
  const removeAuthenticator = await addAuthenticator(page);
  const seen = new Set<string>();
  try {
    await Promise.all([page.goto(store + "/painel"), member.goto(store + "/painel")]);
    await login(member, recipient, password, false);
    const reader = member.getByRole("heading", { name: "Somente leitura" });
    await expect(reader).toBeVisible();
    await login(page, owner, password, true);
    await decide(page, password, "editar", seen);
    await requireLogin(member);
    await login(member, recipient, password, false);
    const name = member.getByLabel("Nome público");
    const save = member.getByRole("button", { name: "Salvar nome" });
    await name.fill("Campeiras FC");
    await save.click();
    await expect(member.getByRole("status")).toContainText("Alteração confirmada");

    await decide(page, password, "consultar", seen);
    await name.fill("Nome sem permissão");
    const [denied] = await Promise.all([
      member.waitForResponse(store + "/api/store"),
      save.click(),
    ]);
    expect(denied.status()).toBe(401);
    const storefront = await member.request.get(store + "/api/storefront");
    expect(storefront.status()).toBe(200);
    expect(((await storefront.json()) as { name: string }).name === "Campeiras FC").toBe(true);
    await login(member, recipient, password, false);
    await expect(reader).toBeVisible();
    await expect(save).toHaveCount(0);

    await decide(page, password, "transferir", seen);
    await expect(page.getByRole("button", { name: "Entrar na loja" })).toBeVisible();
    expect(await page.evaluate(async () => (await fetch("/api/session")).status)).toBe(401);
    await requireLogin(member);
    await login(page, owner, password, false);
    await expect(page.getByRole("heading", { name: "Titularidade transferida" })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Somente leitura" })).toBeVisible();
    await login(member, recipient, password, true);
    await expect(reader).toBeVisible();
  } finally {
    await removeAuthenticator();
    await member.close();
  }
});
