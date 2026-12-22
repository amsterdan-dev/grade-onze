import { expect, test } from "vite-plus/test";
import { validateItem } from "../src/features/catalog/ui/products";

const example = {
  sku: "MAR-03",
  name: " Camisa da  Maré ",
  price: "199,09",
  sizes: ["GG", "P"],
};

test("a grade da camisa é ordenada antes da primeira gravação e o valor segue em centavos", () => {
  expect(validateItem(example)).toEqual({
    sku: "MAR-03",
    entry: { name: "Camisa da Maré", unit_cents: 19909 },
    sizes: ["P", "GG"],
  });
  expect(example.sizes).toEqual(["GG", "P"]);
  for (const sizes of [[], ["P", "P"], ["G", "X"], ["g"]])
    expect(typeof validateItem({ ...example, sizes })).toBe("string");
});

test("a referência não admite segmentos vazios, espaços, minúsculas ou caracteres ocultos", () => {
  for (const sku of ["ABC", "A-1", "A".repeat(48)])
    expect(validateItem({ ...example, sku })).toMatchObject({ sku });
  for (const sku of ["AB", "A".repeat(49), "aBC", " A1", "A/B", "BBB\n", "A--B", "-X2", "X2-"])
    expect(typeof validateItem({ ...example, sku })).toBe("string");
});

test("uma nova camisa usa as mesmas regras de nome e preço da edição", () => {
  for (const change of [{ name: "Oi" }, { price: "1e2" }, { price: "0" }])
    expect(typeof validateItem({ ...example, ...change })).toBe("string");
});
