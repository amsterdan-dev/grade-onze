import { test, expect } from "vite-plus/test";
import { centralHref, itemHref, selectedCode } from "../src/shared/collection-links";
import { listings, nextCursor } from "../src/features/marketplace/model/results";

test("a mesma camisa leva à loja exata, preservando protocolo e porta de desenvolvimento", () => {
  const aurora = itemHref("aurora.localhost", "ORLA-27", "5173");
  const mare = itemHref("mare.localhost", "ORLA-27", "");
  expect(new URL(aurora, "http://central.localhost:5173").href).toBe(
    "http://aurora.localhost:5173/loja?camisa=ORLA-27",
  );
  expect(new URL(mare, "https://central.localhost").href).toBe(
    "https://mare.localhost/loja?camisa=ORLA-27",
  );
  expect(centralHref("5181")).toBe("//central.localhost:5181/colecoes");
  expect(selectedCode("ORLA-27")).toBe("ORLA-27");
  expect(selectedCode(["ORLA-27"])).toBeUndefined();
  expect(selectedCode(123)).toBeUndefined();
});

test("endereço, porta e código inválidos não viram destinos de compra", () => {
  for (const host of [
    "aurora.localhost.example",
    "mare.localhost:99",
    "central.localhost",
    "aurora.localhost@fornecedor.test",
    "mare.localhost/",
  ]) {
    expect(() => itemHref(host, "ORLA-27", "")).toThrow();
  }
  for (const port of ["-1", "65536", "8080/?", "90@exemplo.test"]) {
    expect(() => centralHref(port)).toThrow();
  }
  for (const code of ["", "ORLA-27&outra=10", "A".repeat(49), "A--B"]) {
    expect(selectedCode(code)).toBeUndefined();
    expect(() => itemHref("mare.localhost", code, "")).toThrow();
  }
});

test("o cursor opaco não se repete e o mesmo SKU de outra loja permanece na lista", () => {
  const a = { host: "aurora.localhost", product: { sku: "ORLA-27", offer_id: "A" } };
  const b = { host: "mare.localhost", product: { sku: "ORLA-27", offer_id: "A" } };
  expect(listings([{ items: [a] }, { items: [a, b] }])).toEqual([a, b]);
  expect(nextCursor("proxima", [null, "passada"])).toBe("proxima");
  expect(nextCursor("passada", [null, "passada"])).toBeUndefined();
  expect(nextCursor(null, [null])).toBeUndefined();
});
