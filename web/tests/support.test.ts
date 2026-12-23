import { expect, test } from "vite-plus/test";
import {
  adjustment,
  authorized,
  chargeMessage,
  checkAccess,
  canResolve,
  incidentAddress,
  lock,
  remaining,
  sameOrder,
  steps,
} from "../src/features/support/model/case";

const target = {
  number: 42,
  store_id: "store-a",
  host: "aurora.localhost",
  order_id: "order",
  case_id: "ticket-a",
  accessible: true,
  security: false,
  access_until: "2028-01-01T10:05:00Z",
};
const now = Date.parse("2028-01-01T10:00:00Z");

test("B4 · nem o número nem o id avulso identifica uma compra em outra loja", () => {
  expect(sameOrder(target, { ...target })).toBe(true);
  for (const change of [
    { number: 43 },
    { host: "mare.localhost" },
    { store_id: "store-b" },
    { order_id: "outro" },
  ])
    expect(sameOrder(target, { ...target, ...change })).toBe(false);
});

test("B4 · autorização tem prazo estrito e não transita entre ocorrências", () => {
  expect(authorized("agent", target, now)).toBe(true);
  expect(authorized("agent", target, now + 300000)).toBe(false);
  for (const change of [
    { case_id: null },
    { access_until: null },
    { access_until: "?" },
    { accessible: false },
  ])
    expect(authorized("agent", { ...target, ...change }, now)).toBe(false);
  expect(authorized("buyer", { ...target, security: true }, now)).toBe(false);
  expect(authorized("buyer", { ...target, access_until: null }, now)).toBe(true);
});

test("B4 · verificação independente antes da reautenticação em incidente de segurança", () => {
  expect(checkAccess(target, "Conferir estorno", false)).toBe(true);
  expect(checkAccess(target, "       R    ", true)).toBe(false);
  expect(checkAccess({ ...target, security: true }, "Conferir estorno", false)).toBe(false);
  expect(checkAccess({ ...target, security: true }, "Conferir estorno", true)).toBe(true);
});

test("D2 · sem nova cobrança em retenção, expiração incerta ou captura sem entrega", () => {
  expect(chargeMessage("held", "pending")).toContain("retida");
  expect(chargeMessage("expiring", "pending")).toContain("expiração");
  expect(chargeMessage("closed", "resolution")).toContain("entrega");
  expect(chargeMessage("expiring", "resolution")).toContain("entrega");
});

test("D1 · cancelamento depende de quantidade e saldo sem recalcular o rateio do servidor", () => {
  const line = { id: "branca", quantity: 1, cancelled: 0, next_return_cents: 7000 };
  expect(adjustment(10000, line, "")).toEqual({
    reason: "cancel",
    line_id: "branca",
    quantity: 1,
    amount_cents: 7000,
  });
  expect(adjustment(10000, { ...line, cancelled: 1 }, "")).toBeNull();
  expect(adjustment(10000, { ...line, next_return_cents: null }, "")).toBeNull();
  expect(adjustment(6999, line, "")).toBeNull();
  expect(adjustment(0, { ...line, next_return_cents: 0 }, "")?.amount_cents).toBe(0);
});

test("D4 · abatimento exige valor exato, sem baixa de peça", () => {
  expect(adjustment(3000, null, "30,00")).toEqual({
    reason: "discount",
    quantity: 0,
    amount_cents: 3000,
  });
  expect(adjustment(3000, null, "0,01")?.amount_cents).toBe(1);
  for (const value of ["0", "-1", "1.00", "30,01", "1e1", "1,009"])
    expect(adjustment(3000, null, value)).toBeNull();
});

test("D4 · retomar e conciliar preservam a obrigação, sem um novo ajuste", () => {
  expect(steps("failed")).toEqual(["retry"]);
  expect(steps("uncertain")).toEqual(["reconcile"]);
  expect(steps("queued")).toEqual(["refund", "fail_refund", "refund_timeout"]);
  expect(steps("refunded")).toEqual([]);
});

test("T6 · aguardar a referência exata antes de permitir outra decisão de mesmo valor", () => {
  const row = { id: "a", amount_cents: 3000 };
  expect(lock(null, [row])).toBe(false);
  expect(lock("b", [row])).toBe(true);
  expect(lock("b", [row, { ...row, id: "b" }])).toBe(false);
});

test("B4 · reabrir a página preserva o vencimento da sessão", () => {
  const end = "2028-01-01T10:15:00Z";
  expect(remaining(end, now)).toBe(900000);
  expect(remaining(end, now + 890000)).toBe(10000);
  expect(remaining(end, now + 920000)).toBe(0);
  expect(remaining("inválido", now)).toBe(0);
});

test("D2 · resolver exige baixa da cobrança e nenhum centavo pendente ou em disputa", () => {
  const clear = { pending_cents: 0, disputed_cents: 0 };
  for (const charge of ["queued", "delivered", "uncertain", "held", "expiring"] as const) {
    expect(canResolve(charge, clear)).toBe(false);
  }
  expect(canResolve("closed", { ...clear, pending_cents: 1 })).toBe(false);
  expect(canResolve("closed", { ...clear, disputed_cents: 1 })).toBe(false);
  expect(canResolve("closed", clear)).toBe(true);
});

test("B4 · abrir o primeiro caso exige endereço de uma loja e número positivo, sem descoberta prévia", () => {
  expect(incidentAddress(" AURORA.localhost ", "42")).toEqual({
    host: "aurora.localhost",
    number: 42,
  });
  for (const host of [
    "aurora",
    "central.localhost",
    "aurora.localhost:5173",
    "https://aurora.localhost",
    "@aurora.localhost",
    "aurora.localhost/pedido",
  ]) {
    expect(incidentAddress(host, "42")).toBeNull();
  }
  for (const number of ["", "0", "-1", "1.1", "1e3", "9007199254740992"]) {
    expect(incidentAddress("mare.localhost", number)).toBeNull();
  }
});
