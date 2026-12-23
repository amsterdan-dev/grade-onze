import type { DispatchBoard, DispatchPiece, Verb } from "../api/shipping";

type Unit = Pick<DispatchPiece, "state" | "allowed" | "shipment">;
export function actions(
  editor: boolean,
  delivery: DispatchBoard["delivery"],
  items: Unit[],
): Verb[] {
  const first = items[0];
  if (!first || items.some((item) => item.state !== first.state)) return [];
  const single = items.length === 1;
  const active = items.every((item) => item.allowed);
  switch (first.state) {
    case "ready":
      return editor && active ? ["check"] : [];
    case "checked":
      if (!editor || !active) return [];
      return delivery === "pickup"
        ? ["pickup"]
        : delivery === "shipping"
          ? ["ship"]
          : ["ship", "pickup"];
    case "missing":
    case "transit":
      if (!first.shipment || items.some((item) => item.shipment !== first.shipment)) return [];
      if (first.state === "missing")
        return editor && active && single ? ["receive", "replace"] : ["receive"];
      return single ? ["receive", "missing"] : ["receive"];
    case "received":
      return single ? ["defect", "request"] : [];
    case "request":
    case "defect":
      return editor ? ["return"] : [];
    case "returned":
      return editor && active && single ? ["replace", "exchange"] : [];
    default:
      return [];
  }
}
export function progress(items: Pick<DispatchPiece, "state">[]) {
  const due = items.filter((item) => item.state !== "cancelled" && item.state !== "superseded");
  return { done: due.filter((item) => item.state === "received").length, total: due.length };
}
export function moneyInput(value: string) {
  if (!/^\d{1,7}(?:,\d{1,2})?$/.test(value.trim())) return null;
  const [whole, cents = ""] = value.trim().split(",");
  const amount = Number(whole) * 100 + Number(cents.padEnd(2, "0"));
  return amount <= 100000000 ? amount : null;
}
export const names = {
  check: ["Conferir peças", "Confirmar conferência", "Conferência registrada"],
  ship: ["Registrar despacho", "Confirmar despacho", "Despacho registrado"],
  pickup: ["Registrar retirada", "Confirmar retirada", "Retirada registrada"],
  receive: ["Registrar recebimento", "Confirmar recebimento", "Recebimento registrado"],
  missing: ["Informar peça ausente", "Confirmar ausência", "Ausência registrada"],
  defect: ["Informar defeito", "Confirmar defeito", "Defeito registrado"],
  request: ["Solicitar devolução", "Confirmar solicitação", "Devolução solicitada"],
  return: ["Conferir devolução", "Confirmar devolução", "Devolução conferida"],
  replace: ["Abrir reposição", "Confirmar reposição", "Reposição vinculada"],
  exchange: ["Trocar tamanho", "Confirmar troca", "Troca vinculada"],
} as const satisfies Record<Verb, readonly [string, string, string]>;
export const stage = {
  ready: "A conferir",
  checked: "Conferida",
  transit: "Em transporte",
  received: "Recebida",
  missing: "Ausente",
  defect: "Com defeito",
  request: "Devolução solicitada",
  returned: "Devolvida",
  superseded: "Substituída",
  cancelled: "Cancelada",
} satisfies Record<DispatchPiece["state"], string>;
const components: Record<string, string> = {
  blue: "Camisa azul",
  green: "Camisa verde",
  white: "Camisa branca",
  shorts: "Calção",
  socks: "Meião",
};
export const label = (piece: DispatchPiece) =>
  (components[piece.component] ?? piece.component) +
  " · " +
  piece.size +
  " · " +
  piece.name +
  " · Unidade " +
  piece.unit;
const calendar = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "medium",
  timeZone: "America/Sao_Paulo",
});
export const instant = (date: string) => calendar.format(new Date(date));
export const money = (cents: number) =>
  new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(cents / 100);
