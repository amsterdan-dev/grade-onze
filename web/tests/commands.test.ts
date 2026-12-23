import { expect, test } from "vite-plus/test";
import type { CampaignAction } from "../src/features/campaign-office/api/office";
import { PendingCommands } from "../src/features/campaign-office/model/commands";

const adjustment: CampaignAction = {
  action: "adjust",
  registration_id: "ana",
  amount_cents: 1000,
};

test("um abatimento sem resposta conserva a chave ao alternar campanhas e inscrições", () => {
  const visit = new PendingCommands();
  expect(visit.pending("A")).toBe(false);
  const first = visit.begin("A", adjustment);
  const neighbour = visit.begin("B", adjustment);
  const other = visit.begin("A", { ...adjustment, registration_id: "bia" });
  const cancel = visit.begin("A", { ...adjustment, line_id: "branca" });
  const smaller = visit.begin("A", { ...adjustment, amount_cents: 900 });
  expect(new Set([first, neighbour, other, cancel, smaller]).size).toBe(5);
  expect(visit.begin("A", { ...adjustment })).toBe(first);
  expect(visit.begin("B", adjustment)).toBe(neighbour);
  expect(visit.pending("A")).toBe(true);
  expect(visit.pending("B")).toBe(true);
});

test("resolver uma operação preserva as outras e permite um novo pedido igual", () => {
  const visit = new PendingCommands();
  const paid: CampaignAction = { action: "event", registration_id: "bia", event: "capture" };
  const refund = visit.begin("A", adjustment);
  const charge = visit.begin("A", paid);
  visit.done("B", adjustment);
  visit.done("A", { action: "close" });
  expect(visit.begin("A", adjustment)).toBe(refund);
  visit.done("A", adjustment);
  visit.done("A", adjustment);
  expect(visit.pending("A")).toBe(true);
  expect(visit.begin("A", paid)).toBe(charge);
  visit.done("A", paid);
  expect(visit.pending("A")).toBe(false);
  expect(visit.begin("A", adjustment)).not.toBe(refund);
});

test("a identidade segue o JSON da API com campos opcionais nulos omitidos", () => {
  const visit = new PendingCommands();
  const key = visit.begin("A", adjustment);
  const same: CampaignAction = {
    amount_cents: 1000,
    line_id: null,
    registration_id: "ana",
    action: "adjust",
  };
  expect(visit.begin("A", same)).toBe(key);
  visit.done("A", same);
  expect(visit.pending("A")).toBe(false);
});

test("reordenar preços da proposta mantém a chave, mudar uma condição exige outra", () => {
  const visit = new PendingCommands();
  const proposal = {
    art: { blue: "Listrada", white: "Clara" },
    captain_email: "ana@example.test",
    closes_at: "2027-01-08T15:30:00Z",
    exclusive: true,
    minimum: 10,
    model: "Orla 2027",
    prices: { blue: 10000, white: 11000 },
    profile: "shirts",
    team: "Atlético do Cais",
  } as const;
  const change: CampaignAction = { action: "revise", revision: 2, proposal };
  const key = visit.begin("A", change);
  const reordered = { ...proposal, prices: { white: 11000, blue: 10000 } };
  expect(visit.begin("A", { ...change, proposal: reordered })).toBe(key);
  expect(visit.begin("A", { ...change, revision: 3 })).not.toBe(key);
  expect(visit.begin("A", { ...change, proposal: { ...proposal, exclusive: false } })).not.toBe(
    key,
  );
});

test("a visita seguinte não recebe a operação nem a chave da anterior", () => {
  const first = new PendingCommands().begin("A", adjustment);
  const next = new PendingCommands();
  expect(next.pending("A")).toBe(false);
  expect(next.begin("A", adjustment)).not.toBe(first);
});
