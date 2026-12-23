const id = "842edf6a-f525-4456-9c5b-a6e588e1bc77";
const shipment = "ccb36a63-1507-44f4-ab49-a2f2c60c24df";
const pieces = [
  ["blue", "M", "received"],
  ["shorts", "G", "missing"],
  ["socks", "P", "received"],
].map(([component, size, state], i) => ({
  id: "b102399e-d153-4304-a0e2-129b93c73cb" + i,
  order_id: "b902399e-d153-4304-a0e2-129b93c73cb8",
  line: "5ecb43bb-52cf-440e-b4c3-623c5ec69438",
  unit: 1,
  component,
  size,
  state,
  allowed: true,
  source: null,
  shipment,
  name: "ANA 10",
  factory_id: "75bc3240-a2bf-4021-bc08-d338bea72219",
  origin: 1,
  factory_revision: 1,
  proof_id: "71ca0d81-9744-4544-a21d-284cd0fca210",
  art_revision: 3,
}));
const events = ["check", "ship", "receive", "missing"].map((action, i) => ({
  action,
  revision: i + 1,
  at: "2027-06-0" + (i + 1) + "T14:08:00Z",
  shipment: i === 1 || i === 2 ? shipment : null,
  proof: i === 1 ? "AR-2027.048" : null,
  actor: "b713487e-3034-4304-a0e2-129b93c73fb8",
  reason: i === 3 ? "O calção não chegou no pacote." : null,
  cents: null,
  pieces: pieces.filter((_, n) => i < 2 || (i === 2 ? n !== 1 : n === 1)).map((piece) => piece.id),
}));
export async function showFulfillment(page, width) {
  const host = width === 320 ? "mare.localhost" : "aurora.localhost";
  const origin = "http://" + host + ":5173";
  await page.setViewportSize({ width, height: width === 320 ? 850 : 1080 });
  for (const [path, json] of Object.entries({
    "/api/session": { host, role: "editor", csrf: "visual" },
    ["/api/fulfillment/campaign/" + id]: {
      revision: 4,
      delivery: "choice",
      editor: true,
      pieces,
      events,
    },
  }))
    await page.route(origin + path, (route) =>
      route.request().method() === "GET" ? route.fulfill({ json }) : route.abort(),
    );
  await page.goto(origin + "/expedicao?kind=campaign&id=" + id);
  await page.getByRole("checkbox", { name: /Calção/ }).check();
  await page.getByRole("button", { name: "Abrir reposição" }).waitFor();
  await page.mouse.move(0, 0);
  await page.evaluate(async () => {
    await document.fonts.ready;
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    window.scrollTo(0, 0);
  });
}
