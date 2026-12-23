import { test, expect } from "vite-plus/test";
import {
  running,
  attempt,
  matches,
  amount,
  deliveryNote,
} from "../src/features/settlements/model/statement";

test("cancelamento integral diferencia o abatimento de frete de uma entrega pendente", () => {
  expect(deliveryNote(false, null)).toBe("Entrega por conferir");
  expect(deliveryNote(true)).toBe("Entrega confirmada");
  expect(deliveryNote(false, 0)).toBe("Todas as peças foram canceladas");
  expect(deliveryNote(false, 1100)).toContain(amount(1100));
  expect(deliveryNote(false, 1100)).toContain("abatimento");
});

test("retido, liberado e reversão não se compensam entre pedidos", () => {
  const sums = running([
    { held_cents: 9500, confirm_cents: 0, reverse_cents: 0, transferred_cents: 0 },
    { held_cents: 0, confirm_cents: 2850, reverse_cents: 0, transferred_cents: 0 },
    { held_cents: 0, confirm_cents: 0, reverse_cents: 2850, transferred_cents: 9500 },
  ]);
  expect(sums).toEqual({ held: 9500, confirm: 2850, reverse: 2850, sent: 9500 });
  expect(amount(-2850).replaceAll(/\s/g, "")).toBe("-R$28,50");
});

test("resposta incerta preserva a chave apenas para a decisão idêntica", () => {
  const sale = "ordem";
  const command = { action: "confirm", amount_cents: 9500, revision: "1" } as const;
  const message = attempt(sale, command);
  expect(attempt(sale, command, message)).toEqual(message);
  expect(attempt("outra", command, message).key).not.toBe(message.key);
  expect(attempt(sale, { ...command, revision: "2" }, message).key).not.toBe(message.key);
  expect(attempt(sale, { ...command, amount_cents: 9501 }, message).key).not.toBe(message.key);
  const receipt = {
    order_id: sale,
    operation: message.key,
    action: "confirm",
    amount_cents: 9500,
    replay: true,
  } as const;
  expect(matches(message, receipt)).toBe(true);
  expect(matches(message, { ...receipt, amount_cents: 9499 })).toBe(false);
  expect(matches(message, { ...receipt, order_id: "outra" })).toBe(false);
  expect(matches(message, { ...receipt, operation: "nova" })).toBe(false);
});
