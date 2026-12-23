import { showMarketplace } from "../e2e/marketplace-view.mjs";
import { showFulfillment } from "../e2e/fulfillment-view.mjs";
import { showSupport } from "../e2e/support-view.mjs";
import { showSettlements } from "../e2e/settlements-view.mjs";
import { showStatement } from "../e2e/order-view.mjs";
import { showWorkshop } from "../e2e/workshop-view.mjs";
import { showRoster } from "../e2e/roster-view.mjs";
import { showShop } from "../e2e/shop-view.mjs";
import { showVisitor, createShirt, openCatalog, reviewOffer } from "../e2e/catalog-view.mjs";
import { showConfirmation, showListingQueue, showHold } from "../e2e/moderation-view.mjs";
import { chromium } from "playwright";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { execFileSync } from "node:child_process";

const folder = await mkdtemp(join(tmpdir(), "grade-review-"));
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ reducedMotion: "reduce" });
  for (const [name, path, selector, store] of [
    ["contato", "/", ".verify-contact", "central"],
    ["cadastro", "/", ".intake form", "central"],
    ["preparacao", "/", ".opening", "aurora-norte"],
    ["vitrine", "/", "figure", "aurora"],
    ["convite", "/primeiro-acesso", ".enrollment form", "aurora-norte"],
    ["equipe", "/primeiro-acesso", ".enrollment form", "uniao-vale"],
    ["recuperar", "/recuperar-acesso", "#recovery-mail", "uniao-vale"],
    ["nova-senha", "/recuperar-acesso", "#invite-code", "uniao-vale"],
    ["moderacao", "/moderacao", "form", "central"],
    ["entrada", "/painel", "form", "aurora"],
    ["leitura", "/painel", ".viewer-access", "mare"],
    ["compra", "/", ".purchase-summary", "mare"],
    ["gestao", "/painel", ".team-sheet form", "uniao-vale"],
    ["suspensao", "/moderacao", ".mod-dialog", "central"],
    ["catalogo", "/painel", ".catalog-form", "aurora"],
    ["publicacao", "/painel", ".catalog-review", "aurora"],
    ["nova-camisa", "/painel", ".catalog-create", "aurora"],
    ["fila-catalogo", "/moderacao", ".listing-queue", "central"],
    ["retencao", "/moderacao", ".listing-dialog", "central"],
    ["retida", "/painel", ".catalog-held", "aurora"],
    ["visitante", "/", ".visitor", "aurora"],
    ["venda", "/loja", ".shop-selection", "aurora"],
    ["estampa", "/loja", ".shop-selection", "mare"],
    ["pedido", "/loja", ".sale-ticket", "aurora"],
    ["elenco", "/time", ".roster-form", "aurora"],
    ["goleira", "/time", ".roster-form", "mare"],
    ["extrato", "/loja", ".sale-ticket", "aurora"],
    ["atelie", "/time", ".art-reading", "aurora"],
    ["bancada", "/time", ".factory-queue", "mare"],
    ["expedicao", "/expedicao", ".dispatch", "aurora"],
    ["repasses", "/repasses", ".payout-board", "aurora"],
    ["atendimento", "/atendimento", ".support-detail", "central"],
    ["ocorrencia", "/atendimento", ".support-detail", "central"],
    ["colecoes", "/colecoes", ".market-results", "central"],
    ["camisas", "/colecoes", ".market-results", "central"],
  ]) {
    if (name === "colecoes") await showMarketplace(page, 1440);
    else if (name === "camisas") await showMarketplace(page, 320);
    else if (name === "expedicao") await showFulfillment(page, 320);
    else if (name === "repasses") await showSettlements(page, 1440);
    else if (name === "atendimento") await showSupport(page, 320);
    else if (name === "ocorrencia") await showSupport(page, 1440);
    else if (name === "suspensao") await showConfirmation(page);
    else if (name === "catalogo") await openCatalog(page);
    else if (name === "fila-catalogo") await showListingQueue(page);
    else if (name === "retencao") await showHold(page);
    else if (name === "retida") await openCatalog(page, true);
    else if (name === "visitante") await showVisitor(page, "ENSAIO-27");
    else if (name === "venda") await showShop(page, "aurora.localhost", 1440);
    else if (name === "estampa") await showShop(page, "mare.localhost", 320);
    else if (name === "pedido") await showStatement(page, 320);
    else if (name === "elenco") await showRoster(page, "aurora.localhost", 1440);
    else if (name === "goleira") await showRoster(page, "mare.localhost", 320);
    else if (name === "extrato") await showStatement(page, 1440);
    else if (name === "atelie") await showWorkshop(page, 1440, "captain");
    else if (name === "bancada") await showWorkshop(page, 320, "editor");
    else if (name === "nova-camisa") await createShirt(page);
    else if (name === "publicacao") await reviewOffer(page);
    else await page.goto("http://" + store + ".localhost:5173" + path);
    if (name === "equipe") await page.getByRole("radio", { name: "Equipe" }).check();
    if (name === "nova-senha")
      await page.getByRole("button", { name: "Já tenho o código" }).click();
    if (name === "contato") await page.getByRole("button", { name: "Já tenho protocolo" }).click();
    if (name === "compra") {
      await page.getByRole("radio", { name: "G", exact: true }).check();
      await page.getByRole("spinbutton", { name: "Quantidade" }).fill("2");
      await page.getByRole("button", { name: "Revisar compra de teste" }).click();
    }
    if (name === "leitura" || name === "gestao") {
      const password = process.env.DEMO_PASSWORD;
      if (!password) throw new Error("Falta a senha descartável do teste");
      await page
        .getByLabel("E-mail")
        .fill(name === "gestao" ? "vale@example.test" : "lia@example.test");
      await page.getByLabel("Senha").fill(password);
      await page.getByRole("button", { name: "Entrar na loja" }).click();
      if (name === "gestao") await page.getByRole("button", { name: "Gerenciar equipe" }).click();
    }
    await page.locator(selector).waitFor({ timeout: 10000 });
    const html = await page.evaluate(() => {
      const css = Array.from(document.styleSheets, (s) =>
        Array.from(s.cssRules, (r) => r.cssText).join("\n"),
      ).join("\n");
      const body = document.body.cloneNode(true);
      for (const element of body.querySelectorAll("script,style,link")) element.remove();
      return (
        '<!doctype html><html lang="pt-BR"><head><title>Grade Onze</title><style>' +
        css +
        "</style></head>" +
        body.outerHTML +
        "</html>"
      );
    });
    await writeFile(join(folder, name + ".html"), html);
  }
  execFileSync("node_modules/.bin/impeccable", ["detect", folder], { stdio: "inherit" });
} finally {
  await browser.close();
  await rm(folder, { force: true, recursive: true });
}
