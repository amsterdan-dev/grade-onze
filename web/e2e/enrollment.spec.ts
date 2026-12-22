import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { randomBytes } from "node:crypto";

for (const kind of ["titular", "equipe"] as const) {
  const team = kind === "equipe";
  const account = team ? "banco@example.test" : "norte@example.test";
  const host = team ? "uniao-vale.localhost" : "aurora-norte.localhost";
  const store = "http://" + host + ":5173";
  const enrollment = store + "/primeiro-acesso";
  test(kind + " aceita uma vez e entra apenas para consulta", async ({ page, request }) => {
    await page.setViewportSize({ width: 320, height: 850 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    const html = await (await request.get(enrollment)).text();
    expect(html).not.toContain(account);
    expect(html).not.toContain('name="password"');
    await page.goto(store + "/painel");
    await page.getByRole("link", { name: "Recebi um convite", exact: true }).click();
    await expect(page).toHaveURL(enrollment);
    await expect(page.getByRole("heading", { name: "Primeiro acesso" })).toBeVisible();
    await expect(page.getByText(host, { exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    if (team) {
      const input = page.getByLabel("Código do convite", { exact: true });
      await input.fill("incompleto");
      await page.getByRole("radio", { name: "Titular" }).press("ArrowRight");
      await expect(page.getByRole("radio", { name: "Equipe" })).toBeChecked();
      await expect(input).toHaveValue("");
      await expect(page.getByText(/convite de equipe/)).toBeVisible();
    } else {
      await expect(page.getByRole("radio", { name: "Titular" })).toBeChecked();
    }
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    expect(violations.map((v) => v.id)).toEqual([]);
    const letters = await request.get("http://mailpit:8025/api/v1/messages");
    const data = (await letters.json()) as {
      messages: { ID: string; To: { Address: string }[] }[];
    };
    const entry = data.messages.find((item) => item.To.some((to) => to.Address === account));
    if (!entry) throw new Error("Convite ausente");
    const message = await request.get("http://mailpit:8025/api/v1/message/" + entry.ID);
    const body = (await message.json()) as { Text: string };
    const code = body.Text.match(/^[A-Za-z0-9_-]{43}\r?$/m)?.[0]?.trim();
    if (!code) throw new Error("Código ausente");
    const password = randomBytes(24).toString("base64url");
    const secret = page.getByLabel("Código do convite", { exact: true });
    const first = page.getByLabel("Nova senha", { exact: true });
    const repeat = page.getByLabel("Repita a senha", { exact: true });
    await secret.fill(randomBytes(32).toString("base64url"));
    await first.fill(password);
    await repeat.fill(password + "x");
    await page.getByRole("button", { name: "Aceitar convite" }).click();
    await expect(repeat).toBeFocused();
    await repeat.fill(password);
    await page.getByRole("button", { name: "Aceitar convite" }).click();
    await expect(page.getByRole("alert")).toContainText("Convite inválido");
    await expect(secret).toBeFocused();
    await secret.fill(code);
    await first.fill(password);
    await repeat.fill(password);
    await page.getByRole("button", { name: "Aceitar convite" }).click();
    await expect(page.getByRole("heading", { name: "Convite aceito" })).toBeFocused();
    await expect(page.locator("form")).toHaveCount(0);
    expect(page.url() === enrollment).toBe(true);
    const clean = await page.evaluate(
      ([a, b]) => {
        const visible =
          document.body.innerHTML + JSON.stringify(localStorage) + JSON.stringify(sessionStorage);
        return !visible.includes(a) && !visible.includes(b);
      },
      [code, password] as const,
    );
    expect(clean).toBe(true);
    const replay = await request.post(
      store + (team ? "/api/team-enrollments" : "/api/owner-enrollments"),
      {
        headers: { Origin: store },
        data: { code, password },
      },
    );
    expect(replay.status()).toBe(422);
    await page.getByRole("link", { name: "Ir para a entrada" }).click();
    await page.getByLabel("E-mail").fill(account);
    await page.getByLabel("Senha").fill(password);
    await page.getByRole("button", { name: "Entrar na loja" }).click();
    await expect(page.getByRole("heading", { name: "Somente leitura" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Salvar nome" })).toHaveCount(0);
    await page.getByRole("button", { name: "Sair" }).click();
    await expect(page.getByRole("button", { name: "Entrar na loja" })).toBeVisible();
  });
}
