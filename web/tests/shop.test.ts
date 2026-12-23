import { expect, test } from "vite-plus/test";
import { isPublicShopPath } from "../src/api/public.server";
import {
  chooseVariant,
  incompatiblePrint,
  normalizedPrint,
  validQuantity,
} from "../src/features/shop/model/choice";

test("C2 · a vitrine no servidor admite somente o catálogo ou código e cursor válidos", () => {
  expect(isPublicShopPath("/api/shop")).toBe(true);
  expect(isPublicShopPath("/api/shop?q=ORLA-27")).toBe(true);
  expect(isPublicShopPath("/api/shop?q=ORLA-27&after=ANTERIOR-1")).toBe(true);
  for (const path of [
    "/api/cart",
    "/api/shop?q=",
    "/api/shop?after=ORLA-27",
    "/api/shop?q=ORLA-27&after=",
    "/api/shop?q=ORLA-27&after=A--B",
    "/api/shop?q=ORLA-27&q=ORLA-28",
    "/api/shop?q=ORLA-27&color=blue",
    "/api/shop?q=ORLA-27%26size%3DM",
    "/api/shop?q=" + "A".repeat(49),
  ]) {
    expect(isPublicShopPath(path)).toBe(false);
  }
});

test("F4 · mantém a última cor escolhida e nunca substitui uma variante sem estoque", () => {
  const variants = [
    { color: "blue", sku: "ORLA-27-AZ", sizes: [] },
    { color: "white", sku: "ORLA-27-BR", sizes: ["P", "M"] },
    { color: "green", sku: "ORLA-27-VD", sizes: ["M"] },
  ];
  expect(chooseVariant(variants)?.sku).toBe("ORLA-27-BR");
  expect(chooseVariant(variants, "green")?.sku).toBe("ORLA-27-VD");
  expect(chooseVariant(variants, "blue")?.sizes).toEqual([]);
  expect(chooseVariant([], "white")).toBeUndefined();
});

test("D6 · compara a estampa final na variante, no tamanho e na linha em edição", () => {
  const lines = [
    { id: "a", sku: "ORLA-27-AZ", size: "M", print: "ANA 10" },
    { id: "b", sku: "ORLA-27-AZ", size: "P", print: null },
    { id: "c", sku: "ORLA-27-BR", size: "M", print: "BIA 10" },
  ];
  const next = { sku: "ORLA-27-AZ", size: "M", print: "BIA 12" };
  expect(incompatiblePrint(false, lines, next)).toBe(true);
  expect(incompatiblePrint(true, lines, next)).toBe(false);
  expect(incompatiblePrint(false, lines, next, "a")).toBe(false);
  expect(incompatiblePrint(false, lines, { ...next, print: null })).toBe(true);
  expect(incompatiblePrint(false, lines, { ...next, print: "ANA 10" })).toBe(false);
});

test("a prévia preserva acentos e valida o texto depois da conversão em maiúsculas", () => {
  expect(normalizedPrint("  luísa   10 ")).toBe("LUÍSA 10");
  expect(normalizedPrint("luísa 10".normalize("NFD"))).toBe("LUÍSA 10");
  expect(normalizedPrint("D’ÁVILA-03")).toBe("D’ÁVILA-03");
  expect(normalizedPrint("  ")).toBeNull();
  for (const text of ["---", "A".repeat(21), "ß".repeat(11), "ANA!", "<img>", "A\u202eB"])
    expect(normalizedPrint(text)).toBeUndefined();
  for (const value of ["0", "", "11", "2.5", "1e0", "1 "]) expect(validQuantity(value)).toBe(false);
  for (const value of ["1", "9", "10"]) expect(validQuantity(value)).toBe(true);
});
