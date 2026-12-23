import { expect, test } from "vite-plus/test";
import { actions, progress, moneyInput } from "../src/features/fulfillment/model/delivery";

const checked = { state: "checked", allowed: true, shipment: null } as const;
const transit = { state: "transit", allowed: true, shipment: "recibo" } as const;
test("D8 · um lote só pode despachar as peças conferidas e ainda autorizadas", () => {
  expect(actions(true, "choice", [checked, checked])).toEqual(["ship", "pickup"]);
  expect(actions(true, "pickup", [checked])).toEqual(["pickup"]);
  expect(actions(true, "shipping", [checked])).toEqual(["ship"]);
  expect(actions(true, "choice", [checked, { ...checked, allowed: false }])).toEqual([]);
  expect(actions(false, "choice", [checked])).toEqual([]);
  expect(actions(true, "choice", [transit, checked])).toEqual([]);
});
test("D8 · recibo parcial não encerra o conjunto e nunca mistura duas remessas", () => {
  expect(actions(false, "choice", [transit])).toEqual(["receive", "missing"]);
  expect(actions(false, "choice", [transit, { ...transit, shipment: "outra" }])).toEqual([]);
  expect(
    progress([
      { state: "received" },
      { state: "missing" },
      { state: "superseded" },
      { state: "cancelled" },
    ]),
  ).toEqual({ done: 1, total: 2 });
  expect(actions(false, "choice", [{ ...transit, state: "defect" }])).toEqual([]);
  expect(actions(true, "choice", [{ ...transit, state: "returned" }])).toEqual([
    "replace",
    "exchange",
  ]);
});
test("D8 · a peça ausente pode chegar antes de sua reposição, na mesma remessa", () => {
  const missing = { ...transit, state: "missing" } as const;
  expect(actions(false, "shipping", [missing])).toEqual(["receive"]);
  expect(actions(true, "choice", [missing])).toEqual(["receive", "replace"]);
  expect(actions(true, "choice", [{ ...missing, allowed: false }])).toEqual(["receive"]);
  expect(actions(false, "choice", [missing, { ...missing, shipment: "outra" }])).toEqual([]);
  expect(actions(false, "shipping", [{ ...missing, shipment: null }])).toEqual([]);
  expect(actions(true, "choice", [{ ...missing, state: "superseded" }])).toEqual([]);
});
test("O custo da reposição é exato em centavos", () => {
  expect(moneyInput("0,01")).toBe(1);
  expect(moneyInput("131,9")).toBe(13190);
  for (const invalid of ["", "1,333", "-1", "2e5", "1000000,01"])
    expect(moneyInput(invalid)).toBeNull();
});
