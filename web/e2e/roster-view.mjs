// Only the authenticated athlete's information appears here. Team-mates are
// represented by shirt number and role, exactly as on a production read.
export async function showRoster(page, host, width) {
  const origin = "http://" + host + ":5173";
  const id = "00000000-0000-4000-8000-000000000101";
  const registration = "00000000-0000-4000-8000-000000000102";
  const kit = host === "mare.localhost";
  const team = kit ? "Cais do Norte" : "Atlético do Farol";
  const seatCount = kit ? 10 : 16;
  const campaign = {
    id,
    team,
    model: "Orla 2027",
    phase: "open",
    exclusive: true,
    profile: kit ? "kit" : "shirts",
    registration_id: registration,
    member_revision: 2,
    revision: 1,
    grid_revision: 4,
    editor: false,
    captain: false,
    invited: false,
    expired: false,
    blocked: false,
    ordered: false,
    history: [],
    invitations: [],
    receipts: [],
    minimum: 10,
    invitation_id: null,
    accepted_at: "2027-06-01T20:00:00Z",
    closes_at: "2027-07-09T22:30:00Z",
    prices: kit ? { kit: 19990 } : { blue: 10000, white: 11000 },
    art: kit ? { kit: "Arco do mar" } : { blue: "Listrada", white: "Clara" },
    counts: kit ? { kit: 9 } : { blue: 15, white: 9 },
    missing: kit ? { kit: 1 } : { blue: 0, white: 1 },
    sizes: kit
      ? { blue: { G: 9 }, green: {}, shorts: { G: 9 }, socks: { M: 9 } }
      : { blue: { M: 15 }, white: { P: 9 } },
    roster: Array.from({ length: seatCount }, (_, index) => ({
      number: index + 1,
      role: index === 0 ? "keeper" : "player",
      mine: index === (kit ? 0 : 9),
    })),
    available_numbers: [21, 22, 23, 24],
    choice: kit
      ? { role: "keeper", name: "LIA", number: 1, sizes: { kit: "G", shorts: "M", socks: "P" } }
      : { role: "player", name: "ANA", number: 10, sizes: { blue: "M", white: "P" } },
  };
  const replies = new Map([
    ["/api/session", { host, role: "viewer", csrf: "visual" }],
    [
      "/api/campaigns",
      {
        editor: false,
        items: [
          { id, team, registration_id: registration },
          {
            id: "00000000-0000-4000-8000-000000000103",
            team: "Pé na Areia",
            registration_id: null,
          },
        ],
      },
    ],
    ["/api/campaigns/" + id, campaign],
  ]);
  for (const [path, json] of replies) {
    await page.route(origin + path, (route) =>
      route.request().method() === "GET" ? route.fulfill({ json }) : route.abort(),
    );
  }
  await page.clock.setFixedTime(new Date("2027-06-05T14:00:00Z"));
  await page.setViewportSize({ width, height: width === 320 ? 850 : 1080 });
  await page.goto(origin + "/time?campanha=" + id);
  await page.locator(".roster-form").waitFor();
  await page.locator(".roster-pitch [data-mine=true]").waitFor();
  await page.evaluate(async () => {
    await Promise.all(Array.from(document.querySelectorAll(".roster img"), (img) => img.decode()));
    await document.fonts.ready;
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    window.scrollTo(0, 0);
  });
}
