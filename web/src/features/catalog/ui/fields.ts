import type { Entry, State } from "../api/catalog";

export type Fields = { name: string; price: string };

function parts(cents: number) {
  const digits = String(cents).padStart(3, "0");
  return { reais: digits.slice(0, -2), cents: digits.slice(-2) };
}

export function currency(cents: number) {
  const value = parts(cents);
  const grouped = Number(value.reais).toLocaleString("pt-BR");
  return `R$ ${grouped},${value.cents}`;
}

export function fields(state: State): Fields {
  const entry = state.draft ?? state.published;
  if (!entry) return { name: "", price: "" };
  const value = parts(entry.unit_cents);
  return { name: entry.name, price: `${value.reais},${value.cents}` };
}

export function validate(form: Fields): Entry | string {
  const name = form.name.normalize("NFC").trim().replace(/ +/g, " ");
  // Match the API's NFC code point limit and permit only ordinary spaces.
  if (/[\p{C}\p{Z}]/u.test(name.replaceAll(" ", "")) || !/^.{3,80}$/u.test(name))
    return "Use de 3 a 80 caracteres visíveis no nome da camisa.";
  const match = /^(\d{1,5})(?:[,.](\d{1,2}))?$/u.exec(form.price.trim());
  const cents = match ? Number(match[1] + (match[2] ?? "").padEnd(2, "0")) : 0;
  if (!cents) return "Informe de R$ 0,01 a R$ 99.999,99, com até duas casas para os centavos.";
  return { name, unit_cents: cents };
}

export function differs(left: Entry, right: Entry | null) {
  return left.name !== right?.name || left.unit_cents !== right.unit_cents;
}
