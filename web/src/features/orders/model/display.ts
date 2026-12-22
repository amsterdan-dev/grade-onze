import type { OrderReceipt } from "../api/orders";
const formatter = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
export const money = (cents: number) => formatter.format(cents / 100);
export const when = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
export const colors = { blue: "Azul", white: "Branca", green: "Verde" };
export const statuses = {
  queued: "Aguardando emissão",
  pending: "Aguardando pagamento",
  uncertain: "Emissão sem confirmação",
  failed: "Pagamento recusado",
  paid: "Pagamento confirmado",
  expired: "Prazo encerrado",
  held: "Cobrança retida",
  resolution: "Em resolução",
};
export const reasons = {
  discount: "Abatimento",
  cancel: "Cancelamento",
  excess: "Recebimento excedente",
  undeliverable: "Entrega impedida",
};
export const adjustments = {
  queued: "Estorno pendente",
  uncertain: "Estorno em conferência",
  failed: "Tentativa recusada",
  refunded: "Estorno confirmado",
};
export const stage = (order: OrderReceipt) => statuses[order.payment.status];
export function cents(text: string) {
  if (!/^[0-9]{1,9}(?:,[0-9]{1,2})?$/.test(text.trim())) return 0;
  const [whole, part = ""] = text.trim().split(",");
  return 100 * Number(whole) + Number(part.padEnd(2, "0"));
}
