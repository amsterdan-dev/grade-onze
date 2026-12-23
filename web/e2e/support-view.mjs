const origin = "http://central.localhost:5173";
const id = (n) => "11111111-2222-4333-8444-" + String(n).padStart(12, "0");

export async function supportSamples(page, agent, firstIncident = false) {
  const selected = {
    host: "aurora.localhost",
    store_id: id(1),
    store_name: "Aurora FC",
    number: 42,
    order_id: id(2),
    case_id: id(3),
    case_state: "open",
    topic: "return",
    security: firstIncident,
    accessible: true,
    access_until: agent ? "2027-06-05T14:05:00Z" : null,
  };
  const other = {
    ...selected,
    order_id: id(4),
    case_id: agent ? id(5) : null,
    topic: agent ? "defect" : null,
    case_state: agent ? "open" : null,
    number: agent ? 42 : 18,
    access_until: null,
    ...(agent && {
      host: "mare.localhost",
      store_name: "Maré",
      store_id: id(6),
      security: true,
      accessible: false,
    }),
  };
  const late = { ...selected, order_id: id(8), case_id: id(9), number: 27, topic: "payment" };
  const line = {
    id: id(10),
    title: "Camisa titular · Azul · M",
    quantity: 1,
    cancelled: 1,
    next_return_cents: null,
  };
  const piece = {
    id: id(11),
    title: "Camisa reserva · Branca · P",
    quantity: 1,
    cancelled: 0,
    next_return_cents: 3000,
  };
  const payment = {
    attempt_id: id(12),
    order_id: selected.order_id,
    status: "paid",
    total_cents: 10000,
    captured_cents: 10000,
    available_cents: 3000,
    disputed_cents: 0,
    excess_cents: 0,
    currency: "BRL",
    net_cents: 10000,
    refunded_cents: 0,
    pending_cents: 7000,
    adjustments: [
      {
        id: id(13),
        attempt_id: id(14),
        amount_cents: 7000,
        line_id: line.id,
        quantity: 1,
        reason: "cancel",
        status: "failed",
      },
    ],
  };
  const detail = {
    item: selected,
    lines: [line, piece],
    payment,
    charge_state: "closed",
    delivered: false,
    stars: null,
    history: [
      {
        at: "2027-06-04T18:03:00Z",
        action: "open",
        reference: id(3),
        note: "Preciso devolver a camisa azul. A branca ficou ótima.",
      },
      { at: "2027-06-05T13:58:00Z", action: "adjust", reference: id(13), note: null },
    ],
  };
  const waiting = {
    ...payment,
    adjustments: [],
    available_cents: 0,
    pending_cents: 0,
    captured_cents: 0,
    net_cents: 0,
    status: "pending",
  };
  const queue = { items: firstIncident ? [] : [selected, other, late] };
  if (firstIncident) {
    Object.assign(detail, { charge_state: "held", payment: waiting, history: [] });
    await page.route(origin + "/api/support/incident", (route) => {
      if (route.request().method() !== "POST") return route.abort();
      queue.items = [selected];
      return route.fulfill({ status: 202, json: selected });
    });
  }
  const responses = new Map([
    [
      "/api/support-session",
      {
        role: agent ? "agent" : "buyer",
        host: agent ? null : selected.host,
        csrf: "visual",
        expires_at: "2027-06-05T14:15:00Z",
      },
    ],
    ["/api/support", queue],
    ["/api/support/" + selected.store_id + "/" + selected.order_id, detail],
    [
      "/api/support/" + other.store_id + "/" + other.order_id,
      {
        ...detail,
        item: other,
        history: [],
        charge_state: "expiring",
        payment: { ...waiting, order_id: other.order_id },
      },
    ],
    [
      "/api/support/" + late.store_id + "/" + late.order_id,
      {
        ...detail,
        item: late,
        history: [],
        charge_state: "held",
        payment: { ...waiting, order_id: late.order_id },
      },
    ],
  ]);
  const latePath = "/api/support/" + late.store_id + "/" + late.order_id;
  const captured = {
    ...detail,
    item: late,
    history: [],
    lines: [{ ...line, cancelled: 0 }, piece],
    payment: {
      ...payment,
      order_id: late.order_id,
      status: "resolution",
      pending_cents: 10000,
      available_cents: 0,
      adjustments: [
        {
          id: id(15),
          attempt_id: id(16),
          reason: "undeliverable",
          amount_cents: 10000,
          line_id: null,
          quantity: 0,
          status: "queued",
        },
      ],
    },
  };
  let lateReads = 0;
  for (const [url, json] of responses) {
    await page.route(origin + url, (route) =>
      route.request().method() === "GET"
        ? route.fulfill({ json: url === latePath && lateReads++ > 0 ? captured : json })
        : route.abort(),
    );
  }
  await page.clock.setFixedTime(new Date("2027-06-05T14:00:00Z"));
  await page.goto(origin + "/atendimento");
}

export async function openSupport(page, number, host) {
  const label = new RegExp("^Abrir pedido\\s*#" + number + "\\b");
  await page.getByRole("button", { name: label }).filter({ hasText: host }).press("Enter");
}

export async function showSupport(page, width) {
  const agent = width > 600;
  await page.setViewportSize({ width, height: agent ? 1080 : 850 });
  await supportSamples(page, agent);
  await openSupport(page, 42, "aurora.localhost");
  await page.locator(".support-detail").waitFor({ timeout: 10000 });
  await page.mouse.move(0, 0);
  await page.evaluate(async () => {
    await document.fonts.ready;
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    window.scrollTo(0, 0);
  });
}
