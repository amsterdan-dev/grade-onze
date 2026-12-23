import { expect, test } from "vite-plus/test";
import { checkedRatings, decisionFor, type Row } from "../src/features/moderation/model/ratings";
import { storeScore } from "../src/features/shop/model/ratings";
import { rateDelivery } from "../src/features/support/model/case";

const item: Row = {
  id: "00000000-0000-4000-8000-000000000042",
  store: {
    id: "00000000-0000-4000-8000-000000000009",
    name: "Aurora",
    host: "aurora.localhost",
    revision: 2,
  },
  stars: 5,
  revision: 7,
  reason: null,
  status: "pending",
};

test("a nota de entrega é privada até a compradora autorizar a contribuição", () => {
  expect(rateDelivery(4)).toEqual({ action: "rate", stars: 4, share: false });
  expect(rateDelivery(3, true)).toEqual({ action: "rate", stars: 3, share: true });
  for (const stars of [0, 1.1, 6, NaN, null]) expect(rateDelivery(stars, true)).toBeNull();
});

test("a vitrine distingue média da loja, ausência de votos e totais inconsistentes", () => {
  expect(storeScore({ count: 0, stars_total: 0 })).toBe("Loja sem avaliações publicadas");
  expect(storeScore({ count: 1, stars_total: 5 })).toBe("Loja · 5,0 de 5 · 1 avaliação");
  expect(storeScore({ count: 3, stars_total: 11 })).toBe("Loja · 3,7 de 5 · 3 avaliações");
  for (const [count, stars_total] of [
    [0, 1],
    [2, 1],
    [2, 11],
    [1, 4.5],
    [0.5, 1],
    [-1, -1],
  ] as const) {
    expect(() => storeScore({ count, stars_total })).toThrow();
  }
});

test("decisão preserva loja, nota e revisão exibidas e exige motivo compatível", () => {
  const held = { ...item, status: "held", reason: "duplicate" } as const;
  const published = { ...item, status: "published", reason: "verified" } as const;
  for (const target of [item, held]) {
    expect(decisionFor(target, "verified")).toEqual({
      action: "publish",
      target,
      reason: "verified",
    });
  }
  for (const target of [item, published]) {
    for (const reason of ["duplicate", "invalid"] as const) {
      expect(decisionFor(target, reason)).toEqual({ action: "hold", target, reason });
    }
  }
  expect(decisionFor(item, null)).toBeNull();
  expect(decisionFor(held, "invalid")).toBeNull();
  expect(decisionFor(published, "verified")).toBeNull();
});

test("a fila rejeita recibo alheio, duplicidade, incoerências e cursor repetido", () => {
  const page = { items: [item], next_after: null, receipt: "certo" };
  expect(checkedRatings(page, "certo", [])).toEqual([item]);
  expect(() => checkedRatings(page, "outro", [])).toThrow();
  expect(() => checkedRatings(page, null, [])).toThrow();
  expect(() => checkedRatings({ ...page, items: [item, item] }, "certo", [])).toThrow();
  expect(() => checkedRatings({ ...page, next_after: "a" }, "certo", ["a"])).toThrow();
  for (const change of [
    { stars: 6 },
    { stars: 2.5 },
    { revision: 0 },
    { status: "held", reason: null },
    { status: "published", reason: "invalid" },
    { status: "pending", reason: "verified" },
    { store: { ...item.store, revision: 0 } },
    { store: { ...item.store, host: "central.localhost" } },
  ] as const) {
    expect(() =>
      checkedRatings({ ...page, items: [{ ...item, ...change }] }, "certo", []),
    ).toThrow();
  }
});
