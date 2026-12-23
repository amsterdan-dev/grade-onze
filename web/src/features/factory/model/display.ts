import type { WorkPiece } from "../api/bench";
import type { Action } from "./queue";

const items: Record<string, string> = {
  blue: "Camisa azul",
  white: "Camisa branca",
  green: "Camisa verde",
  shorts: "Calção",
  socks: "Meião",
  kit: "Kit",
};

const calendar = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "medium",
  timeZone: "America/Sao_Paulo",
});
const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
export const time = (value: string) => calendar.format(new Date(value));
export const money = (value: number) => brl.format(value / 100);
export const component = (item: string) => items[item] ?? item;
export const label = (piece: WorkPiece) =>
  component(piece.component) + " · " + piece.size + " · " + piece.name + " " + piece.number;

export const status = {
  pending: "Pendente",
  started: "Corte iniciado",
  held: "Em conferência",
  finished: "Concluída",
  retired: "Retirada",
  reused: "Reaproveitada",
};

export const copy = {
  release: ["Liberar ordem", "Confirmar liberação", "Ordem liberada"],
  suspend: ["Suspender ordem", "Confirmar suspensão", "Ordem suspensa"],
  start: ["Iniciar corte", "Confirmar início", "Início confirmado"],
  finish: ["Concluir peça", "Confirmar conclusão", "Peça concluída"],
  uncut: ["Registrar sem corte", "Confirmar peça sem corte", "Ausência de corte registrada"],
  reuse: ["Reaproveitar peça", "Confirmar reaproveitamento", "Reaproveitamento registrado"],
  remake: ["Refazer peça", "Confirmar refação", "Refação registrada"],
  resume: ["Retomar ordem", "Confirmar retomada", "Ordem retomada"],
  compensate: ["Cancelar conjunto", "Confirmar cancelamento conjunto", "Compensação solicitada"],
} as const satisfies Record<Action, readonly [string, string, string]>;

export function eventTitle(action: string) {
  if (action === "remake") return "Consumo de material registrado";
  return Object.hasOwn(copy, action) ? copy[action as Action][2] : "Atualização da ordem";
}

export function wording(action: Action, piece?: WorkPiece) {
  if (action === "remake" && piece?.required === false)
    return ["Registrar perda de material", "Confirmar perda", "Perda registrada"] as const;
  return copy[action];
}

export function extraCosts(events: readonly { action: string; cents: number }[]) {
  return events.reduce(
    (total, event) =>
      total + (event.action === "reuse" || event.action === "remake" ? event.cents : 0),
    0,
  );
}
