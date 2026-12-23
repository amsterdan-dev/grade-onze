import type { Summary } from "../api/ratings";

export function storeScore({ count, stars_total: total }: Summary) {
  if (
    !Number.isSafeInteger(count) ||
    count < 0 ||
    !Number.isSafeInteger(total) ||
    total < count ||
    total > count * 5
  )
    throw new Error("Média da loja inválida");
  if (!count) return "Loja sem avaliações publicadas";
  const average = (total / count).toLocaleString("pt-BR", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
  return (
    "Loja · " +
    average +
    " de 5 · " +
    count.toLocaleString("pt-BR") +
    (count === 1 ? " avaliação" : " avaliações")
  );
}
