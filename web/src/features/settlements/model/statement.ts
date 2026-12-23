import type { SettlementRow, SettlementEvent, SettlementReceipt } from "../api/journal";

const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
export function amount(cents: number) {
  return brl.format(cents / 100);
}

export function deliveryNote(delivered: boolean, due?: number | null) {
  if (due == null) return delivered ? "Entrega confirmada" : "Entrega por conferir";
  const cancelled = "Todas as peças foram canceladas";
  return due > 0
    ? cancelled + ". Confira no atendimento o abatimento de " + amount(due) + " pelo frete"
    : cancelled;
}

type SumRow = Pick<
  SettlementRow,
  "held_cents" | "confirm_cents" | "reverse_cents" | "transferred_cents"
>;
export function running(rows: readonly SumRow[]) {
  return rows.reduce(
    (total, row) => ({
      held: total.held + row.held_cents,
      sent: total.sent + row.transferred_cents,
      confirm: total.confirm + row.confirm_cents,
      reverse: total.reverse + row.reverse_cents,
    }),
    { held: 0, sent: 0, confirm: 0, reverse: 0 },
  );
}

export type Attempt = { order: string; body: SettlementEvent; key: string };
export function attempt(order: string, body: SettlementEvent, previous?: Attempt): Attempt {
  if (
    previous &&
    previous.order === order &&
    previous.body.revision === body.revision &&
    previous.body.amount_cents === body.amount_cents &&
    previous.body.action === body.action
  )
    return previous;
  return { order, body, key: crypto.randomUUID() };
}
export function matches(sent: Attempt, received: SettlementReceipt) {
  return (
    sent.order === received.order_id &&
    sent.key === received.operation &&
    sent.body.action === received.action &&
    sent.body.amount_cents === received.amount_cents
  );
}

export const decide = {
  confirm: "Confirmar repasse",
  reverse: "Reverter repasse",
  dispute: "Abrir contestação",
  release_dispute: "Encerrar contestação",
};
export const legend = {
  capture: "Recebimento",
  excess: "Excedente",
  refund: "Estorno",
  excess_return: "Retorno do excedente",
  confirm: "Repasse",
  reverse: "Reversão",
  dispute: "Contestação aberta",
  release_dispute: "Contestação encerrada",
};
export const reason = {
  blocked: "Loja em suspensão",
  pending: "Devolução pendente",
  excess: "Excedente a devolver",
  dispute: "Em contestação",
  movement_mismatch: "Conferir aviso do simulador",
  missing_payout: "A repassar",
  payout_mismatch: "Reversão necessária",
  delivery: "Aguardando entrega",
  shipping_refund: "Frete a devolver",
};
