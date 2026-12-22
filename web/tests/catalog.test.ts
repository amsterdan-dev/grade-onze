import { expect, test } from "vite-plus/test";
import { currency, validate } from "../src/features/catalog/ui/fields";

test("a edição representa o preço como centavos, inclusive nos limites", () => {
  for (const [price, cents] of [
    ["0,01", 1],
    ["99.9", 9990],
    ["175,09", 17509],
    ["99999,99", 9999999],
  ] as const) {
    expect(validate({ name: "  Mare\u0301   27 ", price })).toEqual({
      name: "Maré 27",
      unit_cents: cents,
    });
  }
  expect(currency(9999999)).toMatch(/^R\$\s99\.999,99$/);
  for (const price of ["0", "0,00", "1,005", "1e4", "100000", "7.129,90", "-5"])
    expect(typeof validate({ name: "Orla", price })).toBe("string");
});

test("o nome segue o limite de pontos Unicode e não carrega separadores invisíveis", () => {
  const valid = "🏆".repeat(80);
  expect(validate({ name: valid, price: "1" })).toEqual({ name: valid, unit_cents: 100 });
  for (const name of ["Oi", valid + "a", "Orla\u202eazul", "Orla\u2028azul", "Orla\u00a0azul"])
    expect(typeof validate({ name, price: "1" })).toBe("string");
});
