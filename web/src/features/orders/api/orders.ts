import {
  readOrders,
  readOrder,
  confirmOrder,
  simulatePayment,
  requestAdjustment,
  readCart,
} from "@/api/generated/platform";
import type {
  CartState,
  AcceptedReview,
  OrderReceipt,
  LabAction,
  AdjustmentRequest,
  OrderPage,
  Destination,
  PurchasedLine,
} from "@/api/generated/models";
import { pendingOrderKey as pendingKey } from "@/api/session";
import { ApiError } from "@/api/transport";

export type { CartState, OrderReceipt, OrderPage, Destination, PurchasedLine };
export type Scope = "personal" | "store";
export type Session = { host: string; csrf: string };
export type Command =
  | { verb: "confirm"; body: AcceptedReview }
  | { verb: "adjust"; order: string; body: AdjustmentRequest }
  | { verb: "event"; order: string; action: LabAction; adjustment?: string };

export class Offline extends Error {}
export class RevisionChanged extends Error {}
export { pendingKey };
export function pending(): string | null {
  try {
    const id = localStorage.getItem(pendingKey);
    return id && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(id) ? id : null;
  } catch {
    return null;
  }
}
export function remember(intent: string, complete = false) {
  try {
    if (!complete) localStorage.setItem(pendingKey, intent);
    else if (pending() === intent) localStorage.removeItem(pendingKey);
  } catch {
    // The authenticated order history is still available without browser storage.
  }
}
function options(user: Session, signal: AbortSignal) {
  if (user.host !== window.location.hostname) throw new Error("Loja inválida");
  signal.throwIfAborted();
  return {
    cache: "no-store" as const,
    signal: AbortSignal.any([signal, AbortSignal.timeout(18000)]),
  };
}

function check(user: Session, sale: OrderReceipt, id?: string) {
  if (
    sale.host !== user.host ||
    !sale.id ||
    (id && sale.id !== id) ||
    sale.payment.order_id !== sale.id ||
    sale.payment.total_cents !== sale.total_cents ||
    sale.lines.length === 0 ||
    !Number.isSafeInteger(sale.total_cents) ||
    sale.total_cents <= 0
  )
    throw new Error("Protocolo divergente");
  return sale;
}

export async function page(
  user: Session,
  scope: Scope,
  signal: AbortSignal,
  params: { intent?: string; after?: string } = {},
) {
  const result = await readOrders(
    { "x-csrf-token": user.csrf },
    { scope, ...params },
    options(user, signal),
  );
  signal.throwIfAborted();
  if (result.status !== 200) throw new Error("Histórico indisponível");
  for (const order of result.data.items) {
    check(user, order);
    if (params.intent && order.intent !== params.intent) throw new Error("Outra compra");
  }
  return result.data;
}

export async function recover(user: Session, intent: string, signal: AbortSignal) {
  const found = await page(user, "personal", signal, { intent });
  if (found.items[0]) return found.items[0];
  const cart = await readCart({ "x-csrf-token": user.csrf }, options(user, signal));
  // A concurrent confirmation can commit after the first history read.
  const confirmed = await page(user, "personal", signal, { intent });
  if (confirmed.items[0]) return confirmed.items[0];
  if (cart.status !== 200 || cart.data.host !== user.host || cart.data.intent !== intent)
    throw new Error("Intenção indisponível");
  return null;
}

export async function details(user: Session, id: string, scope: Scope, signal: AbortSignal) {
  const result = await readOrder(
    id,
    { "x-csrf-token": user.csrf },
    { scope },
    options(user, signal),
  );
  signal.throwIfAborted();
  if (result.status !== 200) throw new Error("Protocolo indisponível");
  return check(user, result.data, id);
}

export async function send(user: Session, command: Command, key: string, signal: AbortSignal) {
  const headers = { "x-csrf-token": user.csrf, "idempotency-key": key };
  const config = options(user, signal);
  if (!navigator.onLine) throw new Offline();
  try {
    if (command.verb === "confirm") {
      remember(command.body.intent);
      const result = await confirmOrder(command.body, headers, config);
      signal.throwIfAborted();
      if (
        result.status !== 200 ||
        result.data.intent !== command.body.intent ||
        result.data.total_cents !== command.body.total_cents
      )
        throw new Error("Pedido divergente");
      const receipt = check(user, result.data);
      remember(receipt.intent, true);
      return receipt;
    }
    const result =
      command.verb === "adjust"
        ? await requestAdjustment(command.order, command.body, headers, config)
        : await simulatePayment(
            command.order,
            { action: command.action, adjustment_id: command.adjustment ?? null },
            headers,
            config,
          );
    signal.throwIfAborted();
    if (result.status !== 200 && result.status !== 202) throw new Error("Confira o extrato");
    return check(user, result.data, command.order);
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      if (command.verb === "confirm") remember(command.body.intent, true);
      throw new RevisionChanged();
    }
    throw error;
  }
}
