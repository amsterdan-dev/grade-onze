import { readFileSync } from "node:fs";

// The four panels come from artwork.domain.render.panel. The workflow tests
// exercise fresh images, revisions and ETags from the API in artwork.spec.ts.
const panels = JSON.parse(readFileSync(new URL("./atelier-panels.json", import.meta.url), "utf8"));
const proofIds = {
  blue: "71ca0d81-9744-4544-a21d-284cd0fca210",
  white: "4f6b2c30-c627-4978-8c58-79b6e17c840d",
};
const id = "842edf6a-f525-4456-9c5b-a6e588e1bc77";
const grid = 5;
const start = "2027-06-08T15:00:00Z";
const team = "Atlético do Farol";
const titles = { blue: "Mar aberto", white: "Espuma" };

function atelier(view) {
  const proofs = ["blue", "white"].map((group) => {
    const identity = proofIds[group];
    return {
      id: identity,
      group,
      revision: 3,
      grid_revision: grid,
      title: titles[group],
      sponsor: "Farol",
      approved: view.editor,
      author_is_captain: false,
      ...panels[group],
      description:
        titles[group] +
        ". Prova " +
        identity +
        ", arte 3, grade 5. " +
        view.counts[group] +
        " unidades. Camisa " +
        (group === "blue" ? "azul" : "branca") +
        ", gola e punhos contrastantes, faixa diagonal discreta. Frente com o patrocinador Farol ao centro. Costas com NOME sobre o número 10 como amostra. A estampa final segue a inscrição.",
      description_revision: 3,
      description_grid_revision: grid,
      description_proof_id: identity,
      description_sponsor: "Farol",
    };
  });
  return {
    campaign_id: id,
    grid_revision: grid,
    policy: "joint",
    released: view.editor,
    order_revision: view.editor ? 1 : 0,
    counts: view.counts,
    sizes: view.sizes,
    proofs,
  };
}

function bench() {
  const pieces = [
    ["ANA", 10, "blue", "M"],
    ["BIA", 8, "white", "G"],
    ["LU", 1, "blue", "P"],
  ].map(([name, number, group, size], index) => ({
    id: "b102399e-d153-4304-a0e2-129b93c73cb" + index,
    line: "5ecb43bb-52cf-440e-b4c3-623c5ec6943" + index,
    state: "pending",
    required: true,
    name,
    number,
    group,
    size,
    component: group,
    sponsor: "Farol",
    art_revision: 3,
    origin: 1,
    source: null,
    proof_id: proofIds[group],
  }));
  return {
    campaign_id: id,
    grid_revision: grid,
    order_id: "75bc3240-a2bf-4021-bc08-d338bea72219",
    revision: 1,
    state: "authorized",
    ready: true,
    blockers: [],
    pieces,
    capacity: {
      units: 3,
      hours: 1,
      start,
      materials: { blue: 2, white: 1 },
      stock: { blue: 498, white: 499 },
      remaining: { [start]: 7 },
    },
    events: [
      {
        action: "release",
        actor: "Editora",
        at: "2027-06-05T12:50:00Z",
        revision: 1,
        pieces: pieces.map((p) => p.id),
        cents: 0,
        reason: "",
      },
    ],
  };
}

export async function showWorkshop(page, width, role) {
  const editor = role === "editor";
  const host = width === 320 ? "mare.localhost" : "aurora.localhost";
  const origin = "http://" + host + ":5173";
  const item = {
    id,
    team,
    registration_id: editor ? null : "523f3467-a5fd-4177-b362-3951c55af1ad",
  };
  const view = {
    ...item,
    model: "Orla 2027",
    phase: "review",
    in_production: editor,
    editor,
    captain: !editor,
    ordered: !editor,
    expired: true,
    blocked: false,
    profile: "shirts",
    exclusive: true,
    member_revision: 2,
    revision: 1,
    grid_revision: grid,
    art_policy: "joint",
    art: titles,
    invited: false,
    history: [],
    invitations: [],
    receipts: [],
    invitation_id: null,
    minimum: editor ? 1 : 10,
    accepted_at: "2027-05-20T14:00:00Z",
    closes_at: "2027-06-04T21:00:00Z",
    prices: { blue: 10000, white: 11000 },
    counts: editor ? { blue: 2, white: 1 } : { blue: 15, white: 10 },
    missing: { blue: 0, white: 0 },
    sizes: editor
      ? { blue: { P: 1, M: 1 }, white: { G: 1 } }
      : { blue: { P: 3, M: 6, G: 4, GG: 2 }, white: { P: 2, M: 4, G: 3, GG: 1 } },
    roster: Array.from({ length: editor ? 3 : 15 }, (_, i) => ({
      number: i + 1,
      role: "player",
      mine: !editor && i === 9,
    })),
    choice: editor
      ? null
      : { role: "player", name: "ANA", number: 10, sizes: { blue: "M", white: "G" } },
    available_numbers: [],
  };
  const path = "/api/campaigns/" + id;
  const routes = new Map([
    ["/api/session", { host, role: editor ? "editor" : "viewer", csrf: "visual" }],
    ["/api/campaigns", { editor, items: [item] }],
    [path, view],
    [path + "/artwork", atelier(view)],
  ]);
  if (editor) routes.set(path + "/factory", bench());
  for (const [url, json] of routes) {
    await page.route(origin + url, (route) =>
      route.request().method() === "GET"
        ? route.fulfill({
            json,
            headers: url.endsWith("/artwork") ? { ETag: '"art-fixture-3"' } : {},
          })
        : route.abort(),
    );
  }
  await page.clock.setFixedTime(new Date("2027-06-05T14:00:00Z"));
  await page.setViewportSize({ width, height: width === 320 ? 850 : 1080 });
  await page.goto(origin + "/time?campanha=" + id);
  await page.locator(".art-cut img[data-ready=true]").nth(3).waitFor({ timeout: 10000 });
  if (editor) {
    await page.locator(".factory-queue li[data-piece]").nth(2).waitFor({ timeout: 10000 });
  } else {
    await page.getByRole("checkbox", { name: "Conferi a camisa azul" }).check();
    await page.getByRole("button", { name: "Ver descrição da camisa branca" }).press("Enter");
    await page.locator(".art-reading").waitFor({ timeout: 10000 });
  }
  await page.mouse.move(0, 0);
  await page.evaluate(async () => {
    await document.fonts.ready;
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    window.scrollTo(0, 0);
  });
}
