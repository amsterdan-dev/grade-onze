import type { Rating, RatingDecision, RatingReview } from "../api/contract";

export type Row = Rating;
export type Decision = RatingDecision;

export function decisionFor(target: Row, reason: Decision["reason"] | null): Decision | null {
  if (!reason) return null;
  const action = reason === "verified" ? "publish" : "hold";
  if (target.status === "published" && action === "publish") return null;
  if (target.status === "held" && action === "hold") return null;
  return { target, action, reason };
}

function consistent({ status, reason }: Row) {
  if (status === "pending") return reason === null;
  if (status === "published") return reason === "verified";
  return status === "held" && (reason === "duplicate" || reason === "invalid");
}

function revision(value: number) {
  return Number.isSafeInteger(value) && value >= 1;
}

export function checkedRatings(page: RatingReview, receipt: string | null, cursors: string[]) {
  if (
    page.receipt !== receipt ||
    page.items.length > 12 ||
    (page.next_after !== null && (!page.next_after || cursors.includes(page.next_after)))
  ) {
    throw new Error("Consulta de avaliações divergente");
  }
  const seen = new Set<string>();
  for (const item of page.items) {
    const { store } = item;
    if (
      !store.id ||
      !store.name.trim() ||
      !/^[a-z0-9-]+\.localhost$/.test(store.host) ||
      store.host === "central.localhost" ||
      !revision(store.revision) ||
      !item.id ||
      !revision(item.revision) ||
      !Number.isInteger(item.stars) ||
      item.stars < 1 ||
      item.stars > 5 ||
      !consistent(item) ||
      seen.has(item.id)
    )
      throw new Error("Avaliação inválida");
    seen.add(item.id);
  }
  return page.items;
}
