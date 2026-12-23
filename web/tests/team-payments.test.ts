import { expect, test } from "vite-plus/test";
import {
  chargeEvents,
  discount,
  orderSummary,
  refundEvents,
  visibleReceipts,
} from "../src/features/team-payments/model/actions";

const queued = {
  status: "queued",
  available_cents: 0,
  disputed_cents: 0,
  excess_cents: 0,
} as const;
const athlete = { own: true, editor: false, issue: true, open: true };
const staff = { own: false, editor: true, issue: false, open: true };

test("os recibos pessoais ficam restritos à inscrição da visita", () => {
  const receipts = [{ member_id: "ana" }, { member_id: "bia" }];
  expect(visibleReceipts(receipts, null, false)).toEqual([]);
  expect(visibleReceipts(receipts, "bia", false)).toEqual([receipts[1]]);
  expect(visibleReceipts(receipts, null, true)).toEqual(receipts);
});

test("uma inscrição de goleira compra um kit, com três medidas e um único preço", () => {
  const sizes = { kit: "P", shorts: "G", socks: "M" };
  const result = orderSummary("kit", sizes, { kit: 18500 });
  expect(result?.total).toBe(18500);
  expect(result?.items).toHaveLength(1);
  expect(orderSummary("kit", { kit: "P" }, { kit: 18500 })).toBeNull();
  expect(orderSummary("shirts", { blue: "M", white: "P" }, { blue: 9000 })).toBeNull();
  expect(
    orderSummary("shirts", { blue: "M", white: "P" }, { blue: 9000, white: 11000 })?.total,
  ).toBe(20000);
});

test("a cobrança exige inscrição própria e prazo aberto, sem repetir uma emissão incerta", () => {
  expect(chargeEvents(queued, athlete)).toEqual(["issue", "timeout"]);
  expect(chargeEvents(queued, { ...athlete, issue: false })).toEqual([]);
  expect(chargeEvents(queued, { ...athlete, open: false })).toEqual([]);
  expect(chargeEvents(queued, staff)).toEqual([]);
  const pending = { ...queued, status: "pending" } as const;
  expect(chargeEvents(pending, athlete)).toEqual(["capture", "expire"]);
  expect(chargeEvents(pending, { ...athlete, open: false })).not.toContain("capture");
  const uncertain = { ...queued, status: "uncertain" } as const;
  expect(chargeEvents(uncertain, athlete)).not.toContain("issue");
  expect(chargeEvents(uncertain, athlete)).toContain("reconcile");
  expect(chargeEvents(uncertain, staff)).toEqual([]);
  expect(chargeEvents(pending, staff)).toEqual([]);
});

test("a contestação e o estorno ficam com a editora", () => {
  const disputed = { ...queued, status: "resolution", disputed_cents: 5000 } as const;
  expect(chargeEvents(disputed, staff)).toContain("release_dispute");
  expect(chargeEvents(disputed, athlete)).toEqual([]);
  expect(refundEvents("queued", false)).toEqual([]);
  expect(refundEvents("queued", true)).toEqual(["refund", "fail_refund", "refund_timeout"]);
  expect(refundEvents("uncertain", true)).toEqual(["reconcile"]);
  expect(refundEvents("failed", true)).toEqual(["retry"]);
  expect(refundEvents("refunded", true)).toEqual([]);
});

test("o abatimento respeita o saldo em centavos e o separador decimal brasileiro", () => {
  expect(discount("12,3", 1230)).toBe(1230);
  expect(discount("0,01", 100)).toBe(1);
  for (const invalid of ["0,00", "-3", "1e2", "5.20", "2,001", "99,01", ""]) {
    expect(discount(invalid, 9900)).toBeNull();
  }
});
