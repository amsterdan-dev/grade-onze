import type { Line, Variant } from "../api/shop";

export function chooseVariant<T extends Pick<Variant, "sizes" | "sku"> & { color: string }>(
  variants: T[],
  color?: string,
): T | undefined {
  if (color) return variants.find((variant) => variant.color === color);
  return variants.find((variant) => variant.sizes.length) ?? variants[0];
}

type Print = Pick<Line, "sku" | "size" | "print">;
export function incompatiblePrint(
  distinct: boolean,
  lines: (Print & Pick<Line, "id">)[],
  selection: Print,
  editing?: string,
) {
  return (
    !distinct &&
    lines.some(
      (line) =>
        line.id !== editing &&
        line.sku === selection.sku &&
        line.size === selection.size &&
        line.print !== selection.print,
    )
  );
}

// Empty and invalid are different. An invalid draft must never buy a plain shirt.
export function normalizedPrint(input: string): string | null | undefined {
  if (Array.from(input).length > 40) return undefined;
  const print = input.normalize("NFC").trim().replace(/\s+/gu, " ").toUpperCase();
  if (!print) return null;
  if (
    Array.from(print).length > 20 ||
    !/^[\p{L}\p{Nd} '’-]+$/u.test(print) ||
    !/[\p{L}\p{Nd}]/u.test(print)
  )
    return undefined;
  return print;
}

export function validQuantity(input: string) {
  return /^(?:[1-9]|10)$/.test(input);
}

export function money(cents: number) {
  return new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(cents / 100);
}
