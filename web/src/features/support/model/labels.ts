import type { SupportEntry, SupportItem } from "../api/contract";

const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const timestamp = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "America/Sao_Paulo",
});
export const money = (value: number) => brl.format(value / 100);
export const when = (at: string) => timestamp.format(new Date(at));

export const topics = {
  missing: "Pedido não recebido",
  defect: "Defeito na peça",
  return: "Troca ou devolução",
  payment: "Pagamento",
  other: "Outro assunto",
};

export function topic(item: SupportItem) {
  return item.topic ? topics[item.topic] : "Sem ocorrência";
}

export const actions = {
  open: "Ocorrência aberta",
  access: "Acesso autorizado",
  adjust: "Ajuste solicitado",
  retry: "Estorno retomado",
  refund: "Estorno confirmado",
  fail_refund: "Tentativa recusada",
  refund_timeout: "Confirmação pendente",
  reconcile: "Conciliação",
  resolve: "Ocorrência resolvida",
  rate: "Entrega avaliada",
};

export function historyLabel(entry: SupportEntry) {
  return Object.hasOwn(actions, entry.action)
    ? actions[entry.action as keyof typeof actions]
    : "Atualização do pedido";
}

export const reasons = {
  discount: "Abatimento",
  cancel: "Cancelamento",
  undeliverable: "Entrega impedida",
  excess: "Recebimento excedente",
};
export const adjustmentState = {
  queued: "Estorno pendente",
  failed: "Tentativa recusada",
  uncertain: "Estorno em conferência",
  refunded: "Estorno confirmado",
};
export const labels = {
  retry: "Retomar estorno",
  refund: "Simular estorno",
  fail_refund: "Simular recusa",
  refund_timeout: "Simular atraso",
  reconcile: "Conciliar estorno",
};
