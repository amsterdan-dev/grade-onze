import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, type Request, type Response } from "@playwright/test";

export async function checkLayout(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(violations.map((violation) => violation.id)).toEqual([]);
}

export async function addAuthenticator(page: Page) {
  const device = await page.context().newCDPSession(page);
  await device.send("WebAuthn.enable");
  const { authenticatorId } = await device.send("WebAuthn.addVirtualAuthenticator", {
    options: {
      protocol: "ctap2",
      transport: "internal",
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
      automaticPresenceSimulation: true,
    },
  });
  return async () => {
    await device.send("WebAuthn.removeVirtualAuthenticator", { authenticatorId });
    await device.detach();
  };
}

export async function checkChallenge(issued: Response, mode: "register" | "verify") {
  const {
    options,
    id,
    mode: action,
  } = (await issued.json()) as {
    mode: string;
    id: string;
    options: {
      challenge: string;
      userVerification?: string;
      authenticatorSelection?: { userVerification?: string };
    };
  };
  expect(action === mode).toBe(true);
  expect(Boolean(id && options.challenge)).toBe(true);
  const verification =
    mode === "register"
      ? options.authenticatorSelection?.userVerification
      : options.userVerification;
  expect(verification === "required").toBe(true);
  return { challenge: options.challenge, id };
}

export async function confirmIdentity(
  page: Page,
  store: string,
  password: string,
  mode: "register" | "verify",
) {
  await page.getByLabel("Senha atual", { exact: true }).fill(password);
  const [issued, completed] = await Promise.all([
    page.waitForResponse(store + "/api/team-challenges"),
    page.waitForResponse(store + "/api/team-roster"),
    page.getByRole("button", { name: "Confirmar identidade" }).click(),
  ]);
  expect(issued.status()).toBe(200);
  expect(completed.status()).toBe(200);
  const challenge = await checkChallenge(issued, mode);
  const result = (await completed.json()) as {
    status: string;
    members: { email: string; role: string; preview: string }[];
  };
  if (mode === "register") {
    expect(result.status === "registered" && result.members.length === 0).toBe(true);
  } else {
    expect(result.status === "verified").toBe(true);
  }
  return { ...challenge, request: completed.request(), members: result.members };
}

export async function checkReplay(page: Page, request: Request) {
  const body = request.postData();
  const csrf = await request.headerValue("x-csrf-token");
  if (!body || !csrf) throw new Error("A confirmação não incluiu ambos os campos obrigatórios");
  const path = new URL(request.url()).pathname;
  const status = await page.evaluate(
    async ({ body, csrf, path }) => {
      const response = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body,
      });
      return response.status;
    },
    { body, csrf, path },
  );
  expect(status).toBe(403);
  return csrf;
}
