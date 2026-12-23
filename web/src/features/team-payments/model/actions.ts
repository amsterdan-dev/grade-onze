import type { LabAction, OrderAdjustmentStatus, OrderPayment } from "../api/contract";

const reais = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
export const money = (cents: number) => reais.format(cents / 100);

export function visibleReceipts<T extends { member_id: string }>(
  receipts: T[],
  member: string | null,
  editor: boolean,
) {
  return receipts.filter((receipt) => editor || (!!member && receipt.member_id === member));
}

export function discount(text: string, limit: number) {
  const value = text.trim();
  if (!/^[0-9]{1,9}(?:,[0-9]{1,2})?$/.test(value)) return null;
  const [whole, decimal = ""] = value.split(",");
  const amount = Number(whole) * 100 + Number(decimal.padEnd(2, "0"));
  return amount > 0 && amount <= limit ? amount : null;
}

export function garment(group: string) {
  if (group === "blue") return "Camisa azul";
  if (group === "white") return "Camisa branca";
  if (group === "kit") return "Kit completo";
  return "Peça";
}

export function orderSummary(
  profile: string,
  sizes: Record<string, string>,
  prices: Record<string, number>,
) {
  const groups = profile === "kit" ? ["kit"] : ["blue", "white"];
  if (profile === "kit" && (!sizes.kit || !sizes.shorts || !sizes.socks)) return null;
  const items: { group: string; fit: string; cents: number }[] = [];
  let total = 0;
  for (const group of groups) {
    const shirt = sizes[group];
    if (!shirt) continue;
    const cents = prices[group];
    if (cents === undefined || !Number.isSafeInteger(cents) || cents <= 0) return null;
    const fit =
      group === "kit"
        ? "Camisa " + shirt + " · Calção " + sizes.shorts + " · Meião " + sizes.socks
        : shirt;
    total += cents;
    items.push({ group, fit, cents });
  }
  return total && Number.isSafeInteger(total) ? { items, total } : null;
}

type Balance = Pick<OrderPayment, "status" | "available_cents" | "disputed_cents" | "excess_cents">;
type Permissions = { own: boolean; editor: boolean; open: boolean; issue: boolean };

export function chargeEvents(payment: Balance, scope: Permissions): LabAction[] {
  if (scope.editor && payment.disputed_cents > 0) return ["release_dispute"];
  if (!scope.own && payment.status !== "paid") return [];
  switch (payment.status) {
    case "queued":
      return scope.own && scope.issue && scope.open ? ["issue", "timeout"] : [];
    case "uncertain":
      return ["reconcile", "expire"];
    case "pending":
      return scope.open ? ["capture", "expire"] : ["expire"];
    case "paid": {
      if (!scope.editor) return [];
      const events: LabAction[] = [];
      if (payment.available_cents > 0) events.push("dispute");
      if (!payment.excess_cents) events.push("excess");
      return events;
    }
    default:
      return [];
  }
}

export function refundEvents(status: OrderAdjustmentStatus, editor: boolean): LabAction[] {
  if (!editor) return [];
  switch (status) {
    case "queued":
      return ["refund", "fail_refund", "refund_timeout"];
    case "uncertain":
      return ["reconcile"];
    case "failed":
      return ["retry"];
    default:
      return [];
  }
}
