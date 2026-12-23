import { expect, test } from "vite-plus/test";
import { extraCosts } from "../src/features/factory/model/display";
import {
  canCut,
  canRecover,
  commandFor,
  cost,
  focusAfter,
  hourInSaoPaulo,
  mayReturnUncut,
  moves,
} from "../src/features/factory/model/queue";

const order = { order_id: "lote", revision: 2, grid_revision: 5 };
const request = {
  action: "start",
  order_id: "lote",
  revision: 2,
  grid_revision: 5,
  pieces: ["12"],
} as const;
const answer = {
  order_id: "lote",
  revision: 2,
  action: "start",
  pieces: ["12"],
  replay: false,
  authorized: true,
};
const current = {
  ...order,
  state: "authorized",
  pieces: [
    { id: "12", state: "started", required: true },
    { id: "13", state: "pending", required: true },
  ],
} as const;

test("F5 · a confirmação guarda a ordem, a revisão e a peça, sem seguir a posição", () => {
  const rows = ["12", "13"];
  const command = commandFor(order, "start", rows[0]);
  rows.shift();
  expect(command).toEqual(request);
  expect(focusAfter(["12", "13"], rows, "12")).toBe("13");
  expect(focusAfter(rows, [], "13")).toBeNull();
  expect(focusAfter(["11", "12", "13"], ["11", "13"], "12")).toBe("13");
  expect(focusAfter(["11", "12"], ["11"], "12")).toBe("11");
});

test("D3 · só uma confirmação inédita e ainda válida autoriza o corte da peça", () => {
  const original = commandFor(order, "start", "12");
  expect(canCut(original, answer, current)).toBe(true);
  expect(canCut(original, { ...answer, replay: true }, current)).toBe(false);
  expect(canCut(original, { ...answer, authorized: false }, current)).toBe(false);
  expect(canCut(original, { ...answer, pieces: ["13"] }, current)).toBe(false);
  expect(canCut(original, { ...answer, action: "finish" }, current)).toBe(false);
  expect(canCut(original, answer, { ...current, state: "suspended" })).toBe(false);
  expect(canCut(original, answer, { ...current, revision: 3 })).toBe(false);
  expect(canCut(original, answer, { ...current, order_id: "outro" })).toBe(false);
  expect(canCut(original, answer, { ...current, pieces: [] })).toBe(false);
  expect(
    canCut(original, answer, {
      ...current,
      pieces: [{ id: "12", state: "started", required: false }],
    }),
  ).toBe(false);
});

test("B7 · só o início sem resultado permite registrar que a peça não chegou ao corte", () => {
  const first = { action: "start", at: "2027-01-01T11:00:00Z", pieces: ["12", "13"] };
  const last = { action: "finish", at: "2027-01-01T11:05:00Z", pieces: ["12"] };
  expect(mayReturnUncut("12", [first, last])).toBe(false);
  expect(mayReturnUncut("12", [last, first])).toBe(false);
  expect(mayReturnUncut("13", [first, last])).toBe(true);
  expect(mayReturnUncut("14", [first, last])).toBe(false);
});

test("D3 · recuperação de início exige a mesma peça já iniciada na mesma revisão e ordem", () => {
  const command = commandFor(order, "start", "12");
  expect(canRecover(command, current)).toBe(true);
  expect(canRecover(commandFor(order, "start", "13"), current)).toBe(false);
  expect(canRecover(commandFor(order, "finish", "12"), current)).toBe(false);
  expect(canRecover(command, { ...current, revision: 3 })).toBe(false);
  expect(canRecover(command, { ...current, order_id: "outro" })).toBe(false);
  expect(canRecover(command, { ...current, state: "suspended" })).toBe(false);
});

test("B6 · a agenda usa a hora cheia de São Paulo mesmo em outro fuso", () => {
  const now = Date.parse("2027-01-02T10:00:00Z");
  expect(hourInSaoPaulo("2027-01-02T08:00", now)).toBe("2027-01-02T11:00:00.000Z");
  for (const value of ["2027-01-02T07:00", "2027-01-02T08:30", "2027-02-29T08:00", ""])
    expect(hourInSaoPaulo(value, now)).toBeNull();
});

test("B7 · uma linha cancelada permite baixa do material e impede reaproveitar ou iniciar", () => {
  const start = { action: "start", at: "2027-01-01T11:00:00Z", pieces: ["12"] };
  const finish = { ...start, action: "finish" };
  const stopped = { state: "suspended" as const, ready: true, events: [start] };
  const piece = { id: "12", state: "held", required: false } as const;
  expect(moves(stopped, piece)).toEqual(["uncut", "remake"]);
  expect(moves({ ...stopped, events: [start, finish] }, piece)).toEqual(["remake"]);
  expect(moves(stopped, { ...piece, required: true })).toEqual(["uncut", "reuse", "remake"]);
  expect(moves(stopped, { ...piece, state: "pending", required: true })).toEqual([]);
  expect(moves({ ...stopped, state: "authorized" }, { ...piece, state: "pending" })).toEqual([]);
});

test("D8 · o custo registrado admite zero explícito e centavos exatos", () => {
  expect(cost("0,00")).toBe(0);
  expect(cost("12,3")).toBe(1230);
  expect(cost("1000000,00")).toBe(100_000_000);
  for (const value of ["", "-10", "1,001", "1e3", "0.99", "1000000,01"])
    expect(cost(value)).toBeNull();
});

test("B7 · o custo adicional reduz a margem uma vez por perda, refação ou reaproveitamento", () => {
  const loss = { action: "remake", cents: 1875, pieces: ["a"] };
  const reuse = { action: "reuse", cents: 125, pieces: ["c"] };
  expect(extraCosts([])).toBe(0);
  expect(extraCosts([loss, reuse, { action: "resume", cents: 0 }])).toBe(2000);
});
