import {
  endSession,
  placeDemoPurchase,
  readDemoPurchases,
  readSession,
  startSession,
} from "@/api/generated/platform";
import type { PurchaseReceipt } from "@/api/generated/models";

export type Receipt = PurchaseReceipt;
export type Order = Parameters<typeof placeDemoPurchase>[0];
export type Attempt = { operation: string; order: Order; csrf: string };

// The query cache and the router only receive the public offer. Private calls
// are tied to the current browser session, even when another tab signs in.
function options(host: string, signal: AbortSignal) {
  signal.throwIfAborted();
  if (host !== window.location.hostname) throw new Error("Loja inválida");
  return { signal, cache: "no-store" as const };
}

export async function current(host: string, signal: AbortSignal) {
  const response = await readSession(options(host, signal));
  signal.throwIfAborted();
  if (response.status !== 200 || response.data.host !== host || !response.data.csrf)
    throw new Error("Sessão inválida");
  return response.data.csrf;
}

export async function enter(host: string, form: HTMLFormElement, signal: AbortSignal) {
  const data = new FormData(form);
  const email = data.get("email");
  const password = data.get("password");
  form.reset();
  if (typeof email !== "string" || typeof password !== "string")
    throw new Error("Informe o e-mail e a senha");
  const response = await startSession({ email: email.trim(), password }, options(host, signal));
  signal.throwIfAborted();
  if (response.status !== 200 || !response.data.csrf) throw new Error("Sessão inválida");
  return response.data.csrf;
}

export async function exit(host: string, csrf: string, signal: AbortSignal) {
  const response = await endSession({ "x-csrf-token": csrf }, options(host, signal));
  signal.throwIfAborted();
  if (response.status !== 204) throw new Error("Saída não confirmada");
}

export async function history(host: string, csrf: string, signal: AbortSignal) {
  const response = await readDemoPurchases({ "x-csrf-token": csrf }, options(host, signal));
  signal.throwIfAborted();
  if (response.status !== 200) throw new Error("Histórico indisponível");
  return response.data.purchases;
}

export function matches({ operation, order }: Attempt, receipt: Receipt) {
  return (
    receipt.operation === operation &&
    receipt.offer_id === order.offer_id &&
    receipt.revision === order.revision &&
    receipt.sku === order.sku &&
    receipt.quantity === order.quantity &&
    receipt.size === order.size
  );
}

export async function purchase(host: string, attempt: Attempt, signal: AbortSignal) {
  const response = await placeDemoPurchase(
    attempt.order,
    { "x-csrf-token": attempt.csrf, "idempotency-key": attempt.operation },
    options(host, signal),
  );
  signal.throwIfAborted();
  if (response.status !== 200 || !matches(attempt, response.data))
    throw new Error("Recibo não conferido");
  return response.data;
}
