import type { Item } from "../api/catalog";
import { validate, type Fields } from "./fields";

export const grade = ["P", "M", "G", "GG"] as const;
export type NewFields = Fields & { sku: string; sizes: string[] };

export function validateItem(form: NewFields): Item | string {
  const { sku } = form;
  if (sku.length < 3 || sku.length > 48 || !/^[A-Z0-9]+(-[A-Z0-9]+)*$/.test(sku))
    return "Use de 3 a 48 letras maiúsculas ou números. Separe os grupos com um hífen.";
  if (sku === "ORLA-27") return "Esse código pertence à camisa titular. Escolha outro.";
  const entry = validate(form);
  if (typeof entry === "string") return entry;
  const sizes = grade.filter((size) => form.sizes.includes(size));
  if (!sizes.length || sizes.length !== form.sizes.length)
    return "Escolha ao menos um tamanho disponível, sem repetir.";
  return { sku, entry, sizes };
}
