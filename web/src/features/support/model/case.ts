import type {
  SupportAdjustment,
  SupportCommand,
  SupportItem,
  SupportLine,
  SupportOrder,
  SupportSession,
} from "../api/contract";

type Identity = Pick<SupportItem, "store_id" | "host" | "order_id" | "number">;
type Permission = Pick<SupportItem, "case_id" | "accessible" | "security" | "access_until">;

export function rateDelivery(stars: number | null, share = false): SupportCommand | null {
  if (stars === null || !Number.isInteger(stars) || stars < 1 || stars > 5) return null;
  return { action: "rate", stars, share };
}

export function sameOrder(left: Identity, right: Identity) {
  return (
    left.store_id === right.store_id &&
    left.host === right.host &&
    left.order_id === right.order_id &&
    left.number === right.number
  );
}

export function authorized(role: SupportSession["role"], item: Permission, now: number) {
  if (!item.accessible) return false;
  if (role === "buyer") return !item.security;
  return Boolean(item.case_id && item.access_until && Date.parse(item.access_until) > now);
}

export function checkAccess(item: Pick<SupportItem, "security">, note: string, verified: boolean) {
  const length = note.trim().length;
  return length >= 8 && length <= 240 && (!item.security || verified);
}

const payments = {
  paid: "Pagamento confirmado.",
  pending: "Aguardando pagamento.",
  queued: "Aguardando emissão da cobrança.",
  failed: "Pagamento recusado.",
  expired: "Prazo de pagamento encerrado.",
  uncertain: "Emissão em conferência. Aguarde a confirmação.",
  held: "Cobrança retida. Aguarde a análise do pedido.",
  resolution: "Pagamento recebido. A entrega está impedida. Acompanhe a devolução abaixo.",
};

export function chargeMessage(
  charge: SupportOrder["charge_state"],
  status: SupportOrder["payment"]["status"],
) {
  if (status === "resolution" || status === "paid" || status === "expired") return payments[status];
  if (charge === "expiring")
    return "Aguardando confirmação da expiração. Evite pagar pelo link anterior.";
  if (charge === "held") return payments.held;
  if (charge === "uncertain") return "Cobrança em conferência. Aguarde antes de pagar.";
  return payments[status];
}

export function adjustment(
  available: number,
  line: Pick<SupportLine, "quantity" | "cancelled" | "next_return_cents" | "id"> | null,
  text: string,
) {
  if (line) {
    const value = line.next_return_cents;
    if (line.quantity <= line.cancelled || value === null || value < 0 || value > available)
      return null;
    return { reason: "cancel" as const, line_id: line.id, quantity: 1, amount_cents: value };
  }
  if (!/^\d{1,9}(,\d{1,2})?$/.test(text.trim())) return null;
  const [whole, cents = ""] = text.trim().split(",");
  const value = Number(whole) * 100 + Number(cents.padEnd(2, "0"));
  if (value <= 0 || value > available) return null;
  return { reason: "discount" as const, quantity: 0, amount_cents: value };
}

const transitions = {
  failed: ["retry"],
  uncertain: ["reconcile"],
  queued: ["refund", "fail_refund", "refund_timeout"],
  refunded: [],
} as const;

export function steps(status: SupportAdjustment["status"]) {
  return transitions[status];
}

export function lock(reference: string | null, adjustments: Pick<SupportAdjustment, "id">[]) {
  return reference !== null && !adjustments.some((item) => item.id === reference);
}

export function remaining(expiresAt: string, now: number) {
  const milliseconds = Date.parse(expiresAt) - now;
  return milliseconds > 0 ? milliseconds : 0;
}

export function canResolve(
  charge: SupportOrder["charge_state"],
  payment: Pick<SupportOrder["payment"], "pending_cents" | "disputed_cents">,
) {
  return charge === "closed" && payment.pending_cents === 0 && payment.disputed_cents === 0;
}

export function incidentAddress(address: string, numberText: string) {
  const host = address.trim().toLowerCase();
  const value = numberText.trim();
  if (
    host === "central.localhost" ||
    !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.localhost$/.test(host)
  )
    return null;
  if (!/^\d+$/.test(value)) return null;
  const number = Number(value);
  return Number.isSafeInteger(number) && number > 0 ? { host, number } : null;
}
